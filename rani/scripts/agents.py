"""Agents that can be workers: their commands come from `agents` in the config, their guard from here."""
import json, os, re, shlex, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

# How outbound actions are held: `ask` = a prompt in the worker's tab, `deny` = refused, Rani does it, `own` = the agent's own prompts, None = nothing holds them.
HOLD = {"claude": "ask", "droid": "deny", "agy": "own"}
READ = ["git status", "git diff", "git log", "git show", "git add", "git commit", "ls", "cat", "rg", "grep"]
OUT = ["git push", "git remote", "gh", "glab", "npm publish", "pnpm publish", "yarn publish", "docker push", "curl", "ssh", "scp", "rsync", "mattermost"]


def pick(name, model=None):
    """(name, argv, model) of an agent that is configured and installed. No model = the agent's own default."""
    name = name or core.CFG["agent"]
    known = core.CFG["agents"]
    if name not in known: raise SystemExit(f"Unknown agent {name}. In the config: {', '.join(known)}")
    argv = known[name].get("argv")
    if not argv or not all(isinstance(x, str) for x in argv): raise SystemExit(f"config agents.{name}.argv must be a list of words, e.g. [\"{name}\"]")
    if not shutil.which(core.binary(argv[0])): raise SystemExit(f"Agent {name} is not installed: command {argv[0]} not found")
    model = model or known[name].get("model")
    if model and not re.fullmatch(r"[A-Za-z0-9][\w.:/\[\]-]*", str(model)): raise SystemExit(f"Model name not recognized: {model}")
    if model and name == "claude": argv = [*argv, "--model", model]
    elif model and name != "droid" and not any("{model}" in x for x in argv): raise SystemExit(f"The model for {name} is set through {{model}} in config agents.{name}.argv")
    return name, argv, model


def script(name, *args): return " ".join(["python3 -I", *(shlex.quote(x) for x in (os.path.join(core.ROOT, "scripts", name), *args))])


def settings(name, item, model=None):
    """The settings file for one worker, or "" when this agent has none here."""
    if name == "claude": return os.path.join(core.ROOT, "worker-settings.json")
    if name == "droid":
        # A hook "ask" is skipped at Droid's higher autonomy levels, so the guard refuses there.
        hook = lambda command: [{"hooks": [{"type": "command", "command": command, "timeout": 30, "onFailure": "block"}]}]
        value = {"hooks": {"PreToolUse": hook(script("guard.py", "--deny", item) + " || exit 2"), "SessionStart": [{"hooks": [{"type": "command", "command": script("agents.py", "session", item), "timeout": 10}]}]}}
        if model: value["model"] = model  # interactive droid has no --model
    elif name == "agy":
        tracker = os.path.join(core.ROOT, "scripts", "tracker.py")
        value = {"permissions": {"allow": [f"command({x})" for x in (f"python3 -I {tracker}", *READ)], "ask": [f"command({x})" for x in OUT]}}
    else: return ""
    file = os.path.join("agents", item + ".json")
    os.makedirs(core.path("agents"), exist_ok=True)
    core.write(file, value)
    return core.path(file)


def command(name, argv, **values):
    return [re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), x) for x in argv]


def session(item):
    """Droid SessionStart hook: remember which session belongs to the worker."""
    d = json.load(sys.stdin)
    with core.edit("tracker.json", {"items": {}}) as store:
        w = store["items"].get(item, {}).get("worker")
        if w and os.path.realpath(d.get("cwd") or "/") == os.path.realpath(w["worktree"]): w.update(session=d["session_id"], transcript=d.get("transcript_path"))


if __name__ == "__main__" and sys.argv[1:2] == ["session"]: session(sys.argv[2])
