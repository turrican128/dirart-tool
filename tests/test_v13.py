"""Baracuda's mails of 6 December on 1.2.0: the tag box takes 16 characters,
a tag may be written over the end of a full name, and the picture comes in
the size of a C64 screen as well."""
import struct
import zlib

import pytest

import dirarttool as dt

DISK2 = "baracuda-mask-disk.d64"
DOT = 0x2E


def with_names(data, names):
    """A copy of the disk with the first rows renamed, padded with $A0."""
    out = bytearray(data)
    rows = dt.directory(data)
    for i, name in enumerate(names):
        at = rows[i].entry_offset + 5
        out[at:at + 16] = name.ljust(16, b"\xa0")
    return bytes(out)


def name(data, i):
    return dt.directory(data)[i].name.rstrip(b"\xa0")


# ---- overwrite: his two examples, word for word ------------------------------------

def test_his_first_example_eskimo_games(fixture):
    """"eskimo games+11p should be eskimo games/blz"."""
    data = with_names(dt.load(fixture("examples.d64")), [b"ESKIMO GAMES+11P"])
    out, done, no_room = dt.set_tag(data, [0], b"/BLZ")
    assert (done, no_room) == (0, 1) and out == data          # as before: no room, untouched
    stats = {}
    out, done, no_room = dt.set_tag(data, [0], b"/BLZ", overwrite=True, stats=stats)
    assert (done, no_room, stats) == (1, 0, {"cut": 1})
    assert name(out, 0) == b"ESKIMO GAMES/BLZ"


def test_his_second_example_mario_brothers(fixture):
    """"mario brothers ... now the name should be mario broth./blz"."""
    data = with_names(dt.load(fixture("examples.d64")), [b"MARIO BROTHERS"])
    out, _, _ = dt.set_tag(data, [0], b"/BLZ", overwrite=True)
    assert name(out, 0) == b"MARIO BROTHE/BLZ"                # cut, no mark asked for
    out, done, _ = dt.set_tag(data, [0], b"/BLZ", overwrite=True, cut_mark=DOT)
    assert done == 1 and name(out, 0) == b"MARIO BROTH./BLZ"


def test_overwrite_only_touches_lines_without_room(fixture):
    data = with_names(dt.load(fixture("examples.d64")),
                      [b"SHORT", b"EXACTLY TWELVE", b"HAS IT ALREA/BLZ", b"A" * 16])
    stats = {}
    out, done, no_room = dt.set_tag(data, [0, 1, 2, 3], b"/BLZ", overwrite=True,
                                    cut_mark=DOT, stats=stats)
    assert name(out, 0) == b"SHORT/BLZ"                       # had room: nothing cut, no mark
    assert name(out, 1) == b"EXACTLY TWE./BLZ"
    assert name(out, 2) == b"HAS IT ALREA/BLZ"                # ends with it: left alone
    assert name(out, 3) == b"AAAAAAAAAAA./BLZ"
    assert (done, no_room, stats["cut"]) == (3, 0, 2)
    again, done, _ = dt.set_tag(out, [0, 1, 2, 3], b"/BLZ", overwrite=True, cut_mark=DOT)
    assert done == 0 and again == out                         # a second click changes nothing
    # only the names of the chosen rows moved
    rows = dt.directory(data)
    allowed = {o for i in range(4) for o in range(rows[i].entry_offset + 5, rows[i].entry_offset + 21)}
    assert all(i in allowed for i in range(len(data)) if data[i] != out[i])


def test_overwrite_with_a_tag_as_long_as_the_name(fixture):
    data = with_names(dt.load(fixture("examples.d64")), [b"WHATEVER WAS HERE"[:16]])
    out, done, _ = dt.set_tag(data, [0], b"0123456789ABCDEF", overwrite=True, cut_mark=DOT)
    assert done == 1 and name(out, 0) == b"0123456789ABCDEF"  # nothing of the name is left
    out, done, _ = dt.set_tag(data, [0], b"123456789ABCDEF", overwrite=True, cut_mark=DOT)
    assert name(out, 0) == b".123456789ABCDEF"


def test_change_tag_can_overwrite_too(fixture):
    """/BLZ at the right edge had no room for -TRIAD in 1.2.0."""
    data = dt.load(fixture(DISK2))
    out, done, no_room = dt.change_tag(data, range(79), b"/BLZ", b"-TRIAD")
    assert (done, no_room) == (10, 2)
    stats = {}
    out, done, no_room = dt.change_tag(data, range(79), b"/BLZ", b"-TRIAD",
                                       overwrite=True, stats=stats)
    assert (done, no_room, stats["cut"]) == (12, 0, 2)
    assert dt.directory(out)[65].name == b"          -TRIAD"   # twelve blanks cut to ten
    assert dt.directory(out)[54].name == b" -TRIAD" + b"\x20" * 9
    # a cut mark shortens a word; where only blanks were cut there is none
    marked, _, _ = dt.change_tag(data, range(79), b"/BLZ", b"-TRIAD", overwrite=True,
                                 cut_mark=DOT)
    assert marked == out


