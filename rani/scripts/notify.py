"""Notifications for things that need the user: new messages, decisions, worker permissions, and PR reviews. Off by default."""
import argparse, datetime, hashlib, os, plistlib, re, shutil, socket, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts, core, adapter

MAC = sys.platform == "darwin"
HOME = os.path.expanduser("~")
LABEL = "rani.notify." + hashlib.sha256(f"{HOME}\n{os.path.realpath(core.ROOT)}".encode()).hexdigest()[:10]  # one per install
PLIST = os.path.join(HOME, "Library", "LaunchAgents", LABEL + ".plist")
DOMAIN = f"gui/{os.getuid()}"
STATE = "notify.json"
SHOW = ("on run argv", "display notification (item 2 of argv) with title (item 1 of argv)", "end run")
PR_GONE = 3600  # GitHub search can drop a PR for a moment; only one gone this long counts as asked again


def settings():
    cfg = core.load_config()["notify"]
    if type(cfg["minutes"]) is not int or cfg["minutes"] < 1: raise SystemExit("notify.minutes must be a whole number, at least 1")
    quiet(cfg["quiet_hours"])
    return cfg


def quiet(hours):
    if not hours: return False
    m = re.fullmatch(r"((?:[01]\d|2[0-3]):[0-5]\d)-((?:[01]\d|2[0-3]):[0-5]\d)", str(hours))
    if not m: raise SystemExit("notify.quiet_hours must look like 22:00-07:00, or be empty")
    start, end, now = *m.groups(), datetime.datetime.now().strftime("%H:%M")
    return start <= now < end if start <= end else now >= start or now < end


def deliver(body):
    title = core.title()
    r = core.sh(["osascript", *(x for line in SHOW for x in ("-e", line)), "--", title, body] if MAC else ["notify-send", "--", title, body])
    return core.short(r.stderr or "failed", 200) if r.returncode else None


def has_forge(): return bool(core.CFG["github"] or core.CFG["gitlab_hosts"])


def fetch(minutes):
    """Fetch what is due, one after the other. Both scripts skip when the board is already fetching."""
    jobs = []
    if any(x["enabled"] and core.due(x["tried"], x["minutes"]) for x in adapter.status()): jobs.append(("adapter", "--due"))
    if has_forge() and core.due(core.read("forge.json", {}).get("at"), minutes): jobs.append(("forge", "--due", str(minutes)))
    errors = {}
    for name, *args in jobs:
        r = core.sh([sys.executable, "-I", os.path.join(core.ROOT, "scripts", name + ".py"), "refresh", *args], timeout=240)
        if r.returncode: errors[name] = core.short((r.stderr.strip().splitlines() or ["failed"])[-1], 200)
    return errors


def blocked():
    # hc starts a core when none runs, and it would keep this job's bare environment. So look for its socket first.
    where = os.environ.get("HC_SOCKET") or os.path.join(HOME, ".local/state/herdr-core/default/default.sock")
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(3)
        try: s.connect(where)
        except OSError: raise SystemExit("Herdr is not running")
    prefix = core.CFG["space"] + " / w-"
    return {t["address"]: t["where"][len(prefix):] for t in core.terminals()
            if t.get("state") == "live" and t.get("status") == "blocked" and (t.get("where") or "").startswith(prefix)}


def look(errors):
    """What needs the owner now: {source: (text, {event key: name})}. None instead of events = could not look."""
    out = {}
    for x in adapter.status():
        if not x["enabled"]: continue
        if x["error"]: errors[x["title"]] = x["error"]
        if not x["at"]: continue  # never fetched
        items = core.read("inbox.json", adapter.EMPTY)["items"].values()
        out["inbox:" + x["name"]] = ("{n} new message{s} in " + x["title"],
                                     {f"{i['id']}@{i['ext_at']}": i["id"] for i in items if i["status"] == "open" and i.get("ext", "").startswith(x["name"] + ":")})
    tracker = core.read("tracker.json", {"items": {}})["items"].values()
    out["decision"] = ("{who} {need} a decision", {i["id"] + ":" + hashlib.sha256(i["decision"].encode()).hexdigest()[:8]: i["id"] for i in tracker if i["status"] == "needs_decision"})
    wrong = accounts.refresh(core.load_config()["notify"]["minutes"])
    out["account"] = ("Check {who}: see the Board", {k + ":" + hashlib.sha256(v.encode()).hexdigest()[:8]: k for k, v in wrong.items() if not v.startswith(accounts.UNSURE)})
    try: out["blocked"] = ("{who} {need} permission", blocked())
    except (SystemExit, Exception) as e: out["blocked"] = ("", None); errors["Herdr"] = core.short(str(e), 200)
    if has_forge():
        forge = core.read("forge.json", {})
        errors.update(forge.get("errors", {}))
        for name, rows in forge.get("raw", {}).items():
            if name.startswith("prs|") and name.endswith(" review"):
                out[name] = ("{n} PR{s} waiting for review", {x["host"] + "/" + x["key"]: x["key"] for x in rows if not x["draft"]})
    return out


