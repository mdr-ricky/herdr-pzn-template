import json, os, subprocess, sys, unittest
from test_template import Base, ROOT

# One script plays every program. State is kept in files in the fake home; no test may reach the real ones.
FAKE = '''#!{py}
import json, os, sys
home, name, a = os.environ["HOME"], os.path.basename(sys.argv[0]), sys.argv[1:]
def load(n, d):
    try: return json.load(open(os.path.join(home, n)))
    except FileNotFoundError: return d
def save(n, v): json.dump(v, open(os.path.join(home, n), "w"))
open(os.path.join(home, "calls.jsonl"), "a").write(json.dumps([name, *a]) + "\\n")
spaces, tabs = load("spaces.json", []), load("tabs.json", [])
where = lambda t: next(s["name"] for s in spaces if s["id"] == t["space"]) + " / " + t["name"]
if name == "herdr-app":
    if a[0] == "ls": print(json.dumps({"spaces": spaces})); sys.exit()
    v = json.loads(a[2]) if a[2:] else {}
    if a[1] == "space.new": spaces.append({"id": "s%d" % (len(spaces) + 1), "name": v["name"]}); tabs.append({"space": spaces[-1]["id"], "name": v["tab"], "folder": v["folder"], "argv": v["argv"]})
    elif a[1] == "space.rename": next(s for s in spaces if s["id"] == v["id"])["name"] = v["name"]
    elif a[1] == "space.select": save("shown.json", v["id"])
    elif a[1] == "tab.new": tabs.append(v)
    save("spaces.json", spaces); save("tabs.json", tabs); print("{}")
elif name == "hc":
    term = lambda i, t: {"address": "t%d" % i, "state": "live", "where": where(t), "cwd": t["folder"], "status": load("status.json", {}).get(t["name"], "idle")}
    if a[0] == "ls": print(json.dumps({"terminals": [term(i, t) for i, t in enumerate(tabs) if not t.get("closed")]}))
    elif a[0] == "get":
        i = int(a[1][1:]); print(json.dumps({**term(i, tabs[i]), "status": {"state": "idle"}, "labels": {"where": where(tabs[i]), "herdr.tab": "tb"}, "foreground": {"pid": 100 + i, "argv": ["claude"]}}))
    elif a[0] == "send": save("sent.json", load("sent.json", []) + [a[1:]])
elif name == "gh":
    # hosts.yml picks the user; a user without a token silently becomes the last active account, as in the real gh
    import re
    text = open(os.path.join(os.environ.get("GH_CONFIG_DIR") or home + "/.config/gh", "hosts.yml")).read()
    user = re.search(r"(?m)^    user: (.+)", text)[1]
    tokens = load("tokens.json", {})
    if a[:2] == ["auth", "token"]: print("SECRET-TOKEN"); sys.exit(0 if a[a.index("--user") + 1] in tokens else 1)
    me = "env-account" if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") else tokens.get(user, tokens[load("active.json", "")])
    if a[:2] == ["api", "user"]:
        if os.path.exists(home + "/slow"): import time; time.sleep(30)
        if os.path.exists(home + "/offline"): sys.exit("no network")
        turn = load("switch.json", None)  # the login changes after N checks
        if turn is not None:
            if turn <= 0: me = tokens[load("active.json", "")]
            save("switch.json", turn - 1)
        print(json.dumps({"login": me, "id": sum(map(ord, me))}))
    elif "graphql" in a: print(json.dumps({"data": {"nodes": [None]}}))
    elif "--review-requested=@me" in a: print(json.dumps([{"number": 1, "title": "pr of " + me, "url": "u", "repository": {"nameWithOwner": me + "/repo"}, "author": {"login": "x"}, "createdAt": "2026-01-01", "updatedAt": "2026-01-01", "labels": [], "isDraft": False, "commentsCount": 0, "body": ""}]))
    else: print("[]")
elif name == "claude":
    who = load("claude.json", {}).get(os.environ.get("CLAUDE_CONFIG_DIR", "default"))
    print(json.dumps({"loggedIn": bool(who), "email": who}))
elif name == "launchctl": sys.exit(113 if a[0] == "print" else 0)
'''


