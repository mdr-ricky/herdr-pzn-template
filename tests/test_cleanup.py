"""Real git repos with a local bare remote; only hc, gh and glab are fake."""
import json, os, shutil, subprocess, sys, unittest

from test_template import Base

FAKE = '''#!{py}
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
name = os.path.basename(__file__)
hook = os.path.join(here, name + ".hook")
if os.path.exists(hook): os.system("sh '" + hook + "'")
try: print(open(os.path.join(here, name + ".json")).read())
except OSError: sys.exit("mati")
'''


class Cleanup(Base):
    def setUp(self):
        super().setUp(); self.install()
        for name in ("hc", "gh", "glab"): os.chmod(self.put(f".local/bin/{name}", FAKE.replace("{py}", sys.executable)), 0o755)
        self.env["PATH"] = os.path.join(self.tmp, ".local/bin") + os.pathsep + self.env["PATH"]
        self.put(".gitconfig", "[user]\nname = t\nemail = t@example.com\n[init]\ndefaultBranch = main\n[protocol \"file\"]\nallow = always\n")
        self.repo, self.tree, self.branch = os.path.join(self.tmp, "kode/toko"), os.path.join(self.tmp, "kode/toko/.claude/worktrees/demo"), "feature/demo"
        self.git(self.tmp, "init", "-q", "--bare", "remote.git"); self.git(self.tmp, "clone", "-q", "remote.git", self.repo)
        self.put("kode/toko/.gitignore", "node_modules/\ndist/\n.env\n*.sqlite\n"); self.put("kode/toko/a.txt", "a")
        self.git(self.repo, "add", "-A"); self.git(self.repo, "commit", "-qm", "awal"); self.git(self.repo, "push", "-q", "origin", "main")
        self.put("kode/toko/.git/info/exclude", ".claude/worktrees/\n")
        self.git(self.repo, "worktree", "add", "-q", "--no-track", "-b", self.branch, self.tree, "origin/main")
        self.head = self.commit(); self.git(self.tree, "push", "-q", "origin", self.branch)
        self.terminals(); self.track()

    def git(self, folder, *args): return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, env=self.env, check=True).stdout.strip()
    def wt(self, name, text="isi"): return self.put("kode/toko/.claude/worktrees/demo/" + name, text)

    def commit(self, name="fitur.txt", text="fitur"):
        self.wt(name, text); self.git(self.tree, "add", name); self.git(self.tree, "commit", "-qm", name)
        return self.git(self.tree, "rev-parse", "HEAD")

    def terminals(self, *rows): self.put(".local/bin/hc.json", json.dumps({"terminals": [{"address": f"t{i}", "state": "live", "where": w, "cwd": c} for i, (w, c) in enumerate(rows)]}))

    def track(self, status="done", **worker):
        w = {"name": "w-demo", "terminal": "t1", "session": "s", "worktree": self.tree, "branch": self.branch, "base": "main", **worker}
        self.item = {"id": "demo", "title": "Demo", "repo": self.repo, "status": status, "phase": "ship", "report": "beres", "created": "2030-01-01T00:00:00+00:00",
                     "updated": "2030-01-01T00:00:00+00:00", "closed_at": "2030-01-01T00:00:00+00:00", "worker": w, "history": []}
        self.put("rani ku/data/tracker.json", json.dumps({"items": {"demo": self.item, "antre": {**self.item, "id": "antre", "worker": None}}}))

    def pr(self, sha, state="MERGED"): self.put(".local/bin/gh.json", json.dumps([{"number": 7, "headRefOid": sha, "state": state}]))
    def row(self): return json.loads(self.rani_py("cleanup", "list", "--json"))[0]
    def branches(self): return self.git(self.repo, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()

    def state(self):
        """Every file (content too) in the repo, git's own data included, and the tracker."""
        out = {}
        for d, _, fs in os.walk(self.repo):
            for f in fs:
                p = os.path.join(d, f)
                if os.path.islink(p): out[p] = os.readlink(p)
                elif os.path.isfile(p):
                    with open(p, "rb") as h: out[p] = h.read()
        return out, self.get("rani ku/data/tracker.json")

    def refuses(self, *words):
        before = self.state()
        row = self.row(); self.assertFalse(row["safe"], row)
        text = self.rani_py("cleanup", "remove", "demo", ok=False)
        for w in words: self.assertIn(w, "\n".join(row["reasons"])); self.assertIn(w, text)
        self.assertIn("was not removed", text); self.assertEqual(before, self.state())
        return row

    def removes(self, branch_gone):
        row = self.row(); self.assertEqual(row["reasons"], []); self.assertTrue(row["safe"]); self.assertEqual(bool(row["branch_removed_because"]), branch_gone)
        out = self.rani_py("cleanup", "remove", "demo")
        self.assertFalse(os.path.exists(self.tree)); self.assertEqual(self.branch not in self.branches(), branch_gone)
        self.assertEqual(self.git(self.repo, "worktree", "list").count("\n"), 0); self.assertEqual(self.git(self.repo, "status", "--porcelain"), "")
        return out

    # --- safe path

    def test_pushed_branch_is_kept_and_only_history_changes(self):
        self.wt("node_modules/x/.env", "contoh"); self.wt("dist/app.js"); self.wt(".venv/.gitignore", "*"); self.wt(".venv/bin/python")
        text = self.rani_py("cleanup", "list"); self.assertIn("safe to remove; branch feature/demo is kept", text); self.assertTrue(os.path.exists(self.tree))
        self.removes(branch_gone=False)
        self.assertEqual(self.git(self.repo, "rev-parse", self.branch), self.head)
        it = json.loads(self.get("rani ku/data/tracker.json"))["items"]["demo"]
        self.assertEqual(it["history"][0]["ev"], "cleanup"); self.assertIn(self.head, it["history"][0]["text"])
        self.assertEqual({**it, "history": [], "updated": ""}, {**self.item, "updated": ""})
        # the rest of the template copes with a missing folder
        self.rani_py("snapshot"); snap = json.loads(self.get("rani ku/data/snapshot.json"))
        self.assertEqual(next(i for i in snap["items"] if i["id"] == "demo")["worker"], self.item["worker"])
        self.assertFalse(json.loads(self.rani_py("tracker", "session", "demo"))["worktree_exists"])
        self.assertIn("Folder already gone: demo", self.rani_py("cleanup", "list"))
        self.assertIn("its folder is gone", self.rani_py("cleanup", "remove", "demo", ok=False))

    def test_merged_branch_goes_too(self):
        self.git(self.repo, "merge", "-q", "--no-ff", "-m", "merge", self.branch); self.git(self.repo, "push", "-q", "origin", "main")
        self.git(self.tree, "push", "-q", "-u", "origin", self.branch)
        self.assertIn("already in origin/main", self.removes(branch_gone=True))
        self.assertNotIn("feature/demo", self.get("kode/toko/.git/config"))

    def squash(self):
        self.git(self.repo, "merge", "--squash", self.branch); self.git(self.repo, "commit", "-qm", "squash"); self.git(self.repo, "push", "-q", "origin", "main", ":" + self.branch)

    def test_squash_merge_needs_the_exact_commit(self):
        self.squash()
        self.refuses("1 commit not on any remote")  # gh fails
        self.pr("0" * 40); self.refuses("1 commit not on any remote")
        self.pr(self.head, "CLOSED"); self.refuses("1 commit not on any remote")
        self.pr(self.head); extra = self.commit("susulan.txt"); self.refuses("2 commits not on any remote")
        self.pr(extra); self.assertIn("PR #7 was merged", self.removes(branch_gone=True))

    def test_squash_merge_gitlab(self):
        self.squash(); self.git(self.repo, "remote", "set-url", "origin", "git@gitlab.test:tim/toko.git")
        cfg = json.loads(self.get("rani ku/config.json")); self.put("rani ku/config.json", json.dumps({**cfg, "gitlab_hosts": ["gitlab.test"]}))
        self.pr(self.head); self.refuses("1 commit not on any remote")
        self.put(".local/bin/glab.json", json.dumps([{"iid": 9, "sha": self.head, "state": "merged"}]))
        self.assertIn("MR !9 was merged", self.removes(branch_gone=True))

    def test_dropped_item(self): self.track("dropped"); self.removes(branch_gone=False)

    # --- refusals: refuses() proves that no file, ref or tracker entry changed

    def test_open_item(self):
        for s in ("queued", "working", "needs_decision"): self.track(s); self.refuses("the item is not finished")

    def test_live_or_unknown_session(self):
        self.terminals(("lain / w-demo", "/")); self.assertIs(self.refuses("still running")["live"], True)
        self.terminals(("kerja / shell", self.tree + "/src")); self.refuses("still running")
        self.put(".local/bin/hc.json", "rusak"); self.assertIsNone(self.refuses("hc failed")["live"])
        self.put(".local/bin/hc.json", '{"terminals": [{"address": "t1"}]}'); self.refuses("hc failed")
        os.remove(os.path.join(self.tmp, ".local/bin/hc.json")); self.refuses("hc failed")

    def test_uncommitted_files(self):
        self.wt("a.txt", "ubah"); self.refuses("uncommitted changes: a.txt")
        self.git(self.tree, "add", "a.txt"); self.refuses("uncommitted changes: a.txt")
        self.git(self.tree, "reset", "-q", "--hard"); self.wt("baru/catatan.md"); self.refuses("new uncommitted files: baru/catatan.md")

    def test_untracked_hidden_by_config(self):
        self.git(self.repo, "config", "status.showUntrackedFiles", "no"); self.wt("catatan.md"); self.refuses("catatan.md")

    def test_ignored_files(self):
        self.wt(".env", "KUNCI=1"); self.wt("data/lokal.sqlite"); self.wt("node_modules/x.js")
        text = "\n".join(self.refuses(".env", "data/lokal.sqlite")["reasons"]); self.assertNotIn("node_modules", text); self.assertNotIn("KUNCI", text)

    def test_ignored_file_in_a_tracked_build_folder(self): self.commit("build/x.txt"); self.git(self.tree, "push", "-q", "origin", self.branch); self.wt("build/.env"); self.refuses("build/.env")

    def test_hidden_changes(self):
        self.git(self.tree, "update-index", "--assume-unchanged", "a.txt"); self.wt("a.txt", "rahasia"); self.refuses("hidden from git", "a.txt")
        self.git(self.tree, "update-index", "--no-assume-unchanged", "a.txt"); self.git(self.tree, "update-index", "--skip-worktree", "a.txt"); self.refuses("hidden from git", "a.txt")

    def test_nested_repo(self):
        for d in ("node_modules/fork", "src"):
            self.wt(d + "/x"); self.git(os.path.join(self.tree, d), "init", "-q"); self.refuses("other git repos", d + "/.git"); shutil.rmtree(os.path.join(self.tree, d))

    def test_unreadable_folder(self):
        self.wt("tutup/x"); p = os.path.join(self.tree, "tutup"); os.chmod(p, 0)
        self.addCleanup(lambda: os.path.exists(p) and os.chmod(p, 0o755))
        if os.access(p, os.R_OK): self.skipTest("root")
        self.refuses("failed")

    def test_stash(self):
        self.wt("a.txt", "simpan"); self.git(self.tree, "stash", "push", "-q", "-m", "nanti"); self.refuses("1 stash")
        self.git(self.tree, "stash", "pop", "-q"); self.git(self.tree, "stash"); self.refuses("1 stash")

    def test_other_branch_stash_is_fine(self):
        self.put("kode/toko/a.txt", "utama"); self.git(self.repo, "stash"); self.removes(branch_gone=False); self.assertIn("main", self.git(self.repo, "stash", "list"))

    def test_unpushed(self): self.commit("lokal.txt"); self.refuses("1 commit not on any remote")
    def test_no_remote(self): self.git(self.repo, "remote", "remove", "origin"); self.refuses("not on any remote")
    def test_detached(self): self.git(self.tree, "checkout", "-q", "--detach"); self.refuses("detached")
    def test_other_branch(self): self.git(self.tree, "checkout", "-q", "-b", "lain"); self.refuses("on branch lain, not feature/demo")
    def test_locked(self): self.git(self.repo, "worktree", "lock", "--reason", "jangan", self.tree); self.refuses("is locked")

    def test_merge_and_rebase_in_progress(self):
        self.put("kode/toko/fitur.txt", "lain"); self.git(self.repo, "add", "-A"); self.git(self.repo, "commit", "-qm", "bentrok")
        for cmd in ("merge", "rebase"):
            with self.assertRaises(subprocess.CalledProcessError): self.git(self.tree, cmd, "main")
            self.refuses("still in progress: " + cmd); self.git(self.tree, cmd, "--abort")
        # nothing left to commit, but the merge itself is unfinished
        self.git(self.tree, "merge", "-q", "--no-commit", "-s", "ours", "main"); self.refuses("still in progress: merge")

    def test_submodule(self):
        self.git(self.tree, "submodule", "add", "-q", os.path.join(self.tmp, "remote.git"), "sub"); self.git(self.tree, "commit", "-qm", "sub"); self.git(self.tree, "push", "-q", "origin", self.branch)
        self.refuses("submodule"); self.wt("sub/a.txt", "ubah"); self.refuses("submodule", "uncommitted changes: sub")

    def test_wrong_paths(self):
        for p in (self.repo, self.tmp, os.path.join(self.repo, ".claude")): self.track(worktree=p); self.refuses("its location is not")
        other = os.path.join(self.repo, ".claude/worktrees/lain"); self.git(self.repo, "worktree", "add", "-q", "-b", "lain", other)
        self.track(worktree=other); self.refuses("its location is not")
        link = os.path.join(self.tmp, "tautan"); os.symlink(self.repo, link); self.track(worktree=link); self.refuses("its location is not")

    def test_symlink_out_and_unregistered(self):
        away = os.path.join(self.tmp, "pindah"); self.git(self.repo, "worktree", "move", self.tree, away); os.symlink(away, self.tree); self.refuses("its location is not")
        os.remove(self.tree); os.makedirs(self.tree); self.wt("penting.txt"); self.refuses("not a registered worktree")

    def test_broken_git_is_never_clean(self):
        self.wt("penting.txt"); os.remove(os.path.join(self.tree, ".git")); self.refuses("not connected to the item's repo")

    def test_broken_index(self):
        with open(self.git(self.tree, "rev-parse", "--path-format=absolute", "--git-path", "index"), "w") as f: f.write("rusak")
        self.refuses("git status failed", "git ls-files failed")

    def test_git_env_is_ignored(self):
        self.wt("penting.txt"); self.env["GIT_DIR"] = os.path.join(self.tmp, "remote.git")
        text = self.rani_py("cleanup", "remove", "demo", ok=False); self.assertIn("penting.txt", text); self.assertTrue(os.path.exists(self.tree + "/penting.txt"))

    def test_change_during_the_slow_lookup(self):
        self.put(".local/bin/gh.hook", f"echo x > '{self.tree}/telat.txt'")
        self.assertIn("telat.txt", self.rani_py("cleanup", "remove", "demo", ok=False)); self.assertTrue(os.path.exists(self.tree + "/telat.txt"))

    def test_branch_moved_during_the_slow_lookup(self):
        self.put(".local/bin/gh.hook", f"cd '{self.tree}' && git commit -q --allow-empty -m telat")
        self.assertIn("changed during the check", self.rani_py("cleanup", "remove", "demo", ok=False)); self.assertTrue(os.path.exists(self.tree))

    def test_no_bulk_or_force(self):
        before = self.state()
        for args in ([], ["--force", "demo"], ["demo", "antre"], ["--all"], ["antre"], ["tidak-ada"]): self.rani_py("cleanup", "remove", *args, ok=False)
        self.assertEqual(before, self.state())


if __name__ == "__main__":
    unittest.main()
