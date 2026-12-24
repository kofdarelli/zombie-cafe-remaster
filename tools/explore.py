"""Bots that find what the port shows and plays: python tools/explore.py crawl|raid|cafe [seconds] [workers] | forced | report | fill

crawl: presses every button of every distinct screen. A screen is known by what is open and where its buttons are, not by its
numbers (money, names), or it would never end. The way to every screen is kept in build/bots/archive.json as the list of
commands from the start of the game; the game repeats itself exactly, so a later run goes straight back there and on.
raid: goes to an enemy cafe, picks a zombie, attacks one person after the other. A new cafe has one tired zombie, too weak to win,
so in three runs of four the bot fills up its energy (counted as "helped"); the fourth plays with what there is, and loses.
cafe: taps customers, zombies and stoves and presses what they offer (infect, work, rest, cook), opens menus, lets hours go by.
raid and cafe go on from the save an earlier run of theirs left, so the cafe grows; found.json names the save each run began with.
What was heard, drawn and run is added to build/bots/found.json, with the commands that showed it first ("reached").
forced: what chance did not reach, by calling the game's own functions or moving its countdowns: daydreams, dialogs, screens, and
every animation and sound still missing. That proves the file loads and draws or plays, not that the moment for it comes.
fill: writes the findings into docs/PARITY_CHECKLIST.md (only rows still "todo" or filled by this tool).
No sound, no window, no network; every run works on its own copy of the save.
"""
import json, os, random, re, shutil, struct, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zcbot import GAME, Stopped, Zc, new_cafe

BOTS = GAME / "build" / "bots"; ARCHIVE = BOTS / "archive.json"; FOUND = BOTS / "found.json"
SKIP = {"ImageElement", "BitmapTextElement", "ScreenElement", "TutorialArrow", "ProgressBar", "HudElement", "MessageElement", "ImageAnimation"}
PER_KIND = 5                                        # screens kept of one kind (the map or the cafe scrolled a little is no new screen)
lock = threading.Lock()
HOW = ["reached", "helped", "forced"]               # best first: by playing; with a change to the game's memory; by calling the game's function


def load(p, empty):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else empty


def store(p, d):
    t = p.with_suffix(".tmp"); t.write_text(json.dumps(d, indent=0), encoding="utf-8"); os.replace(t, p)


def merge(found):
    """two bots may run side by side: what the other one stored meanwhile is kept"""
    gate = BOTS / "found.lock"
    for _ in range(200):
        try: os.mkdir(gate); break
        except FileExistsError: time.sleep(.05)
    try:
        d = load(FOUND, {})
        for k, v in found.items():
            if k == "scripts": d[k] = {**d.get(k, {}), **v}
            elif k == "faults": d[k] = d.get(k, []) + [f for f in v if f not in d.get(k, [])]
            elif k not in d or HOW.index(v["how"]) < HOW.index(d[k]["how"]): d[k] = v
        store(FOUND, d)
    finally: os.rmdir(gate)


def found_add(found, name, script, how="reached", saw={}):
    """adds one finished run's JSON; returns what is new"""
    f = GAME / "build" / "host" / f"bot_{name}.json"
    d = json.loads(f.read_text(encoding="utf-8")); new = []
    things = [("sound", e[3], e[0]) for e in d["sound_events"] if e[3]] + [("anim", k, v[1]) for k, v in d["animations"].items() if v[1] >= 0] \
        + [("func", k, v) for k, v in d["functions"].items() if v >= 0] \
        + [("shown", k, v) for k, v in saw.items()]
    for kind, what, frame in things:
        k = f"{kind} {what}"
        if k not in found or HOW.index(how) < HOW.index(found[k]["how"]):
            found[k] = {"how": how, "run": name, "frame": frame}; new.append(k)
    if any(found.get(f"{k} {w}", {}).get("run") == name for k, w, _ in things):
        found.setdefault("scripts", {})[name] = script
    return new


