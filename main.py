"""EasterCake - слот-машина 3x5 в духе Clover Pit (один спин за попытку).  Запуск: python main.py"""
from __future__ import annotations

import math
import random
import sys

import pygame

import config as C
import engine
from assets import Assets, draw_fallback_symbol, resolve
from engine import COLS, ROWS

# Вся раскладка задана в «дизайн-координатах» 1280x720; на экран они переводятся множителем self.k
# (см. App.apply_size), поэтому игра одинаково выглядит на 720p, 1080p, 2K, 4K и т.д.
W, H = C.DESIGN_SIZE
CELL, GAP = C.CELL_SIZE, C.CELL_GAP
STEP = CELL + GAP
REEL_W = COLS * CELL + (COLS - 1) * GAP
REEL_H = ROWS * CELL + (ROWS - 1) * GAP
REEL_X = (W - REEL_W) // 2
REEL_Y = 176
FRAME_PAD = 22

SPIN_RECT = pygame.Rect(W // 2 - 160, 628, 320, 72)
NEW_RECT = pygame.Rect(W // 2 + 180, 636, 190, 56)    # «Новый игрок» справа от SPIN
GREY = C.COLOR_GREY
WHITE = (255, 255, 255)


def cell_pos(row, col):
    return REEL_X + col * STEP, REEL_Y + row * STEP


def ease_out(u):
    return 1 - (1 - u) ** 2


def combo_color(i):
    return C.COMBO_COLORS[i % len(C.COMBO_COLORS)]


class Reel:
    """Один барабан: лента символов, которая прокручивается вниз и тормозит."""

    def __init__(self, col):
        self.col = col
        self.strip = []
        self.pos = 0.0
        self.total = 0
        self.t0 = 0.0
        self.duration = 1.0
        self.spinning = False

    def start(self, prev_col, final_col, now, rng, ids):
        self.duration = C.REEL_SPIN_TIME + self.col * C.REEL_STOP_DELAY
        n_extra = max(6, round(C.REEL_SYMBOLS_PER_SEC * self.duration))
        extra = [rng.choice(ids) for _ in range(n_extra)]
        # индексы 0..2 - итог, в конце - то, что было на экране до спина
        self.strip = list(final_col) + extra + list(prev_col)
        self.total = len(self.strip) - ROWS
        self.pos = float(self.total)
        self.t0 = now
        self.spinning = True

    def set_static(self, col_symbols):
        self.strip = list(col_symbols)
        self.pos = 0.0
        self.spinning = False

    def update(self, now) -> bool:
        """True в тот кадр, когда барабан остановился."""
        if not self.spinning:
            return False
        u = min(1.0, (now - self.t0) / self.duration)
        self.pos = self.total * (1 - ease_out(u))
        if u >= 1.0:
            self.pos = 0.0
            self.spinning = False
            return True
        return False


def enable_dpi_awareness():
    """Без этого Windows с масштабированием 125-200% растягивает окно и всё мылится."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class App:
    def __init__(self):
        enable_dpi_awareness()
        pygame.init()
        pygame.display.set_caption(C.WINDOW_TITLE)
        self.k, self.ox, self.oy = 1.0, 0.0, 0.0
        self.cache = {}                # масштабированные картинки/панели под текущее разрешение
        self.fonts = {}
        self.fullscreen = False
        self.screen = None
        self.assets = None
        self.set_mode(C.START_FULLSCREEN)
        self.assets = Assets()
        self.apply_size()
        self.snd = self.assets.sounds
        icon = self.assets.window_icon or draw_fallback_symbol("clover", 64)
        pygame.display.set_icon(icon)

        self.rng = random.Random()
        self.reels = [Reel(c) for c in range(COLS)]
        self.ids = list(C.SYMBOLS)
        self.particles = []
        self.now = 0.0
        self.running = True
        self.session_total = 0         # сумма всех выигрышей текущего игрока
        self.spins = 0                 # сколько спинов сыграно
        self.new_confirm_until = 0.0   # до какого момента ждём повторного нажатия «Новый игрок»
        self.grid = engine.generate_grid(self.rng)
        self.reset_round()
        for c, reel in enumerate(self.reels):
            reel.set_static([self.grid[r][c] for r in range(ROWS)])
        self.snd.start_music()

    # ------------------------------------------------------------ окно и масштаб
    def set_mode(self, fullscreen: bool, size=None):
        """Полный экран - родное разрешение монитора; окно - произвольного размера."""
        self.fullscreen = fullscreen
        if fullscreen:
            try:
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN, display=C.FULLSCREEN_DISPLAY)
            except pygame.error:          # такого монитора нет - идём на основной
                self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.screen = pygame.display.set_mode(size or C.WINDOW_SIZE, pygame.RESIZABLE)
        if self.assets is not None:
            self.apply_size()

    def apply_size(self):
        """Пересчитать масштаб и картинки под текущий размер экрана (раскладка 16:9 по центру)."""
        self.screen = pygame.display.get_surface()
        sw, sh = self.screen.get_size()
        self.k = min(sw / W, sh / H)
        self.ox = (sw - W * self.k) / 2
        self.oy = (sh - H * self.k) / 2
        self.cache.clear()
        self.fonts.clear()
        self.assets.rebuild(self.k, (sw, sh))

    def S(self, v):
        """Длина из дизайн-единиц в пиксели."""
        return max(1, int(round(v * self.k))) if v else 0

    def P(self, x, y):
        """Точка из дизайн-координат в пиксели экрана."""
        return int(round(self.ox + x * self.k)), int(round(self.oy + y * self.k))

    def R(self, x, y, w, h):
        """Прямоугольник из дизайн-координат в пиксели (края считаются отдельно - без щелей)."""
        x0, y0 = self.P(x, y)
        x1, y1 = self.P(x + w, y + h)
        return pygame.Rect(x0, y0, max(1, x1 - x0), max(1, y1 - y0))

    def D(self, pos):
        """Пиксели экрана (например, мышь) -> дизайн-координаты."""
        return (pos[0] - self.ox) / self.k, (pos[1] - self.oy) / self.k

    def mouse(self):
        return self.D(pygame.mouse.get_pos())

    # ------------------------------------------------------------ состояние
    def reset_round(self):
        self.state = "idle"        # idle -> spinning -> showing -> result -> (spinning ...)
        self.result = None
        self.show_t0 = 0.0
        self.revealed = 0          # сколько комбинаций уже показано
        self.target_total = 0      # сумма показанных комбинаций
        self.shown_total = 0.0     # анимированный счётчик
        self.last_tick = 0.0
        self.burst_until = 0.0
        self.particles.clear()

    def press_spin(self):
        """SPIN / ЕЩЁ РАЗ: один спин."""
        if self.state not in ("idle", "result"):
            return
        self.snd.play("click")
        self.new_confirm_until = 0.0
        prev = [row[:] for row in self.grid]
        self.reset_round()
        self.spins += 1
        self.result = engine.spin(self.rng)
        self.grid = self.result.grid
        for c, reel in enumerate(self.reels):
            reel.start([prev[r][c] for r in range(ROWS)],
                       [self.grid[r][c] for r in range(ROWS)],
                       self.now, self.rng, self.ids)
        self.state = "spinning"
        self.snd.start_loop("spin")

    def reels_stopped(self):
        self.snd.stop_loop()
        self.state = "showing"
        self.show_t0 = self.now

    def reveal_end(self):
        n = len(self.result.wins)
        return C.RESULT_PAUSE + (n * C.COMBO_SHOW_TIME + C.TOTAL_PAUSE if n else 0)

    def skip(self):
        if self.state == "showing":
            self.revealed = len(self.result.wins)
            self.target_total = self.result.base_total
            self.shown_total = float(self.result.base_total)
            self.show_result()

    def session_display(self) -> int:
        """ИТОГО игрока: пока идёт показ комбинаций, текущий спин плавно добавляется к сумме."""
        extra = int(self.shown_total) if self.state == "showing" else 0
        return self.session_total + extra

    def can_new_player(self) -> bool:
        return self.state in ("idle", "result") and self.spins > 0

    def press_new_player(self):
        """Новый игрок: сброс всего. Чтобы не стереть итог случайно - нужно нажать дважды."""
        if not self.can_new_player():
            return
        if self.now > self.new_confirm_until:
            self.new_confirm_until = self.now + 3.0
            self.snd.play("click")
            return
        self.snd.play("click")
        self.session_total = 0
        self.spins = 0
        self.new_confirm_until = 0.0
        self.grid = engine.generate_grid(self.rng)
        self.reset_round()
        for c, reel in enumerate(self.reels):
            reel.set_static([self.grid[r][c] for r in range(ROWS)])

    def show_result(self):
        self.state = "result"
        res = self.result
        self.shown_total = float(res.total)
        self.session_total += res.total
        tier = res.tier
        self.snd.play(tier[1] if tier else "lose")
        if res.total > 0:
            self.spawn_coins(min(150, 15 + res.total * 2))
        if res.jackpot:
            self.burst_until = self.now + 4.0

    # ------------------------------------------------------------ события
    def toggle_fullscreen(self):
        self.set_mode(not self.fullscreen)

    def handle_event(self, e):
        if e.type == pygame.QUIT:
            self.running = False
        elif e.type in (pygame.VIDEORESIZE, getattr(pygame, "WINDOWSIZECHANGED", -1)):
            surf = pygame.display.get_surface()
            if surf is not None and surf.get_size() != self.screen.get_size():
                self.apply_size()
        elif e.type == pygame.KEYDOWN:
            name = pygame.key.name(e.key)
            if name in C.KEY_QUIT:
                if self.fullscreen:
                    self.set_mode(False)
                else:
                    self.running = False
            elif name in C.KEY_FULLSCREEN:
                self.toggle_fullscreen()
            elif name in C.KEY_MUTE:
                self.snd.toggle_mute()
            elif name in C.KEY_SPIN:
                self.press_button()
            elif name in C.KEY_NEW_PLAYER:
                self.press_new_player()
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = self.D(e.pos)
            if SPIN_RECT.collidepoint(pos):
                self.press_button()
            elif NEW_RECT.collidepoint(pos):
                self.press_new_player()

    def press_button(self):
        if self.state in ("idle", "result"):
            self.press_spin()
        elif self.state == "showing":
            self.skip()

    # ------------------------------------------------------------ обновление
    def update(self, dt):
        self.now += dt
        if self.state == "spinning":
            for reel in self.reels:
                if reel.update(self.now):
                    self.snd.play("reel_stop")
            if not any(r.spinning for r in self.reels):
                self.reels_stopped()
        elif self.state == "showing":
            wins = self.result.wins
            t = self.now - self.show_t0
            started = 0 if t < C.RESULT_PAUSE else min(
                len(wins), int((t - C.RESULT_PAUSE) / C.COMBO_SHOW_TIME) + 1)
            while self.revealed < started:
                self.target_total += wins[self.revealed].payout
                self.revealed += 1
                self.snd.play("combo")
            if self.shown_total < self.target_total:
                diff = self.target_total - self.shown_total
                self.shown_total = min(self.target_total,
                                       self.shown_total + max(C.COIN_COUNT_SPEED, diff * 3) * dt)
                if self.now - self.last_tick > 0.07:
                    self.snd.play("coin")
                    self.last_tick = self.now
            if t >= self.reveal_end() and self.shown_total >= self.target_total:
                self.show_result()
        elif self.state == "result" and self.now < self.burst_until and int(self.now * 8) != int((self.now - dt) * 8):
            self.spawn_coins(25)
        for p in self.particles:
            p["vy"] += 900 * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["life"] -= dt
        self.particles = [p for p in self.particles if p["life"] > 0 and p["y"] < H + 60]

    def spawn_coins(self, n):
        for _ in range(n):
            self.particles.append({
                "x": W / 2 + self.rng.uniform(-220, 220), "y": REEL_Y + REEL_H / 2,
                "vx": self.rng.uniform(-350, 350), "vy": self.rng.uniform(-800, -250),
                "life": self.rng.uniform(1.0, 2.2), "r": self.rng.randint(5, 10)})

    # ------------------------------------------------------------ рисование
    def font(self, size, bold=False):
        """size - в дизайн-единицах; шрифт создаётся сразу нужного пиксельного размера."""
        px = max(8, int(round(size * self.k)))
        key = (px, bold)
        if key not in self.fonts:
            path = resolve(C.FONT_PATH) if C.FONT_PATH else None
            if path and path.is_file():
                f = pygame.font.Font(str(path), px)
                f.set_bold(bold)
            elif C.FONT_NAME:
                f = pygame.font.SysFont(C.FONT_NAME, px, bold=bold)
            else:
                f = pygame.font.Font(None, int(px * 1.15))
                f.set_bold(bold)
            self.fonts[key] = f
        return self.fonts[key]

    def fit(self, s, size, bold, max_w):
        """Уменьшает размер шрифта, пока строка не влезет в max_w (дизайн-единицы)."""
        if max_w:
            limit = max_w * self.k
            while size > 9 and self.font(size, bold).size(s)[0] > limit:
                size -= 1
        return size

    def text(self, s, size, color=C.COLOR_TEXT, pos=(0, 0), anchor="topleft", bold=False, shadow=True,
             max_w=None, outline=False):
        size = self.fit(s, size, bold, max_w)
        f = self.font(size, bold)
        p = self.P(*pos)
        off = self.S(2)
        if outline:                                   # чёрная обводка вокруг букв
            sh = f.render(s, True, (0, 0, 0))
            for dx in (-off, 0, off):
                for dy in (-off, 0, off):
                    if dx or dy:
                        self.screen.blit(sh, sh.get_rect(**{anchor: (p[0] + dx, p[1] + dy)}))
        elif shadow:
            sh = f.render(s, True, (0, 0, 0))
            self.screen.blit(sh, sh.get_rect(**{anchor: (p[0] + off, p[1] + off)}))
        img = f.render(s, True, color)
        rect = img.get_rect(**{anchor: p})
        self.screen.blit(img, rect)
        return rect

    def text_parts(self, parts, size, center, bold=True, max_w=None):
        """Одна строка из кусочков разного цвета, центрированная по center."""
        whole = "".join(t for t, _ in parts)
        size = self.fit(whole, size, bold, max_w)
        f = self.font(size, bold)
        widths = [f.size(t)[0] for t, _ in parts]
        cx, cy = self.P(*center)
        x = cx - sum(widths) // 2
        off = self.S(2)
        for (t, col), w in zip(parts, widths):
            sh = f.render(t, True, (0, 0, 0))
            self.screen.blit(sh, sh.get_rect(midleft=(x + off, cy + off)))
            img = f.render(t, True, col)
            self.screen.blit(img, img.get_rect(midleft=(x, cy)))
            x += w

    def panel(self, x, y, w, h, alpha=C.PANEL_ALPHA, radius=C.PANEL_RADIUS):
        rect = self.R(x, y, w, h)
        key = ("panel", rect.size, alpha)
        if key not in self.cache:
            s = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(s, (*C.COLOR_PANEL, alpha), s.get_rect(), border_radius=self.S(radius))
            pygame.draw.rect(s, (*C.COLOR_PANEL_BORDER, 255), s.get_rect(), width=self.S(2), border_radius=self.S(radius))
            self.cache[key] = s
        self.screen.blit(self.cache[key], rect.topleft)

    def scaled(self, name, raw, size, dim=False):
        """Картинка raw, масштабированная до size (кэшируется до смены разрешения)."""
        key = (name, size, dim)
        if key not in self.cache:
            img = pygame.transform.smoothscale(raw, size)
            if dim:
                img.fill((90, 90, 90, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.cache[key] = img
        return self.cache[key]

    def button(self, rect, label, enabled=True, sub=None, color=(200, 60, 60), size=42, img_key=None):
        r = self.R(rect.x, rect.y, rect.w, rect.h)
        hover = enabled and rect.collidepoint(self.mouse())
        raw = self.assets.raw_buttons.get(img_key) if img_key else None
        if raw:
            self.screen.blit(self.scaled(f"btn_{img_key}", raw, r.size, dim=not enabled), r)
        else:
            base = color if enabled else (70, 70, 80)
            if hover:
                base = tuple(min(255, c + 35) for c in base)
            rad = self.S(18)
            pygame.draw.rect(self.screen, (0, 0, 0), r.move(0, self.S(5)), border_radius=rad)
            pygame.draw.rect(self.screen, base, r, border_radius=rad)
            pygame.draw.rect(self.screen, (255, 255, 255), r, width=self.S(3), border_radius=rad)
        cx = rect.centerx
        top = rect.centery - (C.BUTTON_TEXT_SHIFT if raw else 0)
        cy = top - ((7 if rect.height < 60 else 9) if sub else 0)
        if raw:      # светлая картинка-кнопка: тёмный текст без тени
            tcol = C.BUTTON_TEXT_COLOR if enabled else C.BUTTON_TEXT_DISABLED
            scol = (60, 60, 66) if enabled else C.BUTTON_TEXT_DISABLED
        else:
            tcol = C.COLOR_TEXT if enabled else (150, 150, 160)
            scol = (230, 230, 230) if enabled else (130, 130, 140)
        max_w = rect.width - 24
        self.text(label, size, tcol, (cx, cy), "center", bold=True, shadow=not raw, max_w=max_w)
        if sub:
            self.text(sub, 20, scol, (cx, top + (15 if rect.height < 60 else 20)), "center",
                      shadow=not raw, max_w=max_w)

    def draw_reels(self):
        fx, fy = REEL_X - FRAME_PAD, REEL_Y - FRAME_PAD
        fw, fh = REEL_W + 2 * FRAME_PAD, REEL_H + 2 * FRAME_PAD
        frame = self.R(fx, fy, fw, fh)
        if self.assets.raw_machine:
            self.screen.blit(self.scaled("machine", self.assets.raw_machine, frame.size), frame)
        else:
            rad = self.S(26)
            pygame.draw.rect(self.screen, (0, 0, 0), frame.move(0, self.S(6)), border_radius=rad)
            pygame.draw.rect(self.screen, (120, 70, 30), frame, border_radius=rad)
            pygame.draw.rect(self.screen, C.COLOR_GOLD, frame, width=self.S(5), border_radius=rad)
            pygame.draw.rect(self.screen, (25, 18, 35), frame.inflate(-self.S(14), -self.S(14)),
                             border_radius=self.S(18))

        raw_cell = self.assets.raw_cell_bg
        for c, reel in enumerate(self.reels):
            x = REEL_X + c * STEP
            self.screen.set_clip(self.R(x, REEL_Y, CELL, REEL_H))
            first = max(0, int(reel.pos) - 1)
            last = min(len(reel.strip) - 1, int(reel.pos) + ROWS + 1)
            for i in range(first, last + 1):
                cell = self.R(x, REEL_Y + (i - reel.pos) * STEP, CELL, CELL)
                if raw_cell:
                    self.screen.blit(self.scaled("cell", raw_cell, cell.size), cell)
                else:
                    pygame.draw.rect(self.screen, C.COLOR_CELL, cell, border_radius=self.S(14))
                icon = self.assets.symbol_icons[reel.strip[i]]
                self.screen.blit(icon, icon.get_rect(center=cell.center))
            self.screen.set_clip(None)

    def draw_combos(self):
        """Подсветка выпавших комбинаций. Каждая - своим цветом; пересекающиеся рамки вложены друг в друга."""
        res = self.result
        if not res or not res.wins:
            return
        if self.state == "showing":
            shown = self.revealed
        elif self.state == "result":
            shown = len(res.wins)
        else:
            return
        pulse = 0.5 + 0.5 * math.sin(self.now * 10)
        layers = {}
        for i in range(shown):
            win = res.wins[i]
            col = combo_color(i)
            current = self.state == "showing" and i == shown - 1
            width = self.S((5 + int(3 * pulse)) if current else 3)
            centers = []
            for cell in win.cells:
                layer = layers.get(cell, 0)
                layers[cell] = layer + 1
                x, y = cell_pos(*cell)
                grow = 5 - 7 * layer
                if CELL + 2 * grow > 20:
                    pygame.draw.rect(self.screen, col, self.R(x - grow, y - grow, CELL + 2 * grow, CELL + 2 * grow),
                                     width=width, border_radius=self.S(16))
                centers.append(self.P(x + CELL / 2, y + CELL / 2))
            if len(centers) > 1 and win.pattern != "jackpot":
                pygame.draw.lines(self.screen, col, False, centers, self.S(7 if current else 4))
            if current:
                mx = sum(p[0] for p in centers) // len(centers)
                my = sum(p[1] for p in centers) // len(centers)
                img = self.font(40, True).render(f"+{win.payout}", True, col)
                pill = img.get_rect(center=(mx, my)).inflate(self.S(26), self.S(12))
                pygame.draw.rect(self.screen, (15, 10, 25), pill, border_radius=self.S(14))
                pygame.draw.rect(self.screen, col, pill, width=self.S(3), border_radius=self.S(14))
                self.screen.blit(img, img.get_rect(center=pill.center))

    def messages(self):
        """(крупная строка, цвет, мелкая строка)."""
        res = self.result
        if self.state == "idle":
            return "Нажми SPIN!", C.COLOR_TEXT, f"условная ставка: {C.STAKE}"
        if self.state == "spinning":
            return "Крутим...", C.COLOR_TEXT, ""
        if self.state == "showing":
            if not res.wins or self.revealed == 0:
                return "", C.COLOR_TEXT, ""
            win = res.wins[self.revealed - 1]
            # название белым, сумма - цветом текущей комбинации
            parts = [(f"{C.PATTERNS[win.pattern]['name']}: {C.SYMBOLS[win.symbol]['name']}  ", WHITE),
                     (f"+{win.payout}", combo_color(self.revealed - 1))]
            n = len(res.wins)
            m = res.combo_multiplier
            mult_txt = f"  ·  множитель за {n} комб.: ×{m:g}" if m > 1 else ""
            return parts, WHITE, f"выпало комбинаций: {self.revealed} из {n}{mult_txt}"
        # result
        if res.total <= 0:
            return "Мимо!", (190, 190, 200), "ничего не выпало, попробуй ещё раз"
        tier = res.tier
        col = C.COLOR_GOLD
        if res.jackpot:
            hue = (self.now * 120) % 360
            c = pygame.Color(0)
            c.hsva = (hue, 70, 100, 100)
            col = (c.r, c.g, c.b)
        n = len(res.wins)
        m = res.combo_multiplier
        mult_part = f"  -  множитель ×{m:g} за {n} комб." if m > 1 else ""
        sub = f"{tier[0]}  -  комбинаций: {n}{mult_part}  -  это x{res.total / C.STAKE:.1f} от ставки"
        return f"ВЫИГРЫШ: +{res.total}", col, sub

    def draw_side_panels(self):
        res = self.result
        self.panel(20, 20, 240, 680)
        self.text("ВЫПАЛО", 26, WHITE, (40, 34), bold=True, max_w=200)
        shown = []
        if res and self.state == "showing":
            shown = res.wins[:self.revealed]
        elif res and self.state == "result":
            shown = res.wins
        if not shown:
            hint = "пока ничего" if self.state != "idle" else "после спина здесь\nпоявятся комбинации"
            for k, line in enumerate(hint.split("\n")):
                self.text(line, 22, (140, 146, 154), (40, 72 + 24 * k), max_w=200)
        MAX_ROWS = 9
        if len(shown) > MAX_ROWS:
            self.text(f"... и ещё {len(shown) - MAX_ROWS}", 20, GREY, (40, 70 + MAX_ROWS * 46), max_w=200)
        for i, win in enumerate(shown[:MAX_ROWS]):
            y = 70 + i * 46
            col = combo_color(i)
            pygame.draw.rect(self.screen, col, self.R(36, y + 2, 6, 38), border_radius=self.S(3))
            self.text(C.PATTERNS[win.pattern]["name"], 22, col, (50, y), bold=True, max_w=112)
            self.text(C.SYMBOLS[win.symbol]["name"], 20, GREY, (50, y + 22), max_w=112)
            self.text(f"+{win.payout}", 28, C.COLOR_TEXT, (244, y + 12), "midright", bold=True, max_w=80)
        # выигрыш в этом спине
        line_col = (90, 90, 110)
        pygame.draw.line(self.screen, line_col, self.P(36, 530), self.P(244, 530), self.S(2))
        self.text("ВЫИГРЫШ В ЭТОМ СПИНЕ", 18, GREY, (40, 540), max_w=150)
        if res and self.state == "result" and res.wins and res.combo_multiplier > 1:
            self.text(f"×{res.combo_multiplier:g}", 22, (255, 184, 0), (244, 538), "topright", bold=True, max_w=80)
        self.text(str(int(self.shown_total)), 40, C.COLOR_TEXT, (244, 584), "midright", bold=True, max_w=200)
        # итого за все спины игрока
        pygame.draw.line(self.screen, line_col, self.P(36, 612), self.P(244, 612), self.S(2))
        self.text("ИТОГО", 24, WHITE, (40, 622), bold=True, max_w=90)
        self.text(f"спинов: {self.spins}", 20, GREY, (244, 626), "topright", max_w=100)
        self.text(str(self.session_display()), 54, C.COLOR_GOLD, (244, 674), "midright", bold=True, max_w=200)

        self.panel(W - 260, 20, 240, 680)
        self.text("СИМВОЛЫ", 24, WHITE, (W - 240, 36), bold=True, max_w=200)
        tile = self.assets.raw_cell_bg
        for i, (sid, d) in enumerate(C.SYMBOLS.items()):
            y = 68 + i * 42
            center = self.P(W - 242 + 17, y + 17)
            if tile:                      # светлая плитка под маленькой иконкой: чёрные контуры не сливаются с панелью
                size = (self.S(38), self.S(38))
                bg = self.scaled("cell_mini", tile, size)
                self.screen.blit(bg, bg.get_rect(center=center))
            icon = self.assets.small_icons[sid]
            self.screen.blit(icon, icon.get_rect(center=center))
            self.text(d["name"], 22, C.COLOR_TEXT, (W - 198, y + 8), max_w=118)
            self.text(f"{d['value']:g}", 26, C.COLOR_TEXT, (W - 40, y + 17), "midright", bold=True, max_w=50)
        self.text("КОМБИНАЦИИ (x)", 24, WHITE, (W - 240, 376), bold=True, max_w=200)
        for i, (pid, d) in enumerate(C.PATTERNS.items()):
            y = 408 + i * 32
            self.text(d["name"], 22, C.COLOR_TEXT, (W - 240, y), max_w=140)
            self.text(f"x{d['multiplier']:g}", 24, C.COLOR_TEXT, (W - 40, y + 10), "midright", bold=True, max_w=50)
        hint = (150, 156, 164)
        self.text("Выигрыш = цена x множитель", 16, hint, (W - 240, 606), max_w=206)
        self.text("Комбинации складываются.", 16, hint, (W - 240, 622), max_w=206)
        self.text(f"За каждую лишнюю комбинацию +{C.COMBO_COUNT_BONUS:g} к итогу.", 16, hint, (W - 240, 638), max_w=206)
        self.text("[Пробел] спин  [M] звук  [F11] экран", 16, hint, (W - 240, 664), max_w=206)

    def draw_particles(self):
        raw = self.assets.raw_coin
        for p in self.particles:
            x, y = self.P(p["x"], p["y"])
            r = self.S(p["r"])
            if raw:
                img = self.scaled("coin", raw, (2 * r, 2 * r))
                self.screen.blit(img, img.get_rect(center=(x, y)))
            else:
                pygame.draw.circle(self.screen, C.COLOR_GOLD, (x, y), r)
                pygame.draw.circle(self.screen, (255, 245, 170), (x - self.S(2), y - self.S(2)), max(1, r // 3))

    def draw(self):
        self.screen.blit(self.assets.background, (0, 0))
        self.draw_side_panels()
        self.text(C.GAME_NAME, 46, C.COLOR_TITLE, (W // 2, 30), "center", bold=True, outline=True)
        big, col, small = self.messages()
        if isinstance(big, list):                 # строка из кусочков разного цвета
            self.text_parts(big, 42, (W // 2, 86), max_w=680)
        elif big:
            self.text(big, 54 if self.state == "result" else 42, col, (W // 2, 86), "center", bold=True,
                      max_w=680)
        if small:
            self.text(small, 24, GREY, (W // 2, 128), "center", max_w=680)
        self.draw_reels()
        self.draw_combos()

        if self.state == "idle":
            self.button(SPIN_RECT, "SPIN", img_key="idle")
        elif self.state == "spinning":
            self.button(SPIN_RECT, "SPIN", enabled=False, img_key="idle")
        elif self.state == "showing":
            self.button(SPIN_RECT, "ПРОПУСТИТЬ", color=(90, 90, 140), img_key="skip")
        else:
            self.button(SPIN_RECT, "ЕЩЁ РАЗ", color=(40, 150, 70), img_key="again")

        if self.now <= self.new_confirm_until and self.can_new_player():
            self.button(NEW_RECT, "ТОЧНО?", sub="нажми ещё раз", color=(200, 120, 20), size=26,
                        img_key="new")
        else:
            self.button(NEW_RECT, "НОВЫЙ ИГРОК", enabled=self.can_new_player(), color=(70, 90, 150), size=24,
                        img_key="new")

        self.draw_particles()

    # ------------------------------------------------------------ цикл
    def run(self):
        clock = pygame.time.Clock()
        while self.running:
            dt = min(0.05, clock.tick(C.FPS) / 1000)
            for e in pygame.event.get():
                self.handle_event(e)
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()


if __name__ == "__main__":
    App().run()
