"""The live data and the home."""

import datetime as dt
import json
from html import unescape

import pytest
from conftest import NOW
from factories import (
    DATE,
    ITALIAN,
    ROME,
    make_commit,
    make_context,
    make_request,
    make_reviewed,
    make_session,
    make_usage,
)

from spigolature import live
from spigolature.boards import home
from spigolature.boards.home import Home
from spigolature.config import BOXES
from spigolature.days import Day, Document
from spigolature.errors import SourceError
from spigolature.live import OpenCard, OpenRequest, OpenSession, Part

MOMENT = dt.datetime.fromisoformat(NOW)
YESTERDAY = DATE - dt.timedelta(days=1)


def days_ago(number):
    """Return a moment before now."""
    return MOMENT - dt.timedelta(days=number)


def open_request(number=1, opened=3, updated=1, waits=None, **changes):
    """Build an open request. `waits` is the number of days of its wait, when it is known."""
    values = {"repo": "team/shop", "title": f"title {number}", "url": f"https://example.com/{number}", "author": "bob"}
    since = None if waits is None else days_ago(waits)
    return OpenRequest(
        number=number, opened=days_ago(opened), updated=days_ago(updated), since=since, **{**values, **changes}
    )


def open_card(person="Bob", updated=1, key="SHOP-1", started=None):
    """Build a card in progress. `started` is the number of days from its start, when the source tells it."""
    start = None if started is None else days_ago(started)
    return OpenCard(key, f"The work of {key}", "In Progress", "https://example.com/c", person, days_ago(updated), start)


def open_session(title="write the page", ending="stopped", hours=5, number=1):
    """Build a session of an agent."""
    return OpenSession("claude", f"s{number}", "app", title, ending, MOMENT - dt.timedelta(hours=hours))


def row(title, note, width, wait):
    """Return the end of a row with a known wait."""
    return f'{title}</a><small>{note}</small><b>{wait}</b><i style="width:{width}"></i></div>'


def render(boxes, records=None, *days):
    """Render a home with some live data."""
    parts = {("github", box): Part(MOMENT, found) for box, found in (records or {}).items()}
    return home.render(boxes, Home(make_context(*days), parts, MOMENT))


@pytest.mark.parametrize(
    ("ending", "hours", "waits"),
    [
        ("question", 72, True),
        ("question", 72.1, False),
        ("stopped", 72, True),
        ("finished", 24, True),
        ("finished", 24.1, False),
        ("no_answer", 0.1, False),
        ("no_answer", 0.2, True),
        ("finished", -0.1, True),
        ("working", 5, False),
    ],
)
def test_how_long_a_session_waits(ending, hours, waits):
    assert open_session(ending=ending, hours=hours).waits(MOMENT) is waits


def test_the_sessions_that_wait_start_with_the_questions():
    found = [open_session("the end", "finished", 1), open_session("a choice", "question", 9)]

    page = render(["sessions"], {"sessions": found})

    assert "<b>2</b><span>Sessioni che aspettano te</span>" in page
    assert "<span>a choice</span><small>app · Claude Code · domanda aperta · alle 09:00</small>" in page
    assert page.index("a choice") < page.index("the end")


def test_two_sessions_with_the_same_title_count_one_time_with_the_last_one():
    found = [open_session("same", "finished", 1, number=1), open_session("same", "stopped", 9, number=2)]

    page = render(["sessions"], {"sessions": found})

    assert page.count("<span>same</span>") == 1
    assert "turno finito · alle 17:00" in page


def test_a_stop_does_not_wait_when_a_newer_session_works_on_the_same():
    found = [open_session("same", "stopped", 2, number=1), open_session("same", "working", 1, number=2)]

    assert "same" not in render(["sessions"], {"sessions": found})


def test_a_session_has_its_hour_and_no_bar():
    page = render(["sessions"], {"sessions": [open_session()]})

    assert "<span>write the page</span><small>app · Claude Code · interrotta · alle 13:00</small></div>" in page


def test_a_session_of_another_day_has_its_day():
    page = render(["sessions"], {"sessions": [open_session(hours=20)]})

    assert "interrotta · il 09/03 alle 22:00" in page


