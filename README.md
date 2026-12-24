# Zombie Cafe Remaster

An unfinished remaster of *Zombie Cafe* (Capcom, 2011) for Windows, Mac and Android.

The game was not rewritten. Its original code runs inside a program that translates it while it plays; this repository holds
the game's side of that program, which supplies the screen, sound, controls and saves.

**There are no game files here**, and no ready-made download. The code reads them from a copy of the game (Android 1.1.2).

## What works

- Windows, Mac (Apple Silicon) and Android, drawing the same frames for the same clicks.
- HD art on Windows and Mac, switchable at any moment.
- PC options in the game's own style: full screen, mute, game speed, save slots, changeable keys, mouse wheel.
- Raids on the built-in enemy cafes. Friends, gifts, ads and purchases needed servers that are gone.

## Still open

- 19 of 207 checklist rows ([docs/PARITY_CHECKLIST.md](docs/PARITY_CHECKLIST.md)), and a full play-through by a person.
- Building it also needs the shared host from the remaster framework, which is not public.

## Where things are

| Folder | What it holds |
|---|---|
| `host/` | the program's game-specific part (C++) |
| `tools/` | checks, bots and packagers (Python) |
| `hd_overrides/` | rules for the HD pictures |
| `docs/` | how the game is built, decisions, results |
