"""The board of one day."""

from collections import Counter
from collections.abc import Sequence
from itertools import chain

from spigolature.boards import html, parts, trends
from spigolature.boards.parts import Context
from spigolature.days import Day, Request, Session, all_sessions, works
from spigolature.periods import Period
from spigolature.texts import Texts
from spigolature.totals import Totals

COMPARED_DAYS = 8


def subject_rows(subjects: Counter[str]) -> list[str]:
    """Return each subject one time, with its number when it is there more than one time."""
    return [html.text(f"{subject} ×{number}" if number > 1 else subject) for subject, number in subjects.items()]


def commit_list(day: Day, texts: Texts) -> str:
    """Return the closed list of the commits, one group for each repository, the one with more commits first."""
    repos = dict(sorted(works(day).items(), key=lambda item: -len(item[1])))
    names = parts.short_names(repos)
    groups = (html.group(names[repo], subject_rows(subjects)) for repo, subjects in repos.items())
    title = f"{texts.say('commits_title')} ({sum(map(len, repos.values()))})"
    return html.callout("commits", title, list(chain.from_iterable(groups)))


def session_card(sessions: Sequence[Session], texts: Texts) -> str:
    """Return the sessions with the agents."""
    shown = sessions[: parts.ROWS]
    rows = [html.item(html.text(session.title or texts.say("no_title")), session.project) for session in shown]
    title = f"{html.text(texts.say('sessions_title'))} ({len(sessions)})"
    return html.card(title, rows + parts.more(len(sessions), texts))


def session_list(sessions: Sequence[Session], texts: Texts) -> str:
    """Return the closed list of the sessions that the box does not show."""
    hidden = sessions[parts.ROWS :]
    lines = (html.text(f"{session.project} · {session.title or texts.say('no_title')}") for session in hidden)
    return html.callout("sessions", f"{texts.say('sessions_more')} ({len(hidden)})", html.listing(lines))


def two_groups(totals: Totals) -> tuple[list[Request], list[Request]]:
    """Return the merged requests and the other ones. A request is in one group only."""
    merged = totals.did("merged")
    return merged, [request for request in totals.requests if request not in merged]


def facts(totals: Totals, day: Day, texts: Texts) -> str:
    """Return the numbers of the header, without the zeros."""
    numbers = {
        "commits": totals.commits,
        "repos": len(totals.repos),
        "opened": len(totals.did("opened")),
        "sessions": totals.sessions,
    }
    nothing = "" if day.failed or totals.days else texts.say("no_work")
    return parts.counts(numbers, texts) or nothing


def tiles(period: Period, context: Context) -> str:
    """Return the numbers of a day with the days before it. One day is too short for a judgment."""
    history = context.book.history(period, COMPARED_DAYS)
    shown = (trend for trend in trends.trends_of(history, context.texts) if trend.now)
    return html.block(trends.tiles(shown, context.texts, judged=False))


def render(period: Period, context: Context) -> str:
    """Return the board of a day. All the data comes from the day files."""
    texts, totals = context.texts, context.book.totals(period)
    day = context.book.days.get(period.first, Day(period.first))
    alerts = [texts.say("data_missing", source=texts.say(f"source_{name}")) for name in day.failed]
    merged, others = two_groups(totals)
    sessions = all_sessions(day)
    boxes = [
        parts.request_card(texts.say("merged_title"), merged, texts),
        parts.request_card(texts.say("others_title"), others, texts),
        parts.repo_card(totals.repos, texts),
        session_card(sessions, texts),
        parts.usage_card(totals.usage, context),
    ]
    return html.page(
        [
            parts.header(period, facts(totals, day, texts), alerts, context),
            tiles(period, context),
            html.cards(boxes),
            parts.request_list(texts.say("requests_more"), merged[parts.ROWS :] + others[parts.ROWS :]),
            parts.card_list(totals.cards, texts),
            parts.document_list(totals.documents, texts),
            session_list(sessions, texts),
            commit_list(day, texts),
        ]
    )
