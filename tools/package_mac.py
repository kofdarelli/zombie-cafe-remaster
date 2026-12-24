"""Put the Mac app together: the program built on GitHub's Apple Silicon runner plus the game's own files, here.

    python tools/package_mac.py <folder with MacOS/ZombieCafe and Frameworks/>   (the zc-mac workflow's download)

When the folder also has _CodeSignature/, the program was sealed (codesign) on the Mac together with these same game
files: macOS checks every file against that list, and calls a downloaded app "damaged" when one differs or the list is
missing. The list is checked here, file by file, and a difference stops the packaging.

Makes build/package/mac/Zombie Cafe.app and Zombie Cafe (Mac).zip (the zip keeps the program's run permission, which
a plain copy from Windows would lose). It holds the owner's game files: local only, never committed or published.
On the Mac: unzip, then the first time either right-click > Open, or System Settings > Privacy & Security > Open
Anyway (the app is not signed with an Apple developer ID). Saves and log.txt go to
~/Library/Application Support/Zombie Cafe Remaster.
"""
import hashlib, plistlib, shutil, stat, sys, zipfile
from pathlib import Path

from PIL import Image

GAME = Path(__file__).resolve().parents[1]
U = GAME / "original" / "unpacked"
VERSION = "0.1"

PLIST = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Zombie Cafe</string>
  <key>CFBundleDisplayName</key><string>Zombie Cafe</string>
  <key>CFBundleIdentifier</key><string>org.remaster.zombiecafe</string>
  <key>CFBundleExecutable</key><string>ZombieCafe</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>{VERSION}</string>
  <key>CFBundleVersion</key><string>{VERSION}</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>NSHighResolutionCapable</key><true/>
  <key>LSApplicationCategoryType</key><string>public.app-category.games</string>
</dict>
</plist>
"""


def check_seal(c):
    """every file of the app against the list the Mac's codesign made (Contents/_CodeSignature/CodeResources)"""
    want = plistlib.loads((c / "_CodeSignature" / "CodeResources").read_bytes())["files2"]
    skip = {"Info.plist", "PkgInfo", "MacOS/ZombieCafe", "_CodeSignature/CodeResources"}    # sealed in the program itself, or not listed
    have = {p.relative_to(c).as_posix(): p for p in c.rglob("*") if p.is_file()}
    bad = [f"missing: {n}" for n in want if n not in have]
    bad += [f"not in the seal: {n}" for n in have if n not in want and n not in skip]
    for n, w in want.items():
        if n in have and isinstance(w, dict) and "hash2" in w and hashlib.sha256(have[n].read_bytes()).digest() != w["hash2"]: bad.append(f"changed: {n}")
    # Info.plist's and the list's own fingerprints are in the program's signature
    exe = (c / "MacOS" / "ZombieCafe").read_bytes()
    bad += [f"changed: {n}" for n in ("Info.plist", "_CodeSignature/CodeResources") if hashlib.sha256((c / n).read_bytes()).digest() not in exe]
    if bad: sys.exit(f"FAIL: the seal does not fit {len(bad)} file(s): {bad[:5]}\nSeal the app again on the Mac with these files.")
    print(f"OK: the seal fits all {len(want)} files")


def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    prog = Path(sys.argv[1])
    exe = prog / "MacOS" / "ZombieCafe"
    if not exe.exists(): sys.exit(f"FAIL: {exe} missing (download the zc-mac workflow's program first)")
    if exe.read_bytes()[:4] not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe"): sys.exit("FAIL: not a Mac program")
    out = GAME / "build" / "package" / "mac"
    app = out / "Zombie Cafe.app"
    if out.exists(): shutil.rmtree(out, onerror=lambda f, p, e: (Path(p).chmod(stat.S_IWRITE), f(p)))
    c = app / "Contents"
    shutil.copytree(prog / "MacOS", c / "MacOS")
    if (prog / "Frameworks").exists(): shutil.copytree(prog / "Frameworks", c / "Frameworks")
    if (prog / "_CodeSignature").exists(): shutil.copytree(prog / "_CodeSignature", c / "_CodeSignature")
    res = c / "Resources"
    for sub in ("assets", "res/raw", "lib/armeabi"):
        shutil.copytree(U / sub, res / "original" / "unpacked" / sub, copy_function=shutil.copyfile)
    (res / "data").mkdir(parents=True)
    shutil.copyfile(GAME / "data" / "sounds.tsv", res / "data" / "sounds.tsv")
    if (GAME / "data" / "hd").is_dir(): shutil.copytree(GAME / "data" / "hd", res / "data" / "hd")
    if (prog / "icon.icns").exists(): shutil.copyfile(prog / "icon.icns", res / "icon.icns")     # the one that was sealed
    else: Image.open(U / "res" / "drawable" / "game_icon.png").convert("RGBA").resize((512, 512), Image.LANCZOS).save(res / "icon.icns")
    (c / "Info.plist").write_text(PLIST, encoding="utf-8", newline="\r\n")      # the bytes that were sealed: always the same
    (c / "PkgInfo").write_text("APPL????", encoding="ascii")

    if (c / "_CodeSignature").exists(): check_seal(c)
    else: print("WARNING: no seal (_CodeSignature): macOS will call a downloaded copy damaged")

    # the zip: Unix permissions inside (programs 755, the rest 644), so the Mac unzips a runnable app
    z = out / "Zombie Cafe (Mac).zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(app.rglob("*")):
            name = p.relative_to(out).as_posix()
            if p.is_dir():
                zi = zipfile.ZipInfo(name + "/"); zi.external_attr = (0o40755 << 16) | 0x10; zi.create_system = 3
                zf.writestr(zi, b"")
                continue
            zi = zipfile.ZipInfo.from_file(p, name)
            runnable = p.parent.name == "MacOS" or p.suffix == ".dylib"
            zi.external_attr = ((0o100755 if runnable else 0o100644) << 16)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.create_system = 3                       # made on Unix: the permission bits above are read
            with open(p, "rb") as f: zf.writestr(zi, f.read())
    size = sum(p.stat().st_size for p in app.rglob("*") if p.is_file())
    print(f"OK: {app} ({size / 1e6:.1f} MB), {z.name} ({z.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
