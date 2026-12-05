"""Turn a GitHub contribution graph into math: matrix A, rank-1 SVD, Sobel edges, loss curve.

Usage: GITHUB_TOKEN=... python scripts/contrib_math.py <user> <out_dir>
Outputs: contrib-math.svg, panel-{matrix,svd,sobel,loss}.svg, data.json.
Recolor any SVG by editing its <style> block (classes l0..l4, bg, text, loss).
Pure standard library, so the GitHub Action needs no installs.
"""
import json
import math
import os
import sys
import urllib.request

# Minimal 5-step palette (ink -> paper), low to high values.
PALETTE = ["#1F1F28", "#223249", "#2D4F67", "#7E9CD8", "#DCD7BA"]
ACCENT = "#D27E99"  # sakura pink, used for the loss curve
TEXT = "#DCD7BA"

QUERY = """query($login:String!){user(login:$login){contributionsCollection{
contributionCalendar{weeks{contributionDays{contributionCount weekday}}}}}}"""


def fetch_contribution_matrix(user, token):
    """Fetch the calendar and return A as 7 rows (weekdays) x W columns (weeks)."""
    body = json.dumps({"query": QUERY, "variables": {"login": user}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "User-Agent": "contrib-math"},
    )
    with urllib.request.urlopen(req) as resp:
        data = json.load(resp)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    A = [[0.0] * len(weeks) for _ in range(7)]
    for j, week in enumerate(weeks):
        for day in week["contributionDays"]:
            A[day["weekday"]][j] = float(day["contributionCount"])
    return A


def mat_vec(A, v):
    """Matrix-vector product: (Av)_i = sum_j A_ij v_j."""
    return [sum(a * x for a, x in zip(row, v)) for row in A]


def transpose(A):
    """Transpose: (A^T)_ij = A_ji."""
    return [list(col) for col in zip(*A)]


def norm(v):
    """Euclidean norm: ||v|| = sqrt(sum v_i^2)."""
    return math.sqrt(sum(x * x for x in v))


def rank1_svd(A, iterations=100):
    """Power iteration for the top singular triple: v <- A^T A v / ||A^T A v||, sigma_1 = ||A v||, u = A v / sigma_1."""
    At = transpose(A)
    v = [1.0] * len(At)
    for _ in range(iterations):
        w = mat_vec(At, mat_vec(A, v))
        n = norm(w)
        if n == 0:
            return 0.0, [0.0] * len(A), v
        v = [x / n for x in w]
    Av = mat_vec(A, v)
    sigma = norm(Av)
    u = [x / sigma for x in Av] if sigma else Av
    return sigma, u, v


def rank1_approximation(sigma, u, v):
    """Rank-1 reconstruction: A_1 = sigma_1 u_1 v_1^T."""
    return [[sigma * ui * vj for vj in v] for ui in u]


def convolve2d(A, K):
    """Discrete 2D convolution with zero padding: (A*K)_ij = sum_mn A_{i+m, j+n} K_mn."""
    rows, cols = len(A), len(A[0])
    out = [[0.0] * cols for _ in range(rows)]
    for i in range(rows):
        for j in range(cols):
            s = 0.0
            for m in (-1, 0, 1):
                for n in (-1, 0, 1):
                    if 0 <= i + m < rows and 0 <= j + n < cols:
                        s += A[i + m][j + n] * K[m + 1][n + 1]
            out[i][j] = s
    return out


def sobel_magnitude(A):
    """Edge strength: |grad A| = sqrt((A*Gx)^2 + (A*Gy)^2)."""
    Gx = [[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]]
    Gy = [[-1, -2, -1], [0, 0, 0], [1, 2, 1]]
    X, Y = convolve2d(A, Gx), convolve2d(A, Gy)
    return [[math.hypot(x, y) for x, y in zip(rx, ry)] for rx, ry in zip(X, Y)]


def weekly_loss(A):
    """Loss per week: L(t) = 1 / (1 + c_t), where c_t is the commits in week t."""
    return [1.0 / (1.0 + sum(col)) for col in zip(*A)]


def frobenius_relative_error(A, B):
    """Relative error: ||A - B||_F / ||A||_F."""
    diff = sum((a - b) ** 2 for ra, rb in zip(A, B) for a, b in zip(ra, rb))
    total = sum(a * a for row in A for a in row)
    return math.sqrt(diff / total) if total else 0.0


def level_for(value, max_value):
    """Map a value in [0, max] to a palette level 0..4 (0 = empty)."""
    if max_value <= 0 or value <= 0:
        return 0
    return min(4, 1 + int(3.999 * value / max_value))


