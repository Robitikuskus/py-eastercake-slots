"""
Создаёт заглушки иконок (PNG) и звуков (WAV) по путям из config.py.
Уже существующие файлы НЕ трогает (если не указан --force).

    python tools/make_assets.py          # создать недостающие
    python tools/make_assets.py --force  # пересоздать всё

Потом просто замените файлы своими (или поправьте пути в config.py).
"""
import math
import random
import struct
import sys
import wave
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config as C

RATE = 44100
FORCE = "--force" in sys.argv


# ------------------------------------------------------------------ звук
def tone(freq, dur, vol=0.5, kind="sine", decay=4.0, slide=0.0):
    n = int(RATE * dur)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / RATE
        f = freq + slide * t
        phase += 2 * math.pi * f / RATE
        if kind == "square":
            s = 1.0 if math.sin(phase) >= 0 else -1.0
        elif kind == "noise":
            s = random.uniform(-1, 1)
        else:
            s = math.sin(phase)
        env = math.exp(-decay * t / dur) * min(1.0, i / 120)
        out.append(s * vol * env)
    return out


def seq(*parts, gap=0.0):
    out = []
    for p in parts:
        out += p + [0.0] * int(RATE * gap)
    return out


def mix(*tracks):
    n = max(len(t) for t in tracks)
    return [sum(t[i] for t in tracks if i < len(t)) for i in range(n)]


def save_wav(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32000)) for s in samples))


C5, E5, G5, C6, E6, G6 = 523, 659, 784, 1047, 1319, 1568


def build_sounds():
    random.seed(1)
    ticks = seq(*[tone(900 + 80 * (i % 3), 0.03, 0.35, "square", 6) + [0.0] * int(RATE * 0.045)
                  for i in range(8)])
    return {
        "spin": ticks,
        "reel_stop": mix(tone(170, 0.16, 0.8, decay=6, slide=-300), tone(900, 0.04, 0.2, "noise", 8)),
        "win": seq(tone(C5, 0.12), tone(E5, 0.12), tone(G5, 0.25, decay=3)),
        "big_win": seq(*[tone(f, 0.1, 0.5, "square", 3) for f in (C5, E5, G5, C6, E6, G6)],
                       tone(G6, 0.5, 0.5, decay=3)),
        "jackpot": seq(*[tone(f, 0.09, 0.5, "square", 2) for f in (C5, E5, G5, C6) * 3],
                       mix(tone(C6, 1.2, 0.4, decay=2), tone(E6, 1.2, 0.3, decay=2), tone(G6, 1.2, 0.3, decay=2))),
        "lose": seq(tone(330, 0.18, 0.5, "square", 3), tone(262, 0.3, 0.5, "square", 3)),
        "coin": seq(tone(1400, 0.04, 0.4, "square", 4), tone(1900, 0.08, 0.4, "square", 5)),
        "click": tone(700, 0.04, 0.4, "square", 8),
        "combo": seq(tone(G5, 0.07, 0.45, decay=3), tone(C6, 0.16, 0.45, decay=3)),
    }


# ------------------------------------------------------------------ картинки
def build_icons():
    from assets import draw_fallback_symbol
    pygame.font.init()
    for sid in C.SYMBOLS:
        path = Path(C.SYMBOL_ICON_PATHS.get(sid, C.ICONS_DIR / f"{sid}.png"))
        if path.exists() and not FORCE:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(draw_fallback_symbol(sid, 256), str(path))
        print("icon ", path)


def main():
    build_icons()
    for name, samples in build_sounds().items():
        path = Path(C.SOUND_PATHS[name])
        if path.exists() and not FORCE:
            continue
        if path.suffix.lower() != ".wav":
            print(f"пропуск {path.name}: заглушки создаются только в WAV (поменяйте путь в config.py)")
            continue
        save_wav(path, samples)
        print("sound", path)


if __name__ == "__main__":
    main()
