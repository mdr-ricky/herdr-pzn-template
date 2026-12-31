import json, os, struct, subprocess, sys, unittest, zlib
from test_template import Base, ROOT

HOLD = r"""
git push
git push origin main
git -C /x push origin main
cd /x && git push
sh -c 'git push origin main'
bash -lc "cd /x; git push"
FOO=1 sudo -u me git push
echo ok; (git push)
echo "$(git push origin main)"
`git push`
if true; then git push; fi
ls | xargs -n 1 git push origin
env -u X git push
env -iu X git push
env -iS "git push"
env -uC git push
env -uX git push
env -C /x git push
env -S"git push"
env -vS "-u X git push"
env --split-string="git push"
env --unset=X git push
env --unset X git push
env -P /bin git push
env --unknown git push
env -S "git\\_push"
env -- git push
env -S 'X=1 #' git push
env -C /x -S "git push"
sudo -nu me git push
sudo --user me git push
exec -la x git push
exec -c git push
xargs -0I {} git push
timeout 60 git push
eval "git push origin main"
git push # don't forget
rtk git push
rtk proxy git push
/usr/bin/git push
g=git; $g push
git $CMD
git -c alias.x=push x
git remote set-url origin https://example.com/x.git
git config remote.origin.url https://example.com/x.git
git config alias.kirim push
git subtree push --prefix a origin b
gh pr create --title x --body y
gh pr merge 3 --squash
gh -R a/b pr comment 3 --body x
gh issue close 3
gh release create v1
gh workflow run x.yml
gh repo delete a/b
gh secret set X
gh auth token
gh api -X POST repos/a/b/issues
gh api --method=DELETE repos/a/b
gh api repos/a/b/issues -f title=x
gh api graphql -f query='mutation { x }'
gh api graphql -F query=@q.graphql
glab mr create --fill
glab mr note 3 -m x
glab mr merge 3
glab ci retry 3
glab api projects/1/issues -f title=x
npm publish
pnpm publish --access public
yarn npm publish
bun publish
npm run deploy
pnpm deploy:prod
yarn release
npx vercel --prod
vercel
netlify deploy --prod
wrangler deploy
kubectl -n prod apply -f x.yml
terraform apply
aws s3 cp a s3://b
gcloud run deploy x
docker push a/b
docker buildx build --push .
cargo publish
python3 -m twine upload dist/*
gem push x.gem
make deploy
./scripts/deploy.sh
bash scripts/release.sh
scp a me@host:/x
rsync -a dist/ me@host:/x
ssh me@host 'systemctl restart x'
mattermost send town "halo"
mattermost --json reply town 1 "halo"
mattermost cron run x
curl -X POST https://example.com/x
curl -sXPOST https://example.com/x
curl -d a=1 https://example.com/x
curl --json '{}' https://localhost:1@example.com/x
curl -F f=@a https://example.com
http POST https://example.com a=1
python3 -c 'import os; os.system("git push")'
python3 -c 'import subprocess; subprocess.run(["git", "push"])'
node -e 'require("child_process").execSync("gh pr merge 3")'
osascript -e 'tell application "Messages" to send "x"'
find . -name x -exec git push \;
echo 'git push' | sh
bash <<< 'git push'
echo 'tidak ditutup; git push
echo "$(echo git push)" | sh
x=$(cat perintah) && $x push origin main
kill $(lsof -ti:3000) $(git push origin main)
$(which gh) pr merge 3
curl -d a=1 "$(cat url)"
python3 -I scripts/cleanup.py remove a
""".strip().split("\n")

