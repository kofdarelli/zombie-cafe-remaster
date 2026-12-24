"""Put the Mac app together: the program built on GitHub's Apple Silicon runner plus the game's own files, here.

    python tools/package_mac.py <folder with MacOS/ZombieCafe and Frameworks/>   (the zc-mac workflow's download)

When the folder also has _CodeSignature/, the program was sealed (codesign) on the Mac together with these same game
files: macOS checks every file against that list, and calls a downloaded app "damaged" when one differs or the list is
missing. The list is checked here, file by file, and a difference stops the packaging.

Makes build/package/mac/Zombie Cafe.app and Zombie Cafe (Mac).zip (the zip keeps the program's run permission, which
a plain copy from Windows would lose). It holds the owner's game files: local only, never committed or published.
On the Mac: unzip, then the first time either right-click > Open, or System Settings > Privacy & Security > Open
Anyway (the app is not signed with an Apple developer ID). Saves and log.txt go to
~/Library/Application Support/Zombie Cafe Remaster.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_windows import GAME, ICON, game_files
from runtime.host.package import mac

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    mac(GAME / "build" / "package" / "mac", sys.argv[1], game_files(), title="Zombie Cafe", exe="ZombieCafe", bundle_id="org.remaster.zombiecafe", icon=ICON)
