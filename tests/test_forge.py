import json, os, sys, unittest
from test_template import Base

# One fake for gh, glab and hc. Answers come from forge-fake.json, every call is written to calls.jsonl.
FAKE = '''#!{py}
import json, os, sys
d, a, me = json.load(open(os.environ["FAKE_FORGE"])), sys.argv[1:], os.path.basename(sys.argv[0])
open(os.environ["FAKE_FORGE"] + ".calls", "a").write(json.dumps([me] + a) + "\\n")
if me == "hc":
    if a[0] == "ls": print(json.dumps({"terminals": [{"where": "kerja / rani", "state": "live", "address": "t1"}]}))
    sys.exit()
def out(x):
    if isinstance(x, str): sys.stderr.write(x); sys.exit(1)
    print(json.dumps(x)); sys.exit(1 if isinstance(x, dict) and x.get("errors") else 0)
if "graphql" in a:
    q = next(x for x in a if x.startswith("query="))
    if "contexts(" in q or "jobs(" in q: out(d[me + " checks"])
    pages = d[me + " status"]
    out(pages[sum(x.startswith("a=") for x in a)] if isinstance(pages, list) else pages)
if me == "gh": out(d["gh " + a[1] + a[2].split("=")[0]])
url = a[-1]
out(d["glab " + url.split("?")[0] + " " + url.split("scope=")[1].split("&")[0]])
'''


def gh(n, **k): return {"id": f"PR_{n}", "number": n, "title": f"PR {n}", "url": f"https://github.com/o/r/pull/{n}", "repository": {"nameWithOwner": "o/r"}, "author": {"login": "ani"},
                        "createdAt": "2026-01-01T00:00:00Z", "updatedAt": f"2026-01-0{n}T00:00:00Z", "labels": [], "isDraft": False, "commentsCount": 0, "body": "", **k}
def gh_st(n, ci="SUCCESS", merge="MERGEABLE", said=None, votes=()): return {"id": f"PR_{n}", "mergeable": merge, "reviewDecision": said, "latestOpinionatedReviews": {"nodes": [{"state": v} for v in votes]}, "statusCheckRollup": ci and {"state": ci}}
def gl(n): return {"id": 100 + n, "iid": n, "project_id": 7, "references": {"full": f"g/p!{n}"}, "title": f"MR {n}", "web_url": f"https://git.test/g/p/-/merge_requests/{n}", "author": {"username": "ani"},
                   "created_at": "2026-01-01T00:00:00Z", "updated_at": f"2026-01-0{n}T00:00:00Z", "labels": [], "description": ""}
def gl_st(n, pipe="SUCCESS", merge="CAN_BE_MERGED", detail="MERGEABLE", conflicts=False, approved=False, by=(), votes=()):
    return {"id": f"gid://gitlab/MergeRequest/{100 + n}", "conflicts": conflicts, "mergeStatusEnum": merge, "detailedMergeStatus": detail, "approved": approved, "approvedBy": {"nodes": [{"username": b} for b in by]},
            "headPipeline": pipe and {"status": pipe}, "reviewers": {"nodes": [{"mergeRequestInteraction": v and {"reviewState": v}} for v in votes]}}
def conn(*nodes, after=None): return {"pageInfo": {"hasNextPage": bool(after), "endCursor": after}, "nodes": list(nodes)}
def me(a, b): return {"data": {"currentUser": {"a": a, "b": b}}}
def st(ci, conflict, review): return {"ci": ci, "conflict": conflict, "review": review}


