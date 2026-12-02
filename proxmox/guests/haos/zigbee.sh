#!/usr/bin/env bash
# Drive Zigbee2MQTT (HAOS add-on on VM 100) over MQTT from the Mac.
#
#   zigbee.sh devices                 list paired devices
#   zigbee.sh permit [secs]           open pairing (default 254, the max)
#   zigbee.sh stop                    close pairing
#   zigbee.sh watch                   stream bridge events (joins, interviews) as JSON lines
#   zigbee.sh rename <ieee|name> <new name>
#   zigbee.sh remove <ieee|name>
#   zigbee.sh set <name> '<json>'     publish to zigbee2mqtt/<name>/set
#   zigbee.sh state <name> [secs]     print the next state message from a device
#   [PREV=<code>] zigbee.sh learn <name>   IR blaster: learn one code, print it
#
# The MQTT password is read from the Z2M config inside HAOS on the Proxmox host
# and never leaves it. The MQTT client is a throwaway eclipse-mosquitto
# container on CT 102, talking to the Mosquitto add-on at 192.168.1.40:1883.
set -euo pipefail

cmd=${1:-}; shift || true
[ -n "$cmd" ] || { sed -n '2,13p' "$0"; exit 1; }

json_str() { python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1"; }

extra="" payload=""
case "$cmd" in
  devices) mode=sub; topic=zigbee2mqtt/bridge/devices; extra="-C 1 -W 10" ;;
  watch)   mode=sub; topic=zigbee2mqtt/bridge/event ;;
  permit)  mode=pub; topic=zigbee2mqtt/bridge/request/permit_join; payload="{\"time\":${1:-254}}" ;;
  stop)    mode=pub; topic=zigbee2mqtt/bridge/request/permit_join; payload='{"time":0}' ;;
  rename)  mode=pub; topic=zigbee2mqtt/bridge/request/device/rename
           payload="{\"from\":$(json_str "$1"),\"to\":$(json_str "$2"),\"homeassistant_rename\":true}" ;;
  remove)  mode=pub; topic=zigbee2mqtt/bridge/request/device/remove
           payload="{\"id\":$(json_str "$1")}" ;;
  set)     mode=pub; topic="zigbee2mqtt/$1/set"; payload=$2 ;;
  state)   mode=sub; topic="zigbee2mqtt/$1"; extra="-C 1 -W ${2:-60}" ;;
  learn)   # put an IR blaster in learn mode, print the first new learned code (90s window).
           # PREV=<code> skips a stale code left in the device state by the last learn.
           mode=learn; topic="zigbee2mqtt/$1"; payload='{"learn_ir_code":"ON"}' ;;
  *) echo "unknown command: $cmd" >&2; exit 1 ;;
esac

# Runs on the Proxmox host as: sh -c "$remote" _ mode topic extra payload
remote=$(cat <<'EOF'
mode=$1 topic=$2 extra=$3 payload=$4
P=$(echo "grep -A4 '^mqtt:' /mnt/data/supervisor/homeassistant/zigbee2mqtt/configuration.yaml | sed -n 's/^ *password: *//p' | tr -d \"\\\"'\"" \
  | qm guest exec 100 --pass-stdin 1 -- sh \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["out-data"].strip())')
run="pct exec 102 -- docker run --rm --network host eclipse-mosquitto:2"
if [ "$mode" = learn ]; then
  $run mosquitto_sub -h 192.168.1.40 -u addons -P "$P" -t "$topic" -W 90 </dev/null &
  sleep 4
  $run mosquitto_pub -h 192.168.1.40 -u addons -P "$P" -t "$topic/set" -m "$payload" </dev/null
  echo "LEARN MODE ON: press the remote button now" >&2
  wait
elif [ "$mode" = sub ]; then
  $run mosquitto_sub -h 192.168.1.40 -u addons -P "$P" -t "$topic" $extra </dev/null
else
  $run mosquitto_pub -h 192.168.1.40 -u addons -P "$P" -t "$topic" -m "$payload" </dev/null
fi
EOF
)

q() { local s=${1//\'/\'\\\'\'}; printf "'%s'" "$s"; }   # single-quote for the remote shell
send() { ssh homelab "sh -c $(q "$remote") _ $(q "$mode") $(q "$topic") $(q "$extra") $(q "$payload")"; }

fmt=$(cat <<'EOF'
import json, sys
for d in json.load(sys.stdin):
    if d["type"] == "Coordinator":
        continue
    df = d.get("definition") or {}
    print(d["ieee_address"], d["friendly_name"].ljust(28), d["type"].ljust(10),
          df.get("vendor", "?"), df.get("model", "?"), "-", df.get("description", ""),
          "interview=" + str(d.get("interview_state", d.get("interview_completed"))))
EOF
)

learnfmt=$(cat <<'EOF'
import json, os, sys
prev = os.environ.get("PREV", "")
for line in sys.stdin:
    try:
        code = json.loads(line).get("learned_ir_code")
    except ValueError:
        continue
    if code and code != prev:
        print(code)
        sys.exit(0)
sys.exit("no code learned")
EOF
)

if [ "$cmd" = devices ]; then
  send | python3 -c "$fmt"
elif [ "$mode" = learn ]; then
  send | python3 -u -c "$learnfmt"
else
  send
fi
