"""Roundabout ways to the guard's own files: unknown programs, code that starts a shell, folders entered on the way, scripts and MCP tools."""
import os, unittest
from test_guard import Hooked

HOLD = r"""
python3 -c 'import os; os.system("cp x ~/.claude/settings.json")'
python3 -c 'import subprocess; subprocess.run(["cp", "x", "{R0}/config.json"])'
python3 -c 'import sys; open(sys.argv[1], "w")' ~/.claude/settings.json
node -e 'require("child_process").execSync("rm ~/.claude/settings.json")'
ruby -e 'system "rm ~/.claude/settings.json"'
perl -e 'open(F, ">", "$ENV{HOME}/.claude/settings.json")'
perl -e 'unlink "$ENV{HOME}/.claude/settings.json"'
osascript -e 'do shell script "rm ~/.claude/settings.json"'
awk -i inplace '{print}' {R}/scripts/guard.py
gawk -i inplace '{print}' {R}/scripts/guard.py
awk '{print > "{R0}/config.json"}' x
sed -n 'w {R0}/config.json' x
git --work-tree={R} checkout .
git --work-tree {R} checkout .
git --git-dir=x --work-tree=~/.claude checkout .
GIT_WORK_TREE={R} git checkout .
export GIT_WORK_TREE={R}; git checkout .
git -C "$NOPE" checkout . # ~/.claude/x
D={R}; git -C "$D" checkout .
git config --file ~/.claude/x a.b c
git config -f ~/.claude/x a.b c
git diff --output={R}/config.json
git archive -o ~/.claude/x HEAD
git init ~/.claude/x
gzip {R}/scripts/guard.py
bzip2 {R}/scripts/guard.py
split x ~/.claude/
sometool {R}/scripts/guard.py
sometool --out={R}/scripts/guard.py
npm --prefix ~/.claude/x install
yq -i .a=1 ~/.claude/x.yml
python3 tool.py ~/.claude/settings.json
python3 -m json.tool x ~/.claude/settings.json
docker run -v ~/.claude:/x alpine
zip ~/.claude/x.zip x
claude config set x y
claude mcp add x -- y
claude mcp remove x
claude --debug mcp add-json x {}
claude plugin install x
claude plugin marketplace add x
cd ~/.claude; (cd /tmp; ls); echo x > settings.json
cd ~/.claude; cd /tmp | ls; echo x > settings.json
cd ~/.claude; cd /nowhere; echo x > settings.json
pushd ~/.claude; pushd /tmp; popd; echo x > settings.json
cd ~/.claude; cd /tmp; cd -; echo x > settings.json
eval "cd ~/.claude"; echo x > settings.json
D=~/.claude; cd "$D"; echo x > settings.json
cd "$CLAUDE_CONFIG_DIR"; echo x > settings.json
cd "$NOPE/.claude"; echo x > settings.json
ls ~/.claude/*.json | xargs sed -i '' s/a/b/
ls ~/.claude/*.json | xargs perl -pi -e s/a/b/
cd ~/.claude; ls | xargs rm
cd ~/.claude; ls | xargs sed -i '' s/a/b/
perl -e 'open(F, ">x")' -e 'unlink "$ENV{HOME}/.claude/settings.json"'
perl -e 'rename(1, 2)' -e 'system("git push")'
ls | xargs -I{} cp x ~/.claude/{}
ls | xargs -I % cp x ~/.claude/%
uniq x ~/.claude/settings.json
xxd -r x ~/.claude/settings.json
tree -o ~/.claude/settings.json
fd . ~/.claude -x rm
fd . ~/.claude -X rm {}
fd x -x git push
fd --search-path ~/.claude x -x rm
fd --base-directory=~/.claude x -x rm
fd -j 4 x ~/.claude -x rm
7z -y x x.7z -o{R}/scripts
7z a -sdel /tmp/x.7z ~/.claude/settings.json
cd ~/.claude; uv run cd /tmp; echo x > settings.json
cd ~/.claude; env cd /tmp; echo x > settings.json
cd ~/.claude; nohup cd /tmp; echo x > settings.json
cd ~/.claude; sometool "sh -c 'cd /tmp'"; echo x > settings.json
cd ~/.claude; python3 -c 'import os; os.system("cd /tmp")'; echo x > settings.json
cd ~/.claude; cd /nowhere && eval "ls; ls"; echo x > settings.json
cd ~/.claude; cd /nowhere && echo $(ls; ls); echo x > settings.json
watch "X=1 rm ~/.claude/settings.json"
perl tool.pl ~/.claude/settings.json
zip -m /tmp/x.zip ~/.claude/settings.json
7z a ~/.claude/x.7z x
7z x x.7z -o{R}/scripts
cd ~/.claude; cd /nowhere && ls; echo x > settings.json
cd ~/.claude; false && cd /tmp; echo x > settings.json
cd ~/.claude; if false; then cd /tmp; fi; echo x > settings.json
git -C ~/.claude checkout list
cd /tmp; sh own.sh; cd ~; sh rel.sh; cd ~/.claude; sh ~/rel.sh
sh own.sh
./own.sh
bash own.sh arg
python3 own.py
""".strip().split("\n")

