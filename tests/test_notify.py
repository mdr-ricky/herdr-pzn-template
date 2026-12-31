import datetime, json, os, plistlib, socket, subprocess, sys, time, unittest
from test_template import Base

# One script plays every CLI; it logs its argv. No test may reach the real launchctl, osascript, gh or hc.
FAKE = '''#!{py}
import json, os, sys, time
home, name, args = os.environ["HOME"], os.path.basename(sys.argv[0]), sys.argv[1:]
with open(home + "/calls.jsonl", "a") as f: f.write(json.dumps([name] + args) + "\\n")
def data(n, d):
    try: return json.load(open(home + "/" + n))
    except FileNotFoundError: return d
if os.path.exists(home + "/fail-" + name): sys.exit(name + " rusak")
if name == "hc": print(json.dumps({"terminals": data("hc.json", [])}))
elif name == "gh":
    while os.path.exists(os.path.join(home, "hold")): time.sleep(0.05)
    print(json.dumps({"data": {"nodes": [None]}} if "graphql" in args else data("gh.json", []) if "--review-requested=@me" in args else []))
elif name == "mm": print(json.dumps(data("mm.json", {})[args[1]]))
elif name == "launchctl":
    flag = home + "/loaded"
    if args[0] == "bootstrap": open(flag, "w").close()
    elif not os.path.exists(flag): sys.exit(113)
    elif args[0] == "bootout": os.remove(flag)
'''


