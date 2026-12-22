import pytest

from spigolature.cli import main


def test_a_run_tells_what_it_did(config_file, capsys):
    assert main(["run", "--config", str(config_file())]) == 0
    assert capsys.readouterr().out == "Letti 7 giorni da 0 repository. File scritti: 14.\n"


def test_the_messages_use_the_first_language(config_file, capsys):
    main(["run", "--config", str(config_file(languages='["en", "it"]'))])

    assert capsys.readouterr().out == "Read 7 days from 0 repositories. Files written: 14.\n"


def test_a_broken_repository_gives_a_warning_and_the_run_continues(config_file, works, capsys):
    (works / "broken/.git").mkdir(parents=True)

    assert main(["run", "--config", str(config_file())]) == 0
    assert capsys.readouterr().err.startswith(f"Attenzione: git non riesce a leggere {works}/broken.")


@pytest.mark.parametrize(("changes", "message"), [
    ({"vault": '"/no/such/folder"'}, "la cartella /no/such/folder della voce «vault» non esiste"),
    ({"vault": '"notes"'}, "la cartella notes della voce «vault» non esiste"),
    ({"vault": "7"}, "la voce «vault» della configurazione deve essere un testo"),
    ({"timezone": '"Europe/Roma"'}, "il fuso orario «Europe/Roma» non esiste"),
    ({"timezone": '"../x"'}, "il fuso orario «../x» non esiste"),
    ({"languages": '["it", "xx"]'}, "la lingua «xx» non c'è. Lingue disponibili: en, it."),
    ({"roots": "[]"}, "la voce «git.roots» della configurazione è vuota"),
    ({"roots": '"~/works"'}, "la voce «git.roots» della configurazione deve essere un elenco"),
    ({"authors": '["Ada"]'}, "«Ada» in git.authors non è un indirizzo email"),
    ({"extra": "colour = 1"}, "la voce «colour» della configurazione non esiste"),
    ({"exclude": "[]\nroot = []"}, "la voce «git.root» della configurazione non esiste"),
    ({"vault": '"x'}, "non è un file TOML valido"),
    ({"after": '[github]\nenabled = "yes"'}, "la voce «github.enabled» della configurazione deve essere true o false"),
    ({"after": "[github]\ntoken = 1"}, "la voce «github.token» della configurazione non esiste"),
])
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