def test_the_cut_mark_is_one_sign(fixture):
    data = dt.load(fixture("examples.d64"))
    for bad in (b".", ".", 256, -1, 1.5):
        with pytest.raises(dt.BadArgs):
            dt.set_tag(data, [0], b"/X", overwrite=True, cut_mark=bad)


def test_cli_overwrite(fixture, run_tool, tmp_path):
    p = fixture("examples.d64")
    p.write_bytes(with_names(p.read_bytes(), [b"ESKIMO GAMES+11P", b"MARIO BROTHERS"]))
    before = p.read_bytes()
    r = run_tool(p, "--set-tag", "hex:2F424C5A", "--rows", "0,1", "--dry-run", expect_ok=True)
    assert "tag set in 0 lines, 2 with no room" in r.stdout
    out = tmp_path / "o.d64"
    r = run_tool(p, "--set-tag", "hex:2F424C5A", "--rows", "0,1", "--tag-overwrite",
                 "--cut-mark", ".", "-o", out, expect_ok=True)
    assert "tag set in 2 lines, 2 of them cut to make room" in r.stdout
    assert (name(out.read_bytes(), 0), name(out.read_bytes(), 1)) == (b"ESKIMO GAME./BLZ",
                                                                    b"MARIO BROTH./BLZ")
    assert p.read_bytes() == before
    assert run_tool(p, "--tag-overwrite", "--replace", "41=42").returncode == 2
    assert run_tool(p, "--set-tag", "x", "--cut-mark", ".").returncode == 2
    assert run_tool(p, "--set-tag", "x", "--tag-overwrite", "--cut-mark", "..").returncode == 2
    assert p.read_bytes() == before


# ---- the picture in the size of a C64 screen ------------------------------------------

def unpack(png):
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    at, body, size = 8, b"", None
    while at < len(png):
        n = struct.unpack(">I", png[at:at + 4])[0]
        kind, chunk = png[at + 4:at + 8], png[at + 8:at + 8 + n]
        assert struct.unpack(">I", png[at + 8 + n:at + 12 + n])[0] == zlib.crc32(kind + chunk)
        if kind == b"IHDR":
            size = struct.unpack(">II", chunk[:8])
        if kind == b"IDAT":
            body += chunk
        at += 12 + n
    w, h = size
    raw = zlib.decompress(body)
    assert len(raw) == h * (1 + w * 3)
    return w, h, [raw[y * (1 + w * 3) + 1:(y + 1) * (1 + w * 3)] for y in range(h)]


def pixel(rows, x, y):
    return rows[y][x * 3:x * 3 + 3]


def test_screen_picture_is_384_by_272_with_a_border(fixture):
    data = dt.load(fixture(DISK2))
    w, h, rows = unpack(dt.screen_png(data))
    assert (w, h) == (384, 272) == dt.SCREEN_SIZE
    ink, paper = bytes.fromhex("867ade"), bytes.fromhex("40318d")
    # border all around, in the letter colour as on the machine
    for x, y in ((0, 0), (383, 0), (0, 271), (383, 271), (31, 100), (352, 100), (100, 34), (100, 235)):
        assert pixel(rows, x, y) == ink
    # the 320 x 200 inside holds only the two colours, and both
    inside = {pixel(rows, x, y) for y in range(35, 235) for x in range(32, 352)}
    assert inside == {ink, paper}
    w, h, rows = unpack(dt.screen_png(data, ink="#ffffff", paper="#000000", border="#883932"))
    assert pixel(rows, 5, 5) == bytes.fromhex("883932")
    assert {pixel(rows, x, y) for y in range(35, 235) for x in range(32, 352)} == {b"\xff" * 3, b"\x00" * 3}


