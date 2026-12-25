# Decisions

When something was unclear, the option closest to the original was taken.

| Date | Topic | Decision |
|---|---|---|
| 2026-12-21 | Rights | Permission for THIS game recorded in project.toml ([rights]). It does not carry over to any other game. |
| 2026-12-21 | Rights | Capcom permits this remaster of Zombie Cafe; confirmed by the user on 2026-12-20. |
| 2026-12-21 | Platforms | Windows and Android (from the task that started the route B test). |
| 2026-12-21 | Engine / route | `route-b`, as the test of route B. Tentative; the spike's result and recommendation are in ROUTE_B_REPORT.md. The user decides whether it stays. |
| 2026-12-21 | Own copy | The user's own APK, copied (not moved) from their Downloads folder; SHA-256 in project.toml. |
| 2026-12-21 | Spike host stand-ins | Online calls answer "not connected", purchases "nothing bought", the start dialog is answered automatically, saves stay in memory. Spike-only choices, not product decisions. |
| 2026-12-21 | 20-minute cap | Black boxes behind a few sprites in the software renderer (runtime/gles1.py): not chased; the real renderer is a GPU. |
| 2026-12-21 | Route | The user approved route B ("kay, that sounds great. So let's do it."): a C++ host with Dynarmic, the fake Java side, GLES 1 drawing, sound and input; the game's code runs as shipped. First step: time a busy cafe on PC and phone, stop if it can't hold 60 fps. |
| 2026-12-21 | Phone | Galaxy Z Fold 6 (Snapdragon 8 Gen 3) is 64-bit only: Android is the same C++ host on Dynarmic's arm64 backend, not a native loader. |
| 2026-12-21 | Host stand-ins (timing builds) | Same answers as the spike so runs compare frame for frame: clock starts 2013-01-01 and moves 1/60 s a frame, `CCSecondsSince1970` answers a fixed day, `GetDate` 0, random seed 1. Not product decisions: the real clock is a question for the user (speed 2x, timers). |
| 2026-12-21 | Busy cafe for timing | Made with the game's own functions (all tutorial steps marked done, door opened, `spawnCustomer` on a schedule), found by entry probes. 16 customers = a busy popular cafe (the game's own average is 12); 40 and 60 as stress. A test setup only. |
| 2026-12-21 | Host libraries | Dynarmic from the azahar-emu fork (0BSD), cloned with its submodules (covered by the user's yes); Boost replaced by a small shim of the 3 pieces Dynarmic uses (no download); zlib: the MSYS2 build already on this PC for Windows, the NDK's on Android. |

- 2026-12-22, phone runs: inner screen, unfolded throughout (no fold mid-run). The app only asks the screen to stay
  on while it runs; no phone setting is changed. Game files are copied to the app's own folder, never put in the APK.

- 2026-12-22, platforms: the owner asked for "also windows and mac app" for this game. Mac added (project.toml).
  Windows app = the same host as an app with its own window. Mac build needs a Mac to compile on.
  2026-12-22, owner: "silicon mac" -> Apple Silicon (arm64; Dynarmic's arm64 backend, as on the phone).
  2026-12-22, owner ("ok" to the recommendation): unsigned. The first launch needs Open Anyway once in Privacy &
  Security; signing (paid Apple developer account) can be added later without other changes.
- 2026-12-22, open questions answered (relayed from the owner: "Yes, go with those"): original bugs kept for now,
  fix any that annoy later; raids against the 14 built-in cafes kept if they work offline, friends and gifts dropped;
  purchases replaced by cheat switches, off by default. The clock was not asked: still open (RECON.md section 9).
- 2026-12-22, the picture fills the screen: scaled as far as its 3:2 shape allows, centred, black bars; touches map
  back the same way. The GPU draws at the screen's own resolution (the game's viewport calls are mapped), so the
  timing at full size includes the real drawing cost.
- 2026-12-22, sound (owner: "Yes, add them"): miniaudio 0.11.22 and stb_vorbis 1.22 (public domain / MIT-0), fetched
  into runtime/host/third_party/audio. Stand-ins follow CC_Android and SoundManager as read from classes.dex.
  Tests stay silent (miniaudio's null device: sounds play, end and report as on a phone); --sound to hear it.
  Music: the Java's onResume starts music 0 itself (fromNative_startMusic(0) -> "Music/Zombie Theme V1.ogg") and
  calls the native SoundManager.setEnabled(true); the host now does both once the game has called initSound.
- 2026-12-22, input (owner: "Yes, continue"): as SmurfsGLSurfaceView.myTouchEvent does it (read from classes.dex):
  the first finger only; mouseDown(x, y, 0), mouseUp(x, y, 0), moves as mouseMove(float[] {x, y, 0, 0}, 1).
  PC: the left button, moves while it is held. Phone: DOWN, MOVE, UP of the first finger. Window pixels map to
  game pixels through the fitted picture; a press on the black bars does nothing, a drag that leaves the
  picture is held at its edge. Back (phone key) calls HandleBackButton like onBackPressed; when it answers true
  the Java shows a quit dialog, which the host only logs so far. PC Back: Esc and the mouse's back button (default
  chosen without asking, as the owner prefers for such details; right click stays free; rebindable later in the
  PC layer).
- 2026-12-22, saving: CC_Android's own rule, read from classes.dex: a file name containing .smurfmap, .smurfsmap,
  .dat, .jpg, .caf, 2011, 2012, 2013, .mkt or .crmhvr is the app's saved file, any other name comes from the
  APK's assets; fileWrite(name, at, length, bytes) replaces the file. Options (SharedPreferences) are kept in
  options.txt beside the saves. Where: real play (--play) uses the player's folder (Windows %APPDATA%, macOS
  ~/Library/Application Support, Linux ~/.local/share, then "Zombie Cafe Remaster/save"; on the phone the app's
  private files folder); every test run gets its own empty folder under build/host unless --save-dir is given.
  Checked: a kept save makes Play go straight into the cafe; a fresh one shows the chef picker.
