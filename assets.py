"""Загрузка картинок и звуков. Если файла нет - используются встроенные заглушки."""
from __future__ import annotations

from pathlib import Path

import pygame

import config as C


# ---------------------------------------------------------------- поиск файлов
def resolve(path) -> Path:
    """Файл рядом с exe (по тому же относительному пути) важнее вшитого в exe."""
    p = Path(path)
    try:
        ext = C.EXE_DIR / p.relative_to(C.BASE_DIR)
    except ValueError:
        return p
    return ext if ext.is_file() else p


# ---------------------------------------------------------------- картинки
def load_image(path, size=None):
    """Возвращает Surface или None, если файла нет/он битый."""
    try:
        p = resolve(path)
        if not p.is_file():
            return None
        img = pygame.image.load(str(p)).convert_alpha()
    except (pygame.error, OSError):
        print(f"[assets] не удалось загрузить картинку: {path}")
        return None
    return fit_image(img, size) if size else img


def fit_image(img, size):
    """Вписывает картинку в квадрат/прямоугольник size, сохраняя пропорции."""
    w, h = img.get_size()
    k = min(size[0] / w, size[1] / h)
    return pygame.transform.smoothscale(img, (max(1, int(w * k)), max(1, int(h * k))))


def draw_fallback_symbol(symbol_id: str, size: int) -> pygame.Surface:
    """Встроенная картинка символа (рисуется кодом), когда нет файла иконки."""
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    u = size / 100
    col = C.SYMBOLS[symbol_id]["color"]
    dark = tuple(int(c * 0.55) for c in col)
    P = lambda x, y: (int(x * u), int(y * u))
    R = lambda v: max(1, int(v * u))

    if symbol_id == "cherry":
        pygame.draw.lines(s, (70, 120, 50), False, [P(30, 62), P(50, 18), P(72, 60)], R(4))
        pygame.draw.circle(s, dark, P(30, 70), R(20))
        pygame.draw.circle(s, col, P(30, 70), R(17))
        pygame.draw.circle(s, dark, P(72, 68), R(20))
        pygame.draw.circle(s, col, P(72, 68), R(17))
        pygame.draw.circle(s, (255, 255, 255), P(24, 62), R(4))
        pygame.draw.circle(s, (255, 255, 255), P(66, 60), R(4))
    elif symbol_id == "lemon":
        pygame.draw.ellipse(s, dark, pygame.Rect(*P(10, 24), R(80), R(54)))
        pygame.draw.ellipse(s, col, pygame.Rect(*P(13, 27), R(74), R(48)))
        pygame.draw.polygon(s, col, [P(6, 50), P(16, 42), P(16, 58)])
        pygame.draw.polygon(s, col, [P(94, 50), P(84, 42), P(84, 58)])
        pygame.draw.ellipse(s, (255, 250, 190), pygame.Rect(*P(28, 34), R(24), R(10)))
    elif symbol_id == "clover":
        for dx, dy in ((-16, -16), (16, -16), (-16, 16), (16, 16)):
            pygame.draw.circle(s, dark, P(50 + dx, 46 + dy), R(20))
            pygame.draw.circle(s, col, P(50 + dx, 46 + dy), R(18))
        pygame.draw.line(s, dark, P(50, 50), P(62, 92), R(6))
    elif symbol_id == "bell":
        pygame.draw.polygon(s, dark, [P(50, 10), P(22, 70), P(78, 70)])
        pygame.draw.circle(s, dark, P(50, 36), R(24))
        pygame.draw.polygon(s, col, [P(50, 14), P(26, 66), P(74, 66)])
        pygame.draw.circle(s, col, P(50, 36), R(21))
        pygame.draw.rect(s, dark, pygame.Rect(*P(14, 66), R(72), R(10)), border_radius=R(5))
        pygame.draw.circle(s, dark, P(50, 84), R(8))
        pygame.draw.ellipse(s, (255, 245, 200), pygame.Rect(*P(36, 28), R(10), R(22)))
    elif symbol_id == "diamond":
        pts = [P(50, 90), P(8, 38), P(26, 12), P(74, 12), P(92, 38)]
        pygame.draw.polygon(s, dark, pts)
        inner = [P(50, 84), P(15, 38), P(30, 17), P(70, 17), P(85, 38)]
        pygame.draw.polygon(s, col, inner)
        pygame.draw.polygon(s, (200, 245, 255), [P(30, 17), P(50, 38), P(70, 17)])
        pygame.draw.lines(s, dark, False, [P(15, 38), P(85, 38)], R(2))
        pygame.draw.lines(s, dark, False, [P(30, 17), P(50, 84), P(70, 17)], R(2))
    elif symbol_id == "treasure":
        pygame.draw.rect(s, dark, pygame.Rect(*P(10, 34), R(80), R(52)), border_radius=R(6))
        pygame.draw.rect(s, col, pygame.Rect(*P(13, 37), R(74), R(46)), border_radius=R(4))
        pygame.draw.ellipse(s, dark, pygame.Rect(*P(10, 16), R(80), R(40)))
        pygame.draw.ellipse(s, col, pygame.Rect(*P(13, 19), R(74), R(34)))
        pygame.draw.rect(s, (240, 200, 60), pygame.Rect(*P(10, 50), R(80), R(8)))
        pygame.draw.rect(s, (240, 200, 60), pygame.Rect(*P(43, 46), R(14), R(22)), border_radius=R(3))
        pygame.draw.circle(s, dark, P(50, 58), R(4))
    elif symbol_id == "seven":
        f = pygame.font.Font(C.FONT_NAME, int(size * 1.05))
        f.set_bold(True)
        txt = f.render("7", True, dark)
        s.blit(txt, txt.get_rect(center=P(53, 55)))
        txt = f.render("7", True, col)
        s.blit(txt, txt.get_rect(center=P(50, 52)))
    else:  # неизвестный символ: цветной круг с первой буквой
        pygame.draw.circle(s, col, P(50, 50), R(40))
        f = pygame.font.Font(C.FONT_NAME, int(size * 0.5))
        t = f.render(symbol_id[:1].upper(), True, (255, 255, 255))
        s.blit(t, t.get_rect(center=P(50, 50)))
    return s


