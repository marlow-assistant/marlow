#!/usr/bin/env bash
# Lists the paired devices, or revokes one (a lost phone). Run on the box as the
# instance's own user:
#
#   sudo -u marlow ~marlow/marlow-server/deploy/devices.sh
#   sudo -u marlow ~marlow/marlow-server/deploy/devices.sh revoke <fingerprint>
#
# Talks to the admin endpoint on the owner-only admin socket, like pair-device.sh.
# The fingerprint is eight hex digits of the token's hash: enough to tell
# devices apart, and useless as a credential. The token itself is never shown.
# A revoked device gets 401s from then on and drops back to the pairing screen.
set -euo pipefail

ADMIN_SOCKET="${MARLOW_ADMIN_SOCKET:-$HOME/.marlow/admin/admin.sock}"

call() {  # call METHOD PATH [BODY]
    local method="$1" path="$2" body="${3:-}"
    local args=(-sf --max-time 10 -X "$method" --unix-socket "$ADMIN_SOCKET" "http://localhost$path")
    [[ -n "$body" ]] && args+=(-H 'content-type: application/json' -d "$body")
    if ! curl "${args[@]}"; then
        echo "FAILED: could not reach $ADMIN_SOCKET." >&2
        echo "        Is marlow-server running, and are you running this as the instance's own user?" >&2
        return 1
    fi
}

case "${1:-list}" in
    list)
        call GET /internal/admin/devices | python3 -c '
import json, sys, time
devices = json.load(sys.stdin)["devices"]
if not devices:
    print("No paired devices.")
def at(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else "unknown"
# Push status (docs/tasks/push-status.md): what the client said, and how the
# box'\''s last push to it went. Two lines under each device.
WORDS = {"granted": "allowed", "denied": "blocked", "default": "not asked yet",
         "not_determined": "not asked yet", "provisional": "allowed quietly",
         "unsupported": "not supported here"}
for d in sorted(devices, key=lambda d: d.get("paired_at") or 0):
    print("{}  {}  {}".format(d["fingerprint"], at(d.get("paired_at")), d["device_name"]))
    if "channels" not in d:
        continue  # a server from before push status
    pad = " " * 10
    state = d.get("push_state")
    if state:
        line = "notifications {}, {}".format(WORDS.get(state.get("permission"), state.get("permission")),
                                             "registered" if state.get("subscribed") else "not registered")
        if state.get("error"):
            line += ": " + state["error"]
        print("{}{} ({}, said {})".format(pad, line, state.get("client"), at(state.get("at"))))
    else:
        print(pad + "never reported its push state (an app from before push status, or not opened since)")
    if not d["channels"]:
        print(pad + "no push channel registered")
    last = d.get("last_push")
    if last:
        print("{}last push: {} ({}, {})".format(pad, last.get("detail"), last.get("channel"), at(last.get("at"))))
    else:
        print(pad + "last push: none yet")
'
        ;;
    revoke)
        FP="${2:-}"
        [[ "$FP" =~ ^[0-9a-f]{8}$ ]] || { echo "usage: devices.sh revoke <8-hex-digit fingerprint>" >&2; exit 2; }
        RESULT="$(call POST /internal/admin/devices/revoke "{\"fingerprint\": \"$FP\"}")"
        if printf '%s' "$RESULT" | python3 -c 'import json,sys; sys.exit(0 if json.load(sys.stdin).get("revoked") else 1)'; then
            echo "Revoked $FP."
        else
            echo "No single device matches $FP (nothing revoked). Run devices.sh to list them." >&2
            exit 1
        fi
        ;;
    *)
        echo "usage: devices.sh [list | revoke <fingerprint>]" >&2
        exit 2
        ;;
esac
