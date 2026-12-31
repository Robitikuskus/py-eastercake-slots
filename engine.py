"""Правила игры без графики и звука (можно тестировать и считать вероятности отдельно)."""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import config as C

ROWS = 3
COLS = 5


@dataclass
class Win:
    pattern: str                 # id комбинации из config.PATTERNS
    symbol: str
    cells: list                  # [(row, col), ...]
    payout: int


@dataclass
class SpinResult:
    grid: list                   # grid[row][col] -> id символа
    wins: list = field(default_factory=list)
    forced_jackpot: bool = False  # джекпот выпал отдельным броском (а не случайным совпадением)

    @property
    def base_total(self) -> int:
        """Сумма выплат комбинаций без множителя за их количество."""
        return sum(w.payout for w in self.wins)

    @property
    def combo_multiplier(self) -> float:
        """x1 за одну комбинацию, дальше +COMBO_COUNT_BONUS за каждую следующую."""
        return combo_multiplier(len(self.wins))

    @property
    def total(self) -> int:
        """Итог спина: сумма комбинаций x множитель за количество (вниз до PAYOUT_STEP)."""
        return payout(self.base_total, self.combo_multiplier)

    @property
    def jackpot(self) -> bool:
        return any(w.pattern == "jackpot" for w in self.wins)

    @property
    def tier(self):
        """(название, id звука) ступени итогового выигрыша или None, если выигрыша нет."""
        if self.jackpot:
            return "ДЖЕКПОТ", "jackpot"
        found = None
        for lo, name, sound in C.WIN_TIERS:
            if self.total >= lo * C.STAKE:
                found = (name, sound)
        return found if self.total > 0 else None


def weights() -> dict:
    return {s: float(d["weight"]) for s, d in C.SYMBOLS.items()}


def values() -> dict:
    return {s: float(d["value"]) for s, d in C.SYMBOLS.items()}


def multipliers() -> dict:
    return {p: float(d["multiplier"]) for p, d in C.PATTERNS.items()}


def combo_multiplier(n: int) -> float:
    """Множитель итога за n выпавших комбинаций: 1 + COMBO_COUNT_BONUS * (n - 1)."""
    if n <= 1:
        return 1.0
    return round(1 + C.COMBO_COUNT_BONUS * (n - 1), 10)


def payout(value: float, mult: float) -> int:
    """Выплата одной комбинации. Всегда кратна C.PAYOUT_STEP (округляется вниз), а значит кратен и итог."""
    step = C.PAYOUT_STEP
    return int(value * mult / step + 1e-9) * step


def generate_grid(rng: random.Random, w: dict | None = None) -> list:
    """Каждая из 15 клеток выбирается независимо по весам символов."""
    w = w or weights()
    ids = list(w)
    ww = [w[i] for i in ids]
    return [[rng.choices(ids, ww)[0] for _ in range(COLS)] for _ in range(ROWS)]


def row_runs(row) -> list:
    """Максимальные серии одинаковых подряд длиной >= 3: [(start, length), ...]."""
    runs, c = [], 0
    while c < len(row):
        e = c
        while e + 1 < len(row) and row[e + 1] == row[c]:
            e += 1
        if e - c + 1 >= 3:
            runs.append((c, e - c + 1))
        c = e + 1
    return runs


def find_wins(grid: list, vals: dict | None = None, mults: dict | None = None) -> list:
    """Находит ВСЕ комбинации на поле 3x5 и считает выплату по каждой."""
    vals = vals or values()
    mults = mults or multipliers()
    first = grid[0][0]
    if all(grid[r][c] == first for r in range(ROWS) for c in range(COLS)):
        cells = [(r, c) for r in range(ROWS) for c in range(COLS)]
        return [Win("jackpot", first, cells, payout(vals[first], mults["jackpot"]))]

    wins = []

    def add(pattern, symbol, cells):
        wins.append(Win(pattern, symbol, cells, payout(vals[symbol], mults[pattern])))

    for r in range(ROWS):                                   # ряды
        for start, length in row_runs(grid[r]):
            add(f"h{length}", grid[r][start], [(r, k) for k in range(start, start + length)])
    for c in range(COLS):                                   # столбцы
        if grid[0][c] == grid[1][c] == grid[2][c]:
            add("v3", grid[0][c], [(r, c) for r in range(ROWS)])
    for c in range(COLS - 2):                               # диагонали
        for cells in ([(k, c + k) for k in range(3)], [(2 - k, c + k) for k in range(3)]):
            s = {grid[r][cc] for r, cc in cells}
            if len(s) == 1:
                add("d3", s.pop(), cells)
    return wins


def spin(rng: random.Random | None = None) -> SpinResult:
    """Один спин: либо отдельный бросок на джекпот, либо 15 независимых клеток."""
    rng = rng or random.Random()
    w = weights()
    if rng.random() < C.JACKPOT_CHANCE:
        ids = list(w)
        s = rng.choices(ids, [w[i] for i in ids])[0]
        grid = [[s] * COLS for _ in range(ROWS)]
        return SpinResult(grid, find_wins(grid), forced_jackpot=True)
    grid = generate_grid(rng, w)
    return SpinResult(grid, find_wins(grid))