def make_gradient(size, top, bottom) -> pygame.Surface:
    w, h = size
    s = pygame.Surface(size)
    for y in range(h):
        k = y / max(1, h - 1)
        pygame.draw.line(s, tuple(int(top[i] + (bottom[i] - top[i]) * k) for i in range(3)), (0, y), (w, y))
    return s


# ---------------------------------------------------------------- звуки
class Sounds:
    def __init__(self):
        self.enabled = True
        self.muted = False
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self.lose_sounds: list = []
        self._lose_i = 0
        self.spin_channel = None
        self._music_ok = False
        try:
            pygame.mixer.init()
        except pygame.error as e:
            print(f"[assets] звук отключён: {e}")
            self.enabled = False
            return
        for name, path in C.SOUND_PATHS.items():
            snd = self._load(path)
            if snd:
                self.sounds[name] = snd
        self.lose_sounds = [s for s in (self._load(p) for p in C.LOSE_SOUND_PATHS) if s]

    @staticmethod
    def _load(path):
        p = resolve(path)
        if not p.is_file():
            return None
        try:
            snd = pygame.mixer.Sound(str(p))
            snd.set_volume(C.SFX_VOLUME)
            return snd
        except pygame.error as e:
            print(f"[assets] не удалось загрузить звук {path}: {e}")
            return None

    def play(self, name):
        if not self.enabled or self.muted:
            return
        if name == "lose" and self.lose_sounds:
            self.lose_sounds[self._lose_i % len(self.lose_sounds)].play()
            self._lose_i += 1
            return
        snd = self.sounds.get(name)
        if snd:
            snd.play()

    def start_loop(self, name):
        if not self.enabled or self.muted:
            return
        snd = self.sounds.get(name)
        if snd:
            self.spin_channel = snd.play(loops=-1)

    def stop_loop(self):
        if self.enabled and self.spin_channel:
            self.spin_channel.stop()
            self.spin_channel = None

    def start_music(self):
        if not self.enabled:
            return
        p = resolve(C.MUSIC_PATH)
        if p.is_file():
            try:
                pygame.mixer.music.load(str(p))
                pygame.mixer.music.set_volume(C.MUSIC_VOLUME)
                pygame.mixer.music.play(-1)
                self._music_ok = True
            except pygame.error as e:
                print(f"[assets] не удалось загрузить музыку: {e}")

    def toggle_mute(self):
        if not self.enabled:
            return
        self.muted = not self.muted
        if self.muted:
            pygame.mixer.stop()
            pygame.mixer.music.pause()
        elif self._music_ok:
            pygame.mixer.music.unpause()




# ---------------------------------------------------------------- всё вместе
def cover(img, size):
    """Масштабирует картинку так, чтобы она закрыла весь size (лишнее по краям обрезается)."""
    w, h = img.get_size()
    k = max(size[0] / w, size[1] / h)
    scaled = pygame.transform.smoothscale(img, (max(size[0], round(w * k)), max(size[1], round(h * k))))
    out = pygame.Surface(size)
    out.blit(scaled, ((size[0] - scaled.get_width()) // 2, (size[1] - scaled.get_height()) // 2))
    return out


class Assets:
    """
    Оригиналы картинок хранятся в полном размере; rebuild(k, screen_size) готовит версии
    под текущее разрешение (k - масштаб относительно дизайн-размера 1280x720).
    Так при смене разрешения всё перерисовывается чётко, а не растягивается.
    """

    def __init__(self):
        self.raw_symbols = {sid: load_image(C.SYMBOL_ICON_PATHS.get(sid, "")) for sid in C.SYMBOLS}
        self.raw_background = load_image(C.BACKGROUND_PATH)
        self.raw_machine = load_image(C.MACHINE_PATH)
        self.raw_buttons = {k: load_image(p) for k, p in C.BUTTON_PATHS.items()}
        for k in ("skip", "again"):                      # нет своей картинки - берём картинку SPIN
            if self.raw_buttons.get(k) is None:
                self.raw_buttons[k] = self.raw_buttons.get("idle")
        self.raw_cell_bg = load_image(C.CELL_BG_PATH)
        self.raw_coin = load_image(C.COIN_PATH)
        self.window_icon = load_image(C.WINDOW_ICON_PATH)
        self.sounds = Sounds()
        self.symbol_icons: dict[str, pygame.Surface] = {}
        self.small_icons: dict[str, pygame.Surface] = {}
        self.background = None
        self.k = 1.0

    def rebuild(self, k: float, screen_size):
        self.k = k
        inner = max(8, round((C.CELL_SIZE - 20) * k))
        small = max(8, round(34 * k))
        for sid, raw in self.raw_symbols.items():
            icon = fit_image(raw, (inner, inner)) if raw else draw_fallback_symbol(sid, inner)
            self.symbol_icons[sid] = icon
            self.small_icons[sid] = fit_image(icon, (small, small)) if raw else draw_fallback_symbol(sid, small)
        self.background = (cover(self.raw_background, screen_size) if self.raw_background
                           else make_gradient(screen_size, C.COLOR_BG_TOP, C.COLOR_BG_BOTTOM))
