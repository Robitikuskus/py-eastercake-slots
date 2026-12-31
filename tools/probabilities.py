"""
Расчёт вероятностей и RTP для текущих настроек из config.py.

    python tools/probabilities.py            # точный расчёт + Монте-Карло на 20 млн спинов
    python tools/probabilities.py 100000000  # другое число спинов Монте-Карло

Нужен numpy (только для этого скрипта, самой игре он не нужен): pip install numpy

Что считается ТОЧНО (формулами и точным перебором, без случайности):
  * средний выигрыш и RTP БЕЗ множителя за количество комбинаций, вклад каждой комбинации,
  * шанс хоть какого-то выигрыша (динамическое программирование по барабанам),
  * шанс хотя бы одного 3/4/5 в ряд, столбца, диагонали, шанс джекпота.
Что оценивается Монте-Карло (с доверительным интервалом 95%):
  * распределение ИТОГОВОГО выигрыша (ступени WIN_TIERS), так как комбинации
    зависят друг от друга (общие клетки), и точная формула для суммы слишком громоздка,
  * средний выигрыш и RTP С множителем за количество комбинаций (1 + COMBO_COUNT_BONUS*(n-1)).
Монте-Карло одновременно проверяет точные цифры: они должны попасть в интервал.
"""
from __future__ import annotations

import sys
from itertools import product
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config as C
from engine import COLS, ROWS, payout, row_runs

PATTERN_IDS = ["h3", "h4", "h5", "v3", "d3", "jackpot"]


def params():
    ids = list(C.SYMBOLS)
    w = np.array([C.SYMBOLS[s]["weight"] for s in ids], dtype=float)
    v = np.array([C.SYMBOLS[s]["value"] for s in ids], dtype=float)
    m = {p: float(C.PATTERNS[p]["multiplier"]) for p in PATTERN_IDS}
    return ids, w / w.sum(), v, m


# ---------------------------------------------------------------- ТОЧНЫЙ расчёт
def exact(p, v, m, jackpot_chance, stake):
    n = len(p)
    pay = lambda s, pat: payout(v[s], m[pat])

    # --- ряд из 5 клеток: точный перебор всех n^5 вариантов
    row_hit = {"h3": 0.0, "h4": 0.0, "h5": 0.0}      # шанс, что В ЭТОМ ряду есть такая серия
    row_pay = {"h3": 0.0, "h4": 0.0, "h5": 0.0}      # средний выигрыш одного ряда
    for seq in product(range(n), repeat=COLS):
        pr = float(np.prod([p[s] for s in seq]))
        for start, length in row_runs(seq):
            row_hit[f"h{length}"] += pr
            row_pay[f"h{length}"] += pr * pay(seq[start], f"h{length}")

    # --- столбец и диагональ: три одинаковые клетки
    col_hit = float(np.sum(p ** 3))
    col_pay = float(sum(p[s] ** 3 * pay(s, "v3") for s in range(n)))
    dia_pay = float(sum(p[s] ** 3 * pay(s, "d3") for s in range(n)))

    # --- ожидаемый выигрыш по комбинациям у "обычного" поля (линейность матожидания)
    e = {
        "h3": ROWS * row_pay["h3"], "h4": ROWS * row_pay["h4"], "h5": ROWS * row_pay["h5"],
        "v3": COLS * col_pay, "d3": 2 * (COLS - 2) * dia_pay,
    }
    # естественный джекпот (все 15 одинаковые) платит ВМЕСТО остальных комбинаций - поправка
    nat_j = float(np.sum(p ** 15))
    for s in range(n):
        ps = p[s] ** 15
        e["h5"] -= ps * ROWS * pay(s, "h5")
        e["v3"] -= ps * COLS * pay(s, "v3")
        e["d3"] -= ps * 2 * (COLS - 2) * pay(s, "d3")
    # отдельный бросок на джекпот: символ по тем же весам
    forced_j_pay = float(sum(p[s] * pay(s, "jackpot") for s in range(n)))
    nat_j_pay = float(sum(p[s] ** 15 * pay(s, "jackpot") for s in range(n)))

    J = jackpot_chance
    contrib = {k: (1 - J) * x for k, x in e.items()}
    contrib["jackpot"] = (1 - J) * nat_j_pay + J * forced_j_pay
    total = sum(contrib.values())

    none_all = p_none(p, rows=True, cols=True, diags=True)
    out = {
        "contrib": contrib,
        "mean": total,
        "rtp": total / stake,
        "p_win": J + (1 - J) * (1 - none_all),
        "p_jackpot": J + (1 - J) * nat_j,
        # шанс хотя бы одной такой комбинации за спин (ряды/столбцы независимы - формула точная)
        "p_any": {
            "h3": 1 - (1 - row_hit["h3"]) ** ROWS,
            "h4": 1 - (1 - row_hit["h4"]) ** ROWS,
            "h5": 1 - (1 - row_hit["h5"]) ** ROWS,
            "rows": 1 - p_none(p, rows=True),
            "v3": 1 - (1 - col_hit) ** COLS,
            "d3": 1 - p_none(p, diags=True),
        },
    }
    return out


