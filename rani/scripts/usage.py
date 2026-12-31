"""Claude Code status line: records each session's cost, context, and limits for the board, then prints the status line."""
import datetime, glob, json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core


def owner(d):
    """The folder of the profile this session belongs to, or None for a Claude folder that no profile uses. Profiles can share one settings.json, so this script may run for any of them."""
    every, sid = core.everyone(), d.get("session_id")
    if len(every) < 2: return core.ROOT
    for p, _ in every:
        try: items = core.read("tracker.json", {"items": {}}, p["root"])["items"].values()
        except ValueError: continue
        if any(sid in ((i.get("worker") or {}).get("session"), *(i.get("worker") or {}).get("past", [])) for i in items): return p["root"]
    real = lambda x: os.path.realpath(os.path.expanduser(x))
    here = real(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude")
    mine = [(p, cfg) for p, cfg in every if real(cfg["account"]["claude_dir"] or "~/.claude") == here]
    if not mine: return None
    if len(mine) == 1: return mine[0][0]["root"]
    cwd = real((d.get("workspace") or {}).get("current_dir") or d.get("cwd") or "/") + os.sep
    return next((p["root"] for p, cfg in mine if any(cwd.startswith(real(x) + os.sep) for x in (p["root"], *cfg["repo_roots"]))), mine[0][0]["root"])


def email():
    """Who is logged in, so quota read under another account is not taken for this profile's."""
    folder = os.environ.get("CLAUDE_CONFIG_DIR")
    try:
        with open(os.path.join(folder, ".claude.json") if folder else os.path.expanduser("~/.claude.json"), encoding="utf-8") as f: return (json.load(f).get("oauthAccount") or {}).get("emailAddress")
    except (OSError, ValueError, AttributeError): return None


def record(d):
    sid = d.get("session_id") or ""
    if not re.fullmatch(r"[\w-]+", sid): return
    root = owner(d)
    if not root: return
    folder, day = core.path("usage", root), datetime.date.today().isoformat()
    os.makedirs(folder, exist_ok=True)
    name, cost = os.path.join("usage", f"{day}_{sid}.json"), (d.get("cost") or {}).get("total_cost_usd") or 0
    ctx = d.get("context_window") or {}
    use = ctx.get("current_usage") or {}
    old = core.read(name, None, root)
    # `start` marks what a session had already spent when it was first seen.
    start = old.get("start") if old else None if glob.glob(os.path.join(folder, f"*_{sid}.json")) else cost
    core.write(name, {"session": sid, "day": day, "at": core.now(), "start": start, "cost": cost, "cwd": (d.get("workspace") or {}).get("current_dir") or d.get("cwd"),
                      "model": (d.get("model") or {}).get("display_name"), "ctx_pct": ctx.get("used_percentage"), "ctx_size": ctx.get("context_window_size"),
                      "ctx_tokens": sum(use.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")), "limits": d.get("rate_limits"), "account": email()}, root)


def main():
    raw = sys.stdin.buffer.read()
    try: d = json.loads(raw)
    except ValueError: d = {}
    try: record(d)
    except Exception: pass  # the status line must never break
    if len(sys.argv) > 2 and sys.argv[1] == "--then":
        r = subprocess.run(["/bin/sh", "-c", sys.argv[2]], input=raw, capture_output=True)
        sys.stdout.buffer.write(r.stdout); raise SystemExit(r.returncode)
    folder = os.path.basename((d.get("workspace") or {}).get("current_dir") or d.get("cwd") or "")
    pct, cost = (d.get("context_window") or {}).get("used_percentage") or 0, (d.get("cost") or {}).get("total_cost_usd") or 0
    print(" | ".join([folder, (d.get("model") or {}).get("display_name") or "", f"{pct:.0f}%", f"${cost:.2f}"]))


main()
