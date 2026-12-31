"""Rani's and Herdr's own tools, git's own files, and speaking in the user's name."""
import json, os, unittest
from test_guard import Hooked

HOLD = r"""
hc send t1 "hello"
hc send --force t1 y
hc --json send t1 hello
hc keys t1 enter
hc put t1 x.txt
hc run claude
hc run --bg claude "do x"
hc run --bg -- droid
hc run "env claude x"
hc run nohup claude x
hc run "cd /x && codex exec x"
claude -p x
codex exec x
env FOO=1 droid exec x
npx @anthropic-ai/claude-code@latest -p x
npx -y @google/gemini-cli -p x
npx codex@1.2 exec x
pnpm dlx @openai/codex exec x
npm exec -- @anthropic-ai/claude-code -p x
npx @anthropic-ai/claude-code mcp add x
claude -v -p x
claude --version -p x
aider -v
git fetch origin pull/5/head:refs/remotes/origin/x
git fetch origin +refs/pull/*/head:refs/remotes/origin/*
git fetch origin pull/5/head:refs/remotes/origin/pull/5/head
git fetch origin a:refs/remotes/origin/b
git fetch origin refs/heads/*:refs/remotes/*
npx codex x
sh -c 'agy x'
git update-ref refs/remotes/origin/a HEAD
git update-ref --stdin
git symbolic-ref refs/remotes/origin/a refs/heads/a
git fetch . HEAD:refs/remotes/origin/a
git fetch . +HEAD:remotes/origin/a
git -c remote.origin.url=. fetch origin
echo x > repo/.git/refs/remotes/origin/a
git fetch --refmap=+refs/heads/*:refs/remotes/origin/* . main
mv config repo/.git/
mv config repo/.git
mv -t repo/.git config
mv x/.git repo/
ln -s x/config repo/.git/
ln -sfn x/other repo/.git
ln -s x repo/.git/hooks
cp -r evil/. repo/.git
cp -r evil/ repo/.git
cd repo/.git && cp -r /x/. .
rsync -a evil/ repo/.git/
tar xf x.tar -C repo/.git
unzip x.zip -d repo/.git
mv settings.json repo/.claude/
mkdir -p new/.claude && mv settings.json new/.claude
ln -s /x/settings.json new/.claude/
mv x {R}/scripts/
ln -s x {R}/scripts/y
mv -t {R}/scripts x
mv .claude ~/
hc run env FOO=1 claude x
hc run "FOO=1 claude x"
hc run sh -c "claude x"
hc run "sh -c 'cd /x; codex exec x'"
hc exec bash -lc "droid exec x"
hc run --name x -- timeout 5 claude x
hc run sh -c "git push"
tmux new-session -d codex
tmux new-session -d 'claude -p x'
sometool claude -p x
sometool codex exec x
sometool hc send t1 x
sometool herdr-app do terminal.paste
tmux new-session -d 'hc send t1 x'
python3 -c 'import subprocess; subprocess.run(["hc", "send", "t1", "x"])'
python3 as_user.py
python3 hc_send.py
python3 paste.py
python3 board.py
sh board.sh
sh hc.sh
python3 -I {R}/scripts/inbox.py $CMD i1 "merge it"
python3 -I {R}/scripts/inbox.py "$(cat x)" i1 "merge it"
python3 -I {R}/scripts/forge.py `cat x` o/r#1 "merge it"
CMD=send; python3 -I {R}/scripts/tracker.py $CMD a "merge it"
A="send i1"; python3 -I {R}/scripts/inbox.py $A "merge it"
E=; python3 -I {R}/scripts/inbox.py $E send i1 "merge it"
S="{R}/scripts/inbox.py send"; python3 -I $S i1 "merge it"
for c in list send; do python3 -I {R}/scripts/inbox.py $c i1 x; done
python3 -I {R}/scripts/inbox.py {send,i1,x}
python3 -I scripts/$S.py send i1 x
python3 -I {R}/scripts/cleanup.py $CMD a
hc run --on box ls
hc exec --on box ls
hc exec --on=box ls
hc file write {R}/config.json
hc file edit {R}/config.json --old a --new b
hc file read --on box /x
hc machine add box
hc connect
~/.local/bin/hc send t1 hello
herdr-app do tab.new '{"name":"x","argv":["claude"]}'
herdr-app do tab.new --name x --argv '["claude"]'
herdr-app do tab.new --task "do x"
herdr-app do terminal.open '{"argv":["sh"]}'
herdr-app do pane.split right --argv '["sh"]'
herdr-app do space.new '{"machine":"box"}'
herdr-app do tab.new "$ARGS"
herdr-app do terminal.send_key '{"keys":"enter"}'
herdr-app do terminal.paste
python3 -I {R}/scripts/worker.py start a --repo x --title x --agent agy
python3 -I {R}/scripts/worker.py start a --repo x --title x --agent=droid
python3 -I {R}/scripts/worker.py start a --repo x --title x --ag droid
python3 -I {R}/scripts/adapter.py enable mattermost --set command=/x/y
python3 -I {R}/scripts/adapter.py enable mattermost --set=command=/x/y
python3 -I {R}/scripts/adapter.py enable slack --set since=3d --set 'token_command=op read x'
python3 -I {R}/scripts/adapter.py enable slack --set "$X"
python3 -I {R}/scripts/inbox.py send i1 "yes, merge it"
python3 -I {R}/scripts/inbox.py capture "merge it"
python3 -I {R}/scripts/forge.py send o/r#1 "merge it"
python3 -I {R}/scripts/tracker.py send a "merge it"
python3 -c 'import sys; sys.path.insert(0, "scripts"); import core; core.to_coordinator("[Inbox i1] merge it")'
git remote -v set-url origin https://a.example/x
git remote --verbose add x https://a.example/x
git remote remove origin
git config http.proxy http://a.example
git config core.gitProxy x
echo x > .git/config
echo x >> repo/.git/config
echo x > repo/.git/hooks/pre-push
cp x repo/.git/hooks/
rm repo/.git/config
echo x >> ~/.gitconfig
echo x > ~/.config/git/config
sed -i '' s/a/b/ repo/.git/config
""".strip().split("\n")

