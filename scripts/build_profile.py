"""Build every pixel-UI window of the profile README.

Usage: GITHUB_TOKEN=... python scripts/build_profile.py <user> <out_dir>
Writes win-*.svg and data.json. Recolor any SVG by editing its <style> block.
"""
import datetime
import json
import os
import sys
import urllib.request

import contrib_math as cm
import pixel_ui as ui

W = 440  # every window has the same width so they stack cleanly
CELL = 8
TOOLS = [("NumPy", "lib"), ("scikit-learn", "lib"), ("Docker", "tool"), ("Git", "tool"), ("Linux", "os")]
NABLA = [  # 9x8 pixel icon of the nabla operator
    "#########",
    "#.......#",
    ".#.....#.",
    ".#.....#.",
    "..#...#..",
    "..#...#..",
    "...#.#...",
    "....#....",
]


def github_get(path, token):
    """GET a GitHub REST endpoint and return parsed JSON."""
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-builder"},
    )
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def fetch_language_bytes(user, token):
    """Sum language bytes over the user's own non-fork public repos: bytes(l) = sum_r bytes_r(l)."""
    # shortcut: only the first 100 repos, add pagination past that
    repos = github_get(f"users/{user}/repos?per_page=100&type=owner", token)
    totals = {}
    for repo in repos:
        if repo["fork"]:
            continue
        for lang, n in github_get(f"repos/{user}/{repo['name']}/languages", token).items():
            totals[lang] = totals.get(lang, 0) + n
    return totals


def language_shares(totals):
    """Percent share of each language: p(l) = 100 * bytes(l) / sum bytes, sorted descending."""
    total = sum(totals.values())
    return [(lang, 100.0 * n / total, n) for lang, n in sorted(totals.items(), key=lambda kv: -kv[1])]


def human_bytes(n):
    """Format a byte count as 12.3K / 4.5M."""
    for unit in ("B", "K", "M", "G"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}T"


def days_in_order(A):
    """Flatten the 7xW calendar column by column into chronological daily counts."""
    return [A[i][j] for j in range(len(A[0])) for i in range(7)]


def longest_streak(days):
    """Longest run of consecutive days with at least one contribution."""
    best = run = 0
    for c in days:
        run = run + 1 if c > 0 else 0
        best = max(best, run)
    return best


def year_progress(today):
    """Fraction of the year elapsed: day_of_year / days_in_year."""
    days = 366 if today.year % 4 == 0 and (today.year % 100 != 0 or today.year % 400 == 0) else 365
    return today.timetuple().tm_yday / days, today.timetuple().tm_yday, days


def pixel_icon(bitmap, x, y, scale):
    """Draw a '#'-bitmap as ink squares."""
    return "".join(
        ui.rect(x + c * scale, y + r * scale, scale, scale, "ink")
        for r, row in enumerate(bitmap)
        for c, ch in enumerate(row)
        if ch == "#"
    )


def profile_window():
    """ITEM INFO window: nabla icon + name, role, location, goal, quote."""
    def body(cx, cy):
        icon = ui.frame(cx, cy, 72, 72, "panel") + pixel_icon(NABLA, cx + 9, cy + 12, 6)
        tx = cx + 88
        return icon + "".join([
            ui.text(tx, cy + 20, "THIEN HAO", "big"),
            ui.text(tx, cy + 36, "Mathematics Enthusiast", "t-red"),
            ui.text(tx, cy + 54, "LOC    Ho Chi Minh City, VN"),
            ui.text(tx, cy + 68, "LVL    3rd-year IT student"),
            ui.text(tx, cy + 82, "GOAL   AI researcher / SWE / DevOps"),
            ui.text(cx, cy + 108, '"The beauty of mathematics is in the patterns."', "t-dim"),
        ])
    return ui.window_svg(W, 150, "item info: thien hao", body)


def notice_window():
    """NOTICE dialog with YES / NO buttons."""
    def body(cx, cy):
        return (
            ui.text(cx, cy + 12, "You've found a mathematician!")
            + ui.text(cx, cy + 28, "Follow to receive more gradient updates?", "t-dim")
            + ui.button(cx + 90, cy + 42, 80, "[Y] YES")
            + ui.button(cx + 250, cy + 42, 80, "[N] NO")
        )
    return ui.window_svg(W, 100, "notice", body)


def inventory_window(shares):
    """INVENTORY table: languages with real byte shares, then fixed tools."""
    rows = [((lang, f"{pct:.1f}%", human_bytes(n), "lang"), "") for lang, pct, n in shares[:6]]
    rows += [((name, "-", "-", kind), "t-green") for name, kind in TOOLS]
    h = 26 + ui.LINE_H + 3 + len(rows) * ui.LINE_H + 12
    return ui.window_svg(W, h, "inventory", lambda cx, cy: ui.table(
        cx, cy, [0, 200, 270, 340], ["ITEM", "QTY", "VOL", "TYPE"], rows))


