"""The groups, and the years side by side."""

import datetime as dt
import re

import pytest
from factories import DATE, make_commit, make_context, make_request, make_usage

from spigolature import config, groups, periods, review
from spigolature.boards import growth, period, report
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


def test_each_group_has_its_report_and_the_first_one_has_everything():
    context = make_context(
        merged(LAST_YEAR, *range(10)),
        merged(DATE, *range(100, 130)),
        merged(dt.date(2026, 3, 9), 5, repo="ada/site"),
        groups=GROUPS,
    )

    pages = report.render_groups(context)

    assert boxes(report.render(context), "PR unite") == [[("2025", "10", "", ""), ("2026", "31", "good", "×3,1")]]
    assert boxes(pages["Lavoro"], "PR unite") == [[("2025", "10", "", ""), ("2026", "30", "good", "×3,0")]]
    assert list(pages) == ["Lavoro", "Personali"]


def test_every_report_links_the_other_ones():
    context = make_context(merged(LAST_YEAR, 1), merged(DATE, 2, repo="ada/site"), groups=GROUPS)

    page = report.render_groups(context)["Personali"]

    [tabs] = re.findall("<nav>(.*?)</nav>", page)
    assert re.findall(r'class="internal-link ?(\w*)" href="Spigolature/boards/(.*?)">(.*?)<', tabs) == [
        ("", "report", "Totale"),
        ("", "report-lavoro", "Lavoro"),
        ("here", "report-personali", "Personali"),
    ]


def test_the_cards_belong_to_the_group_that_names_them():
    day = Day(DATE, cards=(Card("SHOP-1"), Card("HOME-2")), commits=(make_commit("ada/site", "fix SHOP-3"),))
    wanted = {"Lavoro": ("acme", "cards/SHOP"), "Personali": ("*",)}

    books = {name: groups.only(day, name, wanted) for name in wanted}

    assert [card.key for card in books["Lavoro"].cards] == ["SHOP-1", "SHOP-3"]
    assert books["Personali"].cards == ()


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

    assert boxes(page, "AI per PR unita") == [[("2025", "1,00 $", "", ""), ("2026", "2,00 $", "", "")]]


def test_a_cost_and_a_merge_in_different_quarters_give_a_value_to_the_year_only():
    today = dt.date(2026, 6, 1)
    priced = Day(dt.date(2026, 2, 2), usage=(make_usage(cost=6.0),))

    page = report.render(make_context(merged(LAST_YEAR, 1), priced, merged(today, 2, 3), today=today))

    assert boxes(page, "AI per PR unita") == [[("2026", "3,00 $", "", "")]]


def test_a_request_with_no_group_is_not_lost():
    context = make_context(merged(LAST_YEAR, 1), merged(DATE, 2, repo="other/site"), groups=GROUPS)

    assert list(report.render_groups(context)) == ["Lavoro", "Senza gruppo"]


def test_a_year_has_all_its_days_and_the_change_compares_only_the_same_ones():
    later = merged(dt.date(2025, 12, 1), *range(20, 40))
    page = report.render(make_context(merged(LAST_YEAR, *range(10)), later, merged(DATE, *range(100, 115))))

    assert boxes(page, "PR unite") == [[("2025", "30", "", ""), ("2026", "15", "good", "+50%")]]


def test_each_year_has_its_column_and_the_ones_of_its_quarters():
    page = report.render(make_context(merged(LAST_YEAR, 1), merged(dt.date(2025, 12, 1), 2, 3), merged(DATE, 4)))

    assert '<p class="whole"><i style="height:100%" title="3"></i></p>' in page
    assert '<i style="height:50%" title="1"></i><i></i><i></i><i style="height:100%" title="2"></i>' in page


def test_the_tables_count_the_merged_requests_as_the_charts_do():
    opened = Day(dt.date(2026, 3, 9), requests=(make_request(9, "opened"), make_request(8, "reviewed")))
    page = report.render(make_context(merged(LAST_YEAR, 1), opened, merged(DATE, 2, 3)))

    [row] = re.findall(r">2026</a></th>(.*?)</tr>", page)
    assert re.findall(r"<td>(.*?)</td>", row) == ["0", "–", "0", "2", "0", "0", "2"]


def test_every_table_is_in_a_closed_list():
    page = report.render(make_context(merged(LAST_YEAR, 1), merged(DATE, 2)))

    with_table = [line for line in page.splitlines() if "<table>" in line]
    assert page.count("<table>") == 7
    assert [line for line in with_table if not line.startswith("> ")] == []


def test_a_longer_time_to_merge_is_bad():
    old, new = merged(LAST_YEAR, *range(10), hours=2), merged(DATE, *range(100, 110), hours=3)
    page = report.render(make_context(old, new))

    assert boxes(page, "Da apertura a merge") == [[("2025", "2 h", "", ""), ("2026", "3 h", "bad", "+50%")]]


