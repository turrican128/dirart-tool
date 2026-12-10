"""Baracuda, 7 December: "add a lowcase - uppercase key (F-font) or a button to
see which case was used to do the directory". The C64 has two character sets;
F switches the drawing between them and never touches the disk."""
import struct
import zlib

import pytest

import dirarttool as dt

DISK2 = "baracuda-mask-disk.d64"
A_UPPER = bytes([0x18, 0x3C, 0x66, 0x7E, 0x66, 0x66, 0x66, 0x00])      # "A" in the ROM
A_LOWER = bytes([0x00, 0x00, 0x3C, 0x06, 0x3E, 0x66, 0x3E, 0x00])      # "a" in the ROM


# ---- the ROM ---------------------------------------------------------------------

def test_both_sets_are_embedded():
    cs = dt.charset()
    assert len(cs) == 4096 == dt.CHARSET_BYTES
    assert dt.glyph(1) == A_UPPER                       # upper set: screen code 1 is A
    assert dt.glyph(1, lower=True) == A_LOWER           # lower set: the same code is a
    assert dt.glyph(0x41, lower=True) == A_UPPER        # and its capitals sit at $41-$5A
    for code in range(0x30, 0x3A):                      # digits are the same in both
        assert dt.glyph(code) == dt.glyph(code, lower=True)
    assert dt.glyph(0x20) == dt.glyph(0x20, lower=True) == bytes(8)
    differ = [c for c in range(128) if dt.glyph(c) != dt.glyph(c, lower=True)]
    assert len(differ) == 56
    assert set(range(1, 27)) <= set(differ)             # all 26 letters among them


def test_the_upper_set_is_exactly_what_1_3_0_drew():
    """Nothing about the default drawing may move: the first half of the ROM is
    the 2048 bytes every earlier version embedded."""
    import hashlib
    assert hashlib.sha1(dt.charset()[:2048]).hexdigest() == "47c81fcda8e30feb67b7b3a04beaa5fa2baee126"
    assert hashlib.sha1(dt.charset()).hexdigest() == "adc7c31e18c7c7413d54802ef2f4193da14711aa"
    assert dt.charset()[8:16] == A_UPPER and dt.charset()[2048 + 8:2048 + 16] == A_LOWER


# ---- pictures ----------------------------------------------------------------------

def pixels(png):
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
    return size, zlib.decompress(body)


def test_pictures_follow_the_set(fixture):
    data = dt.load(fixture("examples.d64"))
    for make in (dt.picture_png, dt.screen_png):
        upper, lower = pixels(make(data)), pixels(make(data, lower=True))
        assert upper[0] == lower[0]                     # same size
        assert upper[1] != lower[1]                     # other glyphs
        assert pixels(make(data, lower=False)) == upper  # the default is the upper set
    assert dt.screen_png(data) == dt.screen_png(data, 0, "#867ade", "#40318d", None, False)


def test_a_directory_of_digits_looks_the_same_in_both(fixture):
    """Only signs that differ between the sets may change the picture."""
    data = bytearray(dt.load(fixture("baracuda-dir-file.d64")))
    rows = dt.directory(bytes(data))
    for r in rows:
        at = r.entry_offset + 5
        data[at:at + 16] = b"0123456789 +-=.:"
    text = dt._text_rows(dt.listing_screen(bytes(data))[1:4], "#ffffff", "#000000", 1)
    low = dt._text_rows(dt.listing_screen(bytes(data))[1:4], "#ffffff", "#000000", 1, lower=True)
    # columns 5..22 hold the quotes and the 16 name signs; the type (DEL) is letters
    crop = lambda rows_: [r[5 * 8 * 3:23 * 8 * 3] for r in rows_]
    assert crop(text) == crop(low) and text != low


def test_cli_lowercase(fixture, run_tool, tmp_path):
    p = fixture("examples.d64")
    before, stamp = p.read_bytes(), p.stat().st_mtime_ns
    a, b, c = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    run_tool(p, "--screenshot", a, expect_ok=True)
    run_tool(p, "--screenshot", b, "--lowercase", expect_ok=True)
    run_tool(p, "--picture", c, "--lowercase", expect_ok=True)
    assert a.read_bytes() == dt.screen_png(before)
    assert b.read_bytes() == dt.screen_png(before, lower=True) != a.read_bytes()
    assert c.read_bytes() == dt.picture_png(before, lower=True)
    assert p.read_bytes() == before and p.stat().st_mtime_ns == stamp      # the disk is not touched
    r = run_tool(p, "--lowercase", "--replace", "41=42", expect_ok=False)
    assert r.returncode == 2 and "--lowercase" in r.stderr and p.read_bytes() == before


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