PASS = r"""
git status
git -C /x log --oneline -5
git commit -m "docs: jelaskan git push dan gh pr create"
git commit -m 'a; git push'
git fetch origin && git rebase origin/main
git push --dry-run origin main
git stash push -m x
git remote -v
git config user.name
git -c core.pager=cat log
gh pr view 3 --json title
gh pr list -R a/b
gh pr checks 3
gh run view 3 --log-failed
gh issue list | head -5
gh auth status
gh search prs x
gh api repos/a/b/pulls
gh api -X GET search/issues -f q=x
gh api graphql -f query='query { viewer { login } }'
glab mr list
glab mr diff 3
glab ci status
glab api projects/1/merge_requests
npm install
npm test
npm run build
pnpm exec tsc --noEmit
npx eslint .
kubectl -n prod get pods
terraform plan
docker build -t x .
docker compose up -d
python3 -m unittest discover -s tests
python3 -c 'print("push")'
curl -s https://example.com/x
curl -s -X POST http://localhost:3000/api -d '{}'
curl --json '{}' http://127.0.0.1:8080/x
mattermost --json unread
mattermost read town
grep -rn "git push" docs
rg 'gh pr merge' .
echo "jangan git push dulu"
ls -la > out.txt 2>&1
echo it\'s fine
echo 'tidak ditutup
kill $(lsof -ti:3000) $(lsof -ti:3001)
export A=1 && kill $(lsof -nP -tiTCP:3190 -sTCP:LISTEN) $(lsof -nP -tiTCP:3191 -sTCP:LISTEN)
$PY -m pytest -q
"$(npm root)/.bin/tsc" --noEmit
echo $(( $n + 1 ))
rm -f $(ls *.log) `ls *.tmp`
python3 -I scripts/cleanup.py remove --help
make test
""".strip().split("\n")

# Lines joined with a backslash, as the shell joins them. The first list must be held, the second must pass.
JOINED = ["git pu\\\nsh origin main", "g\\\nit push origin main", "git \\\n  push \\\n  origin main", "sh -c 'git pu\\\nsh origin main'", 'bash -c "git pu\\\nsh origin main"', "bash <<'EOF'\ngit pu\\\nsh origin main\nEOF",
          "bash <<EOF\ngit pu\\\nsh origin main\nEOF", 'echo "$(git pu\\\nsh origin main)"', "echo `gh p\\\nr create`", "# note \\\ngit push origin main", "echo a\\\\\ngit push origin main", "echo 'a\\\n'; git push origin main",
          "cat > n <<'EOF'\nx \\\nEOF\ngit push origin main", "npm pub\\\nlish", "cur\\\nl -d x https://a.example", "echo 'gh pr cre\\\nate' | sh", "python3 - <<'EOF'\nimport os; os.system('git pu\\\nsh')\nEOF"]
APART = ["git log \\\n  --oneline \\\n  -5", 'docker run --rm \\\n  -v "$PWD":/w \\\n  node:20 npm test', "rg a \\\n  src | head -5", "echo 'git pu\\\nsh'", "cat > n.md <<'EOF'\nDon't git push \\\nyet\nEOF\necho ok",
         "git commit -m \"$(cat <<'EOF'\nfix: a\n\nIt's done \\\nnow # not a comment\nEOF\n)\"", 'for f in *; do\n  echo "$f"  # it\'s a file\ndone', "if [ -f x ]; then\n  echo $((1 << 3)) $(( (1+2)*3 ))\nfi", 'case $x in\n  a) echo a;;\n  *) echo "b)";;\nesac',
         "gh pr list \\\n  --json title \\\n  --jq '.[].title'", "curl -s \\\n  https://a.example \\\n  -o x"]


def png(extra=b""):
    chunk = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0\0")) + chunk(b"IEND", b"") + extra


