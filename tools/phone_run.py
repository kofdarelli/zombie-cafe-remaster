"""One run of the game on a phone or emulator: options in, logcat and the timing JSON out (runtime/host/phone_run.py).

    python tools/phone_run.py <name> [options ...]       e.g. phone_run.py busy16a --frames 6000 --open 1300 ...

ADB_SERIAL picks the device. Exit code 3: the phone is locked, and it is never unlocked from here.
"""
import sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME.parents[1]))
from runtime.host.phone_run import run  # noqa: E402

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    table = GAME / "data" / "sounds.tsv"                         # the effect table (tools/sound_map.py)
    run(GAME, "org.remaster.zchost", sys.argv[1], sys.argv[2:], tag="zc_host", beside=[table] if table.exists() else [])
