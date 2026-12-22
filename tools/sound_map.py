"""Write data/sounds.tsv: the game's sound effect numbers and their files, as its Java registers them.

    python tools/sound_map.py

ZombieCafeAndroid.addSounds calls SoundManager.addSound(index, R.raw.<name>) for every effect; the native code then
plays effects by index. The resource numbers are turned into file names with the Android SDK's aapt2 (it only reads
the APK). Output lines: index, tab, path under original/unpacked (res/raw/<name>.ogg). Generated data: not committed.
"""
import re, subprocess, sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME.parents[1]))
from runtime.dex import Dex  # noqa: E402
from setup import config  # noqa: E402


def main():
    dex = Dex(GAME / "original/unpacked/classes.dex")
    pairs = []
    for caller, callee, args in dex.calls_to("addSound"):
        if callee.endswith("SoundManager;.addSound") and len(args) == 3 and all(a.startswith("0x") for a in args[1:]):
            pairs.append((int(args[1], 16), int(args[2], 16)))
    sdk = Path(config.load().get("tools", {}).get("android_sdk", ""))
    bt = sorted((sdk / "build-tools").iterdir())[-1]
    apk = next((GAME / "original").glob("*.apk"))
    dump = subprocess.run([str(bt / ("aapt2.exe" if sys.platform == "win32" else "aapt2")), "dump", "resources", str(apk)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    files, cur = {}, None
    for line in dump.splitlines():
        m = re.match(r"\s*resource (0x[0-9a-f]+) ", line)
        if m: cur = int(m.group(1), 16); continue
        m = re.match(r"\s*\(\) \(file\) (res/raw/\S+)", line)
        if m and cur is not None: files[cur] = m.group(1)
    out = GAME / "data" / "sounds.tsv"; out.parent.mkdir(exist_ok=True)
    rows = [f"{i}\t{files[r]}" for i, r in sorted(pairs) if r in files]
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    missing = [hex(r) for _, r in pairs if r not in files]
    print(f"OK: {len(rows)} effects -> {out}" + (f"; no file for {missing}" if missing else ""))


if __name__ == "__main__":
    main()
