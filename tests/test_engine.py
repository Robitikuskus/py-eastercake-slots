import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import config as C
import engine
from engine import find_wins

V = engine.values()
M = engine.multipliers()
IDS = list(C.SYMBOLS)


def base():
    """Поле 3x5 без единой комбинации (символ = (2*row + 3*col) mod 7)."""
    return [[IDS[(2 * r + 3 * c) % 7] for c in range(5)] for r in range(3)]


def put(g, cells, symbol):
    for r, c in cells:
        g[r][c] = symbol
    return g


def pay(symbol, pattern):
    return engine.payout(V[symbol], M[pattern])


def pats(g):
    return sorted((w.pattern, w.symbol, w.payout) for w in find_wins(g, V, M))


class FindWins(unittest.TestCase):
    def test_no_wins(self):
        self.assertEqual(find_wins(base(), V, M), [])

    def test_row_lengths(self):
        g = base()
        put(g, [(0, c) for c in range(0, 3)], "cherry")      # 3 в ряд
        put(g, [(1, c) for c in range(1, 5)], "lemon")       # 4 в ряд
        put(g, [(2, c) for c in range(0, 5)], "bell")        # 5 в ряд
        res = [x for x in pats(g) if x[0].startswith("h")]
        self.assertEqual(res, sorted([("h3", "cherry", pay("cherry", "h3")),
                                      ("h4", "lemon", pay("lemon", "h4")),
                                      ("h5", "bell", pay("bell", "h5"))]))

    def test_row_not_from_left(self):
        g = put(base(), [(0, 1), (0, 2), (0, 3)], "bell")
        self.assertIn(("h3", "bell", pay("bell", "h3")), pats(g))

    def test_vertical(self):
        g = put(base(), [(0, 2), (1, 2), (2, 2)], "cherry")
        self.assertEqual([x for x in pats(g) if x[0] == "v3"], [("v3", "cherry", pay("cherry", "v3"))])

    def test_diagonals(self):
        down = put(base(), [(0, 1), (1, 2), (2, 3)], "seven")
        up = put(base(), [(2, 0), (1, 1), (0, 2)], "seven")
        for g in (down, up):
            self.assertEqual([x for x in pats(g) if x[0] == "d3"], [("d3", "seven", pay("seven", "d3"))])

    def test_two_diagonals_stack(self):
        """Крест из двух диагоналей: обе платятся, клетка в центре общая."""
        g = put(base(), [(0, 0), (1, 1), (2, 2), (2, 0), (0, 2)], "cherry")
        wins = [w for w in find_wins(g, V, M) if w.pattern == "d3"]
        self.assertEqual(len(wins), 2)
        self.assertIn((1, 1), wins[0].cells)
        self.assertIn((1, 1), wins[1].cells)

    def test_jackpot_replaces_everything(self):
        g = [["seven"] * 5 for _ in range(3)]
        w = find_wins(g, V, M)
        self.assertEqual([(x.pattern, x.payout) for x in w], [("jackpot", pay("seven", "jackpot"))])

    def test_total_is_sum_with_multiplier(self):
        g = put(put(base(), [(0, 2), (1, 2), (2, 2)], "cherry"), [(0, 0), (0, 1)], "cherry")
        res = engine.SpinResult(g, find_wins(g, V, M))
        n = len(res.wins)
        self.assertEqual(res.base_total, sum(w.payout for w in res.wins))
        self.assertGreater(n, 1)
        self.assertEqual(res.total, engine.payout(res.base_total, engine.combo_multiplier(n)))

    def test_combo_multiplier_by_count(self):
        b = C.COMBO_COUNT_BONUS
        self.assertEqual(engine.combo_multiplier(0), 1)
        self.assertEqual(engine.combo_multiplier(1), 1)
        for n in range(2, 12):
            self.assertAlmostEqual(engine.combo_multiplier(n), 1 + b * (n - 1))
        self.assertGreater(engine.combo_multiplier(2), 1)

    def test_cross_of_two_diagonals_and_row(self):
        """Две диагонали + ряд из трёх онигири: база 15, итог = 15 x множитель за 3 комб. (вниз до кратного 5)."""
        g = put(base(), [(0, 0), (1, 1), (2, 2), (2, 0), (0, 2)], "cherry")
        res = engine.SpinResult(g, find_wins(g, V, M))
        self.assertEqual(len(res.wins), 3)
        self.assertEqual(res.base_total, 15)
        self.assertAlmostEqual(res.combo_multiplier, 1 + 2 * C.COMBO_COUNT_BONUS)
        self.assertEqual(res.total, engine.payout(15, 1 + 2 * C.COMBO_COUNT_BONUS))
        self.assertEqual(res.total % C.PAYOUT_STEP, 0)

    def test_single_win_not_changed_by_multiplier(self):
        g = put(base(), [(0, 1), (0, 2), (0, 3)], "bell")
        res = engine.SpinResult(g, find_wins(g, V, M))
        self.assertEqual(len(res.wins), 1)
        self.assertEqual(res.total, res.base_total)
        self.assertEqual(res.total, pay("bell", "h3"))

    def test_jackpot_has_single_combo_and_multiplier_one(self):
        g = [["seven"] * 5 for _ in range(3)]
        res = engine.SpinResult(g, find_wins(g, V, M))
        self.assertEqual(len(res.wins), 1)
        self.assertEqual(res.combo_multiplier, 1)
        self.assertEqual(res.total, pay("seven", "jackpot"))

    def test_total_rule_on_random_spins(self):
        rng = random.Random(31)
        for _ in range(3000):
            r = engine.spin(rng)
            self.assertEqual(r.base_total, sum(w.payout for w in r.wins))
            self.assertEqual(r.total, engine.payout(r.base_total, engine.combo_multiplier(len(r.wins))))
            if len(r.wins) <= 1:
                self.assertEqual(r.total, r.base_total)