def p_none(p, rows=False, cols=False, diags=False):
    """
    Точная вероятность, что на естественном поле НЕТ ни одной комбинации выбранных видов.
    Барабаны (столбцы по 3 символа) идут слева направо; любая комбинация
    затрагивает не более 3 соседних барабанов, поэтому достаточно помнить два последних:
    состояние = (барабан c-1, барабан c-2), 343x343 вариантов для 7 символов.
    """
    n = len(p)
    cols_ = np.array(list(product(range(n), repeat=ROWS)), dtype=np.int8)       # (K, 3)
    K = len(cols_)
    pi = np.prod(p[cols_], axis=1)                                              # шанс каждого барабана
    const = (cols_[:, 0] == cols_[:, 1]) & (cols_[:, 1] == cols_[:, 2])
    good = (~const) if cols else np.ones(K, bool)                               # столбец не одинаков

    A = cols_[:, None, None, :]   # барабан c-2
    B = cols_[None, :, None, :]   # барабан c-1
    Cc = cols_[None, None, :, :]  # барабан c
    ok = np.ones((K, K, K), bool)
    if rows:
        for r in range(ROWS):
            ok &= ~((A[..., r] == B[..., r]) & (B[..., r] == Cc[..., r]))
    if diags:
        ok &= ~((A[..., 0] == B[..., 1]) & (B[..., 1] == Cc[..., 2]))
        ok &= ~((A[..., 2] == B[..., 1]) & (B[..., 1] == Cc[..., 0]))

    f = (pi * good)[:, None] * (pi * good)[None, :]       # f[a, b]: первые два барабана
    for _ in range(COLS - 2):
        g = np.empty_like(f)
        for b in range(K):
            g[b, :] = f[:, b] @ ok[:, b, :]
        f = g * (pi * good)[None, :]
    return float(f.sum())


