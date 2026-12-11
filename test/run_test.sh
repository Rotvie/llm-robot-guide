#!/bin/bash
# Runs the command server and nav controller, then the agent tour, against a
# fake move_base and a fake OpenAI endpoint, and checks what the robot did.
source /ws/devel/setup.bash
T=$(dirname "$0")
export PYTHONUNBUFFERED=1 OPENAI_API_KEY=sk-test OPENAI_BASE_URL=http://127.0.0.1:8999/v1
LOG=/tmp/launch.log MB=/tmp/move_base.log

python3 "$T/fake_openai.py" &
roscore > /dev/null 2>&1 &
sleep 4
python3 "$T/fake_move_base.py" > $MB 2>&1 &
roslaunch llm_nav_control llm_nav_control.launch speak:=false > $LOG 2>&1 &
sleep 8

send() { curl -s -o /dev/null -X POST localhost:5000/command -H 'Content-Type: application/json' -d "{\"text_command\": \"$1\"}"; sleep "$2"; }
send "Go to the lamp" 1
send "Go to the chair" 1           # robot busy: waits for the lamp goal
send "What are you doing?" 1       # status runs while busy
send "Where are you?" 1            # lamp reached, chair starts
send "Stop right there" 2          # preempts the chair goal mid-drive
send "Move forward" 4              # 1 m ahead of the lamp
send "Rotate left" 4               # 90 degrees counter-clockwise
send "Go to the lamp in 3 seconds" 6

fail=0
check() { if grep -q -- "$2" "$3"; then echo "PASS  $1"; else echo "FAIL  $1"; fail=1; fi; }
for page in / /voice /whisper; do
  code=$(curl -s -o /dev/null -w '%{http_code}' localhost:5000$page)
  [ "$code" = 200 ] && echo "PASS  GET $page" || { echo "FAIL  GET $page ($code)"; fail=1; }
done
check "go to the lamp"                   "goal x=-4.00 y=-4.00 qz=0.00"   $MB
check "status answered while busy"       "That was 2 seconds ago"         $LOG
check "chair queued until lamp reached"  "goal x=3.00 y=3.00"             $MB
check "pose reported from amcl"          "coordinates -4.000, -4.000"     $LOG
check "interrupt preempts the goal"      "preempted"                      $MB
check "move 1 m forward"                 "goal x=-3.00 y=-4.00 qz=0.00"   $MB
check "rotate 90 degrees left"           "goal x=-3.00 y=-4.00 qz=0.71"   $MB
delay=$(awk -F'[][]' "/Queued:.*'schedule': 3/ {q=\$4} q && /Executing go_to_goal/ && \$4>q {printf \"%.1f\", \$4-q; exit}" $LOG)
awk "BEGIN {exit !(${delay:-0} >= 2.9 && ${delay:-0} < 4)}" && echo "PASS  scheduled goal waits 3 s (${delay} s)" || { echo "FAIL  scheduled goal waits 3 s (${delay:-none})"; fail=1; }
# Agent tour: the fake LLM moves on when asked, through every stop in order.
before=$(wc -l < $MB)
printf "Hello!\nLet's move on\nWhat do you see?\nLet's move on\nLet's move on\nLet's move on\nexit\n" \
  | timeout 60 rosrun pepper_tour_guide agent_tour.py _speak:=false > /tmp/agent.log 2>&1
tail -n +$((before + 1)) $MB | grep "goal x" > /tmp/agent_goals.log || true
route=$(sed 's/.*goal x=\([-0-9.]*\) y=\([-0-9.]*\).*/\1,\2/' /tmp/agent_goals.log | tr '\n' ' ')
[ "$route" = "3.00,3.00 -3.00,3.00 -4.00,-4.00 " ] && echo "PASS  agent tour visits library, dorms, hall" \
  || { echo "FAIL  agent tour route: $route"; fail=1; }
check "agent tour talks between moves"   "splendid place"                 /tmp/agent.log
check "agent tour ends on exit"          "Tour finished"                  /tmp/agent.log

# The other tour nodes start the way a user starts them. No microphone or Pepper
# here, so they only run until they need one; they must not fail on imports.
timeout 6 rosrun pepper_tour_guide camera_captioner.py > /tmp/captioner.log 2>&1
timeout 15 roslaunch pepper_tour_guide sim_tour.launch speak:=false > /tmp/sim_tour.log 2>&1
check "camera_captioner starts"          "Captioning"                     /tmp/captioner.log
check "sim_tour drives to its first stop" "Going to library"              /tmp/sim_tour.log
if grep -qE "ModuleNotFoundError|ImportError" /tmp/captioner.log /tmp/sim_tour.log /tmp/agent.log; then
  echo "FAIL  tour scripts import cleanly"; fail=1
else
  echo "PASS  tour scripts import cleanly"
fi

[ $fail = 0 ] && echo "All checks passed." || { echo "--- launch log"; tail -40 $LOG; }
exit $fail
