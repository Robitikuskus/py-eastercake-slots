"""Безголовая проверка интерфейса: проигрывает спины с подстроенными исходами и сохраняет скриншоты в tests/_shots/."""
import os
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pygame

import config as C
import engine
import main as M

out = Path(__file__).parent / "_shots"
out.mkdir(exist_ok=True)
C.START_FULLSCREEN = False
app = M.App()
IDS = list(C.SYMBOLS)


def base():
    return [[IDS[(2 * r + 3 * c) % 7] for c in range(5)] for r in range(3)]


def put(g, cells, s):
    for r, c in cells:
        g[r][c] = s
    return g


def frames(sec):
    for _ in range(int(sec * 60)):
        app.update(1 / 60)
        app.draw()


def shot(name):
    app.draw()
    pygame.image.save(app.screen, str(out / f"{name}.png"))


def play(grid, name):
    engine.spin = lambda rng=None: engine.SpinResult(grid, engine.find_wins(grid))
    app.press_button()
    assert app.state == "spinning", app.state
    frames(3.9)
    res = app.result
    assert app.state == ("showing" if res.wins else "result"), app.state
    # дойти до середины показа второй комбинации
    while app.revealed < min(2, len(res.wins)):
        frames(0.1)
    frames(0.4)
    shot(f"{name}_reveal")
    while app.state == "showing":
        frames(0.1)
    frames(0.3)
    shot(f"{name}_result")
    return res



shot("0_idle")
assert app.session_total == 0 and app.spins == 0 and not app.can_new_player()

# крест из двух диагоналей (+ ряд из вишен, получившийся на поле сам)
g = put(base(), [(0, 0), (1, 1), (2, 2), (2, 0), (0, 2)], "cherry")
r = play(g, "1_two_diagonals")
totals = [r.total]
print("cross:", [(w.pattern, w.symbol, w.payout) for w in r.wins], "total", r.total)
assert sum(w.pattern == "d3" for w in r.wins) == 2
assert app.state == "result" and int(app.shown_total) == r.total
assert app.session_total == r.total and app.spins == 1

# ряд + столбец + диагональ вместе
g = put(base(), [(0, 1), (0, 2), (0, 3), (1, 2), (2, 2), (1, 3), (2, 4)], "bell")
r = play(g, "2_row_col_diag")
print("mix:", [(w.pattern, w.symbol, w.payout) for w in r.wins], "total", r.total)
totals.append(r.total)
assert app.session_total == sum(totals), (app.session_total, totals)

# мимо
r = play(base(), "3_nothing")
assert r.total == 0 and app.state == "result"
totals.append(0)
assert app.session_total == sum(totals)

# пропуск показа
g = put(base(), [(0, 0), (0, 1), (0, 2), (0, 3), (0, 4)], "diamond")
engine.spin = lambda rng=None: engine.SpinResult(g, engine.find_wins(g))
app.press_button()
frames(3.0)
assert app.state == "showing", app.state
mid = app.session_display()
assert sum(totals) <= mid <= sum(totals) + app.result.total
app.press_button()
assert app.state == "result" and int(app.shown_total) == app.result.total
totals.append(app.result.total)
assert app.session_total == sum(totals), (app.session_total, totals)

# джекпот
g = [["seven"] * 5 for _ in range(3)]
r = play(g, "4_jackpot")
print("jackpot:", r.total)
totals.append(r.total)
assert app.session_total == sum(totals) and app.spins == 5, (app.session_total, totals, app.spins)
assert app.session_display() == sum(totals)
shot("5_session_total")

# новый игрок: первое нажатие только просит подтверждения, оно истекает через 3 с
click = lambda: app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=app.P(*M.NEW_RECT.center)))
click()
assert app.session_total == sum(totals)
shot("6_new_player_confirm")
frames(3.5)
click()                                  # подтверждение истекло - снова только просит
assert app.session_total == sum(totals)
click()                                  # второе нажатие вовремя - сброс
assert app.session_total == 0 and app.spins == 0 and app.state == "idle" and app.result is None
shot("7_after_new_player")
assert not app.can_new_player()

# после сброса считаем с нуля
g = put(base(), [(0, 1), (0, 2), (0, 3)], "bell")
r = play(g, "8_second_player")
assert app.session_total == r.total and app.spins == 1

# ---- разные разрешения: масштаб, рамки по краям, попадание мышью в кнопки, чёткие шрифты
for (w, h) in [(1280, 720), (1920, 1080), (2560, 1440), (3840, 2160), (1920, 1200), (1366, 768), (3440, 1440)]:
    app.set_mode(False, (w, h))
    assert app.screen.get_size() == (w, h), (app.screen.get_size(), (w, h))
    k = min(w / 1280, h / 720)
    assert abs(app.k - k) < 1e-9
    # раскладка 16:9 по центру
    assert abs(app.ox - (w - 1280 * k) / 2) < 1 and abs(app.oy - (h - 720 * k) / 2) < 1
    # иконки перестроены под масштаб (внутри клетки 108 дизайн-единиц)
    assert app.assets.symbol_icons["seven"].get_width() == round(108 * k), app.assets.symbol_icons["seven"].get_size()
    assert app.assets.background.get_size() == (w, h)
    # клик в центр кнопки SPIN (в пикселях) действительно её нажимает
    app.reset_round()
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=app.P(*M.SPIN_RECT.center)))
    assert app.state == "spinning", (w, h, app.state)
    # клик мимо кнопки - ничего
    app.reset_round()
    app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(2, 2)))
    assert app.state == "idle"
    app.reset_round()
    shot(f"res_{w}x{h}")
    # весь контент внутри экрана: крайние точки панелей
    lt, rb = app.P(20, 20), app.P(1260, 700)
    assert lt[0] >= 0 and lt[1] >= 0 and rb[0] <= w and rb[1] <= h

# полный экран на родном разрешении
app.set_mode(True)
print("fullscreen size:", app.screen.get_size(), "k=%.3f" % app.k)
app.draw()
app.set_mode(False)
print("OK")