def test_the_row_of_a_session_does_not_change_with_the_clock():
    parts = {("claude", "sessions"): Part(MOMENT, [open_session()])}
    now, later = (Home(make_context(), parts, moment) for moment in (MOMENT, MOMENT + dt.timedelta(hours=1)))

    assert home.render(["sessions"], now) == home.render(["sessions"], later)


def test_two_sessions_with_no_title_stay_separate():
    found = [open_session("", number=1), open_session("", number=2)]

    assert render(["sessions"], {"sessions": found}).count("<span>senza titolo</span>") == 2


@pytest.mark.parametrize(
    ("changes", "step"),
    [
        ({"approved": True}, "ready"),
        ({"approved": True, "problem": "conflict"}, "broken"),
        ({"approved": True, "checks_run": True}, "waiting"),
        ({"approved": True, "draft": True}, "draft"),
        ({"approved": True, "updated": 31}, "ready"),
        ({"updated": 31}, "stale"),
        ({"updated": 30}, "waiting"),
        ({"problem": "checks"}, "broken"),
        ({}, "waiting"),
        ({"nobody_asked": True}, "ask"),
        ({"nobody_asked": True, "approved": True, "checks_run": True}, "waiting"),
        ({"nobody_asked": True, "problem": "checks"}, "broken"),
        ({"nobody_asked": True, "updated": 31}, "stale"),
    ],
)
def test_what_a_request_needs_to_go_on(changes, step):
    assert open_request(**changes).step(MOMENT) == step


def test_the_longest_wait_is_first_and_the_reviews_of_the_team_are_only_a_number():
    found = [open_request(1, 60, waits=3), open_request(2, 9, waits=9), open_request(3, 20, for_team=True)]

    page = render(["reviews"], {"reviews": found})

    assert page.index("title 2") < page.index("title 1")
    assert "title 3" not in page
    assert "<b>2</b><span>Review da fare</span><small>chieste a te, altre 1 al team</small>" in page


def test_a_review_with_no_news_for_two_weeks_does_not_wait():
    assert "title 1" not in render(["reviews"], {"reviews": [open_request(1, 40, 15)]})


def test_the_requests_to_merge_and_to_repair():
    found = [open_request(1, approved=True, waits=2), open_request(2, problem="checks", waits=0)]

    page = render(["changes"], {"open": found})

    assert row("title 1", "shop#1", "7%", "2 g") in page
    assert 'title 2</a><small title="check rossi · shop#2">check rossi · shop#2</small><b>oggi</b>' in page
    assert page.index("Tocca a te") < page.index("title 1") < page.index("title 2")
    assert "Tocca ad altri" not in page


def test_a_request_that_waits_for_a_review_is_the_turn_of_others():
    found = [open_request(1, approved=True, waits=8), open_request(2, waits=4), open_request(3, waits=2)]

    page = render(["changes"], {"open": found})

    assert page.index("title 1") < page.index("Tocca ad altri") < page.index("title 2") < page.index("title 3")
    assert row("title 2", "shop#2", "13%", "4 g") in page


@pytest.mark.parametrize(
    ("red", "note", "hint"),
    [
        ((), "check rossi · shop#1", "check rossi · shop#1"),
        (("ci/shop/lint",), "lint · shop#1", "ci/shop/lint · shop#1"),
        (("unit-test", "ci/lint", "ci/docs"), "unit-test +2 · shop#1", "unit-test, ci/lint, ci/docs · shop#1"),
        (("test (a/b)",), "test (a/b) · shop#1", "test (a/b) · shop#1"),
        (("ci (3.15) / e2e",), "e2e · shop#1", "ci (3.15) / e2e · shop#1"),
        (('<b>"x"',), '&lt;b&gt;"x" · shop#1', "&lt;b&gt;&quot;x&quot; · shop#1"),
    ],
    ids=["not known", "one", "more", "a slash in the parentheses", "a slash after them", "signs of HTML"],
)
def test_a_request_to_repair_says_which_check_is_red(red, note, hint):
    page = render(["changes"], {"open": [open_request(1, problem="checks", red=red)]})

    assert f'<small title="{hint}">{note}</small>' in page


