"""The Boss's Inbox: things to answer, review, decide, or do."""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

EMPTY = {"next": 1, "items": {}}
TYPES = ["todo", "decision", "review", "reply"]
URGENCY = ["normal", "today", "urgent"]


def link(value):
    label, sep, url = value.rpartition("=http")
    url = "http" + url if sep else value
    if not url.startswith(("http://", "https://")):
        raise argparse.ArgumentTypeError("link must be 'Label=https://...'")
    return {"label": label or url, "url": url}


def get(store, id):
    if id not in store["items"]:
        raise SystemExit(f"Inbox {id} does not exist")
    return store["items"][id]


def message(it, head):
    out = [f"[Inbox {it['id']}] {head}",
           f"Item: {it['title']} | {it['type']}, {it['urgency']} | from {it['from']} | source {it['source']}"]
    if it.get("ask"): out.append("Asked: " + it["ask"])
    if it.get("options"): out.append("Options: " + " / ".join(it["options"]))
    if it.get("links"): out.append("Links: " + " · ".join(f"{l['label']} {l['url']}" for l in it["links"]))
    if it.get("related"): out.append("Related: " + it["related"])
    out += [f"Full details: python3 -I scripts/inbox.py show {it['id']}", core.NOTE]
    return "\n".join(out)


def fields(p):
    p.add_argument("--type", choices=TYPES)
    p.add_argument("--urgency", choices=URGENCY)
    p.add_argument("--from", dest="from_")
    p.add_argument("--source")
    p.add_argument("--ask")
    p.add_argument("--context")
    p.add_argument("--related", help="tracker item id")
    p.add_argument("--option", action="append", help="repeatable, e.g. 'a: do it now'")
    p.add_argument("--link", action="append", type=link, help="'Label=https://...', repeatable")


def apply(it, a):
    changed = []
    for arg, key in [("type", "type"), ("urgency", "urgency"), ("from_", "from"), ("source", "source"),
                     ("ask", "ask"), ("context", "context"), ("related", "related"),
                     ("option", "options"), ("link", "links")]:
        v = getattr(a, arg)
        if v is not None:
            it[key] = v
            changed.append(key)
    return changed


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("add"); a.add_argument("title"); fields(a)
    a = s.add_parser("capture", help="quick note from the Boss, then ask Rani to complete it")
    a.add_argument("title"); a.add_argument("--urgent", action="store_true"); a.add_argument("--note-only", action="store_true")
    a = s.add_parser("update"); a.add_argument("id"); a.add_argument("--title"); a.add_argument("--now", help="current status"); fields(a)
    for name in ("show", "done", "drop"):
        s.add_parser(name).add_argument("id")
    a = s.add_parser("send", help="send the Boss's message about this item to Rani"); a.add_argument("id"); a.add_argument("text"); a.add_argument("--choice", action="store_true")
    s.add_parser("list")
    a = p.parse_args()

    if a.cmd == "list":
        for it in core.read("inbox.json", EMPTY)["items"].values():
            if it["status"] == "open":
                print(it["id"], it["type"], it["urgency"], it["title"], sep=" | ")
        return
    if a.cmd == "show":
        print(json.dumps(get(core.read("inbox.json", EMPTY), a.id), ensure_ascii=False, indent=1))
        return
    if a.cmd == "send":
        it = get(core.read("inbox.json", EMPTY), a.id)
        head = ("choose: " if a.choice else "") + a.text
        core.to_coordinator(message(it, head))
        with core.edit("inbox.json", EMPTY) as store:
            it = get(store, a.id)
            it["sent_at"] = core.now()
            core.log(it, "sent", f"sent to {core.CFG['name']}: " + core.short(head, 160))
        return

    with core.edit("inbox.json", EMPTY) as store:
        if a.cmd in ("add", "capture"):
            id = f"i{store['next']}"
            store["next"] += 1
            it = store["items"][id] = {
                "id": id, "title": a.title, "type": "todo", "urgency": "normal", "from": core.CFG["coordinator"],
                "source": core.CFG["name"], "ask": "", "context": "", "options": [], "links": [], "related": "",
                "status": "open", "now": "", "now_at": None, "sent_at": None, "created": core.now()}
            if a.cmd == "add":
                apply(it, a)
            else:
                it.update({"from": core.CFG["boss"], "source": "Chat · Herdr · Quick Capture", "urgency": "urgent" if a.urgent else "normal"})
            core.log(it, "added", "added")
        else:
            it = get(store, a.id)
            if a.cmd == "update":
                changed = apply(it, a)
                if a.title: it["title"] = a.title; changed.append("title")
                if a.now is not None: it["now"], it["now_at"] = a.now, core.now(); core.log(it, "now", a.now)
                if changed: core.log(it, "updated", "updated " + ", ".join(changed))
            else:
                it["status"] = "done" if a.cmd == "done" else "dropped"
                it["closed_at"] = core.now()
                core.log(it, it["status"], it["status"])
    print(it["id"])

    if a.cmd == "capture" and not a.note_only:
        core.to_coordinator(f"[Inbox {it['id']}] complete: {a.title}\nFull details: python3 -I scripts/inbox.py show {it['id']}")
        with core.edit("inbox.json", EMPTY) as store:
            it = get(store, it["id"])
            it.update(sent_at=core.now(), now=core.CFG["name"] + " is completing it", now_at=core.now())
            core.log(it, "now", it["now"])
            core.log(it, "sent", f"sent to {core.CFG['name']}: complete")


main()
