"""Put the iPhone app together: the program built on a Mac (python runtime/host/build.py --ios iphoneos <this game>/host <folder>)
plus the game's own files, here.

    python tools/package_ios.py <the program ZombieCafe> [out folder] [game folder]

A program for real iPhones gives "Zombie Cafe (iPhone).ipa", not signed: AltStore (or Xcode) signs it with your own Apple account
when it installs it. One for the simulator gives the .app folder only. Original art, as on Android (docs/DECISIONS.md).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from package_windows import GAME, game_files
from runtime.host.package import ios

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    parts = {k: v for k, v in game_files().items() if k != "data/hd"}; icon = GAME / "original" / "unpacked" / "res" / "drawable" / "game_icon.png"
    if len(sys.argv) > 3:                      # the game's files from another place (a Mac that has only an unpacked package)
        g = Path(sys.argv[3]); parts = {k: g / k for k in parts}
        icon = next((p for p in (g / "icon.png", icon) if p.exists()), None) or sys.exit("FAIL: no icon.png in the game folder")
    ios(sys.argv[2] if len(sys.argv) > 2 else GAME / "build" / "package" / "ios", sys.argv[1], parts, title="Zombie Cafe", exe="ZombieCafe",
        bundle_id="org.remaster.zombiecafe", icon=icon)
