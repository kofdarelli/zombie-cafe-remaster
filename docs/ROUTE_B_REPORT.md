# Zombie Cafe: route B feasibility report

Date: 2026-12-21. The test of route B (`docs/routes.md`): run the original game's own native code off-device and
replace only what the player sees, hears and touches. Time-boxed spike; one session.

## Verdict

**Route B works for Zombie Cafe, and is the recommended route for this game**, on one condition that is now the main
risk: the shipping host must be compiled (C++), with a real ARM JIT on PC and the native-loader method on phones. The Python
spike already runs the original from boot through the main menu, the chef choice and into the cafe tutorial, with no
unhandled import and no error, deterministically. Its speed is not good enough to ship, and it was never meant to be;
the numbers below show the game's own work is small enough that a compiled host has a wide margin.

## What was built (all reused or generic, except the driver)

| Piece | Where | Lines | Notes |
|---|---|---|---|
| ELF loader, relocations, import trampolines, nested calls | `oracle/runner.py` | reused | unchanged |
| libc, libm, files, clock, random hooks | `oracle/hooks/` | reused | unchanged |
| zlib hook set (inflate/deflate/crc32) | `oracle/hooks/zlib.py` | 102 | new, generic; in the oracle self-test |
| Fake Java VM (JavaVM + JNIEnv tables, static calls, strings, arrays) | `runtime/jni.py` | 285 | new, generic; `runtime/selftest.py` |
| GLES 1 fixed-function software renderer (screenshots, draw counts) | `runtime/gles1.py` | 238 | new, generic; reference for a real renderer |
| Zombie Cafe driver: Java stand-ins, entry points, taps, timings | `games/zombie-cafe/tools/route_b_spike.py` | 233 | game repo only |

## What works (milestones of `runtime/README.md`)

| Milestone | Result | Evidence |
|---|---|---|
| M1 library loads, init runs | **yes**: 56 static constructors, `JNI_OnLoad`, `initMethodCalls` ("Succeeded") | B |
| M2 main loop ticks | **yes**: `CreateGame` → `render(16 ms)` every frame; 2,400 frames, no error, no unhandled import | B |
| M3 main menu on screen | **yes, in software**: Beeline splash, loading bar, main menu, chef choice, cafe, tutorial (screenshots in `build/route_b/`) | B |
| M4 a game day with a mouse | **not yet**: taps reach the game (PLAY, choose chef, select, tutorial OK), but a full day was not played | - |
| Repeatable | **yes**: two 640-frame runs, same screenshot SHA-256, same draw/vertex/import counts on every frame | B |

Not checked: sound actually playing (calls are logged: `initSound`, `loadEffect`, `startEffect`), save and reload
across runs (the game wrote its save through `fileWrite`; it was kept in memory), Options, Back button, raids offline,
a busy cafe. One rendering detail: a few sprites draw with black boxes where they should be transparent in the software
renderer (likely a GL state the throwaway renderer ignores); left under the 20-minute rule, it is not a route B question.

## Measured speed (this PC: Intel Core i5-12400, Unicorn 2.1.4 through Python)

"Guest" is the frame's wall time minus the time inside Python handlers: the translated ARM code plus Unicorn's own
overhead. Instructions were counted on sampled frames with a block hook (Thumb-1, about 2.1 bytes per instruction).

| Stretch | Guest ms (median / p95) | Host ms (median) | Wall ms (median / p95) | Host calls / frame | Draws | Guest instructions / frame |
|---|---|---|---|---|---|---|
| Main menu (frames 250-400) | 1.2 / 1.7 | 1.4 | 2.7 / 3.6 | 212 | 12 | 0.09 M |
| Cafe, tutorial start (700-1000) | 11.7 / 14.8 | 11.1 | 22.6 / 29.5 | 1,144 | 50 | 1.21 M |
| Cafe, tutorial walking (1000-2400) | 7.7 / 10.1 | 6.3 | 13.9 / 19.0 | 910 | 45-50 | 0.74-0.89 M |
| Loading frames | - | - | 0.4-2.1 s | - | - | libpng decoding big sheets in the guest |

- **Unicorn's speed**: about **100 M guest instructions/s** in play (1.2 M instructions in 11.7 ms), against **175 M/s**
  on a tight synthetic loop. Its range-limited import hook costs nothing measurable; the loss is short blocks
  (about 7.6 instructions per block) and about 1,000 exits to Python per frame.
- **The game's own work is small**: under 1.3 M ARM instructions per cafe frame, 0.09 M in menus. That is about 1-2 ms
  on a 1 GHz ARM core of the game's era, which is why it ran on 2010 phones.
- **What a frame asks of the host**: about 910 calls, mostly GL state for about 45 sprites (enable/disable client
  state, bind, pointers, draw, scissor, translate, get matrix), 65 malloc/free pairs, a few string and memory calls,
  about 15 JNI calls. Cheap in a compiled host (tens of nanoseconds each), expensive in Python (6-11 ms here).

### Estimates (not measured; each says what it rests on)

