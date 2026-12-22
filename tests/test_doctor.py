import pytest
from conftest import Repo

from spigolature import obsidian
from spigolature.cli import main
from spigolature.triggers import launchd, systemd


@pytest.fixture(autouse=True)
def no_system(monkeypatch):
    """Say that the system has no job."""
    for module in (launchd, systemd):
        monkeypatch.setattr(module, "system", lambda *command: False)


def doctor(path, capsys):
    """Run the checks and return the exit code and the lines."""
    capsys.readouterr()
    return main(["doctor", "--config", str(path)]), capsys.readouterr().out.splitlines()


def test_everything_is_good_after_the_style_and_a_run(config_file, works, vault, capsys):
    Repo(works / "app")
    path = config_file()
    obsidian.install_style(vault)
    main(["run", "--config", str(path)])

    code, lines = doctor(path, capsys)

    assert code == 0
    assert all(line.startswith("✓") for line in lines)


def test_each_problem_has_its_line(config_file, vault, capsys):
    path = config_file(after="[refresh]\ndaily = '08:30'\nhooks = ['omp']")

    code, lines = doctor(path, capsys)

    assert code == 1
    assert [line for line in lines if line.startswith("✗")] == [
        "✗ stile spigolature.css installato, aggiornato e acceso",
        "✗ git: 0 repository",
        "✗ lettura giornaliera: spento",
        "✗ hook di omp: spento",
        "✗ Nessuna lettura finora.",
    ]
