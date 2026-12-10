#!/usr/bin/env python3
"""Draw the before/after pictures of the Hebrew tutorial (docs/tutorial-he.html).

    python tools/make_tutorial_images.py

Every picture is made by the tool's own engine from the fixture disks, so the
tutorial shows exactly what the tool does: C64 screens at 384 x 272, and
close-ups of a few lines where a whole screen would be mostly empty. Run it
again after a change to the engine and the pictures follow. The three window
screenshots in the same folder are captures of the real window and are not
made here.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import dirarttool as dt                                     # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")
OUT = os.path.join(ROOT, "docs", "tutorial-he")


def save(name, data, first=0, **look):
    with open(os.path.join(OUT, name), "wb") as fh:
        fh.write(dt.screen_png(data, first, **look))
    print(name)


def closeup(name, data, first, count, scale=3, columns=28):
    """A few listing lines, large and without the border: for the short disk."""
    lines = dt.listing_screen(data)[first:first + count]
    rows = dt._text_rows(lines, "#867ade", "#40318d", scale)
    width = columns * 8 * scale
    pad = bytes.fromhex("40318d") * (4 * scale)
    blank = b"\x00" + bytes.fromhex("40318d") * (width + 8 * scale)
    body = [b"\x00" + pad + row[:width * 3] + pad for row in rows]
    png = dt._png(width + 8 * scale, [blank] * (4 * scale) + body + [blank] * (4 * scale))
    with open(os.path.join(OUT, name), "wb") as fh:
        fh.write(png)
    print(name)


def renamed(data, names):
    """The disk with its first rows renamed, padded with $A0."""
    out = bytearray(data)
    rows = dt.directory(data)
    for i, name in enumerate(names):
        at = rows[i].entry_offset + 5
        out[at:at + 16] = name.ljust(16, b"\xa0")
    return bytes(out)


def main():
    os.makedirs(OUT, exist_ok=True)
    disk1 = dt.load(os.path.join(FIX, "baracuda-dir-file.d64"))
    disk2 = dt.load(os.path.join(FIX, "baracuda-mask-disk.d64"))
    rows2 = dt.directory(disk2)

    # lesson 1, Replace: three lines that should look the same
    closeup("replace-before.png", disk1, 1, 3)
    half, _ = dt.replace(disk1, {0xD6: 0xD1}, [0, 1, 2])
    closeup("replace-half.png", half, 1, 3)
    done, _ = dt.replace(half, {0xD7: 0xD1}, [0, 1, 2])
    closeup("replace-after.png", done, 1, 3)

    # lesson 2, Mask: the stamp of disk 2, lines 28-48, filled from lines 1-7
    stamp = list(range(28, 49))
    save("mask-before.png", disk2, 27)
    for mode in dt.MASK_MODES:
        filled, _, _ = dt.mask(disk2, 0x31, stamp, sources=range(1, 8), seed=1, mode=mode)
        save(f"mask-{mode}.png", filled, 27)
    again, _, _ = dt.mask(disk2, 0x31, stamp, sources=range(1, 8), seed=2, mode="column")
    save("mask-column-2.png", again, 27)

    # lesson 3, Tag: /BLZ becomes -TRIAD, then the two full names
    save("tag-before.png", disk2, 52)
    plain, _, _ = dt.change_tag(disk2, range(len(rows2)), b"/BLZ", b"-TRIAD")
    save("tag-after.png", plain, 52)
    over, _, _ = dt.change_tag(disk2, range(len(rows2)), b"/BLZ", b"-TRIAD", overwrite=True)
    save("tag-overwrite.png", over, 52)
    names = renamed(disk1, [b"ESKIMO GAMES+11P", b"MARIO BROTHERS", b"SHORT"])
    closeup("cut-before.png", names, 1, 3)
    cut, _, _ = dt.set_tag(names, [0, 1, 2], b"/BLZ", overwrite=True, cut_mark=0x2E)
    closeup("cut-after.png", cut, 1, 3)

    # lesson 4, Header and ID: disk 2's header on disk 1
    headed, _ = dt.write_header(disk1, dt.read_header(disk2), dt.read_id(disk2))
    closeup("header-before.png", disk1, 0, 5)
    closeup("header-after.png", headed, 0, 5)

    # lesson 5, Font: the same disk in the two sets
    save("font-upper.png", disk2)
    save("font-lower.png", disk2, lower=True)

    # lesson 6, Extras: other colours, and the border
    save("colours.png", disk2, ink="#94e089", paper="#000000", border="#505050")


if __name__ == "__main__":
    main()
