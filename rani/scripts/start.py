"""Open the coordinator's space and tab in Herdr (safe to run again)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts, core

name = core.CFG["coordinator"]
if core.find_terminal(name):
    print(core.CFG["name"], "is already running"); raise SystemExit
wrong = accounts.problems()
if "Claude" in wrong: raise SystemExit(wrong["Claude"])
if "GitHub" in wrong: print("Warning:", wrong["GitHub"])
argv = [*core.env_prefix(), "claude", "--name", name, "--settings", os.path.join(core.ROOT, "rani-settings.json")]
if not core.CFG["mode"]["mcp"]: argv.append("--strict-mcp-config")
core.tell_name()
spaces = json.loads(core.sh([core.binary("herdr-app"), "ls"]).stdout).get("spaces", [])
space = next((s["id"] for s in spaces if s.get("name") == core.CFG["space"]), None)
cmd, args = ("tab.new", {"space": space, "name": name}) if space else ("space.new", {"name": core.CFG["space"], "tab": name})
r = core.sh([core.binary("herdr-app"), "do", cmd, json.dumps({**args, "folder": core.ROOT, "argv": argv, "focus": True})])
print((r.stdout + r.stderr).strip())
raise SystemExit(r.returncode)