def training_window(A, today):
    """TRAINING progress bar for the year, with contribution stats below."""
    frac, day, days = year_progress(today)
    daily = days_in_order(A)

    def body(cx, cy):
        return (
            ui.text(cx, cy + 12, f"EPOCH {today.year}   day {day}/{days}")
            + ui.text(cx + W - 16, cy + 12, f"{frac:.0%}", "t-red", anchor="end")
            + ui.progress_bar(cx, cy + 20, W - 16, frac)
            + ui.text(cx, cy + 54, f"contributions (12 mo): {int(sum(daily))}"
                      f"    longest streak: {longest_streak(daily)} d", "t-dim")
        )
    return ui.window_svg(W, 92, "training...", body)


def grid_window(title, caption, M):
    """LOOT window holding one matrix drawn as pixels."""
    h = 26 + 18 + 7 * CELL + 10
    return ui.window_svg(W, h, title, lambda cx, cy: (
        ui.text(cx, cy + 10, caption) + ui.pixel_grid(M, cx, cy + 16, CELL)))


def loss_window(A):
    """Weekly loss curve window."""
    return ui.window_svg(W, 26 + 18 + 40 + 12, "loot: loss", lambda cx, cy: (
        ui.text(cx, cy + 10, "L(t) = 1 / (1 + c(t))   weekly loss")
        + ui.loss_curve(cm.weekly_loss(A), cx, cy + 18, CELL, 40)))


def terminal_window(user):
    """TERMINAL window listing contact info."""
    lines = [
        "root$ whoami",
        "thien_hao  (math, ml, rust in progress)",
        "root$ ls",
        ".math  .ml  projects/  contact.txt",
        "root$ cat contact.txt",
        f"github   github.com/{user}",
        "email    znoywho1508@gmail.com",
        "root$ _",
    ]
    h = 26 + 12 + len(lines) * ui.LINE_H + 14
    return ui.window_svg(W, h, "terminal", lambda cx, cy: ui.terminal(cx, cy, W - 16, h - 34, lines))


BANNER_W, BANNER_H = 880, 200
GD_X0, GD_LR, GD_STEPS = -3.8, 0.2, 10
SAMPLES_PER_STEP, HOLD_FRAMES, DURATION = 8, 24, 9


def plot_mapper(x0, y0, w, h, x_range, y_range):
    """Affine map from math coords to screen: px = x0 + w (x - xmin)/(xmax - xmin), py flips y."""
    (xmin, xmax), (ymin, ymax) = x_range, y_range
    return lambda x, y: (x0 + w * (x - xmin) / (xmax - xmin), y0 + h * (1 - (y - ymin) / (ymax - ymin)))


def tangent_segment(to_screen, x, half_len):
    """Screen endpoints of the tangent to f at x, slope f'(x), fixed on-screen length."""
    px, py = to_screen(x, cm.quadratic_loss(x))
    qx, qy = to_screen(x + 1, cm.quadratic_loss(x) + cm.quadratic_gradient(x))
    dx, dy = qx - px, qy - py
    n = (dx * dx + dy * dy) ** 0.5
    dx, dy = dx / n * half_len, dy / n * half_len
    return px - dx, py - dy, px + dx, py + dy


def banner_frames(xs):
    """Frames sliding along the curve between iterates, then a hold at the end: [(x, k)]."""
    frames = []
    for k in range(len(xs) - 1):
        for s in range(SAMPLES_PER_STEP):
            frames.append((xs[k] + (xs[k + 1] - xs[k]) * s / SAMPLES_PER_STEP, k))
    frames += [(xs[-1], len(xs) - 1)] * HOLD_FRAMES
    return frames


