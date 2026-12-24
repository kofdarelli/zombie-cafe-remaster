# Zombie Cafe in the iPhone simulator: every frame against the PC, then a game by touch. Run from the framework's root on a Mac.
#   bash <game>/tools/ios_play.sh <unpacked game folder> "<app>"          (runtime/host/ios_app/sim_lib.sh does the work)
set -u; GAMEDIR=$(cd "$1" && pwd); APP=$2; ID=org.remaster.zombiecafe; PROGRAM=ZombieCafe; GAME_W=480; GAME_H=320
source runtime/host/ios_app/sim_lib.sh
phone_on
test_run "$GAMEDIR" --name ios --frames 900 --taps "420:375,252;600:37,170;800:445,298" --shots 300,590,890 --save-dir /tmp/s1 | grep -vE "^ *(frame|saves)" | tail -25
cp "$GAMEDIR"/build/host/ios*.png shots/ 2>/dev/null
python3 - "$GAMEDIR/build/host/ios.json" <<'P'
import json,sys,hashlib
r=json.load(open(sys.argv[1]))["rows"]
print("frames", len(r), "sum", hashlib.sha256(json.dumps([x[4:7] for x in r]).encode()).hexdigest()[:16])
P
xcrun simctl terminate "$SIM" "$ID" 2>/dev/null
LOG="$(data)/Library/Application Support/Zombie Cafe Remaster/log.txt"
turn; play title; $ui window Simulator; alive
tap 375 252; sleep 8; shot started
tap 240 160; sleep 4; shot touched
back; sleep 4; shot back
away; again; alive
quit; tail -30 "$LOG"; cp "$LOG" shots/log1.txt
play reopened; tap 375 252; sleep 8; shot reopened_cafe; quit; cp "$LOG" shots/log2.txt; tail -12 "$LOG"; ls -la "$(dirname "$LOG")/save"; crashes
