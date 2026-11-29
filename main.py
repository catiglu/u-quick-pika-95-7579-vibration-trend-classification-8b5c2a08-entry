"""Vibration trend classifier for the make.fun bounty
u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.

Reads a UTF-8 JSON line {"timestamps": [...], "values": [...]} from a .in
file in MAKEFUN_INPUT_DIR (default /input) and writes a UTF-8 JSON line
{"label": ..., "onset_time": ...} to the matching .out file in
MAKEFUN_OUTPUT_DIR (default /output).

Pure Python 3.13 standard library only. Deterministic: no randomness, no
network, no time dependence.
"""

import json
import math
import os


def _median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    if n % 2:
        return float(s[n // 2])
    return 0.5 * (s[n // 2 - 1] + s[n // 2])


def _floor_cut(values):
    """Separate a low inactive floor cluster from the active signal.

    Looks for the largest multiplicative gap between consecutive sorted
    values within the lower 70% of the data. If that gap is large enough
    the geometric mean of the two bounding values is the floor ceiling.
    Returns None when there is no distinct floor cluster.
    """
    xs = sorted(values)
    n = len(xs)
    if n < 4:
        return None
    best_ratio = 1.0
    best_k = None
    lim = int(0.7 * n)
    for k in range(1, lim + 1):
        lo = xs[k - 1]
        hi = xs[k]
        if lo > 0:
            r = hi / lo
            if r > best_ratio:
                best_ratio = r
                best_k = k
    if best_k is not None and best_ratio >= 2.5:
        return math.sqrt(xs[best_k - 1] * xs[best_k])
    return None


def _rolling_median(ys, win):
    n = len(ys)
    half = win // 2
    out = []
    for i in range(n):
        a = max(0, i - half)
        b = min(n, i + half + 1)
        out.append(_median(ys[a:b]))
    return out


def _slope(xs, ys):
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    den = sum((xs[i] - mx) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return num / den


def _departure(at, base, level, delta, hold_frac=0.6):
    """First index where baseline rises above level+delta and stays there.

    Returns the timestamp at that index, or None if never.
    """
    n = len(base)
    thresh = level + delta
    need = max(1, int(round(hold_frac * (n))))
    for i in range(n):
        if base[i] > thresh:
            # check it stays above for the rest (allow small dips)
            tail = base[i:]
            above = sum(1 for x in tail if x > thresh)
            if above >= hold_frac * len(tail):
                return at[i]
    return None


def _classify(ts, vs):
    cut = _floor_cut(vs)
    if cut is not None:
        active = [(t, v) for t, v in zip(ts, vs) if v >= cut]
    else:
        active = list(zip(ts, vs))

    m = len(active)
    if m < 15:  # Rule A
        return {"label": "insufficient_data", "onset_time": None}
    at = [a[0] for a in active]
    av = [a[1] for a in active]
    if at[-1] - at[0] < 14:  # Rule B
        return {"label": "insufficient_data", "onset_time": None}

    # big window for step/rise baseline; fine window so spikes survive
    win = max(5, m // 8)
    base = _rolling_median(av, win)
    base_fine = _rolling_median(av, 5)
    # noise: median absolute residual of raw values around the fine baseline
    noise = _median([abs(av[i] - base_fine[i]) for i in range(m)])

    k = max(6, int(round(0.2 * m)))
    k = min(k, m // 2 if m // 2 >= 3 else 3)
    level0 = _median(base[:k])          # initial regime
    level1 = _median(base[-k:])         # final regime
    scale = abs(level0) + 1e-12

    peak_i = max(range(m), key=lambda i: base_fine[i])
    peak = base_fine[peak_i]
    # local pre / post levels around the peak (robust to earlier regimes)
    pre = _median(base_fine[:peak_i]) if peak_i > 0 else level0
    post = _median(base_fine[peak_i + 1:]) if peak_i + 1 < m else level1
    prominence = peak - max(pre, post)
    recov = peak - post
    pscale = abs(pre) + 1e-12
    margin = max(6.0 * noise, 0.10 * pscale)

    # end slope over last 30%, normalized to level over that span
    tail = max(6, int(round(0.3 * m)))
    end_slope = _slope(at[-tail:], base[-tail:])
    end_rel = end_slope * (at[-1] - at[-tail]) / scale

    # ---- spike_recovery: interior peak, prominent, then recovers down ----
    interior = (peak_i > max(3, 0.10 * m)) and (peak_i < m - max(3, 0.10 * m))
    if (interior and prominence > margin and prominence > 0.20 * peak
            and recov > 0.45 * prominence and post < peak - 0.45 * prominence):
        delta = max(4.0 * noise, 0.20 * pscale)
        onset = _departure(at[:peak_i + 1], base_fine[:peak_i + 1], pre, delta)
        if onset is None:
            onset = at[peak_i]
        return {"label": "spike_recovery", "onset_time": onset}

    # ---- sustained_rise: still climbing through the end ----
    if end_rel > 0.30 and level1 > level0 + margin:
        delta = max(4.0 * noise, 0.25 * scale)
        onset = _departure(at, base, level0, delta)
        if onset is None:
            onset = at[0]
        return {"label": "sustained_rise", "onset_time": onset}

    # ---- step_stable: higher plateau, flat at the end ----
    if level1 > level0 + margin and end_rel <= 0.30:
        delta = max(4.0 * noise, 0.12 * scale)
        onset = _departure(at, base, level0, delta)
        if onset is None:
            onset = at[0]
        return {"label": "step_stable", "onset_time": onset}

    # ---- no_change ----
    return {"label": "no_change", "onset_time": None}


def main():
    ind = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    outd = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outd, exist_ok=True)
    names = sorted(f for f in os.listdir(ind) if f.endswith(".in"))
    for name in names:
        stem = name[:-3]
        with open(os.path.join(ind, name), "r", encoding="utf-8") as fh:
            data = json.loads(fh.read())
        ts = [float(x) for x in data["timestamps"]]
        vs = [float(x) for x in data["values"]]
        result = _classify(ts, vs)
        with open(os.path.join(outd, stem + ".out"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps(result) + "\n")


if __name__ == "__main__":
    main()