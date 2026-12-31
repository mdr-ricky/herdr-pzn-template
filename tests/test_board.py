import json, os, shutil, subprocess, unittest
from test_template import ROOT

# The board's rules that touch nothing in Herdr.
CODE = """
import { shownProfile, waiting, after, assign } from FILE;
const a = { id: "home", name: "Home", root: "/r", space: "site.example" }, b = { id: "work", name: "Work", root: "/r-work", space: "acme.example" }, list = [a, b];
const theirs = { profiles: [{ id: "personal", name: "home" }, { id: "work", name: "Job" }], active: "personal", spaces: { s2: "personal", s9: "personal" } };
const spaces = [{ id: "s1", name: "site.example" }, { id: "s2", name: "acme.example" }, { id: "m/s3", name: "acme.example", machine: "m" }];
const one = assign(list, spaces, theirs);
console.log(JSON.stringify({
  shown: [shownProfile(list, "acme.example", "/r").id, shownProfile(list, "other", "/r-work").id, shownProfile(list, undefined, "/gone").id, shownProfile([a], "x", null).id],
  waiting: waiting({ inbox: [1, 2], items: [{ status: "needs_decision" }, { status: "working" }] }, 1),
  after: [after(list, "/r").id, after(list, "/r-work").id, after(list, "/r", -1).id],
  assigned: one.theirs.spaces, active: one.theirs.active, again: assign(list, spaces, { ...one.theirs, spaces: { ...one.theirs.spaces, s1: "work" } }, one.done), none: [assign([a], spaces, theirs), assign(list, spaces, undefined)] }));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class Board(unittest.TestCase):
    def test_profiles(self):
        with open(os.path.join(ROOT, "herdr/mods/rani/profiles.js"), encoding="utf-8") as f: src = f.read()
        import base64
        url = "data:text/javascript;base64," + base64.b64encode(src.encode()).decode()
        r = subprocess.run(["node", "--input-type=module", "-e", CODE.replace("FILE", json.dumps(url))], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stderr); d = json.loads(r.stdout)
        self.assertEqual(d["shown"], ["work", "work", "home", "home"]); self.assertEqual(d["waiting"], 4); self.assertEqual(d["after"], ["work", "home", "work"])
        self.assertEqual(d["assigned"], {"s1": "personal", "s2": "work", "s9": "personal"}); self.assertEqual(d["active"], "personal")
        self.assertIsNone(d["again"]); self.assertEqual(d["none"], [None, None])  # a space the user moved stays moved


if __name__ == "__main__": unittest.main()