class Notify(Base):
    def setUp(self):
        super().setUp()
        for n in ("hc", "gh", "mm", "launchctl", "osascript", "notify-send"): os.chmod(self.put(".local/bin/" + n, FAKE.replace("{py}", sys.executable)), 0o755)
        self.bin = os.path.join(self.tmp, ".local", "bin")
        self.env.update(PATH=self.bin + os.pathsep + self.env["PATH"], HC_SOCKET=os.path.join(self.tmp, "hc.sock"))
        self.core = socket.socket(socket.AF_UNIX); self.addCleanup(self.core.close)
        self.core.bind(self.env["HC_SOCKET"]); self.core.listen(50)
        self.install("--github"); self.config(enabled=True); self.mm([])
        self.rani_py("adapter", "enable", "mattermost", "--set", f"command={self.bin}/mm")

    def config(self, **values):
        cfg = json.loads(self.get("rani ku/config.json")); cfg["notify"] = values; self.put("rani ku/config.json", json.dumps(cfg))

    def calls(self, name): return [c[1:] for c in map(json.loads, self.get("calls.jsonl").splitlines()) if c[0] == name] if os.path.exists(os.path.join(self.tmp, "calls.jsonl")) else []
    def sent(self): return [c[-1] for c in self.calls("osascript") + self.calls("notify-send")]
    def state(self): return json.loads(self.get("rani ku/data/notify.json"))

    def run_job(self, stale=True):
        """One turn of the job; stale = the fetch intervals have passed."""
        for name in ("adapters.json", "forge.json") if stale else ():
            try: d = json.loads(self.get("rani ku/data", name))
            except FileNotFoundError: continue
            for x in [d, *d.values()]:
                if isinstance(x, dict): x.update({k: "2020-01-01T00:00:00+00:00" for k in ("at", "tried") if k in x})
            self.put("rani ku/data/" + name, json.dumps(d))
        before = len(self.sent()); self.rani_py("notify", "run"); return self.sent()[before:]

    def mm(self, mentions):
        self.put("mm.json", json.dumps({"whoami": {"id": "me", "username": "saya"}, "unread": {"channels": []}, "mentions": {"mentions": [
            {"id": f"p{at}", "rootId": root, "channelId": "ch", "username": "ani", "message": "RAHASIA $(id) \"", "createAt": at, "hasReplied": done} for root, at, done in mentions]}}))

    def prs(self, *numbers, draft=False):
        self.put("gh.json", json.dumps([{"number": n, "title": "RAHASIA", "url": "u", "repository": {"nameWithOwner": "tim/toko"}, "author": {"login": "ani"}, "createdAt": "2026-01-01",
                                         "updatedAt": "2026-01-01", "labels": [], "isDraft": draft, "commentsCount": 0, "body": ""} for n in numbers]))

    def blocked(self, *ids, status="blocked"):
        self.put("hc.json", json.dumps([{"address": "t-" + i, "where": "kerja / w-" + i, "state": "live", "status": status} for i in ids]
                                       + [{"address": "x", "where": "lain / w-orang", "state": "live", "status": "blocked"}, {"address": "y", "where": "kerja / w-mati", "state": "finished", "status": "blocked"}]))

    def ask(self, id, text): self.rani_py("tracker", "set", id, "--decision", text)

    def test_off_by_default(self):
        self.config(); before = len(self.calls("mm")); self.rani_py("notify", "run")
        self.assertFalse(os.path.exists(os.path.join(self.rani, "data", "notify.json"))); self.assertEqual(len(self.calls("mm")), before)

    def test_each_event_once_and_combined(self):
        self.mm([("a", 1000, False)]); self.prs(1); self.blocked("lama"); self.rani_py("tracker", "add", "lama", "x"); self.ask("lama", "RAHASIA?")
        self.assertEqual(self.run_job(), []); self.assertEqual(self.run_job(), [])  # baseline
        self.mm([("a", 1000, False), ("b", 2000, False), ("c", 2000, False)]); self.prs(1, 2); self.blocked("lama", "api")
        self.rani_py("tracker", "add", "web", "x"); self.ask("web", "RAHASIA?")
        self.assertEqual(self.run_job(), ["2 new messages in Mattermost · Worker web needs a decision · Worker api needs permission · 1 PR waiting for review"])
        self.assertEqual(self.run_job(), [])
        self.assertNotIn("RAHASIA", json.dumps(self.state()) + json.dumps(self.calls("osascript") + self.calls("notify-send")))
        # answered, then asked again: a new event. A newer message in a known thread too.
        self.ask("web", ""); self.blocked("api", status="working"); self.assertEqual(self.run_job(), [])
        self.ask("web", "RAHASIA?"); self.blocked("api"); self.mm([("a", 3000, False)])
        self.assertEqual(self.run_job(), ["1 new message in Mattermost · Worker web needs a decision · Worker api needs permission"])
        self.blocked("api", "p", "q", "r", "s"); self.assertEqual(self.run_job(), ["4 workers need permission"])

    def test_pr_that_blinks_is_not_new_and_draft_waits(self):
        self.run_job(); self.prs(5, draft=True); self.assertEqual(self.run_job(), [])
        self.prs(5); self.assertEqual(self.run_job(), ["1 PR waiting for review"])
        self.prs(); self.run_job(); self.prs(5); self.assertEqual(self.run_job(), [])
        st = self.state(); st["seen"]["prs|github review"] = {k: t - 7200 for k, t in st["seen"]["prs|github review"].items()}; self.put("rani ku/data/notify.json", json.dumps(st))
        self.prs(); self.run_job(); self.prs(5); self.assertEqual(self.run_job(), ["1 PR waiting for review"])

    def test_source_that_first_fails_gets_its_own_baseline(self):
        self.put("fail-gh", ""); self.put("fail-mm", ""); self.core.close(); os.remove(self.env["HC_SOCKET"])
        self.assertEqual(self.run_job(), [])
        out = self.rani_py("notify", "status")
        for text in ("Mattermost |", "github review prs | gh rusak", "Herdr | Herdr is not running"): self.assertIn(text, out)
        self.assertEqual(self.calls("hc"), [])  # calling hc would start a core
        for n in ("fail-gh", "fail-mm"): os.remove(os.path.join(self.tmp, n))
        self.mm([("a", 1000, False)]); self.prs(1, 2, 3); self.assertEqual(self.run_job(), [])
        self.assertNotIn("github", self.rani_py("notify", "status"))
        self.prs(1, 2, 3, 4); self.assertEqual(self.run_job(), ["1 PR waiting for review"])

    def test_failed_delivery_is_tried_again(self):
        self.run_job(); self.blocked("api")
        for n in ("osascript", "notify-send"): self.put("fail-" + n, "")
        self.run_job(); self.assertIn("rusak", self.rani_py("notify", "status"))
        for n in ("osascript", "notify-send"): os.remove(os.path.join(self.tmp, "fail-" + n))
        self.assertEqual(self.run_job(), ["Worker api needs permission"]); self.assertEqual(self.run_job(), [])

    def test_quiet_hours(self):
        self.run_job()
        at = lambda h: (datetime.datetime.now() + datetime.timedelta(hours=h)).strftime("%H:%M")
        self.config(enabled=True, quiet_hours=f"{at(-1)}-{at(1)}")
        self.blocked("api", "web"); self.assertEqual(self.run_job(), [])
        self.config(enabled=True, quiet_hours=f"{at(1)}-{at(2)}")
        self.blocked("api"); self.assertEqual(self.run_job(), ["Worker api needs permission"])  # web was answered meanwhile
        self.config(enabled=True, quiet_hours="malam"); self.run_job(); self.assertIn("quiet_hours must look like", self.rani_py("notify", "status"))

    def test_fetch_only_when_due_and_never_twice_at_once(self):
        self.run_job(); n = len(self.calls("gh")), len(self.calls("mm"))
        self.run_job(stale=False); self.rani_py("forge", "refresh", "--due", "5"); self.rani_py("adapter", "refresh", "--due")
        self.assertEqual((len(self.calls("gh")), len(self.calls("mm"))), n)
        self.put("hold", "")
        board = subprocess.Popen([sys.executable, "-I", os.path.join(self.rani, "scripts", "forge.py"), "refresh"], env=self.env, stdout=subprocess.DEVNULL)
        while len(self.calls("gh")) < n[0] + 4: time.sleep(0.02)
        self.run_job(); self.assertIsNone(board.poll()); os.remove(os.path.join(self.tmp, "hold")); self.assertEqual(board.wait(), 0)
        self.assertEqual((len(self.calls("gh")), len(self.calls("mm"))), (n[0] + 4, n[1]))

    @unittest.skipUnless(sys.platform == "darwin", "launchd")
    def test_enable_update_disable(self):
        self.config(); self.env["GH_TOKEN"] = "jangan-disimpan"
        self.assertIn("at least 1", self.rani_py("notify", "enable", "--minutes", "0", ok=False)); self.assertEqual(self.calls("launchctl"), [])
        self.rani_py("notify", "enable", "--minutes", "7", "--quiet-hours", "22:00-07:00")
        cfg = json.loads(self.get("rani ku/config.json")); self.assertEqual(cfg["notify"], {"enabled": True, "minutes": 7, "quiet_hours": "22:00-07:00"}); self.assertTrue(cfg["github"])
        agents = os.path.join(self.tmp, "Library", "LaunchAgents"); name, = os.listdir(agents)
        text = self.get(agents, name); job = plistlib.loads(text.encode())
        self.assertEqual((job["Label"] + ".plist", job["StartInterval"], job["ProgramArguments"][1:]), (name, 420, ["-I", os.path.join(self.rani, "scripts", "notify.py"), "run"]))
        self.assertIn(self.bin, job["EnvironmentVariables"]["PATH"].split(":")); self.assertNotIn("KeepAlive", job); self.assertNotIn("jangan-disimpan", text)
        self.assertEqual(subprocess.run(["/usr/bin/plutil", "-lint", os.path.join(agents, name)], capture_output=True).returncode, 0)
        self.run_job(); self.rani_py("notify", "enable", "--minutes", "9"); self.assertIn("seen", self.state()); self.assertIn("running (", self.rani_py("notify", "status"))
        self.rani_py("notify", "disable"); self.assertEqual(os.listdir(agents), []); self.assertFalse(os.path.exists(os.path.join(self.tmp, "loaded")))
        self.rani_py("notify", "enable"); self.assertFalse(os.path.exists(os.path.join(self.rani, "data", "notify.json")))  # fresh baseline
        self.install("--uninstall"); self.assertEqual(os.listdir(agents), []); self.assertFalse(os.path.exists(os.path.join(self.tmp, "loaded")))
        self.assertFalse(json.loads(self.get("rani ku/config.json"))["notify"]["enabled"])

    @unittest.skipUnless(sys.platform == "darwin", "launchd")
    def test_enable_refused_by_launchd(self):
        self.config(); self.put("fail-launchctl", ""); self.assertIn("launchd refused", self.rani_py("notify", "enable", ok=False))
        self.assertEqual(os.listdir(os.path.join(self.tmp, "Library", "LaunchAgents")), []); self.assertFalse(json.loads(self.get("rani ku/config.json"))["notify"]["enabled"])

    @unittest.skipIf(sys.platform == "darwin", "not macOS")
    def test_enable_says_unsupported(self): self.assertIn("only supported on macOS", self.rani_py("notify", "enable", ok=False))

    def test_test_sends_text_as_argument(self):
        self.rani_py("notify", "test"); call = (self.calls("osascript") + self.calls("notify-send"))[0]
        self.assertEqual(call[-3:], ["--", "Rani", "Notifications work"])


if __name__ == "__main__":
    unittest.main()