class Profiles(Base):
    def setUp(self):
        super().setUp()
        self.env.pop("CLAUDE_CONFIG_DIR"); self.bin = os.path.join(self.tmp, ".local", "bin")
        for n in ("herdr-app", "hc", "gh", "claude", "osascript", "notify-send", "launchctl"): os.chmod(self.put(".local/bin/" + n, FAKE.replace("{py}", sys.executable)), 0o755)
        self.env.update(PATH=self.bin + os.pathsep + self.env["PATH"], GIT_CONFIG_GLOBAL=self.put("gitconfig", "[user]\n name = Global\n email = global@example.com\n"))
        for k in ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR"): self.env.pop(k, None)
        self.put("tokens.json", json.dumps({"home-user": "home-user", "old-work": "work-user"})); self.put("active.json", '"home-user"')
        self.put(".config/gh/hosts.yml", "github.com:\n    git_protocol: ssh\n    users:\n        old-work:\n        home-user:\n    user: home-user\n")
        self.put("claude.json", json.dumps({"default": "home@example.com", self.dir("work"): "work@example.com", self.dir("home"): "home@example.com"}))
        self.put(".claude/settings.json", "{}"); self.put(".claude/CLAUDE.md", "rules"); self.put("spaces.json", json.dumps([{"id": "s1", "name": "kerja"}]))
        self.install("--laptop", "orang-have"); self.work = self.rani + "-work"

    def dir(self, id): return os.path.join(self.tmp, ".claude-accounts", id)
    def add(self, *args, ok=True): return self.rani_py("profile", "add", "work", "--name", "Work", "--first-name", "Home", "--space", "acme.example", "--github", "work-user", "--claude-email", "work@example.com", "--git-name", "W", "--git-email", "work@example.com", *args, ok=ok)
    def set_home(self): return self.rani_py("profile", "set", "home", "--github", "home-user", "--claude-email", "home@example.com", "--git-email", "home@example.com", "--claude-dir", "own")
    def in_(self, root, name, *args, **k): return self.run_py("-I", os.path.join(root, "scripts", name + ".py"), *args, **k)
    def data(self, root, name): return json.loads(self.get(root, "data", name + ".json"))
    def cfg(self, root): return json.loads(self.get(root, "config.json"))
    def tabs(self): return json.loads(self.get("tabs.json"))
    def calls(self, name): return [c[1:] for c in map(json.loads, self.get("calls.jsonl").splitlines()) if c[0] == name]

    def repo(self, name="repo", remote=None, email=None):
        r = os.path.join(self.tmp, name); subprocess.run(["git", "init", "-q", "-b", "main", r], check=True, env=self.env)
        subprocess.run(["git", "-C", r, "commit", "-q", "--allow-empty", "-m", "x"], check=True, env=self.env)
        if remote: subprocess.run(["git", "-C", r, "remote", "add", "origin", remote], check=True, env=self.env)
        if email: subprocess.run(["git", "-C", r, "config", "user.email", email], check=True, env=self.env)
        return r

    def worker(self, root, id, repo, *args, ok=True): return self.in_(root, "worker", "start", id, "--repo", repo, "--title", id, "--task", "do it", *args, ok=ok)
    def guard(self, root, command, session="x", cwd=None, **env):
        # the hook inherits what the session was started with
        prefix = self.run_py("-c", "import sys; sys.path.insert(0, sys.argv[1]); import core, json; print(json.dumps(core.gh_env()))", os.path.join(root, "scripts"))
        r = subprocess.run([sys.executable, "-I", os.path.join(root, "scripts", "guard.py")], capture_output=True, text=True, env={**self.env, **json.loads(prefix), **env}, input=json.dumps({"session_id": session, "tool_name": "Bash", "cwd": cwd or root, "tool_input": {"command": command}}))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"] if r.stdout else None


class One(Profiles):
    def test_one_profile_is_unchanged(self):
        self.rani_py("start"); self.worker(self.rani, "a", self.repo())
        coordinator, worker = self.tabs()
        self.assertEqual(coordinator["argv"][0], "claude"); self.assertEqual(worker["argv"][0], "claude")
        self.assertFalse(os.path.exists(os.path.join(self.rani, "profiles.json"))); self.assertFalse(os.path.exists(os.path.join(self.rani, "gh")))
        self.rani_py("snapshot"); snap = self.data(self.rani, "snapshot"); self.assertIsNone(snap["config"]["profile"]); self.assertEqual(snap["accounts"], {})
        self.assertIsNone(self.guard(self.rani, "gh pr view 3")); self.assertNotIn("account", self.guard(self.rani, "gh pr create"))
        self.assertEqual(self.calls("gh") + self.calls("claude"), [])  # nothing asks about accounts
        self.assertIn("Only one profile", self.rani_py("profile", "list")); self.assertIn("no GitHub account named", self.rani_py("profile", "check", ok=None))


