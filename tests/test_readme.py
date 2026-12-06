"""The README is the first thing reviewers read: every local link, image and anchor must resolve."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["README.md", "ARCHITECTURE.md", "CONTRIBUTING.md", "SECURITY.md", "docs/METHOD.md"]
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
IMAGE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)\)")


def slug(heading: str) -> str:
    """GitHub's anchor for a heading: lower case, punctuation dropped, spaces to hyphens."""
    text = re.sub(r"[`*_]", "", heading.strip().lower())
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(md: str) -> set[str]:
    body = re.sub(r"```.*?```", "", md, flags=re.S)
    return {slug(m.group(1)) for m in re.finditer(r"^#{1,6} (.+)$", body, re.M)}


@pytest.mark.parametrize("name", DOCS)
def test_local_links_and_anchors_resolve(name: str):
    path = ROOT / name
    md = path.read_text(encoding="utf-8")
    broken = []
    for target in LINK.findall(re.sub(r"```.*?```", "", md, flags=re.S)):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        file_part, _, anchor = target.partition("#")
        dest = (path.parent / file_part).resolve() if file_part else path
        missing_anchor = (
            dest.exists()
            and bool(anchor)
            and dest.suffix == ".md"
            and anchor not in anchors(dest.read_text(encoding="utf-8"))
        )
        if not dest.exists() or missing_anchor:
            broken.append(target)
    assert not broken, f"{name}: broken links {broken}"


def test_readme_images_exist_and_stay_small():
    md = (ROOT / "README.md").read_text(encoding="utf-8")
    images = [ROOT / p for p in IMAGE.findall(md) if not p.startswith("http")]
    assert images and all(p.exists() for p in images)
    assert sum(p.stat().st_size for p in images) < 1_000_000


def test_readme_has_the_sections_the_organisers_ask_for():
    md = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    for section in (
        "chosen vertical",
        "how it works",
        "assumptions and limitations",
        "quick start",
        "results",
    ):
        assert f"## {section}" in md, section
