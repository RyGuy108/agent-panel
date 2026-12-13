"""Small, dependency-free statistics for rates measured by repeated sampling."""

import math

Z95 = 1.959963984540054


def wilson(k, n, z=Z95):
    """Wilson score interval for k successes out of n. Returns (low, high)."""
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def runs_needed(margin, p=0.5, z=Z95):
    """Samples needed so the 95% interval half-width is about `margin`.

    Uses the worst case p = 0.5 unless a rate is given. This is the number a
    customer should see before trusting a visibility or success score.
    """
    if not 0 < margin < 1:
        raise ValueError("margin must be between 0 and 1")
    p = min(max(p, 0.0), 1.0)
    var = max(p * (1 - p), 1e-4)
    return math.ceil(z * z * var / (margin * margin))


def normal_sf(x):
    return 0.5 * math.erfc(x / math.sqrt(2))


def two_proportion(k1, n1, k2, n2):
    """Two-sided test that two rates differ. Returns (difference, p value)."""
    if n1 == 0 or n2 == 0:
        return (0.0, 1.0)
    p1, p2 = k1 / n1, k2 / n2
    pooled = (k1 + k2) / (n1 + n2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    diff = p2 - p1
    if se == 0:
        return (diff, 1.0 if diff == 0 else 0.0)
    return (diff, 2 * normal_sf(abs(diff) / se))


def benjamini_hochberg(pvalues, q=0.05):
    """Return a list of booleans: which p values survive a false discovery rate of q."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: pvalues[i])
    cutoff = -1
    for rank, i in enumerate(order, start=1):
        if pvalues[i] <= q * rank / m:
            cutoff = rank
    keep = [False] * m
    for rank, i in enumerate(order, start=1):
        if rank <= cutoff:
            keep[i] = True
    return keep
