"""Laptop mode: how much RAM the agents may use. `auto` picks from this computer's RAM."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core


def main():
    p = argparse.ArgumentParser(description=__doc__); s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("status"); s.add_parser("set").add_argument("mode", choices=["auto", *core.MODES])
    a = p.parse_args()
    if a.cmd == "set":
        with core.edit_config(core.MAIN) as cfg: cfg.update(laptop=a.mode, max_workers=None)
        core.CFG = core.load_config()
        # launchd keeps the interval it was started with
        for p, cfg in core.everyone() if sys.platform == "darwin" else []:
            if not cfg["notify"]["enabled"]: continue
            r = core.sh([sys.executable, "-I", os.path.join(p["root"], "scripts", "notify.py"), "enable"], timeout=60)
            if r.returncode: raise SystemExit("The mode is saved, but the notification schedule could not be updated: " + r.stderr.strip())
    m = core.CFG["mode"]
    print(f"Laptop mode: {m['title']} ({'picked from RAM' if core.CFG['laptop'] == 'auto' else 'set by hand'}, RAM {m['ram']} GB) | worker limit {core.CFG['max_workers']} | MCP servers {'on' if m['mcp'] else 'off'} | checks for data every {m['poll']} min")
    if a.cmd == "set": print("Applies to sessions opened from now on.")


main()
