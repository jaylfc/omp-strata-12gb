#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fail=0

note() { echo "not ok: $*" >&2; fail=1; }
ok() { echo "ok: $*"; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export XDG_CONFIG_HOME="$tmp"
export HOME="$tmp"
export STRATA_DIR="$tmp/strata"
mkdir -p "$XDG_CONFIG_HOME/omp-strata"

settings="$XDG_CONFIG_HOME/omp-strata/settings.env"

# vision on: permissions kept, STRATA_VISION=on written
printf 'SIDE_FALLBACK=on\n' >"$settings"
chmod 644 "$settings"
orig="$(stat -c %a "$settings")"
bash "$root/scripts/strata-vision.sh" on --server-only >"$tmp/on.log" 2>&1
got="$(stat -c %a "$settings")"
[[ "$got" == "$orig" ]] && ok "permissions kept (vision on)" || note "permissions changed $orig -> $got (vision on)"
grep -q '^STRATA_VISION=on$' "$settings" && ok "STRATA_VISION=on present" || note "STRATA_VISION=on missing"
grep -q '^STRATA_VISION=6[0-9][0-9]$' "$settings" && note "STRATA_VISION clobbered to file mode" || ok "STRATA_VISION not clobbered"

# vision off: permissions kept, STRATA_VISION=off written
printf 'SIDE_FALLBACK=on\n' >"$settings"
chmod 600 "$settings"
orig="$(stat -c %a "$settings")"
bash "$root/scripts/strata-vision.sh" off --model mac/side-model --server-only >"$tmp/off.log" 2>&1
got="$(stat -c %a "$settings")"
[[ "$got" == "$orig" ]] && ok "permissions kept (vision off)" || note "permissions changed $orig -> $got (vision off)"
grep -q '^STRATA_VISION=off$' "$settings" && ok "STRATA_VISION=off present" || note "STRATA_VISION=off missing"

exit "$fail"
