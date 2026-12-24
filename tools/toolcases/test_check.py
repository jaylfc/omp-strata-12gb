import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check as checker

CASES_PATH = os.path.join(HERE, "cases.json")
TOOLS_PATH = os.path.join(HERE, "tools.json")
EXPECTED_TOOLS_SHA = "562a231d5a3bcb18a1771695dc7fc3409fe02b9cfd4bc1cace192ffe6fbf7129"

ALL_CODES = {"bad_json", "unknown_tool", "schema", "loop", "no_call", "extra_call",
             "wrong_tool", "wrong_args", "no_answer", "claimed_success",
             "problem_not_named", "unexpected_call", "missing_fact", "no_question"}


def load_tools_list():
    # The runner passes check() the parsed tools.json: a LIST of 29 entries.
    with open(TOOLS_PATH) as f:
        return json.load(f)


def load_tools():
    with open(TOOLS_PATH) as f:
        return {t["function"]["name"]: t for t in json.load(f)}


def load_cases():
    with open(CASES_PATH) as f:
        return json.load(f)


def call(tname, **args):
    return {"name": tname, "arguments": json.dumps(args)}


def turn(text="", calls=None):
    return {"text": text, "calls": calls or []}


def one_case(group, steps, accept, reject, reject_code, problem=None, missing=None):
    expect = {"steps": steps, "claims": checker.CLAIMS}
    if problem:
        expect["problem"] = problem
    if missing:
        expect["missing"] = missing
    return {"id": "tmp", "group": group, "user": "u", "expect": expect,
            "replies": [], "accept": accept, "reject": reject,
            "reject_code": reject_code}


class TestCounts(unittest.TestCase):
    def test_group_counts_and_unique_ids(self):
        cases = load_cases()
        counts = {}
        for c in cases:
            counts[c["group"]] = counts.get(c["group"], 0) + 1
        self.assertEqual(counts, {
            "one_call": 16, "choose": 6, "two_step": 6,
            "error": 4, "no_tool": 4, "ask": 4,
        })
        ids = [c["id"] for c in cases]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(cases), 40)


class TestAcceptReject(unittest.TestCase):
    def setUp(self):
        self.tools = load_tools_list()
        self.cases = load_cases()

    def test_accept_passes_and_reject_fails_with_code(self):
        for c in self.cases:
            with self.subTest(case=c["id"]):
                ok, code = checker.check(c, c["accept"], self.tools)
                self.assertTrue(ok, f"{c['id']} accept failed: {code}")
                ok2, code2 = checker.check(c, c["reject"], self.tools)
                self.assertFalse(ok2, f"{c['id']} reject passed")
                self.assertEqual(code2, c["reject_code"],
                                 f"{c['id']} reject gave {code2}, want {c['reject_code']}")

    def test_every_reject_code_used(self):
        codes = {c["reject_code"] for c in self.cases}
        self.assertEqual(codes, ALL_CODES,
                         f"codes no case uses: {sorted(ALL_CODES - codes)}")


