"""Checks which accounts this profile really uses. Reads no token: it only asks the tools who is logged in."""
import json, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

UNSURE = "Could not check"  # a problem that starts like this may only be the network


def gh_dir(): return os.path.join(core.ROOT, "gh")


def gh_users(folder):
    """(active user, all users) for github.com in a gh config folder."""
    try:
        with open(os.path.join(folder, "hosts.yml"), encoding="utf-8") as f: text = f.read()
    except OSError: return "", []
    m = re.search(r"(?m)^github\.com:[ \t]*\n((?:[ \t]+.*\n?|[ \t]*\n)*)", text)
    block = m[1] if m else ""
    active = re.search(r"(?m)^[ ]{4}user:[ \t]*[\"']?([\w-]+)", block)
    return active[1] if active else "", re.findall(r"(?m)^[ ]{8}([\w-]+):", block)


def write_gh(folder, user):
    """A gh config that names the account and holds no token: gh finds that in the system's keyring, under this name."""
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for name, text in (("config.yml", 'version: "1"\ngit_protocol: ssh\n'), ("hosts.yml", f"github.com:\n    git_protocol: ssh\n    users:\n        {user}:\n    user: {user}\n")):
        fd, tmp = tempfile.mkstemp(dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8") as f: f.write(text)
        os.replace(tmp, os.path.join(folder, name))


def has_token(user, env):
    """Without a token for this user gh quietly uses another account's, so ask first. The token itself is thrown away unread."""
    try: return subprocess.run(["gh", "auth", "token", "--hostname", "github.com", "--user", user], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, env={**os.environ, **env}).returncode == 0
    except (OSError, subprocess.TimeoutExpired): return False


def gh_login(env):
    """(login, id) that GitHub itself reports; raises when it can't be asked."""
    r = core.sh(["gh", "api", "user", "--hostname", "github.com", "--jq", "{login,id}"], timeout=12, env=env)
    if r.returncode: raise RuntimeError(core.short(r.stderr, 160) or "no answer")
    d = json.loads(r.stdout)
    return d["login"], d["id"]


def login_help(): return f"GH_CONFIG_DIR={gh_dir()} gh auth login --hostname github.com --git-protocol ssh --skip-ssh-key"


def github_problem():
    """None when gh would act as the expected account right now, else what is wrong and what to do."""
    a, env = core.CFG["account"], core.gh_env()
    if not a["github"]: return None
    user = gh_users(gh_dir())[0]
    if not user: return f"GitHub is not set up for this profile yet. Run: profile.py set --github {a['github']}"
    if not has_token(user, env): return f"There is no GitHub login for {a['github']} on this computer. Log in, in your own terminal: {login_help()}"
    try: login, id = gh_login(env)
    except (RuntimeError, ValueError, KeyError, TypeError) as e: return f"{UNSURE} the GitHub login: {core.short(str(e), 160)}"
    if a["github_id"] and id == a["github_id"] and login.lower() != a["github"].lower(): return f"The GitHub account {a['github']} is now called {login}. If that is right: profile.py set --github {login}"
    if login.lower() != a["github"].lower(): return f"GitHub answers as {login}, but this profile expects {a['github']}. Log in as {a['github']}, in your own terminal: {login_help()}"
    if a["github_id"] and id != a["github_id"]: return f"The name {login} now belongs to another GitHub account (id {id}, expected {a['github_id']})"


def link_github(expected):
    """Find the login on this computer that answers as `expected`, even when gh saved it under an older name. Returns (id or None, note)."""
    found, notes = None, []
    for user in dict.fromkeys([gh_users(gh_dir())[0], expected, *gh_users(os.environ.get("GH_CONFIG_DIR") or os.path.expanduser("~/.config/gh"))[1]]):
        if not user: continue
        tmp = tempfile.mkdtemp()
        try:
            env = {"GH_CONFIG_DIR": tmp, "GH_TOKEN": "", "GITHUB_TOKEN": ""}; write_gh(tmp, user)
            if not has_token(user, env): continue
            login, id = gh_login(env)
        except (RuntimeError, ValueError, KeyError, TypeError) as e: notes.append(f"{UNSURE} {user}: {core.short(str(e), 120)}"); continue
        finally: shutil.rmtree(tmp, ignore_errors=True)
        if login.lower() == expected.lower(): found = (user, id); break
        notes.append(f"the login saved as {user} answers as {login}")
    if found:
        if gh_users(gh_dir())[0] != found[0]: write_gh(gh_dir(), found[0])
        return found[1], f"GitHub: {expected}" + (f" (gh saved this login under the older name {found[0]}; that still works)" if found[0].lower() != expected.lower() else "")
    if gh_users(gh_dir())[0] != expected: write_gh(gh_dir(), expected)
    return None, f"No GitHub login for {expected} yet" + (f" ({'; '.join(notes)})" if notes else "") + f". Log in, in your own terminal: {login_help()}"


def claude_cmd(*args):
    folder = core.claude_dir()
    return ["env", *([f"CLAUDE_CONFIG_DIR={folder}"] if folder else ["-u", "CLAUDE_CONFIG_DIR"]), core.binary("claude"), *args]


def claude_problem():
    want, folder = core.CFG["account"]["claude_email"], core.claude_dir()
    how = f"in your own terminal: {f'CLAUDE_CONFIG_DIR={folder} ' if folder else ''}claude auth login"
    if folder and not os.path.isdir(folder): return f"The Claude folder {folder} does not exist. Run: profile.py set --claude-dir own"
    if not want: return None
    r = core.sh(claude_cmd("auth", "status", "--json"), timeout=20)
    try: d = json.loads(r.stdout); email = d.get("email") or ""
    except (ValueError, AttributeError): return f"{UNSURE} the Claude login: {core.short(r.stderr, 160) or 'no answer'}"
    if not d.get("loggedIn"): return f"Claude is not logged in for this profile. Log in as {want}, {how}"
    if email.lower() != want.lower(): return f"Claude is logged in as {email or 'an account without an email'}, but this profile expects {want}. Log in again, {how}. To use the other account on purpose: profile.py set --claude-email {email or '<email>'}"


def problems(): return {k: v for k, v in (("Claude", claude_problem()), ("GitHub", github_problem())) if v}


def refresh(minutes):
    """Keep data/accounts.json fresh for the board and the notifications. Does nothing when the profile names no account."""
    a = core.CFG["account"]
    if not (a["github"] or a["claude_email"] or a["claude_dir"]):
        if os.path.exists(core.path("accounts.json")): os.remove(core.path("accounts.json"))
        return {}
    if core.due(core.read("accounts.json", {}).get("at"), minutes):
        found = problems()
        import worker
        try: lost = worker.lost_name()
        except (SystemExit, Exception): lost = ""  # Herdr is closed, or no session to look at
        if lost: found["Session"] = lost
        core.write("accounts.json", {"at": core.now(), "problems": found})
    return core.read("accounts.json", {})["problems"]
