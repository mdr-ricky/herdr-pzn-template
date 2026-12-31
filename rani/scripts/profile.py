"""Profiles: one Rani per profile (e.g. Personal and Work), each with its own folder, space, data, repos and accounts."""
import argparse, json, os, re, shlex, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts, core
from name import slug

HOME = os.path.expanduser("~")
HERDR = os.environ.get("HERDR_APP_HOME") or os.path.join(HOME, ".config", "herdr-app")
# What a profile's own Claude folder shares with ~/.claude. Logins, history, memory, folder trust and user-level MCP servers are not shared.
SHARED = ["settings.json", "CLAUDE.md", "agents", "commands", "skills", "plugins", "output-styles", "themes", "keybindings.json"]
LOCAL = {"config.json", "profiles.json"}  # in Rani's folder, but not part of the template


def full(p): return os.path.abspath(os.path.expanduser(p))
def tilde(p): return "~" + p[len(HOME):] if (p + os.sep).startswith(HOME + os.sep) else p
def python(root, script, *args, timeout=120): return core.sh([sys.executable, "-I", os.path.join(root, "scripts", script), *args], timeout=timeout)


def pick(id):
    rows = core.profiles()
    if not id: return next(p for p in rows if p["root"] == core.ROOT)
    found = next((p for p in rows if id.lower() in (p["id"], p["name"].lower())), None)
    if not found: raise SystemExit(f"There is no profile {id}. Known: {', '.join(p['id'] for p in rows)}")
    return found


def there(p):
    """Accounts and data are found from the script's own folder, so another profile's work is done by its own copy."""
    if p["root"] == core.ROOT: return False
    if not os.path.exists(os.path.join(p["root"], "scripts", "profile.py")): raise SystemExit(f"The folder of {p['name']} is incomplete: {p['root']}. Run python3 install.py")
    sys.stdout.flush(); os.execv(sys.executable, [sys.executable, "-I", os.path.join(p["root"], "scripts", "profile.py"), *sys.argv[1:]])


def save_list(rows): put(os.path.join(core.MAIN, "profiles.json"), json.dumps({"profiles": rows}, ensure_ascii=False, indent=2))


def put(file, text):
    with open(file + ".tmp", "w", encoding="utf-8") as f: f.write(text)
    os.replace(file + ".tmp", file)


def spaces():
    r = core.sh([core.binary("herdr-app"), "ls"], timeout=15)
    try: return json.loads(r.stdout)["spaces"]
    except (ValueError, KeyError, TypeError): return None


def free(what, value, root, key=None):
    """Two profiles with the same space or coordinator would get each other's messages."""
    for p, cfg in core.everyone():
        if p["root"] != root and (cfg[key] if key else p[what]).lower() == value.lower(): raise SystemExit(f"{p['name']} already uses the {what} {value}")
    return value


def label(text, what, most=40):
    text = text.strip()
    if not text or len(text) > most or " / " in text or not text.isprintable(): raise SystemExit(f"The {what} must be 1-{most} characters, without ' / '")
    return text


def managed(root):
    """Files of the template in a Rani folder, as {relative path: bytes}."""
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != "__pycache__" and not (d == root and x in ("data", "gh"))]
        for f in files:
            p = os.path.join(d, f)
            if f != ".DS_Store" and not (d == root and f in LOCAL) and not f.endswith(".tmp"):
                with open(p, "rb") as h: out[os.path.relpath(p, root)] = h.read()
    return out


def copy_for(root):
    """The first profile's template files, with hooks that point to the new folder."""
    out = managed(core.MAIN)
    quote = lambda r, name: shlex.quote(os.path.join(r, "scripts", name))
    for f in ("rani-settings.json", "worker-settings.json"):
        def fix(v):
            if isinstance(v, dict): return {k: fix(x) for k, x in v.items()}
            if isinstance(v, list): return [fix(x) for x in v]
            for name in ("guard.py", "izin.py") if isinstance(v, str) else (): v = v.replace(quote(core.MAIN, name), quote(root, name))
            return v
        out[f] = (json.dumps(fix(json.loads(out[f])), ensure_ascii=False, indent=2) + "\n").encode()
    return out