def test_one_year_alone_has_no_comparison():
    assert "Anni e trimestri" not in report.render(make_context(merged(DATE, 1)))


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


# ---------------------------------------------------------------- first sheet


def test_the_first_sheet_has_the_same_tiles_as_the_pages_of_the_last_three_years():
    days = [merged(dt.date(year, 3, 10), year) for year in (2023, 2024, 2025, 2026)]
    context = make_context(*days)

    page = report.render(context)

    years = [periods.of_day("yearly", day.date) for day in days]
    assert [period.tiles(year, context) in page for year in years] == [False, True, True, True]


def test_each_number_has_its_own_scale_in_the_bars():
    page = report.render(make_context(merged(LAST_YEAR, 1, hours=4), merged(DATE, 2, 3, hours=1)))

    bars = re.findall(r'<div><p>((?:<i class="\w+" style="height:\d+%"></i>)+)</p><span>(\d+)</span></div>', page)
    assert [(year, re.findall(r'class="(\w+)" style="height:(\d+)%', found)) for found, year in bars] == [
        ("2025", [("green", "50"), ("yellow", "100")]),
        ("2026", [("green", "100"), ("yellow", "25")]),
    ]


# ---------------------------------------------------------------- highlights


def highlights(page, title):
    """Return the sentences of a box, with no HTML."""
    found = re.findall(rf"<h3>{title}</h3>(.*?)</section>", page)
    rows = [row for box in found for row in re.findall(r'<div class="line">(.*?)</div>', box)]
    return [re.sub(r"<.*?>", "", row) for row in rows]


def test_the_highlights_split_what_goes_better_and_what_goes_worse():
    old, new = merged(LAST_YEAR, *range(10), hours=2), merged(DATE, *range(100, 120), hours=3)

    page = report.render_groups(make_context(old, new, groups=GROUPS))["Lavoro"]

    assert highlights(page, "Che cosa funziona") == ["PR unite: 10 → 20, ×2,0 dal 2025"]
    assert highlights(page, "Da tenere d'occhio") == [
        "Metà dei merge entro: 2 h → 3 h, +50% dal 2025",
        "Una PR su quattro oltre: 2 h → 3 h, +50% dal 2025",
    ]


def test_with_no_groups_the_highlights_are_about_everything():
    page = report.render(make_context(merged(LAST_YEAR, *range(20)), merged(DATE, *range(100, 110))))

    assert highlights(page, "Da tenere d'occhio") == ["PR unite: 20 → 10, −50% dal 2025"]


def test_the_highlights_start_from_the_first_of_the_three_years():
    days = [merged(dt.date(year, 3, 10), *range(year, year + n)) for year, n in ((2024, 10), (2025, 20), (2026, 30))]

    page = report.render(make_context(*days))

    assert highlights(page, "Che cosa funziona") == ["PR unite: 10 → 20 → 30, ×3,0 dal 2024"]


def test_a_number_better_than_the_first_year_and_worse_than_the_last_one_is_to_watch():
    days = [merged(dt.date(year, 3, 10), *range(year, year + n)) for year, n in ((2024, 10), (2025, 40), (2026, 20))]

    page = report.render(make_context(*days))

    assert highlights(page, "Che cosa funziona") == []
    assert highlights(page, "Da tenere d'occhio") == ["PR unite: 10 → 40 → 20, −50% dal 2025"]


def test_the_highlights_show_whole_years_and_compare_the_same_days():
    later = merged(dt.date(2025, 12, 1), *range(20, 40))
    page = report.render(make_context(merged(LAST_YEAR, *range(10)), later, merged(DATE, *range(100, 115))))

    assert highlights(page, "Che cosa funziona") == ["PR unite: 30 → 15, +50% dal 2025"]


def test_a_few_requests_give_no_highlights():
    page = report.render(make_context(merged(LAST_YEAR, 1), merged(DATE, 2, 3, hours=9)))

    assert "Che cosa funziona" not in page
    assert "Da tenere d'occhio" not in page


@pytest.mark.parametrize(("first", "shown"), [(dt.date(2025, 11, 11), True), (dt.date(2025, 11, 12), False)])
def test_the_cost_needs_data_for_all_the_days_that_it_compares(first, shown):
    days = [Day(first, usage=(make_usage(cost=100.0),)), Day(DATE, usage=(make_usage(cost=150.0),))]

    page = report.render(make_context(merged(LAST_YEAR, 1), *days))

    assert ("Costo AI in 60 giorni: 100 $ → 150 $" in highlights(page, "Da tenere d'occhio")) is shown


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
