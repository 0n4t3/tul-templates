#!/usr/bin/env python3
"""Monthly calendar inserts for a TUL Junior (half-letter, 5.5 x 8.5 in) discbound notebook.

Produces two US Letter landscape PDFs, each with two half-letter pages per sheet and a
cut line down the middle. Print at 100% / "Actual size".
  * tul-jr-calendar-<year>-SingleSided.pdf
  * tul-jr-calendar-<year>-DoubleSided.pdf
        Print with "flip on long edge" (the usual default). Backs are upside down in the
        PDF so they come out upright, with the punch margin on the right so it lines up
        with the front.
With --monday, "-monday" is added after the year.

Pages: year at a glance, January..December, next year at a glance.
Each page keeps a wider margin on the binding edge for the disc punch.

Usage:
  python3 make_calendar.py                # next calendar year, weeks start Sunday
  python3 make_calendar.py --year 2027 --monday
"""

import argparse
import calendar
import ctypes
import ctypes.util
import datetime
import math
import os

import cairo

PT = 72.0  # points per inch
PAGE_W, PAGE_H = 5.5 * PT, 8.5 * PT

# Margins (inches). The binding edge is the left edge, or the right on duplex backs.
M_BIND = 0.625 * PT
M_OUTER = 0.375 * PT
M_TOP = 0.40 * PT
M_BOTTOM = 0.40 * PT

Y0, Y1 = M_TOP, PAGE_H - M_BOTTOM
CONTENT_W = PAGE_W - M_BIND - M_OUTER
X0, X1 = M_BIND, PAGE_W - M_OUTER  # set per page by set_binding_side()


def set_binding_side(left):
    """Fronts of leaves bind on the left; backs (duplex) bind on the right."""
    global X0, X1
    X0 = M_BIND if left else M_OUTER
    X1 = X0 + CONTENT_W

INK = (0.13, 0.13, 0.13)
MUTED = (0.45, 0.45, 0.45)
RULE = (0.70, 0.70, 0.70)
FRAME = (0.40, 0.40, 0.40)
TINT = (0.955, 0.955, 0.955)

# Loaded from the repo, so it does not need to be installed. It has one weight only.
FONT = "Sorts Mill Goudy"
FONT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "..", "fonts", "GoudyStM-webfont.woff")


def load_font():
    """Make FONT_FILE available to cairo, which looks fonts up through fontconfig."""
    if not os.path.isfile(FONT_FILE):
        raise SystemExit(f"Font file not found: {FONT_FILE}")
    fc = ctypes.CDLL(ctypes.util.find_library("fontconfig") or "libfontconfig.so.1")
    fc.FcConfigAppFontAddFile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    if not fc.FcConfigAppFontAddFile(None, os.fsencode(FONT_FILE)):
        raise SystemExit(f"Could not load font: {FONT_FILE}")


# --- drawing helpers -------------------------------------------------------