def test_screen_picture_shows_25_lines_from_the_chosen_line(fixture):
    data = dt.load(fixture(DISK2))
    lines = dt.screen_lines(data)
    assert len(lines) == 1 + 79 + 1 + 1                       # header, rows, blocks free, READY.
    full = dt._text_rows(lines, "#867ade", "#40318d", 1)

    def text_area(png):
        _, _, rows = unpack(png)
        return [r[32 * 3:352 * 3] for r in rows[35:235]]

    assert text_area(dt.screen_png(data, 0)) == full[:200]                  # lines 0..24
    assert text_area(dt.screen_png(data, 30)) == full[30 * 8:55 * 8]        # lines 30..54
    tail = text_area(dt.screen_png(data, 70))                               # 12 lines, then empty
    assert tail[:12 * 8] == full[70 * 8:]
    assert set(b"".join(tail[12 * 8:])) == set(bytes.fromhex("40318d"))
    for bad in (-1, 82, 500):
        with pytest.raises(dt.BadArgs):
            dt.screen_png(data, bad)


def test_a_short_directory_ends_with_ready(fixture):
    data = dt.load(fixture("baracuda-dir-file.d64"))
    lines = dt.screen_lines(data)
    assert len(lines) == 6
    assert [c for c, _ in lines[-1]] == [dt.petscii_to_screen(ord(ch))[0] for ch in "READY."]
    w, h, _ = unpack(dt.screen_png(data))
    assert (w, h) == (384, 272)
    assert unpack(dt.screen_png(bytes(174848)))[:2] == (384, 272)           # an empty directory too


def test_the_full_picture_is_unchanged(fixture):
    """The long picture keeps its 1.2.0 size and content."""
    data = dt.load(fixture(DISK2))
    w, h, rows = unpack(dt.picture_png(data))
    assert (w, h) == (672, 81 * 16 + 32)
    assert {pixel(rows, x, 0) for x in range(w)} == {bytes.fromhex("40318d")}


def test_cli_screenshot(fixture, run_tool, tmp_path):
    p = fixture(DISK2)
    before, stamp = p.read_bytes(), p.stat().st_mtime_ns
    shot = tmp_path / "screen.png"
    r = run_tool(p, "--screenshot", shot, "--screenshot-from", "28", expect_ok=True)
    assert shot.read_bytes() == dt.screen_png(before, 28)
    assert p.read_bytes() == before and p.stat().st_mtime_ns == stamp and "DONE" not in r.stdout
    assert run_tool(p, "--screenshot", shot, "--screenshot-from", "999").returncode == 2
    assert run_tool(p, "--screenshot-from", "3", "--replace", "00=01").returncode == 2
    assert run_tool(p, "--screenshot", tmp_path / "no" / "x.png").returncode == 4
    # together with a change: the screenshot shows the result
    out = tmp_path / "o.d64"
    run_tool(p, "--change-tag", "hex:2F424C5A=-TRIAD", "--tag-overwrite", "-o", out,
             "--screenshot", shot, "--screenshot-from", "54", expect_ok=True)
    assert shot.read_bytes() == dt.screen_png(out.read_bytes(), 54)


# ---- the window ----------------------------------------------------------------------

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
def app(master):
    a = dt.App(master=master)
    yield a
    a.root.destroy()


def tag_entries(app):
    """The two tag boxes, in the order Tag, New tag."""
    found = []

    def walk(widget):
        for child in widget.winfo_children():
            if child.winfo_class() == "TEntry" and str(child.cget("textvariable")) in (
                    str(app.tag_text), str(app.new_tag_text)):
                found.append(child)
            walk(child)

    walk(app.root)
    return found


def type_into(entry, text):
    """Type character by character, the way the keyboard does, validation and all."""
    for ch in text:
        entry.insert("end", ch)


def test_the_tag_box_stops_at_16_characters(app, fixture):
    """"give TAG window a 16 letter limit.. when i type baracuda in tag window i
    can add spaces before and move these until i did not see the whole letters
    anymore". In 1.2.0 the 17th character dropped the whole tag."""
    app.open_path(str(fixture("examples.d64")))
    app.notebook.select(2)
    boxes = tag_entries(app)
    assert len(boxes) == 2
    for box, which in zip(boxes, ("tag", "new_tag")):
        type_into(box, "baracuda")
        assert getattr(app, which) == b"BARACUDA"
        for spaces in range(1, 13):                          # he adds spaces in front
            box.insert(0, " ")
            typed = box.get()
            assert len(typed) <= 16
            kept = min(spaces, 8)
            assert typed == " " * kept + "baracuda"          # the letters never leave
            assert getattr(app, which) == (" " * kept + "BARACUDA").encode()
        strip = app.tag_strip if which == "tag" else app.new_tag_strip
        assert len(strip.find_all()) == 16                   # all 16 signs are drawn
    assert str(app.set_tag_btn["state"]) == "normal"
    type_into(boxes[0], "x")                                 # one more at the end: refused
    assert boxes[0].get() == " " * 8 + "baracuda"


