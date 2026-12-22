"""Route B feasibility spike for Zombie Cafe: run the original libZombieCafeAndroid.so off-device.

Loads the user's own library (original/unpacked/lib/armeabi) into the framework's Runner (Unicorn ARM CPU),
gives it a fake Java VM (runtime/jni.py) whose CC_Android static methods are Python stand-ins, and drives the
same entry points the game's Java half calls on a phone:

    JNI_OnLoad -> ZombieCafeAndroid.InitMethodCalls -> CapcomRenderer.CreateGame(w, h, sx, sy)
    -> SmurfsRenderer.resize -> every frame CapcomRenderer.render(dt)  (CapcomApp::tickApp + paintApp)

Run with the framework's Python:  python tools/route_b_spike.py [--frames N] [--shot frame,frame]
Writes build/route_b/ (timings JSON, unhandled lists, screenshots). Reads original/ only.
"""
import argparse, json, struct, sys, time, zlib
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
FW = GAME.parents[1]
sys.path.insert(0, str(FW))
from oracle.runner import Runner, Double, i2f                                   # noqa: E402
from oracle.hooks.stdio import Files                                             # noqa: E402
from oracle.hooks.clock import FakeClock                                         # noqa: E402
from oracle.hooks.rng import LibcRandom                                          # noqa: E402
from runtime.jni import JavaVM, JArray  # noqa: E402
from runtime.gles1 import GLES1  # noqa: E402

LIB = GAME / "original/unpacked/lib/armeabi/libZombieCafeAndroid.so"
ASSETS = GAME / "original/unpacked/assets"
RAW = GAME / "original/unpacked/res/raw"
OUT = GAME / "build/route_b"
PKG = "com/capcom/zombiecafeandroid/"
J = "Java_com_capcom_zombiecafeandroid_"


class Timer:
    """Wall time spent inside Python handlers (imports, JNI): subtracted to get the guest's own time."""
    def __init__(self): self.t = 0.0; self.n = 0


class CCAndroid:
    """Python stand-ins for the static methods of com.capcom.zombiecafeandroid.CC_Android (fromNative_*).
    Online features answer 'not connected'; purchases 'nothing bought'; files live in memory."""
    def __init__(self, files, clock, log):
        self.files, self.clock, self.log, self.prefs, self.textures = files, clock, log, {}, []
        self.sounds = []

    # files: the game's own save/data files (in memory) and its assets
    def _asset(self, p):
        p = p.lstrip("/")
        for c in (p, "assets/" + p):
            d = self.files.data(c)
            if d is not None: return bytes(d)
        return None
    def fromNative_doesFileExist(self, p): r = self._asset(p) is not None; self.log("exists?", p, r); return r
    def fromNative_fileGetSize(self, p): d = self._asset(p); self.log("size", p, None if d is None else len(d)); return -1 if d is None else len(d)
    def fromNative_fileRead(self, p, *a):
        d = self._asset(p); self.log("read", p, a, None if d is None else len(d)); return d
    def fromNative_fileWrite(self, p, *a):
        self.log("write", p, a[:2]); data = a[-1] if a else b""
        self.files.files[p] = bytearray(data or b""); return True
    def fromNative_fileDelete(self, p): self.files.files.pop(p, None); return True
    def fromNative_fileRename(self, a, b):
        if a in self.files.files: self.files.files[b] = self.files.files.pop(a)
        return True

    # pictures: Java decoded PNGs with BitmapFactory and returned ARGB ints
    def fromNative_loadTexture(self, p, flag):
        from PIL import Image
        d = self._asset(p)
        self.log("texture", p, flag, None if d is None else len(d))
        if d is None: return None
        import io
        im = Image.open(io.BytesIO(d)).convert("RGBA"); w, h = im.size
        import numpy as np
        a = np.frombuffer(im.tobytes(), np.uint8).reshape(-1, 4).astype(np.uint32)
        argb = ((a[:, 3] << 24) | (a[:, 0] << 16) | (a[:, 1] << 8) | a[:, 2]).view(np.int32).tolist()
        self.textures.append((p, w, h))
        return [w, h] + argb

    # options (SharedPreferences)
    def fromNative_CCOptionsInit(self, *a): return None
    def _get(self, k, d): return self.prefs.get(k, d)
    def _set(self, k, v): self.prefs[k] = v
    fromNative_CCOptionsGetInt = fromNative_CCOptionsGetBool = fromNative_CCOptionsGetFloat = _get
    fromNative_CCOptionsGetUInt = fromNative_CCOptionsGetUInt64 = _get
    fromNative_CCOptionsSetInt = fromNative_CCOptionsSetBool = fromNative_CCOptionsSetFloat = _set
    fromNative_CCOptionsSetUInt = fromNative_CCOptionsSetUInt64 = fromNative_CCOptionsSetString = _set
    def fromNative_CCOptionsGetString(self, k, d): v = self.prefs.get(k, d); return None if v is None else (v.encode() + b"\0")

    # time
    def fromNative_CCSecondsSince1970(self): return self.clock.now_us // 1000000 if hasattr(self.clock, "now_us") else 1734800000
    def fromNative_GetDate(self, what): return 0
    def fromNative_GetDateString(self, what): return b"2026-12-21\0"

    # device
    def fromNative_GetGraphicSet(self): return 0
    def fromNative_GetAndroidDevice(self): return 0
    def fromNative_GetDeviceID(self): return b"0000000000000000\0"
    def fromNative_GetAndroidID(self): return b"0000000000000000\0"
    def fromNative_GetProductID(self): return b"zombiecafe\0"
    def fromNative_GetCountryCode(self): return b"US\0"
    def fromNative_IsAmazon(self): return False
    def fromNative_IsKindle(self): return False

    # online: nothing is reachable
    def fromNative_IsConnected(self): return False
    def fromNative_Connected(self): return False
    def fromNative_LoggedIn(self): return False

    # sound: recorded, not played (tests are silent)
    def fromNative_initSound(self, *a): return True
    def fromNative_SoundsLoaded(self, *a): return True
    def fromNative_loadEffect(self, i, name): self.sounds.append(("load", i, name)); return True
    def fromNative_loadMusic(self, i, name): self.sounds.append(("music", i, name)); return True
    def fromNative_startEffect(self, *a): self.sounds.append(("play",) + a); return True
    def fromNative_isEffectPlaying(self, *a): return False
    def fromNative_isMusicPlaying(self, *a): return False