def check(cfg, st):
    first = "seen" not in st
    if not first and quiet(cfg["quiet_hours"]): return  # what is still open afterwards is new then
    errors = st["errors"] = fetch(cfg["minutes"])
    now, old, seen, fresh = time.time(), st.get("seen", {}), {}, {}
    for source, (text, events) in look(errors).items():
        # A source seen for the first time only sets its baseline: just enabled, or its first fetch that worked.
        before = old.get(source)
        if events is None: seen[source] = before or {}; continue
        if before is not None: fresh.setdefault(text, []).extend(name for key, name in events.items() if key not in before)
        kept = {k: t for k, t in (before or {}).items() if source.startswith("prs|") and now - t < PR_GONE}
        seen[source] = {**kept, **dict.fromkeys(events, now)}
    body = " · ".join(text.format(n=len(names), s="" if len(names) == 1 else "s", need="needs" if len(names) == 1 else "need", who=("" if text.startswith("Check") else "Worker " if len(names) == 1 else "Workers ") + ", ".join(core.short(n, 40) for n in names) if len(names) < 4 else f"{len(names)} workers")
                      for text, names in fresh.items() if names)
    if body:
        failed = deliver(body)
        if failed: errors["notification"] = failed; return  # not marked as seen, so the next run tries again
        st["sent"] = {"at": core.now(), "text": body}
    st["seen"] = seen


def run():
    if not core.CFG["notify"]["enabled"]: return
    with core.lock("notify", wait=False) as mine:
        if not mine: return
        st = core.read(STATE, {})
        try: check(settings(), st)
        except (SystemExit, Exception) as e: st["errors"] = {"notify": core.short(str(e), 200) or type(e).__name__}
        st["at"] = core.now()
        core.write(STATE, st)


def loaded(): return core.sh(["launchctl", "print", f"{DOMAIN}/{LABEL}"]).returncode == 0


def unload():
    for _ in range(20):
        if not loaded(): return
        core.sh(["launchctl", "bootout", f"{DOMAIN}/{LABEL}"]); time.sleep(0.25)  # it can finish a little later
    raise SystemExit(f"launchd has not released {LABEL} yet. Try again: notify.py disable")


def configure(**values):
    with core.edit_config() as cfg: cfg["notify"] = {**(cfg.get("notify") or {}), **values}


def enable(minutes, hours):
    if not MAC: raise SystemExit("The background service is only supported on macOS so far. On Linux: set notify.enabled = true in config.json, then run `notify.py run` regularly from your own cron job or systemd timer.")
    before = core.load_config()["notify"]
    values = {k: v for k, v in (("minutes", minutes), ("quiet_hours", hours)) if v is not None}
    configure(**values)
    try: cfg = settings()
    except SystemExit: configure(**{k: before[k] for k in values}); raise
    if before["enabled"]: unload()
    elif os.path.exists(core.path(STATE)): os.remove(core.path(STATE))  # old events are not news: start from a new baseline
    configure(enabled=True)
    # launchd's own PATH misses gh, glab, hc and the adapters' tools.
    dirs = dict.fromkeys([*os.environ.get("PATH", "").split(os.pathsep), os.path.join(HOME, ".local/bin"), "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    with open(PLIST, "wb") as f:
        plistlib.dump({"Label": LABEL, "ProgramArguments": [shutil.which("python3") or sys.executable, "-I", os.path.join(core.ROOT, "scripts", "notify.py"), "run"],
                       "StartInterval": cfg["minutes"] * 60, "RunAtLoad": True, "Nice": 10,  # not ProcessType Background: that slows adapters which start a browser until they time out
                       "EnvironmentVariables": {"PATH": os.pathsep.join(d for d in dirs if os.path.isabs(d) and os.path.isdir(d)), "LANG": "en_US.UTF-8"}}, f)
    r = core.sh(["launchctl", "bootstrap", DOMAIN, PLIST])
    if r.returncode:
        os.remove(PLIST); configure(enabled=False)
        raise SystemExit("launchd refused: " + core.short(r.stderr or r.stdout, 200))
    print(f"Notifications are on, checked every {cfg['minutes']} min" + (f", quiet {cfg['quiet_hours']}" if cfg["quiet_hours"] else "") + ". Try: notify.py test")


def disable():
    if core.CFG["notify"]["enabled"]: configure(enabled=False)
    if os.path.exists(PLIST): unload(); os.remove(PLIST)
    print("Notifications are off")


def status():
    cfg, st = core.load_config()["notify"], core.read(STATE, {})
    on = os.path.exists(PLIST) and loaded()
    print("Notifications:", "on" if cfg["enabled"] else "off", f"| every {cfg['minutes']} min | quiet hours {cfg['quiet_hours'] or '-'}")
    print("Background service:", f"running ({LABEL})" if on else "not running")
    if on:
        with open(PLIST, "rb") as f: every = plistlib.load(f)["StartInterval"]
        if every != cfg["minutes"] * 60: print("The interval in the config changed. Run again: notify.py enable")
    print("Last checked:", st.get("at", "never"))
    if st.get("sent"): print("Last sent:", st["sent"]["at"], "|", st["sent"]["text"])
    for name, text in st.get("errors", {}).items(): print("Failed:", name, "|", text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("run", help="check once; this is what the background service runs")
    a = s.add_parser("enable", help="turn on the background service"); a.add_argument("--minutes", type=int); a.add_argument("--quiet-hours", metavar="22:00-07:00", help="'' to clear")
    s.add_parser("disable"); s.add_parser("status"); s.add_parser("test", help="send one sample notification")
    a = p.parse_args()
    if a.cmd == "enable": enable(a.minutes, a.quiet_hours)
    elif a.cmd == "test":
        failed = deliver("Notifications work")
        if failed: raise SystemExit("Notification failed: " + failed)
        print("Sent. If it doesn't appear, allow notifications for Script Editor in System Settings." if MAC else "Sent")
    else: {"run": run, "disable": disable, "status": status}[a.cmd]()


if __name__ == "__main__":
    main()
