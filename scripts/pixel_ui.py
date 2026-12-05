"""Retro pixel-game UI primitives drawn as SVG: windows, tables, buttons, progress bars, terminals.

Every color lives in style_block(), so recoloring an SVG means editing one <style>.
"""
import base64
import html
import os

from contrib_math import level_for

# Palette sampled from the reference game UI.
CREAM = "#DDD2B3"   # window body
PANEL = "#A5A298"   # title bar, empty cells
SHADOW = "#969588"
INK = "#32312F"     # borders and text
BLACK = "#1D1C1C"   # terminal background
RED = "#B8463A"
YELLOW = "#E3C567"  # selected row
GREEN = "#4A7026"  # darkened from the reference for contrast on cream
RAMP = [PANEL, "#847757", "#666057", "#514A35", BLACK]  # 5 levels, paper -> ink

FONT_PATH = os.path.join(os.path.dirname(__file__), "fonts", "PixelifySans.ttf")
FONT_SIZE = 12
LINE_H = 14
TITLE_H = 16
BORDER = 2


def font_face():
    """Embed the pixel font as base64; <img> SVGs cannot load external fonts."""
    with open(FONT_PATH, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    return f"@font-face{{font-family:Pixel;src:url(data:font/ttf;base64,{data})}}"


def style_block():
    """All colors and the font in one <style>; classes are reused by every primitive."""
    ramp = "".join(f".l{k}{{fill:{c}}}" for k, c in enumerate(RAMP))
    return (
        f"<style>{font_face()}"
        f"text{{font-family:Pixel,monospace;font-size:{FONT_SIZE}px;fill:{INK};white-space:pre}}"
        f".cream{{fill:{CREAM}}}.panel{{fill:{PANEL}}}.ink{{fill:{INK}}}.black{{fill:{BLACK}}}"
        f".yellow{{fill:{YELLOW}}}.t-light{{fill:{CREAM}}}.t-red{{fill:{RED}}}.t-green{{fill:{GREEN}}}"
        f".t-dim{{fill:{RAMP[2]}}}.big{{font-size:{FONT_SIZE * 2}px}}"
        f".loss{{fill:none;stroke:{RED};stroke-width:2}}{ramp}</style>"
    )


def svg_document(width, height, body, title):
    """Wrap body in a transparent <svg> with crisp pixel edges and an accessible title."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" shape-rendering="crispEdges" role="img">'
        f"<title>{html.escape(title)}</title>{style_block()}{body}</svg>"
    )


def text(x, y, content, cls="", anchor="start"):
    """One line of pixel text; y is the baseline. Content is XML-escaped."""
    cls_attr = f' class="{cls}"' if cls else ""
    anchor_attr = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return f'<text x="{x}" y="{y}"{cls_attr}{anchor_attr}>{html.escape(content)}</text>'


def rect(x, y, w, h, cls):
    """A filled rectangle using a palette class."""
    return f'<rect class="{cls}" x="{x}" y="{y}" width="{w}" height="{h}"/>'


def frame(x, y, w, h, fill="cream"):
    """A 2px ink border around a filled box."""
    return rect(x, y, w, h, "ink") + rect(x + BORDER, y + BORDER, w - 2 * BORDER, h - 2 * BORDER, fill)


def window(x, y, w, h, title):
    """Game window: hard drop shadow, ink border, cream body, title bar with an [X] box.
    Content area starts at (x + 8, y + TITLE_H + 8)."""
    bar_y = y + BORDER
    close_x = x + w - BORDER - TITLE_H
    return (
        rect(x + 3, y + 3, w, h, "ink")
        + frame(x, y, w, h)
        + rect(x + BORDER, bar_y, w - 2 * BORDER, TITLE_H, "panel")
        + rect(x + BORDER, bar_y + TITLE_H, w - 2 * BORDER, BORDER, "ink")
        + text(x + 8, bar_y + 12, title.upper())
        + frame(close_x + 2, bar_y + 2, TITLE_H - 4, TITLE_H - 4)
        + text(close_x + TITLE_H // 2, bar_y + 12, "x", anchor="middle")
    )


def content_origin(x, y):
    """Top-left of the usable area inside window(x, y, ...)."""
    return x + 8, y + BORDER + TITLE_H + BORDER + 6


def window_svg(w, h, title, body_fn):
    """Standalone SVG holding one window; body_fn(cx, cy) draws the content."""
    cx, cy = content_origin(0, 0)
    return svg_document(w + 3, h + 3, window(0, 0, w, h, title) + body_fn(cx, cy), title)


def button(x, y, w, label):
    """Bordered button with centered label, like [YES] / [NO]."""
    return frame(x, y, w, 18) + text(x + w // 2, y + 13, label, anchor="middle")


def progress_bar(x, y, w, fraction, segments=16):
    """Segmented progress bar: filled blocks in ink, empty in panel color."""
    assert 0.0 <= fraction <= 1.0
    out = frame(x, y, w, 16, "panel")
    seg_w = (w - 2 * BORDER - 2) // segments
    filled = round(fraction * segments)
    for k in range(segments):
        cls = "ink" if k < filled else "panel"
        out += rect(x + BORDER + 2 + k * seg_w, y + 4, seg_w - 2, 8, cls)
    return out


def table(x, y, col_xs, header, rows, highlight=0):
    """Inventory table: header row, ink rule, rows; rows[i] = (cells, text_cls).
    Row `highlight` gets a yellow selection bar."""
    out = "".join(text(x + cx, y + 11, h) for cx, h in zip(col_xs, header))
    out += rect(x, y + LINE_H, col_xs[-1] + 60, 1, "ink")
    for i, (cells, cls) in enumerate(rows):
        ry = y + LINE_H + 3 + i * LINE_H
        if i == highlight:
            out += rect(x - 2, ry, col_xs[-1] + 64, LINE_H, "yellow")
        out += "".join(text(x + cx, ry + 11, c, cls) for cx, c in zip(col_xs, cells))
    return out


def terminal(x, y, w, h, lines):
    """Black terminal panel; lines starting with 'root$' get a green prompt."""
    out = frame(x, y, w, h, "black")
    for i, line in enumerate(lines):
        ly = y + 6 + (i + 1) * LINE_H
        if line.startswith("root$"):
            out += text(x + 8, ly, "root$", "t-green") + text(x + 50, ly, line[5:].strip(), "t-light")
        else:
            out += text(x + 8, ly, line, "t-light")
    return out


def pixel_grid(M, x0, y0, cell):
    """Matrix M as square pixels; class l0..l4 by value, data-value keeps the raw number."""
    top = max(max(row) for row in M)
    return "".join(
        f'<rect class="l{level_for(v, top)}" x="{x0 + j * cell}" y="{y0 + i * cell}" '
        f'width="{cell - 1}" height="{cell - 1}" data-value="{v:.3g}"/>'
        for i, row in enumerate(M)
        for j, v in enumerate(row)
    )


def loss_curve(losses, x0, y0, cell, height):
    """L(t) as a stepped line; loss 1 at the top, like a normal loss plot."""
    pts = []
    for t, loss in enumerate(losses):
        y = y0 + (1 - loss) * height
        pts.append(f"{x0 + t * cell},{y:.1f} {x0 + (t + 1) * cell},{y:.1f}")
    return f'<polyline class="loss" points="{" ".join(pts)}"/>'


def animate(attr, values, dur, discrete=False):
    """Looping SMIL animation over evenly spaced frames; works inside <img> SVGs."""
    mode = ' calcMode="discrete"' if discrete else ""
    vals = ";".join(str(v) for v in values)
    return f'<animate attributeName="{attr}" values="{vals}" dur="{dur}s" repeatCount="indefinite"{mode}/>'


def visible_when(flags, dur):
    """Opacity animation: shown on frames where flags[i] is True."""
    return animate("opacity", ["1" if f else "0" for f in flags], dur, discrete=True)
