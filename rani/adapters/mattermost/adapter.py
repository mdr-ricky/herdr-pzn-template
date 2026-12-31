"""Mattermost through the mattermost-agent CLI. Read-only; that CLI keeps the login and token, not this file."""
import json, os, re, shlex, shutil

MAX_READS = 6  # each call can start a headless browser


def program(cfg):
    """The CLI: one program, without arguments."""
    command = cfg["command"].strip()
    words = [command] if os.path.isfile(command) else shlex.split(command)
    found = shutil.which(os.path.expanduser(words[0])) if len(words) == 1 else None
    if not found: raise ValueError("command must be one program that exists, without arguments, e.g. /usr/local/bin/mattermost")
    return found


def validate(cfg):
    if cfg["command"] != "mattermost": program(cfg)  # the usual name may be installed later; `check` tells


def call(core, cfg, *args):
    r = core.sh([program(cfg), "--json", *args], timeout=75)
    try: return json.loads(r.stdout)
    except ValueError: raise RuntimeError(f"mattermost {args[0]}: " + core.short(r.stderr or r.stdout or "no answer", 160))


def title(core, text):
    line = next((l for l in (re.sub(r"[*_`#>]+|@[\w.-]+", " ", l).strip(" ,.:-") for l in text.splitlines()) if l), "")
    return core.short(line, 90)


def url(cfg, post):
    return f"{cfg['url'].rstrip('/')}/_redirect/pl/{post}" if cfg["url"].startswith(("https://", "http://")) else ""


def fetch(cfg, state, waiting, core):
    unread = {c["channelId"]: c for c in call(core, cfg, "unread")["channels"]}
    skip = set(cfg["ignore_users"])
    rows = []

    threads = {}
    for m in call(core, cfg, "mentions", "--since", cfg["since"])["mentions"]:
        if m["username"] not in skip: threads.setdefault(m.get("rootId") or m["id"], []).append(m)
    names = state.setdefault("channels", {})
    names.update({k: c["displayName"] for k, c in unread.items() if c["type"] in ("O", "P")})
    for root, posts in threads.items():
        last = max(posts, key=lambda m: m["createAt"])
        where = names.get(last["channelId"])
        rows.append({"key": "thread-" + root, "title": f"{last['username']}: {title(core, last['message']) or 'mentioned you'}", "from": last["username"],
                     "source": "Mattermost" + (f" · {where}" if where else ""), "ask": last["message"][:1500], "url": url(cfg, last["id"]),
                     "at": last["createAt"] / 1000, "answered": last["hasReplied"]})

    # DMs: the unread ones, and those still open in the Inbox, to see whether they were answered.
    me = state.get("me")
    if not me:
        who = call(core, cfg, "whoami"); me = state["me"] = who.get("id") or who["user"]["id"]
    users = state.setdefault("users", {})
    dms = [k for k, c in unread.items() if c["type"] in ("D", "G") and c["mentionCount"]]
    dms += [k[3:] for k in waiting if k.startswith("dm-") and k[3:] not in dms]
    for channel in dms[:MAX_READS]:
        posts = sorted((p for p in call(core, cfg, "read", channel, "--limit", "15")["messages"] if not p.get("deleteAt") and not p.get("type", "").startswith("system_")), key=lambda p: p["createAt"])
        if not posts: continue
        new = []
        for p in reversed(posts):
            if p["userId"] == me: break
            new.insert(0, p)
        last = posts[-1]
        who = users.get(last["userId"])
        if new and not who:
            u = call(core, cfg, "user", last["userId"]); who = users[last["userId"]] = u.get("username") or u["user"]["username"]
        if who in skip: continue
        rows.append({"key": "dm-" + channel, "title": f"{who}: {title(core, last['message']) or 'sent an attachment'}", "from": who, "source": "Mattermost · DM",
                     "ask": "\n".join(p["message"] for p in new[-5:])[:1500], "url": url(cfg, last["id"]), "at": last["createAt"] / 1000, "answered": not new})
    return rows


def check(cfg, core):
    who = call(core, cfg, "whoami")
    return "Mattermost is ready, logged in as " + (who.get("username") or who.get("user", {}).get("username") or "?")