def test_a_long_tag_set_from_code_keeps_what_fits(app, fixture):
    app.open_path(str(fixture("examples.d64")))
    app.tag_text.set("abcdefghijklmnopqrstuvwxyz")
    assert app.tag == b"ABCDEFGHIJKLMNOP" and app.tag_text.get() == "abcdefghijklmnop"


def test_overwrite_from_the_tag_tab(app, fixture):
    p = fixture("examples.d64")
    p.write_bytes(with_names(p.read_bytes(), [b"ESKIMO GAMES+11P", b"MARIO BROTHERS", b"SHORT"]))
    app.open_path(str(p))
    app.notebook.select(2)
    app.untick_all()
    for i in (0, 1, 2):
        app.row_vars[i].set(True)
    app.tag_text.set("/blz")
    assert app.apply_set_tag() == 1                          # the box is not ticked: as in 1.2.0
    assert "2 have no room" in app.tag_label.cget("text")
    app.undo()
    app.tag_overwrite.set(True)
    assert app.apply_set_tag() == 3
    assert [name(app.image, i) for i in (0, 1, 2)] == [b"ESKIMO GAMES/BLZ", b"MARIO BROTHE/BLZ",
                                                        b"SHORT/BLZ"]
    assert "2 of them cut to make room" in app.tag_label.cget("text")
    app.undo()
    app.tag_cut.set(".")
    assert app.apply_set_tag() == 3
    assert name(app.image, 1) == b"MARIO BROTH./BLZ"
    assert app.undo() and not app.dirty
    app.tag_overwrite.set(False)                             # mark typed, box off: nothing is cut
    assert app.apply_set_tag() == 1 and name(app.image, 0) == b"ESKIMO GAMES+11P"


def test_cut_mark_box_takes_one_character(app, fixture):
    app.open_path(str(fixture("examples.d64")))
    box = next(w for w in _all(app.root) if w.winfo_class() == "TEntry"
               and str(w.cget("textvariable")) == str(app.tag_cut))
    type_into(box, "..x")
    assert box.get() == "."
    app.tag_cut.set("ש")                                 # not a C64 sign: ignored, no crash
    app.tag_overwrite.set(True)
    assert app._overwrite()["cut_mark"] is None


def _all(widget):
    for child in widget.winfo_children():
        yield child
        yield from _all(child)


def test_screen_picture_from_the_window_shows_what_the_pane_shows(app, fixture, tmp_path):
    app.open_path(str(fixture(DISK2)))
    app.root.update_idletasks()
    shot = tmp_path / "s.png"
    assert app.top_line() == 0
    assert app.save_screen(str(shot))
    assert shot.read_bytes() == dt.screen_png(app.image, 0)
    total = float(app.dir_canvas.cget("scrollregion").split()[3])
    app.dir_canvas.yview_moveto(app._y(28) / total)          # scroll to line 28
    app.root.update_idletasks()
    assert app.top_line() == 28
    app.set_colours(paper="#000000", ink="#ffffff", border="#883932")
    assert app.border == "#883932"
    assert app.save_screen(str(shot))
    assert shot.read_bytes() == dt.screen_png(app.image, 28, ink="#ffffff", paper="#000000",
                                              border="#883932")
    assert "25 lines from line 28" in app.status.cget("text")
    assert not app.dirty
    assert app.root.bind("<Control-P>") and app.root.bind("<Control-p>")


def test_mix_again_drops_redo_steps_built_on_the_old_mix(app, fixture):
    """Found by the 1.3.0 QA, present since 1.2.0: mix, change something, Undo,
    Mix again, Redo. Redo brought back the change on top of the OLD mix and
    the new mix was gone without a word."""
    app.open_path(str(fixture(DISK2)))
    app.notebook.select(1)
    app.set_mask(0x31)
    app.mask_sources.set("1-7")
    app.apply_mask()
    app.notebook.select(0)
    app.set_from(0x2D)
    app.set_to(0x2A)
    assert app.apply() > 0
    assert app.undo() and len(app.redo_stack) == 1
    app.notebook.select(1)
    assert app.mask_btn["text"] == "Mix again"
    app.apply_mask()
    second = app.image
    assert app.redo_stack == [] and str(app.redo_btn["state"]) == "disabled"
    assert not app.redo() and app.image == second
    assert app.undo() and app.image == app.on_disk          # one Undo still reaches the stamp


def test_window_still_fits_a_1024_by_768_screen(app):
    app.notebook.select(2)                                   # the Tag tab is the tallest now
    app.root.update_idletasks()
    assert app.root.winfo_reqwidth() <= 1010
    assert app.root.winfo_reqheight() <= 700
