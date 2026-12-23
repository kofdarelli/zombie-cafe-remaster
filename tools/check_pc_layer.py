"""Check the PC layer (full screen, mute, options and controls pages, keys, zoom, toxin switch, speed, save slots, raids,
lists under the wheel, HD art, quit dialog, help pages) through the built Windows host.

    python tools/check_pc_layer.py <out folder>

Silent, in test windows. Prints one line per check, then MATCH, or FAIL and exit code 1. Saves go to the out folder.
"""
import json, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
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


def cafe_checks(out):
    """The keys and switches that need an open cafe. It is made here from a new game: chef, tutorial skipped, to the menu."""
    from PIL import Image, ImageChops
    made = out / "made"; shutil.rmtree(made, ignore_errors=True)
    run("chk_made", made, "--frames", "1200", "--taps", "420:375,252;530:70,130;610:372,262;960:452,302", "--open", "900", "--back", "1150")
    check("a new cafe is made and saved", (made / "playerCafe.caf").exists())
    jobs = {   # name: options; every run starts in the cafe at about frame 600
        "tap": ["--taps", "420:375,252;700:37,102", "--shots", "900"],
        "key": ["--keys", "700:2", "--shots", "900"],
        "rebound": ["--keys", "620:F1;622:Up;624:Enter;626:Down;628:Enter;630:G;632:F1;660:2;700:G", "--shots", "900"],
        "arrow": ["--keys", "700:Left+;740:Left-", "--shots", "690,790"],
        "zoom": ["--keys", ";".join(f"{700 + i}:WheelDown" for i in range(20)) + ";" + ";".join(f"{740 + i}:WheelUp" for i in range(30))],
        "free": ["--taps", "420:375,252;600:375,14;700:328,152", "--keys", "500:F1;505:Down;510:Down;512:Down;515:Enter;520:F1", "--shots", "880"],
        "paid": ["--taps", "420:375,252;600:375,14;700:328,152", "--shots", "880"],
        "speed1": ["--count", "_ZN13GameStateCafe13tickCustomersEl"],
        "speed4": ["--count", "_ZN13GameStateCafe13tickCustomersEl", "--keys", "700:Tab;701:Tab"],
        "map": ["--taps", "420:375,252;600:37,170", "--shots", "890", "--window-size", "1440x960"],
        "slot": ["--keys", "700:F1;705:Down;710:Down;715:Down;720:Down;722:Down;725:Enter;730:F1"],
        "raid": ["--taps", "420:375,252;1000:255,90;1120:372,298;1300:37,170;1600:400,230", "--shots", "1800,1890,1990", "--frames", "2001",
                 "--keys", "1800:@240,160;" + ";".join(f"{1801 + i}:WheelDown" for i in range(20)) + ";"
                 + ";".join(f"{1900 + i}:WheelUp" for i in range(8)) + ";1910:Left+;1950:Left-"],
        "book": ["--taps", "420:375,252;600:37,235", "--shots", "740,890", "--keys", "750:@240,220;751:WheelDown;752:WheelDown"],
        "strip": ["--taps", "420:375,252;600:37,38;650:171,241", "--shots", "740,890", "--keys", "750:@240,290;751:WheelDown;752:WheelDown"],
        "small": ["--window-size", "960x640", "--shots", "700,800"],
        "hd": ["--window-size", "960x640", "--shots", "700,800", "--hd-dir", str(GAME / "data" / "hd"), "--keys", "720:F2"]}
    if not list((GAME / "data" / "hd").glob("*.hdt")):
        print("SKIP HD art: no data/hd (tools/hd_sources.py says how it is made)"); del jobs["hd"]
    for n in jobs:
        for x in ("", "_2", "_3"): shutil.rmtree(out / (n + x), ignore_errors=True)
        shutil.copytree(made, out / n)
    def one(n):
        o = jobs[n] if "--taps" in jobs[n] else ["--taps", "420:375,252", *jobs[n]]
        return n, run("chk_" + n, out / n, *([] if "--frames" in o else ["--frames", "901"]), *o)
    with ThreadPoolExecutor(4) as pool: got = dict(pool.map(one, jobs))
    log = {n: g[0] for n, g in got.items()}
    pic = lambda n, f, x="": Image.open(GAME / "build" / "host" / f"chk_{n}_f{f:04d}{x}.png").convert("RGB")
    same = lambda a, b, box: ImageChops.difference(a.crop(box), b.crop(box)).getbbox() is None
    board = (75, 65, 405, 255)
    check("key 2 opens the same orders board as its button", "key for Orders -> done" in log["key"] and same(pic("tap", 900), pic("key", 900), board))
    check("a changed key works and the old one stops", log["rebound"].count("key for Orders") == 1 and "frame 700: key for Orders -> done" in log["rebound"]
          and "key_orders G" in (out / "rebound" / "pc_options.txt").read_text() and same(pic("tap", 900), pic("rebound", 900), board), log["rebound"][-500:])
    check("an arrow key moves the cafe", not same(pic("arrow", 690), pic("arrow", 790), (100, 40, 400, 300)))
    z = [float(v) for v in re.findall(r"zoom ([\d.]+) \(", log["zoom"])]
    lim = re.findall(r"\(([\d.]+) to ([\d.]+)\)", log["zoom"])
    check("the wheel zooms and stops at the game's limits", bool(z) and [min(z), z[-1]] == [float(v) for v in lim[0]], z)
    toxin = (366, 6, 402, 24)
    check("toxin shop: free only with the switch", "product 0: given" in log["free"] and "product 0: nothing sold" in log["paid"]
          and not same(pic("free", 880), pic("paid", 880), toxin))
    ticks = [int(re.search(r"tickCustomersEl: (\d+) calls", log[n])[1]) for n in ("speed1", "speed4")]
    check("speed 4x runs four game frames for one", ticks[1] - ticks[0] in range(3 * 201 - 8, 3 * 201 + 9), ticks)
    m = pic("map", 890, "_full"); w, h = m.size
    dark = [x for x in range(w * 420 // 480, w * 440 // 480) if sum(m.getpixel((x, y)) == (0, 0, 0) for y in range(h)) > h // 4]
    check("no black line between the strips of the map", not dark, dark)
    rz = [float(v) for v in re.findall(r"zoom ([\d.]+) \(", log["raid"])]
    check("a raid opens; the wheel zooms and an arrow moves there too", bool(rz) and min(rz) < rz[-1] and not same(pic("raid", 1800), pic("raid", 1890), (100, 40, 400, 260))
          and not same(pic("raid", 1890), pic("raid", 1990), (100, 40, 400, 260)), rz)
    check("the wheel turns the cookbook's page of dishes", not same(pic("book", 740), pic("book", 890), (70, 105, 430, 155)))
    check("the wheel moves the shop's strip", not same(pic("strip", 740), pic("strip", 890), (20, 255, 420, 310)))
    if "hd" in jobs:
        from PIL import ImageStat
        diff = lambda a, b: sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3
        low, high, back = pic("small", 700, "_full"), pic("hd", 700, "_full"), pic("hd", 800, "_full")
        js = got["hd"][1]
        check("HD art: every picture has one, and it is the same drawing", js["hd_missing"] == 0 and js["hd_loaded"] >= 20 and .2 < diff(low, high) < 6, (js["hd_missing"], js["hd_loaded"], diff(low, high)))
        check("F2 brings the original pictures back", "HD art off" in log["hd"] and same(pic("small", 800, "_full"), back, (0, 0, 960, 520)), diff(pic("small", 800, "_full"), back))
        a, b = got["small"][1]["rows"], got["hd"][1]["rows"]
        diffs = sum((x[4], x[5], x[6]) != (y[4], y[5], y[6]) for x, y in zip(a, b))
        check("the game's frames are the same with HD art", len(a) == len(b) == 901 and diffs == 0, diffs)
    check("another save slot opens its own folder, after a save", "the cafe is saved before leaving" in log["slot"] and (out / "slot_2").is_dir()
          and not (out / "slot_2" / "playerCafe.caf").exists() and log["slot"].count("saves:") == 2, log["slot"][-400:])


def main():
    if not EXE.exists(): sys.exit(f"FAIL: {EXE} missing: build the Windows host first")
    out = Path(sys.argv[1]).resolve(); out.mkdir(parents=True, exist_ok=True)
    save, plain = out / "save", out / "plain"
    for f in save.glob("pc_options.txt"): f.unlink()
    # Back opens the quit dialog, its button the options; arrows and Enter tick mute; F11 and Alt+Enter; M; a tap on the row
    log, js = run("chk_pc", save, "--frames", "900", "--window-size", "960x640", "--back", "600,850", "--taps", "630:240,184;700:200,90",
                  "--keys", "670:Down;675:Enter;690:M;730:F11;770:M;790:M;820:Alt+Enter")
    said = re.findall(r"PC options: (.*)", log)
    fm = lambda f, m: f"full screen {f}, mute {m}, HD art on, free toxin off, speed 1, slot 1"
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
    cafe_checks(out)
    print("FAIL: " + ", ".join(bad) if bad else "MATCH: PC layer")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