class Two(Profiles):
    def setUp(self): super().setUp(); self.added = self.add()

    def test_add(self):
        self.assertIn("older name old-work", self.added); self.assertNotIn("SECRET", self.added)
        c = self.cfg(self.work); a = c["account"]
        self.assertEqual((c["main"], c["space"], c["coordinator"], c["repo_roots"], a["github"], a["github_id"], a["claude_dir"]), (self.rani, "acme.example", "rani-work", [], "work-user", sum(map(ord, "work-user")), "~/.claude-accounts/work"))
        self.assertIn("old-work", self.get(self.work, "gh/hosts.yml"))
        self.assertFalse([f for f in self.files() if "SECRET" in open(f, errors="replace").read() and "/bin/" not in f])
        for f in ("rani-settings.json", "worker-settings.json"): self.assertIn(self.work + "/scripts/guard.py", self.get(self.work, f)); self.assertNotIn(self.rani + "/scripts", self.get(self.work, f))
        self.assertEqual(os.path.realpath(self.dir("work") + "/settings.json"), os.path.join(self.tmp, ".claude", "settings.json"))
        self.assertIn("already a profile", self.rani_py("profile", "add", "work", ok=False))
        self.assertIn("next to", self.rani_py("profile", "add", "x", "--root", self.rani + "/x", ok=False))
        self.assertIn("already uses the space", self.rani_py("profile", "add", "x", "--space", "KERJA", ok=False))
        self.assertIn("already uses the coordinator", self.rani_py("profile", "add", "x", "--coordinator", "rani", ok=False))
        self.assertIn("already called rani", self.in_(self.work, "name", "set", "Rani", ok=False))

    def test_data_is_separate(self):
        self.rani_py("inbox", "add", "for home"); self.in_(self.work, "inbox", "add", "for work"); self.in_(self.work, "tracker", "add", "x", "X")
        self.assertIn("for home", self.rani_py("inbox", "list")); self.assertNotIn("for work", self.rani_py("inbox", "list")); self.assertEqual(self.rani_py("tracker", "list"), "")
        self.in_(self.work, "start"); self.in_(self.work, "inbox", "send", "i1", "hello")
        self.assertEqual(len(json.loads(self.get("sent.json"))), 1); t = self.tabs()[0]
        self.assertEqual((t["name"], t["folder"]), ("rani-work", self.work))
        self.assertEqual(t["argv"][:2], ["env", "CLAUDE_CONFIG_DIR=" + self.dir("work")]); self.assertIn("GIT_AUTHOR_EMAIL=work@example.com", t["argv"]); self.assertIn("GH_CONFIG_DIR=" + self.work + "/gh", t["argv"])
        self.assertIn("is not running", self.rani_py("inbox", "send", "i1", "hello", ok=False))  # never the other profile's coordinator

    def test_worker_names_limit_and_dotted_space(self):
        self.in_(self.work, "start"); self.rani_py("start"); a, b = self.repo("a"), self.repo("b")
        self.worker(self.work, "x", a); brief = self.tabs()[-1]["task"]
        self.assertIn("session `rani-work`", brief); self.assertIn(self.work + "/scripts/tracker.py", brief)
        self.assertIn("w-x |", self.in_(self.work, "worker", "list")); self.assertEqual(self.rani_py("worker", "list"), "")
        self.assertIn("already running in Work", self.worker(self.rani, "x", b, ok=False))
        tabs = self.tabs(); tabs[-1]["closed"] = True; self.put("tabs.json", json.dumps(tabs))
        self.assertIn("already has an open item x", self.worker(self.rani, "x", b, ok=False))
        tabs[-1].pop("closed"); self.put("tabs.json", json.dumps(tabs))
        c = self.cfg(self.rani); c["max_workers"] = 1; self.put(self.rani + "/config.json", json.dumps(c))
        self.assertIn("all profiles together", self.worker(self.rani, "y", b, ok=False)); self.assertIn("all profiles together", self.worker(self.work, "y", b, ok=False))

    def test_commits_use_the_profile(self):
        self.in_(self.work, "start"); self.worker(self.work, "x", self.repo()); t = self.tabs()[-1]
        env = [x for x in t["argv"][1:t["argv"].index("claude")]]
        out = subprocess.run(["env", *env, "git", "-C", t["folder"], "var", "GIT_AUTHOR_IDENT"], capture_output=True, text=True, env=self.env).stdout
        self.assertTrue(out.startswith("W <work@example.com>"), out)

    def test_misfit_repo(self):
        self.in_(self.work, "start"); self.rani_py("start"); self.set_home()
        mine = self.repo("code/mine", email="home@example.com"); self.rani_py("profile", "folder", "add", os.path.join(self.tmp, "code"))
        out = self.worker(self.work, "x", mine, ok=False); self.assertIn("repo folder of Home", out); self.assertIn("commits as home@example.com", out)
        self.assertEqual(self.data(self.work, "tracker")["items"] if os.path.exists(self.work + "/data/tracker.json") else {}, {})
        self.rani_py("profile", "set", "work", "--ssh-host", "work.example"); self.assertIn("SSH host github.com", self.worker(self.work, "y", self.repo("z", "git@github.com:a/b.git"), ok=False))
        self.worker(self.work, "y", self.repo("ok", "git@work.example:a/b.git")); self.worker(self.work, "x", mine, "--other-identity")

    def test_repo_folders(self):
        self.assertIn("no repo folders yet", self.in_(self.work, "worker", "repos", ok=False))
        self.assertIn("no repo folders yet", self.rani_py("profile", "check", "work", ok=None))
        r = self.repo("w/one"); self.rani_py("profile", "folder", "add", os.path.dirname(r), "--profile", "work")
        self.assertIn(r, self.in_(self.work, "worker", "repos")); self.assertNotIn("w", self.cfg(self.rani)["repo_roots"])
        self.assertIn("already belongs to Work", self.rani_py("profile", "folder", "add", os.path.dirname(r), ok=False))
        self.rani_py("profile", "folder", "remove", os.path.dirname(r), "--profile", "work"); self.assertEqual(self.cfg(self.work)["repo_roots"], [])

    def test_github_mismatch(self):
        self.in_(self.work, "forge", "refresh"); prs = lambda: [x["title"] for x in self.data(self.work, "forge")["prs"]]
        self.assertEqual(prs(), ["pr of work-user"])
        self.put("tokens.json", json.dumps({"home-user": "home-user"}))  # the token is gone: the real gh now answers as home-user
        self.in_(self.work, "forge", "refresh"); f = self.data(self.work, "forge")
        self.assertEqual(prs(), ["pr of work-user"]); self.assertIn("no GitHub login for work-user", f["errors"]["GitHub account"])
        self.assertIn("no GitHub login", self.worker(self.work, "x", self.repo(), ok=False)); self.assertIn("no GitHub login", self.rani_py("profile", "check", "work", ok=False))
        self.put("tokens.json", json.dumps({"home-user": "home-user", "old-work": "third"})); self.assertIn("answers as third, but this profile expects work-user", self.rani_py("profile", "check", "work", ok=False))

    def test_github_login_changes_during_a_fetch(self):
        self.put("switch.json", "1"); self.in_(self.work, "forge", "refresh"); f = self.data(self.work, "forge")
        self.assertEqual(f["prs"], []); self.assertIn("answers as home-user", f["errors"]["GitHub account"])

    def test_github_renamed_token_env_and_other_account(self):
        self.env["GH_TOKEN"] = "x"; self.in_(self.work, "forge", "refresh"); self.assertEqual(self.data(self.work, "forge")["prs"][0]["title"], "pr of work-user"); self.env.pop("GH_TOKEN")
        self.rani_py("profile", "set", "work", "--github", "home-user"); self.put("offline", ""); self.in_(self.work, "forge", "refresh")
        self.assertEqual(self.data(self.work, "forge")["prs"], []); os.remove(os.path.join(self.tmp, "offline"))  # rows of the account it used before are gone
        c = self.cfg(self.work); c["account"]["github"] = "before"; self.put(self.work + "/config.json", json.dumps(c)); self.assertIn("is now called home-user", self.rani_py("profile", "check", "work", ok=False))

    def test_claude_mismatch(self):
        who = json.loads(self.get("claude.json")); who[self.dir("work")] = "home@example.com"; self.put("claude.json", json.dumps(who))
        for out in (self.in_(self.work, "start", ok=False), self.rani_py("profile", "check", "work", ok=False), self.worker(self.work, "x", self.repo(), ok=False) if self.put("spaces.json", json.dumps([{"id": "s1", "name": "kerja"}, {"id": "s2", "name": "acme.example"}])) else ""): self.assertIn("logged in as home@example.com, but this profile expects work@example.com", out)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "tabs.json")))
        self.in_(self.work, "profile", "check", "--due", "5"); self.in_(self.work, "snapshot"); self.assertIn("Claude", self.data(self.work, "snapshot")["accounts"])
        who.pop(self.dir("work")); self.put("claude.json", json.dumps(who)); self.assertIn("not logged in for this profile", self.in_(self.work, "start", ok=False))

    def test_guard(self):
        self.in_(self.work, "start"); self.set_home(); self.worker(self.work, "x", self.repo(remote=os.path.join(self.tmp, "remote.git"))); w = self.data(self.work, "tracker")["items"]["x"]["worker"]
        push = lambda root, sid: self.guard(root, "git push -u origin feature/x", sid, w["worktree"])
        self.assertIsNone(push(self.work, w["session"])); self.assertIn("pushes to a git server", push(self.rani, w["session"])); self.assertIn("pushes to a git server", push(self.work, "unknown"))
        other = self.repo("other"); own = "git push -u origin feature/x"; ask = lambda c, cwd: self.guard(self.work, c, w["session"], cwd)
        for c in (f"env -C {other} {own}", f"env -C{other} {own}", f"env --chdir={other} {own}", f"env -C .. {own}", f"env -i {own}", f"sudo -D {other} {own}", f"env -C '$X' {own}"): self.assertIsNotNone(ask(c, w["worktree"]), c)
        alias = lambda n, v: subprocess.run(["git", "-C", w["worktree"], "config", "alias." + n, v], check=True, env=self.env)
        for n, v in (("p1", "!GIT_SSH_COMMAND=x " + own), ("p2", "!HOME=/x " + own), ("p3", "!unset HOME; " + own), ("ok", "!" + own), ("g1", "!GH_CONFIG_DIR=/x gh pr view 3"), ("g2", "!env -u GH_CONFIG_DIR gh pr view 3")): alias(n, v)
        for c in ("git g1", "git g2", "GH_CONFIG_\\\nDIR=/x gh pr view 3", "GH_CONFIG_\\\nDIR=/x gh pr create"): self.assertIn("chooses its own", ask(c, w["worktree"]) or "", c)
        for c in ("git ok", own + " \\\n  --quiet", f'echo "${{HOME}}/x" && {own}'): self.assertIsNone(ask(c, w["worktree"]), c)
        for c in (f"export GIT_SSH_COMMAND=x; {own}", f"GIT_DIR=/x; export GIT_DIR; {own}", f"export GI''T_DIR=/x && {own}", f"env -uGIT_SSH_COMMAND {own}", f"GIT_CONFIG_COUNT=1 sh -c '{own}'", f"HOME=/x {own}", f"unset HOME; {own}", f"declare -x GITLAB_HOST=x; {own}", f"env -u HOME {own}", f"env -uHOME {own}", f"env --unset=HOME {own}", f"unset -v HOME; {own}", f"HOME+=/x {own}", f"GIT_SSH_\\\nCOMMAND=x {own}", "git p1", "git p2", "git p3"): self.assertIsNotNone(ask(c, w["worktree"]), c)
        for c in (own, f"cd {w['worktree']} && {own}", f"GIT_TERMINAL_PROMPT=0 {own}", f"git commit --allow-empty -m 'home page' && {own}"): self.assertIsNone(ask(c, w["worktree"]), c)
        os.makedirs(self.tmp + "/far/deep"); os.symlink(self.tmp + "/far/deep", w["worktree"] + "/link")  # link/.. is /far for env and git, not the worktree
        for c in (f"env -C link/.. {own}", f"git -C link/.. push -u origin feature/x"): self.assertIsNotNone(ask(c, w["worktree"]), c)
        self.assertIsNone(ask(f"env -C {w['worktree']} {own}", other)); self.assertIsNotNone(ask(f"env -C {w['worktree']} true; {own}", other)); self.assertIsNone(ask(f"env FOO=1 {own}", w["worktree"]))
        self.assertIn("as work-user", self.guard(self.work, "gh pr create")); self.assertIn("as home-user", self.guard(self.rani, "gh pr create")); self.assertIsNone(self.guard(self.work, "gh pr view 3"))
        for c in ("GH_CONFIG_DIR=/x gh pr view 3", "export GITHUB_TOKEN=x; gh pr view 3", "env -u GH_TOKEN gh pr list"): self.assertIn("chooses its own", self.guard(self.work, c), c)
        self.assertIn("does not use the profile's GitHub login", self.guard(self.work, "gh pr view 3", GH_CONFIG_DIR="/other"))
        subprocess.run(["git", "-C", w["worktree"], "remote", "set-url", "origin", "https://github.com/a/b.git"], check=True, env=self.env); self.assertIn("another address", push(self.work, w["session"]))
        store = self.data(self.work, "tracker"); store["items"]["x"]["worker"]["push_url"] = "https://github.com/a/b.git"; self.put(self.work + "/data/tracker.json", json.dumps(store)); self.assertIsNone(push(self.work, w["session"]))
        self.put("tokens.json", json.dumps({"home-user": "home-user"}))
        for c in ("gh pr view 3", "gh pr create", "gh api repos/a/b"): self.assertIn("no GitHub login for work-user", self.guard(self.work, c), c)
        self.assertIn("no GitHub login", push(self.work, w["session"])); self.assertIsNone(self.guard(self.work, "gh --version"))
        for c, why in (("worker.py relink x", "identity"), ("profile.py set work --github y", "accounts"), ("profile.py add z", "adds"), ("profile.py remove work", "removes"), ("profile.py folder add /x", "repo folders"), ("profile.py memory home", "memory"), ("worker.py start y --repo . --title y --other-identity", "another profile"), ("worker.py start y --repo . --title y --oth", "another profile")):
            self.assertIn(why, self.guard(self.work, "python3 -I scripts/" + c), c)
        for c in ("sh -c 'python3 -I scripts/worker.py relink x'", "python3 -c \"import subprocess; subprocess.run(['python3','scripts/worker.py','relink','x'])\""): self.assertIsNotNone(self.guard(self.work, c), c)
        self.put("tokens.json", json.dumps({"home-user": "home-user", "old-work": "work-user"}))
        for c in ("env -i gh pr view 3", "env - gh pr view 3", "env -iu X sh -c 'gh pr view 3'", "sudo gh pr view 3", "gh pr view 3; env -i gh pr view 3", "exec -c gh pr view 3", "exec -lc gh pr view 3", "exec -a x -c gh pr view 3", "env -S '-i gh pr view 3'", "env -v - gh pr view 3", "env -uGH_CONFIG_DIR gh pr view 3", "env --unset=GH_CONFIG_DIR gh pr view 3", "env -vuGH_TOKEN gh pr view 3", "GH_CONFIG\"\"_DIR=/x gh pr view 3", "export GH_CON''FIG_DIR=/x; gh pr view 3", "unset GH_''CONFIG_DIR; gh pr view 3", "GH_TOKEN=x; echo $(gh pr view 3)", "echo $(gh pr view 3) $(GH_TOKEN=x gh pr view 4)", "export GH_CONFIG_DIR=/x; echo \"$(gh pr view 3)\""): self.assertRegex(self.guard(self.work, c) or "", "without this session's settings|chooses its own GitHub login", c)
        for c in ("python3 -X dev scripts/worker.py relink x", "python3 -W ignore scripts/worker.py relink x", "python3 -m worker relink x", "python3 -mworker relink x", "python3 -Im scripts.profile set --github y", "uv run scripts/worker.py relink x", "python3 -X dev scripts/cleanup.py remove x", "python3 scripts/WORKER.py relink x"): self.assertIsNotNone(self.guard(self.work, c), c)
        for c in ("env FOO=1 gh pr view 3", "env -u FOO gh pr view 3", "exec -l gh pr view 3", "grep relink scripts/worker.py", "python3 -I scripts/tracker.py progress x 'remove set add'", "worker.py list", "profile.py list", "profile.py check", "profile.py switch home", "worker.py relink --help"): self.assertIsNone(self.guard(self.work, c if " scripts/" in c or "gh pr" in c else "python3 -I scripts/" + c), c)

    def test_guard_asks_before_its_hook_times_out(self):
        self.put("tokens.json", json.dumps({"home-user": "home-user", "old-work": "work-user"})); self.put("slow", "")
        t = self.get(self.work, "scripts/guard.py"); self.assertIn("LIMIT = 20 ", t); self.put(self.work + "/scripts/guard.py", t.replace("LIMIT = 20 ", "LIMIT = 1 "))
        start = __import__("time").time(); self.assertIn("took too long", self.guard(self.work, "gh pr view 3")); self.assertLess(__import__("time").time() - start, 8)

    def test_relink(self):
        self.in_(self.work, "start"); self.worker(self.work, "x", self.repo()); w = self.data(self.work, "tracker")["items"]["x"]["worker"]; i = len(self.tabs()) - 1
        new = "11111111-2222-3333-4444-555555555555"; live = lambda **k: self.put(self.dir("work") + f"/sessions/{100 + i}.json", json.dumps({"pid": 100 + i, "sessionId": new, "name": "copy (Branch)", "cwd": w["worktree"], **k}))
        self.assertIn("no entry", self.in_(self.work, "worker", "relink", "x", ok=False))
        live(cwd=self.tmp); self.assertIn("not in the worker's worktree", self.in_(self.work, "worker", "relink", "x", ok=False)); live(pid=5); self.assertIn("does not match", self.in_(self.work, "worker", "relink", "x", ok=False))
        self.assertEqual(self.data(self.work, "tracker")["items"]["x"]["worker"], w); live()
        self.in_(self.work, "worker", "relink", "x"); now = self.data(self.work, "tracker")["items"]["x"]["worker"]
        self.assertEqual((now["session"], now["past"]), (new, [w["session"]])); self.assertEqual(json.loads(self.get("sent.json")), [[w["terminal"], "/rename w-x"]])
        self.assertIsNotNone(self.guard(self.work, "git push -u origin feature/x", w["session"], w["worktree"])); self.assertIsNone(self.guard(self.work, "git push -u origin feature/x", new, w["worktree"]))
        r = subprocess.run([sys.executable, "-I", self.work + "/scripts/guard.py", "--deny", "x"], capture_output=True, text=True, env=self.env, input=json.dumps({"tool_name": "Execute", "cwd": self.work, "tool_input": {"command": "python3 -I scripts/worker.py relink x"}})); self.assertIn('"deny"', r.stdout)
        self.assertIn("already linked", self.in_(self.work, "worker", "relink", "x"))
        day = __import__("datetime").date.today().isoformat(); u = lambda sid, start, cost: self.put(self.work + f"/data/usage/{day}_{sid}.json", json.dumps({"session": sid, "day": day, "at": day, "start": start, "cost": cost}))
        u(w["session"], 0, 4); u(new, 4, 5); self.in_(self.work, "snapshot"); self.assertEqual(self.data(self.work, "snapshot")["items"][0]["usage"]["cost"], 5)

    def test_usage_goes_to_the_right_profile(self):
        self.set_home(); self.in_(self.work, "start"); self.worker(self.work, "x", self.repo()); sid = self.data(self.work, "tracker")["items"]["x"]["worker"]["session"]
        def status(session, cwd="/", folder=None):  # the shared settings.json always runs the first profile's script
            self.env.pop("CLAUDE_CONFIG_DIR", None); self.env.update({"CLAUDE_CONFIG_DIR": folder} if folder else {}); self.rani_py("usage", stdin=json.dumps({"session_id": session, "cwd": cwd, "cost": {"total_cost_usd": 1}, "rate_limits": {"five_hour": {"used_percentage": 9}}}))
        has = lambda root, s: os.path.isdir(root + "/data/usage") and any(s in f for f in os.listdir(root + "/data/usage"))
        status(sid); self.assertTrue(has(self.work, sid)); self.assertFalse(has(self.rani, sid))
        self.put(self.dir("work") + "/.claude.json", json.dumps({"oauthAccount": {"emailAddress": "other@example.com"}})); status("s-dir", folder=self.dir("work")); self.assertTrue(has(self.work, "s-dir"))
        status("s-home", folder=self.dir("home")); self.assertTrue(has(self.rani, "s-home")); self.env.pop("CLAUDE_CONFIG_DIR", None)
        for s, k in (("s-cwd", {"cwd": self.work}), ("s-any", {}), ("s-other", {"folder": self.dir("tss")})):  # a Claude folder that no profile uses
            status(s, **k); self.assertFalse(has(self.work, s) or has(self.rani, s), s)
        for f in os.listdir(self.work + "/data/usage"):
            if "s-dir" not in f: os.remove(self.work + "/data/usage/" + f)
        self.in_(self.work, "snapshot"); self.assertIsNone(self.data(self.work, "snapshot")["limits"])  # quota of another account

    def test_usage_in_a_shared_claude_folder_goes_by_folder(self):
        for root in (self.rani, self.work):
            cfg = json.loads(self.get(root, "config.json")); cfg.setdefault("account", {})["claude_dir"] = ""; self.put(root + "/config.json", json.dumps(cfg))
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        for s, cwd in (("s-work", self.work), ("s-any", "/")): self.rani_py("usage", stdin=json.dumps({"session_id": s, "cwd": cwd}))
        has = lambda root, s: any(s in f for f in os.listdir(root + "/data/usage"))
        self.assertTrue(has(self.work, "s-work") and has(self.rani, "s-any"))

    def test_set_space_and_switch(self):
        self.rani_py("start"); self.rani_py("profile", "set", "home", "--space", "site.example"); self.assertEqual(json.loads(self.get("spaces.json"))[0]["name"], "site.example")
        self.assertIn("already running", self.rani_py("start")); self.assertIn("already uses the space", self.rani_py("profile", "set", "home", "--space", "acme.example", ok=False)); self.assertIn("characters", self.rani_py("profile", "set", "home", "--space", "a / b", ok=False))
        self.rani_py("profile", "switch", "work"); self.assertEqual([t["name"] for t in self.tabs()], ["rani", "rani-work"]); self.in_(self.work, "profile", "switch", "Home"); self.assertEqual(json.loads(self.get("shown.json")), "s1"); self.assertEqual(len(self.tabs()), 2)

    def test_memory_is_copied_not_moved(self):
        part = "projects/" + __import__("re").sub("[^A-Za-z0-9]", "-", self.rani) + "/memory/"
        self.put(".claude/" + part + "MEMORY.md", "old"); self.put(".claude/" + part + "a.md", "a"); self.put(".claude/projects/other/memory/z.md", "z")
        self.assertIn("already has its memory", self.rani_py("profile", "memory", "home", ok=False)); self.set_home(); self.put(self.dir("home") + "/" + part + "MEMORY.md", "new")
        self.assertIn("Not overwritten", self.rani_py("profile", "memory", "home")); self.assertEqual((self.get(self.dir("home"), part, "MEMORY.md"), self.get(self.dir("home"), part, "a.md"), self.get(".claude", part, "a.md")), ("new", "a", "a"))
        self.assertIn("no memory", self.rani_py("profile", "memory", "work")); self.assertFalse(os.path.exists(self.dir("work") + "/projects"))

    def test_check_shows_what_is_not_shared(self):
        self.put(".claude.json", json.dumps({"mcpServers": {"figures": {"env": {"K": "TOPSECRET"}}}, "oauthAccount": {"x": 1}})); out = self.rani_py("profile", "check", "work", ok=None)
        self.assertIn("figures", out); self.assertNotIn("TOPSECRET", out); self.assertIn("not shared: login, history, memory and folder trust", out); self.assertFalse(os.path.exists(self.dir("work") + "/.claude.json"))
        os.remove(self.dir("work") + "/CLAUDE.md"); self.assertIn("missing here: CLAUDE.md", self.rani_py("profile", "check", "work", ok=None)); self.put(self.dir("work") + "/CLAUDE.md", "own"); self.assertIn("separate from ~/.claude", self.rani_py("profile", "check", "work", ok=None))
        self.put(".config/herdr-app/mods/claude-accounts/mod.json", "{}"); self.put(".config/herdr-app/data/claude-accounts/spaces.tsv", "# x\ns1\ttss\n"); self.assertIn(".claude-accounts/tss", self.rani_py("profile", "check", "home", ok=None))

    def test_notifications_name_the_profile(self):
        self.in_(self.work, "tracker", "add", "x", "X"); s = __import__("socket").socket(__import__("socket").AF_UNIX); self.addCleanup(s.close); self.env["HC_SOCKET"] = os.path.join(self.tmp, "s"); s.bind(self.env["HC_SOCKET"]); s.listen(9)
        for r in (self.work, self.rani): c = self.cfg(r); c["notify"] = {"enabled": True}; self.put(r + "/config.json", json.dumps(c)); self.in_(r, "notify", "run")
        self.in_(self.work, "tracker", "set", "x", "--decision", "a or b?"); who = json.loads(self.get("claude.json")); who[self.dir("work")] = "z@example.com"; self.put("claude.json", json.dumps(who)); os.remove(self.work + "/data/accounts.json")
        for r in (self.work, self.rani): self.in_(r, "notify", "run")
        sent = self.calls("osascript") + self.calls("notify-send"); self.assertEqual(len(sent), 1); self.assertEqual(sent[0][-2], "Rani Work · Work"); self.assertIn("Worker x needs a decision", sent[0][-1]); self.assertIn("Check Claude: see the Board", sent[0][-1])

    def test_remove_and_add_again(self):
        self.in_(self.work, "inbox", "add", "keep me"); self.in_(self.work, "start"); self.assertIn("Close them first", self.rani_py("profile", "remove", "work", ok=False)); self.assertIn("can't be removed", self.rani_py("profile", "remove", "home", ok=False))
        self.put("tabs.json", "[]"); self.rani_py("profile", "remove", "work"); self.assertFalse(os.path.exists(self.work + "/scripts")); self.assertFalse(os.path.exists(self.rani + "/profiles.json"))
        self.add(); self.assertIn("keep me", self.in_(self.work, "inbox", "list"))

    def test_install_updates_every_folder(self):
        doctor = lambda: self.run_py(os.path.join(ROOT, "install.py"), "--herdr-home", self.herdr, "--doctor", ok=None)
        self.assertIn(f"ok    profile folder {self.work} has this version", doctor()); self.put(self.work + "/scripts/core.py", self.get(self.work, "scripts/core.py") + "# old\n"); out = doctor(); self.assertIn(f"FIX   profile folder {self.work}", out); self.assertIn("FIX   work: same version", out); self.assertNotIn("Traceback", out)
        self.assertIn("same version", self.rani_py("profile", "check", "work", ok=False)); before = self.cfg(self.work); self.install(); self.assertIn("ok    profile folder", doctor()); self.assertIn("0 files written", self.install()); self.assertEqual(self.cfg(self.work), before)
        self.in_(self.work, "inbox", "add", "x"); self.install("--uninstall"); self.assertFalse(os.path.exists(self.work + "/scripts")); self.assertTrue(os.path.exists(self.work + "/data/inbox.json")); self.assertTrue(os.path.exists(self.work + "/config.json")); self.install(); self.assertIn("x", self.in_(self.work, "inbox", "list"))

    def test_uninstall_right_after_add(self): self.install("--uninstall"); self.assertFalse(os.path.exists(self.work + "/scripts")); self.assertFalse(os.path.exists(self.rani + "/scripts"))


