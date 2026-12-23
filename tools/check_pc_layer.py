"""Check the PC layer (full screen, mute, options screen, quit dialog, help pages) through the built Windows host.

    python tools/check_pc_layer.py <out folder>

Silent, in test windows. Prints one line per check, then MATCH, or FAIL and exit code 1. Saves go to the out folder.
"""
import json, re, subprocess, sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
EXE = GAME / "build" / "host-win" / "zc_host.exe"
bad = []


def check(name, ok, got=""):
    print(("ok   " if ok else "FAIL ") + name + (f": {got}" if not ok else ""))
    if not ok: bad.append(name)


def run(name, save, *opts):
    r = subprocess.run([str(EXE), str(GAME), "--name", name, "--save-dir", str(save), *opts], capture_output=True, text=True, timeout=120)
    check(f"{name}: runs without errors", r.returncode == 0 and "errors: 0," in r.stdout, r.stdout[-300:] + r.stderr)
    return r.stdout, json.loads((GAME / "build" / "host" / f"{name}.json").read_text())


def main():
    if not EXE.exists(): sys.exit(f"FAIL: {EXE} missing: build the Windows host first")
    out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
    save, plain = out / "save", out / "plain"
    for f in save.glob("pc_options.txt"): f.unlink()
    # Back opens the quit dialog, its button the options; arrows and Enter tick mute; F11 and Alt+Enter; M; a tap on the row
    log, js = run("chk_pc", save, "--frames", "900", "--window-size", "960x640", "--back", "600,850", "--taps", "630:240,184;700:200,142",
                  "--keys", "670:Down;675:Enter;690:M;730:F11;770:M;790:M;820:Alt+Enter")
    said = re.findall(r"PC options: (.*)", log)
    fm = lambda f, m: f"full screen {f}, mute {m}"
    want = [fm("off", "on"), fm("off", "off"), fm("on", "off"), fm("off", "off"), fm("off", "on"), fm("off", "off"), fm("on", "off")]
    check("options button, keys and taps change the settings in order", said == want, said)
    w = [tuple(c[1:3]) for c in js["window_changes"]]
    check("full screen changes the real size, and back to the same window", len(w) == 4 and w[0] == w[2] == (960, 640) and w[1] == w[3] and w[1][0] > 960, w)
    log2, js2 = run("chk_pc_again", save, "--frames", "30")
    check("settings are kept: the next start is full screen", tuple(js2["window_changes"][0][1:3]) == w[-1], js2["window_changes"])
    # the options never reach the game: the same frames with and without the screen open
    _, a = run("chk_pc_plain", plain, "--frames", "900")
    _, b = run("chk_pc_open", out / "open", "--frames", "900", "--keys", "500:F1;520:Down;530:Enter")
    same = [(x[4], x[5], x[6]) == (y[4], y[5], y[6]) for x, y in zip(a["rows"], b["rows"])]
    check("the game's frames are the same with the options open", len(same) == 900 and all(same), same.count(False))
    # Help shows the game's own page over the board, and the game's picture around it stays as it was without the page
    from PIL import Image, ImageChops
    log3, h = run("chk_help", out / "help", "--frames", "1100", "--taps", "600:196,307;960:359,301", "--keys", "760:WheelDown;770:End", "--shots", "740,790,1050")
    check("Help and About load their pages", re.findall(r"page (\S+), (\d+) lines", log3) == [("data/help_google.html", "377"), ("data/about.html", "114")], log3[-600:])
    shot = lambda f: Image.open(GAME / "build" / "host" / f"chk_help_f{f:04d}.png").convert("RGB")
    a, b = shot(740), shot(790)
    check("the page scrolls", ImageChops.difference(a.crop((62, 66, 438, 232)), b.crop((62, 66, 438, 232))).getbbox() is not None)
    dark = a.crop((300, 100, 420, 200)).resize((1, 1), Image.BOX).getpixel((0, 0)); wall = a.crop((5, 100, 30, 200)).resize((1, 1), Image.BOX).getpixel((0, 0))
    check("the blackboard and the wall are drawn behind it", max(dark) < 90 and 90 < wall[0] < 220 and wall[0] > wall[2] + 15, (dark, wall))
    print("FAIL: " + ", ".join(bad) if bad else "MATCH: PC layer")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
