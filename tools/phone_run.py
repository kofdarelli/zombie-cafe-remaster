"""One run of the route B host on the phone: options in, logcat and the timing JSON out.

    python tools/phone_run.py <name> [driver options ...]       e.g. phone_run.py busy16a --frames 6000 --open 1300 ...

Writes the options to the app's files folder (args.txt), starts the NativeActivity, waits for "zc_host finished" in
logcat, saves the log to build/host-phone/<name>.log and pulls build/host/<name>.json from the phone. Never unlocks the
phone: when it is locked or asleep it says so and stops (exit code 3). The device comes from ADB_SERIAL (adb's
default device otherwise); adb from [tools] android_sdk in config.local.toml.
"""
import os, subprocess, sys, tempfile, time
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME.parents[1]))
from setup import config  # noqa: E402

PKG = "org.remaster.zchost"
FILES = f"/sdcard/Android/data/{PKG}/files"


def adb(*args, check=True):
    sdk = Path(config.load().get("tools", {}).get("android_sdk", ""))
    exe = sdk / "platform-tools" / ("adb.exe" if sys.platform == "win32" else "adb")
    serial = os.environ.get("ADB_SERIAL")
    cmd = [str(exe)] + (["-s", serial] if serial else []) + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode: sys.exit(f"FAIL: adb {' '.join(map(str, args))}: {r.stderr.strip()}")
    return r.stdout


def locked():
    w = adb("shell", "dumpsys", "window")
    p = adb("shell", "dumpsys", "power")
    return "isKeyguardShowing=true" in w or "mWakefulness=Awake" not in p


def screen():
    """Which screen is in use (fold state) and its display mode, as the phone reports them."""
    st = adb("shell", "cmd", "device_state", "print-state", check=False).strip()
    mode = next((l.strip() for l in adb("shell", "dumpsys", "display", check=False).splitlines() if "mActiveSfDisplayMode" in l), "")
    return f"device_state={st} {mode[:160]}"


def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    name, opts = sys.argv[1], sys.argv[2:]
    if "--name" not in opts: opts += ["--name", name]
    if locked():
        print("LOCKED: the phone is locked or asleep; waiting for its owner (it is never unlocked from here)")
        sys.exit(3)
    out = GAME / "build" / "host-phone"; out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(" ".join(opts) + "\n"); args_file = f.name
    adb("push", args_file, f"{FILES}/args.txt"); os.unlink(args_file)
    if (GAME / "data" / "sounds.tsv").exists():                   # the effect table (tools/sound_map.py)
        # beside args.txt: a folder made over adb belongs to the shell user and the app cannot read inside it
        adb("push", str(GAME / "data" / "sounds.tsv"), f"{FILES}/sounds.tsv")
    adb("shell", "am", "force-stop", PKG)
    adb("logcat", "-c")
    screen_before = screen()
    adb("shell", "am", "start", "-n", f"{PKG}/android.app.NativeActivity")
    t0, log = time.time(), ""
    while time.time() - t0 < 1800:
        time.sleep(5)
        log = adb("logcat", "-d", "-s", "zc_host:*", "DEBUG:*", "libc:*", check=False)
        if "zc_host finished" in log or "Fatal signal" in log or "STOPPED" in log: break
    log = f"screen before: {screen_before}\nscreen after: {screen()}\n" + log
    (out / f"{name}.log").write_text(log, encoding="utf-8")
    adb("pull", f"{FILES}/build/host/{name}.json", str(out / f"{name}.json"), check=False)
    for line in log.splitlines():
        if any(k in line for k in ("boot:", "chunk", "stall", "errors:", "STOPPED", "Fatal", "finished", "dropped", "window", "screen")): print(line)
    print(f"-> {out / (name + '.log')}")


if __name__ == "__main__":
    main()