class Payouts(unittest.TestCase):
    def test_every_payout_is_multiple_of_step(self):
        step = C.PAYOUT_STEP
        for s in C.SYMBOLS:
            for p in C.PATTERNS:
                self.assertEqual(pay(s, p) % step, 0)
                self.assertGreaterEqual(pay(s, p), step, f"{s}/{p} платит 0")
        rng = random.Random(7)
        for _ in range(20000):
            r = engine.spin(rng)
            self.assertEqual(r.total % step, 0)
            for w in r.wins:
                self.assertEqual(w.payout % step, 0)

    def test_rounding_down(self):
        old = C.PAYOUT_STEP
        C.PAYOUT_STEP = 5
        try:
            self.assertEqual(engine.payout(7.5, 1), 5)
            self.assertEqual(engine.payout(10, 1.5), 15)
            self.assertEqual(engine.payout(15, 1), 15)
        finally:
            C.PAYOUT_STEP = old


class Spin(unittest.TestCase):
    def test_forced_jackpot(self):
        old = C.JACKPOT_CHANCE
        C.JACKPOT_CHANCE = 1.0
        try:
            r = engine.spin(random.Random(1))
        finally:
            C.JACKPOT_CHANCE = old
        self.assertTrue(r.jackpot and r.forced_jackpot)
        self.assertEqual(len({c for row in r.grid for c in row}), 1)
        self.assertEqual(r.tier[0], "ДЖЕКПОТ")

    def test_no_forced_jackpot_when_zero(self):
        old = C.JACKPOT_CHANCE
        C.JACKPOT_CHANCE = 0.0
        try:
            self.assertFalse(any(engine.spin(random.Random(i)).forced_jackpot for i in range(300)))
        finally:
            C.JACKPOT_CHANCE = old

    def test_tiers_monotonic(self):
        names = [t[1] for t in C.WIN_TIERS]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual([t[0] for t in C.WIN_TIERS], sorted(t[0] for t in C.WIN_TIERS))
        for _, _, sound in C.WIN_TIERS:
            self.assertIn(sound, C.SOUND_PATHS)

    def test_matches_exact_probabilities(self):
        """Реальный engine.spin даёт то же, что точный расчёт (шанс выигрыша и средний выигрыш)."""
        try:
            import probabilities
        except ImportError:
            self.skipTest("нет numpy")
        ids, p, v, m = probabilities.params()
        # без отдельного броска на джекпот: он слишком редкий для небольшой выборки
        ex = probabilities.exact(p, v, m, 0.0, C.STAKE)
        old = C.JACKPOT_CHANCE
        C.JACKPOT_CHANCE = 0.0
        try:
            rng = random.Random(2024)
            n = 150_000
            pays = [engine.spin(rng).base_total for _ in range(n)]
        finally:
            C.JACKPOT_CHANCE = old
        mean = sum(pays) / n
        sd = (sum((x - mean) ** 2 for x in pays) / n) ** 0.5
        p_win = sum(x > 0 for x in pays) / n
        self.assertAlmostEqual(p_win, ex["p_win"], delta=4.5 * (0.25 / n) ** 0.5)
        self.assertAlmostEqual(mean, ex["mean"], delta=4.5 * sd / n ** 0.5)

    def test_rtp_is_sane(self):
        try:
            import probabilities
        except ImportError:
            self.skipTest("нет numpy")
        ids, p, v, m = probabilities.params()
        rtp = probabilities.exact(p, v, m, C.JACKPOT_CHANCE, C.STAKE)["rtp"]
        self.assertTrue(0.85 < rtp < 1.1, rtp)   # база без множителя за количество комбинаций
        # с множителем за количество комбинаций (оценка Монте-Карло)
        mc = probabilities.monte_carlo(p, v, m, C.JACKPOT_CHANCE, C.STAKE, 150_000, seed=7)
        rtp_mc = sum(k * c for k, c in mc["totals"].items()) / mc["n"] / C.STAKE
        self.assertTrue(0.85 < rtp_mc < 1.25, rtp_mc)
        self.assertGreater(rtp_mc, rtp)          # множитель только добавляет


if __name__ == "__main__":
    unittest.main()
