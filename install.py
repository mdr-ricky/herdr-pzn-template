#!/usr/bin/env python3
"""Install, update, check, or remove the Rani template for Herdr. Python standard library only; needs no sudo and downloads nothing."""
import argparse, datetime, fcntl, hashlib, json, os, re, shlex, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Shipped Herdr mods copied at install time so their icons match. The originals are never touched.
SKIN = {"sheet-side": "rani-side", "sheet-pane": "rani-pane", "files": "rani-files", "changes": "rani-changes"}
EDITOR = ("jsconfig.json", "gpui-kit.d.ts")  # Herdr writes these itself in every mod folder
sha = lambda b: hashlib.sha256(b).hexdigest()
full = lambda p: os.path.abspath(os.path.expanduser(p))


def read(p):
    with open(p, "rb") as f: return f.read()


def load(p, default):
    try: return json.loads(read(p))
    except FileNotFoundError: return default


def save(p, data):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".rani-tmp"
    with open(tmp, "wb") as f: f.write(data)
    if os.path.exists(p): shutil.copymode(p, tmp)
    os.replace(tmp, os.path.realpath(p))


def dump(v): return (json.dumps(v, ensure_ascii=False, indent=2) + "\n").encode()


def tree(src, dst):
    out = {}
    for d, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            if f in (".DS_Store", *EDITOR): continue
            p = os.path.join(d, f)
            out[os.path.join(dst, os.path.relpath(p, src))] = read(p)
    return out


def folders(rani):
    """Rani's folder and those of the other profiles (scripts/profile.py), which get the same version."""
    return [rani, *(p["root"] for p in load(os.path.join(rani, "profiles.json"), {"profiles": []})["profiles"] if p["root"] != rani and os.path.isdir(p["root"]))]


def scripts(rani):
    """The files of one Rani folder."""
    files = tree(os.path.join(HERE, "rani"), rani)
    for local in ("config.json", "worker-settings.json", "rani-settings.json"): files.pop(os.path.join(rani, local), None)
    files = {p: b for p, b in files.items() if not p.startswith((os.path.join(rani, "data") + os.sep, os.path.join(rani, "gh") + os.sep)) and p != os.path.join(rani, "profiles.json")}
    script = lambda name: f"python3 -I {shlex.quote(os.path.join(rani, 'scripts', name))}"
    hook = lambda command, seconds, **match: [{**match, "hooks": [{"type": "command", "command": command, "timeout": seconds}]}]
    # Only exit code 2 blocks a call, so any failure to start the guard is turned into one.
    guard = hook(script("guard.py") + " || exit 2", 30, matcher="Bash|Monitor|PowerShell|Edit|MultiEdit|Write|NotebookEdit|mcp__.*")
    files[os.path.join(rani, "rani-settings.json")] = dump({"hooks": {"PreToolUse": guard}})
    files[os.path.join(rani, "worker-settings.json")] = dump({"hooks": {"PreToolUse": guard, "PermissionRequest": hook(script("izin.py"), 5)}})
    return files


def plan(home, rani):
    """Every managed file and its content."""
    files = {}
    for root in folders(rani): files.update(scripts(root))
    files.update(tree(os.path.join(HERE, "herdr", "mods", "rani"), os.path.join(home, "mods", "rani")))
    files[os.path.join(home, "mods", "rani", "local.js")] = f"// Written by install.py: Rani's folder on this computer.\nexport const ROOT = {json.dumps(rani, ensure_ascii=False)};\n".encode()
    layout = read(os.path.join(HERE, "herdr", "layouts", "rani.json")).decode()
    for src, dst in SKIN.items():
        folder = os.path.join(home, "mods", src)
        if not os.path.isfile(os.path.join(folder, "main.js")): continue  # keep Herdr's own mod in the layout
        for p, b in tree(folder, os.path.join(home, "mods", dst)).items():
            if p.endswith(".svg"): continue
            if p.endswith(".js"):
                b = re.sub(r"mods/(?:workspace-chrome|pane|files|changes)/(?=[^\s\"'`]*\.svg|\$\{)", "mods/rani/icons/", b.decode()).replace(f'mod: "{src}"', f'mod: "{dst}"').encode()
            files[p] = b
        layout = layout.replace(f'"mod": "{src}"', f'"mod": "{dst}"')
    files[os.path.join(home, "layouts", "rani.json")] = layout.encode()
    files[os.path.join(home, "themes", "rani.json")] = read(os.path.join(HERE, "herdr", "themes", "rani.json"))
    return files