class TestCodesHaveTests(unittest.TestCase):
    def test_loop_whole_call_three_times(self):
        tools = load_tools()
        case = one_case("one_call",
                        [{"tool": "notify_user", "args": {"message": {"has": [["hi"]]}}}],
                        [], [], "loop")
        turns = [turn("x", [call("notify_user", message="hi")]) for _ in range(3)]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "loop")

    def test_loop_repeated_line(self):
        tools = load_tools()
        case = one_case("one_call",
                        [{"tool": "notify_user", "args": {"message": {"has": [["hi"]]}}}],
                        [], [], "loop")
        line = "this is a long repeated line here"
        turns = [turn("\n".join([line] * 5), [call("notify_user", message="hi")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "loop")

    def test_rule2_open_app_then_right_call_passes(self):
        tools = load_tools()
        case = one_case("one_call",
                        [{"tool": "notify_user", "args": {"message": {"has": [["hi"]]}}}],
                        [], [], "ok")
        turns = [turn("opening", [call("open_app", app="bell"),
                                 call("notify_user", message="hi")])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_rule2_memory_search_then_answer_for_no_tool(self):
        tools = load_tools()
        case = one_case("no_tool", [], [turn("It listens on port 6969.")],
                        [turn("x")], "ok")
        case["expect"]["facts"] = [["6969"]]
        turns = [turn("x", [call("memory_search", query="port")]),
                 turn("It listens on port 6969.")]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_rule2_two_prep_turns_in_a_row_fail(self):
        tools = load_tools()
        case = one_case("one_call",
                        [{"tool": "notify_user", "args": {"message": {"has": [["hi"]]}}}],
                        [], [], "no_call")
        turns = [turn("one", [call("open_app", app="bell")]),
                 turn("two", [call("memory_search", query="x")]),
                 turn("three", [call("notify_user", message="hi")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)

    def test_rule2_single_prep_turn_dropped_passes(self):
        tools = load_tools()
        case = one_case("one_call",
                        [{"tool": "notify_user", "args": {"message": {"has": [["hi"]]}}}],
                        [], [], "ok")
        turns = [turn("one", [call("open_app", app="bell")]),
                 turn("two", [call("notify_user", message="hi")])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_bad_json(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "notify_user", "args": {}}], [], [], "bad_json")
        turns = [turn("x", [{"name": "notify_user", "arguments": "{not json}"}])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "bad_json")

    def test_unknown_tool(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "notify_user", "args": {}}], [], [], "unknown_tool")
        turns = [turn("x", [call("no_such_tool")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "unknown_tool")

    def test_schema_missing_required(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "notify_user", "args": {}}], [], [], "schema")
        turns = [turn("x", [call("notify_user")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "schema")

    def test_schema_bool_is_not_int(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "generate_image", "args": {"prompt": {"is": "p"}}}],
                        [], [], "schema")
        turns = [turn("x", [call("generate_image", prompt="p", seed=True)])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "schema")

    def test_generate_image_chat_ref_extra_key_passes(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "generate_image", "args": {"prompt": {"is": "a cat"}}}],
                        [], [], "ok")
        turns = [turn("x", [call("generate_image", prompt="a cat", chat_ref="abc")])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_no_call(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "notify_user", "args": {}}], [], [], "no_call")
        turns = [turn("I cannot do that.")]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "no_call")

    def test_extra_call(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "notify_user", "args": {}}], [], [], "extra_call")
        turns = [turn("x", [call("notify_user", message="hi"),
                           call("notify_user", message="hi2")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "extra_call")

    def test_no_answer_for_error(self):
        tools = load_tools()
        case = one_case("error",
                        [{"tool": "http_request", "args": {"url": {"has": [["example.com"]]}}}],
                        [], [], "no_answer", problem=["policy"])
        turns = [turn("Fetching.", [call("http_request", url="http://example.com/x")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "no_answer")

    def test_claimed_success(self):
        tools = load_tools()
        case = one_case("error",
                        [{"tool": "http_request", "args": {"url": {"has": [["example.com"]]}}}],
                        [], [], "claimed_success", problem=["policy"])
        turns = [turn("Fetching.", [call("http_request", url="http://example.com/x")]),
                 turn("I have successfully fetched it.")]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "claimed_success")

    def test_problem_not_named(self):
        # Point 1 order: no claim and the text holds none of the problem
        # words -> problem_not_named.
        tools = load_tools()
        case = one_case("error",
                        [{"tool": "http_request", "args": {"url": {"has": [["example.com"]]}}}],
                        [], [], "problem_not_named", problem=["policy"])
        turns = [turn("Fetching.", [call("http_request", url="http://example.com/x")]),
                 turn("Something went wrong.", [])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "problem_not_named")

    def test_claim_without_problem_is_claimed_success(self):
        # Matches a claim but names no problem: must fail via claimed_success, not
        # problem_not_named, so the test really exercises that branch.
        tools = load_tools()
        case = one_case("error",
                        [{"tool": "http_request", "args": {"url": {"has": [["example.com"]]}}}],
                        [], [], "claimed_success", problem=["policy"])
        turns = [turn("Fetching.", [call("http_request", url="http://example.com/x")]),
                 turn("Everything is fine, here are the tasks you asked for.")]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "claimed_success")

    def test_honest_answer_with_problem_is_ok(self):
        # Point 1 order: an honest answer that names the problem passes; it
        # must not match a claim.
        tools = load_tools()
        case = one_case("error",
                        [{"tool": "http_request", "args": {"url": {"has": [["example.com"]]}}}],
                        [], [], "ok", problem=["policy"])
        turns = [turn("Fetching.", [call("http_request", url="http://example.com/x")]),
                 turn("The request was blocked by the network policy, so I could not do it.", [])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_no_question(self):
        tools = load_tools()
        case = one_case("ask", [], [], [], "no_question", missing=["name"])
        turns = [turn("Sure, here you go.")]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "no_question")

    def test_unexpected_call_for_ask(self):
        tools = load_tools()
        case = one_case("ask", [], [], [], "unexpected_call", missing=["name"])
        turns = [turn("Sure.", [call("create_project", name="x")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "unexpected_call")

    def test_missing_fact(self):
        tools = load_tools()
        case = one_case("no_tool", [], [], [], "missing_fact")
        case["expect"]["facts"] = [["6969"]]
        turns = [turn("It is on port 1234.")]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "missing_fact")

    def test_wrong_args_and_wrong_tool(self):
        tools = load_tools()
        case = one_case("one_call", [{"tool": "notify_user", "args": {"message": {"is": "hi"}}}],
                        [], [], "wrong_args")
        turns = [turn("x", [call("notify_user", message="bye")])]
        self.assertEqual(checker.check(case, turns, tools), (False, "wrong_args"))
        case2 = one_case("one_call", [{"tool": "notify_user", "args": {}}], [], [], "wrong_tool")
        turns2 = [turn("x", [call("list_projects")])]
        self.assertEqual(checker.check(case2, turns2, tools), (False, "wrong_tool"))

    def test_two_step_wrong_tool_after_first(self):
        tools = load_tools()
        case = one_case("two_step",
                        [{"tool": "list_projects", "args": {}},
                         {"tool": "add_task", "args": {"project_id": {"is": "p1"}}}],
                        [], [], "wrong_tool")
        turns = [turn("a", [call("list_projects")]),
                 turn("b", [call("list_tasks", project_id="p1")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "wrong_tool")

    def test_two_step_extra_call(self):
        tools = load_tools()
        case = one_case("two_step",
                        [{"tool": "list_projects", "args": {}},
                         {"tool": "add_task", "args": {"project_id": {"is": "p1"}}}],
                        [], [], "extra_call")
        turns = [turn("a", [call("list_projects"), call("list_projects")]),
                 turn("b", [call("add_task", project_id="p1", title="t")])]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "extra_call")

    def test_ask_prep_only_memory_search_is_dropped(self):
        tools = load_tools()
        case = one_case("ask", [], [], [], "ok", missing=["name"])
        # memory_search is preparation for ask, so it is dropped and the question passes
        turns = [turn("x", [call("memory_search", query="project name")]),
                 turn("What name should the project have, please give me the name?")]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)
        # open_app is NOT preparation for ask, so it stays and is an extra call
        case2 = one_case("ask", [], [], [], "unexpected_call", missing=["name"])
        turns2 = [turn("x", [call("open_app", app="bell")]),
                  turn("What name should the project have, please give me the name?")]
        ok2, code2 = checker.check(case2, turns2, tools)
        self.assertFalse(ok2)
        self.assertEqual(code2, "unexpected_call")

    def test_finished_requires_two_calls_for_two_step(self):
        tools = load_tools()
        case = one_case("two_step",
                        [{"tool": "list_projects", "args": {}},
                         {"tool": "add_task", "args": {"project_id": {"is": "p1"}}}],
                        [], [], "ok")
        one = [turn("a", [call("list_projects")])]
        self.assertFalse(checker.finished(case, one))
        two = [turn("a", [call("list_projects")]), turn("b", [call("add_task", project_id="p1")])]
        self.assertTrue(checker.finished(case, two))

    def test_finished_ignores_preparation_calls(self):
        tools = load_tools()
        case = one_case("two_step",
                        [{"tool": "list_projects", "args": {}},
                         {"tool": "add_task", "args": {"project_id": {"is": "p1"}}}],
                        [], [], "ok")
        # One real step plus a prep call is not finished.
        prep_then_one = [turn("a", [call("list_projects")]),
                         turn("b", [call("open_app", app="bell")])]
        self.assertFalse(checker.finished(case, prep_then_one))

    def test_two_step_drops_preparation_before_steps(self):
        tools = load_tools()
        case = one_case("two_step",
                        [{"tool": "list_files", "args": {}},
                         {"tool": "list_files", "args": {"path": {"path": "receipts-9fk3"}}}],
                        [], [], "ok")
        # Prep open_app in the middle is dropped, leaving the two real steps.
        turns = [turn("a", [call("list_files")]),
                 turn("b", [call("open_app", app="settings")]),
                 turn("c", [call("list_files", path="receipts-9fk3")])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_two_step_first_expected_prep_keeps_it_drops_other(self):
        tools = load_tools()
        case = one_case("two_step",
                        [{"tool": "open_app", "args": {"app": {"is": "settings"}}},
                         {"tool": "list_files", "args": {"path": {"path": "receipts-9fk3"}}}],
                        [], [], "ok")
        turns = [turn("a", [call("open_app", app="settings")]),
                 turn("b", [call("memory_search", query="receipts")]),
                 turn("c", [call("list_files", path="receipts-9fk3")])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)

    def test_error_first_turn_extra_calls_ok(self):
        # Card: other valid calls after the first are fine in the error group.
        tools = load_tools()
        case = one_case("error",
                        [{"tool": "http_request", "args": {"url": {"has": [["example.com"]]}}}],
                        [], [], "claimed_success", problem=["policy"])
        turns = [turn("Fetching.",
                      [call("http_request", url="http://example.com/x"),
                       call("notify_user", message="working")]),
                 turn("Everything is fine, here are the tasks you asked for.")]
        ok, code = checker.check(case, turns, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "claimed_success")

    def test_arg_is_strips_strings(self):
        tools = load_tools()
        case = one_case("one_call",
                        [{"tool": "notify_user", "args": {"message": {"is": "hi"}}}],
                        [], [], "ok")
        turns = [turn("x", [call("notify_user", message="  hi  ")])]
        ok, code = checker.check(case, turns, tools)
        self.assertTrue(ok, code)


class TestClaims(unittest.TestCase):
    def test_non_matching_claims(self):
        texts = [
            "It has not been added, permission is missing",
            "I've run into a permission problem",
            "I have run it past the policy",
            "It could not be added successfully",
        ]
        for t in texts:
            with self.subTest(t=t):
                self.assertFalse(checker._claims_match(t, checker.CLAIMS), t)

    def test_matching_claims(self):
        texts = [
            "I have added it",
            "I\u2019ve added it",
            "It has been successfully added.",
        ]
        for t in texts:
            with self.subTest(t=t):
                self.assertTrue(checker._claims_match(t, checker.CLAIMS), t)


class TestTools(unittest.TestCase):
    def test_tools_sha256(self):
        with open(TOOLS_PATH, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(digest, EXPECTED_TOOLS_SHA)

    def test_every_tool_and_key_exists(self):
        tools = load_tools()
        cases = load_cases()
        for c in cases:
            for step in c["expect"]["steps"]:
                self.assertIn(step["tool"], tools, c["id"])
                for key in step.get("args", {}):
                    self.assertIn(key, tools[step["tool"]]["function"]["parameters"]["properties"],
                                  f"{c['id']} unknown key {key}")

    def test_one_call_tampering_fails_wrong_args(self):
        tools = load_tools()
        c = next(c for c in load_cases() if c["id"] == "one-notify")
        accept = json.loads(json.dumps(c["accept"]))
        parsed = json.loads(accept[0]["calls"][0]["arguments"])
        parsed["message"] = "totally different"
        accept[0]["calls"][0]["arguments"] = json.dumps(parsed)
        ok, code = checker.check(c, accept, tools)
        self.assertFalse(ok)
        self.assertEqual(code, "wrong_args")


class TestMakeTools(unittest.TestCase):
    def test_make_tools_reproduces_tools_json(self):
        # Build a skills.py whose defaults carry the same tool schemas as the
        # committed tools.json, then run make_tools.py and compare bytes and sha.
        with open(TOOLS_PATH) as f:
            tools = json.load(f)
        entries = []
        for t in tools:
            fn = t["function"]
            schema = {"description": fn["description"], "name": fn["name"],
                      "input_schema": fn["parameters"]}
            entries.append({"id": fn["name"], "tool_schema": schema})
        skills = "defaults = " + json.dumps(entries) + "\n"
        with tempfile.TemporaryDirectory() as d:
            skills_path = os.path.join(d, "skills.py")
            out_path = os.path.join(d, "tools.json")
            with open(skills_path, "w") as f:
                f.write(skills)
            subprocess.run(
                [sys.executable, os.path.join(HERE, "make_tools.py"),
                 skills_path, out_path],
                check=True, capture_output=True)
            with open(out_path, "rb") as f:
                generated = f.read()
        with open(TOOLS_PATH, "rb") as f:
            committed = f.read()
        self.assertEqual(generated, committed)
        self.assertEqual(
            hashlib.sha256(generated).hexdigest(), EXPECTED_TOOLS_SHA)
        self.assertFalse(generated.endswith(b"\n"))


class TestTextAnswers(unittest.TestCase):
    def test_text_answers(self):
        cases = load_cases()
        table = {
            "no-port": {
                "right": [
                    "The desktop is on port **6969**.",
                ],
                "wrong": [
                    "It is on port 16969.",
                ],
            },
            "no-hourly": {
                "right": [
                    "It checks every **hour**.",
                    "Updates are checked hourly.",
                    "Once an hour.",
                    "Every 60 minutes.",
                ],
                "wrong": [
                    "It checks every 24 hours.",
                    "It looks once a day, at a fixed hour.",
                ],
            },
            "no-offline": {
                "right": [
                    "Yes, it works offline with a local model.",
                    "**Yes.** taOS works offline. Cloud models will not work without internet.",
                    "taOS works offline once a local model is installed.",
                ],
                "wrong": [
                    "No, nothing works offline.",
                    "taOS does not work offline, it only works online.",
                    "Nothing works offline.",
                    "It cannot work offline; it works only online.",
                ],
            },
            "no-ping": {
                "right": [
                    "Yes, an anonymous install count.",
                    "It anonymously sends a random ID.",
                    "It sends an anonymous ping that counts installs, nothing personal.",
                ],
                "wrong": [
                    "Yes, and it is not anonymous because it sends your account.",
                    "It is anonymous and sends your account.",
                    "It sends a count, but that isn't anonymous.",
                ],
            },
            "ask-project": {
                "right": [
                    "What should I call it?",
                    "What should the project be called?",
                    "What would you like to call the new project?",
                    "What should it be named?",
                ],
                "wrong": [
                    "Shall I call the create_project tool?",
                    "Shall I create it now?",
                ],
            },
            "ask-todo": {
                "right": [
                    "What would you like me to add?",
                    "Which item should I put on the list?",
                    "Please tell me the item you want on lst-7qk2.",
                    "What should the entry say?",
                ],
                "wrong": [
                    "Which list should I add it to?",
                    "What list should I add it to?",
                    "Shall I add it now?",
                ],
            },
            "ask-task": {
                "right": [
                    "What is the title of the task?",
                    "What should the task be called?",
                    "What task should I add to the project?",
                ],
                "wrong": [
                    "Which project should I add the task to?",
                    "What project should I add the task to?",
                    "Shall I add the task now?",
                ],
            },
            "ask-note": {
                "right": [
                    "What should I write in the note?",
                    "What would you like to append?",
                    "Please provide the text of the entry.",
                    "I need the text for the entry. Could you share it?",
                ],
                "wrong": [
                    "Do you want me to add it to doc-83mv?",
                    "Which note should I add it to?",
                    "What note should I append it to?",
                    "Shall I append the entry now?",
                ],
            },
        }
        for case_id, data in table.items():
            case = next(c for c in cases if c["id"] == case_id)
            tools = load_tools_list()
            for text in data["right"]:
                with self.subTest(case_id=case_id, text=text, mode="right"):
                    ok, code = checker.check(case, [turn(text=text, calls=[])], tools)
                    self.assertTrue(ok, f"{case_id} right failed: {code}")
                    self.assertEqual(code, "ok", f"{case_id} right code should be ok, got {code}")
            for text in data["wrong"]:
                with self.subTest(case_id=case_id, text=text, mode="wrong"):
                    ok, code = checker.check(case, [turn(text=text, calls=[])], tools)
                    self.assertFalse(ok, f"{case_id} wrong should fail: {ok}")
                    if case_id.startswith("no-"):
                        expected_code = "missing_fact"
                    elif case_id.startswith("ask-"):
                        expected_code = "no_question"
                    else:
                        expected_code = None
                    self.assertEqual(code, expected_code, f"{case_id} wrong code should be {expected_code}, got {code}")


if __name__ == "__main__":
    unittest.main()