| Target | Method | Frame estimate for 1.2 M instructions | 60 fps? |
|---|---|---|---|
| PC, this spike | Unicorn + Python host | 14-23 ms wall | **no** in the cafe |
| PC, compiled host + Unicorn | Unicorn from C, no Python | about 7-12 ms (the guest share above) | tight; a busy cafe likely fails |
| PC, compiled host + Dynarmic | JIT made for ARMv6K/v7 (3DS emulators) | about 1-3 ms, assuming several times Unicorn's speed (to be measured) | yes, with margin for a cafe several times busier |
| Android phone with 32-bit support | native loader (so-loader method: the `.so` runs directly on the CPU) | about 1-2 ms, the original's own speed | yes |
| Android phone, 64-bit only | Dynarmic's arm64 backend | about 2-6 ms, assumption | probably; must be measured |
| Android phone | Unicorn | 20-40 ms (phone cores slower than this PC) | **no** |

**Busiest moment: not reached.** The cafe in the tutorial has one chef and no customers. Lesson 14 says speed is decided
at the busiest moment on the slowest device; a full cafe (many customers, zombies, path finding) was not played. This is
the first check of the compiled host: a save with a full cafe, timed per 10 s chunk on PC and on the phone.

## The compiled host (2026-12-21, after the user chose route B)

