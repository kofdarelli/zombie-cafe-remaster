# Zombie Cafe: recon (playbook 01)

Source: the user's own APK `zombie-cafe-zombiecafeandroid-1-1-2-0a.apk` (version 1.1.2), SHA-256 in `project.toml`.
Permission: Capcom, recorded in `project.toml`. Route chosen at setup: `route-b` (the test of route B; tentative).
Everything below was read from `original/` only. Evidence levels as in AGENTS.md rule 6: A seen running, B ran the
original's code, C read only. Most facts here are **B**: the original library was run off-device by the route B spike
(`tools/route_b_spike.py`, report in `ROUTE_B_REPORT.md`).

## 1. Package inventory

393 files, 29.1 MB.

| Group | Where | Count / size |
|---|---|---|
| Native code | `lib/armeabi/libZombieCafeAndroid.so` | 1 library, 1.95 MB, **armeabi only** (ARMv5TE, Thumb-1, soft-float, no VFP) |
| Java code | `classes.dex` | 492 KB: activity, GL view, renderer, `CC_Android` bridge, sound manager, URL/network tasks, Facebook, billing |
| Game data | `assets/data/*.bin.mid` | 15 binary tables, 1.1 MB, plus `strings_google` / `strings_amazon` text |
| Animations | `assets/data/animation/*.bin.mid` | 60 files (walk/attack/carry... in NW and SW facings) |
| Pictures | `assets/images` | 55 files, 21 MB: PNG sheets plus `.cct.mid` and `*Offsets.bin.mid` sprite maps |
| Fonts | `assets/fonts` | bitmap fonts thunder 12-36 pt (`.fnt.mid` + PNG), `ALoveofThunder.ttf.mid` |
| Sound | `res/raw/*.ogg` | 204 effects (55 kinds, numbered variants) |
| Music | `assets/Music` | 1 OGG (`Zombie Theme V1.ogg`) |
| Text, legal | `assets/EULA`, `about.html`, `help_*.html` | EULA, about, help pages |
| Third party | `com/paypal`, `org/apache` | PayPal library resources, Apache HTTP |

The `.mid` suffix is not MIDI: Android's packager stores `.mid` files uncompressed, a common trick so native code can
read assets without unzipping. Here the files are actually read through Java (`fromNative_fileRead`).

## 2. Engine and libraries

- **Engine:** Capcom's own small C++ framework (`CapcomApp`, `CapcomGraphics`, `CCGFX`, `CCBatchRenderer`,
  `ResourceManager`, `CCSound`, `CCServer`, `CCFacebook`...), a port of an iPhone game (iphone3/iphone4 picture sets,
  `CCGameCenter`, "WSTRINGS ARE NOT FULLY SUPPORTED BY ANDROID"). Not Cocos2d.
- **Linked into the library:** libpng (decodes every PNG itself) and a C++ runtime. **Imported from the system:**
  libc, libm, zlib (`inflate*`, `deflate*`, `crc32`), GLES 1.x and GLES 2.0 (the game draws with **GLES 1** fixed
  function only in every frame seen), `__android_log_print`. **154 imports in all**; no pthread, no OpenSL, no
  AAssetManager, no EGL: threads, sound, files and the GL context are all on the Java side.
- **Java bridge:** one class `com/capcom/zombiecafeandroid/CC_Android` with about 75 static `fromNative_*` methods
  (files, PNG decode, prefs, dates, sound, dialogs, web view, network, purchases, Facebook, ads, analytics), found by
  `initMethodCalls` through `GetStaticMethodID`. Native entry points called by Java: `CapcomRenderer.CreateGame`,
  `SmurfsRenderer.resize`, `CapcomRenderer.render` (tick + paint), `mouseDown/Move/Up`, `HandleBackButton`, `pause`,
  `DialogCallBack`, network callbacks, `reloadTextures`.

## 3. Where the rules live

**Symbols: 6,111 named dynamic exports** (C++ mangled), stripped `.symtab`. Roughly 1,190 are C (libpng, runtime),
663 `Strings::` and 603 `Constants::` accessors, and about 3,600 game methods over some 300 classes.

| Area | Lives in | Notes |
|---|---|---|
| Cafe simulation (customers, zombies, tasks, cooking, serving, eating, guarding, stealing) | code | `GameStateCafe` (137), `Cafe`, `CharacterInstance`, 17 `*Task` classes, `CFPathFinder` |
| Recipes, food, cookbooks | data + code | `foodData`, `cookbookData`, `RecipeBook` |
| Furniture, decor, storage | data + code | `furnitureData`, `Furniture`, `Storage`, `Store` |
| Characters (customers, zombies, chef) | data + code | `characterData`, `characterArt*`, `ToonAnimation` |
| Raids, enemy cafes, map | data + code | `enemyCafeData`, `enemyItems`, `enemyLayouts`, `GameStateRaid`, `GameStateMap` |
| Objectives, tutorial, level-ups | code (+ constants) | `ObjectiveSystem`, `TutorialSystem`, `constants.bin` |
| Every menu and dialog | code | 15 `GameState*` screens, 20 `*Dialog` classes |
| Text | data | `strings_google.bin.mid` (661 lines) |
| Save game | code | `CapcomFile`, `SaveDataInputStream`, written through `fromNative_fileWrite` |

