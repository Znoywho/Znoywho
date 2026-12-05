"""Math on a GitHub contribution graph: matrix A, rank-1 SVD, Sobel edges, loss curve.

Pure standard library. Drawing lives in pixel_ui.py, the entry point is build_profile.py.
"""
import json
import math
import urllib.request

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


def quadratic_loss(x):
    """Loss surface for the banner: f(x) = x^2."""
    return x * x


def quadratic_gradient(x):
    """Its derivative: f'(x) = 2x."""
    return 2.0 * x


def gradient_descent_iterates(x0, lr, steps):
    """Gradient descent: x_{k+1} = x_k - lr * f'(x_k), returns [x_0, ..., x_steps]."""
    xs = [x0]
    for _ in range(steps):
        xs.append(xs[-1] - lr * quadratic_gradient(xs[-1]))
    return xs


def level_for(value, max_value):
    """Map a value in [0, max] to a palette level 0..4 (0 = empty)."""
    if max_value <= 0 or value <= 0:
        return 0
    return min(4, 1 + int(3.999 * value / max_value))


def self_check():
    """Rank-1 matrix must be reconstructed exactly; Sobel of a constant interior is zero."""
    A = [[1.0, 2.0, 3.0], [2.0, 4.0, 6.0]]
    sigma, u, v = rank1_svd(A)
    assert frobenius_relative_error(A, rank1_approximation(sigma, u, v)) < 1e-9
    flat = [[5.0] * 5 for _ in range(5)]
    assert sobel_magnitude(flat)[2][2] == 0.0
    assert weekly_loss([[0.0], [0.0]]) == [1.0]
    xs = gradient_descent_iterates(4.0, 0.25, 3)
    assert xs == [4.0, 2.0, 1.0, 0.5]  # lr 0.25 on x^2 halves x each step