def set_font(ctx, size):
    ctx.select_font_face(FONT, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(size)


def text_width(ctx, s, tracking=0.0):
    if not s:
        return 0.0
    if tracking == 0:
        return ctx.text_extents(s).x_advance
    return sum(ctx.text_extents(ch).x_advance for ch in s) + tracking * (len(s) - 1)


def draw_text(ctx, s, x, y, align="left", tracking=0.0, color=INK):
    w = text_width(ctx, s, tracking)
    if align == "center":
        x -= w / 2
    elif align == "right":
        x -= w
    ctx.set_source_rgb(*color)
    if tracking == 0:
        ctx.move_to(x, y)
        ctx.show_text(s)
        return
    for ch in s:
        ctx.move_to(x, y)
        ctx.show_text(ch)
        x += ctx.text_extents(ch).x_advance + tracking


def hline(ctx, x0, x1, y, width=0.5, color=RULE):
    ctx.set_source_rgb(*color)
    ctx.set_line_width(width)
    ctx.move_to(x0, y)
    ctx.line_to(x1, y)
    ctx.stroke()


def vline(ctx, x, y0, y1, width=0.5, color=RULE):
    ctx.set_source_rgb(*color)
    ctx.set_line_width(width)
    ctx.move_to(x, y0)
    ctx.line_to(x, y1)
    ctx.stroke()


# --- calendar logic ----------------------------------------------------------

class Cal:
    def __init__(self, monday_first):
        self.firstweekday = 0 if monday_first else 6
        self.cal = calendar.Calendar(self.firstweekday)
        names = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
        order = [(self.firstweekday + i) % 7 for i in range(7)]
        self.day_names = [names[d] for d in order]
        self.day_initials = [names[d][0] for d in order]
        # Column index of Saturday and Sunday.
        self.weekend_cols = {order.index(5), order.index(6)}

    def weeks(self, year, month):
        return self.cal.monthdayscalendar(year, month)


def add_month(year, month, delta):
    m = month - 1 + delta
    return year + m // 12, m % 12 + 1


# --- page pieces -------------------------------------------------------------

def draw_mini_month(ctx, cal, year, month, x, y, w, title_size, num_size, row_h,
                    show_year=False, highlight_weekends=False):
    """Small month block with its top-left corner at (x, y). Returns its height."""
    col_w = w / 7
    title = calendar.month_name[month].upper()
    if show_year:
        title += f" {year}"
    set_font(ctx, title_size)
    draw_text(ctx, title, x + col_w * 0.5 - num_size * 0.3, y + title_size,
              tracking=title_size * 0.12, color=INK)

    head_y = y + title_size + row_h * 1.05
    set_font(ctx, num_size * 0.8)
    for i, ch in enumerate(cal.day_initials):
        draw_text(ctx, ch, x + col_w * (i + 0.5), head_y, align="center", color=MUTED)

    set_font(ctx, num_size)
    for r, week in enumerate(cal.weeks(year, month)):
        ny = head_y + row_h * (r + 1)
        for i, day in enumerate(week):
            if day:
                color = MUTED if (highlight_weekends and i in cal.weekend_cols) else INK
                draw_text(ctx, str(day), x + col_w * (i + 0.5), ny, align="center",
                          color=color)
    return title_size + row_h * 7.2


def draw_month_page(ctx, cal, year, month):
    # Header: year label, month name, previous/next mini months.
    set_font(ctx, 8.5)
    draw_text(ctx, str(year), X0, Y0 + 9, tracking=2.2, color=MUTED)
    set_font(ctx, 30)
    draw_text(ctx, calendar.month_name[month], X0 - 1.5, Y0 + 42, color=INK)

    mini_w, gap = 56, 14
    py, pm = add_month(year, month, -1)
    ny, nm = add_month(year, month, +1)
    for (yy, mm), mx in (((py, pm), X1 - 2 * mini_w - gap), ((ny, nm), X1 - mini_w)):
        draw_mini_month(ctx, cal, yy, mm, mx, Y0 + 0.5, mini_w,
                        title_size=5.6, num_size=5.4, row_h=6.9,
                        show_year=(yy != year))

    # Weekday labels.
    col_w = CONTENT_W / 7
    label_y = Y0 + 68
    set_font(ctx, 6.5)
    for i, name in enumerate(cal.day_names):
        draw_text(ctx, name, X0 + col_w * (i + 0.5), label_y, align="center",
                  tracking=1.2, color=MUTED)

    # Month grid: fixed overall height, row count follows the month.
    grid_top = label_y + 6
    grid_bottom = grid_top + 5.0 * PT
    weeks = cal.weeks(year, month)
    row_h = (grid_bottom - grid_top) / len(weeks)

    for r, week in enumerate(weeks):
        for i, day in enumerate(week):
            if day and i in cal.weekend_cols:
                ctx.set_source_rgb(*TINT)
                ctx.rectangle(X0 + col_w * i, grid_top + row_h * r, col_w, row_h)
                ctx.fill()

    for r in range(1, len(weeks)):
        hline(ctx, X0, X1, grid_top + row_h * r)
    for i in range(1, 7):
        vline(ctx, X0 + col_w * i, grid_top, grid_bottom)
    ctx.set_source_rgb(*FRAME)
    ctx.set_line_width(0.75)
    ctx.rectangle(X0, grid_top, CONTENT_W, grid_bottom - grid_top)
    ctx.stroke()

    set_font(ctx, 8)
    for r, week in enumerate(weeks):
        for i, day in enumerate(week):
            if day:
                draw_text(ctx, str(day), X0 + col_w * i + 4, grid_top + row_h * r + 10.5,
                          color=INK)

    # Notes area.
    notes_label_y = grid_bottom + 22
    set_font(ctx, 6.5)
    draw_text(ctx, "NOTES", X0, notes_label_y, tracking=1.6, color=MUTED)
    line_gap = 0.25 * PT
    y = notes_label_y + line_gap
    while y <= Y1 + 0.5:
        hline(ctx, X0, X1, y)
        y += line_gap


def draw_year_page(ctx, cal, year):
    set_font(ctx, 8.5)
    draw_text(ctx, "YEAR AT A GLANCE", X0, Y0 + 9, tracking=2.2, color=MUTED)
    set_font(ctx, 40)
    draw_text(ctx, str(year), X0 - 2, Y0 + 50, color=INK)
    hline(ctx, X0, X1, Y0 + 64, width=0.75, color=FRAME)

    cols, rows, gap_x = 3, 4, 20
    block_w = (CONTENT_W - gap_x * (cols - 1)) / cols
    top = Y0 + 86
    block_h = (Y1 - top) / rows
    for idx in range(12):
        r, c = divmod(idx, cols)
        draw_mini_month(ctx, cal, year, idx + 1,
                        X0 + c * (block_w + gap_x), top + r * block_h, block_w,
                        title_size=7.5, num_size=7.2, row_h=12.6,
                        highlight_weekends=True)


# --- output ------------------------------------------------------------------

def page_plan(year):
    pages = [("year", year, None)]
    pages += [("month", year, m) for m in range(1, 13)]
    pages.append(("year", year + 1, None))
    return pages


def draw_page(ctx, cal, page, bind_left=True):
    if page is None:  # blank slot
        return
    set_binding_side(bind_left)
    kind, year, month = page
    if kind == "year":
        draw_year_page(ctx, cal, year)
    else:
        draw_month_page(ctx, cal, year, month)


def draw_cut_marks(ctx, sheet_w, sheet_h):
    x = sheet_w / 2
    ctx.save()
    ctx.set_source_rgb(0.6, 0.6, 0.6)
    ctx.set_line_width(0.4)
    ctx.set_dash([3, 3])
    ctx.move_to(x, 0.45 * PT)
    ctx.line_to(x, sheet_h - 0.45 * PT)
    ctx.stroke()
    ctx.restore()
    for y0, y1 in ((0.15 * PT, 0.42 * PT), (sheet_h - 0.42 * PT, sheet_h - 0.15 * PT)):
        vline(ctx, x, y0, y1, width=0.6, color=(0, 0, 0))


def set_metadata(surface, title):
    try:
        surface.set_metadata(cairo.PDF_METADATA_TITLE, title)
        surface.set_metadata(cairo.PDF_METADATA_CREATOR, "make_calendar.py")
    except AttributeError:
        pass


def render_letter_2up_duplex(path, cal, pages, title):
    """Two-sided letter sheets: PDF pages alternate sheet front, sheet back.

    Leaf n carries pages[2n] (front, binds left) and pages[2n+1] (back, binds right).
    Each sheet holds two leaves. The sheet back is laid out with the leaves swapped,
    then rotated 180 degrees, so it comes out upright with a long-edge flip.
    """
    sheet_w, sheet_h = 11 * PT, 8.5 * PT
    surface = cairo.PDFSurface(path, sheet_w, sheet_h)
    set_metadata(surface, title)
    ctx = cairo.Context(surface)
    leaves = [(pages[i], pages[i + 1] if i + 1 < len(pages) else None)
              for i in range(0, len(pages), 2)]
    for s in range(0, len(leaves), 2):
        left, right = leaves[s], (leaves[s + 1] if s + 1 < len(leaves) else (None, None))
        sides = (
            ((left[0], right[0]), True),   # sheet front: leaf fronts, bind left
            ((right[1], left[1]), False),  # sheet back: leaf backs swapped, bind right
        )
        for slots, bind_left in sides:
            ctx.save()
            if not bind_left:
                ctx.translate(sheet_w, sheet_h)
                ctx.rotate(math.pi)
            for slot, page in enumerate(slots):
                ctx.save()
                ctx.translate(slot * PAGE_W, 0)
                draw_page(ctx, cal, page, bind_left=bind_left)
                ctx.restore()
            ctx.restore()
            if bind_left:
                draw_cut_marks(ctx, sheet_w, sheet_h)
            ctx.show_page()
    surface.finish()


def render_letter_2up(path, cal, pages, title):
    sheet_w, sheet_h = 11 * PT, 8.5 * PT
    surface = cairo.PDFSurface(path, sheet_w, sheet_h)
    set_metadata(surface, title)
    ctx = cairo.Context(surface)
    for i in range(0, len(pages), 2):
        for slot, page in enumerate(pages[i:i + 2]):
            ctx.save()
            ctx.translate(slot * PAGE_W, 0)
            draw_page(ctx, cal, page)
            ctx.restore()
        draw_cut_marks(ctx, sheet_w, sheet_h)
        ctx.show_page()
    surface.finish()


def main():
    today = datetime.date.today()
    default_year = today.year + 1 if today.month == 12 else today.year
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, default=default_year)
    ap.add_argument("--monday", action="store_true", help="start weeks on Monday")
    ap.add_argument("--outdir", default=os.path.dirname(os.path.abspath(__file__)))
    args = ap.parse_args()

    load_font()
    cal = Cal(args.monday)
    pages = page_plan(args.year)
    suffix = "-monday" if args.monday else ""
    base = os.path.join(args.outdir, f"tul-jr-calendar-{args.year}{suffix}")
    title = f"TUL Junior Monthly Calendar {args.year}"
    render_letter_2up(base + "-SingleSided.pdf", cal, pages, title)
    render_letter_2up_duplex(base + "-DoubleSided.pdf", cal, pages, title)
    for name in ("SingleSided", "DoubleSided"):
        print(f"{base}-{name}.pdf")


if __name__ == "__main__":
    main()
