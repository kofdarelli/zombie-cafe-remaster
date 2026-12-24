#!/bin/bash
# Zombie Cafe on a Mac, played like a person. Needs save.tar (a cafe past the tutorial) and runtime/host/mac_app beside it.
APP="work/Zombie Cafe.app" OWNER="Zombie Cafe" PROGRAM=ZombieCafe GAME_W=480 GAME_H=320
DATA="$HOME/Library/Application Support/Zombie Cafe Remaster"
source runtime/host/mac_app/play_lib.sh
mkdir -p "$DATA/save"; tar -xf save.tar -C "$DATA/save"
start first; shot start; tap 375 252; sleep 9; shot cafe
key 18; sleep 5; shot shop; tap 455 15; sleep 4            # 1; Esc in the shop or on the map goes on to the menu, so its own X
key 21; sleep 5; shot cookbook; key 53; sleep 4            # 4
key 20; sleep 5; shot map; tap 445 298; sleep 5; shot cafe_after_map
full; sleep 5; shot fullscreen; full; sleep 5; shot window_again
quit_red; ls -la "$DATA/save"; cp "$DATA/log.txt" shots/log1.txt
start second; tap 375 252; sleep 9; shot cafe_again; quit_red; cp "$DATA/log.txt" shots/log2.txt
crashes; seal
