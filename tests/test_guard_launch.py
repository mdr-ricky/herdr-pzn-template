"""Outbound commands started by another program, a script, a package script or code; and database migrations."""
import json, os, unittest
from test_guard import Hooked

HOLD = r"""
xcrun git push
xcrun --sdk macosx git push
arch -arm64 git push origin main
arch -arch arm64 gh pr merge 3
script -q /dev/null git push
script -qc "git push" /dev/null
unbuffer git push
flock /tmp/l git push
sometool git push origin main
sometool --flag x gh pr merge 3
sometool 'git push origin main'
sometool -- ssh me@host.example ls
concurrently "npm test" "git push"
watch 'git push'
watch -n 5 "A=1 git push"
python3 -c 'import requests; requests.post("https://a.example", headers={"Referer": "http://localhost/"})'
python3 -c 'import requests; requests.post(u, headers={"Referer": "http://localhost/"})'
python3 -c 'import requests; requests.post("http://localhost:1@a.example/x")'
python3 -c 'import requests; requests.request("POST", "https://a.example")'
python3 -c 'import requests; requests.post(data="http://localhost/", url="https://a.example")'
python3 -c 'import requests; requests.post("http://localhost/", url="https://a.example")'
python3 -c 'import requests; requests.post(url="http://localhost/", **k, url="https://a.example")'
python3 -c 'import requests; u = "http://localhost/"; u = "https://a.example"; requests.post(u)'
python3 -c 'import requests; requests.post("http://localhost/" if x else "https://a.example")'
python3 -c 'import requests; requests.post(url=u)'
node -e 'axios({method: "POST", url: "http://localhost/", url: "https://a.example"})'
python3 reassigned.py
alembic -c x.ini upgrade head
python3 -c 'import requests; requests.post("https://a.example", json={"url": "http://localhost/"})'
python3 -c 'import requests; requests.post(u, json={"url": "http://localhost/"})'
python3 nested.py
node -e 'axios({method: "POST", url: "https://a.example", data: {url: "http://localhost/"}})'
RAILS_ENV=production RACK_ENV=test rails db:migrate
RAILS_ENV=test rails db:migrate RAILS_ENV=production
RAILS_ENV=test rails db:migrate -e production
watch git 'push origin main'
npx prisma --schema x migrate deploy
APP_ENV=test npx prisma migrate deploy
NODE_ENV=test rails db:migrate
python3 manage.py --settings x migrate
parallel 'git push' ::: x
tmux new-session -d 'git push origin main'
uv run git push
poetry run twine upload dist/x
bundle exec cap production deploy
docker exec web git push
docker run --rm node:20 npm publish
sh curl.sh
./curl.sh
sh cloud.sh
sh copy.sh
npm run send
npm run chain
npm run hooked
python3 http.py
python3 sub.py
node fetch.js
node child.js
python3 -c 'import requests; requests.post("https://a.example", data="x")'
python3 -c 'import requests; requests.post(u, data="x")'
python3 -c 'import urllib.request as r; r.urlopen("https://a.example", data=b"x")'
python3 -c 'import subprocess; subprocess.run(["aws", "s3", "rm", "s3://b/x"])'
python3 -c 'import os; os.system("scp a me@host.example:/x")'
python3 -c 'import smtplib; smtplib.SMTP("a.example")'
node -e 'fetch("https://a.example", {method: "POST", body: "x"})'
node -e 'require("child_process").spawnSync("kubectl", ["delete", "pod", "x"])'
ruby -e 'system("ssh me@host.example ls")'
npx prisma migrate deploy
npx prisma db push
rails db:migrate
bin/rails db:migrate
bundle exec rake db:migrate
rake db:rollback
python3 manage.py migrate
alembic upgrade head
npx knex migrate:latest
npx sequelize-cli db:migrate
npx drizzle-kit push
php artisan migrate --force
flyway migrate
""".strip().split("\n")