def test_a_request_that_nobody_was_asked_to_review_is_the_turn_of_the_user():
    found = [open_request(1, waits=2, nobody_asked=True), open_request(2, waits=3)]

    page = render(["changes"], {"open": found})

    assert (
        page.index("Review da chiedere") < page.index("title 1") < page.index("Tocca ad altri") < page.index("title 2")
    )


def test_a_request_that_waits_for_a_review_is_not_to_repair():
    found = [open_request(1, nobody_asked=True), open_request(2), open_request(3, problem="checks")]

    assert "<b>1</b><span>PR da sistemare</span>" in render(["changes"], {"open": found})


def test_a_very_long_wait_has_a_full_bar_and_does_not_change_the_others():
    found = [open_request(1, approved=True, waits=800), open_request(2, approved=True, waits=15)]

    page = render(["changes"], {"open": found})

    assert row("title 1", "shop#1", "100%", "800 g") in page
    assert row("title 2", "shop#2", "50%", "15 g") in page


def test_a_wait_with_no_start_is_last_and_has_no_time_and_no_bar():
    found = [open_request(1, 90, problem="conflict"), open_request(2, 5, problem="changes", waits=1)]

    page = render(["changes"], {"open": found})

    assert page.index("title 2") < page.index("title 1")
    assert 'title 1</a><small title="conflitto · shop#1">conflitto · shop#1</small></div>' in page


def test_an_approved_request_with_checks_that_run_waits_for_them():
    page = render(["changes"], {"open": [open_request(1, approved=True, checks_run=True)]})

    assert page.index("Tocca ad altri") < page.index("title 1")
    assert "title 1</a><small>shop#1 · approvata, check in corso</small></div>" in page


def test_drafts_and_requests_with_no_news_are_not_in_the_waits():
    found = [open_request(1, draft=True, waits=1), open_request(2, updated=31, waits=31)]

    page = render(["changes"], {"open": found})

    assert "Dove è fermo il lavoro" not in page
    assert ">PR ferme</a>" in page


STALE_SEARCH = (
    "https://github.com/pulls?q=is%3Aopen+is%3Apr+author%3A%40me+archived%3Afalse+draft%3Afalse"
    "+updated%3A%3C%3D2026-02-07T17%3A00%3A00Z+sort%3Aupdated-asc"
)


def test_the_change_of_the_clock_does_not_move_the_limit_of_the_news():
    after_the_change = dt.datetime(2026, 11, 10, 18, tzinfo=ROME)

    assert live.stale_limit(after_the_change) == dt.datetime(2026, 10, 10, 17, tzinfo=dt.UTC)


def test_the_requests_with_no_news_open_a_search_of_github():
    page = render(["changes"], {"open": [open_request(1, updated=31)]})

    assert f'<b>1</b><span><a class="external-link" href="{STALE_SEARCH}"' in page
    assert ">PR ferme</a></span><small>nessuna novità da oltre 30 giorni</small>" in page


def test_the_hint_of_the_search_says_why_github_shows_some_more():
    page = render(["changes"], {"open": [open_request(1, updated=31)]})

    assert 'title="Aprile su GitHub, dalla più vecchia. L\'elenco comprende anche quelle approvate."' in unescape(page)


def test_with_gitlab_too_the_hint_says_that_the_search_has_only_github():
    parts = {("github", "open"): Part(MOMENT, [open_request(1, updated=31)]), ("gitlab", "open"): Part(MOMENT, [])}

    page = home.render(["changes"], Home(make_context(), parts, MOMENT))

    assert "Quelle di GitLab non ci sono." in page


def test_with_only_gitlab_there_is_no_search():
    parts = {("gitlab", "open"): Part(MOMENT, [open_request(1, updated=31)])}

    page = home.render(["changes"], Home(make_context(), parts, MOMENT))

    assert "<span>PR ferme</span>" in page