For route A nearly all behaviour would have to be rewritten from code. For route B it is the original's own code.

## 4. Data formats

Not decoded yet (route B reads them with the original's own readers, so no converter is needed to run the game; HD
art needs the sprite maps later). First look at the headers (evidence C, counts to be confirmed by the game itself):

| File | Size | Header reading |
|---|---|---|
| `furnitureData` | 56,791 | count 484 (32-bit big-endian), about 117 bytes per item |
| `characterData` | 43,079 | count 216 (16-bit little-endian), names follow ("Man", ...) |
| `foodData` | 7,884 | count 216 (16-bit LE), names follow ("Mystery Meat", ...) |
| `cookbookData` | 1,164 | count 10 ("Your Favorites", ...) |
| `animationData` | 989 | count 60 (= the 60 animation files) |
| `characterArt`, `characterArt2` | 1,927 / 2,216 | count 27 each (part sets: "boxer-human", "eastRapper1-h"...) |
| `enemyCafeData` / `enemyItems` / `enemyItemData` / `enemyLayouts` | 775 / 1,866 / 321 / 2,847 | 14 enemy cafes, 14 item sets, 20 items, 190 layout entries |
| `constants` | 9,789 | 32-bit big-endian values (1000, 10000, 3000...) |
| `strings_*` | 18,785 / 19,447 | text, one string per line (661 lines) |
| `*Offsets.bin.mid`, `*.cct.mid`, `*ImageMap.bin.mid` | small | sprite rectangles and part maps per PNG sheet |

The game's `tools/check_data.py` does not exist yet (needed for route A or for HD; not for the route B spike).

## 5. Feature checklist

`PARITY_CHECKLIST.md`, generated from the data headers, the symbol table and the asset folders.
Counts printed there and here: screens 15, dialogs 20, task kinds 17, sound kinds 55 (204 files), music 1, picture sheets 22, recipes 216,
furniture 484, characters 216, enemy cafes 14, animations 60, strings 661.

## 6. Online parts

| Part | Evidence | Notes |
|---|---|---|
| Friends' cafes, gifts, invites, referral codes | `CCServer` (67 methods), `GameStateFriends`, `GameStateFriendCafe`, `GiftManager`, `InviteDialog`, `ReferralCodeDialog`, network callbacks | needs Capcom's server: dead; needs a replacement decision (playbook 08) |
| Raids | `GameStateRaid`, `GameStateMap`, `enemyCafeData` (14 built-in enemy cafes) | may work offline against the built-in cafes; to check |
| Facebook | `CCFacebook`, `CapcomFacebook_*`, `fromNative_Facebook2`, `FacebookNagDialog` | drop |
| Purchases (toxin, cash) | `BuyToxinDialog`, `PurchaseAndroidToxin`, `fromNative_BuyStuff`, PayPal, Google/Amazon billing | replace (cheat switch, as Anthill) or drop: user decides |
| Ads, cross-promotion, analytics | Chartboost, Fiksu, "Get More Games", beeline, `CRAMHoover` | drop |
| Notifications, widget | `StartNotifications`, `fromNative_SendNotification`, `UpdateWidget` | local reminders could stay; user decides |
| Web views, URLs | `fromNative_ShowWebView`, `LaunchURL` | help pages are local HTML; external links drop |
| Real-time timers | `CCSecondsSince1970`, `GetDate`, cooking and energy timers | work offline; the clock is the host's |

No secrets were copied from any file.

## 7. Oracle feasibility

**Done, and beyond:** the whole game runs under the framework's Runner (Unicorn) with the oracle's hooks, a new zlib hook
set (`oracle/hooks/zlib.py`) and a fake Java VM (`runtime/jni.py`). Boot, data loading, main menu, chef choice, the cafe
and the tutorial run with no unhandled import and no error. Deterministic: two runs of 640 frames with the same taps gave the
same screenshot (same SHA-256) and the same draw, vertex and import counts on every frame. An oracle adapter for
route A would reuse this unchanged.

## 8. Route

Recommendation: **route B** for this game, with a compiled host (details, numbers and costs in `ROUTE_B_REPORT.md`).
The user decides; `project.toml` already says `route-b`.

## 9. Decisions (answered by the owner, 2026-12-22, unless marked open)

1. Route: B with a compiled host, Dynarmic on every machine (approved 2026-12-21; the phone is 64-bit only, so the
   translator runs there too).
2. Original bugs: kept for now; any that annoy get fixed later, each as a patch with a switch. Owner: "Yes, go with those".
3. Online features: raids against the 14 built-in enemy cafes kept if they work offline; friends and gifts dropped.
4. Purchases: replaced by cheat switches, off by default.
5. Languages: the APK has English only (nothing to decide).
6. OPEN: the clock. The game's timers (cooking, spoiling) are expected to read the real clock, also across closing
   the game (not yet confirmed in the code).
   Recommended: keep the real clock as the original does (a run is "played" as on a phone), with the time saved in the
   save file; a speed switch (off by default) can come with the PC layer. Not yet put to the owner.
7. Platforms: Windows, Android and Mac (Mac asked 2026-12-22; open: which Mac, and signed or not).