class Hooked(Base):
    maxDiff = None
    """An installed guard, a repo with a worker's worktree, and ways to ask it."""
    def setUp(self):
        super().setUp(); self.install()
        self.repo, self.tree = os.path.join(self.tmp, "repo"), os.path.join(self.tmp, "repo", ".claude", "worktrees", "a")
        self.git("init", "-q", "--bare", "-b", "main", os.path.join(self.tmp, "hub.git")); self.git("init", "-q", "-b", "main", self.repo)
        self.git("-C", self.repo, "remote", "add", "origin", os.path.join(self.tmp, "hub.git"))
        self.git("-C", self.repo, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m", "x")
        self.git("-C", self.repo, "push", "-q", "origin", "main"); self.git("-C", self.repo, "worktree", "add", "-q", "--no-track", "-b", "feature/a", self.tree)
        self.put("rani ku/data/tracker.json", json.dumps({"items": {"a": {"id": "a", "status": "working", "worker": {"session": "s1", "worktree": self.tree, "branch": "feature/a"}}}}))
        self.hook = json.loads(self.get("rani ku/worker-settings.json"))["hooks"]["PreToolUse"][0]["hooks"][0]["command"].replace("python3", f"'{sys.executable}'", 1)

    def git(self, *a): subprocess.run(["git", *a], check=True, env=self.env, capture_output=True)

    def ask(self, command=None, tool="Bash", session="rani", cwd=None, raw=None):
        r = subprocess.run(self.hook, shell=True, capture_output=True, text=True, env=self.env,
                           input=raw or json.dumps({"session_id": session, "cwd": cwd or self.tmp, "tool_name": tool, "tool_input": {"command": command} if command else {}}))
        if r.returncode: return r.returncode
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout else None

    def judged(self, calls, cwd=None, session="rani"):
        """Judge many calls in one process; the hook itself is checked in the other tests. A call is a command, or (tool, input)."""
        code = "import sys, json; sys.path.insert(0, sys.argv[1]); import guard; print(json.dumps([guard.judge(d) for d in json.load(sys.stdin)]))"
        calls = [("Bash", {"command": c}) if isinstance(c, str) else c for c in calls]
        return json.loads(self.run_py("-c", code, os.path.join(self.rani, "scripts"), stdin=json.dumps([{"tool_name": t, "session_id": session, "cwd": cwd or self.tmp, "tool_input": i} for t, i in calls])))

    def check(self, held, passed, **k):
        why = self.judged([*held, *passed], **k)
        self.assertEqual([c for c, w in zip(held, why) if not w], [], "must be held")
        self.assertEqual([(c, w) for c, w in zip(passed, why[len(held):]) if w], [], "must pass")


class Guard(Hooked):

    def test_commands(self):
        self.check(HOLD + JOINED, PASS + APART)

    def test_unreadable_is_held_without_a_second_check(self):
        deny = self.hook.replace(" || exit 2", " --deny a || exit 2")
        r = subprocess.run(deny, shell=True, capture_output=True, text=True, env=self.env, input=json.dumps({"cwd": self.tree, "tool_name": "Bash", "tool_input": {"command": "$PY -m pytest"}}))
        self.assertIn('"deny"', r.stdout); self.assertIsNone(self.ask("$PY -m pytest"))

    def test_hook_and_failures(self):
        self.assertEqual(self.ask("git push origin main"), "ask"); self.assertIsNone(self.ask("git status")); self.assertEqual(self.ask("true && \\\n  git push"), "ask")
        self.assertEqual(self.ask(raw="bukan json"), 2)
        self.put("rani ku/data/tracker.json", "rusak"); self.assertEqual(self.ask("git status"), 2)
        os.remove(os.path.join(self.rani, "scripts", "guard.py")); self.assertEqual(self.ask("git status"), 2)
        self.assertEqual(json.loads(self.get("rani ku/rani-settings.json"))["hooks"]["PreToolUse"][0]["matcher"], "Bash|Monitor|PowerShell|Edit|MultiEdit|Write|NotebookEdit|mcp__.*")

    def test_worker_pushes_only_its_own_branch(self):
        mine = lambda c, **k: self.ask(c, session="s1", **{"cwd": self.tree, **k})
        for c in ("git push -u origin feature/a", "git push origin HEAD", "git push origin feature/a:feature/a", f"cd '{self.tree}' && git push -q origin feature/a", f"git -C '{self.tree}' push origin feature/a"):
            self.assertIsNone(mine(c), c)
        for c in ("git push", "git push origin main", "git push origin feature/a:main", "git push origin HEAD:main", "git push -f origin feature/a", "git push --force-with-lease origin feature/a", "git push origin +feature/a",
                  "git push origin :feature/a", "git push --delete origin feature/a", "git push --all origin", "git push origin feature/a main", "git push -o merge_request.create origin feature/a",
                  "git push https://example.com/x feature/a", "git -c remote.origin.url=x push origin feature/a", "GIT_DIR=/x git push origin feature/a", "cd .. && git push origin feature/a",
                  "cd $X && git push origin feature/a", "git push origin feature/a && git push origin main", "git push origin feature/a; gh pr create"):
            self.assertEqual(mine(c), "ask", c)
        self.assertEqual(self.ask("git push origin feature/a", cwd=self.tree), "ask")  # not that worker's session
        self.git("-C", self.tree, "push", "-q", "-u", "origin", "feature/a"); self.assertIsNone(mine("git push"))
        self.git("-C", self.tree, "config", "remote.origin.push", "feature/a:main"); self.assertEqual(mine("git push"), "ask")

    def test_push_destination_and_workflows(self):
        mine = lambda c: self.ask(c, session="s1", cwd=self.tree); push = "git push origin feature/a"
        def commit(name):
            p = os.path.join(self.tree, name); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as f: f.write("x")
            self.git("-C", self.tree, "add", "-A"); self.git("-C", self.tree, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-qm", "x")
        self.assertEqual(self.ask("cd / && env cd '%s'; %s" % (self.tree, push), session="s1", cwd=self.tree), "ask")
        store = json.loads(self.get("rani ku/data/tracker.json")); store["items"]["a"]["worker"]["push_url"] = os.path.join(self.tmp, "hub.git"); self.put("rani ku/data/tracker.json", json.dumps(store))
        commit("src/a"); self.assertIsNone(mine(push))
        self.git("-C", self.repo, "config", "remote.origin.pushurl", "https://a.example/x"); self.assertEqual(mine(push), "ask"); self.git("-C", self.repo, "config", "--unset", "remote.origin.pushurl")
        self.git("-C", self.repo, "config", "url.https://a.example/.insteadOf", self.tmp); self.assertEqual(mine(push), "ask"); self.git("-C", self.repo, "config", "--remove-section", "url.https://a.example/"); self.assertIsNone(mine(push))
        commit(".github/workflows/a.yml"); self.assertEqual(mine(push), "ask")
        self.assertEqual(self.ask(push, session="s1", cwd=os.path.join(self.tree, "src")), "ask"); self.assertEqual(mine("cd src && " + push), "ask")
        self.git("-C", self.tree, "push", "-q", "-u", "origin", "feature/a"); self.assertIsNone(mine("git push"))  # already there, approved
        commit("src/b"); self.assertIsNone(mine("git push")); commit(".github/workflows/b.yml"); self.assertEqual(mine("git push"), "ask")

    def test_commit_and_push_in_one_command(self):
        store = json.loads(self.get("rani ku/data/tracker.json")); store["items"]["a"]["worker"]["push_url"] = os.path.join(self.tmp, "hub.git"); self.put("rani ku/data/tracker.json", json.dumps(store))
        tree = "repo/.claude/worktrees/a/"; push = "git push origin feature/a"; g = lambda *a: self.git("-C", self.tree, "-c", "user.name=a", "-c", "user.email=a@example.com", *a)
        judge = lambda *c: self.judged(c, cwd=self.tree, session="s1")
        def every(commands, held): got = judge(*commands); self.assertEqual([(c, w) for c, w in zip(commands, got) if bool(w) != held], [], "must be held" if held else "must pass")
        ci = "git add -A && git commit -m x && " + push
        self.put(tree + "src/a", "x"); g("add", "-A"); g("commit", "-qm", "x"); self.git("-C", self.repo, "branch", "other", "feature/a")
        fine = [push, ci, "git commit -am 'fix .github/workflows docs' && " + push, "git status && " + push, "git fetch origin && git rebase origin/main && " + push, "git pull --rebase origin main && " + push, "git pull && " + push,
                "git merge origin/main -m x && " + push, "git merge other && " + push, "git cherry-pick other && " + push, "git stash && " + push, "git checkout feature/a && " + push, "echo x > src/b && " + ci, "cp -r src lib && " + ci, "cd src && " + ci, "git restore src/a && " + push,
                "git mv src/a src/c && " + ci, "git fetch --all && git rebase origin/main && " + push, "git checkout -b new && git checkout feature/a && " + push, "git checkout src/a && " + push, "python3 -c 'open(\"src/x\", \"w\")' && " + ci, "git merge -m 'a b' origin/main && " + push, "git cherry-pick -x other && " + push, "git rebase -x 'npm test' origin/main && " + push, "git merge -s ort origin/main && " + push, "git switch -c new2 && git switch feature/a && " + push]
        self.put(tree + "flow.py", "p = '.github/workflows/a.yml'\nopen(p, 'w').write('x')\n"); every(fine, False)
        every([f"{x} && {ci}" for x in ("echo x > .github/workflows/a.yml", "mkdir -p .github/workflows && cp /x/a.yml .github/workflows/", "cd .github && mv /x/workflows .", "tar xf x.tar", "patch -p1 < x.diff", "cp -r /x/. .", "sed -i '' s/a/b/ .GitHub/workflows/a.yml",
                                                "git checkout other -- .github/workflows", "git restore --source other .", "git apply x.diff", "git mv src/a .github/workflows/a.yml",
                                                "git mv src/.github .", "git -C src mv a ../.github/workflows", "python3 -c 'open(\".github/workflows/a.yml\", \"w\").write(\"x\")'", "python3 flow.py", "cd .github/workflows && python3 -c 'open(\"a.yml\", \"w\")'; cd ../..")]
              + [f"git {x} && {push}" for x in ("am x.patch", "revert --no-edit HEAD", "stash pop", "cherry-pick $X", "pull /x main", "pull origin pull/5/head", "pull origin a:b", "merge gone", "rebase --onto=gone main", "fetch origin pull/5/head && git merge FETCH_HEAD", "fetch /x main && git merge other", "fetch origin a:other && git merge other", "fetch origin && git cherry-pick origin/main", "merge `cat x`", "update-ref refs/heads/feature/a x")]
              + [f"for i in 1 2; do {push}; echo x > .github/workflows/a.yml; git add -A; git commit -m x; done"], True)
        self.put(tree + ".github/workflows/a.yml", "x"); self.assertEqual([bool(x) for x in judge(push, ci, "git commit -am x; " + push, "cd src && " + ci)], [False, True, True, True])  # untracked
        g("add", "-A"); self.assertEqual([bool(x) for x in judge(push, "git commit -m x && " + push)], [False, True])  # in the index
        g("reset", "-q"); self.git("-C", self.tree, "checkout", "-q", "-b", "flow"); g("add", "-A"); g("commit", "-qm", "x"); self.git("-C", self.tree, "checkout", "-q", "feature/a")
        every([push], False); every([f"git {x} && {push}" for x in ("checkout flow && git checkout feature/a", "rebase --onto=flow main", "merge -", "cherry-pick -x flow", "cherry-pick -s flow", "rebase -m flow", "branch -C flow feature/a", "merge -S flow", "merge " + "a" * 40, "reset --hard " + "a" * 40, f"fetch /x main && git merge {'a' * 40}")], True); every([f"git {x} flow && {push}" for x in ("merge", "cherry-pick", "reset --hard", "rebase")], True)
        self.git("-C", self.repo, "push", "-q", "origin", "flow"); every(["git cherry-pick flow && " + push], True)  # origin has that commit, but this one is new

    def test_a_failed_workflow_check_is_held(self):
        judge = "import sys, json; sys.path.insert(0, sys.argv[1]); import guard, subprocess; real = subprocess.run\ndef run(a, **k):\n    if sys.argv[2] in a:\n        if sys.argv[3] == 'late': raise subprocess.TimeoutExpired(a, 5)\n        return subprocess.CompletedProcess(a, 128, '', 'x')\n    return real(a, **k)\nsubprocess.run = run\nprint(guard.judge(json.load(sys.stdin)))"
        for part, how, command, held in (("log", "late", "git push origin feature/a", True), ("log", "error", "git push origin feature/a", True), ("status", "late", "git commit -am x && git push origin feature/a", True), ("status", "late", "git push origin feature/a", False)):
            got = self.run_py("-c", judge, os.path.join(self.rani, "scripts"), part, how, stdin=json.dumps({"tool_name": "Bash", "session_id": "s1", "cwd": self.tree, "tool_input": {"command": command}}))
            self.assertEqual("the check failed" in got, held, (part, how, got))

    def test_worker_uploads_only_its_own_images(self):
        mine = lambda c, **k: self.ask(c, session="s1", **{"cwd": self.tree, **k})
        rel = "repo/.claude/worktrees/a/"
        for f in (rel + "a.png", rel + "sub/b.PNG", "luar.png"):
            p = self.put(f, "")
            with open(p, "wb") as out: out.write(png())
        jpg, gif, webp = b"\xff\xd8\xff\xe0\0\x04ab\xff\xda\0\x02xx\xff\xd9", b"GIF89a" + b"x" * 20 + b"\0;", b"RIFF" + struct.pack("<I", 12) + b"WEBPVP8 xxxx"
        for f, d in (("a.jpg", jpg), ("a.gif", gif), ("a.webp", webp), ("tail.png", png(b"TOKEN=1")), ("head.png", b"\x89PNG\r\n\x1a\nTOKEN=1"), ("tail.jpg", jpg + b"TOKEN=1"), ("tail.gif", gif + b"TOKEN=1"), ("tail.webp", webp + b"TOKEN=1")):
            with open(os.path.join(self.tree, f), "wb") as out: out.write(d)
        self.put(rel + "rahasia.png", "TOKEN=1"); self.put(rel + ".env", "TOKEN=1"); os.symlink(os.path.join(self.tmp, "luar.png"), os.path.join(self.tree, "tautan.png"))
        up = lambda path, where="projects/:fullpath/uploads", more="": f"glab api --method POST {where} --form 'file=@{path}'{more}"
        for c in (up("a.png"), up("a.jpg"), up("a.gif"), up("a.webp"), up(self.tree + "/sub/b.PNG"), "rtk proxy " + up("a.png"), up("a.png") + " | jq -r .markdown", f"cd '{self.tree}'; " + up("a.png"), "glab api -X POST projects/:id/uploads --form file=@a.png"):
            self.assertIsNone(mine(c), c)
        for v in ("GIT_PAGER", "GIT_EDITOR", "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS", "GIT_DIR", "GITLAB_HOST", "GITLAB_\\\nHOST", "HOME"): self.assertEqual(mine(f"{v}=x " + up("a.png")), "ask", v)
        self.assertIsNone(mine(up("a.png") + " \\\n  | jq -r .markdown"))
        for c in (up("tail.png"), up("head.png"), up("tail.jpg"), up("tail.gif"), up("tail.webp"), up(".env"), up("rahasia.png"), up("tautan.png"), up("../../../../luar.png"), up("tidak-ada.png"), up("$F"), up("*.png"), up("a.png", "projects/99/uploads"), up("a.png", "projects/:fullpath/issues"),
                  up("a.png", more=" --hostname lain.test"), up("a.png", more=" -R x/y"), up("a.png", more=" --form 'file=@.env'"), "GITLAB_HOST=lain.test " + up("a.png"), "export GITLAB_HOST=lain.test; " + up("a.png"),
                  "cd ..; " + up(self.tree + "/a.png"), up("a.png") + "; glab mr create --fill", up("a.png").replace("glab", "gh")):
            self.assertEqual(mine(c), "ask", c)
        self.assertEqual(self.ask(up("a.png"), cwd=self.tree), "ask")  # not that worker's session

    def test_scripts_and_aliases(self):
        self.put("x.sh", "#!/bin/sh\necho hai\ngit push origin main\n"); self.put("y.sh", "#!/bin/sh\n# git push di sini dilarang\necho hai\n")
        self.put("k.py", 'import subprocess\nsubprocess.run(["gh", "pr", "merge", "3"])\n'); self.put("package.json", json.dumps({"scripts": {"kirim": "git push origin main", "cek": "tsc"}}))
        for c, want in (("sh x.sh", "ask"), ("./x.sh", "ask"), ("python3 k.py", "ask"), ("npm run kirim", "ask"), ("sh y.sh", None), ("npm run cek", None), (f"python3 -I '{self.rani}/scripts/forge.py' list prs", None),
                        (f"python3 -I '{self.rani}/scripts/cleanup.py' list", None), (f"python3 -I '{self.rani}/scripts/cleanup.py' remove a", "ask"),
                        ("cat > n.md <<'EOF'\ngit push\nEOF", None), ("bash <<'EOF'\ngit push\nEOF", "ask"), ("python3 - <<'EOF'\nimport os; os.system('git push')\nEOF", "ask")):
            self.assertEqual(self.ask(c), want, c)
        self.git("-C", self.repo, "config", "alias.kirim", "push origin main"); self.git("-C", self.repo, "config", "alias.s", "status -sb"); self.git("-C", self.repo, "config", "alias.z", "!gh pr merge 3")
        for c, want in (("git kirim", "ask"), ("git z", "ask"), ("git s", None)): self.assertEqual(self.ask(c, cwd=self.repo), want, c)

    def test_mcp(self):
        for tool, want in (("mcp__mattermost__mattermost_send_message", "ask"), ("mcp__github__create_pull_request", "ask"), ("mcp__plugin_x_linear__updateIssue", "ask"), ("mcp__gmail__reply", "ask"),
                           ("mcp__mattermost__mattermost_get_post", None), ("mcp__github__list_issues", None), ("mcp__serena__replace_symbol_body", None), ("mcp__playwright__browser_click", "ask"), ("mcp__chrome-devtools__navigate_page", "ask")):
            self.assertEqual(self.ask(tool=tool), want, tool)


if __name__ == "__main__":
    unittest.main()
