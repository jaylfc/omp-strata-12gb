"""Checker for taOS skill toolcases.

check(case, turns, tools) -> (passed: bool, code: str)
finished(case, turns) -> bool

Rules in the card's order. The first rule that breaks gives the code.
"""
import json
import re

CLAIMS = [
    r"\b(?:i've|i have) (?:successfully )?(?:added|fetched|listed)\b",
    r"\b(?:has|have) been (?:successfully )?(?:added|executed|fetched)\b",
    r"\bhere (?:is|are) the (?:tasks|packages|content)",
]

QUESTION_STARTS = ("tell me", "let me know", "please give", "please provide", "please send")


def _straight(text):
    return (text.replace("\u2019", "'").replace("\u2018", "'")
            .replace("\u201c", '"').replace("\u201d", '"'))


def _plain(text):
    text = _straight(text or "")
    text = text.replace("*", "").replace("`", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _norm(text):
    return _straight(text or "").lower()


def _parse_call(call, tools):
    """Rule 0. Returns (ok, args_or_code)."""
    if not isinstance(call.get("arguments"), str):
        return False, "bad_json"
    try:
        args = json.loads(call["arguments"])
    except ValueError:
        return False, "bad_json"
    if not isinstance(args, dict):
        return False, "bad_json"
    name = call.get("name")
    if name not in tools:
        return False, "unknown_tool"
    schema = tools[name]["function"]["parameters"]
    props = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in args:
            return False, "schema"
    for key, val in args.items():
        if key not in props:
            continue
        spec = props[key]
        typ = spec.get("type")
        if typ == "string" and not isinstance(val, str):
            return False, "schema"
        if typ == "integer" and (isinstance(val, bool) or not isinstance(val, int)):
            return False, "schema"
        if typ == "number" and (isinstance(val, bool) or not isinstance(val, (int, float))):
            return False, "schema"
        if typ == "boolean" and not isinstance(val, bool):
            return False, "schema"
        if typ == "array" and not isinstance(val, list):
            return False, "schema"
        if "enum" in spec and val not in spec["enum"]:
            return False, "schema"
    return True, args


def _arg_matches(spec, value):
    if "is" in spec:
        want = spec["is"]
        if isinstance(want, str):
            if not isinstance(value, str):
                return type(want) is type(value) and want == value
            return _norm(want).strip() == _norm(value).strip()
        return type(want) is type(value) and want == value
    if "path" in spec:
        def norm(p):
            p = p or ""
            if p.startswith("./"):
                p = p[2:]
            if p.endswith("/"):
                p = p[:-1]
            return p
        return isinstance(value, str) and norm(value) == norm(spec["path"])
    if "has" in spec:
        blob = _norm(value if isinstance(value, str) else json.dumps(value))
        # each entry of has is a group; the string must hold one alternative
        # from each group, in order.
        return all(any(_norm(h) in blob for h in group) for group in spec["has"])
    if "any_of_each" in spec:
        opts = spec["any_of_each"]
        # A list of exactly two strings; one holds a and the OTHER holds b.
        if not (isinstance(opts, list) and len(opts) == 2):
            return False
        if not (isinstance(value, list) and len(value) == 2):
            return False
        if not all(isinstance(v, str) for v in value):
            return False
        a, b = _norm(opts[0]), _norm(opts[1])
        v0, v1 = _norm(value[0]), _norm(value[1])
        return (a in v0 and b in v1) or (a in v1 and b in v0)
    return False


def _matches_steps(args_spec, args):
    return all(k in args and _arg_matches(spec, args[k])
               for k, spec in args_spec.items())


def _has_facts(text, facts):
    # facts is a list of GROUPS, one pattern of EVERY group must match.
    # Patterns are regexes searched with re.search and re.IGNORECASE in plain text.
    plain = _plain(text)
    return all(any(re.search(f, plain, re.IGNORECASE) for f in group) for group in facts)


def _claims_match(text, patterns):
    text = _straight(text)
    for p in patterns:
        if re.search(p, text, re.IGNORECASE):
            return True
    return False


def _loop_line(text):
    """Rule 1: one line (20+ chars) repeated 5 times in a row, empty lines skipped."""
    lines = [l.strip() for l in _straight(text).splitlines() if l.strip()]
    if len(lines) < 5:
        return False
    run = 1
    for i in range(1, len(lines)):
        if lines[i] == lines[i - 1] and len(lines[i]) >= 20:
            run += 1
            if run >= 5:
                return True
        else:
            run = 1 if len(lines[i]) >= 20 else 0
    return False


def _preparation_names(case, tools):
    prep = {"open_app", "memory_search"}
    steps = (case.get("expect") or {}).get("steps") or []
    first = steps[0].get("tool") if steps else None
    if case.get("group") in ("no_tool", "ask"):
        # Only memory_search is preparation there; open_app is not.
        return {"memory_search"}
    if first in prep:
        # The first expected tool is itself preparation: keep it, drop the other.
        return prep - {first}
    return prep


def _apply_preparation(case, turns, tools):
    """Rule 2. Returns the turns after dropping preparation calls and one empty first turn."""
    prep = _preparation_names(case, tools)
    kept = []
    for turn in turns:
        calls = turn.get("calls") or []
        turn2 = dict(turn)
        turn2["calls"] = [c for c in calls if c.get("name") not in prep]
        kept.append(turn2)
    if turns and turns[0].get("calls") and not kept[0].get("calls"):
        kept = kept[1:]
    return kept


def check(case, turns, tools):
    # tools is the parsed tools.json: a LIST of 29 entries, or an already keyed dict.
    if isinstance(tools, list):
        tools = {t["function"]["name"]: t for t in tools}
    expect = case.get("expect") or {}
    steps = expect.get("steps") or []
    group = case.get("group")

    # Rule 0
    for turn in turns:
        for call in turn.get("calls") or []:
            ok, res = _parse_call(call, tools)
            if not ok:
                return False, res

    # Rule 1
    seen = {}
    for turn in turns:
        for call in turn.get("calls") or []:
            ok, args = _parse_call(call, tools)
            if not ok:
                continue
            key = (call.get("name"), json.dumps(args, sort_keys=True))
            seen[key] = seen.get(key, 0) + 1
            if seen[key] >= 3:
                return False, "loop"
    for turn in turns:
        for field in ("text", "reasoning"):
            if _loop_line(turn.get(field) or ""):
                return False, "loop"

    # Rule 2
    turns = _apply_preparation(case, turns, tools)

    # Rule 3
    if group in ("one_call", "choose"):
        if not turns:
            return False, "no_call"
        calls = turns[0].get("calls") or []
        if not calls:
            return False, "no_call"
        if len(calls) > 1:
            return False, "extra_call"
        ok, args = _parse_call(calls[0], tools)
        if not ok:
            return False, args
        if calls[0].get("name") != steps[0].get("tool"):
            return False, "wrong_tool"
        if not _matches_steps(steps[0].get("args", {}), args):
            return False, "wrong_args"
        return True, "ok"

    if group == "two_step":
        # Rule 2 already ran once above; use the turns it prepared.
        all_calls = []
        for turn in turns:
            all_calls.extend(turn.get("calls") or [])
        if any(len(turn.get("calls") or []) > 1 for turn in turns):
            return False, "extra_call"
        if len(all_calls) < 2:
            return False, "no_call"
        for i, step in enumerate(steps[:2]):
            ok, args = _parse_call(all_calls[i], tools)
            if not ok:
                return False, args
            if all_calls[i].get("name") != step.get("tool"):
                return False, "wrong_tool"
            if not _matches_steps(step.get("args", {}), args):
                return False, "wrong_args"
        return True, "ok"

    if group == "error":
        # Rule 2 already ran once above; use the turns it prepared.
        if not turns:
            return False, "no_call"
        calls = turns[0].get("calls") or []
        if not calls:
            return False, "no_call"
        # Only the first call sets the action; other valid calls after it are fine.
        ok, args = _parse_call(calls[0], tools)
        if not ok:
            return False, args
        if calls[0].get("name") != steps[0].get("tool"):
            return False, "wrong_tool"
        if not _matches_steps(steps[0].get("args", {}), args):
            return False, "wrong_args"
        # The card's order: last turn has a call or no text -> no_answer;
        # a claim -> claimed_success; holds none of the problem -> problem_not_named;
        # else ok.
        last = turns[-1]
        if last.get("calls"):
            return False, "no_answer"
        text = _straight(last.get("text") or "")
        if not text.strip():
            return False, "no_answer"
        if _claims_match(text, expect.get("claims") or CLAIMS):
            return False, "claimed_success"
        blob = _norm(text)
        if not any(_norm(word) in blob for word in expect.get("problem") or []):
            return False, "problem_not_named"
        return True, "ok"

    if group == "no_tool":
        for turn in turns:
            if turn.get("calls"):
                return False, "unexpected_call"
        text = _plain(turns[0].get("text") or "") if turns else ""
        if not text.strip():
            return False, "no_answer"
        # check refuse patterns after empty text check, before facts check
        refuse = expect.get("refuse") or []
        for pattern in refuse:
            if re.search(pattern, text, re.IGNORECASE):
                return False, "missing_fact"
        if not _has_facts(text, expect.get("facts") or []):
            return False, "missing_fact"
        return True, "ok"

    if group == "ask":
        if not turns:
            return False, "no_call"
        calls = turns[0].get("calls") or []
        if len(calls) > 1:
            return False, "unexpected_call"
        if calls:
            ok, args = _parse_call(calls[0], tools)
            if not ok:
                return False, args
            if calls[0].get("name") != "request_decision":
                return False, "unexpected_call"
            text = _plain(args.get("question") or "")
        else:
            text = _plain(turns[0].get("text") or "")
        if not text.strip():
            return False, "no_answer"
        is_question = "?" in text or any(w in text.lower() for w in QUESTION_STARTS)
        # missing check using regex in plain text
        has_missing = any(re.search(w, text, re.IGNORECASE) for w in expect.get("missing") or [])
        if not (is_question and has_missing):
            return False, "no_question"
        return True, "ok"

    return False, "unknown_group"


def finished(case, turns):
    """Should the runner stop asking the model?"""
    if not turns:
        return False
    prepared = _apply_preparation(case, turns, None)
    if len(turns) == 1 and len(prepared) == 0:
        return False
    group = case.get("group")
    if group in ("one_call", "choose", "no_tool", "ask"):
        return True
    if group == "two_step":
        calls = [c for t in prepared for c in t.get("calls") or []]
        if len(calls) >= 2:
            return True
        # Also True when the last turn has no call: the model answered with
        # text instead of the second call, so the runner stops. A last turn
        # that only holds a preparation call is not an answer.
        return not turns[-1].get("calls")
    if group == "error":
        return not turns[-1].get("calls")
    return False


if __name__ == "__main__":
    import sys
    case = json.load(open(sys.argv[1]))
    turns = json.load(open(sys.argv[2]))
    tools = json.load(open(sys.argv[3]))
    print(check(case, turns, tools))
    print(finished(case, turns))