def add(a):
    if core.ROOT != core.MAIN: there(core.profiles()[0])
    with core.lock("profiles", root=core.MAIN):
        rows, first = core.profiles(), core.load_config(core.MAIN)
        if not os.path.exists(os.path.join(core.MAIN, "profiles.json")):
            if a.first_name: rows[0].update(name=label(a.first_name, "name", 24), id=slug(a.first_name))
        elif a.first_name: raise SystemExit(f"The first profile already has a name. To change it: profile.py set {rows[0]['id']} --name \"{a.first_name}\"")
        name = label(a.name or a.id.replace("-", " ").title(), "name", 24); id = slug(a.id)
        if any(id == p["id"] or name.lower() == p["name"].lower() for p in rows): raise SystemExit(f"There is already a profile {name}")
        root = full(a.root or f"{core.MAIN}-{id}")
        for p in rows:  # Claude also reads CLAUDE.md from parent folders
            if (root + os.sep).startswith(p["root"] + os.sep) or (p["root"] + os.sep).startswith(root + os.sep): raise SystemExit(f"{root} must be next to {p['root']}, not inside it or around it")
        before = core.own_config(root)
        if os.path.isdir(root) and os.listdir(root) and before.get("main") != core.MAIN: raise SystemExit(f"{root} already holds something else. Choose another folder with --root")
        space, tab = label(a.space or before.get("space") or name, "space"), slug(a.coordinator or before.get("coordinator") or f"{first['coordinator']}-{id}"[:24])
        for what, value, key in (("space", space, "space"), ("coordinator", tab, "coordinator")): free(what, value, root, key)
        for f, b in copy_for(root).items():
            p = os.path.join(root, f); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + ".tmp", "wb") as h: h.write(b)
            os.replace(p + ".tmp", p)
        mine = core.own_config(core.MAIN)
        cfg = {**{k: mine[k] for k in ("boss", "agent", "agents", "local_mcp") if k in mine}, "github": False, "gitlab_hosts": [], "repo_roots": [], "adapters": {}, "notify": {"enabled": False}, **before,
               "main": core.MAIN, "space": space, "coordinator": tab}
        put(os.path.join(root, "config.json"), json.dumps(cfg, ensure_ascii=False, indent=2))
        os.makedirs(os.path.join(root, "data"), exist_ok=True)
        save_list([*rows, {"id": id, "name": name, "root": root}])
    print(f"Profile {name} is ready: {tilde(root)}, space {space}, coordinator {tab}")
    sys.stdout.flush()
    given = [x for k in ACCOUNT for x in (("--" + k.replace("_", "-"), getattr(a, k)) if getattr(a, k) is not None else ())]
    if not a.claude_dir and not cfg.get("account", {}).get("claude_dir"): given += ["--claude-dir", "own"]
    r = python(root, "profile.py", "set", id, *given); print((r.stdout + r.stderr).strip())
    print(f"Next: profile.py check {id}, then profile.py switch {id}")
    raise SystemExit(r.returncode)


ACCOUNT = {"github": "GitHub login this profile must use; '' for none", "claude_dir": "Claude folder: 'own' for a separate one, 'default' for ~/.claude, or a path", "claude_email": "Claude login this profile must use",
           "git_name": "name on commits", "git_email": "email on commits", "ssh_host": "SSH host in this profile's GitHub remotes, e.g. an alias from ~/.ssh/config"}


def own_claude(id):
    """A Claude folder of its own. ~/.claude-accounts is where the claude-accounts mod for Herdr keeps them too."""
    folder = os.path.join(HOME, ".claude-accounts", "first" if id == "main" else id)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for x in SHARED:
        src, dst = os.path.join(HOME, ".claude", x), os.path.join(folder, x)
        if os.path.exists(src) and not os.path.lexists(dst): os.symlink(src, dst)
    return tilde(folder)


