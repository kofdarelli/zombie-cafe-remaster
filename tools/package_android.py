"""The Android app with the game files inside, for the owner's own phone: a tap on the icon plays.

    python tools/package_android.py [library] [out.apk]        (after: python ../../runtime/host/build.py --android host build/host-android)
"""
import subprocess, sys

from package_windows import GAME, game_files

if __name__ == "__main__":
    lib = sys.argv[1] if len(sys.argv) > 1 else GAME / "build" / "host-android" / "libzc_host.so"
    out = sys.argv[2] if len(sys.argv) > 2 else GAME / "build" / "package" / "android" / "Zombie Cafe (Android).apk"
    files = [f"{k}={v}" for k, v in game_files().items() if k != "data/hd"]       # original art on phones (docs/DECISIONS.md)
    sys.exit(subprocess.call([sys.executable, GAME.parents[1] / "runtime" / "host" / "make_apk.py", str(lib), str(out),
                              "--package", "org.remaster.zchost", "--label", "Zombie Cafe", "--lib-name", "zc_host", "--files", *files]))