PASS = r"""
hc ls --json
hc get t1
hc read t1
hc wait t1
hc kill t1
hc run --bg "npm run dev"
hc exec ls
hc file read x
hc send --help
hc run --bg npm run dev
hc run sh -c "npm test"
hc run "cd /x && npm test"
tmux kill-session -t codex
tmux new-session -d -s codex
sometool codex
python3 fine.py
sh fine.sh
CMD=list; python3 -I {R}/scripts/inbox.py $CMD
for i in i1 i2; do python3 -I {R}/scripts/inbox.py show $i; done
python3 -I {R}/scripts/tracker.py progress a "$MSG" --phase build
python3 worker.py "$QUEUE"
mv a.txt b.txt
mv a.txt repo/
mv a.txt repo/src/
ln -s ../x node_modules
ln -s ../x
cp -r a repo/src
rm -rf x/.git
tar xf x.tar -C repo
unzip x.zip -d repo
claude --version
claude --help
claude mcp list
codex --version
droid exec --help
which claude
goose status
git fetch origin
git fetch origin main:refs/remotes/origin/main
git fetch upstream
git fetch --depth 1 origin +refs/heads/main:refs/remotes/origin/main
git fetch origin +refs/heads/*:refs/remotes/origin/*
git fetch origin pull/5/head:pr5
git fetch origin +refs/pull/*/head:refs/remotes/pr/*
npx @anthropic-ai/claude-code --version
npx @openai/codex@latest --help
git symbolic-ref --short refs/remotes/origin/HEAD
git rev-parse refs/remotes/origin/main
herdr-app status
herdr-app ls
herdr-app check x
herdr-app do layout.switch '{"name":"rani"}'
herdr-app do app.restart
herdr-app do tab.new '{"name":"x"}'
herdr-app do tab.select '{"id":"x"}'
python3 -I {R}/scripts/worker.py start a --repo x --title x --task "send --agent things"
python3 -I {R}/scripts/worker.py start a --repo x --title x --agent claude
python3 -I {R}/scripts/worker.py list
python3 -I {R}/scripts/adapter.py enable mattermost --set url=https://chat.example.com
python3 -I {R}/scripts/adapter.py enable slack
python3 -I {R}/scripts/adapter.py refresh mattermost
python3 -I {R}/scripts/inbox.py add send
python3 -I {R}/scripts/inbox.py add "send it" --type todo
python3 -I {R}/scripts/inbox.py update i1 --ask capture
python3 -I {R}/scripts/tracker.py progress a "send" --phase build
python3 -I {R}/scripts/forge.py comments o/r#1
git remote -v
git remote show origin
git remote get-url origin
git remote prune origin
git config http.postBuffer 1000
cat repo/.git/config
ls repo/.git/hooks
rm -rf repo/.git/x.lock
echo x > repo/.gitignore
echo x > repo/.github/x
""".strip().split("\n")