# ---------------------------------------------------------------- Монте-Карло
def monte_carlo(p, v, m, jackpot_chance, stake, n_spins, seed=12345, chunk=2_000_000):
    rng = np.random.default_rng(seed)
    S = len(p)
    cdf = np.cumsum(p)
    mult = {k: m[k] for k in PATTERN_IDS}
    totals = {}                                   # итоговый выигрыш -> сколько раз
    pat_sum = dict.fromkeys(PATTERN_IDS, 0.0)
    pat_cnt = dict.fromkeys(PATTERN_IDS, 0)
    ncombo = np.zeros(20, dtype=np.int64)
    done = 0

    def pay(sym, pat):
        step = C.PAYOUT_STEP
        return np.floor(v[sym] * mult[pat] / step + 1e-9) * step

    while done < n_spins:
        N = min(chunk, n_spins - done)
        done += N
        g = np.searchsorted(cdf, rng.random((N, ROWS, COLS))).clip(0, S - 1).astype(np.int8)
        forced = rng.random(N) < jackpot_chance
        k = int(forced.sum())
        if k:
            sym = np.searchsorted(cdf, rng.random(k)).clip(0, S - 1).astype(np.int8)
            g[forced] = sym[:, None, None]
        jack = (g == g[:, :1, :1]).all(axis=(1, 2))

        tot = np.zeros(N)
        cnt = np.zeros(N, dtype=np.int64)
        per = {k_: np.zeros(N) for k_ in PATTERN_IDS}
        hit = {k_: np.zeros(N, bool) for k_ in PATTERN_IDS}

        def add(pat, mask, sym):
            mask = mask & ~jack
            amount = np.where(mask, pay(sym, pat), 0.0)
            per[pat] += amount
            hit[pat] |= mask
            nonlocal tot, cnt
            tot += amount
            cnt += mask

        for r in range(ROWS):
            s = g[:, r, :]
            e = [s[:, i] == s[:, i + 1] for i in range(COLS - 1)]
            add("h5", e[0] & e[1] & e[2] & e[3], s[:, 0])
            add("h4", e[0] & e[1] & e[2] & ~e[3], s[:, 0])
            add("h4", ~e[0] & e[1] & e[2] & e[3], s[:, 1])
            add("h3", e[0] & e[1] & ~e[2], s[:, 0])
            add("h3", ~e[0] & e[1] & e[2] & ~e[3], s[:, 1])
            add("h3", ~e[1] & e[2] & e[3], s[:, 2])
        for c in range(COLS):
            add("v3", (g[:, 0, c] == g[:, 1, c]) & (g[:, 1, c] == g[:, 2, c]), g[:, 0, c])
        for c in range(COLS - 2):
            add("d3", (g[:, 0, c] == g[:, 1, c + 1]) & (g[:, 1, c + 1] == g[:, 2, c + 2]), g[:, 0, c])
            add("d3", (g[:, 2, c] == g[:, 1, c + 1]) & (g[:, 1, c + 1] == g[:, 0, c + 2]), g[:, 2, c])
        jp = np.where(jack, pay(g[:, 0, 0], "jackpot"), 0.0)
        per["jackpot"] += jp
        hit["jackpot"] |= jack
        tot += jp
        cnt += jack

        # множитель за количество комбинаций на спине: 1 + bonus * (n - 1)
        bonus_mult = 1 + C.COMBO_COUNT_BONUS * np.maximum(cnt - 1, 0)
        tot = np.floor(tot * bonus_mult / C.PAYOUT_STEP + 1e-9) * C.PAYOUT_STEP

        for k_ in PATTERN_IDS:
            pat_sum[k_] += float(per[k_].sum())
            pat_cnt[k_] += int(hit[k_].sum())
        ncombo += np.bincount(np.minimum(cnt, 19), minlength=20)
        vals, counts = np.unique(tot.astype(np.int64), return_counts=True)
        for a, b in zip(vals.tolist(), counts.tolist()):
            totals[a] = totals.get(a, 0) + b
    return {"n": n_spins, "totals": totals, "pat_sum": pat_sum, "pat_cnt": pat_cnt, "ncombo": ncombo}


# ---------------------------------------------------------------- отчёт
def ci(k, n):
    """Доверительный интервал 95% для доли k/n (Уилсон)."""
    if n == 0:
        return 0.0, 0.0
    z, ph = 1.96, k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * (ph * (1 - ph) / n + z * z / (4 * n * n)) ** 0.5 / den
    return c - h, c + h


def odds(prob):
    return "-" if prob <= 0 else f"1 из {1 / prob:,.0f}".replace(",", " ")


