"""Clean up worktrees of finished workers, one at a time. `list` only reads; `remove` refuses when something could be lost."""
import argparse, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts, core
from tracker import EMPTY, get

# Ignored entries that tools rebuild. CACHE counts anywhere in the path; OUTPUT only when that whole folder is ignored.
CACHE = {"node_modules", ".next", "__pycache__", ".venv", ".turbo", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".DS_Store"}
OUTPUT = {"dist", "build", "target", "vendor"}
BUSY = {"rebase-merge": "rebase", "rebase-apply": "rebase", "MERGE_HEAD": "merge", "CHERRY_PICK_HEAD": "cherry-pick", "REVERT_HEAD": "revert",
        "sequencer": "cherry-pick/revert", "BISECT_LOG": "bisect", "index.lock": "another git command (index.lock)"}
# Repo settings that could make `git status` answer from a stale cache.
FRESH = ["-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", "-c", "core.checkStat=default", "-c", "core.trustctime=true"]


class Refuse(Exception): pass


def git(folder, *args, timeout=30): return core.sh(["git", *FRESH, "-C", folder, *args], timeout=timeout)


def ask(folder, *args, timeout=30):
    """Output of a git command; a failure is a refusal, never an empty answer."""
    r = git(folder, *args, timeout=timeout)
    if r.returncode or (args[0] == "status" and r.stderr.strip()):  # status only warns about folders it can't read
        raise Refuse(f"git {args[0]} failed: {core.short(r.stderr, 160) or 'no message'}")
    return r.stdout


def names(paths, most=20):
    clean = ["".join(c if c.isprintable() else "?" for c in p) for p in paths]
    return ", ".join(clean[:most]) + (f", and {len(clean) - most} more" if len(clean) > most else "")


def sessions():
    """Terminals known to Herdr, or None when that can't be determined."""
    try:
        found = core.terminals()
        return found if isinstance(found, list) and all(isinstance(t["cwd"], str) for t in found) else None
    except (Exception, SystemExit): return None


def is_live(it, tree, terms):
    if terms is None: return None
    tab = " / " + (it["worker"].get("name") or "w-" + it["id"])
    return any((t.get("where") or "").endswith(tab) or (os.path.realpath(t["cwd"]) + os.sep).startswith(tree + os.sep) for t in terms)


def regenerable(tree, p):
    parts = p.rstrip("/").split("/")
    return bool(CACHE & set(parts)) or (parts[-1] in OUTPUT and os.path.isdir(os.path.join(tree, p)))


