"""Start and stop workers: each is its own agent session (Claude Code by default), in its own worktree and Herdr tab."""
import argparse, json, os, re, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts, agents, core
from tracker import EMPTY

BRIEF = """You're the worker for item {id}, on the same team as {rani} (the coordinator, session `{rani}`). This task comes from {boss} through {rani}. Talk to {boss} like a teammate: friendly, clear, and direct, honest about problems, no titles. The tone is relaxed; the rules below are not.

TASK:
{task}

HOW TO WORK:
1. Follow this repo's CLAUDE.md, AGENTS.md, README, and skills. {rani}'s own CLAUDE.md does not apply to you. Work only in this worktree; don't change the repo's main folder or other repos.
{rules}
4. Log your status in the tracker at every step (started, tests passed/failed, decision needed, finished), and whenever {boss} gives you instructions directly in your tab:
   python3 -I {root}/scripts/tracker.py progress {id} "<what is happening or just happened>" --phase <build|ship> --next "<what comes next, who it waits for>"
   - build = working and checking; ship = PR, CI, merge, publish, or send.
   - Anything that waits for {boss} must use --decision "<the question>". Without it the card doesn't reach the NEEDS ANSWER column.
   - Finished or need a decision: add --report "<2-3 line summary>". Back to work: --status working.
   - One line, short, no tokens or secrets. Only item {id}; the done/dropped statuses are up to {rani}.
{report}"""
OUTBOUND = "pushing to another branch, force push, PR/MR, merge, issue, comment, publish, upload, deploy, sending documents"
PUSH = ("3. A normal push to your own branch (`git push -u origin {branch}`) is fine without asking. On GitLab, so are evidence images from this worktree, one command per file, with the path written out, run from this worktree: "
        "`glab api --method POST projects/:fullpath/uploads --form 'file=@<path>'`. First check that the image shows no token, password, or personal data. ")
RULES = {
    "ask": "2. If an action needs permission, just ask: {boss} answers directly in your tab in Herdr.\n" + PUSH + "Anything else that reaches other people ({outbound}) and database migrations wait for {boss}'s approval, passed on by {rani}, one approval per action. The guard will show a confirmation in this tab; don't look for a way around it.",
    "deny": "2. If an action needs permission, just ask: {boss} answers directly in your tab in Herdr.\n" + PUSH + "Anything else that reaches other people ({outbound}) will be refused by the guard. Don't look for another way: put the exact command in --decision, and {rani} runs it after {boss} agrees. Database migrations also wait for {boss}'s approval.",
    "own": "2. If an action needs permission, just ask: {boss} answers directly in your tab in Herdr. Don't change your own permission settings.\n3. Anything that reaches other people (push, {outbound}) and database migrations run only after {boss} approves them, one approval per action.",
}
SEND = """5. If you need a decision, send it to `{rani}` with SendMessage: the options and your recommendation.
6. When you finish, send this to `{rani}` with SendMessage: {done}
If SendMessage is not available, tracker.py with --report is enough."""
TRACK = """5. You have no direct message channel to {rani}. Every tracker.py call with --decision or --report, run from this worktree, tells {rani} automatically. Put the options and your recommendation in --decision.
6. When you finish, fill --report with: {done}"""
DONE = "the item, where the result is (branch and SHA, pushed or not), files changed, tests/checks and their results, what could not be verified, and decisions needed."
STANDBY = "You are the standby worker for this repo. Read the README and the repo's rules, and look at the git state. Then say a short, friendly hello to {boss} in this tab: the state of the repo, and ask what we're working on. Don't change anything before you have a task."


def git(repo, *args, timeout=30):
    return core.sh(["git", "-C", repo, *args], timeout=timeout)


def live_workers(cfg=None, terms=None):
    prefix = (cfg or core.CFG)["space"] + " / w-"
    return [t for t in (core.terminals() if terms is None else terms) if t.get("state") == "live" and (t.get("where") or "").startswith(prefix)]


def under(repo, roots): return max((len(r) for r in (os.path.realpath(os.path.expanduser(x)) for x in roots) if (repo + os.sep).startswith(r + os.sep)), default=0)