def build(frames_log=False, w=480, h=320):
    e = Runner([(str(LIB), 0)], hooksets=("libc", "libm", "pthread", "stdio", "gl", "zlib"))
    files = Files(roots=[("assets/", ASSETS), ("", ASSETS), ("res/raw/", RAW)])
    e.use(files)
    clock = FakeClock().install(e)
    LibcRandom(1).install(e)
    logs = []
    def log(*a):
        logs.append(" ".join(map(str, a)))
        if frames_log: print("  java:", *a)
    java = CCAndroid(files, clock, log)
    vm = JavaVM({PKG + "CC_Android": java}).install(e)
    e.hook("__android_log_print", lambda e: (logs.append("log: " + (e.sarg(2) or "")), 0)[1])
    return e, vm, java, files, clock, logs


def timed_hooks(e, timer):
    """Wrap every import/JNI handler so the wall time spent in Python is known (the host side's cost)."""
    for k, fn in list(e.hooks.items()):
        def w(e, fn=fn):
            t = time.perf_counter()
            try: return fn(e)
            finally: timer.t += time.perf_counter() - t; timer.n += 1
        e.hooks[k] = w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=600)
    ap.add_argument("--shots", default="", help="frames to paint and save, e.g. 30,300")
    ap.add_argument("--taps", default="", help="frame:x,y;frame:x,y  (screen pixels, 480x320, top-left origin)")
    ap.add_argument("--size", default="480x320")
    ap.add_argument("--name", default="run")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--count", default="", help="frames whose guest instructions are counted (slow), e.g. 100,900")
    ap.add_argument("--swap", action="store_true", help="pass touch points as (y, x)")
    a = ap.parse_args()
    W, H = map(int, a.size.split("x"))
    OUT.mkdir(parents=True, exist_ok=True)
    shots = {int(x) for x in a.shots.split(",") if x}
    counts = {int(x) for x in a.count.split(",") if x}; counted = {}
    from unicorn import UC_HOOK_BLOCK
    taps = {}
    for t in filter(None, a.taps.split(";")):
        f, xy = t.split(":"); x, y = map(float, xy.split(",")); taps.setdefault(int(f), []).append((x, y))
    t0 = time.perf_counter()
    e, vm, java, files, clock, logs = build(a.verbose, W, H)
    gl = GLES1(W, H).install(e)
    dialogs = []
    java.fromNative_initDialog = lambda *args: dialogs.append(args)
    java.fromNative_initDialogNoCallBack = lambda *args: dialogs.append(("nocallback",) + args)
    for n in ("fromNative_setEffectVolume", "fromNative_setMusicVolume", "fromNative_stopEffect", "fromNative_Facebook2",
              "fromNative_showDialog", "fromNative_freeDialog", "fromNative_UpdateWidget", "fromNative_ProgressBar"):
        setattr(java, n, lambda *args: True)
    timer = Timer(); timed_hooks(e, timer)
    ran, failed = e.init(strict=False)
    e.call("JNI_OnLoad", vm.vm, 0)
    act = vm.ref("ZombieCafeAndroid activity")
    print(f"boot: load+constructors+JNI_OnLoad {time.perf_counter() - t0:.2f} s, {len(ran)} constructors")
    e.call(J + "CapcomRenderer_CreateGame", vm.env, act, 0, W, H, 1.0, 1.0)
    gl.surface_created()                        # the Java renderer's onSurfaceCreated: GL_BLEND, SRC_ALPHA / ONE_MINUS_SRC_ALPHA
    gl.surface_changed(W, H)                    # the Java renderer's onSurfaceChanged: glViewport + glOrthof
    e.call(J + "SmurfsRenderer_resize", vm.env, act, W, H)
    rows, answered, stop, ups = [], 0, None, {}
    touch = (lambda x, y: (float(y), float(x))) if a.swap else (lambda x, y: (float(x), float(y)))
    try:
        for f in range(a.frames):
            for (x, y) in taps.get(f, []):           # a tap: down now, up 4 frames later
                e.call(J + "ZombieCafeAndroid_mouseDown", vm.env, act, *touch(x, y))
                ups.setdefault(f + 4, []).append((x, y))
            for (x, y) in ups.pop(f, []):
                e.call(J + "ZombieCafeAndroid_mouseUp", vm.env, act, *touch(x, y))
            if len(dialogs) > answered:
                d = dialogs[answered]; answered += 1
                print(f"frame {f}: dialog {d[:3]} -> answered (DialogCallBack)")
                if d[0] != "nocallback": e.call(J + "ZombieCafeAndroid_DialogCallBack", vm.env, act, 0)
            gl.paint = f in shots; gl.new_frame()
            hb = None
            if f in counts:
                nbytes = [0, 0]
                def blk(uc, addr, size, _): nbytes[0] += size; nbytes[1] += 1
                lib = e.mods[0]; hb = e.uc.hook_add(UC_HOOK_BLOCK, blk, begin=lib["lo"], end=lib["hi"] - 1); e.uc.ctl_flush_tb()
            h0, n0 = timer.t, timer.n; tf = time.perf_counter()
            e.call(J + "CapcomRenderer_render", vm.env, act, 16)
            wall = time.perf_counter() - tf; host = timer.t - h0
            clock.advance(1 / 60)
            if hb is not None:
                e.uc.hook_del(hb); e.uc.ctl_flush_tb()
                insns = round(nbytes[0] / 2.1)          # Thumb-1: 2-byte instructions, BL pairs 4: about 2.1 bytes each
                counted[f] = dict(code_bytes=nbytes[0], blocks=nbytes[1], insns_est=insns)
                print(f"frame {f}: ~{insns/1e6:.2f} M guest instructions, {nbytes[1]} blocks")
            rows.append(dict(frame=f, wall_ms=round(wall * 1000, 3), host_ms=round(host * 1000, 3),
                             guest_ms=round((wall - host) * 1000, 3) if not (gl.paint or f in counts) else None,
                             imports=timer.n - n0, draws=gl.frame_draws, verts=gl.frame_verts))
            if gl.paint: gl.png(OUT / f"{a.name}_f{f:04d}.png"); print(f"frame {f}: screenshot, {gl.frame_draws} draws")
            if f % 60 == 0: print(f"frame {f}: wall {wall*1000:.1f} ms (host handlers {host*1000:.1f} ms, {timer.n - n0} calls), {gl.frame_draws} draws")
    except Exception as ex:
        stop = str(ex); print("STOPPED:", ex)
    timed = [r for r in rows if r["guest_ms"] is not None]
    summ = {}
    if timed:
        import statistics as st
        g = sorted(r["guest_ms"] for r in timed[30:] or timed); w_ = sorted(r["wall_ms"] for r in timed[30:] or timed)
        summ = dict(frames=len(rows), guest_ms_median=st.median(g), guest_ms_p99=g[int(len(g) * .99) - 1] if len(g) > 1 else g[0],
                    guest_ms_max=g[-1], wall_ms_median=st.median(w_), wall_ms_max=w_[-1],
                    draws_max=max(r["draws"] for r in rows), imports_per_frame_median=st.median(r["imports"] for r in timed))
    out = dict(name=a.name, size=[W, H], summary=summ, stop=stop, errors=e.errors[:50], unknown_imports=e.unknown,
               jni_missing=vm.missing, jni_calls=vm.calls, textures_uploaded=gl.tex_uploads, dialogs=[list(map(str, d)) for d in dialogs],
               sounds=java.sounds[:50], counted=counted, rows=rows)
    (OUT / f"{a.name}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("summary:", summ); print("errors:", e.errors[:10]); print("unknown imports:", e.unknown); print("jni missing:", vm.missing)
    print("last logs:", logs[-8:])


if __name__ == "__main__":
    main()
