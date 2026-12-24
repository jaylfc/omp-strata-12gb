"""Build tools.json from the pinned taOS skills.py, in the shape of skill_tools.build_tool_defs."""
import ast, json, sys
tree = ast.parse(open(sys.argv[1]).read())
defaults = next(ast.literal_eval(n.value) for n in ast.walk(tree)
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "defaults")
out = [{"type": "function", "function": {
    "name": s["tool_schema"].get("name", s["id"]),
    "description": s["tool_schema"].get("description", s.get("description", "")),
    "parameters": s["tool_schema"].get("input_schema", {})}} for s in defaults if s.get("tool_schema")]
json.dump(out, open(sys.argv[2], "w"), indent=1, sort_keys=True)
print(len(out), "tools", len(json.dumps(out)), "bytes compact")