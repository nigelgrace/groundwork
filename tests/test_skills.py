"""Checks skill size, format and links."""

import re
from pathlib import Path

import pytest
from conftest import PLUGIN, SKILLS

MAX_DESCRIPTION_CHARACTERS = 350
MAX_SKILL_BYTES = 6_000
MAX_GUIDE_BYTES = 5_000
# The descriptions of every skill load in every conversation.
MAX_ALL_DESCRIPTIONS = 900

MAIN_SKILLS = {"code-plan", "code-audit"}
SUB_SKILLS = {"code-quality", "code-ux"}


def front_matter(skill: Path) -> dict[str, str]:
    """Return the one-line fields at the top of a skill file."""
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    block = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    assert block, f"{skill.name} has no settings block at the top"
    return dict(re.findall(r"^([a-z-]+): (.+)$", block[1], re.MULTILINE))


@pytest.mark.parametrize("skill", SKILLS, ids=lambda s: s.name)
def test_skill_is_named_and_sized_correctly(skill: Path) -> None:
    """The name must match the folder, and size limits save tokens."""
    fields = front_matter(skill)
    assert fields["name"] == skill.name
    assert 0 < len(fields["description"]) <= MAX_DESCRIPTION_CHARACTERS
    assert len((skill / "SKILL.md").read_bytes()) <= MAX_SKILL_BYTES


def test_guides_are_within_the_size_limit() -> None:
    """Guides load on demand, and must stay small when they do."""
    guides = [p for p in PLUGIN.rglob("*.md") if p.name not in {"SKILL.md", "README.md"}]
    assert guides
    assert [p.name for p in guides if len(p.read_bytes()) > MAX_GUIDE_BYTES] == []


@pytest.mark.parametrize("skill", SKILLS, ids=lambda s: s.name)
def test_every_file_a_skill_mentions_exists(skill: Path) -> None:
    """A skill must not send the AI tool to a missing file or outside the bundle."""
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    paths = set(re.findall(r"(?:\.\./\.\./shared|references)/[\w./-]+\.(?:md|py)", text))
    assert "../../shared/gw.py" in paths
    for path in paths:
        target = (skill / path).resolve()
        assert target.is_file(), f"{path} does not exist"
        assert target.is_relative_to(PLUGIN)


def test_only_the_main_skills_appear_in_the_menu() -> None:
    """Users start a main skill. The AI tool loads the others when it needs them."""
    hidden = {
        skill.name
        for skill in SKILLS
        if front_matter(skill).get("user-invocable") == "false"
        and front_matter(skill).get("disable-slash-command") == "true"
    }
    assert {skill.name for skill in SKILLS} == MAIN_SKILLS | SUB_SKILLS
    assert hidden == SUB_SKILLS


def test_descriptions_stay_small_together() -> None:
    """Every extra skill costs tokens in every conversation."""
    total = sum(len(front_matter(skill)["description"]) for skill in SKILLS)
    assert total <= MAX_ALL_DESCRIPTIONS


@pytest.mark.parametrize("name", sorted(MAIN_SKILLS))
def test_main_skills_use_every_sub_skill(name: str) -> None:
    """A sub-skill that no main skill mentions would never load."""
    text = (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
    assert all(f"`{sub}`" in text for sub in SUB_SKILLS)
