"""Start and stop workers: each is its own agent session (Claude Code by default), in its own worktree and Herdr tab."""
import argparse, json, os, re, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agents, core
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


def live_workers():
    prefix = core.CFG["space"] + " / w-"
    return [t for t in core.terminals() if t.get("state") == "live" and (t.get("where") or "").startswith(prefix)]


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
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", a.id): raise SystemExit("id: lowercase letters, digits, and -")
    repo = os.path.realpath(os.path.expanduser(a.repo))
    top = git(repo, "rev-parse", "--show-toplevel").stdout.strip()
    if not top: raise SystemExit(f"{repo} is not a git repo")
    if os.path.realpath(top) != repo: raise SystemExit(f"Use the repo root: {top}")
    agent, argv, model = agents.pick(a.agent, a.model)
    hold = agents.HOLD.get(agent)
    tab = "w-" + a.id
    running = live_workers()
    if any(t["where"].endswith(" / " + tab) for t in running): raise SystemExit(f"Worker {tab} is already running")
    if len(running) >= core.CFG["max_workers"]: raise SystemExit(f"Worker limit reached ({core.CFG['max_workers']}). Stop one first.")
    space = space_id()

    base = a.base or git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").stdout.strip().removeprefix("origin/") \
        or git(repo, "branch", "--show-current").stdout.strip()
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
    run = agents.command(agent, argv, tab=tab, session=session, settings=agents.settings(agent, a.id, model), model=model or "", worktree=tree, item=a.id)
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


def repos():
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
    s.add_parser("stop").add_argument("id")
    s.add_parser("list"); s.add_parser("repos")
    a = p.parse_args()
    if a.cmd == "start": start(a)
    elif a.cmd == "stop": stop(a)
    elif a.cmd == "repos": repos()
    else:
        for t in live_workers(): print(t["where"].split(" / ")[1], t["address"], t.get("status", "?"), t["cwd"], sep=" | ")


main()
