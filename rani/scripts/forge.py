"""PRs and issues from GitHub (gh) and GitLab (glab). Read-only."""
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts, core

GH_PR = "number,title,url,repository,author,createdAt,updatedAt,labels,isDraft,commentsCount,body,id"
GH_ISSUE = "number,title,url,repository,author,createdAt,updatedAt,labels,commentsCount,body,assignees"
BODY = 6000
# PR status. Anything uncertain is always "unknown"/None, never counted as passed.
UNKNOWN = {"ci": "unknown", "conflict": None, "review": "unknown"}
CI = {"SUCCESS": "pass", "FAILURE": "fail", "ERROR": "fail", "PENDING": "run", "EXPECTED": "run",  # GitHub
      "FAILED": "fail", "CANCELED": "fail", "SKIPPED": "none", **dict.fromkeys(("CREATED", "WAITING_FOR_RESOURCE", "WAITING_FOR_CALLBACK", "PREPARING", "RUNNING", "CANCELING", "SCHEDULED"), "run")}
GH_BAD = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "STARTUP_FAILURE", "ACTION_REQUIRED"}
GH_STATUS = """query($ids:[ID!]!){nodes(ids:$ids){... on PullRequest{id mergeable reviewDecision
latestOpinionatedReviews(first:20){nodes{state}} statusCheckRollup{state}}}}"""
GH_CHECKS = """query($id:ID!,$after:String){node(id:$id){... on PullRequest{statusCheckRollup{contexts(first:100,after:$after){
pageInfo{hasNextPage endCursor} nodes{... on CheckRun{name conclusion} ... on StatusContext{context state}}}}}}}"""
GL_STATUS = """query($a:String,$b:String){currentUser{a:authoredMergeRequests(state:opened,first:100,after:$a){...f}
b:reviewRequestedMergeRequests(state:opened,first:100,after:$b){...f}}}
fragment f on MergeRequestConnection{pageInfo{hasNextPage endCursor} nodes{id conflicts mergeStatusEnum detailedMergeStatus approved
approvedBy(first:1){nodes{username}} headPipeline{status} reviewers(first:20){nodes{mergeRequestInteraction{reviewState}}}}}"""
GL_CHECKS = """query($repo:ID!,$iid:String!){project(fullPath:$repo){mergeRequest(iid:$iid){headPipeline{
jobs(statuses:[FAILED,CANCELED],first:100){nodes{name allowFailure}}}}}}"""


def gh(kind, who, role):
    r = core.sh(["gh", "search", kind, f"--{who}=@me", "--state=open", "--limit", "100", "--json", GH_PR if kind == "prs" else GH_ISSUE], timeout=45, env=core.gh_env())
    if r.returncode: raise RuntimeError(r.stderr.strip()[:200])
    return [{
        "key": f"{x['repository']['nameWithOwner']}#{x['number']}", "host": "github.com", "repo": x["repository"]["nameWithOwner"],
        "number": x["number"], "title": x["title"], "url": x["url"], "author": x["author"]["login"], "created": x["createdAt"],
        "updated": x["updatedAt"], "labels": [l["name"] for l in x["labels"]], "draft": x.get("isDraft", False),
        "comments": x["commentsCount"], "body": (x["body"] or "")[:BODY], "roles": [role], "node": x.get("id"),
        "assignees": [u["login"] for u in x.get("assignees", [])], "milestone": None} for x in json.loads(r.stdout)]


def gl_api(host, url):
    r = core.sh(["glab", "api", "--hostname", host, url], timeout=45)
    if r.returncode: raise RuntimeError((r.stderr or r.stdout).strip()[:200])
    return json.loads(r.stdout)


def gl_pages(host, url, most=5):
    rows = []
    for page in range(1, most + 1):
        got = gl_api(host, f"{url}&page={page}")
        rows += got
        if len(got) < 100: break
    return rows


