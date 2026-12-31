"""Adapters: outside message sources that feed the Inbox. Each adapter is one folder in adapters/ and can be added or removed."""
import argparse, datetime, importlib.util, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

DIR = os.path.join(core.ROOT, "adapters")
EMPTY = {"next": 1, "items": {}}


def names():
    return sorted(n for n in os.listdir(DIR) if os.path.exists(os.path.join(DIR, n, "adapter.json"))) if os.path.isdir(DIR) else []


def meta(name):
    if name not in names(): raise SystemExit(f"Adapter {name} does not exist. Available: {', '.join(names()) or '-'}")
    with open(os.path.join(DIR, name, "adapter.json"), encoding="utf-8") as f: return json.load(f)


def settings(name):
    return {**meta(name)["defaults"], **core.load_config()["adapters"].get(name, {})}


def module(name):
    spec = importlib.util.spec_from_file_location("adapter_" + name, os.path.join(DIR, name, "adapter.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def status():
    runs = core.read("adapters.json", {})
    return [{"name": n, "title": meta(n)["title"], "enabled": bool(settings(n).get("enabled")), "minutes": max(settings(n)["minutes"], core.CFG["mode"]["poll"]),
             **{k: runs.get(n, {}).get(k) for k in ("at", "tried", "error")}} for n in names()]


def configure(name, enabled, pairs=()):
    known = {**meta(name)["defaults"]}
    validate = enabled and getattr(module(name), "validate", None)  # optional: refuse bad settings before they are saved
    with core.edit_config() as cfg:
        mine = cfg.setdefault("adapters", {}).setdefault(name, {})
        for p in pairs:
            k, sep, v = p.partition("=")
            if not sep or k not in known: raise SystemExit(f"--set: write KEY=VALUE, where KEY is one of {', '.join(known)}")  # not echoed: may hold a secret
            if isinstance(known[k], list): v = [x.strip() for x in v.split(",") if x.strip()]
            elif isinstance(known[k], int): v = int(v)
            mine[k] = v
        mine["enabled"] = enabled
        if validate:
            try: validate({**known, **mine})
            except ValueError as e: raise SystemExit(f"{name} was not enabled: {e}")


def merge(name, title, rows):
    """Put fetched rows in the Inbox: new ones are added, answered ones closed, newer messages reopen an item."""
    made = closed = 0
    with core.edit("inbox.json", EMPTY) as store:
        mine = {i["ext"]: i for i in store["items"].values() if i.get("ext", "").startswith(name + ":")}
        for x in rows:
            ext = f"{name}:{x['key']}"
            it = mine.get(ext)
            if x["answered"]:
                if it and it["status"] == "open":
                    it["status"], it["closed_at"] = "done", core.now(); core.log(it, "done", f"answered in {title}"); closed += 1
                continue
            fresh = {"from": x["from"], "source": x["source"], "ask": x["ask"], "ext_at": x["at"],
                     "links": [{"label": f"Open in {title}", "url": x["url"]}] if x.get("url") else []}
            if not it:
                id = f"i{store['next']}"; store["next"] += 1
                it = store["items"][id] = {"id": id, "ext": ext, "title": x["title"], "type": "reply", "urgency": "normal", "context": "", "related": "",
                                           "options": [f"a: {core.CFG['name']} finds the context and drafts a reply (not sent yet)", f"b: {core.CFG['name']} explains the message and its context first", "c: No reply needed, close it"],
                                           "status": "open", "now": "", "now_at": None, "sent_at": None,
                                           "created": datetime.datetime.fromtimestamp(x["at"]).astimezone().isoformat(timespec="seconds"), **fresh}
                core.log(it, "added", "received from " + title); made += 1
            elif x["at"] > it.get("ext_at", 0) or it.get("detached"):
                it.update(fresh, title=x["title"], status="open", now="New message", now_at=core.now())
                it.pop("closed_at", None); it.pop("detached", None)
                core.log(it, "updated", "new message from " + x["from"]); made += 1
    return made, closed


def refresh(name):
    cfg, m = settings(name), meta(name)
    state = core.read("adapters.json", {}).get(name, {}).get("state", {})
    items = core.read("inbox.json", EMPTY)["items"].values()
    waiting = [i["ext"].split(":", 1)[1] for i in items if i["status"] == "open" and i.get("ext", "").startswith(name + ":")]
    error, count = None, (0, 0)
    try: count = merge(name, m["title"], module(name).fetch(cfg, state, waiting, core))
    except Exception as e: error = core.short(str(e), 200) or type(e).__name__
    with core.edit("adapters.json", {}) as runs:
        run = runs.setdefault(name, {})
        run.update(tried=core.now(), error=error)
        if not error: run.update(at=run["tried"], state=state)
    print(json.dumps({"adapter": name, "new": count[0], "closed": count[1], "error": error}, ensure_ascii=False))
    return error


def detach(name):
    with core.edit("inbox.json", EMPTY) as store:
        for it in store["items"].values():
            if it["status"] == "open" and it.get("ext", "").startswith(name + ":"):
                it.update(status="dropped", closed_at=core.now(), detached=True); core.log(it, "dropped", "adapter disabled")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("list"); s.add_parser("guide", help="how Rani uses the enabled adapters")
    a = s.add_parser("refresh"); a.add_argument("name", nargs="?"); a.add_argument("--due", action="store_true", help="only those that are due")
    a = s.add_parser("enable"); a.add_argument("name"); a.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    for c in ("disable", "check"): s.add_parser(c).add_argument("name")
    a = p.parse_args()
    if a.cmd == "list":
        for x in status(): print(x["name"], "enabled" if x["enabled"] else "disabled", x["error"] or x["at"] or "never fetched", sep=" | ")
    elif a.cmd == "guide":
        on = [x["name"] for x in status() if x["enabled"]]
        for n in on:
            with open(os.path.join(DIR, n, "GUIDE.md"), encoding="utf-8") as f: print(f.read())
        if not on: print("No adapter is enabled.")
    elif a.cmd == "refresh":
        bad = []
        with core.lock("fetch", wait=not a.due) as mine:
            if not mine: return  # the board or the notify job is fetching right now
            for x in status():
                if a.name and x["name"] != a.name or not x["enabled"]: continue
                if a.due and not core.due(x["tried"], x["minutes"]): continue
                err = refresh(x["name"])
                if err: bad.append(f"{x['title']}: {err}")
        if bad: raise SystemExit("; ".join(bad))
    elif a.cmd == "check":
        try: print(module(a.name).check(settings(a.name), core))
        except Exception as e: raise SystemExit("Not ready: " + str(e))
    elif a.cmd == "enable": configure(a.name, True, a.set); print(a.name, "enabled")
    else: configure(a.name, False); detach(a.name); print(a.name, "disabled; its Inbox items are closed, its settings are kept")


if __name__ == "__main__":
    main()