- 2026-12-22, clock (owner, "ok" to the recommendation): the real clock, as the original. Real play (--play, or
  --real-clock) reads the computer's clock: CCSecondsSince1970, GetDate and GetDateString as the Java does them
  (classes.dex), and libc time()/gettimeofday(); timers keep running while the game is closed, and changing the
  computer's date moves them, as on a phone. Test runs keep the fixed clock so they repeat exactly. A speed
  switch (off by default) may come with the PC layer.
- 2026-12-22, quit dialog (requested in the game's own art): the phone's quit dialog was a system AlertDialog
  (ZombieCafeAndroid.onBackPressed -> ShowAlertBox(3): "Exit Game", the text of assets/EXIT, Yes / No, not
  cancelable; Yes kills the process). Here it is drawn over the running game with a chalkboard panel and the blank
  green / red buttons of the menu sheet and the 36 pt Thunder font; it takes the touches while open, as the
  AlertDialog did. Defaults, not asked: YES green on the left, NO red on the right; phone Back does nothing while it
  is open (as the original); on a PC Esc answers No. Checked: PC (open, No, Yes; the frame after No is
  pixel-identical to a run without the dialog) and the Android emulator with real key and touch input.
- 2026-12-22, Windows app (defaults, not asked): `tools/package_windows.py` makes `build/package/windows/Zombie Cafe/`
  with ZombieCafe.exe (a windowed program, no console), zlib1.dll and the Visual C++ runtime DLLs it links to (beside it,
  so no Redistributable install is needed), the game's assets / res/raw / lib/armeabi and data/sounds.tsv, and an icon
  made from the game's launcher icon. Run with no options it plays from its own folder: real clock, saves in
  %APPDATA%\Zombie Cafe Remaster\save, its log in %APPDATA%\Zombie Cafe Remaster\log.txt, no test files beside the
  program. The window opens centred on the main monitor at 80% of its usable area in the game's 3:2 shape, takes focus,
  uses vsync and shows the game's icon. The folder holds the owner's game files: local only, never committed or
  published. Not done: an installer, a code signature (Windows SmartScreen may warn on another PC), a Start menu entry.
- 2026-12-22, closing the window: the game is not told (the original's Java never calls the native pause either). The
  cafe is saved by the game's own timer (between frames 2400 and 3000 of a run, about 45 s into play), as on a phone,
  where leaving early also loses the last moments.
- 2026-12-22, Android emulator (SDK emulator, Pixel 9 Pro x86_64, Android 37, GPU "host"): the x86_64 build starts, draws
  the same frames as the PC (2400 of 2400 frames with equal draws and vertices; screenshots within about 1% of pixels),
  takes real touch and Back input, plays its sounds (silent output), saves, shows the quit dialog and quits with Yes,
  and catches up after close / wait / reopen (advanceTime 239000 ms after about 4 minutes). With the software GPU
  ("swiftshader_indirect") two large textures fail (GL error 0x500): an emulator limit, not the host's. Emulator frame
  times are not phone results. The real phone (arm64) check of this version is still to do.
- 2026-12-22, Windows app checked from a copy in an empty folder with its own APPDATA: a scripted run matches the
  reference (2400 of 2400 frames); real mouse clicks (window messages) take it from the title into the cafe; with the
  real clock, close / wait 180 s / reopen gives advanceTime 193000 ms (the wait plus the seconds between the cafe's
  save and the reopen). Not settled: one longer real-click run ended without a cafe save; its log cannot tell whether
  the clicks reached the cafe that time (hunt capped). Not tested: another PC without Visual Studio.
- 2026-12-22, Mac (Apple Silicon): the framework's host (Dynarmic arm64 backend, saved files, stdio, zlib, PNG,
  silent audio) builds and passes its self-test on a GitHub Actions macos-15-arm64 runner (run 51058929663 of the
  private framework repo; 17 PASS, 0 failed). Not tested there: the window and GL test (SKIP: the runner opens no
  window), and the game itself, whose driver and files never go to GitHub. A playable Mac app needs a Mac to build
  zc_main.cpp with the game's files; not done.
- 2026-12-22, real phone (Galaxy Z Fold6, unfolded 2160x1856, over Wi-Fi adb, current arm64 build installed over the old
  one, data kept): picture 2160x1440, full width, black bars above and below (3:2 game on a near-square screen); real
  Back on the title opens the quit dialog (game art, drawn right), a real tap on No closes it; real taps go from the
  title into the cafe; the cafe save is written; close, wait 60 s, reopen: advanceTime 80000 ms (wait plus the
  seconds since the save); no crash, errors 0. Sound: music starts (silent output), but effects found no table:
  data/sounds.tsv was in a folder made by adb's shell user, which the app cannot read (the app's own folders
  work). To fix: let the app make data/ itself, or chmod it when pushing. Not tested on this build: folding, Yes in
  the dialog on the phone, audible sound, frame times and the 40-customer run (battery was low).
