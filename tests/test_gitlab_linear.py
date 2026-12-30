"""GitLab and Linear, with false answers that have the shape of their documentation."""

import datetime as dt
import io
import json
import urllib.parse

import pytest
from factories import make_config, make_request, make_scope

from spigolature.days import Day
from spigolature.errors import SourceError
from spigolature.sources import Scope, gitlab, linear

# ---------------------------------------------------------------- GitLab


def item(number=1, created="2026-03-09T08:00:00.000Z", merged=None, status="not_approved", draft=False):
    """Build a merge request as GitLab gives it."""
    return {
        "iid": number,
        "title": "add a page",
        "web_url": f"https://gitlab.com/team/shop/-/merge_requests/{number}",
        "references": {"full": f"team/shop!{number}"},
        "created_at": created,
        "updated_at": "2026-03-10T08:00:00.000Z",
        "merged_at": merged,
        "draft": draft,
        "author": {"username": "bob"},
        "detailed_merge_status": status,
    }


@pytest.fixture
def lab(monkeypatch):
    """Give saved answers for each address, and write down the calls."""
    answers, calls = {}, []

    def ask(path, **query):
        calls.append(f"{path}?{urllib.parse.urlencode(query)}")
        found = answers.get(path, [])
        page, size = query.get("page"), query.get("per_page")
        return found[(page - 1) * size : page * size] if page else found

    monkeypatch.setattr(gitlab, "ask", ask)
    gitlab.one_request.cache_clear()
    return answers, calls


def actions(answer):
    """Return what the user did on each day."""
    return [(str(date), found.number, found.did) for date, found in answer.records["requests"]]


def test_the_requests_of_gitlab_on_the_days_of_their_actions(lab):
    lab[0]["merge_requests"] = [item(1, merged="2026-03-10T09:00:00.000Z")]

    answer = gitlab.collect(make_scope(make_config(), "2026-03-09", "2026-03-10"))

    assert actions(answer) == [("2026-03-09", 1, ("opened",)), ("2026-03-10", 1, ("merged",))]
    assert answer.records["requests"][0][1].repo == "team/shop"


def test_an_approval_is_a_review(lab):
    lab[0]["events"] = [{"project_id": 7, "target_iid": 3, "created_at": "2026-03-10T10:00:00.000Z"}]
    lab[0]["projects/7/merge_requests/3"] = item(3)

    assert actions(gitlab.collect(make_scope(make_config(), "2026-03-10"))) == [("2026-03-10", 3, ("reviewed",))]


def test_gitlab_gives_100_items_for_each_page(lab):
    lab[0]["merge_requests"] = [item(number) for number in range(1, 151)]

    assert len(gitlab.collect(make_scope(make_config(), "2026-03-09")).records["requests"]) == 150
    assert sum("page=2" in call for call in lab[1]) == 1


@pytest.mark.parametrize(
    ("status", "approved", "problem"),
    [
        ("mergeable", True, ""),
        ("conflict", False, "conflict"),
        ("ci_must_pass", False, "checks"),
        ("requested_changes", False, "changes"),
        ("not_approved", False, ""),
    ],
)
def test_the_state_of_an_open_request_of_gitlab(lab, status, approved, problem):
    lab[0]["merge_requests"] = [item(status=status)]

    (found,) = gitlab.own_open(make_config())

    assert (found.approved, found.problem) == (approved, problem)


def test_a_draft_does_not_ask_for_a_review(lab):
    lab[0]["user"] = {"username": "ada"}
    lab[0]["merge_requests"] = [item(1, draft=True), item(2)]

    assert [found.number for found in gitlab.to_review(make_config())] == [2]
    assert "reviewer_username=ada" in lab[1][-1]


def test_a_missing_glab_command_is_a_failure(monkeypatch):
    monkeypatch.setenv("PATH", "/no")

    with pytest.raises(SourceError):
        gitlab.ask("user")


# ---------------------------------------------------------------- Linear


def issue(key="ENG-1", **times):
    """Build an issue as Linear gives it."""
    empty = dict.fromkeys(("createdAt", "startedAt", "completedAt"))
    return {
        "identifier": key,
        "title": "The total",
        "url": f"https://linear.app/shop/issue/{key}",
        "state": {"name": "In Progress"},
        "assignee": None,
        "updatedAt": "2026-03-10T08:00:00.000Z",
        **empty,
        **times,
    }


@pytest.fixture
def web(monkeypatch):
    """Give the pages of an answer in sequence, and write down the filters."""
    pages, filters = [], []

    def urlopen(request, timeout):
        filters.append(json.loads(request.data)["variables"]["filter"])
        return io.BytesIO(json.dumps(pages.pop(0)).encode())

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setenv("SPIGOLATURE_LINEAR_TOKEN", "the-token")
    return pages, filters


def page(*issues, more=False):
    """Build a page of issues."""
    return {"data": {"issues": {"pageInfo": {"hasNextPage": more, "endCursor": "x"}, "nodes": list(issues)}}}


def test_an_issue_is_on_each_day_of_a_change(web):
    web[0][:] = [page(issue(createdAt="2026-03-09T08:00:00Z", startedAt="2026-03-10T08:00:00Z"))]

    answer = linear.collect(make_scope(make_config(), "2026-03-09", "2026-03-10"))

    assert [(str(date), card.key) for date, card in answer.records["cards"]] == [
        ("2026-03-09", "ENG-1"),
        ("2026-03-10", "ENG-1"),
    ]


def test_linear_looks_for_the_issues_that_a_text_names(web):
    web[0][:] = [page(), page(issue("ENG-7"))]
    day = Day(dt.date(2026, 3, 10), requests=(make_request(1, "opened", title="ENG-7 and OPS-2"),))

    answer = linear.collect(Scope(make_config(), [day], day.date))

    assert [card.key for _, card in answer.records["cards"]] == ["ENG-7"]
    assert web[1][1] == {
        "or": [
            {"team": {"key": {"eq": "ENG"}}, "number": {"in": [7]}},
            {"team": {"key": {"eq": "OPS"}}, "number": {"in": [2]}},
        ]
    }


def test_every_page_of_linear_counts(web):
    web[0][:] = [page(issue("ENG-1"), more=True), page(issue("ENG-2"))]

    assert [card.key for card in linear.own_cards(make_config())] == ["ENG-1", "ENG-2"]


def test_an_error_in_a_good_answer_is_a_failure(web):
    web[0][:] = [{"errors": [{"message": "bad filter"}]}]

    with pytest.raises(SourceError, match="bad filter"):
        linear.own_cards(make_config())


def test_an_issue_in_progress_tells_when_its_work_started(web):
    web[0][:] = [page(issue(createdAt="2026-03-01T08:00:00Z", startedAt="2026-03-02T08:00:00Z"))]

    (found,) = linear.own_cards(make_config(linear=""))

    assert found.started == dt.datetime(2026, 3, 2, 8, tzinfo=dt.UTC)


def test_the_team_of_linear_is_off_with_no_team(web):
    assert linear.team_cards(make_config(linear="")) == []
    assert web[1] == []
