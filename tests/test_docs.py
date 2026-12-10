"""The docs that ship in the zip must not point at pictures or pages that are not there."""
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
PAGES = ["tutorial-he.html", "guide-he.html", "report-1.2.0.html"]


def test_every_picture_and_page_a_doc_points_at_exists():
    for page in PAGES:
        html = (DOCS / page).read_text(encoding="utf-8")
        for target in re.findall(r'(?:src|href)="([^"#:]+)"', html):
            assert (DOCS / target).is_file(), f"{page} points at {target}, which is missing"


def test_the_tutorial_uses_every_picture_in_its_folder():
    html = (DOCS / "tutorial-he.html").read_text(encoding="utf-8")
    used = set(re.findall(r'src="tutorial-he/([^"]+)"', html))
    have = {p.name for p in (DOCS / "tutorial-he").iterdir()}
    assert used == have and len(used) > 15


def test_the_tutorial_has_a_lesson_for_every_part_of_the_tool():
    html = (DOCS / "tutorial-he.html").read_text(encoding="utf-8")
    assert 'lang="he"' in html and 'dir="rtl"' in html
    for anchor in range(12):
        assert f'id="l{anchor}"' in html and f'href="#l{anchor}"' in html
    for word in ("Replace", "Mask", "Tag", "Header", "Font", "Extras", "Undo", "Redo",
                 "same column", "any column", "whole pieces", "cut mark", "Mix again",
                 "F1", "F3", "F5", "F7", "F2", "F4", "Ctrl+P", "Ctrl+Shift+P", "--lowercase"):
        assert word in html, word


def test_the_tutorial_pictures_are_what_the_engine_draws():
    """The screen pictures are 384 x 272 PNGs, as the tool saves them."""
    import struct
    for name in ("mask-before.png", "mask-column.png", "tag-after.png", "font-lower.png", "colours.png"):
        data = (DOCS / "tutorial-he" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", data[16:24]) == (384, 272)