- 2026-12-22, real phone speed, full-size picture (2160x1440 on the inner screen, 120 Hz), charging, thermal status 0,
  32-33.5 C, power saving off, one run per line (the old tables were the fastest of 3 runs at 480x320); steady = the
  last 20 s after the cafe filled; frame work = render + buffer swap:
  | Load | Unpaced (as the old tables) median / p99 / max | Old 480x320 | Paced at 60 fps (real play) median / p99 / max, frames over 16.7 ms |
  | 16 | 2.08 / 4.23 / 5.75 ms | 1.5-1.7 / 2.3 / 5.5 | 9.96 / 10.66 / 23.9 ms, 1 (60.0 fps shown) |
  | 40 | 3.84 / 4.25 / 7.74 ms | 2.9-3.1 / 3.9 / 6.0 | 11.36 / 14.45 / 23.8 ms, 2; repeat 11.13 / 14.16 / 38.8 ms, 5 |
  | 60 at the shut door | 5.77 / 5.99 / 7.16 ms | 4.1-4.2 / 4.6 / 5.6 | 12.22 / 13.56 / 14.74 ms, 0 |
  Paced frames take about 5 times the unpaced time in every part (also the host's own handlers, 0.19 -> 0.7-1.0 ms),
  with no swap wait: the phone lowers the CPU clock when the thread sleeps most of each frame. Frames over 8.3 ms
  mean nothing at 60 fps. Cafe entry pause (frame 616): 374-418 ms unpaced, 435-468 ms paced (was 338-375 ms).
  The other screen (folded) not measured on this build.
- 2026-12-22, performance hint (tried on request): `--hint` (with `--hint-ms`, default 16.667) reports each paced
  frame's work to Android's performance hint session (framework `frame_work_hint`). It turns on on this phone. Not
  yet measured: the comparison run was cut short when the owner switched apps (a no-hint repeat gave median 11.2 ms,
  p99 13.9, 4 frames over 16.7 ms, matching the earlier paced runs). So it stays off by default (default, not asked)
  until paced 16 / 40 / 60 runs with and without it, and with an 8.3 ms target, show a gain; the phone's options
  file carries --no-hint until then.
- 2026-12-22, real phone, cover screen (folded, 60 Hz, the game turns sideways: window 2376x968, picture 1452x968,
  bars at the sides): real Back opens the quit dialog and No closes it, real taps go into the cafe, the cafe saves,
  close / 30 s / reopen gives advanceTime 50000 ms; no crash. Speed, paced at 60 fps (one run each, charging,
  thermal 0, 28-29 C): 16 customers 9.80 / 10.50 / 20.5 ms (median / p99 / max), 1 frame over 16.7 ms; 40: 11.98 /
  13.34 / 20.8 ms, 2; 60 at the shut door: 12.24 / 13.60 / 14.8 ms, 0. Unpaced 40: 2.94 / 3.27 / 5.75 ms (the smaller
  picture costs less than the inner screen's 3.84 ms). Cafe entry pause 321-398 ms. Not tested: folding or unfolding
  while the game runs (the earlier "window lost" was a LinkedIn link opening, at 15:33:09, not a fold).
- 2026-12-22, Mac app (owner: "I need the Mac app", and yes to sending the driver code): the game's driver code only
  (zc_main.cpp, zc_quit.h, CMakeLists.txt; no game files) is on branch zc-mac of the private framework repo, whose
  workflow builds it on GitHub's Apple Silicon runner, puts GLFW inside, signs ad hoc, checks it starts, and keeps
  only the program for 3 days. `tools/package_mac.py` adds the game files here: build/package/mac/Zombie Cafe.app
  and Zombie Cafe (Mac).zip (local only). Inside the app the program finds its files in Contents/Resources; saves
  and log.txt go to ~/Library/Application Support/Zombie Cafe Remaster. Defaults, not asked: minimum macOS 12,
  window 80% of the main screen, Esc / mouse back button = Back, sound on. Checked on GitHub's Mac: arm64, no library
  outside the app, starts and reaches its window (the runner has no OpenGL, so no picture there). Not tested: the
  game on a real Mac (picture, input, sound, saving). Not signed with an Apple developer ID: the first opening needs
  System Settings > Privacy & Security > Open Anyway (or `xattr -cr` on the app).
- 2026-12-22, fixed: the app started with no options (Windows ZombieCafe.exe, the Mac app) had silent sound, the test
  default; a launch with no options now also turns sound on. Not heard (tests stay silent).
- 2026-12-22, the game on GitHub's Mac (owner: "test it on the GitHub Mac", then "Yes, encrypted" to sending the game
  files): the game files went up once as one AES-256 archive (key in a repo secret) on a temporary branch of the private
  framework repo; the zc-mac-game workflow built the Mac program on macos-15 (Apple Silicon), ran it headless on Apple's
  software renderer (RB_HEADLESS=1) and sent the results back encrypted. Afterwards the branch, the secret and the
  results were deleted (the run's log stays; it holds no game data). Results (evidence B, against the Windows build):
  2400 frames of the scripted menu-to-cafe run with identical game output per frame (draw calls, vertices, Android
  calls, code compiled); the four screenshots differ by at most 2 colour levels, plus one 15-pixel column at a tile
  seam (software renderer rounding); quit dialog Back/No/Back/Yes identical to the PC (485 frames); the cafe saved
  (playerCafe.caf, globalData.dat); real clock: closed, 60 s wait, reopened, advanceTime 73000. Not covered there:
  the real window, Retina scaling, mouse and keys, sound output (no sound device), speed on real Mac hardware.
- 2026-12-22, phone sound effects: the phone runs logged "0 effects in the table". Cause: data/ was made over adb, so on
  the Fold6 it is closed to the app (the same happened to original/ on the first install, and opening its permissions
  fixed it). Fix: the driver also looks for sounds.tsv beside args.txt, phone_run.py pushes it there, and a missing
  table is now said in the log. Checked: PC with no data/ folder, 202 effects. The Android emulator reads a closed
  folder anyway, so it does not reproduce the fault. NOT yet installed or checked on the phone (Wi-Fi debugging off).
- 2026-12-22, Mac app: minimum macOS is 15, not 12 as written before: the program and GLFW were built on macos-15
  without a lower target. Info.plist corrected.
- 2026-12-22, the sound effect list is built into the program (owner: "ok"): host/CMakeLists.txt puts data/sounds.tsv in
  at build time when it is there (the list itself is still never committed), so the phone needs no file for it. A
  readable file still wins. Builds hold a list from the game: for the owner's use only. Checked on the Android emulator with both list
  files deleted: "sound list: built in", 202 effects, 2400/2400 frames as on the PC, 0 errors, silent. To install by hand:
  build/package/android/Zombie Cafe (Android).apk. Not yet installed or heard on the phone.
- 2026-12-23, PC layer, first part (defaults, not asked): PC Options page (F1, or the button in the quit dialog) in the
  game's own chalkboard, tick boxes and font: full screen (F11, Alt+Enter; borderless, on the monitor the window is on) and
  mute (M). Kept in pc_options.txt beside the saves; first start windowed with sound. Volumes stay in the game's own
  Options screen, which has them. The Windows program now uses real pixels on scaled screens (125%, 150%), where Windows
  used to stretch the picture. The mouse wheel is read (Help pages only so far). Not there yet: rebindable keys, wheel and
  right-button use in the cafe, keyboard use of the game's own buttons, speed switch, save slots, smooth motion above 60.
- 2026-12-23, Help and About: on a phone they are web pages from the APK in a WebView over the blackboard (LaunchURL,
  ShowWebView, HideWebView; classes.dex). The host showed an empty board; now it lays out the same files in the game's font
  and the pages' colours a little lighter (host/zc_page.h). Differences: not Arial, the three site badges (Facebook,
  Twitter, YouTube) left out, links to web sites do nothing. "Get More Games" opened a web page: does nothing.
- 2026-12-23, checked: `python checks/run.py quick zombie-cafe` (tools/check_pc_layer.py) MATCH; real key and mouse
  messages sent to the window work; 1500 frames with taps identical to the build before (draws, vertices, calls, sounds).
  Android emulator: Help, link jump and About as on the PC, 0 errors. The Mac code is written but NOT compiled (it needs GitHub's Mac, so a push).
- 2026-12-23, Mac app rebuilt with PC options, Help pages and keys (owner: "Yes, push it"): branch zc-mac d7c27ce, built on
  GitHub's Mac (arm64), starts and stops cleanly without the game files, packaged here by tools/package_mac.py. Not seen on
  a Mac: the new pages, full screen, mute and the keys (F11 and F1 may need Fn, and F11 is also macOS's Show Desktop key).
- 2026-12-23, PC layer, second part (defaults, not asked). Keys, all changeable on a Controls page (a key or a mouse
  button, one action each): 1 shop, 2 orders, 3 map, 4 cookbook, 5 zombies, 6 fridge, 7 storage; arrows move the cafe; wheel
  zooms at the pointer; right click Back; Tab speed; F11 full screen; M mute; F1 PC options. Esc is always Back. The cafe
  keys call the game's own button handler with its own checks. Zoom is the iPhone version's, with the game's limits
  (0.40 to 1.40; the Android version never sent a second finger).
- 2026-12-23, speed 1x, 2x, 4x: more of the game's own frames per shown frame. Cooking follows the clock, so it stays real time.
- 2026-12-23, save slots 1 to 3: slot 1 is the old save folder, then save_2 and save_3. Changing it saves and restarts the
  game in the same window. Closing the window, Yes in the quit dialog and a slot change now save the cafe first (the
  game's own prepareForSave and save); before, up to about 45 s of play could be lost.
- 2026-12-23, toxin shop: "Free toxin" in PC Options, off by default, gives what the button sells; off, a line says nothing
  is sold here. Without this a price button left the game dark, waiting for a payment for ever.
- 2026-12-23, fixed: black lines one pixel wide on the map (clip areas rounded so that neighbours did not touch); a window
  a few pixels too small on scaled screens.
- 2026-12-23, checked: tools/check_pc_layer.py MATCH (now makes its own cafe and tries every new switch); 1500 frames equal to
  the build before with the options off; Android emulator 900 frames equal to the PC; real key, wheel, right-click and close
  messages work. Windows and Android packages rebuilt. The Mac app is still the build before this (needs a push).
- Kept as the original: Back with the orders board open goes to the main menu, not back to the cafe.
- 2026-12-23, Mac app rebuilt with the PC layer's second part (owner: "Yes, push it"): framework main 5eb55ad, branch zc-mac
  4723c51, built on GitHub's Mac (arm64), starts and stops cleanly without the game files, packaged here by
  tools/package_mac.py. Not seen on a Mac: opening it, the new keys and mouse buttons, zoom, speed, save slots, sound.
- 2026-12-23, raids and lists (defaults, not asked): wheel zoom and arrows also work in raids (the raid's own zoom limits); the
  wheel or arrows scroll the shop strip, cookbook, map and the options' lists by the same drag a finger makes.
- 2026-12-23, HD art (defaults, not asked): every picture the game loads (28: 8 sheets of 4-bit pictures, 13 PNG, 7 of lettering)
  has an HD version, made on this PC with Real-ESRGAN through the framework's hd tools; nothing was sent anywhere. 2x for the
  sheets (4096 wide), 4x for small pictures and lettering. On by default on the PC, F2 or PC Options changes it at once; only
  pictures change, never the game (same frames). Not on Android: the memory and package size are not worth it at phone size.
  To make it: tools/hd_sources.py, `python -m hd run --game zombie-cafe`, runtime/host/hd_pack.py build/hd/sources.json
  assets_hd data/hd. hd_overrides/ holds the rules and LOG.md the review.
- 2026-12-23, dead online buttons (defaults, not asked): Share, Invite Friends and other Facebook buttons, and links to web sites, now say
  they are not part of this version; before, they did nothing without a word. Random Cafe on the map (a cafe from the old
  server) stays a black tile that does not open. Ads, analytics and the widget do nothing, as nothing is lost.
- 2026-12-23, typing the cafe's name: the original's setVanityString is empty and nothing calls its keyboard, so players
  never had it; nothing to restore.
- Kept as the original: in the empty meat locker "Add 5 hooks" lies partly over BACK.
- 2026-12-23, checked: pc-layer MATCH three times running (now also a raid, the wheel in lists, HD art); 1500 frames equal to the build before,
  with HD on and off; Android emulator 900 frames equal to the PC; the Windows package starts, plays and closes like a player's.
  HD costs about 0.5 GB more memory and 2 to 4 s of loading in all. Windows and Android packages rebuilt. NOT done: the Mac app
  is the build before this (needs a push, and then its HD files); nothing on the phone; a raid won; sound by ear.
- 2026-12-23, art checks: hd check passes 26 of 28; the two smallest letterings are flagged and kept (hd_overrides/LOG.md).
- 2026-12-23, test windows are tool windows now: PowerToys FancyZones on this PC moved and resized them, which failed checks.
- 2026-12-23, Mac app rebuilt with HD art, raids and lists, and the dead-button messages (owner: "Yes, push it"): framework main
  a9252d7, branch zc-mac d8c8502, built on GitHub's Mac (arm64), packaged here with the 28 HD files (197 MB zip, undamaged).
  GitHub's Mac has no graphics card, so the program was not seen opening a window there; the HD part has never run on a Mac.

## Bots, the tick-off list and the sound check (2026-12-24)

- `tools/explore.py` finds what the port shows and plays: `crawl` (every button of every screen), `cafe` (infect, cook, shop,
  let hours pass), `raid` (map, attack, reward), `forced` (what chance did not reach, by the game's own functions). `fill`
  writes the checklist. Results and the way to each: `build/bots/found.json`. `tools/zcbot.py` reads the game's memory.
- Default, not asked: three grades of proof. "In play"; "in play from a cafe the bots had helped" (a bot filled up zombies'
  energy, or the run began from a save another bot left); "by calling the game's own function" (it loads, draws or sounds;
  that its moment comes in play is not shown).
- Checked: all 60 animations drawn, 202 of 204 sound files played (the other two are not in the game's sound table).
  Raids end with the reward screen; a zombie hangs in the meat locker; the backup screen opens.
- Found: the game keeps only two of a character's four directions and mirrors them, so counting by file name alone missed half.
- Found: "Online Frequent Fryer" (a reward for coming back each day) draws and works, but the old server had to start it.
- `tools/check_sound.py` (checks "sound-raid", quick, and "sound-table", full): a raid and the whole sound table, recorded twice, must be equal files and match
  the mix built from the original sounds. It says nothing about whether a sound fits its moment: that needs ears.
- Not reached: the marketing intro, seven dialogs, two tasks (guard, steal food), entry by entry proof of the nine data tables.

## The Mac app opened and played on GitHub's Mac (2026-12-24)

- Owner: asked for it to be opened and tested there; on encryption "I don't care about encrypted or not". The game files went up
  AES-256 encrypted on a temporary branch of the private repo; branches, key and results were deleted afterwards.
- Seen (evidence B, macos-15, Apple Silicon, no graphics card): the app opened from its package in a real window with HD art; real
  clicks and keys; F1 options, F2, map, Esc, the quit dialog, full screen and back; closed by the red button; opened again with
  the same cafe, 72000 s of time passed on; no crash report. 1500 scripted frames: the same draw calls, vertices and Android
  calls as on Windows, pictures at most 2 colour levels apart, but for 15 pixels in one of three.
- Fixed: the app's seal was broken (game files added after signing). It is now sealed on the Mac with the game files, and
  tools/package_mac.py checks every file against the seal. build/mac_sealed holds the sealed program for repackaging.
  A copy marked as downloaded now gets "Apple could not verify", which System Settings > Privacy & Security > Open Anyway passes.
- Fixed: full screen on a Mac is Ctrl+Cmd+F (default, not asked); F11 is macOS's Show Desktop. The PC options box works too.
- Not a fault: leaving during the tutorial starts the game over; Windows does the same, by the game's own code.
- Not covered: shop and cookbook on the Mac (Back on the map led to the menu, so the script was no longer in the cafe), sound
  heard by a person, Retina, speed and drawing with a real graphics card, the Open Anyway click itself.
- tools/mac_test/ keeps the script and the workflow for the next time (the files must go up again: ask first).

- 2026-12-24, the bots' engine, packagers, phone run and Mac test script moved to the framework (runtime/host); tools/ keeps only what is Zombie
  Cafe's own. Packages compared before and after: 804 of 805 files the same; README.txt had doubled line ends, now right.
- 2026-12-24, the Android app carries the game files (tools/package_android.py; default, not asked). Before, a tap on the icon
  started a silent test run, and files copied in over adb could not be read by the app on Android 17 (folders of the shell user).
  Checked on the emulator with the phone's own arm64 file: 900 of 900 frames as on the PC; touch, saving, closing and
  reopening. A tutorial left unfinished starts over, on the PC too: the original's own behaviour.
- 2026-12-24, a private release with the Windows, Mac and Android packages, game files included, in the private repository:
  the user's yes in chat, for that upload.
- 2026-12-25, an iPhone app: the user's yes in chat. iPhones forbid the JIT, so the framework's interpreter runs the game's code there
  (same picture on every frame compared, 3000 of 3000 in a full cafe; the library's own software floating point goes to the phone's
  chip, with the same bits). Defaults, not asked: landscape only; original art, as on Android; a small arrow in the black bar on the left
  is the Back key iPhones lack; Yes in the quit dialog ends the app; the cafe is saved and the sound stops when the app leaves the
  screen; the sound follows the phone's silent switch; iOS 15 or newer. The .ipa is not signed: the installing tool does that.
  Checked in Apple's simulator (iPhone 16, iOS 26.2) on GitHub's Mac: 1150 of 1150 frames as on the PC; touch, Back, leaving (the cafe
  is saved then), returning, closing and reopening. Not checked: a real iPhone, its speed, sound by ear.
- 2026-12-25, the iPhone app joins the v0.1 release, game files included: the user's yes in chat, for that upload. The repository and
  the release are public by then, on the user's word.
- 2026-12-25, HD art on the iPhone: the user's yes in chat (the first iPhone file had the original art). A cafe needs up to about 700 MB for
  it, so before each picture the app asks iOS how much it may still take and keeps the original when less than 350 MB would be left; a
  memory warning from iOS brings the original art back for the rest of that run. Defaults, not asked.
  Checked in Apple's simulator: 1150 of 1150 frames as on the PC, up to 622 MB of HD, a memory warning brings the original art back.
  Not checked: a real iPhone's memory and speed.
- 2026-12-25, HD art on Android too: the user's request in chat. The same rule as on the iPhone, with the memory Android reports as free
  (less 400 MB for the system). Android now also saves the cafe and stops the sound when the app leaves the screen (not asked; the
  iPhone version does it). Checked on the emulator with the phones' own arm64 file: updating over the old app keeps the save, 1150 of
  1150 frames as on the PC with HD and with a 600 MB limit, touch, leaving and returning. Not checked: a real phone.