def look(g):
    """(signature, kind, buttons): the screen without its numbers"""
    e = [x for x in g.elements() if x[0] not in SKIP]
    kind = " ".join(sorted({x[0] for x in e if "Button" not in x[0]})) or "plain"
    b = []
    for c, x, y, w, h, a in e:
        if "Button" not in c: continue
        x0, y0, x1, y1 = max(0, x), max(0, y), min(480, x + w), min(320, y + h)
        if x1 - x0 > 5 and y1 - y0 > 5: b.append(((x0 + x1) // 2, (y0 + y1) // 2))
    b = list(dict.fromkeys(b)); kind += f" {len(b) // 3}"
    return kind + "|" + ";".join(f"{x // 6},{y // 6}" for x, y in sorted(b)), kind, b


def extra(kind):
    """besides the buttons: Back, sideways and down drags (lists, map), the middle of the screen"""
    return [["back"], ["drag", 380, 160, 100, 160, 12], ["drag", 240, 240, 240, 90, 12], ["tap", 240, 160], ["drag", 380, 285, 100, 285, 12]]


def things(g):
    """people and furniture of the cafe or the raid now open, a few of each class"""
    seen = {}
    for o in g.objects(): seen[o[0]] = seen.get(o[0], 0) + 1
    return [["obj", c, i] for c, n in seen.items() if c != "CafeWall" for i in range(min(n, 4))]


def act(g, a):
    if a[0] != "obj": return g.do(*a)
    o = [o for o in g.objects() if o[0] == a[1]]
    if len(o) > a[2]: g.touch(o[a[2]])


def crawl(seconds, workers, save, tag="crawl"):
    arc = load(ARCHIVE, {"screens": {}, "runs": 0, "tried": {}}); found = load(FOUND, {}); S = arc["screens"]; tried = arc["tried"]; end = time.time() + seconds; faults = []
    def note(g):
        """the screen now open, put into the archive when new; None when its kind has enough"""
        sig, kind, b = look(g)
        with lock:
            if sig not in S:
                if sum(s["kind"] == kind for s in S.values()) >= PER_KIND: return None
                S[sig] = {"kind": kind, "path": list(g.script), "todo": [["tap", *p] for p in b] + extra(kind) + (things(g) if len(b) < 14 else []), "save": tag}
            elif len(g.script) < len(S[sig]["path"]) and S[sig]["save"] == tag: S[sig]["path"] = list(g.script)
        return sig
    def take(sig):
        with lock:
            if sig not in S or not S[sig]["todo"]: return None
            t = S[sig]["todo"]; base = S[sig]["kind"].rsplit(" ", 1)[0]
            key = lambda a: f"{base}|{a[0]} " + " ".join(str(v // 12 if isinstance(v, int) and a[0] != "obj" else v) for v in a[1:])
            low = min(tried.get(key(a), 0) for a in t); a = random.Random(len(t)).choice([a for a in t if tried.get(key(a), 0) == low])
            if low >= 2: t.clear(); return None     # pressed twice on screens like this one: enough
            t.remove(a); tried[key(a)] = low + 1
            return a
    def worker(i):
        while time.time() < end:
            with lock:
                n = arc["runs"]; arc["runs"] += 1
                open_ = [s for s in S.values() if s["todo"] and s["save"] == tag]
                goal = min(open_, key=lambda s: (sum(x["kind"] == s["kind"] and not x["todo"] for x in S.values()), len(s["path"]))) if open_ else None
                if goal is None and S and any(s["save"] == tag for s in S.values()): return
            name = f"{tag}{n:04d}"; g = None
            try:
                with Zc(name, save) as g:
                    if goal: g.replay(goal["path"])
                    else: g.start(); g.run(60)
                    sig = note(g); steps = 0; stuck = 0
                    while steps < 120 and time.time() < end and stuck < 3:
                        do = take(sig) if sig else None
                        if do is None: do = ["back"]; stuck += 1
                        else: stuck = 0
                        act(g, do); g.run(45); steps += 1; sig = note(g)
            except Stopped as e:
                with lock: faults.append((name, list(g.script) if g else goal and goal["path"], str(e)[-400:]))
                continue
            with lock:
                new = found_add(found, name, g.script, saw=g.saw); s = [k for k in new if not k.startswith("func")]
                if s: print(name, "+", ", ".join(s), flush=True)
    with ThreadPoolExecutor(workers) as pool:
        for f in [pool.submit(worker, i) for i in range(workers)]: f.result()
    store(ARCHIVE, arc); found.setdefault("faults", []).extend(map(list, faults)); merge(found)
    for n, sc, e in faults: print("STOPPED", n, sc[-6:] if sc else "", e)
    left = sum(len(s["todo"]) for s in S.values()); print(f"{len(S)} screens, {left} buttons left, {arc['runs']} runs")


def chars(g):
    """people in the picture: address -> (kind 0 cook 1 customer 2 zombie 3 staff, energy, object)"""
    at = {o[3]: o for o in g.objects()}; out = {}
    for a in g.seen("_ZN17CharacterInstance4tickEl"):
        c = g.word(a + 0x94)
        if a in at: out[a] = (g.byte(c + 9), g.float(c + 0x38), at[a])
    return out


def energy(g, a, v): g.do("w", hex(g.word(a + 0x94) + 0x38), hex(struct.unpack("<I", struct.pack("<f", v))[0]))


CARDS = ("RecipeBook", "CharacterDetails", "Store", "Storage")


def clear(g, times=6):
    """answers what is open: the lowest button of the dialog, the left one of two (OK)"""
    for _ in range(times):
        e = g.elements(); d = [x for x in e if "Dialog" in x[0] or "Reward" in x[0] or x[0] in CARDS]
        if not d: return True
        _, x, y, w, h, _ = d[-1]
        b = [q for q in e if "Button" in q[0] and x - 5 <= q[1] + q[3] / 2 <= x + w + 5 and y - 5 <= q[2] + q[4] / 2 <= y + h + 12]
        if d[-1][0] in CARDS and b: q = max(b, key=lambda q: q[1] - q[2]); g.tap(min(478, q[1] + q[3] // 2), max(2, q[2] + q[4] // 2))     # its X
        elif b: q = min(b, key=lambda q: (-(q[2] + q[4]) // 8, q[1])); g.tap(min(478, q[1] + q[3] // 2), q[2] + q[4] // 2)
        else: g.do("back")
        g.run(50)
    return False


def press(g, rnd, b):
    q = rnd.choice(b); g.tap(max(1, min(479, q[1] + q[3] // 2)), max(1, min(318, q[2] + q[4] // 2))); g.run(40)


def cafe_run(g, rnd, notes):
    if not g.start(): clear(g)
    clear(g); did = {}
    for _ in range(25):
        if time.time() > g.until: break
        s = g.scene()
        if not s or s[1] - s[0] != 0x1DC:                            # another place: out again by its own buttons
            b = [e for e in g.elements() if "Button" in e[0]]
            place = " ".join(x for x in g.state() if x.startswith("GameState")) or "?"; did[place] = did.get(place, 0) + 1
            if "Title" in place or "MainMenu" in place: g.tap(375, 252); g.run(60)
            elif b and rnd.random() < .7: press(g, rnd, b)
            else: g.do("back"); g.run(60)
            continue
        what = rnd.choice(["customer"] * 5 + ["zombie"] * 4 + ["stove"] * 3 + ["menu"] * 2 + ["shop"] * 3 + ["wait"] * 3 + ["hours"] * 2)
        C = chars(g) if what in ("customer", "zombie") else {}
        if what == "wait": g.run(400)
        elif what == "hours": g.do("clock", rnd.choice([120, 900, 3600, 20000])); g.run(200)
        elif what == "shop":                                         # a tab, an item, a place on the floor
            g.tap(37, 38); g.run(50); tabs = [e for e in g.elements() if "Button" in e[0] and 225 < e[2] < 236 and e[4] < 25]
            if tabs: press(g, rnd, tabs)
            items = [e for e in g.elements() if e[0] in ("FurnitureButton", "ItemButton")]
            if items: press(g, rnd, items)
            for _ in range(3): g.tap(rnd.randrange(120, 380), rnd.randrange(80, 240)); g.run(30)
        elif what == "menu": g.tap(37, rnd.choice([38, 102, 170, 235, 298])); g.run(60)
        else:
            o = [C[a][2] for a in C if (C[a][0] == 2) == (what == "zombie")] if C or what != "stove" else [o for o in g.objects() if o[0] == "Stove"]
            if not o: g.run(100); continue
            g.touch(rnd.choice(o)); g.run(30)
        did[what] = did.get(what, 0) + 1
        for _ in range(3):                                           # then what that opened: its buttons, not the ones always there
            b = [e for e in g.elements() if "Button" in e[0] and not (e[1] < 70 and e[1] > 0 and e[3] > 40) and not (e[2] < 60 and e[1] > 350)]
            if not b: break
            press(g, rnd, b); d = [e for e in g.elements() if e[0] == "ConfirmDialog"]
            if d: g.tap(d[0][1] + 72, d[0][2] + d[0][4] - 20); g.run(40)
        if what != "zombie" or rnd.random() < .5: clear(g)
    g.run(300); clear(g); notes.append(" ".join(f"{k} {v}" for k, v in did.items()))


def raid_run(g, rnd, notes):
    if not g.start(): clear(g)
    clear(g); g.do("clock", 50000); g.run(200 + rnd.randrange(400)); clear(g)   # raided cafes are closed for 12 hours
    for _ in range(8):                                               # a raid needs a zombie: infect customers while there is room
        C = chars(g); z = [a for a in C if C[a][0] == 2]; c = [a for a in C if C[a][0] == 1]
        if z and rnd.random() < .5: break
        if c: g.touch(C[rnd.choice(c)][2]); g.run(30); g.tap(374, 300); g.run(60); clear(g)
        g.run(150)
    if rnd.random() < .5:                                            # half the time they go rested
        for a in [a for a, c in chars(g).items() if c[0] == 2]: energy(g, a, 90)
        notes.append("helped")
    g.run(400)
    g.tap(37, 170); g.run(120)
    for _ in range(rnd.choice([0, 0, 1, 2, 3, 5])): g.tap(*rnd.choice([(463, 160), (463, 160), (17, 160)])); g.run(70)    # the map's arrows
    for page in range(6):
        cafes = [(e[1] + e[3] // 2, e[2] + e[4] // 2) for e in g.elements() if "Button" in e[0] and e[3] > 100]
        cafes = [(x, max(40, min(290, y))) for x, y in cafes if 5 < x < 475 and -10 < y < 330]; rnd.shuffle(cafes)
        for c in cafes:                                              # the own cafe and closed ones do not open: try the next
            g.tap(*c); g.run(100)
            d = [e for e in g.elements() if "Dialog" in e[0]]        # a question before the raid: its left button
            if d: notes.append(d[0][0]); g.tap(d[0][1] + 72, d[0][2] + d[0][4] - 20); g.run(100)
            if not any(x == "GameStateMap" for x in g.state()): g.run(100)
            if int(g.ask("cafe").split()[0], 16): g.tap(37, 170); g.run(120); continue      # that was the own cafe: back to the map
            if g.scene(): break
        if int(g.ask("raid"), 16): break
        g.tap(463, 160); g.run(70)
    if not int(g.ask("raid"), 16): notes.append("no raid"); return
    helped = rnd.random() < .75; alone = rnd.random() < .5; kills = 0
    for turn in range(40):
        C = chars(g); mine = [a for a in C if C[a][0] == 2]; foes = [a for a in C if C[a][0] != 2 and C[a][1] > 0]
        if not g.scene() or not mine or time.time() > g.until: break
        if helped:
            for a in mine: energy(g, a, 90)
        if not foes: notes.append("no one left"); g.run(300); break
        if turn % 4 == 0 or rnd.random() < .2:
            g.touch(C[rnd.choice(mine)][2]); g.run(15)
            if not alone:                                            # the bar's own Attack button
                b = [e for e in g.elements() if "Button" in e[0] and e[2] > 250 and e[1] < 330]
                if b: g.tap(b[0][1] + 20, b[0][2] + 15); g.run(10)
            foe = rnd.choice(foes); C = chars(g)
            if foe in C: g.touch(C[foe][2])
        for _ in range(4):
            g.run(60)
            if helped and g.scene():
                for a in mine:
                    if a in g.seen("_ZN17CharacterInstance4tickEl"): energy(g, a, 90)
        kills += sum(C[a][1] > 0 for a in C if a in foes and a not in chars(g))
        if g.scene() is None: break
    notes.append(("helped" if helped else "alone") + f" kills {kills} frame {g.frame}")
    if g.scene() and rnd.random() < .7:                              # the white flag, then yes
        g.tap(37, 103); g.run(60)
        for e in g.elements():
            if "Dialog" in e[0]: g.tap(e[1] + 72, e[2] + e[4] - 20); break
    g.run(400); notes.append("after: " + " ".join(sorted({e[0] for e in g.elements() if "Dialog" in e[0] or "Reward" in e[0]})))
    for _ in range(3): g.do("back"); g.run(60)


def play(what, tag, seconds, workers, save):
    """runs of one bot, each with its own dice, until the time is up"""
    found = load(FOUND, {}); end = time.time() + seconds; count = load(BOTS / f"count_{tag}.json", {}); faults = []
    def worker(i):
        while time.time() < end:
            with lock: n = count[tag] = count.get(tag, -1) + 1
            name = f"{tag}{n:04d}"; notes = []; g = None; rnd = random.Random(n); start = Path(save)
            done = sorted(p for p in BOTS.glob("*[0-9][0-9][0-9][0-9]") if not p.name.startswith("crawl") and p.name != name and (p / "playerCafe.caf").exists() and (p / "ended").exists())
            if done and rnd.random() < .8: start = rnd.choice(sorted(done, key=lambda p: (p / "ended").stat().st_mtime)[-6:])
            try:
                with Zc(name, start) as g: g.until = end + 5; what(g, rnd, notes)
            except (Stopped, ValueError) as e:
                with lock: faults.append((name, g and g.script[-5:], str(e)[-300:])); print("STOPPED", *faults[-1], flush=True)
                continue
            with lock:
                (BOTS / name / "ended").touch()                       # its save may be gone on from
                new = found_add(found, name, {"from": start.name, "commands": g.script}, "helped" if any("helped" in x for x in notes) or start != Path(save) else "reached", g.saw)
                print(name, "from", start.name, *notes, "+", " ".join(k.split("/")[-1] for k in new if not k.startswith("func")), flush=True)
    with ThreadPoolExecutor(workers) as pool:
        for f in [pool.submit(worker, i) for i in range(workers)]: f.result()
    merge(found); store(BOTS / f"count_{tag}.json", count)


def f_dream(g, rnd, notes):
    """working zombies carry countdowns to their next daydream (+0xa8) and bad idea (+0xb0)"""
    g.start(); clear(g); g.run(100)
    for off in (0xA8, 0xB0):
        z = [a for a, c in chars(g).items() if c[0] == 2]
        for a in z: g.do("w", hex(a + off), 1)
        g.run(300)
        for a in z:
            C = chars(g)
            if a in C: g.touch(C[a][2]); g.run(60)
        g.run(300)


def f_modes(g, rnd, notes):
    """a character's mode byte (+0x3c): rest, work, attack ..."""
    g.start(); clear(g); g.run(100)
    for mode in (3, 4, 6, 2, 1):
        for a in [a for a, c in chars(g).items() if c[0] == 2]:
            q = g.word(a + 0x94) + 0x3C; g.do("w", hex(q), hex(g.word(q) & ~0xFF | mode))
        g.run(500); clear(g)


def f_dialogs(g, rnd, notes):
    show = {"23ObjectiveCompleteDialog": (), "19FrequentFryerDialog": (1,), "18PendingOrderDialog": ()}
    for c in show: g.watch(f"_ZN{c}4tickEl")
    g.start(); clear(g); g.run(30)
    for c, args in show.items():
        a = g.seen(f"_ZN{c}4tickEl")
        if a: g.call(f"_ZN{c}4show" + ("Ei" if args else "Ev"), a[0], *args); g.run(60); g.do("shot", "forced_" + c[2:]); g.run(1); clear(g); g.run(30)


def f_anims(g, rnd, notes):
    """every animation number and facing of animationData.bin.mid on the zombies in the cafe, 25 frames each"""
    g.start(); clear(g); g.run(60)
    for k in range(30):
        for face in (1, 2):
            for a in [a for a, c in chars(g).items() if c[0] == 2][:1]:
                o = chars(g)[a][2]; g.show(o[1], o[2]); g.call("_ZN17CharacterInstance19setCurrentAnimationEhhb", a, k, face, 1); g.run(3)


def f_locker(g, rnd, notes):
    """a zombie sent to the locker room by the game's own button handler, then that room opened from the bar at the left"""
    g.start(); clear(g); g.run(60); z = [a for a, c in chars(g).items() if c[0] == 2]
    g.touch(chars(g)[z[-1]][2]); g.run(30); g.call("_ZN13GameStateCafe21onLockerButtonPressedEPS_P13ScreenElement", g.scene()[0], 0); g.run(500); clear(g)
    game = g.word(g.scene()[0] + 0xC); b = g.call("_Znwj", 0x400); g.call("_ZN19GameStateMeetLockerC1Ev", b)
    g.call("_ZN10CapcomGame12setNextStateEP9GameState", game, b); g.run(120)
    notes.append(" ".join(x for x in g.state() if x.startswith("GameState"))); g.do("shot", "forced_locker"); g.run(1)
    for x, y in ((67, 120), (240, 120)): g.tap(x, y); g.run(60)
    g.do("shot", "forced_locker2"); g.run(1)


def f_backup(g, rnd, notes):
    g.start(); clear(g); g.run(30); s = g.scene()[0]; game = g.word(s + 0xC)
    b = g.call("_Znwj", 108); g.call("_ZN24GameStateBackupSelectionC1Ev", b); g.call("_ZN10CapcomGame12setNextStateEP9GameState", game, b); g.run(120); g.do("shot", "forced_backup"); g.run(1)


def f_sounds(g, rnd, notes):
    """every effect of the table, one after the other, with the mix recorded for runtime/host/sound_check.py"""
    g.watch("_ZN10ZombieCafe4tickEl"); g.run(300); game = g.seen("_ZN10ZombieCafe4tickEl")[0]
    ids = [int(l.split("\t")[0]) for l in (GAME / "data" / "sounds.tsv").read_text(encoding="utf-8").splitlines() if l.split("\t")[0].isdigit()]
    for i in ids: g.call("_ZN10ZombieCafe10playEffectEif", game, i, 0); g.run(20)
    g.run(240)


def forced(save):
    """each scenario on its own copy of the save, side by side"""
    todo = {k[2:]: v for k, v in globals().items() if k.startswith("f_")}; found = load(FOUND, {})
    def one(k):
        name = "forced_" + k; notes = []; x = ["--record-sound", str(BOTS / "forced_sounds.wav")] if k == "sounds" else []
        try:
            with Zc(name, save, *x) as g: g.until = 1e12; todo[k](g, random.Random(1), notes)
            return name, g, "ok " + " ".join(notes)
        except (Stopped, ValueError, IndexError, TypeError) as e: return name, g, f"{type(e).__name__} {str(e)[-300:]}"
    with ThreadPoolExecutor(3) as pool:
        for name, g, r in pool.map(one, todo):
            new = found_add(found, name, {"from": Path(save).name, "commands": g.script}, "forced", g.saw) if (GAME / "build" / "host" / f"bot_{name}.json").exists() else []
            print(name, r, "+", " ".join(k.split("/")[-1] for k in new if not k.startswith("func")))
    merge(found)


def report():
    f = load(FOUND, {})
    for k in ("sound", "anim", "shown", "func"):
        x = [(n[len(k) + 1:], v["how"]) for n, v in f.items() if n.startswith(k + " ")]
        print(k, len(x), {h: sum(y == h for _, y in x) for h in HOW})
        if k != "func": print("  ", " ".join(sorted(n.split("/")[-1] for n, _ in x)))


def fill():
    """the open rows of the checklist, from what the bots found"""
    f = load(FOUND, {}); p = GAME / "docs" / "PARITY_CHECKLIST.md"; day = time.strftime("%Y-%m-%d"); n = {"runs": 0, "partly": 0, "todo": 0}
    say = {"reached": "in play", "helped": "in play from a cafe the bots had helped", "forced": "by calling the game's own function"}
    files = {}
    for x in (GAME / "original" / "unpacked" / "res" / "raw").glob("*.ogg"): files.setdefault(re.sub(r"\d+$", "", x.stem), []).append(x.name)
    first = lambda pat: [v for k, v in f.items() if re.fullmatch(pat, k)]
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        c = [x.strip() for x in line.split("|")]
        if len(c) == 8 and (c[5] == "todo" or "(bot)" in c[5]):
            kind, name = c[1], c[2]; got = []; all_ = 1
            if kind == "sound":
                want = files.get(name.split(" (")[0], []); all_ = len(want); got = [f["sound res/raw/" + x] for x in want if "sound res/raw/" + x in f]
            elif kind == "music": got = first("sound " + re.escape(name) + r"(\.ogg)?")
            elif kind == "animation": got = first("anim " + re.escape(name))
            elif kind == "dialog": got = first("shown " + re.escape(name))
            elif kind == "screen": got = first(rf"func _ZN\d+{re.escape(name)}4tickEl")
            elif kind == "task": got = first(rf"func _ZN\d+{re.escape(name)}4tickEl")
            if got:
                how = max((v["how"] for v in got), key=HOW.index); word = "runs" if len(got) == all_ else "partly"
                c[4] = "B"; c[5] = f"{word} (bot): " + (f"{len(got)} of {all_} files, " if all_ > 1 else "") + f"{say[how]}, {got[0]['run']}, {day}"
                n[word] += 1; line = "| " + " | ".join(c[1:7]) + " |"
            else: n["todo"] += 1
        out.append(line)
    p.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n"); print(n)


if __name__ == "__main__":
    a = sys.argv[1:]; made = GAME / "build" / "bots_new" / "made"       # the cafe every bot begins with, made once
    if a[:1] in (["crawl"], ["cafe"], ["raid"]) and len(a) < 4 and not made.exists(): shutil.copytree(new_cafe(made.parent), made)
    if a[:1] == ["crawl"]: crawl(float(a[1]) if len(a) > 1 else 50, int(a[2]) if len(a) > 2 else 4, Path(a[3]) if len(a) > 3 else made, a[4] if len(a) > 4 else "crawl")
    elif a[:1] in (["raid"], ["cafe"]): play({"raid": raid_run, "cafe": cafe_run}[a[0]], a[4] if len(a) > 4 else a[0], float(a[1]) if len(a) > 1 else 50, int(a[2]) if len(a) > 2 else 4, Path(a[3]) if len(a) > 3 else made)
    elif a[:1] == ["forced"]: forced(Path(a[1]))
    elif a[:1] == ["report"]: report()
    elif a[:1] == ["fill"]: fill()
    else: sys.exit(__doc__)