def set_(a):
    p = pick(a.id); there(p)
    values, notes = {k: getattr(a, k).strip() for k in ACCOUNT if getattr(a, k) is not None}, []
    if a.name:
        with core.lock("profiles", root=core.MAIN):
            rows = core.profiles()
            if len(rows) < 2: raise SystemExit("There is only one profile, so it needs no name")
            text = free("name", label(a.name, "name", 24), core.ROOT)
            save_list([{**x, "name": text} if x["root"] == core.ROOT else x for x in rows])
    if a.space: rename_space(label(a.space, "space"))
    for k in ("claude_email", "git_email"):
        if values.get(k) and not re.fullmatch(r"[^@\s=]+@[^@\s]+", values[k]): raise SystemExit(f"--{k.replace('_', '-')}: that is not an email address")
    if values.get("github") and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}(?:_[A-Za-z0-9]+)?", values["github"]): raise SystemExit("--github: write the login, e.g. octocat")
    folder = values.get("claude_dir")
    if folder == "own": values["claude_dir"] = own_claude(p["id"])
    elif folder in ("default", ""): values["claude_dir"] = ""
    elif folder and not os.path.isdir(full(folder)): raise SystemExit(f"{folder} does not exist. Use 'own' to create one")
    if "github" in values:
        values["github_id"] = None
        if values["github"]: values["github_id"], note = accounts.link_github(values["github"]); notes.append(note)
    if values:
        with core.edit_config() as cfg:
            cfg["account"] = {**(cfg.get("account") or {}), **values}
            if values.get("github"): cfg["github"] = True
        core.CFG = core.load_config()
        if os.path.exists(core.path("accounts.json")): os.remove(core.path("accounts.json"))
        wrong = accounts.claude_problem()
        if wrong and ("claude_dir" in values or "claude_email" in values): notes.append(wrong)
    core.CFG = core.load_config(); core.tell_name()
    for n in notes: print(n)
    print(f"{p['name'] if not a.name else a.name}: saved" + (". Applies to sessions opened from now on" if values else ""))


def rename_space(new):
    with core.lock("start", root=core.MAIN):  # no worker may start halfway
        old = core.load_config()["space"]
        if new == old: return
        free("space", new, core.ROOT, "space")
        now = spaces()
        if now is None: raise SystemExit("Herdr does not answer, so the space can't be renamed. Open Herdr and try again")
        mine = next((s for s in now if s.get("name") == old), None)
        if any(s.get("name") == new for s in now): raise SystemExit(f"Herdr already has a space {new}")
        if mine:
            r = core.sh([core.binary("herdr-app"), "do", "space.rename", json.dumps({"id": mine["id"], "name": new})])
            if r.returncode or '"error"' in r.stdout: raise SystemExit("The space could not be renamed: " + core.short(r.stderr or r.stdout, 200))
        with core.edit_config() as cfg: cfg["space"] = new


def folder(a):
    p = pick(a.profile); there(p)
    path = full(a.path); real = os.path.realpath(path)
    same = lambda x: os.path.realpath(full(x)) == real
    if a.do == "add":
        if not os.path.isdir(path): raise SystemExit(f"{path} is not a folder")
        owner = next((q["name"] for q, cfg in core.everyone() if q["root"] != core.ROOT and any(same(x) for x in cfg["repo_roots"])), None)
        if owner: raise SystemExit(f"{tilde(path)} already belongs to {owner}")
    with core.edit_config() as cfg:
        now = cfg.get("repo_roots", core.CFG["repo_roots"])
        if a.do == "remove" and not any(map(same, now)): raise SystemExit(f"{tilde(path)} is not in the list: {', '.join(now) or 'empty'}")
        cfg["repo_roots"] = [x for x in now if not same(x)] + ([tilde(path)] if a.do == "add" else [])
        print(f"Repo folders of {p['name']}: {', '.join(cfg['repo_roots']) or 'none'}")


def memory(a):
    """Copy the coordinator's own notes from ~/.claude to this profile's Claude folder. Never moves, never overwrites."""
    p = pick(a.id); there(p)
    if not core.claude_dir(): raise SystemExit(f"{p['name']} uses ~/.claude, so it already has its memory")
    part = os.path.join("projects", re.sub(r"[^A-Za-z0-9]", "-", core.ROOT), "memory")
    src, dst, new, kept = os.path.join(HOME, ".claude", part), os.path.join(core.claude_dir(), part), 0, []
    if not os.path.isdir(src): print(f"{p['name']} has no memory in ~/.claude to copy"); return
    for d, dirs, files in os.walk(src):
        for f in files:
            file = os.path.join(d, f); to = os.path.join(dst, os.path.relpath(file, src))
            if os.path.islink(file): continue
            os.makedirs(os.path.dirname(to), mode=0o700, exist_ok=True)
            with open(file, "rb") as h: data = h.read()
            try:
                with open(to, "xb") as h: h.write(data)
                new += 1
            except FileExistsError:
                with open(to, "rb") as h: kept += [] if h.read() == data else [os.path.relpath(to, dst)]
    print(f"{new} memory file{'' if new == 1 else 's'} copied to {p['name']}; the originals stay" + (f". Not overwritten, because they differ: {', '.join(kept)}" if kept else ""))


