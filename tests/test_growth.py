"""The groups, and the years side by side."""

import datetime as dt
import re

import pytest
from factories import DATE, make_context, make_request, make_usage

from spigolature import config, groups, periods, review
from spigolature.boards import growth, report
from spigolature.days import Card, Day
from spigolature.errors import UserError

GROUPS = {"Lavoro": ("acme",), "Personali": ("ada",)}
LAST_YEAR = dt.date(2025, 3, 10)


def merged(date, *numbers, repo="acme/shop", hours=2):
    """Build a day with some merged requests."""
    return Day(date, requests=tuple(make_request(number, "merged", repo=repo, hours=hours) for number in numbers))


def boxes(page, title):
    """Return the texts under the columns of every chart with a title."""
    found = re.findall(rf"<h3>{title}</h3>(.*?)</section>", page)
    return [
        re.findall(r"<span>(\d+)</span><b>(.*?)</b>(?:<small class=\"(\w*)\">(.*?)</small>)?", box) for box in found
    ]


# ---------------------------------------------------------------- groups


@pytest.mark.parametrize(
    ("name", "group"),
    [
        ("acme/shop", "Lavoro"),
        ("Acme/Shop", "Lavoro"),
        ("acme", "Lavoro"),
        ("acme-old/shop", ""),
        ("ada/site", "Personali"),
        ("", ""),
    ],
)
def test_a_name_is_in_the_group_of_its_owner(name, group):
    assert groups.group_of(name, GROUPS) == group


def test_the_first_group_wins_and_a_star_takes_the_others():
    wanted = {"Lavoro": ("acme/*",), "Personali": ("*",)}

    assert [groups.group_of(name, wanted) for name in ("acme/shop", "ada/site")] == ["Lavoro", "Personali"]


def test_the_ai_usage_belongs_to_the_folder_of_its_project():
    day = Day(DATE, usage=(make_usage(area="acme", project="shop", cost=2.0), make_usage(area="", project="acme")))

    assert len(groups.only(day, "Lavoro", GROUPS).usage) == 2


def test_the_config_reads_the_groups_in_their_order(config_file):
    path = config_file(after='[groups]\nLavoro = ["acme", "acme-labs"]\n"I miei" = ["*"]')

    assert list(config.load(path).groups.items()) == [("Lavoro", ("acme", "acme-labs")), ("I miei", ("*",))]


@pytest.mark.parametrize("value", ['"acme"', "[]", "[1]"])
def test_a_group_that_is_not_a_list_of_texts_stops_the_config(config_file, value):
    with pytest.raises(UserError) as error:
        config.load(config_file(after=f"[groups]\nLavoro = {value}"))

    assert error.value.key == "config_not_lists"


# ---------------------------------------------------------------- years


def test_each_group_has_its_charts_and_the_total_is_the_last():
    context = make_context(
        merged(LAST_YEAR, *range(10)),
        merged(DATE, *range(100, 130)),
        merged(dt.date(2026, 3, 9), 5, repo="ada/site"),
        groups=GROUPS,
    )

    page = report.render(context)

    assert re.findall(r"<h2>(Lavoro|Personali|Totale)</h2>", page) == ["Lavoro", "Personali", "Totale"]
    assert boxes(page, "PR unite") == [
        [("2025", "10", "", ""), ("2026", "30", "good", "×3,0")],
        [("2026", "1", "", "")],
        [("2025", "10", "", ""), ("2026", "31", "good", "×3,1")],
    ]


@pytest.mark.parametrize(("before", "shown"), [(9, ""), (10, "+20%")])
def test_a_change_from_a_few_requests_is_only_chance(before, shown):
    now = {9: 20, 10: 12}[before]
    page = report.render(make_context(merged(LAST_YEAR, *range(before)), merged(DATE, *range(100, 100 + now))))

    assert boxes(page, "PR unite")[0][1][3] == shown


def test_a_cost_that_started_later_in_the_year_before_has_no_change():
    priced = Day(dt.date(2025, 7, 1), usage=(make_usage(),), requests=(make_request(50, "merged"),))
    now = merged(DATE, *range(100, 110))
    days = (merged(LAST_YEAR, *range(10)), priced, Day(DATE, requests=now.requests, usage=(make_usage(cost=20.0),)))

    page = report.render(make_context(*days))

    assert boxes(page, "AI per PR unita") == [[("2025", "–", "", ""), ("2026", "2,00 $", "", "")]]


