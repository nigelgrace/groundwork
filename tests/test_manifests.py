"""Checks the files that tell each AI tool how to load the plugin."""

import re

from conftest import PLUGIN, ROOT, read_json

# The only fields the open Agent Plugins 1.0.0 format allows.
OPEN_FORMAT_FIELDS = {
    "$schema",
    "name",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}


def test_manifests_agree() -> None:
    """Every AI tool must see the same name, version and credits."""
    shared = read_json(PLUGIN / "plugin.json")
    claude = read_json(PLUGIN / ".claude-plugin" / "plugin.json")
    assert {k: v for k, v in shared.items() if k != "$schema"} == claude


def test_shared_manifest_uses_the_open_format() -> None:
    """An unknown field or format address can stop the plugin loading."""
    shared = read_json(PLUGIN / "plugin.json")
    assert shared["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert set(shared) <= OPEN_FORMAT_FIELDS


def test_marketplace_points_to_the_bundle() -> None:
    """Claude Code must install the plugin folder, not the whole project."""
    entries = read_json(ROOT / ".claude-plugin" / "marketplace.json")["plugins"]
    assert [e["name"] for e in entries] == [read_json(PLUGIN / "plugin.json")["name"]]
    assert (ROOT / entries[0]["source"]).resolve() == PLUGIN
    assert "version" not in entries[0], "Keep the version in the manifests only"


def test_change_log_starts_with_this_version() -> None:
    """Users must be able to see what is in the version they have."""
    versions = re.findall(r"(?m)^## (\S+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    assert versions[0] == read_json(PLUGIN / "plugin.json")["version"]
