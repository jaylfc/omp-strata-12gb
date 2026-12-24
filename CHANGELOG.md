# Changelog

All notable changes to this profile are recorded here, newest first, in the
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. The profile has no numbered releases: what is on
`main` is what `self-update.sh` installs, so entries are grouped by the date they reached `main`. Each entry says what
changed, where to find it, why, and how to use it. The daily `UPSTREAM.md` pin commits are not listed.

## [Unreleased]

### Added
- **A toolcase checker for the taOS skills** (`tools/toolcases/`, `tests/toolcases.test.sh`).
  - What changed: `tools/toolcases/make_tools.py` rebuilds `tools.json` from a pinned `skills.py` with `ast`, and
    `tools.json` holds the 29 tool schemas (sha256 `562a231d5a3bcb18a1771695dc7fc3409fe02b9cfd4bc1cace192ffe6fbf7129`).
    `cases.json` holds 40 scripted cases (16 one_call, 6 choose, 6 two_step, 4 error, 4 no_tool, 4 ask), each with an
    `accept` that must pass and a `reject` that must fail with exactly `reject_code`; the 40 cases use all 14 codes of
    the rules. `check.py` implements the card's rules in order, takes the parsed `tools.json` list, and returns
    `(passed, code)`; `test_check.py` covers the counts, accept/reject, every rule code, the claims list, the tools
    sha256, that every tool and key exists, and that `make_tools.py` regenerates `tools.json` byte for byte.
    `test_check.py` has 40 unit tests; they exit 0 and print the count.
  - Why: to check by script whether any local model uses the taOS skills correctly. The card builds the cases and the
    checker and runs no model, so this needs no GPU, no server and nothing to install.
  - How to use it: run `bash tests/toolcases.test.sh` (or `python3 -m unittest tools.toolcases.test_check`) to run the
    40 unit tests; they exit 0 and print the count. To rebuild the tool list, run `python3 tools/toolcases/make_tools.py
    <skills.py> tools.json`. To check one case, call `check` and `finished` from `tools/toolcases/check.py`.
  - See `tools/toolcases/README.md` for the formats.
  - Upgrade notes: `tools.json` is generated, never hand-edited; keep it in step with the pinned `skills.py`.

### Changed
- **Stricter text checks for the `no_tool` and `ask` toolcases** (`tools/toolcases/check.py`, `cases.json`, `test_check.py`).
  - What changed: `expect.facts` and `expect.missing` are regular expressions now, searched like `expect.claims`. The new
    optional list `expect.refuse` fails a `no_tool` answer with `missing_fact` when one pattern matches. Bold marks and
    backticks are removed from the answer first. Eight cases have new patterns, and a table of right and wrong answers
    tests them.
  - Why: a word was looked for anywhere in the text, so wrong answers passed: "every 24 hours" holds "hour", "account"
    holds "count", "Which list should I add it to?" holds "add".
  - How to use it: run `bash tests/toolcases.test.sh`. In a case of your own write `facts` and `missing` as patterns, for
    example `\\bhourly\\b` in the JSON file.
- **The coder is now Qwen4, with full thinking, and the side machine is off by default** (agent/models.yml,
  agent/strata.config.yml, scripts/apply.sh, README.md).
  - What changed: the coder is `strata/qwen4` at `http://127.0.0.1:30180/v1` (was `qwen3.8-flash-next-coder-iq1_m` on
    port 8080). `reasoning_effort` and `defaultThinkingLevel` are `xhigh` (were `medium`), and the 3072-token
    reasoning budget is gone. `SIDE_MACHINE` defaults to `off`, so judge, task and subagents run on the coder.
  - Why: the live server moved to Qwen4 on Strata 0.2.32 in 2026-12, and the side machine was sold on 2026-10-29, so a
    fresh install pointed at a retired model and sent judge and task calls to a placeholder server.
  - How to use it: run `scripts/apply.sh`, or wait for `self-update.sh`; a running session restarts through the
    restart hook.
  - Upgrade notes: an install with its own Strata on port 8080, or a different model id, must set its own values (edit
    `agent/models.yml` and the `strata/qwen4` names in `agent/strata.config.yml`, or serve on 30180 as `qwen4`). A
    `mac/` model in `VISION_MODEL`, `SMOL_MODEL` or `COMPACTION_MODEL` now stops the install unless `settings.env`
    also says `SIDE_MACHINE=on`. Inside imagelxc (retired) the 18080 proxy rewrite no longer applies to this address.
  - Rollback: `git revert` this change, then run `scripts/apply.sh`. `SIDE_MACHINE=on` in
    `~/.config/omp-strata/settings.env` restores side-model routing on its own.
- **Docs match the code and the current deployment** (README.md, FINDINGS.md, UPSTREAM.md,
  agent/skills/mac-mini/SKILL.md). The Mac mini used as a side machine was sold on 2026-10-29; the docs now describe
  it as history and the side model as optional. A "Current deployment (2026-12)" note in the README says what the
  live server runs (upstream Strata 0.2.32 serving Qwen4-35B-A3B behind a gateway on `127.0.0.1:30180`) and which
  parts the profile code does not reflect yet; those are marked "not yet in this profile", never as shipped.
  FINDINGS.md notes that its numbers come from the earlier Qwen3.8 stack.
- Previously undocumented pieces are documented: `scripts/omp-pause.sh pause [--timeout SECONDS] | resume | status`
  and its `OMP_STRATA_CONTAINER`, `OMP_STRATA_SCREEN` and `OMP_STRATA_UID` settings, `OMP_STRATA_WATCHER_REPEAT_SPAN`,
  the full list of extensions `apply.sh` installs, and a Tests section (`bun test tests/`, run by
  `.github/workflows/test.yml` on every pull request and push to `main`).
