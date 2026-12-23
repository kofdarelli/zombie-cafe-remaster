"""Put the Windows app together in one folder: the program, the DLLs it needs, the game's own files and an icon.

    python tools/package_windows.py [out folder]          default: build/package/windows/Zombie Cafe

The folder holds the owner's game files (from original/unpacked), so it stays on this machine: it is under build/
(git-ignored) and is never committed, pushed or published. Run ZombieCafe.exe with no options to play; saves go to
%APPDATA%\\Zombie Cafe Remaster\\save, the log to %APPDATA%\\Zombie Cafe Remaster\\log.txt.
Needs: the Windows host built (python runtime/host/build.py host build/host-win), data/sounds.tsv
(tools/sound_map.py), and [runtime.host] vcvars in config.local.toml (for the Visual C++ runtime DLLs and dumpbin).
"""
import os, shutil, stat, subprocess, sys
from pathlib import Path

GAME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GAME.parents[1]))
from setup import config  # noqa: E402
from PIL import Image  # noqa: E402

BUILD = GAME / "build" / "host-win"
U = GAME / "original" / "unpacked"


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else GAME / "build" / "package" / "windows" / "Zombie Cafe"
    exe = BUILD / "ZombieCafe.exe"
    if not exe.exists(): sys.exit(f"FAIL: {exe} missing: build the Windows host first")
    if not (GAME / "data" / "sounds.tsv").exists(): sys.exit("FAIL: data/sounds.tsv missing: run tools/sound_map.py")
    vcvars = Path(config.load().get("runtime", {}).get("host", {}).get("vcvars", ""))
    vc = vcvars.parents[2] if vcvars.name else None             # ...\VC
    if not vc or not vc.is_dir(): sys.exit("FAIL: set [runtime.host] vcvars in config.local.toml")
    # the originals are read-only; copies get ordinary write permission, and an old package goes even if read-only
    if out.exists(): shutil.rmtree(out, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))
    out.mkdir(parents=True)

    shutil.copy2(exe, out / exe.name)
    for dll in BUILD.glob("*.dll"): shutil.copy2(dll, out / dll.name)
    # the Visual C++ runtime the program links to, beside it (Microsoft's "app-local" way), so a PC without the
    # Visual C++ Redistributable runs it too
    crt = sorted((vc / "Redist" / "MSVC").glob("*/x64/Microsoft.VC*.CRT"))
    if not crt: sys.exit(f"FAIL: no Visual C++ runtime folder under {vc / 'Redist' / 'MSVC'}")
    dumpbin = sorted((vc / "Tools" / "MSVC").glob("*/bin/Hostx64/x64/dumpbin.exe"))
    needed = set()
    for f in [out / exe.name, *out.glob("*.dll")]:
        r = subprocess.run([str(dumpbin[-1]), "/nologo", "/dependents", str(f)], capture_output=True, text=True)
        needed |= {l.strip().lower() for l in r.stdout.splitlines()
                   if l.strip().lower().endswith(".dll") and not l.strip().lower().startswith("dump of file")}
    copied = []
    for dll in crt[-1].glob("*.dll"):
        if dll.name.lower() in needed: shutil.copy2(dll, out / dll.name); copied.append(dll.name)

    # the game's files, in the layout the driver reads (only what it uses: assets, sounds, the native library)
    for sub in ("assets", "res/raw", "lib/armeabi"):
        shutil.copytree(U / sub, out / "original" / "unpacked" / sub, copy_function=shutil.copyfile)
    (out / "data").mkdir()
    shutil.copy2(GAME / "data" / "sounds.tsv", out / "data" / "sounds.tsv")
    if (GAME / "data" / "hd").is_dir(): shutil.copytree(GAME / "data" / "hd", out / "data" / "hd")
    else: print("NOTE: no data/hd, so this package has the original art only (tools/hd_sources.py)")
    # the window and taskbar icon, from the game's own launcher icon
    Image.open(U / "res" / "drawable" / "game_icon.png").convert("RGBA").save(
        out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (72, 72)])
    (out / "README.txt").write_text(
        "Zombie Cafe (remaster, for the owner's own use)\r\n\r\n"
        "Start ZombieCafe.exe. Esc or the mouse's back button is the phone's Back key.\r\n"
        "In the cafe: 1 shop, 2 orders, 3 map, 4 cookbook, 5 zombies, 6 fridge, 7 storage; arrows move, the wheel zooms, right click is Back.\r\n"
        "They also work in raids; over the shop, the cookbook, the map and lists the wheel turns or scrolls.\r\n"
        "F1 PC options (all keys can be changed there), F2 HD or original art, Tab speed, F11 or Alt+Enter full screen, M mute.\r\n"
        "Saves: %APPDATA%\\Zombie Cafe Remaster\\save   Log: %APPDATA%\\Zombie Cafe Remaster\\log.txt\r\n", encoding="utf-8")
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"OK: {out} ({size / 1e6:.1f} MB); runtime DLLs: {', '.join(copied) or 'none needed'}; needs: {', '.join(sorted(needed))}")


if __name__ == "__main__":
    main()