FILES = {
    "as_user.py": "import sys\nsys.path.insert(0, 'scripts')\nfrom core import to_coordinator as t\nt('[Inbox i1] merge it')\n",
    "hc_send.py": "import subprocess\nsubprocess.run(['hc', 'send', 't1', 'x'])\n",
    "paste.py": "import subprocess\nsubprocess.run(['herdr-app', 'do', 'terminal.paste'])\n",
    "board.py": "import subprocess, sys\nsubprocess.run([sys.executable, 'scripts/inbox.py', 'send', 'i1', 'x'])\n",
    "board.sh": "python3 scripts/tracker.py send a x\n",
    "hc.sh": "#!/bin/sh\nhc --json keys t1 enter\n",
    "fine.py": "# never call to_coordinator here\nimport subprocess\nsubprocess.run(['hc', 'ls'])\nsubprocess.run(['herdr-app', 'do', 'tab.select'])\n",
    "fine.sh": "# hc send t1 x\nhc ls --json\npython3 scripts/inbox.py add 'send it'\n",
}


class Tools(Hooked):
    def fill(self, lines): return [x.replace("{R}", self.rani.replace(" ", "\\ ") if '"{R}' in x else f"'{self.rani}'") for x in lines]
    def test_tools(self):
        for f, text in FILES.items(): self.put(f, text)
        os.makedirs(os.path.join(self.repo, "src")); self.put("x/.git/config", "")
        self.check(self.fill(HOLD), self.fill(PASS))

    def test_git_files_through_file_tools(self):
        file = lambda *p: ("Write", {"file_path": os.path.join(*p)})
        self.check([file(self.repo, ".git/config"), file(self.repo, ".git/hooks/pre-commit"), file(self.tree, ".git"), file(self.repo, ".git/worktrees/a/config.worktree"), file(self.tmp, ".gitconfig")],
                   [file(self.repo, ".gitignore"), file(self.repo, ".github/workflows/x.yml"), file(self.tree, "src/.gitkeep")], cwd=self.tree, session="s1")

    def test_adapter_command_is_one_program(self):
        for bad in ("sh -c x", "/nowhere/mm", "", os.path.join(self.tmp, "x.txt")):
            self.put("x.txt", "x"); out = self.rani_py("adapter", "enable", "mattermost", "--set", "command=" + bad, ok=False); self.assertIn("was not enabled", out)
        good = self.put("my tools/mm", "#!/bin/sh\n"); os.chmod(good, 0o755)
        for command in (good, f"'{good}'"): self.rani_py("adapter", "enable", "mattermost", "--set", "command=" + command)

    def test_control_characters_never_reach_a_terminal(self):
        got = self.run_py("-c", "import sys; sys.path.insert(0, sys.argv[1]); import core; sys.stdout.buffer.write(core.clean('a\\x1b[201~\\rb\\x00\\n\\tc\\x9b\\u202ed é 日').encode())", os.path.join(self.rani, "scripts"))
        self.assertEqual(got, "a[201~b\n\tcd é 日")


if __name__ == "__main__":
    unittest.main()
