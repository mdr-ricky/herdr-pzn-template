import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAKE = '''#!{py}
import json, os, sys
d = json.load(open(os.environ["FAKE_MM"]))
a = [x for x in sys.argv[1:] if x != "--json"]
print(json.dumps(d[a[0]] if a[0] != "read" else d["read"][a[1]]))
'''


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.tmp = os.path.realpath(t.name)
        self.herdr, self.rani = os.path.join(self.tmp, "herdr app"), os.path.join(self.tmp, "rani ku")
        self.put("herdr app/mods/sheet-side/main.js", 'svg(`mods/workspace-chrome/${name}.svg`); svg("mods/files/file.svg"); openOverlay({ mod: "sheet-side" }); svg("icons/shell.svg")')
        self.put("claude/settings.json", json.dumps({"model": "opus", "statusLine": {"type": "command", "command": "printf 'lama'"}}))
        self.env = {**os.environ, "HOME": self.tmp, "CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "claude"), "FAKE_MM": os.path.join(self.tmp, "mm.json")}

    def put(self, name, text):
        p = os.path.join(self.tmp, name); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f: f.write(text)
        return p

    def get(self, *parts):
        with open(os.path.join(self.tmp, *parts)) as f: return f.read()

    def run_py(self, *args, ok=True, stdin=None):
        r = subprocess.run([sys.executable, *args], capture_output=True, text=True, env=self.env, input=stdin)
        if ok is not None: self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def install(self, *args): return self.run_py(os.path.join(ROOT, "install.py"), "--herdr-home", self.herdr, "--rani-home", self.rani, *args)
    def rani_py(self, name, *args, **k): return self.run_py("-I", os.path.join(self.rani, "scripts", name + ".py"), *args, **k)
    def files(self): return sorted(os.path.join(d, f) for d, _, fs in os.walk(self.tmp) for f in fs)


class Install(Base):
    def test_dry_run_writes_nothing(self):
        before = self.files(); self.install("--dry-run"); self.assertEqual(before, self.files())

    def test_install_update_uninstall(self):
        shipped = self.get("herdr app/mods/sheet-side/main.js")
        self.put("herdr app/layouts/rani.json", "punya orang")
        self.install("--statusline", "--repo-root", "~/kode", "--gitlab-host", "gitlab.com", "--max-workers", "3")
        self.assertEqual(self.get("herdr app/mods/sheet-side/main.js"), shipped)
        self.assertEqual(self.get("herdr app/mods/rani-side/main.js"), 'svg(`mods/rani/icons/${name}.svg`); svg("mods/rani/icons/file.svg"); openOverlay({ mod: "rani-side" }); svg("icons/shell.svg")')
        layout = self.get("herdr app/layouts/rani.json"); json.loads(layout)
        self.assertIn('"mod": "rani-side"', layout); self.assertIn('"mod": "sheet-pane"', layout)  # absent mod: Herdr's own id stays
        self.assertIn(json.dumps(self.rani), self.get("herdr app/mods/rani/local.js"))
        backups = [f for f in self.files() if "/backups/" in f]
        self.assertEqual(len(backups), 1); self.assertEqual(open(backups[0]).read(), "punya orang")
        cfg = json.loads(self.get("rani ku/config.json"))
        self.assertEqual((cfg["max_workers"], cfg["repo_roots"], cfg["gitlab_hosts"], cfg["github"]), (3, ["~/kode"], ["gitlab.com"], False))
        once = self.get("claude/settings.json")
        self.assertIn("0 files written", self.install("--statusline"))
        self.assertEqual(json.loads(self.get("rani ku/config.json")), cfg); self.assertEqual(self.get("claude/settings.json"), once)
        # the wrapped status line still prints the old one, and records the session
        cmd = json.loads(once)["statusLine"]["command"].replace("python3", f"'{sys.executable}'", 1)
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True, input=json.dumps({"session_id": "abc", "cost": {"total_cost_usd": 1.5}}))
        self.assertEqual(out.stdout, "lama"); self.assertEqual(len(os.listdir(os.path.join(self.rani, "data", "usage"))), 1)
        self.put("herdr app/mods/rani/jsconfig.json", "{}")  # Herdr writes this one
        self.install("--uninstall")
        self.assertEqual(json.loads(self.get("claude/settings.json")), {"model": "opus", "statusLine": {"type": "command", "command": "printf 'lama'"}})
        self.assertFalse(os.path.exists(os.path.join(self.herdr, "mods", "rani"))); self.assertFalse(os.path.exists(os.path.join(self.herdr, "mods", "rani-side")))
        self.assertEqual(self.get("herdr app/mods/sheet-side/main.js"), shipped)
        self.assertTrue(os.path.exists(os.path.join(self.rani, "config.json")))

    def test_status_line_backups_and_warning(self):
        backups = lambda: [json.loads(self.get("claude", f)) for f in sorted(os.listdir(os.path.join(self.tmp, "claude"))) if ".bak-rani" in f]
        first = json.loads(self.get("claude/settings.json"))
        self.install("--statusline"); self.install("--uninstall"); self.install("--statusline"); self.assertEqual(len(backups()), 3); self.assertEqual(backups()[0], first)
        now = json.loads(self.get("claude/settings.json")); now["statusLine"]["command"] += " # mine"; self.put("claude/settings.json", json.dumps(now))
        self.assertIn("WARNING: the status line", self.install("--uninstall")); self.assertEqual(json.loads(self.get("claude/settings.json")), now)

    def test_folders_are_private(self):
        self.install(); mode = lambda *p: os.stat(os.path.join(self.rani, *p)).st_mode & 0o777
        self.assertEqual((mode(), mode("data")), (0o700, 0o700))
        os.chmod(self.rani, 0o755); os.chmod(os.path.join(self.rani, "data"), 0o755); self.install(); self.assertEqual((mode(), mode("data")), (0o700, 0o700))

    def test_text_that_looks_like_an_option(self):
        self.install(); self.rani_py("tracker", "add", "x", "X")
        self.assertIn("i1", self.rani_py("inbox", "capture", "--note-only", "--", "-h")); self.assertIn('"title": "-h"', self.rani_py("inbox", "show", "--", "i1"))
        for script, args in (("inbox", ["send", "--choice", "--", "i1", "-h"]), ("tracker", ["send", "--", "x", "--help"])):
            out = self.rani_py(script, *args, ok=False); self.assertNotIn("usage:", out)  # it got as far as Herdr, which isn't there

    def test_demo_only_touches_its_own_rows(self):
        self.install(); self.rani_py("inbox", "add", "punyaku"); self.rani_py("tracker", "add", "asli", "Asli")
        before = [json.loads(self.get(f"rani ku/data/{n}.json")) for n in ("inbox", "tracker")]
        for _ in range(2): self.rani_py("demo", "on")
        self.rani_py("snapshot"); snap = json.loads(self.get("rani ku/data/snapshot.json"))
        self.assertEqual((len(snap["inbox"]), len(snap["items"])), (4, 5)); self.assertIn("punyaku", self.rani_py("inbox", "list"))
        self.rani_py("demo", "off"); self.assertEqual(before, [json.loads(self.get(f"rani ku/data/{n}.json")) for n in ("inbox", "tracker")])

    def test_decision_does_not_override_status(self):
        self.install(); self.rani_py("tracker", "add", "x", "X")
        status = lambda *a: self.rani_py("tracker", "set", "x", *a).split()[-1]
        self.assertEqual(status("--decision", "a atau b?"), "needs_decision")
        self.assertEqual(status("--decision", ""), "working")
        self.assertEqual(status("--status", "dropped", "--decision", ""), "dropped")
        self.assertEqual(status("--decision", ""), "dropped")

    def test_laptop_mode(self):
        self.install(); cfg = lambda: json.loads(self.get("rani ku/config.json"))
        self.assertEqual((cfg()["laptop"], cfg()["max_workers"]), ("auto", None))
        self.assertIn("picked from RAM", self.rani_py("laptop", "status"))
        self.assertIn("Minimum-Wage Programmer (set by hand", self.rani_py("laptop", "set", "programmer-gaji-umr")); self.rani_py("snapshot")
        snap = json.loads(self.get("rani ku/data/snapshot.json"))["config"]
        self.assertEqual((snap["max_workers"], snap["mode"]["mcp"], snap["mode"]["poll"], snap["notify"]["minutes"]), (3, False, 15, 15))
        self.install("--laptop", "orang-have"); self.rani_py("snapshot"); snap = json.loads(self.get("rani ku/data/snapshot.json"))["config"]
        self.assertTrue(snap["mode"]["mcp"]); self.assertGreaterEqual(snap["max_workers"], 5)
        self.put("rani ku/config.json", json.dumps({"max_workers": 7})); self.install(); self.assertEqual((cfg()["laptop"], cfg()["max_workers"]), ("auto", 7))

    def test_doctor(self):
        self.assertIn("FIX   template installed", self.run_py(os.path.join(ROOT, "install.py"), "--herdr-home", self.herdr, "--doctor", ok=False))
        self.install("--repo-root", self.tmp); before = [(f, os.path.getmtime(f)) for f in self.files() if "__pycache__" not in f]
        doctor = lambda: self.run_py(os.path.join(ROOT, "install.py"), "--herdr-home", self.herdr, "--doctor", ok=None)
        out = doctor(); self.assertEqual(before, [(f, os.path.getmtime(f)) for f in self.files() if "__pycache__" not in f])
        for line in ("all files present", "same as the version", "repo folders", "outbound action guard works"): self.assertIn("ok    " + line, out)
        self.put("rani ku/CLAUDE.md", "aturanku"); os.remove(os.path.join(self.rani, "scripts", "guard.py"))
        out = doctor(); self.assertIn("FIX   all files present", out); self.assertIn("FIX   outbound action guard", out); self.assertIn("CLAUDE.md", out)
        self.put("rani ku/config.json", "{rusak"); self.assertIn("FIX   config.json is readable", doctor())

    def test_edited_file_is_backed_up_on_update(self):
        self.install(); self.put("rani ku/CLAUDE.md", "aturanku")
        self.install()
        self.assertIn("aturanku", [open(f).read() for f in self.files() if "/backups/" in f])