def switch(a):
    p = pick(a.id); cfg = core.load_config(p["root"])
    now = spaces()
    if now is None: raise SystemExit("Herdr does not answer. Open Herdr first")
    space = next((s for s in now if s.get("name") == cfg["space"]), None)
    if space:
        r = core.sh([core.binary("herdr-app"), "do", "space.select", json.dumps({"id": space["id"]})])
        if r.returncode or '"error"' in r.stdout: raise SystemExit("Could not switch: " + core.short(r.stderr or r.stdout, 200))
    if not core.find_terminal(cfg["coordinator"], cfg):
        r = python(p["root"], "start.py")
        if r.returncode: raise SystemExit(f"The space of {p['name']} is shown, but its coordinator did not start: " + core.short(r.stderr or r.stdout, 600))
    print("Now in", p["name"])


def other_choice(space):
    """The Claude folder that Herdr's own menus would use in this space, when the claude-accounts mod is installed."""
    if not os.path.exists(os.path.join(HERDR, "mods", "claude-accounts", "mod.json")): return None
    def rows(mod):
        try:
            with open(os.path.join(HERDR, "data", mod, "spaces.tsv"), encoding="utf-8") as f: return dict(l.rstrip("\n").split("\t")[:2] for l in f if "\t" in l and not l.startswith("#"))
        except (OSError, ValueError): return {}
    own = rows("claude-accounts")
    name = own.get(space) or rows("profiles").get(space) or own.get("*") or "main"
    return "" if name == "main" else os.path.join(HOME, ".claude-accounts", name)