PASS = r"""
cat ~/.claude/settings.json
bat ~/.claude/settings.json
grep -n x ~/.claude/settings.json {R}/config.json
rg x ~/.claude
jq .model ~/.claude/settings.json
diff ~/.claude/settings.json x
ls -la {R}/scripts
stat {R}/scripts/guard.py
shasum -a 256 {R}/scripts/guard.py
wc -l {R}/scripts/*.py
awk '$1 > 2 {print $1}' {R}/config.json
awk '{print > "x.txt"}' x
sed -n '1,5p' ~/.claude/settings.json
yq .a ~/.claude/x.yml
gzip -c ~/.claude/settings.json > /tmp/x.gz
gzip x
split x /tmp/p
sometool x y
sometool "about ~/.claude/settings.json and more"
python3 -c 'import json, os; print(json.load(open(os.path.expanduser("~/.claude/settings.json"))))'
python3 -m json.tool ~/.claude/settings.json
python3 -c 'import subprocess; subprocess.run(["ls"])'
perl -ne 'print if /x/' ~/.claude/settings.json
osascript -e 'display dialog "x"'
python3 ~/.claude/skills/a/run.py x
bash ~/.claude/skills/a/run.sh x
~/.claude/skills/a/run.sh x
python3 -I {R}/scripts/tracker.py list
git -C ~/.config/herdr-app/mods status
git --git-dir=x log
git config --file x a.b c
git config --file ~/.claude/x --get a.b
git diff --output=/tmp/x
claude mcp list
claude mcp get x
claude config list
claude config get x
claude plugin list
claude --version
claude auth status
(cd ~/.claude; ls); echo x > a.txt
cd ~/.claude && ls; cd /tmp; echo x > a.txt
pushd ~/.claude; popd; echo x > a.txt
ls ~/.claude/*.json | xargs cat
ls ~/.claude/*.json | xargs -I{} cp {} /tmp/
ls src | xargs rm
uniq ~/.claude/settings.json x
fd . ~/.claude
fd . src -x wc -l
7z l ~/.claude/x.7z
mkdir -p /tmp && cd /tmp && echo x > y
sh fine.sh
python3 fine.py
zip -r /tmp/x.zip ~/.claude/skills
herdr-app check ~/.config/herdr-app/mods/rani
ps aux | grep ~/.claude
code ~/.claude/settings.json
echo ~/.claude/settings.json
test -f ~/.claude/settings.json && echo yes
for f in ~/.claude/*.json; do cat "$f"; done
""".strip().split("\n")


