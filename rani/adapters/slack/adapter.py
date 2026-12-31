"""Slack through the Web API. Read-only; the token comes from token_command on every run and is never stored or printed."""
import datetime, html, json, re, shlex, sys, time, urllib.error, urllib.parse, urllib.request

API = "https://slack.com/api/"
READS = {"auth.test", "search.messages", "conversations.history", "conversations.replies"}  # nothing here can write
MAX_READS = 15  # conversations opened per refresh; the rest wait for the next one, longest unchecked first
GONE = {"channel_not_found", "thread_not_found", "not_in_channel"}
TALK = {None, "file_share", "me_message", "thread_broadcast"}  # other subtypes are system messages
STORED = {"darwin": "security find-generic-password -s rani-slack -w"}


class Failed(RuntimeError):
    def __init__(self, method, code, more=""):
        super().__init__(f"slack {method}: {code}{more}"); self.code = code


class Limited(Exception):
    def __init__(self, wait): super().__init__(f"Slack asked for a {wait}-second pause, try again later"); self.wait = wait


class Stay(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the token to another address, so it is an error."""
    def redirect_request(self, *_a): return None


OPENER = urllib.request.build_opener(Stay)


def validate(cfg):
    if re.search(r"xox[abcdeprs][-.]|xapp-", json.dumps(cfg), re.I):
        raise ValueError("there is a Slack token in the settings. Tokens must not be written in the config: delete it there, revoke it in Slack, then store a new one through token_command (see GUIDE.md)")


def token(cfg, core):
    validate(cfg)
    cmd = cfg["token_command"] or STORED.get(sys.platform, "secret-tool lookup service rani-slack")
    r = core.sh(cmd if isinstance(cmd, list) else shlex.split(cmd))
    # Neither the output nor the error text of that command is ever shown.
    if r.returncode or not r.stdout.strip(): raise RuntimeError("token_command returned no token. Store the token first, GUIDE.md shows how")
    if not re.fullmatch(r"(xoxe\.)?xoxp-[A-Za-z0-9-]+", r.stdout.strip()): raise RuntimeError("token_command must print only the User OAuth Token (starts with xoxp-), not a bot token or other text")
    return r.stdout.strip()


def seconds(headers):
    v = headers.get("Retry-After") or ""
    return int(v) if v.isdigit() else 60


def call(key, method, **args):
    if method not in READS: raise ValueError("slack: read-only")
    req = urllib.request.Request(API + method + "?" + urllib.parse.urlencode(args), headers={"Authorization": "Bearer " + key})
    try:
        with OPENER.open(req, timeout=10) as r: data, headers = json.loads(r.read()), r.headers
    except urllib.error.HTTPError as e:
        e.close()
        if e.code == 429: raise Limited(seconds(e.headers)) from None
        raise Failed(method, f"HTTP {e.code}") from None
    except OSError as e: raise Failed(method, "not connected", f" ({getattr(e, 'reason', None) or type(e).__name__})") from None
    except ValueError: raise Failed(method, "unreadable answer") from None
    if data.get("ok"): return data
    code = re.sub(r"[^\w.-]", " ", str(data.get("error")))[:60]
    if code == "ratelimited": raise Limited(seconds(headers))
    raise Failed(method, code, f" (needs scope {re.sub(r'[^a-z:,.]', '', str(data['needed']))[:80]})" if data.get("needed") else "")


def search(key, cfg, me):
    """Messages from others in the window: those naming the owner, and all DMs. Newest first."""
    m = re.fullmatch(r"(\d{1,4})([hd])", cfg["since"])
    if not m: raise ValueError("since: write it like 24h or 3d")
    start = time.time() - int(m[1]) * (3600 if m[2] == "h" else 86400)
    day = datetime.date.fromtimestamp(start) - datetime.timedelta(days=2)  # after: is by day and excludes that day; exact cut below
    found = {}
    for q in (f"<@{me}>", f"is:dm -from:<@{me}>"):
        for x in call(key, "search.messages", query=f"{q} after:{day}", sort="timestamp", count=100)["messages"]["matches"]:
            dm = x["channel"]["id"].startswith("D") or bool(x["channel"].get("is_mpim"))
            if x.get("user") == me or float(x["ts"]) < start or not (dm or f"<@{me}" in x["text"]): continue
            if {x.get("user"), x.get("username")} & set(cfg["ignore_users"]): continue
            root = urllib.parse.parse_qs(urllib.parse.urlparse(x.get("permalink") or "").query).get("thread_ts", [x["ts"]])[0]
            found[x["channel"]["id"], x["ts"]] = {**x, "dm": dm, "root": root}
    return sorted(found.values(), key=lambda x: -float(x["ts"]))


def plain(text, users):
    text = re.sub(r"<@(\w+)(?:\|([^>]*))?>", lambda m: "@" + (m[2] or users.get(m[1]) or "someone"), text or "")
    text = re.sub(r"<[#!]([^>|]*)(?:\|([^>]*))?>", lambda m: m[2] or m[1], text)
    return html.unescape(re.sub(r"<([^>|]+)(?:\|([^>]*))?>", lambda m: f"{m[2]} ({m[1]})" if m[2] else m[1], text))


def title(core, text, users):
    text = re.sub(r"[*_`~]+", " ", plain(re.sub(r"<@[^>]*>", " ", text or ""), users))
    return core.short(next((l for l in (l.strip(" ,.:->") for l in text.splitlines()) if l), ""), 90)


def fetch(cfg, state, waiting, core):
    rows = []
    if time.time() < state.get("until", 0): return rows
    key = token(cfg, core)
    try: collect(key, cfg, state, waiting, core, rows)
    except Limited as e: state["until"] = time.time() + e.wait  # what was read so far still counts
    return rows


def collect(key, cfg, state, waiting, core, rows):
    me = call(key, "auth.test")["user_id"]
    users, todo = state.setdefault("users", {}), {}
    for x in search(key, cfg, me):
        if x.get("user") and x.get("username"): users.setdefault(x["user"], x["username"])
        c = x["channel"]["id"]
        todo.setdefault(f"dm-{c}" if x["dm"] and x["root"] == x["ts"] else f"thread-{c}-{x['root']}", x)
    for k in waiting: todo.setdefault(k, None)
    # per conversation: when it was last read, and the message that waits for an answer
    old = state.get("seen", {})
    seen = state["seen"] = {k: [old.get(k, [0])[0], x["ts"] if x else old.get(k, [0, k.rsplit("-", 1)[1]])[1]] for k, x in todo.items()}
    for k in sorted(todo, key=lambda k: seen[k][0])[:MAX_READS]:
        x, (kind, c, *root) = todo[k], k.split("-")
        try: posts = call(key, "conversations.replies", channel=c, ts=root[0], oldest=seen[k][1], inclusive="true", limit=200)["messages"] if root else call(key, "conversations.history", channel=c, limit=15)["messages"]
        except Failed as e:
            if e.code not in GONE: raise
            posts = None
        seen[k][0] = time.time()
        if posts is None: continue
        if kind == "thread":
            answered = any(p.get("user") == me and float(p["ts"]) > float(seen[k][1]) for p in posts)
            if x and x["dm"] and any(p["ts"] == x["ts"] and p.get("bot_id") for p in posts): continue  # app notices need no reply
            new = [x]
        else:
            new, answered = [], False
            for p in sorted(posts, key=lambda p: -float(p["ts"])):
                if p.get("subtype") not in TALK: continue
                if p.get("user") == me or me in p.get("reply_users", ()): answered = not new; break
                if not p.get("bot_id") and not {p.get("user"), users.get(p.get("user"))} & set(cfg["ignore_users"]): new.insert(0, p)
            if not new and not answered: continue
        if answered: rows.append({"key": k, "answered": True}); continue
        if not x: continue  # still open, nothing newer to show
        last = new[-1]
        who = users.get(last.get("user")) or last.get("username") or "someone"
        url = x.get("permalink") or ""
        rows.append({"key": k, "title": f"{who}: {title(core, last.get('text'), users) or ('sent an attachment' if x['dm'] else 'mentioned you')}", "from": who,
                     "source": "Slack · DM" if x["dm"] else f"Slack · #{x['channel'].get('name') or '?'}", "ask": "\n".join(plain(p.get("text"), users) for p in new[-5:])[:1500],
                     "url": url if url.startswith("https://") else "", "at": float(last["ts"]), "answered": False})


def check(cfg, core):
    key = token(cfg, core)
    who = call(key, "auth.test")
    found = search(key, cfg, who["user_id"]); dms = sum(x["dm"] for x in found); mentions = len(found) - dms
    return f"Slack is ready, logged in as {who.get('user', '?')} at {who.get('team', '?')}. Last {cfg['since']}: {mentions} mention{'' if mentions == 1 else 's'}, {dms} DM{'' if dms == 1 else 's'}."
