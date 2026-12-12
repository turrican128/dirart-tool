"""Baracuda, 12 December: fill one band of a picture, tick the next band,
press the button again, and "the V and A gets unfilled again".

After a fill the button means "another mix of that fill". 1.4.0 kept that
meaning as long as the picture was still the last fill, whatever had been
ticked or chosen since. So a second, different fill took the first one back.
The button remixes only when the request is the very same.
"""
import pytest

import dirarttool as dt

SPACE = 0x20


def banded(data):
    """His kind of disk, built on a fixture: two bands of seven lines. Every
    band has a left tile and a right tile, each in its own sign, with a hole
    of spaces in the middle; the top and bottom lines of a band are solid."""
    out = bytearray(data)
    rows = dt.directory(data)
    for band, (left, right) in enumerate(((0x16, 0x2F), (0x25, 0x73))):
        for k in range(7):
            solid = k in (0, 6)
            half = lambda sign: bytes([sign]) * 8 if solid else bytes([sign, SPACE, SPACE, sign,
                                                                       sign, SPACE, SPACE, sign])
            at = rows[1 + band * 7 + k].entry_offset + 5
            out[at:at + 16] = half(left) + half(right)
    return bytes(out)


@pytest.fixture(scope="module")
def master():
    import tkinter
    try:
        root = tkinter.Tk()
    except tkinter.TclError as exc:
        pytest.skip(f"no Tk display: {exc}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def app(master, fixture):
    p = fixture("baracuda-mask-disk.d64")
    p.write_bytes(banded(p.read_bytes()))
    a = dt.App(master=master)
    a.open_path(str(p))
    a.notebook.select(1)
    a.set_mask(SPACE)
    a.mask_mode.set("piece")
    yield a
    a.image = a.on_disk
    a.root.destroy()


def tick(app, first, last):
    app.untick_all()
    for i in range(first, last + 1):
        app.row_vars[i].set(True)


def holes(app, first, last):
    return sum(app.rows[i].name.count(SPACE) for i in range(first, last + 1))


def test_filling_the_next_band_keeps_the_first(app):
    """His steps, word for word."""
    original = app.image
    tick(app, 2, 6)                               # "tick lines 2-7 - the complete V, A line"
    app.mask_sources.set("1")                     # "take from 1"
    assert app.apply_mask() == 40 and holes(app, 2, 6) == 0
    first = app.image

    tick(app, 9, 13)                              # "tick lines 8 - 14, the complete N, D line"
    assert app.mask_btn["text"] == "Mix and fill"     # other lines: it is a new fill now
    app.mask_sources.set("8")                     # "take from 8"
    assert app.apply_mask() == 40

    assert holes(app, 9, 13) == 0                 # N and D are filled
    assert holes(app, 2, 6) == 0                  # and V and A stay filled
    assert [r.name for r in app.rows[1:8]] == [r.name for r in dt.directory(first)[1:8]]
    # every hole got the sign of its own tile
    for row, (left, right) in ((3, (0x16, 0x2F)), (10, (0x25, 0x73))):
        assert app.rows[row].name == bytes([left]) * 8 + bytes([right]) * 8

    assert len(app.undo_stack) == 2               # two fills, two steps
    assert app.undo() and app.image == first      # "redo all is set back, not the last move"
    assert app.undo() and app.image == original


@pytest.mark.parametrize("change", ["ticks", "sources", "sign", "mode"])
def test_any_change_of_the_request_makes_it_a_new_fill(app, change):
    tick(app, 2, 6)
    app.mask_sources.set("1")
    app.apply_mask()
    assert app.mask_btn["text"] == "Mix again"
    if change == "ticks":
        app.row_vars[9].set(True)
    elif change == "sources":
        app.mask_sources.set("1,7")
    elif change == "sign":
        app.set_mask(0x16)
    else:
        app.mask_mode.set("column")
    assert app.mask_btn["text"] == "Mix and fill"
    assert not app._would_remix()
    # and back again: the same request is a remix once more
    if change == "ticks":
        app.row_vars[9].set(False)
    elif change == "sources":
        app.mask_sources.set("1")
    elif change == "sign":
        app.set_mask(SPACE)
    else:
        app.mask_mode.set("piece")
    assert app.mask_btn["text"] == "Mix again" and app._would_remix()


def test_the_same_request_is_still_a_remix(app, fixture):
    """Nothing about 1.2.0's "press again for another mix" may be lost."""
    disk = fixture("baracuda-mask-disk.d64", name="stamp.d64")
    app.image = app.on_disk
    app.open_path(str(disk))
    app.set_mask(0x31)
    app.mask_mode.set("column")
    tick(app, 28, 48)
    app.mask_sources.set("1-7")
    assert app.apply_mask() == 255
    first, mixes = app.image, set()
    for expected in ("2", "3", "4"):
        assert app.mask_btn["text"] == "Mix again"
        assert app.apply_mask() == 255
        assert app.mask_seed.get() == expected
        mixes.add(app.image)
    assert len(mixes) == 3 and first not in mixes
    assert len(app.undo_stack) == 1               # still one step back to the stamp
    assert app.undo() and app.image == app.on_disk


def test_a_typed_mix_number_is_the_mix_you_get(app, fixture):
    """Mix 4 was the nice one: type 4, press, and it is mix 4, not mix 5."""
    disk = fixture("baracuda-mask-disk.d64", name="stamp.d64")
    app.image = app.on_disk
    app.open_path(str(disk))
    app.set_mask(0x31)
    app.mask_mode.set("column")
    tick(app, 28, 48)
    app.mask_sources.set("1-7")
    app.apply_mask()                              # mix 1
    app.mask_seed.set("4")
    app.apply_mask()
    assert app.mask_seed.get() == "4"
    want, _, _ = dt.mask(app.on_disk, 0x31, range(28, 49), sources=range(1, 8), seed=4)
    assert app.image == want and len(app.undo_stack) == 1
    app.apply_mask()                              # box left alone: the next one
    assert app.mask_seed.get() == "5"


def test_redo_is_not_kept_across_a_new_fill(app):
    tick(app, 2, 6)
    app.mask_sources.set("1")
    app.apply_mask()
    app.undo()
    assert app.redo_stack
    tick(app, 9, 13)
    app.mask_sources.set("8")
    app.apply_mask()
    assert not app.redo_stack and holes(app, 2, 6) == 40 and holes(app, 9, 13) == 0


def test_opening_a_disk_forgets_the_last_request(app, fixture):
    tick(app, 2, 6)
    app.mask_sources.set("1")
    app.apply_mask()
    app.image = app.on_disk
    app.open_path(str(fixture("baracuda-mask-disk.d64", name="other.d64")))
    assert app._mask_request is None and app._mask_mix is None and not app._would_remix()
    assert app.mask_btn["text"] == "Mix and fill"