def inspect():
    """Rows (state, text, fix) for this folder's profile. State: ok, fix, or note."""
    out, a, folder = [], core.CFG["account"], core.claude_dir()
    def row(ok, text, fix=""): out.append({"state": "ok" if ok else "fix", "text": text, "fix": "" if ok else fix})
    def note(text): out.append({"state": "note", "text": text, "fix": ""})
    several = bool(core.CFG["profile"])
    if a["github"]:
        wrong = accounts.github_problem(); row(not wrong, f"GitHub login {a['github']}", wrong)
        if "oauth_token" in open(os.path.join(accounts.gh_dir(), "hosts.yml"), encoding="utf-8").read() if os.path.exists(os.path.join(accounts.gh_dir(), "hosts.yml")) else False: note("gh could not use the system's keyring and saved this login's token in a file: " + tilde(accounts.gh_dir()) + "/hosts.yml")
    elif core.CFG["github"] and several: row(False, "GitHub account", "PRs and issues come from whatever account gh uses. Name it: profile.py set --github <login>")
    else: note("no GitHub account named")
    if a["claude_email"] or folder:
        wrong = accounts.claude_problem(); row(not wrong, f"Claude login {a['claude_email'] or '(any)'} in {tilde(folder or HOME + '/.claude')}", wrong)
        if several and not a["claude_email"]: row(False, "expected Claude account", "profile.py set --claude-email <email>, so a changed login is noticed")
    elif several: row(False, "Claude account", "This profile uses whatever account ~/.claude has. Give it its own folder: profile.py set --claude-dir own --claude-email <email>")
    if folder and os.path.isdir(folder):
        apart = [x for x in SHARED if os.path.exists(os.path.join(HOME, ".claude", x)) and os.path.realpath(os.path.join(folder, x)) != os.path.realpath(os.path.join(HOME, ".claude", x))]
        gone = [x for x in apart if not os.path.lexists(os.path.join(folder, x))]
        if gone: row(False, "shared Claude settings", f"missing here: {', '.join(gone)}. Link them: profile.py set --claude-dir own" if full(a["claude_dir"]).startswith(os.path.join(HOME, ".claude-accounts") + os.sep) else f"missing here: {', '.join(gone)}")
        if set(apart) - set(gone): note("separate from ~/.claude, so changes there don't reach this profile: " + ", ".join(x for x in apart if x not in gone))
        if not apart: row(True, "settings, skills and plugins are shared with ~/.claude")
        def servers(file):
            try:
                with open(file, encoding="utf-8") as f: return set(json.load(f).get("mcpServers") or {})
            except (OSError, ValueError, AttributeError): return set()
        less = servers(os.path.join(HOME, ".claude.json")) - servers(os.path.join(folder, ".claude.json"))
        if less: note(f"MCP servers only in the default Claude folder: {', '.join(sorted(less))}. Add the ones this profile needs: CLAUDE_CONFIG_DIR={folder} claude mcp add --scope user ...")
        note("not shared: login, history, memory and folder trust. Claude asks once per folder whether to trust it")
    row(True, f"commits as {a['git_name'] or '(git setting)'} <{a['git_email']}>") if a["git_email"] else row(False, "git identity", "profile.py set --git-name \"<name>\" --git-email <email>") if several else note("commits use git's own settings")
    lost = [r for r in core.CFG["repo_roots"] if not os.path.isdir(full(r))]
    if not core.CFG["repo_roots"]: note("no repo folders yet, add one with: profile.py folder add <path>")
    else: row(not lost, f"repo folders: {', '.join(core.CFG['repo_roots'])}", f"not found: {', '.join(lost)}. profile.py folder remove <path>")
    now = spaces()
    here = next((s for s in now or [] if s.get("name") == core.CFG["space"]), None)
    if now is None: note("Herdr does not answer, so its space was not checked")
    elif not here: note(f"space {core.CFG['space']} is not open yet: profile.py switch {core.CFG['profile']['id']}" if several else f"space {core.CFG['space']} is not open yet: start.py")
    else:
        row(True, f"space {core.CFG['space']}")
        choice = other_choice(here["id"])
        if choice is not None and choice != folder: row(False, "Herdr's Claude Accounts panel agrees", f"new Claude tabs from Herdr's menu would use {tilde(choice or HOME + '/.claude')} in this space, this profile uses {tilde(folder or HOME + '/.claude')}. Choose the right account in that panel")
        try: lost = lost_name()
        except (SystemExit, Exception) as e: note("coordinator's session not checked: " + core.short(str(e), 160))
        else: row(not lost, "coordinator's session name", lost)
    if core.ROOT != core.MAIN:
        want, have = copy_for(core.ROOT), managed(core.ROOT)
        old = [f for f, b in want.items() if have.get(f) != b]
        row(not old, "same version as the first profile", f"{len(old)} file{'' if len(old) == 1 else 's'} differ, e.g. {old[0] if old else ''}. Run python3 install.py")
    return out


def lost_name():
    """A /login can copy a session without its name; then workers can't reach the coordinator."""
    import worker
    t = core.find_terminal(core.CFG["coordinator"])
    if not t: return ""
    name = worker.session_of(t["address"], core.claude_dir())[1]
    return "" if name == core.CFG["coordinator"] else f"the session is called \"{core.short(name, 40)}\", so workers can't reach it by name. Run, outside that session: name.py restore"


def check(a):
    if a.due is not None: accounts.refresh(a.due); return
    if a.here:
        try: rows = inspect()
        except Exception as e: rows = [{"state": "fix", "text": "check", "fix": core.short(str(e), 200) or type(e).__name__}]
        print(json.dumps(rows, ensure_ascii=False)); return
    result, bad = {}, False
    for p in [pick(a.id)] if a.id else core.profiles():
        r = python(p["root"], "profile.py", "check", "--here")
        try: rows = json.loads(r.stdout)
        except ValueError: rows = [{"state": "fix", "text": "folder " + p["root"], "fix": core.short(r.stderr, 200) or "Run python3 install.py"}]
        result[p["id"]] = rows; bad |= any(x["state"] == "fix" for x in rows)
        if a.json: continue
        print(f"{p['name']} ({p['id']}, {tilde(p['root'])})")
        for x in rows: print({"ok": "  ok    ", "fix": "  FIX   ", "note": "  -     "}[x["state"]] + x["text"] + (f"\n          -> {x['fix']}" if x["fix"] else ""))
    if a.json: print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(1 if bad else 0)


