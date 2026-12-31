"""
Какую цену за спин ставить: как часто казино уходит в минус и как часто игроки в плюсе.

    python tools/price_calc.py                 # таблица по ценам 4..8
    python tools/price_calc.py 5 5.5 6         # свои цены

Берёт распределение выигрыша за спин из probabilities.py (Монте-Карло для обычных
выигрышей + точный джекпот) и сворачивает его N раз (FFT) - получается распределение
суммарных выплат за N спинов.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import config as C
import probabilities as P
from engine import payout

CASINO_HORIZONS = [100, 1000, 10000]      # сколько спинов суммарно сыграют за вечер/месяц
PLAYER_HORIZONS = [1, 5, 10, 20]          # сколько спинов крутит один человек


def spin_pmf(n_mc=30_000_000):
    ids, p, v, m = P.params()
    J = C.JACKPOT_CHANCE
    mc = P.monte_carlo(p, v, m, 0.0, C.STAKE, n_mc, seed=777)   # обычные спины, без отдельного джекпота
    jp = [payout(x, m["jackpot"]) for x in v]
    top = int(max(max(mc["totals"]), max(jp)))
    pmf = np.zeros(top + 1)
    for k, c in mc["totals"].items():
        pmf[k] += (1 - J) * c / n_mc
    for s in range(len(p)):                                      # отдельный бросок на джекпот - точно
        pmf[jp[s]] += J * p[s]
    return pmf


def total_pmf(pmf, n):
    size = 1
    while size < n * (len(pmf) - 1) + 1:
        size *= 2
    f = np.fft.rfft(pmf, size)
    out = np.fft.irfft(f ** n, size)[: n * (len(pmf) - 1) + 1]
    return np.clip(out, 0, None)


def tail_ge(dist, x):
    """P(S >= x), S - целое."""
    i = max(0, int(np.ceil(x - 1e-9)))
    return float(dist[i:].sum()) if i < len(dist) else 0.0


def main(prices):
    pmf = spin_pmf()
    ks = np.arange(len(pmf))
    mean = float((pmf * ks).sum())
    sd = float(np.sqrt((pmf * (ks - mean) ** 2).sum()))
    print(f"Средний выигрыш за спин: {mean:.4f}, стандартное отклонение: {sd:.2f}")
    print(f"Безубыточная цена (RTP=100%): {mean:.4f}\n")

    dists = {n: total_pmf(pmf, n) for n in sorted(set(CASINO_HORIZONS + PLAYER_HORIZONS))}
    head = f"{'цена':>5} {'RTP':>7} {'прибыль казино/спин':>20}"
    head += "".join(f"  казино в минусе за {n:>5}" for n in CASINO_HORIZONS)
    print(head)
    for pr in prices:
        row = f"{pr:>5g} {mean / pr:>7.1%} {pr - mean:>+20.3f}"
        for n in CASINO_HORIZONS:
            row += f"  {tail_ge(dists[n], n * pr + 1e-9 + 1e-6):>22.2%}"   # выплаты строго больше выручки
        print(row)

    print("\nДоля ИГРОКОВ, которые закончили не в минусе (выплаты >= потрачено):")
    print(f"{'цена':>5}" + "".join(f"  {n:>2} спин." for n in PLAYER_HORIZONS))
    for pr in prices:
        print(f"{pr:>5g}" + "".join(f"  {tail_ge(dists[n], n * pr - 1e-9):>8.1%}" for n in PLAYER_HORIZONS))


if __name__ == "__main__":
    main([float(a) for a in sys.argv[1:]] or [4, 4.5, 5, 5.5, 6, 7, 8])
