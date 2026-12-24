"""Zombie Cafe for bots: the game under the remote control (runtime/host/remote.py), with its screen, cafe and characters
read from the game's memory. Used by tools/explore.py. Offsets were read from the game's own code (ScreenElement,
CharacterInstance::setCurrentAnimation and die, AttackTask::tick, GameStateRaid::attackAll).
"""
import shutil, struct, sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME.parents[1]))
from runtime.host.remote import Game, Stopped  # noqa: E402,F401

EXE = GAME / "build" / "host-win" / ("zc_host.exe" if sys.platform == "win32" else "zc_host")
PAINT = "_ZN13ScreenElement5paintEP14CapcomGraphics"
CHAR = "_ZN17CharacterInstance4tickEl"
s16 = lambda v: (v & 0xFFFF) - ((v & 0x8000) << 1)
s32 = lambda v: v - ((v & 0x80000000) << 1)


class Zc(Game):
    def __init__(self, name, save=None, *options, copy=True):
        """save: a folder with a cafe to start from; the run works on its own copy"""
        self.name = name; self.saves = GAME / "build" / "bots" / name
        if copy:
            for x in ("", "_2", "_3"): shutil.rmtree(str(self.saves) + x, ignore_errors=True)
            if save: shutil.copytree(save, self.saves)
        self.vt = {}
        super().__init__(EXE, GAME, "--name", "bot_" + name, "--save-dir", str(self.saves), *([] if "--record-sound" in options else ["--no-sound"]), *options)
        self.saw = {}                               # class -> frame it was first seen on the screen after a run()
        for s in (PAINT, CHAR): self.watch(s)

    def run(self, frames=1):
        f = super().run(frames)
        for e in self.elements(): self.saw.setdefault(e[0], f)
        return f

    def cls(self, obj):
        """the class of a C++ object, from its vtable's symbol"""
        v = self.word(obj)
        if v not in self.vt:
            n = self.ask("at", hex(v)).split("+")[0]; n = n[n.find("_ZTV") + 4:] if "_ZTV" in n else "?"
            self.vt[v] = n.lstrip("0123456789")
        return self.vt[v]

    def elements(self):
        """what the player sees after the last frame: (class, x, y, w, h, address), in drawing order"""
        return [(c, *map(int, v)) for c, *v in (e.split(",") for e in self.ask("screen").split())]

    # the cafe in play: GameState +0xc -> ZombieCafe, +0x21c -> Cafe, +0x38 its list of objects (node: object, before, next)
    def scene(self):
        """(game state, address of its camera) of the cafe or the raid; None in menus"""
        c = int(self.ask("cafe").split()[0], 16)
        if c: return c, c + 0x1DC
        r = int(self.ask("raid"), 16)
        return (r, r + 0x78) if r else None

    def objects(self):
        s = self.scene()
        if not s: return []
        cafe = self.word(self.word(s[0] + 0xC) + 0x21C) if s[1] - s[0] == 0x1DC else self.word(s[0] + 0x5C)
        out, n = [], self.word(cafe + 0x38)
        while n and len(out) < 3000:
            o, _, n = self.words(n, 3); p = self.word(o + 0x1C); out.append((self.cls(o), s16(p >> 16), s16(p), o))     # x is the upper half
        return out

    def place(self, x, y):
        """where a point of the cafe is on the screen"""
        cam, zoom = self.words(self.scene()[1], 2); z = struct.unpack("<f", struct.pack("<I", zoom))[0]
        return round(x * z) + s16(cam >> 16), round(y * z) + s16(cam)

    def show(self, x, y, at=(240, 200)):
        """moves the camera until that point is at `at` on the screen (as dragging does, in one go)"""
        a = self.scene()[1]; cam = self.word(a); px, py = self.place(x, y)
        self.do("w", hex(a), hex((s16(cam >> 16) + at[0] - px & 0xFFFF) << 16 | (s16(cam) + at[1] - py & 0xFFFF))); self.run(2)
        return self.place(x, y)

    def touch(self, o):
        """brings an object of objects() to the middle of the screen and taps it: a little above its point, which is at its feet"""
        self.show(o[1], o[2]); now = [p for p in self.objects() if p[3] == o[3]]
        if now: self.do("tap", *self.place(now[0][1], now[0][2] - (60 if o[0] == "CharacterInstance" else 30)))

    def state(self): return sorted({n[3:].lstrip("0123456789")[:-7] for n in self.alive("4tickEl") if n.startswith("_ZN")})

    def start(self):
        """from the title to the cafe"""
        self.run(420); self.tap(375, 252)
        for _ in range(40):
            self.run(15)
            if self.ask("cafe").endswith("open"): return True
        return False


def new_cafe(folder):
    """a cafe from nothing (the chef, the tutorial skipped, back to the menu, which saves): the folder with its save"""
    empty = Path(folder) / "empty"; empty.mkdir(parents=True, exist_ok=True)
    with Zc("new_" + Path(folder).name, empty, "--open", "900") as g:
        for f, *t in ((420, 375, 252), (530, 70, 130), (610, 372, 262), (960, 452, 302), (1150, None)):
            g.run(f - g.frame)
            if t[0] is not None: g.tap(*t)
        g.do("back"); g.run(120)
    if not (g.saves / "playerCafe.caf").exists(): sys.exit("FAIL: no new cafe was saved")
    return g.saves
