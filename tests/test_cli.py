import pytest

from src.core import cli
from src.lib.importer import ImportResult


def test_import_command_runs_importer_and_reports_summary(tmp_path, monkeypatch, capsys):
    calls = []

    async def fake_import(directory):
        calls.append(directory)
        return ImportResult(
            tracks_scanned=3,
            artists_created=2,
            albums_created=1,
            genres_created=1,
            tracks_created=2,
            tracks_updated=1,
            associations_created=4,
        )

    monkeypatch.setattr(cli, "_import_library", fake_import)

    exit_code = cli.main(["import", "--directory", str(tmp_path)])

    assert exit_code == 0
    assert calls == [str(tmp_path)]
    output = capsys.readouterr().out
    assert "Scanned 3 tracks" in output
    assert "2 created, 1 updated, 0 deleted" in output
    assert "1 albums, 2 artists, 1 genres" in output
    assert "Associations: 4 created" in output


def test_import_command_rejects_missing_directory(tmp_path):
    missing = tmp_path / "missing"

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["import", "--directory", str(missing)])

    assert excinfo.value.code == 2


def test_import_command_uses_saved_directory_when_no_directory_given(
    tmp_path, monkeypatch
):
    calls = []

    async def fake_resolve():
        return str(tmp_path)

    async def fake_import(directory):
        calls.append(directory)
        return ImportResult(tracks_scanned=0)

    monkeypatch.setattr(cli, "_resolve_saved_directory", fake_resolve)
    monkeypatch.setattr(cli, "_import_library", fake_import)

    assert cli.main(["import"]) == 0
    assert calls == [str(tmp_path)]


def test_import_command_errors_without_any_configured_directory(monkeypatch, capsys):
    async def fake_resolve():
        return None

    monkeypatch.setattr(cli, "_resolve_saved_directory", fake_resolve)

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["import"])

    assert excinfo.value.code == 2
    assert "no music directory configured" in capsys.readouterr().err