def old_workers():
    """The worker limit that installs before laptop modes picked by themselves."""
    try: gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except (ValueError, OSError): return 5
    return 5 if gb < 12 else 10 if gb < 30 else 20


def find(name):
    local = full("~/.local/bin/" + name)
    return local if os.path.exists(local) else shutil.which(name)


def check(home):
    ok = True
    for name, need, why in [("claude", True, "Rani and workers"), ("git", True, "worker worktrees"), ("herdr-app", True, "Herdr desktop app"), ("hc", True, "herdr-core, sends messages between tabs"),
                            ("gh", False, "GitHub PRs/issues"), ("glab", False, "GitLab PRs/issues"), ("mattermost", False, "Mattermost adapter")]:
        p = find(name); ok &= bool(p) or not need
        print(f"{'ok     ' if p else 'MISSING' if need else '-      '} {name:<11} {why}{'' if need else ' (optional)'}")
    if not os.path.isdir(os.path.join(home, "mods")): print(f"MISSING {home}/mods does not exist yet: open the Herdr app once first"); ok = False
    if sys.version_info < (3, 9): print("MISSING Python 3.9 or newer"); ok = False
    return ok


def doctor(home, state):
    """Look at an existing install and say what to do about each problem. Changes nothing."""
    rows = []
    def add(ok, text, fix=""): rows.append(ok); print(f"{'ok   ' if ok else 'FIX  '} {text}" + (f"\n      -> {fix}" if fix and not ok else ""))
    def run(*cmd, **k):
        try: return subprocess.run(cmd, capture_output=True, text=True, timeout=30, **k)
        except (OSError, subprocess.TimeoutExpired) as e: return subprocess.CompletedProcess(cmd, 1, "", str(e))
    add(check(home), "required programs", "install what is marked MISSING above")
    add(bool(state), "template installed", "run python3 install.py")
    if not state: return False
    rani, known = state["rani_home"], state["files"]
    gone = [f for f in known if not os.path.exists(f)]
    mine = [f for f in known if os.path.exists(f) and sha(read(f)) != known[f]]
    want = plan(home, rani)
    # profile.py makes a new profile's files itself, so those are not on record until the next install.
    others = [r for r in folders(rani) if r != rani]
    old = [f for f, b in want.items() if known.get(f) != sha(b) and not (f.startswith(tuple(r + os.sep for r in others)) and f not in known and os.path.exists(f) and read(f) == b)]
    add(not gone, f"all files present ({len(known)})", f"{len(gone)} missing, e.g. {gone[0] if gone else ''}. Run python3 install.py")
    add(not old, "same as the version in this folder", "there is an update, or Herdr changed. Run python3 install.py")
    for r in others:
        late = [f for f, b in scripts(r).items() if not os.path.exists(f) or read(f) != b]
        add(not late, f"profile folder {r} has this version", f"{len(late)} file{'' if len(late) == 1 else 's'} differ, e.g. {os.path.relpath(late[0], r) if late else ''}. Run python3 install.py")
    for p in load(os.path.join(rani, "profiles.json"), {"profiles": []})["profiles"]:
        if not os.path.isdir(p["root"]): add(False, f"folder of profile {p['name']}", f"{p['root']} is gone. Put it back, or remove the entry from {rani}/profiles.json")
    if mine: print(f"-     {len(mine)} file{'' if len(mine) == 1 else 's'} edited by you; the next install backs up your version first: " + ", ".join(os.path.relpath(f, rani if f.startswith(rani + os.sep) else home) for f in mine[:5]))
    try: cfg = {**json.loads(want[os.path.join(rani, "config.example.json")]), **load(os.path.join(rani, "config.json"), {})}
    except ValueError as e: add(False, "config.json is readable", f"fix the JSON: {e}"); return False
    lost = [r for r in cfg["repo_roots"] if not os.path.isdir(full(r))]
    add(not lost, "repo folders in the config exist", f"not found: {', '.join(lost)}. Change repo_roots in {rani}/config.json")
    # The guard is what holds pushes and messages, so try it for real, exactly as Claude Code would.
    hook = json.loads(want[os.path.join(rani, "rani-settings.json")])["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    ask = lambda command: run("/bin/sh", "-c", hook, input=json.dumps({"tool_name": "Bash", "cwd": rani, "tool_input": {"command": command}}))
    add('"ask"' in ask("git push origin main").stdout and not ask("git status").stdout, "outbound action guard works", "run python3 install.py; without it Rani and the workers can't run commands")
    edit = run("/bin/sh", "-c", hook, input=json.dumps({"tool_name": "Write", "cwd": rani, "tool_input": {"file_path": os.path.join(rani, "scripts", "guard.py")}})).stdout
    add('"ask"' in edit, "the guard protects its own files", "run python3 install.py, then open new sessions")
    app = find("herdr-app")
    if app and home == full("~/.config/herdr-app"):
        r = run(app, "check", os.path.join(home, "mods", "rani")); add(r.returncode == 0, "Rani mod passes Herdr's check", (r.stdout + r.stderr).strip()[:300])
        r = run(app, "status")
        try: errors = json.loads(r.stdout).get("errors")
        except ValueError: add(False, "Herdr is running", "open the Herdr app")
        else: add(not errors, "Herdr has no errors", str(errors)[:300] + ". Try: herdr-app do app.restart")
    accounts = [r for r in folders(rani) if os.path.exists(os.path.join(r, "config.json")) and any(load(os.path.join(r, "config.json"), {}).get("account", {}).values())]
    if others or accounts:
        r = run(sys.executable, "-I", os.path.join(rani, "scripts", "profile.py"), "check", "--json")
        try: found = json.loads(r.stdout)
        except ValueError: add(False, "profiles", (r.stderr or r.stdout).strip()[-300:]); found = {}
        for id, lines in found.items():
            for x in lines:
                if x["state"] == "note": print(f"-     {id}: {x['text']}")
                else: add(x["state"] == "ok", f"{id}: {x['text']}", x["fix"])
    if cfg["github"] and not cfg["account"]["github"]: add(run("gh", "auth", "status", "--hostname", "github.com").returncode == 0, "GitHub login", "gh auth login")
    for host in cfg["gitlab_hosts"]: add(run("glab", "auth", "status", "--hostname", host).returncode == 0, f"{host} login", f"glab auth login --hostname {host}")
    for name, a in cfg["adapters"].items():
        if a.get("enabled"): r = run(sys.executable, "-I", os.path.join(rani, "scripts", "adapter.py"), "check", name); add(r.returncode == 0, f"adapter {name}", (r.stdout + r.stderr).strip()[:300])
    return all(rows)


def statusline(rani, state, on):
    path = full(os.path.join(os.environ.get("CLAUDE_CONFIG_DIR", "~/.claude"), "settings.json"))
    cfg = load(path, {})
    now, ours = cfg.get("statusLine"), state.get("statusline")
    if on:
        if ours and now == ours["set"]: return
        base = f"python3 -I {shlex.quote(os.path.join(rani, 'scripts', 'usage.py'))}"
        old = (now or {}).get("command")
        new = {**(now or {}), "type": "command", "command": f"{base} --then {shlex.quote(old)}" if old else base}
        cfg["statusLine"] = new
        state["statusline"] = {"before": now, "set": new}
    else:
        if not ours or now != ours["set"]:
            if os.path.join(rani, "scripts", "usage.py") in str((now or {}).get("command")): print(f"WARNING: the status line in {path} was changed since the install and still runs {rani}/scripts/usage.py, which is now gone. Change statusLine there yourself.")
            return
        if ours["before"]: cfg["statusLine"] = ours["before"]
        else: cfg.pop("statusLine", None)
        state.pop("statusline")
    if os.path.exists(path): shutil.copy2(path, f"{path}.bak-rani-{datetime.datetime.now():%Y%m%d-%H%M%S-%f}")  # a new one each time, so the first one stays
    save(path, dump(cfg))
    print("Claude Code status line", "installed (the old one still shows)" if on else "restored")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rani-home", help="Rani's folder (default: ~/rani)")
    p.add_argument("--herdr-home", default="~/.config/herdr-app")
    p.add_argument("--repo-root", action="append", help="folder that holds your repos; repeatable")
    p.add_argument("--max-workers", type=int)
    p.add_argument("--github", action=argparse.BooleanOptionalAction, help="show GitHub PRs/issues through gh")
    p.add_argument("--gitlab-host", action="append", help="e.g. gitlab.com; repeatable, through glab")
    p.add_argument("--statusline", action="store_true", help="record Claude's cost and limits through the status line (changes ~/.claude/settings.json)")
    p.add_argument("--check", action="store_true", help="only check the requirements")
    p.add_argument("--laptop", choices=["auto", "orang-have", "programmer-gaji-umr"], help="RAM mode; auto = from this computer's RAM")
    p.add_argument("--doctor", action="store_true", help="check the install and suggest fixes, without changing anything")
    p.add_argument("--dry-run", action="store_true", help="show what would change, without writing")
    p.add_argument("--uninstall", action="store_true")
    a = p.parse_args()
    home = full(a.herdr_home)
    if a.check: raise SystemExit(0 if check(home) else 1)

    record = os.path.join(home, "rani-install.json")
    state = load(record, {})
    if a.doctor: raise SystemExit(0 if doctor(home, state) else 1)
    rani = full(a.rani_home or state.get("rani_home") or "~/rani")
    if state and rani != state["rani_home"]: raise SystemExit(f"Already installed in {state['rani_home']}. Run --uninstall first to move it to another folder.")
    if a.uninstall and not state: raise SystemExit("Not installed.")
    if not a.uninstall and not os.path.isdir(os.path.join(home, "mods")): raise SystemExit(f"{home}/mods does not exist yet. Open the Herdr app once first.")
    known, want = state.get("files", {}), {} if a.uninstall else plan(home, rani)
    # A profile added after the last install is not on record yet; its unchanged files are ours too.
    for f, b in (x for r in folders(rani) if r != rani for x in scripts(r).items()):
        if f not in known and os.path.exists(f) and read(f) == b: known[f] = sha(b)

    backup = os.path.join(home, "backups", "rani-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    write = [f for f, b in want.items() if not os.path.exists(f) or read(f) != b]
    gone = [f for f in known if f not in want and os.path.exists(f)]
    # Anything here that the last install didn't write is the person's: copy it away first.
    keep = [f for f in write + gone if os.path.exists(f) and known.get(f) != sha(read(f))]
    if a.dry_run:
        for f in write: print("write ", f)
        for f in gone: print("delete", f)
        for f in keep: print("backup", f)
        print(f"{len(write)} to write, {len(gone)} to delete, {len(keep)} to back up. Nothing has been changed yet."); return
    for f in keep:
        dst = os.path.join(backup, os.path.relpath(f, "/")); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy2(f, dst)
    if a.uninstall:
        app = find("herdr-app")
        if app and home == full("~/.config/herdr-app"): subprocess.run([app, "do", "layout.switch", '{"name":"main"}'], capture_output=True)
        for job in (os.path.join(r, "scripts", "notify.py") for r in folders(rani)):
            if os.path.exists(job): subprocess.run([sys.executable, "-I", job, "disable"])  # its launchd job points at files removed below
    for f in write: save(f, want[f])
    if a.uninstall:  # Herdr's own editor hints in our mod folders
        gone += [f for f in (os.path.join(home, "mods", m, x) for m in ("rani", *SKIN.values()) for x in EDITOR) if os.path.exists(f)]
        for r in folders(rani): shutil.rmtree(os.path.join(r, "scripts", "__pycache__"), ignore_errors=True)  # Python's own cache of our scripts
    for f in gone:
        os.remove(f); d = os.path.dirname(f)
        while d not in (home, *folders(rani)) and os.path.isdir(d) and not os.listdir(d): os.rmdir(d); d = os.path.dirname(d)
    if keep: print("Backup of the old files:", backup)

    if a.uninstall:
        statusline(rani, state, False)
        os.remove(record)
        print(f"Removed. Rani's data and config are still in {', '.join(folders(rani))}."); return

    path = os.path.join(rani, "config.json")
    os.makedirs(os.path.join(rani, "data"), exist_ok=True)
    for r in folders(rani):  # only for this user: messages, reports, account names
        for d in (r, os.path.join(r, "data")):
            if os.path.isdir(d): os.chmod(d, 0o700)
    held = open(os.path.join(rani, "data", ".config.json.lock"), "w"); fcntl.flock(held, fcntl.LOCK_EX)  # the scripts' own lock: a coordinator may be running
    cfg = load(path, None)
    if cfg is None:
        cfg = json.loads(want[os.path.join(rani, "config.example.json")])
    elif "laptop" not in cfg and cfg.get("max_workers") == old_workers(): cfg["max_workers"] = None  # was not the user's choice
    cfg.setdefault("laptop", "auto")
    if a.laptop: cfg.update(laptop=a.laptop, max_workers=None)
    if a.repo_root: cfg["repo_roots"] = a.repo_root
    if a.max_workers: cfg["max_workers"] = a.max_workers
    if a.github is not None: cfg["github"] = a.github
    if a.gitlab_host: cfg["gitlab_hosts"] = a.gitlab_host
    save(path, dump(cfg)); held.close()
    state.update(rani_home=rani, files={f: sha(b) for f, b in want.items()})
    if a.statusline: statusline(rani, state, True)
    save(record, dump(state))
    print(f"Installed. Rani: {rani} · {len(write)} file{'' if len(write) == 1 else 's'} written")
    print(subprocess.run([sys.executable, "-I", os.path.join(rani, "scripts", "laptop.py"), "status"], capture_output=True, text=True).stdout.strip())


main()
