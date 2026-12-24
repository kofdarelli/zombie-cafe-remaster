"""Put the Windows app together in one folder: the program, the DLLs it needs, the game's own files and an icon.

    python tools/package_windows.py [out folder]          default: build/package/windows/Zombie Cafe

The folder holds the owner's game files (from original/unpacked), so it stays on this machine: it is under build/
(git-ignored) and is never committed, pushed or published. Run ZombieCafe.exe with no options to play; saves go to
%APPDATA%\\Zombie Cafe Remaster\\save, the log to %APPDATA%\\Zombie Cafe Remaster\\log.txt.
Needs: the Windows host built (python runtime/host/build.py host build/host-win), data/sounds.tsv
(tools/sound_map.py), and [runtime.host] vcvars in config.local.toml (for the Visual C++ runtime DLLs and dumpbin).
"""
import sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME.parents[1]))
from runtime.host.package import windows  # noqa: E402

U = GAME / "original" / "unpacked"
ICON = U / "res" / "drawable" / "game_icon.png"


def game_files():
    parts = {f"original/unpacked/{sub}": U / sub for sub in ("assets", "res/raw", "lib/armeabi")}      # only what the program reads
    parts["data/sounds.tsv"] = GAME / "data" / "sounds.tsv"
    if (GAME / "data" / "hd").is_dir(): parts["data/hd"] = GAME / "data" / "hd"
    else: print("NOTE: no data/hd, so this package has the original art only (tools/hd_sources.py)")
    return parts


if __name__ == "__main__":
    windows(sys.argv[1] if len(sys.argv) > 1 else GAME / "build" / "package" / "windows" / "Zombie Cafe",
            GAME / "build" / "host-win" / "ZombieCafe.exe", game_files(), ICON,
            "Zombie Cafe (remaster, for the owner's own use)\n\n"
            "Start ZombieCafe.exe. Esc or the mouse's back button is the phone's Back key.\n"
            "In the cafe: 1 shop, 2 orders, 3 map, 4 cookbook, 5 zombies, 6 fridge, 7 storage; arrows move, the wheel zooms, right click is Back.\n"
            "They also work in raids; over the shop, the cookbook, the map and lists the wheel turns or scrolls.\n"
            "F1 PC options (all keys can be changed there), F2 HD or original art, Tab speed, F11 or Alt+Enter full screen, M mute.\n"
            "Saves: %APPDATA%\\Zombie Cafe Remaster\\save   Log: %APPDATA%\\Zombie Cafe Remaster\\log.txt\n")
