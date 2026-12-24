# Zombie Cafe in the iPhone simulator: every frame against the PC, then a game by touch. Run from the framework's root on a Mac.
#   bash <game>/tools/ios_play.sh <unpacked game folder> "<app>"          (runtime/host/ios_app/sim_lib.sh does the work)
set -u; GAMEDIR=$(cd "$1" && pwd); APP=$2; ID=org.remaster.zombiecafe; PROGRAM=ZombieCafe; GAME_W=480; GAME_H=320
source runtime/host/ios_app/sim_lib.sh
phone_on
# a cafe from nothing: the chef, the tutorial skipped, back to the menu, which saves. The same run on the PC gives the sum below.
rm -rf /tmp/cafe
test_run "$GAMEDIR" --name ios --frames 1150 --taps "420:375,252;530:70,130;610:372,262;760:452,302" --open 850 --back 1000,1060 --save-dir /tmp/cafe $([ -d "$GAMEDIR/data/hd" ] && echo --hd-dir "$GAMEDIR/data/hd") | grep -E "HD|chunk|errors|window|Back|STOP|rror"
python3 - "$GAMEDIR/build/host/ios.json" <<'P'
import json,sys,hashlib
r=json.load(open(sys.argv[1]))["rows"]; s=hashlib.sha256(json.dumps([x[4:7] for x in r]).encode()).hexdigest()[:16]
print("frames", len(r), "sum", s, "SAME AS THE PC" if s=="fb484ead1ae4f18a" else "DIFFERENT FROM THE PC")
P
xcrun simctl terminate "$SIM" "$ID" 2>/dev/null
HOME_="$(data)/Library/Application Support/Zombie Cafe Remaster"; LOG="$HOME_/log.txt"; SAVE="$HOME_/save"; mkdir -p "$SAVE"; cp /tmp/cafe/* "$SAVE/"
when() { stat -f "%Sm  %z  %N" -t "%H:%M:%S" "$SAVE"/*.caf | sed 's|/.*/||'; }
when; turn; play title; tap 375 252; sleep ${LOAD:-14}; shot cafe
tap 240 160; sleep 3; shot cafe_touched
date +%H:%M:%S; away; when; again; alive
back; sleep 4; shot after_back
tap 375 252; sleep ${LOAD:-14}; memory_warning; shot low_memory; alive
quit; cp "$LOG" shots/log1.txt; cat "$LOG"
play reopened; tap 375 252; sleep ${LOAD:-14}; shot reopened_cafe; quit; cp "$LOG" shots/log2.txt; tail -4 "$LOG"; crashes
