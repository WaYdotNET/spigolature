"""The sources of the coding agents, with false session files."""

import json
import os
from pathlib import Path

import pytest
from factories import make_config, make_scope

from spigolature.sources import claude, endings, omp

TIME = "2026-03-10T09:00:00Z"


def write(path, *records):
    """Write a session file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(record, separators=(",", ":")) for record in records) + "\n")


@pytest.fixture
def read(works):
    """Return a function that reads the sessions of a tool on one day."""
    settings = make_config(works, agents=("claude", "omp"))
    return lambda source: source.collect(make_scope(settings, "2026-03-10"))


def only(answer, kind):
    """Return the records of a kind without their day."""
    return [record for _, record in answer.records[kind]]


@pytest.fixture
def ending_of(works):
    """Return a function that writes a session, and tells how it ended."""
    settings = make_config(works, agents=("claude", "omp"))

    def read(path, source, *records):
        write(path, *records)
        return [session.ending for session in source.open_sessions(settings)]

    return read


# ---------------------------------------------------------------- Claude Code


def claude_file(name="p/s1.jsonl"):
    """Return the path of a session file of Claude Code."""
    return Path.home() / ".claude/projects" / name


def claude_answer(works, number=1, output=1_000_000, **changes):
    """Build an answer of Claude Code: one million tokens of input, output and cache."""
    usage = {
        "input_tokens": 1_000_000,
        "output_tokens": output,
        "cache_read_input_tokens": 1_000_000,
        "cache_creation_input_tokens": 1_000_000,
    }
    message = {"id": f"m{number}", "role": "assistant", "model": "claude-opus-5", "usage": usage}
    return {"type": "assistant", "timestamp": TIME, "cwd": f"{works}/team/app", "message": message, **changes}


def test_the_cost_of_claude_code_uses_the_list_price(read, works):
    write(claude_file(), claude_answer(works))

    (row,) = only(read(claude), "usage")

    assert row.cost == 5 + 25 + 0.5 + 6.25
    assert (row.tool, row.model, row.role, row.area, row.project) == ("claude", "claude-opus-5", "main", "team", "app")


def test_the_cache_of_one_hour_costs_two_times_the_input(read, works):
    answer = claude_answer(works)
    answer["message"]["usage"]["cache_creation"] = {"ephemeral_1h_input_tokens": 400_000}
    write(claude_file(), answer)

    (row,) = only(read(claude), "usage")

    assert row.cost == 5 + 25 + 0.5 + 0.6 * 6.25 + 0.4 * 10


def test_an_answer_with_more_records_counts_one_time_with_its_last_numbers(read, works):
    write(claude_file(), claude_answer(works, output=1), claude_answer(works, output=9))

    (row,) = only(read(claude), "usage")

    assert (row.messages, row.output) == (1, 9)


def test_the_title_and_the_account_of_a_session(read, works):
    owner = {"type": "session-owner", "organizationUuid": "0123456789abcdef"}
    titles = [{"type": "custom-title", "customTitle": name} for name in ("old", "new")]
    write(claude_file(), owner, *titles, claude_answer(works))

    answer = read(claude)

    assert [session.title for session in only(answer, "sessions")] == ["new"]
    assert [row.account for row in only(answer, "usage")] == ["01234567"]


def test_a_subagent_has_the_account_of_its_session_and_is_not_a_session(read, works):
    write(claude_file(), {"type": "session-owner", "organizationUuid": "0123456789abcdef"})
    write(claude_file("p/s1/subagents/a.jsonl"), claude_answer(works, isSidechain=True))

    answer = read(claude)

    assert [(row.role, row.account) for row in only(answer, "usage")] == [("subagent", "01234567")]
    assert only(answer, "sessions") == []


def test_a_session_that_a_program_started_does_not_count(read, works):
    write(claude_file(), claude_answer(works, entrypoint="sdk-cli"))

    assert only(read(claude), "usage") == []


def test_an_unknown_format_gives_a_warning_and_no_cost(read, works):
    strange = claude_answer(works)
    strange["message"]["usage"] = {"tokens": 5}
    write(claude_file(), strange)

    answer = read(claude)

    assert answer.warnings == [("sessions_unknown", {"source": "claude", "n": 1})]
    assert only(answer, "usage") == []


def test_a_model_with_no_price_gives_a_warning(read, works):
    answer = claude_answer(works)
    answer["message"]["model"] = "new-model"
    write(claude_file(), answer)

    assert read(claude).warnings == [("model_no_price", {"model": "new-model"})]


def test_the_data_has_no_text_of_a_conversation(read, works):
    answer = claude_answer(works)
    answer["message"]["content"] = "a secret"
    write(claude_file(), answer)

    assert "a secret" not in repr(read(claude))


# ---------------------------------------------------------------- omp


def omp_file(name="p/s1.jsonl"):
    """Return the path of a session file of omp."""
    return Path.home() / ".omp/agent/sessions" / name


def omp_answer(number=1, provider="anthropic", time=TIME):
    """Build an answer of omp, which writes its cost."""
    usage = {"input": 1, "output": 2, "cacheRead": 3, "cacheWrite": 4, "cost": {"total": 0.5}}
    message = {"role": "assistant", "provider": provider, "model": "m", "responseId": f"r{number}", "usage": usage}
    return {"type": "message", "id": str(number), "timestamp": time, "message": message}


def omp_session(works, title="write the page"):
    """Build the first record of a session."""
    return {"type": "session", "id": "s1", "cwd": f"{works}/team/app", "title": title}


def pin(account, time):
    """Build the record of an account."""
    return {"type": "credential_pin", "provider": "anthropic", "hash": account, "timestamp": time}


def test_the_session_and_the_cost_of_omp(read, works):
    write(omp_file(), omp_session(works), omp_answer(1), omp_answer(2))

    answer = read(omp)

    assert [(row.messages, row.cost, row.cache_write) for row in only(answer, "usage")] == [(2, 1.0, 8)]
    assert [(session.project, session.title) for session in only(answer, "sessions")] == [("app", "write the page")]


def test_each_answer_has_the_account_of_its_moment(read, works):
    pins = [pin("aaaaaaaa11", "2026-03-10T08:00:00Z"), pin("bbbbbbbb22", "2026-03-10T10:00:00Z")]
    answers = [omp_answer(1, time="2026-03-10T09:00:00Z"), omp_answer(2, time="2026-03-10T11:00:00Z")]
    write(omp_file(), omp_session(works), *pins, *answers)

    assert sorted(row.account for row in only(read(omp), "usage")) == ["aaaaaaaa", "bbbbbbbb"]


def test_a_subagent_of_omp_counts_for_the_project_and_the_account_of_its_session(read, works):
    write(omp_file(), omp_session(works), pin("aaaaaaaa11", TIME))
    write(omp_file("p/s1/Helper.jsonl"), omp_answer())

    (row,) = only(read(omp), "usage")

    assert (row.role, row.project, row.account) == ("subagent", "app", "aaaaaaaa")


def test_a_copy_of_a_session_does_not_double_its_answers(read, works):
    for name in ("p/s1.jsonl", "p/s2.jsonl"):
        write(omp_file(name), omp_session(works), omp_answer())

    assert [row.messages for row in only(read(omp), "usage")] == [1]


def test_another_provider_is_its_own_account(read, works):
    write(omp_file(), omp_session(works), omp_answer(provider="openrouter"))

    assert [row.account for row in only(read(omp), "usage")] == ["openrouter"]


# ---------------------------------------------------------------- how a session ended


def turn(role, *blocks, **message):
    """Build a message of omp. A block is a text, or the name of a tool that it calls."""
    content = [{"type": "toolCall", "name": name} for name in blocks]
    return {"type": "message", "timestamp": TIME, "message": {"role": role, "content": content, **message}}


def claude_turn(role, content, **changes):
    """Build a message of Claude Code."""
    return {"type": role, "timestamp": TIME, "message": {"role": role, "content": content}, **changes}


@pytest.mark.parametrize(
    ("last", "endings_found"),
    [
        (turn("assistant", stopReason="stop"), ["finished"]),
        (turn("assistant", "ask", stopReason="toolUse"), ["question"]),
        (turn("assistant", "bash", stopReason="toolUse"), ["working"]),
        (turn("assistant", "bash", stopReason="aborted"), ["stopped"]),
        (turn("assistant", stopReason="error"), ["stopped"]),
        (turn("toolResult"), ["working"]),
        (turn("user"), ["no_answer"]),
    ],
    ids=["end", "question", "tool", "aborted", "error", "result", "user"],
)
def test_how_a_session_of_omp_ended(ending_of, works, last, endings_found):
    assert ending_of(omp_file(), omp, omp_session(works), turn("user"), last) == endings_found


@pytest.mark.parametrize(
    ("last", "endings_found"),
    [
        (claude_turn("assistant", [{"type": "text", "text": "done"}]), ["finished"]),
        (claude_turn("assistant", [{"type": "tool_use", "name": "AskUserQuestion"}]), ["question"]),
        (claude_turn("assistant", [{"type": "tool_use", "name": "Bash"}]), ["working"]),
        (claude_turn("user", [{"type": "tool_result"}]), ["working"]),
        (claude_turn("user", "please go on"), ["no_answer"]),
        (claude_turn("user", [{"type": "text", "text": "[Request interrupted by user]"}]), ["stopped"]),
        (claude_turn("assistant", [], entrypoint="sdk-cli"), []),
    ],
    ids=["end", "question", "tool", "result", "user", "interrupted", "program"],
)
def test_how_a_session_of_claude_code_ended(ending_of, last, endings_found):
    assert ending_of(claude_file(), claude, claude_turn("user", "start"), last) == endings_found


def test_the_copies_and_the_subagents_of_claude_code_are_not_the_last_message(ending_of):
    end = claude_turn("assistant", [{"type": "text", "text": "done"}])
    copy = {"type": "api-request-blob", "timestamp": TIME, "message": {"role": "user", "content": "start"}}
    subagent = claude_turn("user", "help me", isSidechain=True)

    assert ending_of(claude_file(), claude, end, copy, subagent) == ["finished"]


def test_a_large_file_gives_the_title_of_its_start_and_the_message_of_its_end(works, monkeypatch):
    monkeypatch.setattr(endings, "START", 300)
    monkeypatch.setattr(endings, "END", 400)
    write(omp_file(), omp_session(works), *[turn("toolResult")] * 50, turn("assistant", stopReason="stop"))

    (session,) = omp.open_sessions(make_config(works, agents=("omp",)))

    assert (session.title, session.project, session.ending) == ("write the page", "app", "finished")


def test_an_old_file_is_not_an_open_session(works):
    write(omp_file(), omp_session(works), turn("assistant", stopReason="stop"))
    os.utime(omp_file(), (0, 0))

    assert omp.open_sessions(make_config(works, agents=("omp",))) == []


def test_a_line_that_is_not_complete_is_not_a_problem(read, works):
    write(omp_file(), omp_session(works), omp_answer())
    with omp_file().open("a") as file:
        file.write('{"type":"message","message":{"role":"assistant"')

    assert read(omp).warnings == []