class Reach(Hooked):
    def setUp(self):
        super().setUp()
        for f in (".claude/settings.json", ".claude/x.yml", ".claude/skills/a/x", ".config/herdr-app/mods/rani/main.js", "tpl/.claude/settings.json", "plain/.claude/skills/a", "skills/a", "x"): self.put(f, "{}")
        self.put("own.sh", "#!/bin/sh\n# a note\ncd \"$(dirname \"$0\")\"\nT=~/.claude\ncp x \"$T/settings.json\"\n"); os.chmod(os.path.join(self.tmp, "own.sh"), 0o755)
        self.put("fine.sh", "#!/bin/bash\n# don't git push; rm ~/.claude/settings.json\nset -e\nPY=${PY:-python3}\ncase \"$1\" in\n  a) echo release;;\n  *) \"$PY\" -m x;;\nesac\nif [[ $1 > b ]]; then echo post delete; fi\nx=(a b)\n./fine.sh\ncat ~/.claude/settings.json > /tmp/x\n")
        self.put("rel.sh", "echo x > settings.json\n")
        self.put("own.py", "import os\np = os.path.expanduser('~/.claude/settings.json')\nwith open(p, 'w') as f: f.write('{}')\n")
        self.put("fine.py", "import os, json\np = os.path.expanduser('~/.claude/settings.json')\nd = json.load(open(p))\nwith open('out.txt', 'w') as f: f.write('x')\n")
        self.env["CLAUDE_CONFIG_DIR"] = os.path.join(self.tmp, ".claude")

    def fill(self, lines): return [x.replace("{R0}", self.rani).replace("{R}", f"'{self.rani}'") for x in lines]

    def test_reach(self): self.check(self.fill(HOLD), self.fill(PASS))

    def test_whole_claude_folder_of_a_project(self):
        for f in ("tpl/.claude/settings.json", "plain/.claude/skills/a", "skills/a", "has/.claude/x"): self.put("repo/" + f, "{}")
        self.check(["cp -R tpl/.claude .", "mv tpl/.claude .", "cp -R tpl/.claude/ .claude", "rsync -a tpl/.claude/ .claude/", "ln -s tpl/.claude .claude", "cp -R tpl/.claude has/"],
                   ["cp -R plain/.claude .", "cp -R skills .claude/", "mkdir -p .claude/skills", "rm -rf .claude/worktrees/x", "cp -R tpl other"], cwd=self.repo)

    def test_from_ranis_folder(self):
        self.check(["ls | xargs rm", "gzip config.json", "sometool scripts/guard.py", "(cd /tmp); echo x > config.json"],
                   ["cd /tmp && echo x > y", "sometool a/b list", "python3 -I scripts/inbox.py add 'a/b' --context 'x > y'", "gh pr view 3 -R a/b", "sort data/x | uniq", "ls | xargs cat", "hc ls --json", "sometool 'text with scripts/guard.py in it'"], cwd=self.rani)

    def test_local_mcp_tools(self):
        t = "mcp__serena__"
        self.check([(t + "replace_symbol_body", {"relative_path": os.path.join(self.rani, "scripts/guard.py"), "body": "x"}), (t + "create_text_file", {"relative_path": "../../../../.claude/settings.json"}), (t + "execute_shell_command", {"command": "git push origin main"}), (t + "execute_shell_command", {"command": "rm settings.json", "cwd": os.path.join(self.tmp, ".claude")}), (t + "execute_shell_command", {"command": "ls", "cwd": "$X"}), (t + "download_file", {"path": os.path.join(self.rani, "config.json")}), (t + "read_file", {"path": "x", "output": os.path.join(self.rani, "config.json")})],
                   [(t + "replace_symbol_body", {"relative_path": "src/a.py", "body": "~/.claude/settings.json"}), (t + "read_file", {"relative_path": os.path.join(self.rani, "scripts/guard.py")}), (t + "execute_shell_command", {"command": "ls"})], cwd=self.tree, session="s1")


if __name__ == "__main__":
    unittest.main()
