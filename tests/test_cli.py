import os
import subprocess
import sys
import time

import pytest

from spigolature import state
from spigolature.cli import main


def test_a_run_tells_what_it_did(config_file, capsys):
    assert main(["run", "--config", str(config_file())]) == 0
    assert capsys.readouterr().out == "Letti 7 giorni. File scritti: 21.\n"


def test_the_version_is_the_installed_one(capsys, monkeypatch):
    monkeypatch.setattr("spigolature.cli.version", {"spigolature": "1.2.3"}.get)

    with pytest.raises(SystemExit) as stop:
        main(["--version"])

    assert stop.value.code == 0
    assert capsys.readouterr().out == "spigolature 1.2.3\n"


def test_the_messages_use_the_first_language(config_file, capsys):
    main(["run", "--config", str(config_file(languages='["en", "it"]'))])

    assert capsys.readouterr().out == "Read 7 days. Files written: 21.\n"


def test_a_broken_repository_gives_a_warning_and_the_run_continues(config_file, works, capsys):
    (works / "broken/.git").mkdir(parents=True)

    assert main(["run", "--config", str(config_file())]) == 0
    assert capsys.readouterr().err.startswith(f"Attenzione: git non riesce a leggere {works}/broken.")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"vault": '"/no/such/folder"'}, "la cartella /no/such/folder della voce «vault» non esiste"),
        ({"vault": '"notes"'}, "la cartella notes della voce «vault» non esiste"),
        ({"vault": "7"}, "la voce «vault» della configurazione deve essere un testo"),
        ({"timezone": '"Europe/Roma"'}, "il fuso orario «Europe/Roma» non esiste"),
        ({"timezone": '"../x"'}, "il fuso orario «../x» non esiste"),
        ({"languages": '["it", "xx"]'}, "la lingua «xx» non c'è. Lingue disponibili: en, it."),
        ({"roots": "[]"}, "la voce «git.roots» della configurazione è vuota"),
        ({"roots": '"~/works"'}, "la voce «git.roots» della configurazione deve essere un elenco"),
        ({"authors": '["Ada"]'}, "«Ada» nella voce «git.authors» non è un indirizzo email"),
        ({"extra": "colour = 1"}, "la voce «colour» della configurazione non esiste"),
        ({"exclude": "[]\nroot = []"}, "la voce «git.root» della configurazione non esiste"),
        ({"after": "[refresh]\ninterval = '30'"}, "«30» nella voce «refresh.interval» non è una durata"),
        ({"after": "[refresh]\ndaily = '25:00'"}, "«25:00» nella voce «refresh.daily» non è un orario"),
        (
            {"after": "[refresh]\nhooks = ['vim']"},
            "«vim» non va bene per la voce «refresh.hooks». Valori possibili: claude, omp.",
        ),
        ({"after": "[home]\nboxes = ['news']"}, "«news» non va bene per la voce «home.boxes»"),
        ({"after": "[jira]\nenabled = true"}, "la voce «jira.site» deve essere un indirizzo che inizia con https://"),
        (
            {"after": "[ai]\naccounts = {a = 1}"},
            "la voce «ai.accounts» della configurazione deve essere una tabella di testi",
        ),
        ({"vault": '"x'}, "non è un file TOML valido"),
        (
            {"after": '[github]\nenabled = "yes"'},
            "la voce «github.enabled» della configurazione deve essere true o false",
        ),
        ({"after": "[github]\ntoken = 1"}, "«github.token» non può stare nella configurazione"),
    ],
)
def test_a_wrong_config_stops_before_the_first_write(config_file, vault, capsys, changes, message):
    code = main(["run", "--config", str(config_file(**changes))])

    assert code == 1
    assert message in capsys.readouterr().err.replace("is not a valid TOML file", "non è un file TOML valido")
    assert list(vault.iterdir()) == []


def test_a_source_that_fails_gives_a_warning_with_the_reason(config_file, github, capsys):
    github.fail("own", "To get started with GitHub CLI, please run: gh auth login")

    assert main(["run", "--config", str(config_file(after="[github]\nenabled = true"))]) == 0
    assert capsys.readouterr().err == (
        "Attenzione: GitHub non ha risposto (To get started with GitHub CLI, please run: gh auth login). "
        "I dati già salvati restano.\n"
    )


def test_a_missing_config_tells_where_it_goes(tmp_path, capsys):
    assert main(["run", "--config", str(tmp_path / "none.toml")]) == 1
    assert capsys.readouterr().err == f"Error: the config file {tmp_path}/none.toml does not exist.\n"


def test_a_missing_key_has_its_name_in_the_message(tmp_path, vault, capsys):
    path = tmp_path / "config.toml"
    path.write_text(f'vault = "{vault}"\nlanguages = ["it"]\ntimezone = "UTC"\n[git]\nroots = ["/"]')

    assert main(["run", "--config", str(path)]) == 1
    assert capsys.readouterr().err == "Errore: nella configurazione manca la voce «git.authors».\n"


# ---------------------------------------------------------------- live runs


@pytest.fixture
def live(config_file):
    """Return a function that starts a live run."""
    path = str(config_file())
    return lambda *flags: main(["run", "--live", "--config", path, *flags])


def runs():
    """Return the runs in the log, without their time."""
    path = state.log_path()
    return [line.split(" ", 2)[2] for line in path.read_text().splitlines()] if path.exists() else []


def test_a_live_run_with_new_data_does_nothing(live):
    live("--by", "omp")
    live("--by", "claude")

    assert runs() == ["omp: Letti 7 giorni. File scritti: 21."]


def test_a_live_run_with_old_data_works_again(live):
    live()
    old = time.time() - 601
    os.utime(state.folder() / "last-run", (old, old))

    live()

    assert len(runs()) == 2


def test_force_ignores_the_age_of_the_data(live):
    live()
    live("--force")

    assert len(runs()) == 2


def test_eight_live_runs_together_make_one_scan(config_file):
    command = [sys.executable, "-m", "spigolature", "run", "--live", "--config", str(config_file())]

    for process in [subprocess.Popen(command, stdout=subprocess.DEVNULL) for _ in range(8)]:
        assert process.wait(30) == 0

    assert len(runs()) == 1


def test_a_detached_run_returns_at_once_and_its_scan_works_in_the_background(live):
    live("--detach", "--by", "omp")
    end = time.time() + 20
    while not runs() and time.time() < end:
        time.sleep(0.1)

    assert runs() == ["omp: Letti 7 giorni. File scritti: 21."]


def test_a_live_run_leaves_out_the_slow_sources(config_file, monkeypatch):
    asked = []
    monkeypatch.setattr("spigolature.sources.agents.changed_files", lambda root, since: asked.append(root) or [])
    path = str(config_file(after="[ai]\nsources = ['claude', 'omp']"))

    main(["run", "--live", "--config", path])
    assert asked == []

    main(["run", "--config", path])
    assert len(asked) == 2