def test_each_kind_shows_its_first_rows_and_how_many_are_hidden():
    broken = [open_request(number, problem="checks", waits=number) for number in range(1, 6)]
    waiting = [open_request(number, waits=number) for number in range(11, 18)]

    page = render(["reviews", "changes"], {"open": broken + waiting, "reviews": [open_request(20, waits=0)]})

    assert page.index("title 5<") < page.index("title 3<") < page.index("title 17<") < page.index("title 13<")
    assert "title 2<" not in page
    assert "title 12<" not in page
    assert page.count("<p>altre 2</p>") == 2


def test_the_waits_are_one_box_in_the_place_of_the_first_kind():
    records = {"sessions": [open_session()], "cards": [open_card()], "open": [open_request(approved=True, waits=1)]}

    page = render(["sessions", "cards", "changes"], records)

    assert page.count("Dove è fermo il lavoro") == 1
    assert page.index("write the page") < page.index("title 1") < page.index("The work of SHOP-1")


def test_an_empty_home_has_no_empty_box():
    assert render(BOXES).count('<div class="spigo">') == 1


def test_the_order_of_the_boxes_is_the_one_of_the_config():
    days = [Day(YESTERDAY, commits=(make_commit(date=YESTERDAY),), usage=(make_usage(),))]

    first, second = (render(boxes, None, *days) for boxes in (["ai", "last_day"], ["last_day", "ai"]))

    assert first.index("di listino") < first.index("per lo stand-up")
    assert second.index("di listino") > second.index("per lo stand-up")


def test_the_last_day_is_the_last_one_with_work():
    friday = dt.date(2026, 3, 6)
    work = Day(
        friday, commits=(make_commit(date=friday),), requests=(make_request(4, "merged"),), sessions=(make_session(),)
    )

    page = render(["last_day"], None, work, Day(YESTERDAY))

    assert "venerdì 6</a> · per lo stand-up" in page
    assert "<p>1 commit · 1 PR unita · 1 sessione AI</p>" in page


def work_days_ago(number, subject="add a page"):
    """Build a day of the past with one commit."""
    date = DATE - dt.timedelta(days=number)
    return Day(date, commits=(make_commit(subject=subject, date=date),))


NO_TRACE = "<small>1 senza tracce di lavoro in 14 giorni</small>"


def test_a_card_that_no_text_names_has_no_trace():
    page = render(["cards"], {"cards": [open_card()]}, work_days_ago(1))

    assert f"<b>1</b><span>Card in corso</span>{NO_TRACE}" in page
    assert "<small>SHOP-1 · In Progress · 1 g · senza tracce</small>" in page


@pytest.mark.parametrize(
    "day",
    [
        work_days_ago(0, "SHOP-1 fix"),
        work_days_ago(13, "fix(SHOP-1): the total"),
        work_days_ago(1, "fix(shop-1): the total"),
        Day(YESTERDAY, requests=(make_request(1, "reviewed", title="SHOP-1 fix"),)),
        Day(YESTERDAY, sessions=(make_session("SHOP-1 fix"),)),
    ],
    ids=["commit", "the first of the days", "small letters", "request", "session"],
)
def test_a_text_of_the_last_days_with_the_key_is_a_trace(day):
    assert "senza tracce" not in render(["cards"], {"cards": [open_card()]}, day)


@pytest.mark.parametrize(
    "day", [work_days_ago(14, "SHOP-1 fix"), work_days_ago(1, "SHOP-12 fix")], ids=["too old", "a longer key"]
)
def test_what_is_not_a_trace(day):
    assert NO_TRACE in render(["cards"], {"cards": [open_card()]}, day)


def test_an_open_request_with_the_key_is_a_trace():
    records = {"cards": [open_card()], "open": [open_request(1, updated=60, title="SHOP-1: the total")]}

    assert "senza tracce" not in render(["cards"], records)


@pytest.mark.parametrize(("started", "is_counted"), [(13, False), (14, True), (None, True)])
def test_a_new_card_can_have_no_trace(started, is_counted):
    page = render(["cards"], {"cards": [open_card(started=started)]}, work_days_ago(1))

    assert (NO_TRACE in page) is is_counted