def misfit(repo):
    """Why this repo looks like it belongs to another profile or identity, or None."""
    a, why = core.CFG["account"], []
    others = [(p["name"], under(repo, cfg["repo_roots"])) for p, cfg in core.everyone() if p["root"] != core.ROOT]
    name, best = max(others, key=lambda x: x[1], default=("", 0))
    if best > under(repo, core.CFG["repo_roots"]): why.append(f"it is in a repo folder of {name}")
    local = git(repo, "config", "--local", "user.email").stdout.strip()
    if a["git_email"] and local and local.lower() != a["git_email"].lower(): why.append(f"it commits as {local}, this profile as {a['git_email']}")
    m = re.match(r"(?:ssh://)?[^@/:]+@([^:/]+)", git(repo, "remote", "get-url", "origin").stdout.strip())
    known = {cfg["account"]["ssh_host"] for _, cfg in core.everyone()} - {""}
    if a["ssh_host"] and m and m[1] != a["ssh_host"] and (m[1] in known or m[1] == "github.com" or m[1].endswith(".github.com")): why.append(f"it pushes through the SSH host {m[1]}, this profile uses {a['ssh_host']}")
    return "; ".join(why) or None


def app(command, args):
    r = core.sh([core.binary("herdr-app"), "do", command, json.dumps(args)], timeout=30)
    if r.returncode or '"error"' in r.stdout:
        raise SystemExit(f"{command} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout


def space_id():
    view = core.sh([core.binary("herdr-app"), "ls"], timeout=15)
    for s in json.loads(view.stdout).get("spaces", []):
        if s.get("name") == core.CFG["space"]: return s["id"]
    raise SystemExit(f"Space {core.CFG['space']} does not exist yet; run scripts/start.py")


def start(a):
    # Every profile takes the same lock: worker names and the worker limit are shared by all of them.
    with core.lock("start", root=core.MAIN): begin(a)


def begin(a):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", a.id): raise SystemExit("id: lowercase letters, digits, and -")
    repo = os.path.realpath(os.path.expanduser(a.repo))
    top = git(repo, "rev-parse", "--show-toplevel").stdout.strip()
    if not top: raise SystemExit(f"{repo} is not a git repo")
    if os.path.realpath(top) != repo: raise SystemExit(f"Use the repo root: {top}")
    agent, argv, model = agents.pick(a.agent, a.model)
    hold = agents.HOLD.get(agent)
    tab = "w-" + a.id
    terms, running = core.terminals(), []
    for p, cfg in core.everyone():
        mine = live_workers(cfg, terms); running += mine
        if any(t["where"].endswith(" / " + tab) for t in mine): raise SystemExit(f"Worker {tab} is already running" + (f" in {p['name']}" if p["root"] != core.ROOT else ""))
        if p["root"] != core.ROOT and core.read("tracker.json", EMPTY, p["root"])["items"].get(a.id, {}).get("status", "done") not in ("done", "dropped"):
            raise SystemExit(f"{p['name']} already has an open item {a.id}. Pick another id: worker names must differ, or messages could reach the wrong one.")
    if len(running) >= core.CFG["max_workers"]: raise SystemExit(f"Worker limit reached ({core.CFG['max_workers']}" + (", all profiles together" if core.CFG["profile"] else "") + "). Stop one first.")
    odd = None if a.other_identity else misfit(repo)
    if odd: raise SystemExit(f"This repo may not belong to {core.CFG['profile']['name'] if core.CFG['profile'] else 'this profile'}: {odd}. Ask first. If it is right after all, add --other-identity (commits then still use this profile's identity).")
    wrong = {k: v for k, v in accounts.problems().items() if k == "GitHub" or agent == "claude"}
    for text in wrong.values():
        if not text.startswith(accounts.UNSURE): raise SystemExit(text)
        print("Warning:", text, file=sys.stderr)
    space = space_id()

    base = a.base or git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").stdout.strip().removeprefix("origin/") \
        or git(repo, "branch", "--show-current").stdout.strip()
    if base.startswith("-"): raise SystemExit("--base must be a branch name, not an option")
    fetched = git(repo, "fetch", "--quiet", "origin", base, timeout=40).returncode == 0
    ref = "origin/" + base if git(repo, "rev-parse", "--verify", "--quiet", "origin/" + base).returncode == 0 else base
    branch, tree = "feature/" + a.id, os.path.join(repo, ".claude", "worktrees", a.id)
    if not os.path.isdir(tree):
        exclude = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude").stdout.strip()
        os.makedirs(os.path.dirname(exclude), exist_ok=True)
        known = open(exclude, encoding="utf-8").read() if os.path.exists(exclude) else ""
        if ".claude/worktrees/" not in known:
            with open(exclude, "a", encoding="utf-8") as f: f.write(("" if not known or known.endswith("\n") else "\n") + ".claude/worktrees/\n")
        exists = git(repo, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch).returncode == 0
        r = git(repo, "worktree", "add", *([tree, branch] if exists else ["--no-track", "-b", branch, tree, ref]), timeout=120)
        if r.returncode: raise SystemExit("worktree failed: " + r.stderr.strip())

    session, boss, rani = str(uuid.uuid4()), "your partner" if core.CFG["boss"] == core.NO_NAME else core.CFG["boss"], core.CFG["coordinator"]
    task = a.task or STANDBY.format(boss=boss)
    words = dict(boss=boss, rani=rani, branch=branch, outbound=OUTBOUND, done=DONE)
    brief = BRIEF.format(id=a.id, root=core.ROOT, task=task, rules=RULES[hold or "own"].format(**words), report=(SEND if agent == "claude" else TRACK).format(**words), **words)
    run = [*core.env_prefix(), *agents.command(agent, argv, tab=tab, session=session, settings=agents.settings(agent, a.id, model), model=model or "", worktree=tree, item=a.id)]
    mcp = a.mcp or core.CFG["mode"]["mcp"]
    if agent == "claude" and not mcp: run.append("--strict-mcp-config")
    app("tab.new", {"name": tab, "space": space, "folder": tree, "focus": False, "argv": run, "task": brief})
    term = None
    for _ in range(30):
        term = core.find_terminal(tab)
        if term: break
        time.sleep(0.5)
    if not term: raise SystemExit("The tab was created, but its terminal did not appear within 15 seconds")
    worker = {"name": tab, "agent": agent, "model": model, "terminal": term["address"], "session": session if any("{session}" in x for x in argv) else None, "worktree": tree, "branch": branch, "base": base, "started": core.now()}
    url = git(tree, "remote", "get-url", "--push", "--all", "origin").stdout.strip()
    if url: worker["push_url"] = url  # the guard asks when a later push would go elsewhere
    if agent == "claude" and core.claude_dir(): worker["claude_dir"] = core.claude_dir()
    with core.edit("tracker.json", EMPTY) as store:
        new = a.id not in store["items"]
        it = store["items"].setdefault(a.id, {"id": a.id, "phase": "build", "next": "", "decision": "", "report": "", "created": core.now()})
        if new: core.log(it, "added", a.title)
        it.update(title=a.title, repo=repo, status="working", brief=task, worker=worker)
        it.pop("closed_at", None)
        core.log(it, "worker", json.dumps(worker, ensure_ascii=False))
    sha = git(tree, "rev-parse", "--short", "HEAD").stdout.strip()
    if not hold: print(f"Warning: there is no outbound action guard for agent {agent}. Only that agent's own permission prompts apply.", file=sys.stderr)
    print(json.dumps({"worker": tab, "agent": agent, "model": model, "terminal": term["address"], "worktree": tree, "branch": branch, "base": f"{ref} ({sha})", "fetched": fetched,
                      "workers": f"{len(running) + 1}/{core.CFG['max_workers']}"}, ensure_ascii=False, indent=1))


def stop(a):
    """Ends the session only; the worktree and its branch stay."""
    t = core.find_terminal("w-" + a.id)
    if not t: raise SystemExit(f"Worker w-{a.id} is not running")
    r = core.sh([core.binary("hc"), "kill", t["address"]])
    if r.returncode: raise SystemExit(r.stderr.strip())
    with core.edit("tracker.json", EMPTY) as store:
        if a.id in store["items"]: core.log(store["items"][a.id], "stopped", "worker session closed; its worktree and branch stay")
    print("stopped", a.id)


def session_of(address, folder):
    """(session id, name, status, cwd) of the Claude that runs in a terminal, from Herdr's process id and Claude's own session list."""
    d = json.loads(core.sh([core.binary("hc"), "get", address, "--json"]).stdout or "{}")
    front = d.get("foreground") or {}
    if d.get("state") != "live" or not front.get("pid") or os.path.basename((front.get("argv") or [""])[0]) != "claude": raise SystemExit(f"Claude is not running in terminal {address}")
    try:
        with open(os.path.join(folder or os.path.expanduser("~/.claude"), "sessions", f"{int(front['pid'])}.json"), encoding="utf-8") as f: s = json.load(f)
    except (OSError, ValueError): raise SystemExit("Claude's session list has no entry for that terminal")
    if s.get("pid") != front["pid"] or not re.fullmatch(r"[0-9a-f-]{36}", str(s.get("sessionId"))): raise SystemExit("Claude's session list does not match that terminal")
    return s["sessionId"], s.get("name") or "", (d.get("status") or {}).get("state"), s.get("cwd") or "", (d.get("labels") or {}).get("where") or ""


def restore_name(address, name, tab, state):
    """/login also drops the session's name, which SendMessage needs. Typed text only counts as a command when the session is idle."""
    if name == tab: return
    if state == "working" or state == "blocked": print(f"The session lost its name {tab}, but it is busy. Run this again when it is idle, or type /rename {tab} in its tab."); return
    core.to_coordinator("/rename " + tab, {"address": address}); print(f"Asked the session to take back its name {tab}")


def lost_name():
    """What is wrong with the coordinator's session name, or "". A /login can copy a session without its name; then workers can't reach it."""
    t = core.find_terminal(core.CFG["coordinator"])
    if not t: return ""
    name = session_of(t["address"], core.claude_dir())[1]
    return "" if name == core.CFG["coordinator"] else f"the session is called \"{core.short(name, 40)}\", so workers can't reach it by name. Run, outside that session: name.py restore"


def relink(a):
    """After a /login that copied the session: record the new session id. Takes no id; the guard asks the user first."""
    it = core.read("tracker.json", EMPTY)["items"].get(a.id) or {}
    w, tab = it.get("worker"), "w-" + a.id
    if not w or it["status"] in ("done", "dropped"): raise SystemExit(f"{a.id} has no open worker")
    if w.get("agent", "claude") != "claude": raise SystemExit("Only for Claude workers")
    id, name, state, cwd, where = session_of(w["terminal"], w.get("claude_dir"))
    if where != f"{core.CFG['space']} / {tab}": raise SystemExit(f"Terminal {w['terminal']} is now {where or 'another tab'}, not {tab}")
    if os.path.realpath(cwd) != os.path.realpath(w["worktree"]): raise SystemExit(f"That session works in {cwd}, not in the worker's worktree")
    for p in core.profiles():
        for other in core.read("tracker.json", EMPTY, p["root"])["items"].values():
            if (p["root"], other["id"]) != (core.ROOT, a.id) and id in ((other.get("worker") or {}).get("session"), *(other.get("worker") or {}).get("past", [])): raise SystemExit(f"That session belongs to {other['id']}")
    if id == w["session"]: print(f"{tab} is already linked")
    else:
        with core.edit("tracker.json", EMPTY) as store:
            now = store["items"][a.id]
            if now.get("worker") != w: raise SystemExit("The worker changed meanwhile. Try again.")
            now["worker"] = {**w, "session": id, "past": [*w.get("past", []), w["session"]]}
            core.log(now, "relinked", f"session {w['session']} continues as {id}")
        print(f"{tab} is linked to its new session")
    restore_name(w["terminal"], name, tab, state)


def repos():
    if not core.CFG["repo_roots"]: raise SystemExit("There are no repo folders yet. Add one: python3 -I scripts/profile.py folder add <path>")
    for root in core.CFG["repo_roots"]:
        root = os.path.expanduser(root)
        for d, dirs, _ in os.walk(root):
            if os.path.exists(os.path.join(d, ".git")):
                print(d); dirs[:] = []
            elif d[len(root):].count(os.sep) >= 3: dirs[:] = []
            else: dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("node_modules", "vendor")]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("start"); a.add_argument("id"); a.add_argument("--repo", required=True); a.add_argument("--title", required=True)
    a.add_argument("--task", help="full brief; empty = standby worker"); a.add_argument("--base")
    a.add_argument("--mcp", action="store_true", help="turn MCP servers on even if the laptop mode turns them off")
    a.add_argument("--agent", help="from `agents` in the config: " + ", ".join(core.CFG["agents"]))
    a.add_argument("--model", help="that agent's model, e.g. deepseek-v4.1-flash-1017 for droid; empty = from the config")
    a.add_argument("--other-identity", action="store_true", help="start even though the repo seems to belong to another profile or identity")
    s.add_parser("stop").add_argument("id")
    s.add_parser("relink", help="link a worker to its session again after a /login copied it").add_argument("id")
    s.add_parser("list"); s.add_parser("repos")
    a = p.parse_args()
    if a.cmd == "start": start(a)
    elif a.cmd == "stop": stop(a)
    elif a.cmd == "relink": relink(a)
    elif a.cmd == "repos": repos()
    else:
        for t in live_workers(): print(t["where"].removeprefix(core.CFG["space"] + " / "), t["address"], t.get("status", "?"), t["cwd"], sep=" | ")


if __name__ == "__main__": main()