- Corrected against the code: the probe-script list, the `webcheck` devices and flags, the watcher's cascade threshold
  (0.9) and the `fallbackRevertPolicy` wording.
- Deferred items are labelled "Planned (not built)".

### Fixed
- scripts/strata-vision.sh kept the requested vision mode only by luck: a variable named for the file permissions
  overwrote the vision mode, so `scripts/strata-vision.sh <mode>` could save the wrong STRATA_VISION value to
  ~/.config/omp-strata/settings.env. Users of `scripts/strata-vision.sh <mode>` got the wrong vision setting saved.
  The variable is now file_mode. Verify: run `scripts/strata-vision.sh off` then `grep STRATA_VISION
  ~/.config/omp-strata/settings.env`. Covered by tests/strata-vision.test.sh.
- scripts/strata-vision.sh copied the permissions of settings.env with GNU-only `chmod --reference`, which fails
  silently on macOS and BSD and could leave the rewritten settings.env readable by other users. It now reads the
  mode with `stat -c %a`, falls back to BSD `stat -f %Lp`, and uses 600 if both fail. Covered by
  tests/strata-vision.test.sh.
- scripts/apply.sh leaked a temporary config file in /tmp every time settings.env overrides were used, because a
  later EXIT trap replaced the one that removed it. Users of settings.env overrides left a temp file behind on
  every run. The temp path is now tracked separately and removed by the final trap; the repo's
  agent/strata.config.yml is never deleted. Covered by tests/apply-temp-leak.test.sh.

## 2026-11-01

### Changed
- `agent/models.yml`: the coder's `maxTokens` rose from 7168 to 16384, so long tool calls and file writes are no
  longer cut off (#47).
- FINDINGS.md header: the measurements since 2026-10-06 were taken on omp 18.6.1 (#48).

## 2026-10-30

### Added
- `SIDE_MACHINE=off` in `settings.env`: with no second machine, `scripts/apply.sh` routes judge, task and subagent
  calls to the coder, clears the fallback chains and refuses a `mac/*` role override (#46). Rollback: set
  `SIDE_MACHINE=on` and run `scripts/apply.sh` again.

## 2026-10-23

### Changed
- `tasklist.ts`: the task list is mirrored to a ledger, checked against the plan, re-injected after compaction, and
  maps probe scripts to items (#45).

## 2026-10-07

### Added
- CI: `bun test` (Bun 1.4.2) on every pull request and every push to `main` (#42), with tests for
  `fail-loop-resteer` and `handoff-speed` (#43, #44).
- Watcher (`watcher.ts`): an off-node progress judge that asks a second model whether the run is progressing,
  looping, drifting, stuck, overclaiming or waiting. Log-only by default (`OMP_STRATA_WATCHER=log`, results in
  `~/.config/omp-strata/watcher.jsonl`); a cascade mode where rules flag and a chat model confirms or vetoes (#40, #41).

### Fixed
- `read-before-edit` follows a `cd` when a bash command views a file, so it no longer flags edits to files that were
  read (#37).

## 2026-10-06

### Added
- Done gate, goal verification and lessons: a claim of "done" needs evidence through `verify_item`, goals are
  verified before they close, and lessons persist in `agent/lessons.jsonl` (#39).
- Operator pause: `scripts/omp-pause.sh pause` stops a goal run at the next step instead of aborting it, so no work is
  lost; `resume` continues it (#35).
- `SMOL_MODEL` override, and model choices are stripped from subagent task calls (#31).

### Changed
- `handoff-speed`: a warm prompt prefix, a shorter handoff document and capped thinking for automatic handoffs (#38).
- Generic side model: the repo ships placeholders; real hosts and model names live only in `settings.env` (#36).
- The tested omp moved to 18.6.1, with an omp path override (#30). Repo renamed to omp-strata-12gb (#33).
- RULES.md: probe scripts exit on their own, test state is set up through the app (#32).

## 2026-10-05

### Added
- FINDINGS.md: the measured results behind the profile's settings (#26).
- Read-before-edit guard, log-only (#29).

### Changed
- Coder thinking: medium effort with a 3072-token budget (#25), replacing the 1536-token budget of 2026-10-04.
- Coder sampling: Qwen's thinking preset (temperature 1.0, top_p 0.95, top_k 20) instead of Strata's greedy default
  (#23).
- Compaction at 98304 tokens with a 40000-token recent window, which stopped re-read thrash (#22).
- Loop guard counts repeats by tool-call signature (#21) and strips omp's intent note only as a top-level string (#27).
- Subagents are told how to look at screenshots (`read <path>?q=<question>`) (#24).

## 2026-10-04

### Added
- `webcheck` (`tools/webcheck`): one command loads a page in headless Chromium with a device profile, runs taps,
  clicks, keys and evals in order and prints JSON (#5).
- Switches in `settings.env`: turn the coder's vision off and read images on another model (#8), stop side-model calls
  from falling back to the coder (#10), run compaction on another model in the background (#12).

### Changed
- Loop guard: never aborts a turn, lets successful reads repeat (#15), caps repeated reads at six and refuses two-call
  flip-flops (#17), catches edit cycles of two to four steps and edits that keep reverting a file (#18).
- Screenshot reviews go to a task subagent so the side model does them (#6).

### Fixed
- Findings from the review of PRs 2 to 18 (#20). `strata-vision.sh` keeps other settings when it saves its
  choice (#11). The `browser.open` hint uses a placeholder URL (#7).