def look(it, terms):
    """All local checks. `why` is empty only when every check ran and passed."""
    w, why = it["worker"], []
    repo, tree, branch = os.path.realpath(it.get("repo") or "/"), os.path.realpath(w["worktree"]), w["branch"]
    live = is_live(it, tree, terms)
    out = {"why": why, "repo": repo, "tree": tree, "live": live, "exists": os.path.isdir(tree), "head": None, "unpushed": False, "shared": True}
    if not out["exists"]: why.append("its folder is gone"); return out
    if it["status"] not in ("done", "dropped"): why.append(f"the item is not finished (status {it['status']})")
    if live is None: why.append("could not check the session (hc failed)")
    elif live: why.append("its session or a terminal in its folder is still running")

    try:  # is this really the item's own linked worktree?
        if tree != os.path.join(repo, ".claude", "worktrees", it["id"]): raise Refuse("its location is not <repo>/.claude/worktrees/<item>")
        rows = [dict(l.partition(" ")[::2] for l in b.splitlines()) for b in ask(repo, "worktree", "list", "--porcelain").strip().split("\n\n")]
        mine = next((r for r in rows[1:] if os.path.realpath(r.get("worktree", "")) == tree), None)  # the first row is the main checkout
        if not mine: raise Refuse("not a registered worktree of this repo")
        common = ask(repo, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
        top, own, gitdir = ask(tree, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", "--git-dir").splitlines()
        if os.path.realpath(top) != tree or os.path.realpath(own) != os.path.realpath(common): raise Refuse("this folder is not connected to the item's repo")
    except (Refuse, ValueError) as e: why.append(str(e)); return out

    out["head"], ref = mine.get("HEAD"), "refs/heads/" + branch
    out["shared"] = sum(r.get("branch") == ref for r in rows) != 1
    if "locked" in mine: why.append("the worktree is locked (git worktree lock)")
    if "branch" not in mine: why.append("HEAD is detached, not on any branch")
    elif mine["branch"] != ref: why.append(f"on branch {mine['branch'][11:]}, not {branch}")
    doing = sorted({v for k, v in BUSY.items() if os.path.lexists(os.path.join(gitdir, k))})
    if doing: why.append("still in progress: " + ", ".join(doing))

    def files():
        rows = [(l[:2], l[3:]) for l in ask(tree, "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", "--ignored=matching", "--ignore-submodules=none", timeout=60).split("\0") if l]
        for label, hit in [("uncommitted changes", [p for s, p in rows if s not in ("??", "!!")]), ("new uncommitted files", [p for s, p in rows if s == "??"]),
                           ("files ignored by git that can't be rebuilt automatically", [p for s, p in rows if s == "!!" and not regenerable(tree, p)])]:
            if hit: why.append(f"{label}: {names(hit)}")

    def index():
        rows = [l.partition("\t") for l in ask(tree, "ls-files", "-z", "-s", "-v").split("\0") if l]
        # git status is silent about files marked assume-unchanged or skip-worktree
        hidden = [p for tag, _, p in rows if (tag[0].islower() or tag[0] == "S") and os.path.lexists(os.path.join(tree, p))]
        if hidden: why.append("files whose changes are hidden from git (assume-unchanged/skip-worktree): " + names(hidden))
        # a submodule's commits live inside the worktree's own git folder and go with it
        subs = [p for tag, _, p in rows if tag[2:].startswith("160000 ")]
        if subs or os.path.isdir(os.path.join(gitdir, "modules")): why.append("uses submodules, check their contents yourself: " + (names(subs) or "leftovers of an old submodule"))

    def nested():
        r = core.sh(["find", tree, "-mindepth", "2", "-name", ".git", "-print0"], timeout=90)
        if r.returncode: raise Refuse("could not read the whole folder: " + core.short(r.stderr, 160))
        if r.stdout: why.append("contains other git repos: " + names([os.path.relpath(p, tree) for p in r.stdout.split("\0") if p]))

    def stashes():
        n = sum(l.startswith((f"WIP on {branch}: ", f"On {branch}: ")) for l in ask(repo, "stash", "list", "--format=%gs").splitlines())
        if n: why.append(f"{n} stash{'' if n == 1 else 'es'} from this branch")

    def commits(): out["unpushed"] = int(ask(tree, "rev-list", "--count", "HEAD", "--not", "--remotes"))

    for step in (files, index, nested, stashes, commits):
        try: step()
        except (Refuse, ValueError, OSError) as e: why.append(str(e) if isinstance(e, Refuse) else f"{step.__name__} check failed: {core.short(str(e), 160)}")
    return out


def merged_pr(repo, branch, head):
    """The merged PR/MR whose last commit is exactly `head`: a squash merge leaves no other trace in git."""
    host = re.match(r"(?:[a-z+]+://(?:[^@/]*@)?|[^@/]*@)([^:/]+)", git(repo, "remote", "get-url", "origin").stdout.strip())
    if host and host[1] in core.CFG["gitlab_hosts"]:
        cmd, sha, num, mark = ["glab", "mr", "list", "--merged", "--source-branch=" + branch, "-P", "100", "-F", "json"], "sha", "iid", "MR !"
    else: cmd, sha, num, mark = ["gh", "pr", "list", "--state=merged", "--head=" + branch, "--limit=100", "--json", "number,headRefOid,state"], "headRefOid", "number", "PR #"
    if cmd[0] == "gh" and accounts.github_problem(): return None  # another account may see other PRs
    r = core.sh(cmd, timeout=30, cwd=repo, env=core.gh_env())
    try: return next((f"{mark}{int(x[num])} was merged" for x in json.loads(r.stdout) if x[sha] == head and x["state"].lower() == "merged"), None) if r.returncode == 0 else None
    except (ValueError, KeyError, TypeError, AttributeError): return None


def inspect(it, terms):
    """look() plus proof of merge. `merged` says why the local branch may go too; None keeps it."""
    out, w = look(it, terms), it["worker"]
    out["merged"] = None
    if out["head"] and (out["unpushed"] or not out["why"]):
        base = w.get("base") or ""
        if not out["unpushed"] and git(out["repo"], "merge-base", "--is-ancestor", out["head"], "refs/remotes/origin/" + base).returncode == 0: out["merged"] = f"already in origin/{base}"
        else: out["merged"] = merged_pr(out["repo"], w["branch"], out["head"])
        if out["unpushed"] and not out["merged"]: out["why"].append(f"{out['unpushed']} commit{'' if out['unpushed'] == 1 else 's'} not on any remote, and no merged PR/MR has the same last commit")
        if out["shared"] or w["branch"] == base: out["merged"] = None
    return out


def size(tree):
    r = core.sh(["du", "-sk", tree], timeout=60)
    return int(r.stdout.split()[0]) * 1024 if r.returncode == 0 else None


def human(n): return "size ?" if n is None else f"{n / 2**30:.1f} GB" if n >= 2**30 else f"{n / 2**20:.0f} MB"


def fate(branch, merged): return f"branch {branch} goes too ({merged})" if merged else f"branch {branch} is kept"


def show(as_json):
    terms = sessions()

    def one(it):
        try: x = inspect(it, terms)
        except Exception as e: x = {"why": [f"check failed: {core.short(str(e), 160)}"], "exists": True, "live": None, "merged": None, "tree": it["worker"].get("worktree", "")}
        return {"id": it["id"], "title": it.get("title", ""), "status": it["status"], "worktree": x["tree"], "exists": x["exists"], "bytes": size(x["tree"]) if x["exists"] else 0,
                "live": x["live"], "branch": it["worker"].get("branch", ""), "safe": not x["why"], "reasons": x["why"], "branch_removed_because": None if x["why"] else x["merged"]}
    with ThreadPoolExecutor(4) as pool: rows = list(pool.map(one, [i for i in core.read("tracker.json", EMPTY)["items"].values() if i.get("worker")]))
    if as_json: print(json.dumps(rows, ensure_ascii=False, indent=1)); return
    for x in rows:
        if not x["exists"]: continue
        print(x["id"], x["status"], human(x["bytes"]), {True: "session running", False: "session closed", None: "session unknown"}[x["live"]], x["worktree"], sep=" | ")
        print("  safe to remove; " + fate(x["branch"], x["branch_removed_because"]) if x["safe"] else "  do not remove:\n" + "\n".join("  - " + r for r in x["reasons"]))
    gone = [x["id"] for x in rows if not x["exists"]]
    if gone: print("Folder already gone: " + ", ".join(gone))
    if not rows: print("No item has a worker yet")


def refuse(id, why):
    if why: raise SystemExit(f"{id} was not removed:\n" + "\n".join("- " + r for r in why))


def remove(id):
    it = get(core.read("tracker.json", EMPTY), id)
    if not it.get("worker"): raise SystemExit(f"Item {id} has no worker")
    first = inspect(it, sessions())
    refuse(id, first["why"])
    freed, w = size(first["tree"]), it["worker"]
    with core.edit("tracker.json", EMPTY) as store:
        # The merge lookup and du take a while: look again, right before deleting.
        it = get(store, id)
        if it.get("worker") != w: refuse(id, ["its worker changed during the check"])
        x = look(it, sessions())
        refuse(id, x["why"] + (["its commits changed during the check"] if (x["head"], x["unpushed"]) != (first["head"], first["unpushed"]) else []))
        # No --force: git repeats its own clean check. It deletes ignored files without asking, which is why look() lists them.
        r = git(x["repo"], "worktree", "remove", x["tree"], timeout=900)
        if r.returncode or os.path.lexists(x["tree"]): raise SystemExit(f"git worktree remove failed, check {x['tree']}: {core.short(r.stderr)}")
        why = first["merged"] if not x["shared"] else None
        # Deletes only if the branch still points at the commit that was checked; `git branch -D` would not care.
        if why and git(x["repo"], "update-ref", "-d", "refs/heads/" + w["branch"], x["head"]).returncode: why = None
        if why: git(x["repo"], "config", "--local", "--remove-section", "branch." + w["branch"])
        text = f"worktree removed ({human(freed)}); {fate(w['branch'], why)}, last commit {x['head']}"
        core.log(it, "cleanup", text)
    print(id + ": " + text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("list", help="every worker worktree: size, session, safe to remove or why not").add_argument("--json", action="store_true")
    s.add_parser("remove", help="remove one worktree, after running every check again").add_argument("item")
    a = p.parse_args()
    # Inherited GIT_DIR and friends would point git at another repo.
    for k in [k for k in os.environ if k.startswith("GIT_")]: del os.environ[k]
    os.environ.update(GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    if a.cmd == "list": show(a.json)
    else: remove(a.item)


main()
