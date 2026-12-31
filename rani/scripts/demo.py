"""Sample content for the Inbox and Kanban, to see the screens before there is any work. `off` removes it again."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

INBOX = [
    ("decision", "today", "Release date for the coupon feature?", "Pick the date so the team can prepare.", ["a: Thursday, after the trial run", "b: Next Monday"]),
    ("review", "normal", "The help page text is ready to read", "##### **Help page, version 2**\n\nHave a quick read, then approve it or leave notes.\n\n| Section | Status |\n|---|---|\n| Payment | **Done** |\n| Shipping | Needs a check |\n\n[See the draft](https://example.com)", []),
    ("todo", "normal", "Renew the online-store domain", "Due next month.", []),
]
ITEMS = [
    ("queued", "build", "Tidy up the checkout error messages", "waiting for a free worker", "", ""),
    ("working", "build", "Add product search", "14 of 18 tests pass, empty results are next", "", ""),
    ("needs_decision", "build", "Resend receipt emails", "waiting for the Boss", "Resend automatically 3 times, or is a manual button enough? I suggest 3 automatic retries.", ""),
    ("done", "ship", "Fix the cart total", "", "", "The discount is now applied before shipping. 6 new tests, all passing."),
]


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("cmd", choices=["on", "off"]); on = p.parse_args().cmd == "on"
    t = core.now()
    for name, empty in (("inbox.json", {"next": 1, "items": {}}), ("tracker.json", {"items": {}})):
        with core.edit(name, empty) as store:
            # Only rows made here carry this id prefix; everything else is left alone.
            for id in [i for i in store["items"] if i.startswith("demo-")]: del store["items"][id]
            if not on: continue
            if name == "inbox.json":
                for n, (type, urgency, title, ask, options) in enumerate(INBOX, 1):
                    store["items"][f"demo-{n}"] = {"id": f"demo-{n}", "title": "Sample: " + title, "type": type, "urgency": urgency, "from": "Sample", "source": "Sample", "ask": ask, "context": "",
                                                   "options": options, "links": [], "related": "", "status": "open", "now": "", "now_at": None, "sent_at": None, "created": t, "updated": t, "history": [{"at": t, "ev": "added", "text": "sample"}]}
            else:
                for n, (status, phase, title, next, decision, report) in enumerate(ITEMS, 1):
                    it = store["items"][f"demo-{n}"] = {"id": f"demo-{n}", "title": "Sample: " + title, "repo": "online-store", "status": status, "phase": phase, "next": next, "decision": decision, "report": report,
                                                        "created": t, "updated": t, "history": [{"at": t, "ev": "added", "text": "sample"}]}
                    if status == "done": it.update(closed_at=t, report_at=t)
    print("Samples added. Remove them again: demo.py off" if on else "Samples removed")


main()
