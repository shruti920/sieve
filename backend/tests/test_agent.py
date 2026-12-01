"""Tests for the agent and its memory. The LLM is faked; the database is the real one,
with a throwaway user that is deleted afterwards."""

import json

import pytest

from sieve import agent, db, llm, memory
from sieve import search as S

USER = "test-agent-user"


@pytest.fixture
def conn():
    db.init_schema()
    with db.connect() as c:
        memory.ensure_user(c, USER, "Built REST APIs in Java Spring Boot.")
        yield c
        c.rollback()
        c.execute("delete from user_prefs where user_id = %s", (USER,))
        c.execute("delete from agent_traces where user_id = %s", (USER,))
        c.execute("delete from users where id = %s", (USER,))
        c.commit()


# ---------------------------------------------------------------- memory

def test_a_preference_must_quote_the_user(conn):
    said = "I never want sales roles"
    p = memory.add(conn, USER, "exclude_word", "Sales", said, "hi. I never want sales roles!")
    assert (p.kind, p.value) == ("exclude_word", "sales")
    with pytest.raises(memory.PrefError):
        memory.add(conn, USER, "exclude_word", "marketing", "no marketing please", "hi. I never want sales roles!")


def test_same_preference_twice_is_stored_once(conn):
    text = "only Bangalore please"
    a = memory.add(conn, USER, "city", "bangalore", "only Bangalore", text)
    b = memory.add(conn, USER, "city", "Bengaluru", "only Bangalore", text)
    assert a.id == b.id and a.value == "Bengaluru"     # spellings map to the rules' city names


def test_bad_values_are_rejected():
    with pytest.raises(memory.PrefError):
        memory.normalize("level", "senior")
    with pytest.raises(memory.PrefError):
        memory.normalize("city", "Atlantis")


def test_forget_deactivates(conn):
    p = memory.add(conn, USER, "like", "fintech", "I like fintech", "I like fintech")
    memory.forget(conn, USER, p.id)
    assert memory.load(conn, USER) == []
    with pytest.raises(memory.PrefError):
        memory.forget(conn, USER, p.id)


def test_user_words_cannot_inject_sql_or_regex(conn):
    nasty = [memory.Pref(1, "exclude_word", "sales') or true; --", "x"),
             memory.Pref(2, "exclude_word", "c++ (.*)", "x"),
             memory.Pref(3, "exclude_company", "x' or '1'='1", "x")]
    levels, sql, params = memory.filters(nasty)
    assert "sales" not in sql and "c++" not in sql           # values only travel as parameters
    conn.execute(f"select count(*) {S.POOL_FROM} where true {sql}", params).fetchone()  # runs fine


def test_exclude_word_matches_whole_words_only(conn):
    _, sql, params = memory.filters([memory.Pref(1, "exclude_word", "sales", "x")])
    hit = conn.execute("select 'Salesforce Developer' ~* any(%(pref_words)s::text[]) as a, "
                       "'Sales Manager' ~* any(%(pref_words)s::text[]) as b", params).fetchone()
    assert hit["a"] is False and hit["b"] is True


# ---------------------------------------------------------------- answer checks

def test_cited_jobs_must_come_from_tools():
    answer, invented = agent.check_citations("Try [job:1] and [job: 7].", {1})
    assert invented == [7] and "[job:1]" in answer and "7" not in answer


def test_history_is_cut_only_at_user_messages():
    h = [{"role": "user", "content": "a"}, {"role": "assistant", "tool_calls": [1]},
         {"role": "tool", "content": "r"}, {"role": "assistant", "content": "x"},
         {"role": "user", "content": "b"}, {"role": "assistant", "content": "y"}]
    assert agent._recent(h, 1) == h[4:] and agent._recent(h, 5) == h


def test_long_location_lists_keep_india():
    loc = "United States / Canada / United Kingdom / Australia / The Netherlands / India"
    assert agent.short_location(loc, 40) == "India (+5 more)"


# ---------------------------------------------------------------- the loop

def call(name, args, i=0):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def fake_chat(replies):
    """An LLM that answers with `replies` in order and records what it was sent."""
    sent = []

    def chat(task, messages, tools=None):
        sent.append((messages, tools))
        msg = replies.pop(0)
        return llm.Reply(msg, "fake", "fake-model")

    return chat, sent


def test_tool_call_then_answer(conn):
    chat, sent = fake_chat([
        {"role": "assistant", "content": "", "tool_calls": [
            call("remember", {"kind": "exclude_word", "value": "sales", "said": "no sales jobs"})]},
        {"role": "assistant", "content": "Saved. Nothing to show yet."}])
    s = agent.Session(conn, USER)
    turn = agent.respond(s, "Please, no sales jobs.", chat=chat)
    assert turn.tools_called == ["remember"] and turn.steps[0]["ok"]
    assert [p.value for p in memory.load(conn, USER)] == ["sales"]
    assert json.loads(sent[1][0][-1]["content"])["saved"]["value"] == "sales"   # tool result went back


def test_bad_tool_arguments_go_back_to_the_model(conn):
    chat, sent = fake_chat([
        {"role": "assistant", "content": "", "tool_calls": [call("job_details", {"job_id": "abc"})]},
        {"role": "assistant", "content": "Sorry, that id is invalid."}])
    turn = agent.respond(agent.Session(conn, USER), "details of job abc", chat=chat)
    assert turn.steps[0]["ok"] is False
    assert "bad arguments" in json.loads(sent[1][0][-1]["content"])["error"]


def test_invented_job_is_removed_from_the_answer(conn):
    chat, _ = fake_chat([{"role": "assistant", "content": "Apply to [job:123456789]!"}])
    turn = agent.respond(agent.Session(conn, USER), "anything?", chat=chat)
    assert turn.invented_ids == [123456789] and "123456789" not in turn.answer


def test_step_limit_forces_an_answer_without_tools(conn):
    loop = [{"role": "assistant", "content": "", "tool_calls": [call("forget", {"pref_id": 1}, i)]}
            for i in range(agent.MAX_STEPS)]
    chat, sent = fake_chat(loop + [{"role": "assistant", "content": "Stopping here."}])
    turn = agent.respond(agent.Session(conn, USER), "loop forever", chat=chat)
    assert turn.answer == "Stopping here." and len(turn.steps) == agent.MAX_STEPS
    assert sent[-1][1] is None                                   # last call offered no tools