def test_the_cards_with_no_trace_come_first_and_the_oldest_change_before():
    found = [open_card(key=f"SHOP-{number}", updated=age) for number, age in ((1, 1), (2, 3), (3, 2), (4, 9))]

    page = render(["cards"], {"cards": found}, work_days_ago(1, "SHOP-1 and SHOP-2"))

    keys = ["SHOP-4 ·", "SHOP-3 ·", "SHOP-1 ·", "SHOP-2 ·"]
    assert sorted(keys, key=page.index) == keys


def test_with_no_source_of_traces_the_cards_keep_the_date_of_their_last_change():
    page = render(["cards"], {"cards": [open_card(updated=15), open_card(key="SHOP-2", updated=2)]})

    assert "<small>1 ferme da oltre 14 giorni</small>" in page
    assert "senza tracce" not in page


def test_the_team_shows_the_cards_of_each_person():
    page = render(["team"], {"team": [open_card("Bob"), open_card("Bob"), open_card("")]})

    assert "Team: 3 card in corso" in page
    assert '<span>Bob</span><i style="width:100%"></i><b>2</b>' in page
    assert "<span>senza assegnatario</span>" in page


def test_the_documents_in_progress():
    found = (
        Document("p/2026-03-09-new-page", "plan", "in-progress"),
        Document("p/2026-03-09-old", "spec", "implemented"),
    )

    page = render(["documents"], None, Day(YESTERDAY, documents=found))

    assert "1 documenti in corso" in page
    assert ">new page</a><small>plan</small>" in page
    assert "old" not in page


def test_the_map_has_a_hint_and_no_link_for_each_day_with_data():
    page = render(["year"], None, Day(YESTERDAY, commits=(make_commit(date=YESTERDAY),)))

    assert "1 giorni di lavoro nel 2026" in page
    assert page.count('<i class="l1" title="09/03: 1 tra commit e PR"></i>') == 1
    assert page.count("<i></i>") == 364


def test_the_trends_compare_the_last_seven_days_with_the_weeks_before():
    days = [
        Day(date, requests=tuple(make_request(100 * week + number, "merged") for number in range(count)))
        for week, count in ((0, 4), (1, 2), (2, 2))
        for date in [YESTERDAY - dt.timedelta(days=7 * week)]
    ]

    assert '<b>4</b><span>PR unite</span><small class="good">↑ di solito 1</small>' in render(["trends"], None, *days)


def test_the_merged_requests_say_how_many_were_opened():
    both, only_opened = make_request(1, "opened", "merged"), make_request(2, "opened")

    page = render(["trends"], None, Day(YESTERDAY, requests=(both, only_opened)))

    assert "<b>1</b><span>PR unite</span><small>2 aperte</small>" in page


def test_one_opened_request_has_a_singular_note():
    page = render(["trends"], None, Day(YESTERDAY, requests=(make_request(1, "opened", "merged"),)))

    assert "<span>PR unite</span><small>1 aperta</small>" in page


def test_with_no_opened_request_the_merged_ones_have_no_note():
    page = render(["trends"], None, Day(YESTERDAY, requests=(make_request(1, "merged"),)))

    assert "<span>PR unite</span></div>" in page


def test_the_home_shows_the_two_parts_of_the_time_to_merge():
    now = Day(YESTERDAY, requests=(make_reviewed(1, wait=6, after=1), make_request(2, "merged")))
    before = Day(YESTERDAY - dt.timedelta(days=7), requests=(make_reviewed(3, wait=3, after=2),))

    page = render(["trends"], None, now, before)

    wait = '<b>6 h</b><span>alla prima review</span><small class="bad">↑ di solito 3 h</small>'
    after = '<b>1 h</b><span>da review a merge</span><small class="good">↓ di solito 2 h</small>'
    assert f"{wait}<small>1 di 2 PR</small>" in page
    assert f"{after}<small>1 di 2 PR</small>" in page
    assert "da apertura a merge" not in page