def style_block():
    """One <style> holding every color, so a whole SVG is recolored by editing this block."""
    levels = "".join(f".l{k}{{fill:{c}}}" for k, c in enumerate(PALETTE))
    return (
        f"<style>{levels}.bg{{fill:{PALETTE[0]}}}text{{fill:{TEXT};font:11px monospace}}"
        f".loss{{fill:none;stroke:{ACCENT};stroke-width:2}}</style>"
    )


def svg_document(width, height, body):
    """Wrap body in an <svg> with background and the shared style block."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">{style_block()}'
        f'<rect class="bg" width="100%" height="100%" rx="6"/>{body}</svg>'
    )


def pixel_grid_svg(M, x0, y0, cell):
    """Draw matrix M as square pixels; each <rect> gets class l0..l4 and a data-value."""
    top = max(max(row) for row in M)
    rects = []
    for i, row in enumerate(M):
        for j, val in enumerate(row):
            rects.append(
                f'<rect class="l{level_for(val, top)}" x="{x0 + j * cell}" y="{y0 + i * cell}" '
                f'width="{cell - 1}" height="{cell - 1}" data-value="{val:.3g}"/>'
            )
    return "".join(rects)


def loss_curve_svg(losses, x0, y0, cell, height):
    """Draw L(t) as a stepped line; loss 1 at the top, like a normal loss plot."""
    points = []
    for t, loss in enumerate(losses):
        y = y0 + (1 - loss) * height
        points.append(f"{x0 + t * cell},{y:.1f} {x0 + (t + 1) * cell},{y:.1f}")
    return f'<polyline class="loss" points="{" ".join(points)}"/>'


CELL, PAD, LABEL_H, LOSS_H = 8, 16, 22, 40


def build_panels(A):
    """Return [(name, title, body_svg, body_height)] for every panel, drawn at y = 0."""
    sigma, u, v = rank1_svd(A)
    A1 = rank1_approximation(sigma, u, v)
    grids = [
        ("matrix", "A ∈ ℕ^(7×%d)   contributions as an image" % len(A[0]), A),
        ("svd", "A₁ = σ₁u₁v₁ᵀ   rank-1 SVD, rel. error %.2f" % frobenius_relative_error(A, A1), A1),
        ("sobel", "|∇A| = √((A∗Gx)² + (A∗Gy)²)   Sobel edges", sobel_magnitude(A)),
    ]
    panels = [
        (name, title, pixel_grid_svg(M, PAD, LABEL_H - 4, CELL), LABEL_H + 7 * CELL)
        for name, title, M in grids
    ]
    loss_body = loss_curve_svg(weekly_loss(A), PAD, LABEL_H, CELL, LOSS_H)
    panels.append(("loss", "L(t) = 1 / (1 + cₜ)   weekly loss", loss_body, LABEL_H + LOSS_H))
    return panels


def panel_group(title, body, y):
    """Place one panel's title and body at vertical offset y."""
    return f'<g transform="translate(0,{y})"><text x="{PAD}" y="12">{title}</text>{body}</g>'


def write_assets(A, out_dir):
    """Write the combined SVG, one SVG per panel, and the raw matrices as JSON."""
    os.makedirs(out_dir, exist_ok=True)
    width = PAD * 2 + len(A[0]) * CELL
    panels = build_panels(A)
    combined, y = [], PAD
    for name, title, body, h in panels:
        combined.append(panel_group(title, body, y))
        with open(os.path.join(out_dir, f"panel-{name}.svg"), "w", encoding="utf-8") as f:
            f.write(svg_document(width, h + PAD * 2, panel_group(title, body, PAD)))
        y += h + PAD
    with open(os.path.join(out_dir, "contrib-math.svg"), "w", encoding="utf-8") as f:
        f.write(svg_document(width, y, "".join(combined)))
    sigma, u, v = rank1_svd(A)
    data = {
        "palette": PALETTE, "accent": ACCENT,
        "A": A, "sigma1": sigma, "u1": u, "v1": v,
        "A1": rank1_approximation(sigma, u, v),
        "sobel": sobel_magnitude(A), "weekly_loss": weekly_loss(A),
    }
    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def self_check():
    """Rank-1 matrix must be reconstructed exactly; Sobel of a constant interior is zero."""
    A = [[1.0, 2.0, 3.0], [2.0, 4.0, 6.0]]
    sigma, u, v = rank1_svd(A)
    assert frobenius_relative_error(A, rank1_approximation(sigma, u, v)) < 1e-9
    flat = [[5.0] * 5 for _ in range(5)]
    assert sobel_magnitude(flat)[2][2] == 0.0
    assert weekly_loss([[0.0], [0.0]]) == [1.0]


if __name__ == "__main__":
    self_check()
    user, out_dir = sys.argv[1], sys.argv[2]
    write_assets(fetch_contribution_matrix(user, os.environ["GITHUB_TOKEN"]), out_dir)
    print(f"wrote assets to {out_dir}")
