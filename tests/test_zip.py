"""Checks the .zip that users download."""

import subprocess
import sys
import zipfile
from pathlib import Path

from conftest import PLUGIN, ROOT, read_json
from test_bundle import EXPECTED


def build(folder: Path) -> Path:
    """Build the .zip in a temporary folder."""
    command = [sys.executable, str(ROOT / "scripts" / "build_zip.py"), str(folder)]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    return Path(result.stdout.strip())


def test_the_zip_holds_only_the_plugin(tmp_path: Path) -> None:
    """Claude needs one folder with the manifest inside, and "/" in every name."""
    path = build(tmp_path)
    assert path.name == f"groundwork-{read_json(PLUGIN / 'plugin.json')['version']}.zip"
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        assert set(archive.namelist()) == {f"groundwork/{name}" for name in EXPECTED}


def test_the_zip_is_the_same_each_time(tmp_path: Path) -> None:
    """Anyone can rebuild the .zip and compare it with the one they downloaded."""
    assert build(tmp_path / "a").read_bytes() == build(tmp_path / "b").read_bytes()


def test_the_unzipped_plugin_runs(tmp_path: Path) -> None:
    """It must not rely on anything outside its own folder."""
    with zipfile.ZipFile(build(tmp_path)) as archive:
        archive.extractall(tmp_path)
    script = tmp_path / "groundwork" / "shared" / "gw.py"
    result = subprocess.run(
        [sys.executable, str(script), "setup"], cwd=tmp_path, capture_output=True, text=True
    )
    assert result.returncode == 0
    assert result.stdout.startswith("Groundwork ")