def test_a_week_with_no_review_has_no_value_and_does_not_change_the_usual_one():
    now = Day(YESTERDAY, requests=(make_reviewed(1, wait=4, after=1),))
    no_review = Day(YESTERDAY - dt.timedelta(days=7), requests=(make_request(2, "merged"),))
    before = Day(YESTERDAY - dt.timedelta(days=14), requests=(make_reviewed(3, wait=2, after=1),))

    page = render(["trends"], None, now, no_review, before)

    assert 'alla prima review</span><small class="bad">↑ di solito 2 h</small>' in page
    assert '<i style="height:3%" title="–"></i>' in page


def test_with_no_review_at_all_the_home_keeps_the_time_to_merge():
    page = render(["trends"], None, Day(YESTERDAY, requests=(make_request(1, "merged"),)))

    assert "da apertura a merge" in page
    assert "alla prima review" not in page


def test_the_ranking_compares_the_last_thirty_days_with_the_thirty_before():
    usage = {1: 2, 30: 2, 31: 1, 60: 1, 61: 9}
    days = [
        Day(date, usage=(make_usage(input=number * 1000, output=0, cache_read=0, cache_write=0),))
        for ago, number in usage.items()
        for date in [DATE - dt.timedelta(days=ago)]
    ]

    assert "<b>4,0 mila</b><small>×2,0</small>" in render(["ai"], None, *days)


# ---------------------------------------------------------------- cache

KEY = ("github", "open")


def test_the_cache_gives_back_the_same_data(tmp_path):
    data = {
        KEY: Part(MOMENT, [open_request(waits=2, red=("lint", "unit-test"))]),
        ("jira", "cards"): Part(MOMENT, [open_card()], failed=True),
        ("claude", "sessions"): Part(MOMENT, [open_session()]),
    }

    live.save(tmp_path / "live.json", data)

    assert live.load(tmp_path / "live.json") == data


def test_a_cache_of_the_version_before_has_no_start(tmp_path):
    path = tmp_path / "live.json"
    live.save(path, {KEY: Part(MOMENT, [open_request()])})
    saved = json.loads(path.read_text())
    del saved[0]["records"][0]["since"]
    path.write_text(json.dumps(saved))

    assert live.load(path) == {KEY: Part(MOMENT, [open_request()])}


@pytest.mark.parametrize("text", ["", "{", "[1]", '[{"source": "x"}]'])
def test_a_broken_cache_is_empty(tmp_path, text):
    (tmp_path / "live.json").write_text(text)

    assert live.load(tmp_path / "live.json") == {}


def test_a_source_that_fails_keeps_its_last_good_answer_and_the_home_says_it():
    old = {KEY: Part(days_ago(1), [open_request()])}

    new = live.refresh(old, {KEY: SourceError("no network")}, MOMENT)

    assert new == {KEY: Part(days_ago(1), [open_request()], failed=True)}
    page = home.render(["changes"], Home(make_context(), new, MOMENT))
    assert "GitHub non risponde: vedi gli ultimi dati buoni." in page
    assert "dati del 09/03 alle 18:00" in page


def after(old, new):
    """Return the request after a scan that comes after another one."""
    return live.refresh({KEY: Part(days_ago(1), [old])}, {KEY: [new]}, MOMENT)[KEY].records[0]


def test_a_known_conflict_stays_while_the_source_does_not_know_it():
    old = open_request(1, problem="conflict")

    found = after(old, open_request(1, approved=True, waits=2, conflict_unknown=True))

    assert (found.problem, found.since, found.step(MOMENT)) == ("conflict", None, "broken")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (open_request(1, problem="conflict"), open_request(1, approved=True)),
        (open_request(1, problem="checks"), open_request(1, approved=True, conflict_unknown=True)),
        (open_request(2, problem="conflict"), open_request(1, approved=True, conflict_unknown=True)),
    ],
    ids=["the conflict ended", "it had no conflict", "another request"],
)
def test_a_conflict_does_not_come_back(old, new):
    assert after(old, new) == new


def test_the_words_of_the_live_data_are_in_the_language_files():
    keys = [f"problem_{name}" for name in (live.CONFLICT, live.CHANGES, live.CHECKS)]
    keys += [f"ending_{ending}" for ending in live.ENDINGS]

    assert all(key in ITALIAN.words for key in keys)
