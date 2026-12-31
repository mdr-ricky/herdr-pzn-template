"""Collect all data into data/snapshot.json for the Herdr board."""
import collections, datetime, glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core, adapter

DAYS = 60


def lines(name):
    try:
        with open(core.path(name), encoding="utf-8") as f: return [json.loads(l) for l in f if l.strip()]
    except FileNotFoundError: return []


def main():
    today = datetime.date.today()
    first = (today - datetime.timedelta(days=DAYS)).isoformat()
    stats = collections.defaultdict(lambda: collections.Counter())
    inbox = core.read("inbox.json", {"items": {}})["items"].values()
    items = core.read("tracker.json", {"items": {}})["items"].values()
    forge = core.read("forge.json", {})

    # One file per session and day; cost in it is the session's running total.
    sessions = collections.defaultdict(list)
    for f in glob.glob(core.path("usage/*.json")):
        try: u = json.load(open(f, encoding="utf-8"))
        except ValueError: continue
        sessions[u["session"]].append(u)
    use, latest, expected = {}, None, core.CFG["account"]["claude_email"].lower()
    for sid, days in sessions.items():
        days.sort(key=lambda u: u["day"])
        before = days[0].get("start") or 0
        for u in days:
            cost = max(0, (u["cost"] or 0) - before)
            before = u["cost"] or 0
            if u["day"] >= first: stats[u["day"]]["cost"] += cost
            # quota read while another account was logged in says nothing about this one
            if (not expected or (u.get("account") or expected).lower() == expected) and (latest is None or u["at"] > latest["at"]): latest = u
        last = days[-1]
        use[sid] = {k: last.get(k) for k in ("cost", "ctx_pct", "ctx_tokens", "ctx_size", "model", "at", "cwd")}
        use[sid]["today"] = cost if last["day"] == today.isoformat() else 0

    for it in inbox:
        stats[it["created"][:10]]["inbox_in"] += 1
        if it["status"] == "done": stats[it["closed_at"][:10]]["inbox_done"] += 1
    out = []
    for it in items:
        stats[it["created"][:10]]["items_in"] += 1
        if it["status"] == "done": stats[it["closed_at"][:10]]["items_done"] += 1
        for h in it.get("history", []):
            if h["ev"] == "worker": stats[h["at"][:10]]["workers"] += 1
        it = dict(it, history=it.get("history", [])[:40])
        w = it.get("worker")
        if w:
            # A /login can copy a session under a new id. The copy starts with the old one's cost, which counts once.
            chain = [sid for sid in (*w.get("past", []), w["session"]) if sid in use]
            it["usage"] = {**use[chain[-1]], "today": sum(use[sid]["today"] for sid in chain),
                           "cost": sum((use[sid]["cost"] or 0) - ((sessions[sid][0].get("start") or 0) if n else 0) for n, sid in enumerate(chain))} if chain else None
            if it["status"] not in ("done", "dropped") and os.path.isdir(w["worktree"]):
                r = core.sh(["git", "-C", w["worktree"], "status", "--porcelain=v2", "--branch"], timeout=8).stdout.splitlines()
                ab = next((l.split()[2:] for l in r if l.startswith("# branch.ab")), None)
                it["git"] = {"dirty": sum(not l.startswith("#") for l in r), "ahead": int(ab[0]) if ab else None, "behind": -int(ab[1]) if ab else None,
                             "branch": next((l.split()[2] for l in r if l.startswith("# branch.head")), "")}
        out.append(it)
    asks = lines("izin.jsonl")
    for x in asks: stats[x["at"][:10]]["izin"] += 1
    closed = sorted((i for i in inbox if i["status"] != "open"), key=lambda i: i["updated"], reverse=True)[:30]
    prs, issues = forge.get("prs", []), forge.get("issues", [])
    per = collections.Counter(x["repo"].split("/")[-1] for x in issues)
    core.write("snapshot.json", {
        "at": core.now(), "config": core.CFG, "accounts": core.read("accounts.json", {}).get("problems", {}), "inbox": sorted((i for i in inbox if i["status"] == "open"), key=lambda i: i["created"], reverse=True), "inbox_closed": closed,
        "items": sorted(out, key=lambda i: i["updated"], reverse=True), "stats": stats, "usage": use, "limits": (latest or {}).get("limits"),
        "izin": asks[-20:], "adapters": adapter.status(), "sent": core.read("sent.json", {}),
        "forge": {"at": forge.get("at"), "review": sum("review" in x["roles"] and not x["draft"] for x in prs), "mine": sum("mine" in x["roles"] for x in prs),
                  "issues": len(issues), "assigned": sum("assigned" in x["roles"] for x in issues), "repos": per.most_common(5), "errors": forge.get("errors", {}),
                  "daily": forge.get("daily", {})}})


main()