class Adapter(Base):
    def setUp(self):
        super().setUp(); self.install()
        self.bin = self.put("mm-cli", FAKE.replace("{py}", sys.executable)); os.chmod(self.bin, 0o755)

    def mm(self, mentions=(), dm=None):
        post = lambda i, user, at, text: {"id": i, "userId": user, "createAt": at, "deleteAt": 0, "type": "", "message": text}
        self.put("mm.json", json.dumps({"whoami": {"id": "me", "username": "saya"}, "user": {"username": "budi"}, "mentions": {"mentions": list(mentions)},
                 "unread": {"channels": [{"channelId": "ch", "displayName": "Tim", "type": "P", "mentionCount": 1}] + ([{"channelId": "dm1", "displayName": "x", "type": "D", "mentionCount": 1}] if dm and dm[-1][0] != "me" else [])},
                 "read": {"dm1": {"messages": [post(str(i), u, at, m) for i, (u, at, m) in enumerate(dm or [])]}}}))

    def inbox(self): return list(json.loads(self.get("rani ku/data/inbox.json"))["items"].values())
    def mention(self, at=1000, replied=False, text="@saya **bisa** cek?"): return {"id": f"p{at}", "rootId": "root", "channelId": "ch", "username": "ani", "message": text, "createAt": at, "hasReplied": replied}

    def test_off_by_default(self):
        self.assertIn("disabled", self.rani_py("adapter", "list")); self.rani_py("adapter", "refresh")
        self.assertFalse(os.path.exists(os.path.join(self.rani, "data", "inbox.json")))
        self.rani_py("snapshot"); self.assertEqual(json.loads(self.get("rani ku/data/snapshot.json"))["adapters"][0]["enabled"], False)

    def test_flow(self):
        self.rani_py("adapter", "enable", "mattermost", "--set", f"command='{self.bin}'", "--set", "url=https://chat.test")
        self.assertTrue(self.rani_py("adapter", "check", "mattermost", ok=False).startswith("Not ready: mattermost whoami"))
        self.mm([self.mention()], [("me", 1, "halo"), ("u1", 2000, "jadi kapan?")])
        self.assertIn("saya", self.rani_py("adapter", "check", "mattermost"))
        self.rani_py("adapter", "refresh"); self.rani_py("adapter", "refresh")
        a, d = self.inbox()
        self.assertEqual((a["title"], a["source"], a["links"][0]["url"]), ("ani: bisa cek?", "Mattermost · Tim", "https://chat.test/_redirect/pl/p1000"))
        self.assertEqual((d["title"], d["ask"], d["status"]), ("budi: jadi kapan?", "jadi kapan?", "open"))
        # both answered in Mattermost
        self.mm([self.mention(replied=True)], [("u1", 2000, "jadi kapan?"), ("me", 3000, "besok")])
        self.rani_py("adapter", "refresh"); self.assertEqual([i["status"] for i in self.inbox()], ["done", "done"])
        # a newer mention reopens; detaching closes; attaching again brings it back
        self.mm([self.mention(5000, text="lagi")]); self.rani_py("adapter", "refresh"); self.assertEqual(self.inbox()[0]["status"], "open")
        self.rani_py("adapter", "disable", "mattermost"); self.assertEqual(self.inbox()[0]["status"], "dropped")
        self.rani_py("adapter", "enable", "mattermost"); self.rani_py("adapter", "refresh"); self.assertEqual(self.inbox()[0]["status"], "open")
        self.assertEqual(len(self.inbox()), 2)

    def test_dropped_stays_dropped_and_errors_are_kept(self):
        self.rani_py("adapter", "enable", "mattermost", "--set", f"command='{self.bin}'")
        self.mm([self.mention()]); self.rani_py("adapter", "refresh"); self.rani_py("inbox", "drop", "i1"); self.rani_py("adapter", "refresh")
        self.assertEqual(self.inbox()[0]["status"], "dropped")
        self.put("mm.json", "rusak"); self.assertIn("mattermost unread", self.rani_py("adapter", "refresh", ok=False)); self.assertIn("mattermost unread", self.rani_py("adapter", "list"))


if __name__ == "__main__":
    unittest.main()
