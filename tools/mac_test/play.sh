#!/bin/bash
# opens the packaged app like a player and plays it with real mouse and key events; pictures into shots/
mkdir -p shots; ui=./mac_ui; app="work/Zombie Cafe.app"; n=0
data="$HOME/Library/Application Support/Zombie Cafe Remaster"
shot() { n=$((n+1)); screencapture -x -o "shots/$(printf %02d $n)_$1.png"; }
win() { $ui window "ZombieCafe" || $ui window "Zombie Cafe"; }
size() { read X Y W H < <(win) || { echo "NO WINDOW ($1)"; shot nowindow; tail -20 "$data/log.txt"; return 1; }; }
# a point of the game's 480x320 picture, as the window shows it (title bar on top, black bars where the shape differs)
at() { python3 - "$X" "$Y" "$W" "$H" "$1" "$2" <<'P'
import sys; X,Y,W,H,a,b=map(float,sys.argv[1:]); T=28; H-=T; s=min(W/480,H/320)
print(round(X+(W-480*s)/2+a*s), round(Y+T+(H-320*s)/2+b*s))
P
}
tap() { $ui click $(at $1 $2); }
waitlog() { for i in $(seq 1 60); do grep -q "$1" "$data/log.txt" 2>/dev/null && return 0; sleep 1; done; echo "never in the log: $1"; }
quit_red() { osascript -e 'tell application "System Events" to click (first button of window 1 of (first process whose name contains "Zombie") whose subrole is "AXCloseButton")'; sleep 5; pgrep -fl MacOS/ZombieCafe || echo "closed by the red button"; }
start() { open "$app"; for i in $(seq 1 40); do win >/dev/null && break; sleep 1; done; size "$1" || exit 1; sleep 22; }
mkdir -p "$data/save"; tar -xf save.tar -C "$data/save"; ls -la "$data/save"
echo "== first start, with a cafe that is past the tutorial"; start first; shot start
tap 375 252; sleep 9; shot cafe
$ui key 20; sleep 5; shot map; $ui key 53; sleep 3          # 3, Esc
$ui key 18; sleep 5; shot shop; $ui key 53; sleep 3         # 1, Esc
$ui key 21; sleep 5; shot cookbook; $ui key 53; sleep 3     # 4, Esc
full='tell application "System Events" to keystroke "f" using {command down, control down}'
osascript -e "$full"; sleep 5; win; shot fullscreen; osascript -e "$full"; sleep 5; win; shot window_again
quit_red; ls -la "$data/save"; cp "$data/log.txt" shots/log1.txt
echo "== second start"; start second; tap 375 252; sleep 9; shot cafe_again; quit_red
cp "$data/log.txt" shots/log2.txt; ls ~/Library/Logs/DiagnosticReports | grep -i zombie || echo "no crash reports"
echo "== the seal after playing"; codesign --verify --deep --strict --verbose=2 "$app"