The C++ host (`runtime/host/` in the framework, driver in `host/zc_main.cpp`) runs the library through Dynarmic on
this PC's x86-64 CPU and draws on its GPU. Build: `python runtime/host/build.py games/zombie-cafe/host
games/zombie-cafe/build/host-win`; run: `build/host-win/zc_host.exe . --frames N [--taps ...] [--shots ...]`.

| Check | Result (evidence B) |
|---|---|
| Dynarmic A32 on this library | ran everything from boot through the cafe: no interpreter fallback, no CPU exception, no unhandled import, no missing Java method |
| Same as the spike | draws and vertices identical on all 400 boot frames and all 2,400 frames of the cafe script |
| Pictures | match the spike's within filtering, except two spike bugs now visible: its painter ignored `GL_REPLACE` (chef's shirt yellow, white on the GPU, as the texture says) and drew the boot splash half black |
| Repeatable | two runs: identical draws, vertices and import calls on 6,000 of 6,000 frames |

Per 10 s chunk of game time (600 frames), each frame's fastest of 3-4 identical runs (the PC was about 40% busy with
other programs), render plus buffer swap, vsync off:

| Load | Median | p99 | Max | Frames over 16.7 ms |
|---|---|---|---|---|
| calm cafe (45 sprites) | 1.1-1.3 ms | under 2.5 ms | 12 ms | 0 |
| busy: 16 customers (game's own popular-cafe average: 12) | 3.5-3.8 ms | 4.5-5.2 ms | 7.2 ms | 0 |
| stress: 40 customers | 7.0-7.7 ms | 8.2-9.4 ms | 11.6 ms | 0 |
| pile-up: 60 customers at a closed door | 9.7-10.5 ms | 11.2-12.9 ms | 14.7 ms | 0 |

Host handlers (libc, GL, JNI) take 0.2-0.4 ms of a busy frame; the rest is the game's own code, about 0.17 ms per
customer per frame. Boot to the first frame: 0.43 s. Screen changes stall once each (270-550 ms, twice in a boot) while the
game decodes its pictures and Dynarmic compiles new code; not split yet. Verdict for the PC: **holds 60 fps with room to
spare at every load tried.** The phone is next (same host, Dynarmic's arm64 backend).

## The import boundary (criterion 3: counted)

| Boundary | Count | Guessable from names? |
|---|---|---|
| libc / libm / C runtime | 73 imports | yes, all standard |
| zlib | 9 imports | yes |
| GLES 1 / GLES 2 | 71 imports (about 25 different ones per cafe frame, GLES 1 only) | yes |
| Android log | 1 | yes |
| Java methods (`CC_Android.fromNative_*`) | about 75 declared, **26 called** so far | mostly yes; the signatures come with the lookups |
| Java → native entry points | 34 `Java_*` exports | yes |

**Not guessable from names, found by reading code (each took minutes, not hours):**

1. The Java renderer sets the GL viewport and the 2D projection itself (`onSurfaceChanged` with `glOrthof`); native code
   never does. Without it everything is drawn off-screen. Host's job now (`GLES1.surface_changed`).
2. `CreateGame(env, obj, ?, width, height, scaleX, scaleY)`: argument order read from the code.
3. `mouseDown/Up(env, obj, float x, float y)`: floats, and a down and an up in the same frame are dropped (the game
   keeps one pending touch per frame).
4. The first dialog (EULA/start) must be answered through `DialogCallBack`, which calls `ZombieCafe::StartTheGame`.
5. zlib is a system import (libpng inflates through it): without it libpng spins forever, no error.

## Blockers (none fatal)

| Blocker | Effect | Fix |
|---|---|---|
| Python host too slow | 14-23 ms per cafe frame | compiled host (planned anyway) |
| Unicorn too slow for a phone and tight on PC | see table | Dynarmic on PC; native loader on 32-bit-capable phones |
| 32-bit code on 64-bit-only phones | the `.so` cannot run natively there; a 64-bit process cannot run 32-bit code at all | ship a 32-bit APK for phones that still run 32-bit apps (sideload; store rules need 64-bit), or Dynarmic arm64 inside a 64-bit app |
| Dynarmic upstream status | upstream appears quiet; maintained forks exist (for example the Azahar 3DS emulator's) | pick a maintained fork, pin a commit |
| iOS | no run-time code generation for normal apps | not a target (project.toml: Windows, Android) |
| Online parts | friends, gifts, Facebook, purchases, ads need a server or an SDK | stubs at the `fromNative_*` boundary; playbook 08 decisions |
| Speed 2x | `render(dt)` takes milliseconds, so 2x is feeding 32 ms; but cooking and energy timers use the real clock (`CCSecondsSince1970`), so 2x would speed people up, not cooking | decide with the user; the clock can be scaled too at the same boundary |
| HD pictures | the game decodes PNGs itself (libpng in the guest) and builds texture coordinates from its own offset tables | swap at `glTexImage2D` in the host: the GPU samples by 0-1 coordinates, so a 4x picture uploaded in place of the original just works (engine contract (d)) |
| Bug fixes, cheats | machine-code patches or hooks on named functions (6,111 names help) | per fix; the oracle's `replace()` already does it |

## Estimated cost to playable builds (route B, from here)

Days of focused work for one agent; parallel worktrees shorten the calendar, not the sum.

| Work | Days |
|---|---|
| C++ host: ELF loader and relocations (port of `oracle/runner.py` + `elf.py`), guest memory, Dynarmic integration | 4-6 |
| Host imports in C++: libc/libm/zlib on guest memory (154 imports), the C runtime's exceptions/unwind | 3-4 |
| JNI shim in C++ (25 JNI functions, about 75 Java methods: files, prefs, dates, sound, dialogs, stubs) | 2-3 |
| Renderer: GLES 1 calls to the host GPU (desktop GL compatibility profile on Windows, real GLES on Android), HD swap at upload | 2-3 |
| Sound: 204 OGG effects and the music through a host mixer, silent in tests | 1-2 |
| PC layer: window, keys and mouse to touches, Back (`HandleBackButton` exists), options over the original's screens | 3-4 |
| Dead online features: friends, gifts, raids offline?, purchases as switches, ads removed | 3-8 (depends on decisions) |
| Busy-cafe speed check, fingerprints, real-phone check (lessons 14, 16, 19) | 2-3 |
| Android: 32-bit APK with the native loader (same C++ shims, no JIT) | 3-4 |
| Android 64-bit-only phones: Dynarmic arm64 | 3-5 (optional) |
| **Total** | **about 26-42 days** for Windows plus Android (32-bit phones); +3-5 for 64-bit-only phones |

About half of that (host, imports, JNI, renderer, sound, Android loader) is **the layer**, reusable for the next game
with a native library: the next game pays mostly its own Java methods, input mapping and online stubs.

## Route A for comparison (same game)

Route A would rewrite about 3,600 game methods over about 300 classes: the cafe simulation (17 task kinds, path finding),
15 screens, 20 dialogs, objectives and tutorial, raids, the save format, and every menu, each proven against the oracle
(which now exists: this spike is a working oracle). Anthill (1,711 game functions, 36 levels) took the case-study
schedule with heavy parallel help and still needed a speed rescue (lessons 14-18). Zombie Cafe has about twice the game
code and far more menus; its rules are less data-driven than Anthill's. A rough estimate is two to three Anthills of
work. Route A's strengths stay: easy cheats and fixes, no 32-bit problem, no code generation, any platform.

## Recommendation

**Route B for Zombie Cafe**, in this order:

1. Compiled host on Windows with Dynarmic (or Unicorn from C as a fallback while integrating), and the **busy-cafe speed
   check first**: if a full cafe does not hold 60 fps (16.7 ms) with margin on this PC, stop and reconsider.
2. Android through the native loader for phones that still run 32-bit apps; Dynarmic arm64 only if 64-bit-only phones
   matter to the user.
3. For the framework default: the evidence favours B for games with a native library and few hard-coded online
   dependencies, but it is one game, the compiled host does not exist yet, and the busiest moment was not measured.
   `docs/routes.md` records this and stays TENTATIVE.

The user decides the route, the translator and the phone path (`RECON.md`, open decisions).

## On the phone (2026-12-22)

Same host, arm64 build, on the Fold 6's inner screen (unfolded the whole run; display mode switches between 60 and
120 Hz by itself). Same work as the PC frame for frame. Busy cafe steady medians: 16 customers 1.5-1.7 ms, 40
customers 2.9-3.1 ms, 60 piled 4.1-4.2 ms; the worst busy frame 6.0 ms, none over 8.3 ms. Loading pauses: cafe entry
338-375 ms (compiling about 250, pictures 120-160, files 29), main menu 164-183 ms (pictures about 105, compiling
about 38, files about 30). Full tables: the framework's docs/routes.md, last section. Logs: build/host-phone/.
