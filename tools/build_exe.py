"""
Сборка одного exe-файла (Windows):  python tools/build_exe.py
Результат: dist\\<GAME_NAME>.exe (сейчас EasterCake.exe) - запускается без установленного Python.
Нужно: pip install pyinstaller pygame-ce
"""
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config as C

NAME = "".join(ch for ch in C.GAME_NAME if ch.isalnum() or ch in "-_") or "Game"   # имя exe берётся из config.GAME_NAME


def make_ico(png: Path, ico: Path):
    """Многоразмерный .ico (PNG внутри, Windows Vista+): 256/128/64/48/32/16 - чёткий значок в любом месте."""
    import pygame
    src = pygame.image.load(str(png))
    entries = []
    for size in (256, 128, 64, 48, 32, 16):
        tmp = ico.with_name(f"_icon{size}.png")
        pygame.image.save(pygame.transform.smoothscale(src, (size, size)), str(tmp))
        entries.append((size, tmp.read_bytes()))
        tmp.unlink()
    head = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory, blob = b"", b""
    for size, data in entries:
        directory += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset + len(blob))
        blob += data
    ico.write_bytes(head + directory + blob)

def main():
    if not (ROOT / "assets").is_dir():
        subprocess.check_call([sys.executable, str(ROOT / "tools" / "make_assets.py")], cwd=ROOT)
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
           "--name", NAME, "--add-data", f"assets{';' if sys.platform == 'win32' else ':'}assets",
           "--exclude-module", "numpy", "--exclude-module", "tkinter"]
    icon_png = Path(C.WINDOW_ICON_PATH)
    if icon_png.is_file():
        ico = ROOT / "build" / "icon.ico"
        ico.parent.mkdir(exist_ok=True)
        make_ico(icon_png, ico)
        cmd += ["--icon", str(ico)]
    cmd.append("main.py")
    subprocess.check_call(cmd, cwd=ROOT)
    exe = ROOT / "dist" / (NAME + (".exe" if sys.platform == "win32" else ""))
    print(f"\nГотово: {exe}  ({exe.stat().st_size / 1e6:.1f} МБ)")


if __name__ == "__main__":
    main()