def test_a_cost_and_a_merge_in_different_quarters_give_a_value_to_the_year_only():
    today = dt.date(2026, 6, 1)
    priced = Day(dt.date(2026, 2, 2), usage=(make_usage(cost=6.0),))

    page = report.render(make_context(merged(LAST_YEAR, 1), priced, merged(today, 2, 3), today=today))

    assert boxes(page, "AI per PR unita") == [[("2026", "3,00 $", "", "")]]


def test_a_request_with_no_group_is_not_lost():
    page = report.render(make_context(merged(LAST_YEAR, 1), merged(DATE, 2, repo="other/site"), groups=GROUPS))

    assert re.findall(r"<h2>(Lavoro|Personali|Senza gruppo|Totale)</h2>", page) == ["Lavoro", "Senza gruppo", "Totale"]


def test_the_years_stop_at_the_same_day_and_the_columns_do_not():
    page = report.render(make_context(merged(LAST_YEAR, 1), merged(dt.date(2025, 12, 1), 2, 3), merged(DATE, 4)))

    assert boxes(page, "PR unite") == [[("2025", "1", "", ""), ("2026", "1", "", "")]]
    assert '<i style="height:50%" title="1"></i><i></i><i></i><i style="height:100%" title="2"></i>' in page


def test_a_longer_time_to_merge_is_bad():
    old, new = merged(LAST_YEAR, *range(10), hours=2), merged(DATE, *range(100, 110), hours=3)
    page = report.render(make_context(old, new))

    assert boxes(page, "Da apertura a merge") == [[("2025", "2 h", "", ""), ("2026", "3 h", "bad", "+50%")]]


def test_one_year_alone_has_no_comparison():
    assert "Anni a confronto" not in report.render(make_context(merged(DATE, 1)))


def test_a_vault_with_no_work_has_a_report():
    assert "Report del lavoro" in report.render(make_context())


def test_only_the_last_four_years_are_in_the_comparison():
    days = [merged(dt.date(year, 3, 10), year) for year in (2021, 2022, 2023, 2024, 2025, 2026)]

    [years] = boxes(report.render(make_context(*days)), "PR unite")
    assert [year for year, *_ in years] == ["2023", "2024", "2025", "2026"]


@pytest.mark.parametrize(("number", "shown"), [(49, False), (50, True)])
def test_a_day_with_very_many_cards_has_a_note(number, shown):
    cards = tuple(Card(f"SHOP-{key}") for key in range(1, number + 1))
    page = report.render(make_context(merged(LAST_YEAR, 1), Day(DATE, cards=cards)))

    assert (f"Card: {number} nel solo 10 marzo 2026" in page) is shown


def test_the_page_tells_from_which_day_the_cost_has_data():
    page = report.render(make_context(merged(LAST_YEAR, 1), Day(DATE, usage=(make_usage(),))))

    assert "I dati sul costo dell'AI partono da martedì 10 marzo 2026." in page
    assert boxes(page, "AI a listino") == [[("2026", "1,00 $", "", "")]]


# ---------------------------------------------------------------- review


def test_the_review_of_a_year_gets_the_numbers_of_each_group():
    context = make_context(merged(LAST_YEAR, 1), merged(DATE, 2, 3), groups=GROUPS)

    digest = review.digest(periods.of_day("yearly", DATE), context)

    assert "- Lavoro, PR unite: 2025 1, 2026 2\n" in digest


def test_the_review_of_a_year_that_ended_has_its_whole_year():
    context = make_context(merged(LAST_YEAR, 1), merged(dt.date(2025, 12, 1), 2), today=dt.date(2026, 1, 2))

    assert "Totale, PR unite: 2025 2" in growth.lines(periods.of_day("yearly", LAST_YEAR), context)


def test_the_review_of_a_quarter_does_not_compare_the_years():
    assert growth.lines(periods.of_day("quarterly", DATE), make_context(merged(DATE, 1))) == []
