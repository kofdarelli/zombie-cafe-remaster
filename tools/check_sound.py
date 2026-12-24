"""The game's sound, checked without a person: python tools/check_sound.py <out folder> [raid|table]

Plays one raid, or every effect of the table with the mix recorded, twice; the two recordings must be the same file and match
the mix built from the original sounds (runtime/host/sound_check.py). MATCH or FAIL. No audible sound, no window.
"""
import hashlib, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zcbot import GAME, Zc, new_cafe
from explore import f_sounds
from runtime.host import sound_check


def raid(g, *_):
    for f, *t in ((420, 375, 252), (1000, 255, 90), (1120, 372, 298), (1300, 37, 170), (1600, 400, 230), (2500, None)):
        g.run(f - g.frame)
        if t[0] is not None: g.tap(*t)


def main():
    out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True); bad = 0; want = sys.argv[2:] or ["raid", "table"]
    if not sound_check.ffmpeg(): sys.exit("FAIL: ffmpeg not found (config.local.toml [tools] ffmpeg)")
    save = new_cafe(out)
    def one(job):
        n, what = job; w = out / f"{n}.wav"
        with Zc("chk_" + n, save, "--record-sound", str(w)) as g: what(g, None, [])
        return n, w
    with ThreadPoolExecutor(4) as pool: got = dict(pool.map(one, [(n + x, {"raid": raid, "table": f_sounds}[n]) for n in want for x in ("", "2")]))
    for n in want:
        r = sound_check.check(GAME / "build/host" / f"bot_chk_{n}.json", got[n], GAME / "original/unpacked")
        same = len({hashlib.sha256(got[x].read_bytes()).digest() for x in (n, n + "2")}) == 1
        if n == "raid" and not any("frying" in e[3] for e in json.loads((GAME / "build/host/bot_chk_raid.json").read_text())["sound_events"]): r["bad"].append("the raid did not start")
        ok = same and not r["bad"] and r["clipped"] < r["must_clip"] + 0.001; bad += not ok
        print("ok " if ok else "BAD", n, f"{r['effects']} effects in {r['seconds']} s, {r['difference_db']} dB from the expected mix, two runs {'equal' if same else 'DIFFER'}", r["bad"][:5])
    print("MATCH: sound" if not bad else f"FAIL: {bad}"); sys.exit(bool(bad))


if __name__ == "__main__": main()
