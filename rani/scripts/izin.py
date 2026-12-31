"""PermissionRequest hook for workers: records only the time and the tool, never the command."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
os.makedirs(core.DATA, mode=0o700, exist_ok=True)
d = json.load(sys.stdin)
with open(core.path("izin.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps({"at": core.now(), "session": d.get("session_id"), "tool": d.get("tool_name")}) + "\n")