PASS = r"""
xcrun simctl list
xcrun --find git
arch
arch -arm64 brew list
script -q /dev/null ls
brew install gh kubectl helm
apt-get install -y curl git
pip install awscli
sometool git status
sometool --message "git push later"
sometool -m "gh pr merge 3"
notify-send "deploy finished"
unbuffer npm test
concurrently "npm test" "npm run lint"
tmux new-session -d 'npm run dev'
uv run pytest
poetry run pytest
bundle exec rspec
docker exec web ls
docker run --rm node:20 npm test
docker build -t ssh .
sh local.sh
npm run dev
npm run all
python3 get.py
python3 local.py
python3 vars.py
node server.js
python3 -c 'import requests; print(requests.get("https://a.example").text)'
python3 -c 'import requests; requests.post("http://localhost:3000/a", json={})'
python3 -c 'import requests; requests.request("POST", "http://localhost:3000")'
python3 -c 'import requests; requests.post(url="http://localhost:3000", data="https://a.example")'
python3 -c 'import requests; u = "http://localhost/"; requests.post(u)'
python3 -c 'import requests; requests.post("http://localhost/?next=https", url="http://127.0.0.1/")'
python3 -c 'import subprocess; subprocess.run(["git", "log"])'
python3 -c 'd = {}; d.update(post=1); print("requests.post")'
node -e 'fetch("https://a.example").then(r => r.text()).then(console.log)'
npx prisma migrate dev
npx prisma migrate status
npx prisma generate
rails db:migrate:status
RAILS_ENV=test rails db:migrate
python3 manage.py makemigrations
python3 manage.py showmigrations
alembic history
alembic -c x.ini history
rails db:migrate --help
node -e 'axios({method: "POST", url: "http://localhost:1/x", data: {url: "https://a.example"}})'
MIX_ENV=test mix ecto.migrate
watch "ls -la"
watch -n 1 git status
flyway info
man git push
which git gh aws
""".strip().split("\n")

FILES = {
    "curl.sh": "#!/bin/sh\ncurl -s -X POST https://a.example -d @x\n",
    "cloud.sh": "set -e\nfor r in a b; do\n  aws s3 rm s3://b/$r\ndone\n",
    "copy.sh": "# copies\nscp x me@host.example:/x\n",
    "local.sh": "#!/bin/bash\n# curl -X POST https://a.example\nset -euo pipefail\nDIR=\"$(cd \"$(dirname \"${BASH_SOURCE[0]}\")\" && pwd)\"\nlog() { echo \"[ssh me@host] $1\"; }\nif ! command -v aws >/dev/null; then echo 'install aws'; fi\ncurl -s https://a.example -o x\ncurl -X POST http://localhost:3000 -d x\n\"$DIR/tool\" --release \"$@\"\ncat <<EOT\nssh me@host.example\nEOT\n",
    "http.py": "import requests\nrequests.post('https://a.example/x', data=open('x'))\n",
    "sub.py": "import subprocess\nsubprocess.run(['ssh', 'me@host.example', 'ls'])\n",
    "get.py": "import requests\nprint(requests.get('https://a.example').text)\n",
    "local.py": "import requests\nrequests.post('http://127.0.0.1:8000/x')\n",
    "nested.py": "import requests\nrequests.post('https://a.example', json={'url': 'http://localhost/'})\n",
    "reassigned.py": "import requests\nURL = 'http://localhost/'\nif prod: URL = 'https://a.example'\nrequests.post(URL)\n",
    "vars.py": "import requests\nURL = 'x'\nrequests.post(URL)\n",
    "fetch.js": "await fetch('https://a.example/x', {\n  method: 'POST',\n  body: 'x' });\n",
    "child.js": "const { execSync } = require('child_process');\nexecSync(`gh pr merge 3`);\n",
    "server.js": "app.post('/x', (q, r) => r.send('ok'));\nfetch('https://a.example').then(x => x);\napp.delete('/y', f);\n",
    "package.json": json.dumps({"scripts": {"send": "curl -d @x https://a.example", "chain": "npm run lint && npm run send", "lint": "eslint .", "prehooked": "git push", "hooked": "tsc", "dev": "NODE_ENV=x node server.js", "all": "npm run lint && npm run all"}}),
}


class Launch(Hooked):
    def test_launch(self):
        for f, text in FILES.items(): os.chmod(self.put(f, text), 0o755)
        self.check(HOLD, PASS)


if __name__ == "__main__":
    unittest.main()
