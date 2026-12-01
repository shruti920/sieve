"""Tests for the LLM client: schema, retries, fallback, cache. No network: a fake
transport plays the provider (httpx.MockTransport)."""

import json

import httpx
import pytest
from pydantic import BaseModel

from sieve import llm


class Reason(BaseModel):
    point: str


class Answer(BaseModel):
    verdict: str
    years: int | None
    reasons: list[Reason]


GOOD = {"verdict": "fit", "years": None, "reasons": [{"point": "uses React"}]}
CHAIN = [("gemini", "model-a"), ("groq", "model-b")]


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("GROQ_API_KEY", "test")
    llm._cooldown_until.clear()


def reply(content, status=200, headers=None):
    body = {"choices": [{"message": {"content": content}}], "usage": {"total_tokens": 10}}
    return httpx.Response(status, json=body if status == 200 else {"error": content}, headers=headers)


def fake(responses):
    """A client whose provider answers with `responses` in order; records what was asked."""
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        return responses.pop(0)

    return httpx.Client(transport=httpx.MockTransport(handler)), calls


def ask(client, cache=None):
    return llm.ask("x", "sys", "user", Answer, client=client, chain=CHAIN, cache=cache,
                   sleep=lambda s: None)


def test_strict_schema_inlines_refs_and_requires_everything():
    s = llm.strict_schema(Answer)
    assert "$defs" not in json.dumps(s) and "$ref" not in json.dumps(s)
    assert s["additionalProperties"] is False
    assert set(s["required"]) == {"verdict", "years", "reasons"}
    item = s["properties"]["reasons"]["items"]
    assert item["required"] == ["point"] and item["additionalProperties"] is False
    assert "title" not in s


def test_good_answer_is_validated():
    client, calls = fake([reply(json.dumps(GOOD))])
    a = ask(client)
    assert a.value.reasons[0].point == "uses React" and a.model == "model-a"
    assert calls[0]["response_format"]["json_schema"]["strict"] is True


def test_json_in_code_fences_is_accepted():
    client, _ = fake([reply("```json\n" + json.dumps(GOOD) + "\n```")])
    assert ask(client).value.verdict == "fit"


def test_invalid_answer_gets_one_retry_with_the_error():
    client, calls = fake([reply('{"verdict": "fit"}'), reply(json.dumps(GOOD))])
    assert ask(client).model == "model-a"
    assert "invalid" in calls[1]["messages"][-1]["content"]


def test_overloaded_model_falls_back_to_the_next():
    client, _ = fake([reply("busy", 503)] * llm.TRIES_PER_MODEL + [reply(json.dumps(GOOD))])
    assert ask(client).model == "model-b"


def test_long_rate_limit_skips_the_provider_and_cools_it_down():
    client, _ = fake([reply("quota", 429, {"retry-after": "3600"}), reply(json.dumps(GOOD))])
    assert ask(client).model == "model-b"
    assert llm._cooldown_until["model-a"] > 0


def test_short_rate_limit_waits_and_retries_the_same_model():
    client, _ = fake([reply("slow down", 429, {"retry-after": "2"}), reply(json.dumps(GOOD))])
    assert ask(client).model == "model-a"


def test_bad_request_is_not_retried():
    client, calls = fake([reply("bad", 400), reply(json.dumps(GOOD))])
    assert ask(client).model == "model-b" and len(calls) == 2


def test_everything_failing_raises_with_reasons():
    client, _ = fake([reply("bad", 400), reply("bad", 401)])
    with pytest.raises(llm.LLMError) as e:
        ask(client)
    assert len(e.value.errors) == 2


def test_missing_key_skips_that_provider(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    client, calls = fake([reply(json.dumps(GOOD))])
    assert ask(client).model == "model-b" and len(calls) == 1


def test_cache_means_no_second_call():
    store = {}

    class DictCache:
        get = staticmethod(store.get)

        @staticmethod
        def put(key, entry):
            store[key] = entry

    client, calls = fake([reply(json.dumps(GOOD))])
    first, second = ask(client, DictCache), ask(client, DictCache)
    assert len(calls) == 1 and second.cached and second.value == first.value


def test_gemini_retry_delay_is_read_from_the_body():
    r = httpx.Response(429, text='{"error": {"details": [{"retryDelay": "37s"}]}}')
    assert llm.retry_after(r) == 37


def test_tool_call_fields_survive_and_are_stripped_for_other_providers():
    call = {"id": "c1", "type": "function", "function": {"name": "f", "arguments": "{}"},
            "extra_content": {"google": {"thought_signature": "sig"}}}
    resp = httpx.Response(200, json={"choices": [{"message": {"content": "", "tool_calls": [call]}}]})
    client, _ = fake([resp])
    reply = llm.chat("x", [{"role": "user", "content": "hi"}], [], client=client, chain=CHAIN,
                     sleep=lambda s: None)
    kept = reply.message["tool_calls"][0]
    assert kept["extra_content"]["google"]["thought_signature"] == "sig"   # goes back to Gemini
    to_groq = llm.for_provider([reply.message], "groq")
    assert "extra_content" not in to_groq[0]["tool_calls"][0]
    assert llm.for_provider([reply.message], "gemini")[0] is reply.message
