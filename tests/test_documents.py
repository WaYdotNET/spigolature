import datetime as dt

import pytest
from factories import make_config, make_scope

from spigolature.config import DocumentsConfig
from spigolature.days import Document
from spigolature.sources import documents


@pytest.fixture
def read(vault):
    """Return a function that writes a note and reads the documents."""

    def start(name, text):
        path = vault / "plans" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        settings = make_config(vault=vault, documents=DocumentsConfig((vault / "plans",), "type", "status"))
        answer = documents.collect(make_scope(settings, "2026-03-10"))
        assert path.read_text() == text
        return answer.records["documents"]

    return start


SPEC = "---\ntype: spec\nstatus: draft   # not ready\n---\ntype: no"


def test_a_document_has_the_day_of_its_name(read):
    found = read("2026-03-10-new-page.md", SPEC)

    assert found == [(dt.date(2026, 3, 10), Document("plans/2026-03-10-new-page", "spec", "draft"))]


def test_a_document_can_have_its_day_in_a_property(read):
    assert read("page.md", '---\ntype: "plan"\ndate: 2026-03-09\n---\n')[0][0] == dt.date(2026, 3, 9)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("2026-03-10-a.md", "type: spec"),
        ("2026-03-10-a.md", "---\nstatus: draft\n---\n"),
        ("a.md", SPEC),
        ("2026-13-45-a.md", SPEC),
        (".hidden/2026-03-10-a.md", SPEC),
    ],
)
def test_a_note_with_no_type_or_no_day_is_not_a_document(read, name, text):
    assert read(name, text) == []
