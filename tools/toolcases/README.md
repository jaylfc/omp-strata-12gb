# taOS toolcases

Check by script whether a local model uses the taOS skills correctly. Builds 40 cases
and a checker; runs no model, no GPU, no server, no install. Python 3 stdlib only.
Files:
- `make_tools.py`: rebuilds `tools.json` from a pinned `skills.py` with `ast`, in the
  shape of `skill_tools.build_tool_defs`. Never type `tools.json` by hand; the test
  regenerates it and compares bytes.
- `tools.json`: 29 tool schemas, sha256
  `562a231d5a3bcb18a1771695dc7fc3409fe02b9cfd4bc1cace192ffe6fbf7129`, no trailing
  newline. Do not commit `skills.py`.
- `cases.json`: 40 cases (16 one_call, 6 choose, 6 two_step, 4 error, 4 no_tool,
  4 ask). Each has `user`, `expect.steps`, an `accept` that must pass and a `reject`
  that must fail with exactly `reject_code`.
- `check.py`: `check(case, turns, tools) -> (passed, code)` and
  `finished(case, turns) -> bool`. A turn is `{"text","calls","reasoning?"}`, a call is
  `{"name","arguments":"<JSON string>"}`. Rule 2 drops `open_app`/`memory_search`
  preparation before `two_step` and `finished` count anything; `error` reads only the
  first call. `replies` are scripted results for two_step and error cases.
- `test_check.py`: unittest for counts, accept/reject, every rule code, claims, the
  tools sha256, that every tool and key exists, and the `make_tools.py` round trip.

A case is `{"id","group","user","expect","replies","accept","reject","reject_code"}`.
`expect.steps` is `{"tool","args"}`; each args key is one matcher: `{"is": x}` (string
compare after strip, ignoring case, else same type and value), `{"path": x}` (strip
leading `./` and trailing `/`), `{"has": [[a,b],[c]]}` (holds one of each group,
ignoring case), or `{"any_of_each": [a,b]}` (two strings, one holds each). A named key
must be present; unknown keys are ignored but must satisfy the schema.
`expect.facts` is a list of groups: one pattern from every group must match via
regex search in plain text. `expect.missing` is a flat list: one pattern must match
via regex search in plain text. `expect.refuse` is an optional list of regex
patterns; in the no_tool group, if one matches after the empty text check and
before the facts check, the check fails with "missing_fact".
Run: `bash tests/toolcases.test.sh` exits 0 and prints the count, or
`python3 -m unittest tools.toolcases.test_check`. To try one case, call `check` and
`finished` from `check.py` with the case, its turns and `tools.json`.