"""Put the Mac app together: the program built on GitHub's Apple Silicon runner plus the game's own files, here.

    python tools/package_mac.py <folder with MacOS/ZombieCafe and Frameworks/>   (the zc-mac workflow's download)

Makes build/package/mac/Zombie Cafe.app and Zombie Cafe (Mac).zip (the zip keeps the program's run permission, which
a plain copy from Windows would lose). It holds the owner's game files: local only, never committed or published.
On the Mac: unzip, then the first time either right-click > Open, or System Settings > Privacy & Security > Open
Anyway (the app is not signed with an Apple developer ID). Saves and log.txt go to
~/Library/Application Support/Zombie Cafe Remaster.
"""
import io, shutil, stat, sys, zipfile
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
    res = c / "Resources"
    for sub in ("assets", "res/raw", "lib/armeabi"):
        shutil.copytree(U / sub, res / "original" / "unpacked" / sub, copy_function=shutil.copyfile)
    (res / "data").mkdir(parents=True)
    shutil.copyfile(GAME / "data" / "sounds.tsv", res / "data" / "sounds.tsv")
    if (GAME / "data" / "hd").is_dir(): shutil.copytree(GAME / "data" / "hd", res / "data" / "hd")
    Image.open(U / "res" / "drawable" / "game_icon.png").convert("RGBA").resize((512, 512), Image.LANCZOS).save(
        res / "icon.icns")
    (c / "Info.plist").write_text(PLIST, encoding="utf-8")
    (c / "PkgInfo").write_text("APPL????", encoding="ascii")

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
