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


class Tools(Hooked):
    def fill(self, lines): return [x.replace("{R}", f"'{self.rani}'") for x in lines]
    def test_tools(self): self.check(self.fill(HOLD), self.fill(PASS))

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
