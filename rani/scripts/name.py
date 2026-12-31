"""The coordinator's name: the tab, the Claude session, and every text on the board follow it. The folder and the `rani.*` commands stay."""
import argparse, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core


def slug(text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if not s or len(s) > 24 or s.startswith("w-"): raise SystemExit("Name: 1-24 letters or digits, not starting with \"w-\" (that is for workers)")
    return s


def change(text):
    old, new = core.CFG["coordinator"], slug(text)
    if new == old: print("The name is already " + core.CFG["name"]); return
    owner = next((p["name"] for p, cfg in core.everyone() if p["root"] != core.ROOT and cfg["coordinator"] == new), None)
    if owner: raise SystemExit(f"The coordinator of {owner} is already called {new}. Names must differ, or messages could reach the wrong one.")
    tab = lambda t: (t.get("where") or "").removeprefix(core.CFG["space"] + " / ") if t.get("state") == "live" else ""
    tabs = {tab(t): t for t in core.terminals() if (t.get("where") or "").startswith(core.CFG["space"] + " / ")}
    if new in tabs: raise SystemExit(f"There is already a tab named {new}")
    # Their brief says who to report to, by name.
    if any(n.startswith("w-") for n in tabs): raise SystemExit("Workers that know the old name are still running. Stop them first, then rename.")
    t = tabs.get(old)
    if t and t.get("status") in ("working", "blocked"): raise SystemExit(f"{core.CFG['name']} is working or waiting for your answer. Try again when that is done.")
    if t:
        id = json.loads(core.sh([core.binary("hc"), "get", t["address"], "--json"]).stdout or "{}").get("labels", {}).get("herdr.tab")
        r = core.sh([core.binary("herdr-app"), "do", "tab.rename", json.dumps({"id": id, "name": new})]) if id else None
        if not r or r.returncode or '"error"' in r.stdout: raise SystemExit("The tab could not be renamed; the name has not changed")
    with core.edit_config() as cfg: cfg["coordinator"] = new
    core.CFG = core.load_config()
    name = core.CFG["name"]; core.tell_name()
    if t and t.get("status"):  # without an agent the tab is a plain shell
        try:
            core.to_coordinator("/rename " + new, t)
            core.to_coordinator(f"From now on your name is {name}. Just reply ok.", t)
        except SystemExit as e: raise SystemExit(f"The name is now {name}, but the session doesn't know yet. Type /rename {new} in its tab. ({e})")
    print("The coordinator's name is now " + name)


def restore():
    import worker
    t, tab = core.find_terminal(core.CFG["coordinator"]), core.CFG["coordinator"]
    if not t: raise SystemExit(f"{core.CFG['name']} is not running")
    _, name, state, _, _ = worker.session_of(t["address"], core.claude_dir())
    if name == tab: print("The session still has its name " + tab)
    else: worker.restore_name(t["address"], name, tab, state)


def main():
    p = argparse.ArgumentParser(description=__doc__); s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("show"); s.add_parser("set").add_argument("name"); s.add_parser("restore", help="give the running session its name back after a /login dropped it")
    a = p.parse_args()
    if a.cmd == "set": change(a.name)
    elif a.cmd == "restore": restore()
    else: print(f"{core.CFG['name']} (tab {core.CFG['coordinator']})")


if __name__ == "__main__": main()
