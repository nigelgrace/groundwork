"""Build the .zip that users download. Run from the project folder: python scripts/build_zip.py."""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugin"
# A fixed date, so that the same files always make the same .zip.
FIXED_DATE = (2026, 1, 1, 0, 0, 0)


def plugin_files() -> list[Path]:
    """Return the plugin's files that Git knows about, so that no stray file gets in."""
    command = ["git", "ls-files", "-z", "--", "plugin"]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, check=True)  # noqa: S603
    return sorted(ROOT / name for name in result.stdout.decode("utf-8").split("\0") if name)


def build(folder: Path) -> Path:
    """Write the .zip. It holds one folder, named after the plugin."""
    manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    name, version = manifest["name"], manifest["version"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}-{version}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for file in plugin_files():
            inside = zipfile.ZipInfo(f"{name}/{file.relative_to(PLUGIN).as_posix()}", FIXED_DATE)
            inside.compress_type = zipfile.ZIP_DEFLATED
            inside.external_attr = 0o644 << 16
            archive.writestr(inside, file.read_bytes().replace(b"\r\n", b"\n"))
    return path


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
    print(build(target))