class Migration(Profiles):
    def test_existing_data_and_running_worker_survive(self):
        self.rani_py("start"); self.worker(self.rani, "a", self.repo()); self.rani_py("inbox", "add", "mine"); before = {n: self.get(self.rani, "data", n + ".json") for n in ("inbox", "tracker")}; cfg = self.cfg(self.rani)
        self.add(); self.install(); self.install()
        self.assertEqual(before, {n: self.get(self.rani, "data", n + ".json") for n in ("inbox", "tracker")}); self.assertEqual(self.cfg(self.rani), cfg)
        self.rani_py("tracker", "progress", "a", "still here"); w = self.data(self.rani, "tracker")["items"]["a"]["worker"]
        self.set_home(); self.put(f".claude/projects/p/{w['session']}.jsonl", json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n"); self.assertIn('"hi"', self.rani_py("tracker", "session", "a"))  # a transcript from before the move

    def test_writers_do_not_lose_updates(self):
        self.add(); jobs = [subprocess.Popen([sys.executable, "-I", os.path.join(r, "scripts", "profile.py"), "folder", "add", d], env=self.env, stdout=subprocess.DEVNULL) for r, n in ((self.rani, "h"), (self.work, "w")) for i in range(4) for d in [os.path.join(self.tmp, n + str(i))] if not os.makedirs(d)]
        self.assertEqual([j.wait() for j in jobs], [0] * 8); self.assertEqual((sum("/h" in x for x in self.cfg(self.rani)["repo_roots"]), len(self.cfg(self.work)["repo_roots"])), (4, 4))


if __name__ == "__main__":
    unittest.main()