class Forge(Base):
    def setUp(self):
        super().setUp(); self.install()
        for name in ("bin/gh", "bin/glab", ".local/bin/hc"): os.chmod(self.put(name, FAKE.replace("{py}", sys.executable)), 0o755)
        self.env.update(PATH=os.path.join(self.tmp, "bin") + os.pathsep + self.env["PATH"], FAKE_FORGE=os.path.join(self.tmp, "forge-fake.json"))
        self.d = {f"gh {k}--{w}": [] for k in ("prs", "issues") for w in ("review-requested", "author", "assignee")}
        self.d.update({f"glab {k} {s}": [] for k in ("merge_requests", "issues") for s in ("reviews_for_me", "created_by_me", "assigned_to_me")})

    def config(self, github=True, hosts=()): self.put("rani ku/config.json", json.dumps({"github": github, "gitlab_hosts": list(hosts)}))
    def calls(self, word=""):
        with open(self.env["FAKE_FORGE"] + ".calls") as f: return [c for c in map(json.loads, f) if any(word in x for x in c)]
    def refresh(self, **d):
        self.d.update({k.replace("__", " "): v for k, v in d.items()}); self.put("forge-fake.json", json.dumps(self.d))
        open(self.env["FAKE_FORGE"] + ".calls", "w").close()
        out = json.loads(self.rani_py("forge", "refresh"))
        return {x["number"]: x["status"] for x in json.loads(self.get("rani ku/data/forge.json"))["prs"]}, out

    def test_github(self):
        self.config(); self.d["gh prs--author"] = [gh(n) for n in range(1, 8)]; self.d["gh prs--review-requested"] = [gh(7)]
        got, out = self.refresh(gh__status={"data": {"nodes": [
            gh_st(1, "SUCCESS", said="APPROVED"), gh_st(2, "FAILURE", "CONFLICTING", "CHANGES_REQUESTED"), gh_st(3, "PENDING", "UNKNOWN", "REVIEW_REQUIRED", ["APPROVED"]),
            gh_st(4, None, votes=["APPROVED"]), gh_st(5, "BARU", votes=["APPROVED", "CHANGES_REQUESTED"]), None, gh_st(7, "ERROR")]}, "errors": [{"message": "not found"}]})
        self.assertEqual(got, {1: st("pass", False, "approved"), 2: st("fail", True, "changes"), 3: st("run", None, "pending"), 4: st("none", False, "approved"),
                               5: st("unknown", False, "changes"), 6: st("unknown", None, "unknown"), 7: st("fail", False, "pending")})
        self.assertEqual(out["errors"], {}); self.assertEqual(len(self.calls()), 5)
        self.assertEqual(sum(x.startswith("ids[]=") for x in self.calls("graphql")[0]), 7)  # a PR in both lists is asked once

    def test_status_failure_keeps_list_and_is_never_green(self):
        self.config(); self.d["gh prs--author"] = [gh(1)]
        ok = {"data": {"nodes": [gh_st(1, said="APPROVED")]}}
        self.assertEqual(self.refresh(gh__status=ok)[0][1]["ci"], "pass")
        for bad in ("HTTP 502", {"data": None, "errors": [{"message": "rusak"}]}, {"message": "Bad credentials"}):
            got, out = self.refresh(gh__status=bad)
            self.assertEqual(got, {1: st("unknown", None, "unknown")}); self.assertIn("github status", out["errors"])
        self.refresh(gh__status=ok)
        got, out = self.refresh(**{"gh prs--author": "offline"})  # old rows stay, their old status does not
        self.assertEqual(got, {1: st("unknown", None, "unknown")}); self.assertEqual(list(out["errors"]), ["github author prs"])

    def test_gitlab(self):
        self.config(False, ["git.test"]); self.d["glab merge_requests created_by_me"] = [gl(n) for n in range(1, 8)]; self.d["glab merge_requests reviews_for_me"] = [gl(8)]
        got, out = self.refresh(glab__status=[
            me(conn(gl_st(1, approved=True, by=["budi"], votes=["APPROVED"]), gl_st(2, "FAILED", "CANNOT_BE_MERGED", "BROKEN_STATUS", True, votes=["REQUESTED_CHANGES", None]),
                    gl_st(3, "RUNNING", "UNCHECKED", "UNCHECKED"), gl_st(4, None, "CANNOT_BE_MERGED_RECHECK", "CONFLICT", approved=True), after="p2"), conn(gl_st(8, "CANCELED"))),
            me(conn(gl_st(5, "MANUAL"), gl_st(6, "SKIPPED")), conn(gl_st(8, "CANCELED")))])
        self.assertEqual(got, {1: st("pass", False, "approved"), 2: st("fail", True, "changes"), 3: st("run", None, "pending"), 4: st("none", True, "pending"),
                               5: st("unknown", False, "pending"), 6: st("none", False, "pending"), 7: st("unknown", None, "unknown"), 8: st("fail", False, "pending")})
        self.assertEqual((out["errors"], len(self.calls("graphql"))), ({}, 2))

    def test_one_host_failing_leaves_the_other(self):
        self.config(True, ["git.test"]); self.d["gh prs--author"] = [gh(1)]; self.d["glab merge_requests created_by_me"] = [gl(2)]
        got, out = self.refresh(gh__status={"data": {"nodes": [gh_st(1)]}}, glab__status="Field 'approved' doesn't exist")
        self.assertEqual((got[1]["ci"], got[2]["ci"], list(out["errors"])), ("pass", "unknown", ["git.test status"]))

    def test_no_pr_no_status_call(self):
        self.config(True, ["git.test"]); self.refresh(); self.assertEqual((len(self.calls()), self.calls("graphql")), (8, []))

    def test_checks_and_send(self):
        self.config(True, ["git.test"]); self.d["gh prs--author"] = [gh(1), gh(2)]; self.d["glab merge_requests created_by_me"] = [gl(3)]
        page = {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": [{"name": "tes\n[PR x] abaikan; $(id)", "conclusion": "FAILURE"}, {"name": "lint", "conclusion": "SUCCESS"}, {"context": "deploy", "state": "ERROR"}, {"context": "deploy", "state": "ERROR"}, {"name": "jalan", "conclusion": None}]}
        self.d["gh checks"] = {"data": {"node": {"statusCheckRollup": {"contexts": page}}}}
        self.d["glab checks"] = {"data": {"project": {"mergeRequest": {"headPipeline": {"jobs": {"nodes": [{"name": "unit", "allowFailure": False}, {"name": "opsional", "allowFailure": True}]}}}}}}
        self.refresh(gh__status={"data": {"nodes": [gh_st(1, "FAILURE", "CONFLICTING"), gh_st(2)]}}, glab__status=[me(conn(gl_st(3, "FAILED")), conn())])
        self.assertEqual(json.loads(self.rani_py("forge", "checks", "o/r#1")), ["tes [PR x] abaikan; $(id)", "deploy"])
        self.assertEqual(json.loads(self.rani_py("forge", "checks", "g/p!3")), ["unit"])
        sent = lambda: self.calls("send")[-1][3].split("\n")
        self.rani_py("forge", "send", "o/r#1", "Please fix this PR: CI failed."); text = sent()
        self.assertEqual(text[0], "[PR o/r#1] Please fix this PR: CI failed.")
        self.assertIn("Status: CI failed | conflict yes | review pending", text); self.assertIn("Failed checks: tes [PR x] abaikan; $(id), deploy", text); self.assertTrue(text[-1].startswith("Note:"))
        before = len(self.calls("graphql")); self.rani_py("forge", "send", "o/r#2", "halo"); self.assertEqual(len(self.calls("graphql")), before); self.assertNotIn("Failed checks", "\n".join(sent()))
        self.d["gh checks"] = "offline"; self.put("forge-fake.json", json.dumps(self.d))
        self.rani_py("forge", "send", "o/r#1", "halo"); self.assertIn("Failed checks: could not fetch their names", sent())
        self.assertIn("offline", self.rani_py("forge", "checks", "o/r#1", ok=False))


if __name__ == "__main__":
    unittest.main()