def remove(a):
    p = pick(a.id)
    if core.ROOT != core.MAIN: there(core.profiles()[0])
    if p["root"] == core.MAIN: raise SystemExit("The first profile can't be removed; python3 install.py --uninstall removes everything")
    with core.lock("start", root=core.MAIN), core.lock("profiles", root=core.MAIN):
        cfg = core.load_config(p["root"]); prefix = cfg["space"] + " / "
        live = [t["where"].removeprefix(prefix) for t in core.terminals() if t.get("state") == "live" and (t.get("where") or "").startswith(prefix)]
        if live: raise SystemExit(f"Still open in {cfg['space']}: {', '.join(live)}. Close them first; nothing was removed")
        if cfg["notify"]["enabled"]:
            r = python(p["root"], "notify.py", "disable")
            if r.returncode: raise SystemExit("Its notifications could not be turned off: " + core.short(r.stderr, 200))
        kept = []
        for f, b in copy_for(p["root"]).items():
            file = os.path.join(p["root"], f)
            if not os.path.exists(file): continue
            with open(file, "rb") as h: same = h.read() == b
            if same: os.remove(file)
            else: kept.append(f)
        for d, _, _ in os.walk(p["root"], topdown=False):
            if os.path.basename(d) == "__pycache__": shutil.rmtree(d, ignore_errors=True)
            elif d != p["root"] and not os.listdir(d): os.rmdir(d)
        rows = [x for x in core.profiles() if x["root"] != p["root"]]
        if len(rows) > 1: save_list(rows)
        else: os.remove(os.path.join(core.MAIN, "profiles.json"))
    print(f"{p['name']} is removed. Its data, config and Claude folder are still there: {tilde(p['root'])}" + (f". Files you changed were kept: {', '.join(kept)}" if kept else ""))


def list_(a):
    rows = [{**p, "space": cfg["space"], "coordinator": cfg["coordinator"], "here": p["root"] == core.ROOT, "repo_roots": cfg["repo_roots"], "github": cfg["account"]["github"], "claude": cfg["account"]["claude_email"]} for p, cfg in core.everyone()]
    if a.json: print(json.dumps(rows, ensure_ascii=False)); return
    for x in rows: print(x["id"], x["name"], "space " + x["space"], "coordinator " + x["coordinator"], tilde(x["root"]), "repos " + (", ".join(x["repo_roots"]) or "none yet"), sep=" | ")
    if len(rows) == 1: print("Only one profile. Add another: profile.py add work --name Work --first-name Personal")


def main():
    p = argparse.ArgumentParser(description=__doc__); s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("list").add_argument("--json", action="store_true")
    a = s.add_parser("add", help="a new profile with its own folder, next to the first one"); a.add_argument("id"); a.add_argument("--name"); a.add_argument("--space"); a.add_argument("--coordinator"); a.add_argument("--root")
    a.add_argument("--first-name", help="name for the profile you already have, e.g. Personal")
    b = s.add_parser("set", help="change a profile; without an id: the one of this folder"); b.add_argument("id", nargs="?"); b.add_argument("--name"); b.add_argument("--space", help="also renames the space in Herdr")
    for x in (a, b):
        for k, h in ACCOUNT.items(): x.add_argument("--" + k.replace("_", "-"), help=h)
    s.add_parser("switch", help="show a profile's space, and start its coordinator if needed").add_argument("id")
    a = s.add_parser("check", help="what is ready and what is missing"); a.add_argument("id", nargs="?"); a.add_argument("--json", action="store_true"); a.add_argument("--here", action="store_true", help=argparse.SUPPRESS); a.add_argument("--due", type=float, help=argparse.SUPPRESS)
    s.add_parser("remove", help="forget a profile; its data stays").add_argument("id")
    a = s.add_parser("folder", help="add or remove a folder that holds repos"); a.add_argument("do", choices=["add", "remove"]); a.add_argument("path"); a.add_argument("--profile")
    s.add_parser("memory", help="copy the coordinator's memory from ~/.claude to this profile's Claude folder").add_argument("id")
    a = p.parse_args()
    {"list": list_, "add": add, "set": set_, "switch": switch, "check": check, "remove": remove, "folder": folder, "memory": memory}[a.cmd](a)


if __name__ == "__main__": main()