def gl(host, kind, scope, role):
    path = "merge_requests" if kind == "prs" else "issues"
    return [{
        "key": x["references"]["full"], "host": host, "repo": x["references"]["full"].rsplit("!" if kind == "prs" else "#", 1)[0],
        "number": x["iid"], "project": x["project_id"], "title": x["title"], "url": x["web_url"], "author": x["author"]["username"],
        "created": x["created_at"], "updated": x["updated_at"], "labels": x["labels"], "draft": x.get("draft", False),
        "comments": x.get("user_notes_count", 0), "body": (x["description"] or "")[:BODY], "roles": [role], "node": x["id"],
        "assignees": [u["username"] for u in x.get("assignees") or []], "milestone": (x.get("milestone") or {}).get("title")}
        for x in gl_pages(host, f"{path}?scope={scope}&state=opened&per_page=100&order_by=updated_at")]


def graphql(host, query, timeout=45, **values):
    cmd = ["gh", "api", "graphql"] if host == "github.com" else ["glab", "api", "--hostname", host, "graphql"]
    for k, v in {"query": query, **values}.items():
        if isinstance(v, list): cmd += [y for i in v for y in ("-f", f"{k}[]={i}")]
        elif v is not None: cmd += ["-f", f"{k}={v}"]
    r = core.sh(cmd, timeout=timeout, env=core.gh_env())
    try: out = json.loads(r.stdout)
    except ValueError: raise RuntimeError((r.stderr or r.stdout).strip()[:200] or "empty answer")
    data = out.get("data") if isinstance(out, dict) else None
    if not data or not any(data.values()): raise RuntimeError(str((out.get("errors") if isinstance(out, dict) else None) or r.stderr or "empty answer")[:200])
    return data  # one unreadable PR gives an error next to good data


def gh_status(ids):
    out = {}
    for x in graphql("github.com", GH_STATUS, ids=ids)["nodes"]:
        if not x: continue
        roll, votes = x["statusCheckRollup"], {v["state"] for v in x["latestOpinionatedReviews"]["nodes"]}
        # reviewDecision is empty when the repo requires no review; then the reviews themselves count
        said = x["reviewDecision"] or ("CHANGES_REQUESTED" if "CHANGES_REQUESTED" in votes else "APPROVED" if "APPROVED" in votes else "")
        out[x["id"]] = {"ci": CI.get(roll["state"], "unknown") if roll else "none", "conflict": {"CONFLICTING": True, "MERGEABLE": False}.get(x["mergeable"]),
                        "review": {"APPROVED": "approved", "CHANGES_REQUESTED": "changes"}.get(said, "pending")}
    return out


def gl_status(host, most=5):
    out, at = {}, {"a": None, "b": None}
    for _ in range(most):
        me = graphql(host, GL_STATUS, **at)["currentUser"]
        for x in me["a"]["nodes"] + me["b"]["nodes"]:
            pipe, votes = x["headPipeline"], {(v["mergeRequestInteraction"] or {}).get("reviewState") for v in x["reviewers"]["nodes"]}
            # `conflicts` stays false while GitLab rechecks a known conflict
            bad = x["conflicts"] or x["detailedMergeStatus"] == "CONFLICT"
            out[int(x["id"].rsplit("/", 1)[1])] = {
                # MANUAL waits for a person, so it is neither passed nor running
                "ci": CI.get(pipe["status"], "unknown") if pipe else "none", "conflict": True if bad else False if x["mergeStatusEnum"] == "CAN_BE_MERGED" else None,
                "review": "changes" if "REQUESTED_CHANGES" in votes or x["detailedMergeStatus"] == "REQUESTED_CHANGES" else "approved" if x["approved"] and x["approvedBy"]["nodes"] else "pending"}
        more = {k: me[k]["pageInfo"]["endCursor"] for k in at if me[k]["pageInfo"]["hasNextPage"]}
        if not more: break
        at.update(more)
    return out


