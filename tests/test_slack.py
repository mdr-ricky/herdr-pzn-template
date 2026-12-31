import http.server, json, os, sys, threading, time, unittest, urllib.parse
from test_template import Base

TOKEN = "xoxp-" + "1-2-rahasia"
NOW = time.time()
DRIVER = '''import sys
sys.path.insert(0, {scripts!r})
import adapter
load = adapter.module
def module(name):
    m = load(name); m.API = {api!r}; return m
adapter.module = module
adapter.main()
'''


def ts(ago): return f"{NOW - ago:.6f}"


class Slack(Base):
    def setUp(self):
        super().setUp(); self.install()
        self.calls, self.mentions, self.dms, self.talk, self.special = [], [], [], {}, {}
        test = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                method, _, query = self.path.partition("?"); method = method.rsplit("/", 1)[1]
                args = dict(urllib.parse.parse_qsl(query)); test.calls.append((method, args, self.headers.get("Authorization")))
                code, headers, body = test.special.get(method) or (200, {}, test.reply(method, args))
                self.send_response(code)
                for k, v in headers.items(): self.send_header(k, v)
                self.end_headers(); self.wfile.write(json.dumps(body).encode())
            def do_POST(self): test.calls.append(("POST", {}, None)); self.send_error(405)
            def log_message(self, *_): pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.api = f"http://127.0.0.1:{srv.server_port}/api/"
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close); self.addCleanup(srv.shutdown)
        self.driver = self.put("driver.py", DRIVER.format(scripts=os.path.join(self.rani, "scripts"), api=self.api))
        self.keep(TOKEN)

    def keep(self, text): self.put("simpanan", text + "\n")
    def slack(self, *args, **k):
        out = self.run_py("-I", self.driver, *args, **k)
        self.assertNotIn("rahasia", out)
        return out
    def enable(self, *more): return self.slack("enable", "slack", "--set", f"token_command=cat '{self.tmp}/simpanan'", *more)
    def has(self, name, text):
        with open(name, "rb") as f: return text in f.read()
    def inbox(self): return list(json.loads(self.get("rani ku/data/inbox.json"))["items"].values())
    def state(self): return json.loads(self.get("rani ku/data/adapters.json"))["slack"]["state"]

    def reply(self, method, a):
        if method == "auth.test": return {"ok": True, "user_id": "UME", "user": "saya", "team": "Contoh"}
        if method == "search.messages": return {"ok": True, "messages": {"matches": self.dms if a["query"].startswith("is:dm") else self.mentions}}
        talk = self.talk.get(a["channel"])
        return {"ok": True, "messages": talk} if talk is not None else {"ok": False, "error": "channel_not_found"}

    def match(self, channel, at, user, name, text, root=None, **more):
        return {"channel": {"id": channel, "name": "umum", **more}, "ts": at, "user": user, "username": name, "text": text,
                "permalink": f"https://contoh.slack.com/archives/{channel}/p1" + (f"?thread_ts={root}&cid={channel}" if root else "")}

    def test_flow(self):
        root, m, d = ts(900), ts(600), ts(500)
        self.mentions = [self.match("C1", m, "U1", "ani", "<@UME> *bisa* cek <https://x.test/a|ini> &amp; itu?", root)]
        self.dms = [self.match("D1", d, "U2", "budi", "jadi kapan?")]
        self.talk = {"C1": [{"ts": root, "user": "UME", "text": "awal"}, {"ts": m, "user": "U1", "text": "x"}],
                     "D1": [{"ts": d, "user": "U2", "text": "jadi kapan?"}, {"ts": ts(550), "user": "U2", "text": "halo <@UME>"}, {"ts": ts(800), "user": "UME", "text": "lama"}]}
        self.enable()
        self.assertIn("logged in as saya at Contoh. Last 24h: 1 mention, 1 DM.", self.slack("check", "slack"))
        self.slack("refresh"); self.slack("refresh")
        dm, a = sorted(self.inbox(), key=lambda i: i["ext"])
        self.assertEqual((a["title"], a["source"], a["ext"]), ("ani: bisa cek ini (https://x.test/a) & itu?", "Slack · #umum", f"slack:thread-C1-{root}"))
        self.assertTrue(a["links"][0]["url"].startswith("https://contoh.slack.com/"))
        self.assertEqual((dm["title"], dm["source"], dm["ask"]), ("budi: jadi kapan?", "Slack · DM", "halo @someone\njadi kapan?"))
        # answered in Slack, and already outside the search window: the open items still close
        self.mentions, self.dms = [], []
        self.talk["C1"].append({"ts": ts(60), "user": "UME", "text": "beres"}); self.talk["D1"].insert(0, {"ts": ts(50), "user": "UME", "text": "besok"})
        self.slack("refresh"); self.assertEqual([i["status"] for i in self.inbox()], ["done", "done"])
        # a newer DM reopens it
        self.dms = [self.match("D1", ts(5), "U2", "budi", "oke jam?")]; self.talk["D1"].insert(0, {"ts": ts(5), "user": "U2", "text": "oke jam?"})
        self.slack("refresh"); self.assertEqual(sorted(i["status"] for i in self.inbox()), ["done", "open"]); self.assertEqual(len(self.inbox()), 2)
        # every request carried the token in the header only, by GET, and nothing on disk has it
        self.assertEqual({c[2] for c in self.calls}, {"Bearer " + TOKEN}); self.assertNotIn("rahasia", json.dumps([c[:2] for c in self.calls]))
        self.assertEqual({c[0] for c in self.calls}, {"auth.test", "search.messages", "conversations.history", "conversations.replies"})
        self.assertEqual([f for f in self.files() if self.has(f, b"rahasia")], [os.path.join(self.tmp, "simpanan")])

    def test_what_counts(self):
        root = ts(700)
        self.mentions = [self.match("C1", ts(90000), "U1", "ani", "<@UME> kemarin lusa"), self.match("C2", ts(100), "UME", "saya", "<@UME> catatan"),
                         self.match("C3", ts(100), "U1", "ani", "tanpa mention"), self.match("C4", ts(100), "U5", "bising", "<@UME> hai")]
        self.dms = [self.match("D1", ts(100), "B1", "kalender", "rapat"), self.match("D2", ts(100), "U1", "ani", "di thread", root),
                    self.match("G1", ts(100), "U1", "ani", "grup", is_mpim=True), self.match("D3", ts(100), "U3", "cici", "sudah di thread")]
        self.talk = {"D1": [{"ts": ts(100), "user": "B1", "bot_id": "B9", "text": "rapat"}], "D2": [{"ts": root, "user": "UME", "text": "awal"}],
                     "G1": [{"ts": ts(90), "user": "U7", "subtype": "channel_join", "text": ""}, {"ts": ts(100), "user": "U1", "text": "grup"}],
                     "D3": [{"ts": ts(100), "user": "U3", "text": "sudah", "reply_users": ["UME"]}]}
        self.enable("--set", "ignore_users=slackbot,bising"); self.slack("refresh")
        self.assertEqual(sorted(i["ext"] for i in self.inbox()), ["slack:dm-G1", f"slack:thread-D2-{root}"])

    def test_calls_are_bounded_and_take_turns(self):
        self.dms = [self.match(f"D{i}", ts(100 + i), "U1", "ani", "hai") for i in range(20)]
        self.talk = {f"D{i}": [{"ts": ts(100 + i), "user": "U1", "text": "hai"}] for i in range(20)}
        self.enable(); self.slack("refresh")
        self.assertEqual(len(self.calls), 18); self.assertEqual(len(self.inbox()), 15)
        self.slack("refresh"); self.assertEqual(len(self.inbox()), 20)

    def test_rate_limit_is_quiet_and_respected(self):
        self.enable()
        self.dms = [self.match("D1", ts(9), "U1", "ani", "hai")]
        self.special["conversations.history"] = (429, {"Retry-After": "300"}, {})
        self.assertIn('"error": null', self.slack("refresh"))
        self.assertGreater(self.state()["until"], time.time() + 250)
        n = len(self.calls); self.slack("refresh"); self.assertEqual(len(self.calls), n)

    def test_no_write_method(self):
        code = f"import runpy; runpy.run_path({self.rani + '/adapters/slack/adapter.py'!r})['call']('x', 'chat.postMessage')"
        self.assertIn("read-only", self.run_py("-c", code, ok=False)); self.assertEqual(self.calls, [])

    def test_redirect_is_not_followed(self):
        self.enable(); self.special["auth.test"] = (302, {"Location": self.api + "search.messages"}, {})
        self.assertIn("slack auth.test: HTTP 302", self.slack("check", "slack", ok=False)); self.assertEqual(len(self.calls), 1)

    def test_errors_name_the_scope(self):
        self.enable(); self.special["search.messages"] = (200, {}, {"ok": False, "error": "missing_scope", "needed": "search:read"})
        self.assertIn("missing_scope (needs scope search:read)", self.slack("refresh", ok=False)); self.assertIn("missing_scope", self.slack("list"))

    def test_token_in_config_is_refused(self):
        self.assertIn("slack | disabled", self.slack("list"))
        before = self.get("rani ku/config.json")
        for bad in (f"token_command=echo {TOKEN}", f"token={TOKEN}", TOKEN, "ignore_users=xoxb-rahasia"):
            self.slack("enable", "slack", "--set", bad, ok=False)
        self.assertEqual(self.get("rani ku/config.json"), before)
        cfg = json.loads(before); cfg["adapters"] = {"slack": {"enabled": True, "token": "xoxc-rahasia"}}; self.put("rani ku/config.json", json.dumps(cfg))
        for cmd in (["check", "slack"], ["refresh"], ["enable", "slack"]): self.assertIn("Slack token in the settings", self.slack(*cmd, ok=False))
        self.assertEqual(self.calls, [])

    def test_token_command_problems_do_not_leak(self):
        self.enable()
        for text in ("xoxb-1-rahasia", TOKEN + "\nX-Lain: rahasia", "rahasia", ""):
            self.keep(text); self.assertIn("token_command", self.slack("check", "slack", ok=False))
        self.enable("--set", f"token_command='{sys.executable}' -c 'import sys; sys.exit(\"rahasia\")'"); self.slack("check", "slack", ok=False)
        cfg = json.loads(self.get("rani ku/config.json")); cfg["adapters"]["slack"]["token_command"] = ["cat", self.tmp + "/simpanan; touch " + self.tmp + "/kena"]
        self.put("rani ku/config.json", json.dumps(cfg)); self.slack("check", "slack", ok=False); self.assertFalse(os.path.exists(self.tmp + "/kena"))
        cfg["adapters"]["slack"]["token_command"] = ["cat", self.tmp + "/simpanan"]; self.put("rani ku/config.json", json.dumps(cfg))
        self.keep(TOKEN); self.assertIn("Slack is ready", self.slack("check", "slack"))


if __name__ == "__main__":
    unittest.main()
