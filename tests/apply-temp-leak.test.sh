#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
fail=0

note() { echo "not ok: $*" >&2; fail=1; }
ok() { echo "ok: $*"; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp"
export TMPDIR="$tmp"
mkdir -p "$tmp/.config/omp-strata" "$tmp/bin"

cat >"$tmp/bin/omp" <<'EOF'
#!/usr/bin/env bash
if [[ "$1" == --profile=omp-strata && "$2" == config && "$3" == list && "$4" == --json ]]; then
  echo '["modelRoles.vision","modelRoles.judge","modelRoles.task","modelRoles.smol","retry.modelFallback","retry.fallbackChains","compaction.methodOrder","compaction.thresholdTokens","compaction.keepRecentTokens","compaction.midTurnEnabled","compaction.asyncEnabled","title.refreshOnReplan","provider.appendOnlyContext","tools.artifactSpillThreshold","tools.artifactHeadBytes","tools.artifactTailBytes","defaultThinkingLevel","startup.checkUpdate","providers.maxInFlightRequests"]'
  exit 0
fi
exit 0
EOF
chmod +x "$tmp/bin/omp"
PATH="$tmp/bin:$PATH"

cat >"$tmp/.config/omp-strata/settings.env" <<'EOF'
STRATA_VISION=off
SIDE_MACHINE=on
VISION_MODEL=mac/side-model
EOF

bash "$root/scripts/apply.sh" >"$tmp/apply.log" 2>&1

left="$(find "$tmp" -maxdepth 1 -name '*.yml' | wc -l)"
if [[ "$left" -eq 0 ]]; then
  ok "no temp .yml left behind by apply.sh with overrides"
else
  note "temp .yml files left behind: $left"
  find "$tmp" -maxdepth 1 -name '*.yml' >&2
fi

exit "$fail"
