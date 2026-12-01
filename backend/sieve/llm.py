"""Free LLMs behind one function: `ask()` returns JSON that fits a Pydantic model.

Why it looks like this (JOURNAL Day 4):

* Both free providers (Google Gemini, Groq) speak the OpenAI chat API, so a
  call is one HTTPS POST. We send it with httpx, which we already use, instead
  of adding the openai SDK or LangChain: every retry and fallback rule is here,
  in about 150 lines, and nothing is hidden.
* Structured output: we send a JSON Schema built from a Pydantic model
  ("strict" mode), then validate the answer with that same model. Strict mode
  keeps the shape right most of the time; Pydantic catches the rest. A bad answer gets one retry
  with the validation error shown to the model.
* Free tiers fail often (rate limits, "model overloaded", slow replies), so each
  task has a chain of (provider, model). A short wait is retried on the same
  model; a long one sends us to the next model, and that model is skipped
  for a while ("cooldown") so a batch run doesn't keep knocking on a closed door.
* Cache: the same question never costs two calls. The key is a hash of the
  messages and the schema, so changing the prompt or the job text is a new key.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

import httpx
from pydantic import BaseModel, ValidationError

from . import config  # noqa: F401  (loads .env)

PROVIDERS = {
    # name: (OpenAI-compatible base URL, env var with the key)
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
}

# Picked by measuring on 30 Nov 2026 (JOURNAL Day 4): the big Gemini "flash" models
# timed out or were overloaded on the free tier; these two answered in about 1 s.
CHAINS: dict[str, list[tuple[str, str]]] = {
    # reading facts out of a posting: simple, many calls -> the fast, generous model first
    "extract": [("gemini", "gemini-3.5-flash-lite"), ("groq", "openai/gpt-oss-120b")],
    # judging fit, compared on real jobs (Day 4): 3.6-flash quoted most exactly but its free
    # quota ran out after 5 calls, so the dependable flash-lite goes first. gpt-oss-120b
    # paraphrased half its "quotes", so it is the last resort.
    # the agent: many short tool-calling steps; all three did tool calls correctly (Day 5)
    "agent": [("gemini", "gemini-3.5-flash-lite"), ("groq", "qwen/qwen3.8-27b"),
              ("groq", "openai/gpt-oss-120b")],
    "rerank": [("gemini", "gemini-3.5-flash-lite"), ("gemini", "gemini-3.6-flash"),
               ("groq", "openai/gpt-oss-120b")],
}

TIMEOUT_S = 45
MAX_WAIT_S = 30        # wait this long at most for a rate limit before moving on
TRIES_PER_MODEL = 3


class LLMError(RuntimeError):
    """Every model in the chain failed. `errors` says why, per attempt."""

    def __init__(self, errors: list[str]):
        super().__init__("all LLMs failed: " + " | ".join(errors[-4:]))
        self.errors = errors


class Cache(Protocol):
    def get(self, key: str) -> dict | None: ...
    def put(self, key: str, entry: dict) -> None: ...


@dataclass
class Answer:
    value: BaseModel
    provider: str
    model: str
    cached: bool = False
    usage: dict = field(default_factory=dict)
    seconds: float = 0.0


# ---------------------------------------------------------------- schema

def strict_schema(model: type[BaseModel]) -> dict:
    """Pydantic's JSON Schema, reshaped for "strict" structured output:
    no $ref (definitions are inlined), every property required, no extra keys,
    and no titles or defaults (noise the providers ignore or reject)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def fix(node):
        if isinstance(node, list):
            return [fix(x) for x in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return fix(dict(defs[node["$ref"].rsplit("/", 1)[-1]]))
        node = {k: fix(v) for k, v in node.items() if k not in ("title", "default")}
        if node.get("type") == "object":
            node["additionalProperties"] = False
            node["required"] = list(node.get("properties", {}))
        return node

    return fix(schema)


def cache_key(messages: list[dict], schema: dict) -> str:
    blob = json.dumps({"m": messages, "s": schema}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def parse_json(text: str) -> dict:
    """Models sometimes wrap JSON in ```json fences even in JSON mode."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


def retry_after(resp: httpx.Response) -> float | None:
    """Seconds the provider asks us to wait, from the header or Gemini's error body."""
    if (h := resp.headers.get("retry-after")) and re.fullmatch(r"\d+(\.\d+)?", h):
        return float(h)
    if m := re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', resp.text):
        return float(m.group(1))
    return None


# ---------------------------------------------------------------- the call

_cooldown_until: dict[str, float] = {}  # model -> time.time() when it may be used again
# (per model, not per provider: free-tier quotas are counted per model)


def ask(task: str, system: str, user: str, answer_model: type[BaseModel], *,
        cache: Cache | None = None, client: httpx.Client | None = None,
        chain: list[tuple[str, str]] | None = None,
        sleep: Callable[[float], None] = time.sleep) -> Answer:
    """Ask the first model in the task's chain that works; return a validated answer."""
    chain = chain or CHAINS[task]
    schema = strict_schema(answer_model)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    key = cache_key(messages, schema)
    if cache is not None and (hit := cache.get(key)) is not None:
        try:
            return Answer(answer_model.model_validate(hit["value"]), hit["provider"], hit["model"],
                          cached=True, usage=hit.get("usage") or {})
        except ValidationError:
            pass  # the model class changed since; ask again

    own_client = client is None
    client = client or httpx.Client(timeout=TIMEOUT_S)
    errors: list[str] = []
    try:
        for provider, model in chain:
            base, env = PROVIDERS[provider]
            api_key = os.getenv(env)
            if not api_key:
                errors.append(f"{provider}: {env} not set")
                continue
            if _cooldown_until.get(model, 0) > time.time():
                errors.append(f"{model}: cooling down after a rate limit")
                continue
            answer = _try_model(client, provider, model, base, api_key, messages, schema,
                                answer_model, errors, sleep)
            if answer is not None:
                if cache is not None:
                    cache.put(key, {"task": task, "provider": provider, "model": model,
                                    "value": answer.value.model_dump(mode="json"),
                                    "usage": answer.usage, "seconds": answer.seconds})
                return answer
    finally:
        if own_client:
            client.close()
    raise LLMError(errors)


def _send(client, model, base, api_key, body, errors, sleep) -> tuple[dict, float] | None:
    """POST one request with the retry rules; (response JSON, seconds) or None to move on."""
    for attempt in range(1, TRIES_PER_MODEL + 1):
        t0 = time.perf_counter()
        try:
            resp = client.post(f"{base}/chat/completions",
                               headers={"Authorization": f"Bearer {api_key}"}, json=body)
        except httpx.HTTPError as e:            # timeout, connection reset...
            errors.append(f"{model}: {type(e).__name__}")
            sleep(2 * attempt)
            continue
        seconds = time.perf_counter() - t0
        if resp.status_code == 429:
            wait = retry_after(resp) or 5 * attempt
            errors.append(f"{model}: rate limited ({wait:.0f}s)")
            if wait > MAX_WAIT_S:               # e.g. daily quota used up
                _cooldown_until[model] = time.time() + wait
                return None
            sleep(wait)
            continue
        if resp.status_code >= 500:             # "model overloaded" and friends
            errors.append(f"{model}: HTTP {resp.status_code}")
            sleep(3 * attempt)
            continue
        if resp.status_code != 200:             # bad request, bad key, unknown model: no retry
            errors.append(f"{model}: HTTP {resp.status_code} {resp.text[:400]}")
            return None
        return resp.json(), seconds
    return None


def _try_model(client, provider, model, base, api_key, messages, schema, answer_model,
               errors, sleep) -> Answer | None:
    msgs = list(messages)
    for fix in (False, True):                   # one retry, showing the model its mistake
        sent = _send(client, model, base, api_key, {
            "model": model, "messages": msgs, "temperature": 0,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": answer_model.__name__, "schema": schema, "strict": True}}},
            errors, sleep)
        if sent is None:
            return None
        body, seconds = sent
        content = (body.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        try:
            value = answer_model.model_validate(parse_json(content))
        except (json.JSONDecodeError, ValidationError) as e:
            errors.append(f"{model}: invalid answer ({str(e)[:80]})")
            msgs = messages + [{"role": "assistant", "content": content},
                               {"role": "user", "content": f"That answer was invalid: {str(e)[:500]}\n"
                                                           "Reply again with JSON that fits the schema."}]
            continue
        return Answer(value, provider, model, usage=body.get("usage") or {}, seconds=round(seconds, 2))
    return None


@dataclass
class Reply:
    """One assistant message from chat(): text and/or tool calls."""
    message: dict                # {"role": "assistant", "content": ..., "tool_calls": [...]}
    provider: str
    model: str
    usage: dict = field(default_factory=dict)
    seconds: float = 0.0

    @property
    def tool_calls(self) -> list[dict]:
        return self.message.get("tool_calls") or []


def for_provider(messages: list[dict], provider: str) -> list[dict]:
    """Gemini-only fields (extra_content) are removed before a message goes to another
    provider, which may reject unknown fields. Happens when a turn falls back mid-way."""
    if provider == "gemini":
        return messages
    out = []
    for m in messages:
        if "tool_calls" in m:
            m = {**m, "tool_calls": [{k: v for k, v in c.items() if k != "extra_content"}
                                     for c in m["tool_calls"]]}
        out.append({k: v for k, v in m.items() if k != "extra_content"})
    return out


def chat(task: str, messages: list[dict], tools: list[dict] | None = None, *,
         client: httpx.Client | None = None, chain: list[tuple[str, str]] | None = None,
         sleep: Callable[[float], None] = time.sleep) -> Reply:
    """One step of a conversation with tools (OpenAI "function calling"). Same retry,
    fallback and cooldown rules as ask(). Not cached: a conversation is never asked twice."""
    chain = chain or CHAINS[task]
    own_client = client is None
    client = client or httpx.Client(timeout=TIMEOUT_S)
    errors: list[str] = []
    try:
        for provider, model in chain:
            base, env = PROVIDERS[provider]
            api_key = os.getenv(env)
            if not api_key:
                errors.append(f"{provider}: {env} not set")
                continue
            if _cooldown_until.get(model, 0) > time.time():
                errors.append(f"{model}: cooling down after a rate limit")
                continue
            body = {"model": model, "messages": for_provider(messages, provider), "temperature": 0}
            if tools:
                body["tools"] = tools
            sent = _send(client, model, base, api_key, body, errors, sleep)
            if sent is None:
                continue
            resp, seconds = sent
            msg = (resp.get("choices") or [{}])[0].get("message") or {}
            message = {"role": "assistant", "content": msg.get("content") or ""}
            if msg.get("tool_calls"):
                # keep every field of a tool call: Gemini 3 models put a "thought signature"
                # in extra_content and reject the next step if it doesn't come back (Day 5)
                message["tool_calls"] = [
                    {**c, "id": c.get("id") or f"call_{i}", "type": "function",
                     "function": {"name": c["function"]["name"],
                                  "arguments": c["function"].get("arguments") or "{}"}}
                    for i, c in enumerate(msg["tool_calls"])]
            return Reply(message, provider, model, resp.get("usage") or {}, round(seconds, 2))
    finally:
        if own_client:
            client.close()
    raise LLMError(errors)


# ---------------------------------------------------------------- cache in the database

class DbCache:
    """llm_cache table: survives restarts and works the same on Supabase."""

    def __init__(self, conn):
        self.conn = conn

    def get(self, key: str) -> dict | None:
        row = self.conn.execute(
            "select provider, model, value, usage from llm_cache where key = %s", (key,)).fetchone()
        return dict(row) if row else None

    def put(self, key: str, entry: dict) -> None:
        from psycopg.types.json import Jsonb

        self.conn.execute(
            """insert into llm_cache (key, task, provider, model, value, usage, seconds)
               values (%s, %s, %s, %s, %s, %s, %s) on conflict (key) do nothing""",
            (key, entry["task"], entry["provider"], entry["model"], Jsonb(entry["value"]),
             Jsonb(entry["usage"]), entry["seconds"]))
        self.conn.commit()