def checks(x):
    """Names of the failed checks right now."""
    names = []
    if x["host"] == "github.com":
        wrong = accounts.github_problem()
        if wrong: raise RuntimeError(wrong)
        after = None
        for _ in range(5):
            roll = (graphql(x["host"], GH_CHECKS, 12, id=x["node"], after=after)["node"] or {}).get("statusCheckRollup")
            if not roll: break
            page = roll["contexts"]
            names += [c.get("name") or c.get("context") for c in page["nodes"] if (c.get("conclusion") or c.get("state")) in GH_BAD]
            after = page["pageInfo"]["endCursor"]
            if not page["pageInfo"]["hasNextPage"]: break
    else:
        pipe = (graphql(x["host"], GL_CHECKS, 12, repo=x["repo"], iid=x["number"])["project"]["mergeRequest"] or {}).get("headPipeline")
        names = [j["name"] for j in pipe["jobs"]["nodes"] if not j["allowFailure"]] if pipe else []
    return list(dict.fromkeys(core.short(n, 100) for n in names if n))


def refresh():
    jobs, expected = [], core.CFG["account"]["github"].lower()
    # gh falls back to another account when a login is missing, so ask GitHub who we are before and after.
    wrong = accounts.github_problem() if core.CFG["github"] else None
    if core.CFG["github"] and not wrong:
        jobs += [("prs", "github review", lambda: gh("prs", "review-requested", "review")), ("prs", "github author", lambda: gh("prs", "author", "mine")),
                 ("issues", "github assignee", lambda: gh("issues", "assignee", "assigned")), ("issues", "github author", lambda: gh("issues", "author", "mine"))]
    for h in core.CFG["gitlab_hosts"]:
        jobs += [("prs", h + " review", lambda h=h: gl(h, "prs", "reviews_for_me", "review")), ("prs", h + " author", lambda h=h: gl(h, "prs", "created_by_me", "mine")),
                 ("issues", h + " assignee", lambda h=h: gl(h, "issues", "assigned_to_me", "assigned")), ("issues", h + " author", lambda h=h: gl(h, "issues", "created_by_me", "mine"))]

    def one(job):
        try: return job[0], job[1], job[2](), None
        except Exception as e: return job[0], job[1], None, str(e)
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(one, jobs))
        fresh = {}
        for kind, name, rows, _ in results:
            for x in rows or [] if kind == "prs" else []: fresh.setdefault(x["host"], {})[x["node"]] = 1
        ids = list(fresh.pop("github.com", {}))
        more = [("github.com", "github status", lambda b=ids[i:i + 100]: gh_status(b)) for i in range(0, len(ids), 100)] + [(h, h + " status", lambda h=h: gl_status(h)) for h in fresh]
        found = list(pool.map(one, more))
    if core.CFG["github"] and not wrong and expected:
        wrong = accounts.github_problem()
        if wrong:  # the login changed halfway: nothing fetched from GitHub can be trusted
            results, found = [x for x in results if not x[1].startswith("github ")], [x for x in found if not x[1].startswith("github ")]
    with core.edit("forge.json", {}) as store:
        raw = store.setdefault("raw", {})
        errors = {"GitHub account": wrong} if wrong else {}
        if store.get("account", "") != expected:  # rows of the account this profile used before
            for name in [n for n in raw if n.split("|")[1].startswith("github ")]: del raw[name]
            store["account"] = expected
        for kind, name, rows, err in results:
            if err: errors[f"{name} {kind}"] = err  # keep the last good rows
            else: raw[f"{kind}|{name}"] = rows
        status = {}
        for host, name, rows, err in found:
            if err: errors[name] = err  # the list still works, the status is unknown
            for node, st in (rows or {}).items(): status[host, node] = st
        for source, rows in raw.items():
            for x in rows if source.startswith("prs|") else []: x["status"] = status.get((x["host"], x.get("node")), UNKNOWN)
        live = {f"{k}|{n}" for k, n, _ in jobs} | ({n for n in raw if n.split("|")[1].startswith("github ")} if wrong else set())  # keep the last good rows
        for gone in set(raw) - live: del raw[gone]
        for kind in ("prs", "issues"):
            merged = {}
            for source, rows in raw.items():
                if not source.startswith(kind + "|"): continue
                for x in rows:
                    k = x["host"] + "/" + x["key"]
                    if k in merged: merged[k]["roles"] = sorted(set(merged[k]["roles"] + x["roles"]))
                    else: merged[k] = dict(x, id=k)
            store[kind] = sorted(merged.values(), key=lambda x: x["updated"], reverse=True)
        store["errors"], store["at"] = errors, core.now()
        day = store.setdefault("daily", {})
        day[core.now()[:10]] = {"review": sum("review" in x["roles"] and not x["draft"] for x in store["prs"]), "mine": sum("mine" in x["roles"] for x in store["prs"])}
        print(json.dumps({"prs": len(store["prs"]), "issues": len(store["issues"]), "errors": errors}, ensure_ascii=False))