def report(n_spins=20_000_000):
    ids, p, v, m = params()
    J, stake = C.JACKPOT_CHANCE, C.STAKE
    ex = exact(p, v, m, J, stake)
    mc = monte_carlo(p, v, m, J, stake, n_spins)
    n = mc["n"]
    names = {k: C.PATTERNS[k]["name"] for k in PATTERN_IDS}

    print(f"Ставка {stake}, спинов в Монте-Карло: {n:,}".replace(",", " "))
    print("\nВероятности символов в клетке:")
    for s, ps in zip(ids, p):
        print(f"  {C.SYMBOLS[s]['name']:<8} вес {C.SYMBOLS[s]['weight']:>3}  {ps:6.2%}  стоимость {C.SYMBOLS[s]['value']}")

    mean_mc = sum(k * c for k, c in mc["totals"].items()) / n
    base_mc = sum(mc["pat_sum"].values()) / n
    win_mc = sum(c for k, c in mc["totals"].items() if k > 0)
    lo, hi = ci(win_mc, n)
    print("\n=== Главное ===")
    print(f"Средний выигрыш за спин : без множителя точно {ex['mean']:.4f}   "
          f"с множителем МК {mean_mc:.4f}   (без множителя МК {base_mc:.4f})")
    print(f"RTP (возврат ставки)    : без множителя точно {ex['rtp']:.2%}   "
          f"с множителем МК {mean_mc / stake:.2%}")
    print(f"Шанс хоть чего-то выиграть: точно {ex['p_win']:.4%}  "
          f"(МК {win_mc / n:.4%}, интервал {lo:.4%}..{hi:.4%}) -> {odds(ex['p_win'])}")
    print(f"Шанс джекпота           : точно {ex['p_jackpot']:.6%}  -> {odds(ex['p_jackpot'])}")

    print("\n=== Откуда берётся выигрыш (доля RTP по комбинациям, без множителя за количество) ===")
    print(f"{'комбинация':<12}{'вклад в RTP':>12}{'точно':>10}{'МК':>10}{'шанс хоть одной за спин':>26}")
    keys = {"h3": "h3", "h4": "h4", "h5": "h5", "v3": "v3", "d3": "d3", "jackpot": "jackpot"}
    for k in PATTERN_IDS:
        ex_share = ex["contrib"][k] / ex["mean"] if ex["mean"] else 0
        mc_share = mc["pat_sum"][k] / n / ex["mean"] if ex["mean"] else 0
        pa = ex["p_any"].get(k, ex["p_jackpot"])
        print(f"{names[k]:<12}{ex['contrib'][k] / stake:>11.2%}{ex_share:>10.1%}{mc_share:>10.1%}"
              f"   {pa:>9.4%}  ({odds(pa)})")
    print(f"{'любой ряд':<12}{'':>43}   {ex['p_any']['rows']:>9.4%}  ({odds(ex['p_any']['rows'])})")

    print("\n=== Сколько комбинаций выпадает за спин (Монте-Карло) ===")
    for i, c in enumerate(mc["ncombo"]):
        if c:
            lo, hi = ci(int(c), n)
            print(f"  {i:>2}: {c / n:9.4%}  ({odds(c / n)})   95%: {lo:.4%}..{hi:.4%}")

    print("\n=== Ступени итогового выигрыша (Монте-Карло, 95% интервал) ===")
    tot = mc["totals"]
    rows = [("мимо (0)", lambda k: k == 0)]
    tiers = sorted(C.WIN_TIERS)
    for i, (lo_x, name, _) in enumerate(tiers):
        hi_x = tiers[i + 1][0] if i + 1 < len(tiers) else None
        lo_v = lo_x * stake
        hi_v = hi_x * stake if hi_x else None
        label = f"{name} (>= {lo_v:g}" + (f", < {hi_v:g})" if hi_v else ")")
        rows.append((label, (lambda a, b: (lambda k: k > 0 and k >= a and (b is None or k < b)))(lo_v, hi_v)))
    for label, f in rows:
        k = sum(c for t, c in tot.items() if f(t))
        lo, hi = ci(k, n)
        print(f"  {label:<40} {k / n:9.4%}  ({odds(k / n):>16})   {lo:.4%}..{hi:.4%}")
    big = max(tot)
    print(f"  Максимальный выигрыш в выборке: {big}  ({big / stake:g} ставок)")

    print("\n=== Распределение выигрыша ===")
    keys_sorted = sorted(tot)
    cum = 0.0
    qs = [0.5, 0.75, 0.9, 0.99, 0.999]
    acc = 0
    qi = 0
    for k in keys_sorted:
        acc += tot[k]
        while qi < len(qs) and acc / n >= qs[qi]:
            print(f"  {qs[qi]:.1%} спинов дают не больше {k} монет")
            qi += 1
    return ex, mc


if __name__ == "__main__":
    report(int(sys.argv[1]) if len(sys.argv) > 1 else 20_000_000)
