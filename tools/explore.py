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
import re, shutil, struct, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zcbot import GAME, Zc, new_cafe
from runtime.host.explore import Explorer

BOTS = GAME / "build" / "bots"; RAW = GAME / "original" / "unpacked" / "res" / "raw"


def things(g):
    """people and furniture of the cafe or the raid now open, a few of each class"""
    seen = {}
    for o in g.objects(): seen[o[0]] = seen.get(o[0], 0) + 1
    return [["obj", c, i] for c, n in seen.items() if c != "CafeWall" for i in range(min(n, 4))]


def act(g, a):
    if a[0] != "obj": return g.do(*a)
    o = [o for o in g.objects() if o[0] == a[1]]
    if len(o) > a[2]: g.touch(o[a[2]])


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
    todo = {k[2:]: v for k, v in globals().items() if k.startswith("f_")}
    return X.forced(todo, save, lambda k: ["--record-sound", str(BOTS / "forced_sounds.wav")] if k == "sounds" else [])


def match(kind, name, f):
    """which findings prove a row of the checklist, and how many files it stands for"""
    first = lambda pat: [v for k, v in f.items() if re.fullmatch(pat, k)]; name_ = re.escape(name)
    if kind == "sound":
        want = [x.name for x in RAW.glob("*.ogg") if re.sub(r"\d+$", "", x.stem) == name.split(" (")[0]]
        return [f["sound res/raw/" + x] for x in want if "sound res/raw/" + x in f], len(want)
    pat = {"music": rf"sound {name_}(\.ogg)?", "animation": f"anim {name_}", "dialog": f"shown {name_}"}.get(kind)
    if kind in ("screen", "task"): pat = rf"func _ZN\d+{name_}4tickEl"
    return (first(pat) if pat else []), 1


X = Explorer(GAME, Zc, skip={"ImageElement", "BitmapTextElement", "ScreenElement", "TutorialArrow", "ProgressBar", "HudElement", "MessageElement", "ImageAnimation"},
             things=things, act=act, save_file="playerCafe.caf", say={"helped": "in play from a cafe the bots had helped"})


if __name__ == "__main__":
    a = sys.argv[1:]; made = GAME / "build" / "bots_new" / "made"       # the cafe every bot begins with, made once
    if a[:1] in (["crawl"], ["cafe"], ["raid"]) and len(a) < 4 and not made.exists(): shutil.copytree(new_cafe(made.parent), made)
    if a[:1] == ["crawl"]: X.crawl(float(a[1]) if len(a) > 1 else 50, int(a[2]) if len(a) > 2 else 4, Path(a[3]) if len(a) > 3 else made, a[4] if len(a) > 4 else "crawl")
    elif a[:1] in (["raid"], ["cafe"]): X.play({"raid": raid_run, "cafe": cafe_run}[a[0]], a[4] if len(a) > 4 else a[0], float(a[1]) if len(a) > 1 else 50, int(a[2]) if len(a) > 2 else 4, Path(a[3]) if len(a) > 3 else made)
    elif a[:1] == ["forced"]: sys.exit(not forced(Path(a[1])))
    elif a[:1] == ["report"]: X.report()
    elif a[:1] == ["fill"]: X.fill(match)
    else: sys.exit(__doc__)