def counts(app):
    return (len(app.dir_canvas.find_withtag("cell")), len(app.pal_canvas.find_withtag("pal")),
            len(app.dir_canvas.find_withtag("hdr")), len(app.dir_canvas.find_withtag("free")))


def image_of(app, screen_code):
    """The glyph picture the window uses for a sign right now."""
    return app._glyph_image(screen_code, False)


def test_f_switches_the_set_and_never_the_disk(app, fixture):
    app.open_path(str(fixture(DISK2)))
    image, before = app.image, counts(app)
    upper_a = image_of(app, 1)
    assert app.lower is False and app.font_btn["text"] == "Font: upper case"

    assert app.toggle_font() is True
    assert app.font_btn["text"] == "Font: lower case"
    assert "lower case" in app.status.cget("text") and "not the disk" in app.status.cget("text")
    assert image_of(app, 1) is not upper_a                     # another glyph is drawn for A
    assert counts(app) == before                               # everything is still there
    assert app.image is image and not app.dirty and not app.undo_stack      # nothing to undo
    assert str(app.save_btn["state"]) == "disabled"

    assert app.toggle_font() is False
    assert app.font_btn["text"] == "Font: upper case"
    assert image_of(app, 1) is upper_a                         # the first set's glyphs again
    assert counts(app) == before and app.image is image


def test_the_f_key_and_the_menu_and_the_button(app, fixture):
    app.open_path(str(fixture("examples.d64")))

    class Key:
        def __init__(self, widget):
            self.widget = widget

    for key in ("f", "F"):
        assert app.root.bind(f"<Key-{key}>")
    app._plain_key(Key(app.dir_canvas), app.toggle_font)       # F pressed over the window
    assert app.lower is True
    box = app.ttk.Entry(app.root)
    app._plain_key(Key(box), app.toggle_font)                  # an f typed into a box: nothing
    assert app.lower is True
    app.font_btn.invoke()                                      # the button
    assert app.lower is False


def test_switching_with_no_disk_open_is_harmless(app):
    assert app.toggle_font() is True
    assert len(app.pal_canvas.find_withtag("pal")) == 256      # the PETSCII table follows
    assert app.toggle_font() is False and app.image is None


def test_pictures_from_the_window_use_the_set_on_screen(app, fixture, tmp_path):
    app.open_path(str(fixture("examples.d64")))
    full, screen = tmp_path / "full.png", tmp_path / "screen.png"
    app.toggle_font()
    assert app.save_picture(str(full)) and app.save_screen(str(screen), 0)
    assert full.read_bytes() == dt.picture_png(app.image, lower=True)
    assert screen.read_bytes() == dt.screen_png(app.image, 0, lower=True)
    app.set_colours(paper="#000000", ink="#ffffff")            # colours and set together
    assert app.lower is True and app.save_screen(str(screen), 0)
    assert screen.read_bytes() == dt.screen_png(app.image, 0, ink="#ffffff", paper="#000000",
                                                lower=True)
    app.toggle_font()
    assert app.save_screen(str(screen), 0)
    assert screen.read_bytes() == dt.screen_png(app.image, 0, ink="#ffffff", paper="#000000")


def test_the_set_stays_when_another_disk_is_opened_and_work_goes_on(app, fixture):
    app.open_path(str(fixture(DISK2)))
    app.toggle_font()
    app.open_path(str(fixture("baracuda-dir-file.d64")))
    assert app.lower is True and app.font_btn["text"] == "Font: lower case"
    app.set_from(0xD6)                                         # replacing works as ever
    app.set_to(0xD1)
    assert app.apply() == 2 and app.rows[1].name == app.rows[0].name
    app.toggle_font()
    assert app.dirty and app.rows[1].name == app.rows[0].name  # the edit survives the switch
    assert app.undo() and not app.dirty


def test_window_still_fits_with_the_font_button(app):
    app.notebook.select(2)
    app.root.update_idletasks()
    assert app.root.winfo_reqwidth() <= 1010 and app.root.winfo_reqheight() <= 700