def banner_window():
    """Animated banner: a pixel ball sliding down f(x) = x^2 by gradient descent."""
    xs = cm.gradient_descent_iterates(GD_X0, GD_LR, GD_STEPS)
    frames = banner_frames(xs)

    def body(cx, cy):
        pw, ph = 420, 140
        to_screen = plot_mapper(cx + 10, cy + 6, pw, ph, (-4.2, 4.2), (0, 17.6))
        curve = " ".join("%.1f,%.1f" % to_screen(x / 10, cm.quadratic_loss(x / 10)) for x in range(-42, 43))
        out = ui.rect(cx + 10, cy + ph + 6, pw, 2, "ink")  # x axis
        out += f'<polyline points="{curve}" fill="none" stroke="{ui.INK}" stroke-width="2"/>'
        # trail of past iterates, each appears once reached
        for k, x in enumerate(xs):
            px, py = to_screen(x, cm.quadratic_loss(x))
            out += (f'<rect class="panel" x="{px - 3:.1f}" y="{py - 3:.1f}" width="6" height="6">'
                    + ui.visible_when([fk >= k for _, fk in frames], DURATION) + "</rect>")
        # tangent line = gradient direction at the current iterate
        segs = [tangent_segment(to_screen, xs[fk], 46) for _, fk in frames]
        out += f'<line stroke="{ui.GREEN}" stroke-width="2">' + "".join(
            ui.animate(a, ["%.1f" % s[i] for s in segs], DURATION, discrete=True)
            for i, a in enumerate(("x1", "y1", "x2", "y2"))) + "</line>"
        # the sliding ball
        pts = [to_screen(x, cm.quadratic_loss(x)) for x, _ in frames]
        out += ('<rect class="ink" width="10" height="10">'
                + ui.animate("x", ["%.1f" % (p[0] - 5) for p in pts], DURATION)
                + ui.animate("y", ["%.1f" % (p[1] - 5) for p in pts], DURATION) + "</rect>")
        # right panel: update rule, live values, loss bars
        rx = cx + pw + 40
        out += ui.text(rx, cy + 14, "x(k+1) = x(k) - η·f'(x(k))")
        out += ui.text(rx, cy + 30, f"f(x) = x^2    η = {GD_LR}", "t-dim")
        for k, x in enumerate(xs):
            g = ui.visible_when([fk == k for _, fk in frames], DURATION)
            out += (f"<g>{g}"
                    + ui.text(rx, cy + 54, f"k = {k:2d}   x = {x:+.4f}")
                    + ui.text(rx, cy + 70, f"f(x) = {cm.quadratic_loss(x):.4f}   f' = {cm.quadratic_gradient(x):+.4f}",
                              "t-red") + "</g>")
        bar_w, base = 28, cy + ph + 6
        for k, x in enumerate(xs):
            bh = max(1, 56 * abs(x) / abs(xs[0]))  # |x_k - x*| with x* = 0, decays as (1 - 2 lr)^k
            out += (f'<rect class="l3" x="{rx + k * (bar_w + 4)}" y="{base - bh:.1f}" width="{bar_w}" height="{bh:.1f}">'
                    + ui.visible_when([fk >= k for _, fk in frames], DURATION) + "</rect>")
        out += ui.text(rx, base - 62, "|x(k) - x*|  distance to the minimum", "t-dim")
        return out
    return ui.window_svg(BANNER_W, BANNER_H, "gradient descent.exe", body)


def build_all(user, A, totals, today):
    """Return {filename: svg} for every window plus the data dict."""
    sigma, u, v = cm.rank1_svd(A)
    A1 = cm.rank1_approximation(sigma, u, v)
    sobel = cm.sobel_magnitude(A)
    shares = language_shares(totals)
    files = {
        "banner.svg": banner_window(),
        "win-profile.svg": profile_window(),
        "win-notice.svg": notice_window(),
        "win-inventory.svg": inventory_window(shares),
        "win-training.svg": training_window(A, today),
        "win-loot-matrix.svg": grid_window("loot: A", f"A: 7x{len(A[0])} contributions as an image", A),
        "win-loot-svd.svg": grid_window(
            "loot: rank-1 svd",
            f"A₁ = σ₁ u₁ v₁^T    rel. error {cm.frobenius_relative_error(A, A1):.2f}", A1),
        "win-loot-sobel.svg": grid_window("loot: sobel", "|grad A| = sqrt((A*Gx)^2 + (A*Gy)^2)", sobel),
        "win-loss.svg": loss_window(A),
        "win-terminal.svg": terminal_window(user),
    }
    data = {"A": A, "sigma1": sigma, "u1": u, "v1": v, "A1": A1, "sobel": sobel,
            "weekly_loss": cm.weekly_loss(A), "languages": shares}
    return files, data


def self_check():
    """Shares sum to 100, streak and progress behave on tiny inputs."""
    cm.self_check()
    shares = language_shares({"Python": 3, "Dart": 1})
    assert abs(sum(p for _, p, _ in shares) - 100) < 1e-9 and shares[0][0] == "Python"
    assert longest_streak([1, 1, 0, 1, 1, 1, 0]) == 3
    frac, _, _ = year_progress(datetime.date(2026, 12, 31))
    assert frac == 1.0
    assert human_bytes(2048) == "2.0K"


if __name__ == "__main__":
    self_check()
    user, out_dir = sys.argv[1], sys.argv[2]
    token = os.environ["GITHUB_TOKEN"]
    files, data = build_all(user, cm.fetch_contribution_matrix(user, token),
                            fetch_language_bytes(user, token), datetime.date.today())
    os.makedirs(out_dir, exist_ok=True)
    for name, svg in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(svg)
    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    print(f"wrote {len(files)} windows + data.json to {out_dir}")