def find(id):
    f = core.read("forge.json", {})
    for kind in ("prs", "issues"):
        for x in f.get(kind, []):
            if id in (x["id"], x["key"]): return kind, x
    raise SystemExit(f"{id} is not in the cache; run refresh")


def comments(kind, x):
    if x["host"] == "github.com":
        wrong = accounts.github_problem()
        if wrong: raise SystemExit(wrong)
        r = core.sh(["gh", "api", f"repos/{x['repo']}/issues/{x['number']}/comments?per_page=100"], timeout=30, env=core.gh_env())
        if r.returncode: raise SystemExit(r.stderr.strip())
        rows = [{"by": c["user"]["login"], "at": c["created_at"], "text": c["body"][:1500]} for c in json.loads(r.stdout)]
    else:
        what = "merge_requests" if kind == "prs" else "issues"
        notes = gl_api(x["host"], f"projects/{x['project']}/{what}/{x['number']}/notes?per_page=30&sort=desc")
        rows = [{"by": c["author"]["username"], "at": c["created_at"], "text": c["body"][:1500]} for c in notes if not c["system"]][::-1]
    return rows[-5:]


def about(x):
    """Status lines for Rani; check names are other people's text."""
    st = x.get("status", UNKNOWN)
    out = ["Status: CI " + {"pass": "passed", "fail": "failed", "run": "running", "none": "none"}.get(st["ci"], "unknown")
           + " | conflict " + {True: "yes", False: "no"}.get(st["conflict"], "unknown")
           + " | review " + {"approved": "approved", "changes": "changes requested", "pending": "pending"}.get(st["review"], "unknown")]
    if st["ci"] == "fail":
        try: names = checks(x)
        except Exception: names = None
        out.append("Failed checks: " + (core.short(", ".join(names), 1500) or "no readable names" if names is not None else "could not fetch their names"))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("refresh").add_argument("--due", type=float, metavar="MINUTES", help="only if the data is at least this old")
    s.add_parser("list").add_argument("kind", choices=["prs", "issues"])
    s.add_parser("comments").add_argument("id")
    s.add_parser("checks").add_argument("id")
    s.add_parser("show").add_argument("id")
    a = s.add_parser("send"); a.add_argument("id"); a.add_argument("text")
    a = p.parse_args()
    if a.cmd == "refresh":
        with core.lock("fetch", wait=a.due is None) as mine:
            if mine and (a.due is None or core.due(core.read("forge.json", {}).get("at"), a.due)): refresh()
        return
    if a.cmd == "list":
        for x in core.read("forge.json", {}).get(a.kind, []): print(x["id"], ",".join(x["roles"]), x["title"], x["url"], sep=" | ")
        return
    kind, x = find(a.id)
    if a.cmd == "show": print(json.dumps(x, ensure_ascii=False, indent=1))
    elif a.cmd == "comments": print(json.dumps(comments(kind, x), ensure_ascii=False))
    elif a.cmd == "checks":
        if kind != "prs": raise SystemExit("Issues have no CI checks")
        try: print(json.dumps(checks(x), ensure_ascii=False))
        except Exception as e: raise SystemExit("Could not fetch the check names: " + " ".join(str(e).split()))
    else:
        core.to_coordinator("\n".join([f"[{'PR' if kind == 'prs' else 'Issue'} {x['key']}] {a.text}", f"Item: {x['title']} | by {x['author']} | {x['host']}",
                                       "Link: " + x["url"], *(about(x) if kind == "prs" else []), f"Full details: python3 -I scripts/forge.py show {x['id']}", core.NOTE]))
        with core.edit("sent.json", {}) as sent: sent[x["id"]] = core.now()


main()
