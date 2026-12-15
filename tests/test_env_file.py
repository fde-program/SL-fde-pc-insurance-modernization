"""The .env loader, checked on made-up files only. Tests never load the real .env."""

import subprocess
import sys
from types import SimpleNamespace

import pytest

import run
from app.config import PROJECT_ROOT
from app.env_file import load_env_file


@pytest.fixture
def environ(monkeypatch):
    fake: dict[str, str] = {}
    monkeypatch.setattr("app.env_file.os", SimpleNamespace(environ=fake))
    return fake


def test_values_are_set_and_the_environment_wins(tmp_path, environ):
    environ.update(ALREADY_SET="shell", BLANK="")
    path = tmp_path / "sample"
    path.write_text(
        "\ufeff# a comment\n\nPLAIN=one\nexport QUOTED = \"two # kept\"\nSINGLE='three'\n"
        "NOTED=four # dropped\nURL=https://a.invalid/x?y=1#z\nALREADY_SET=file\nBLANK=filled\n"
        "not a setting\n",
        encoding="utf-8",
    )
    load_env_file(path)
    assert environ == {
        "PLAIN": "one",
        "QUOTED": "two # kept",
        "SINGLE": "three",
        "NOTED": "four",
        "URL": "https://a.invalid/x?y=1#z",
        "ALREADY_SET": "shell",
        "BLANK": "filled",
    }


def test_a_missing_file_changes_nothing(tmp_path, environ):
    load_env_file(tmp_path / "missing")
    assert environ == {}


def test_nothing_is_printed_and_errors_hold_no_values(tmp_path, environ, capsys, caplog):
    path = tmp_path / "sample"
    path.write_bytes(b"NAME=private-value\xff")
    with pytest.raises(ValueError) as caught:
        load_env_file(path)
    assert "private-value" not in repr(caught.value)
    path.write_text("NAME=private-value", encoding="utf-8")
    load_env_file(path)
    assert capsys.readouterr() == ("", "")
    assert caplog.text == ""


def test_run_loads_the_file_before_starting_the_server(monkeypatch):
    steps = []
    monkeypatch.setattr(run, "load_env_file", lambda: steps.append("env"))
    monkeypatch.setattr(run.uvicorn, "run", lambda *args, **kwargs: steps.append("server"))
    run.main()
    assert steps == ["env", "server"]


def test_importing_the_app_never_loads_the_file():
    script = (
        "import app.env_file\n"
        "def refuse(*args):\n    raise SystemExit('the .env file was loaded on import')\n"
        "app.env_file.load_env_file = refuse\n"
        "import app.main, run, scripts.embed_claims\n"
    )
    subprocess.run(  # noqa: S603 - fixed interpreter and script
        [sys.executable, "-c", script], cwd=PROJECT_ROOT, timeout=60, check=True
    )
