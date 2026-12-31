# Guide for agents: installing the Rani template

You are installing this template on your user's computer. Work through the steps in order. Speak the user's language.

## Limits
- Don't ask for, read, show, or store tokens, passwords, cookies, or the contents of `.env`. The user does the logins (`gh auth login`, `glab auth login`, `mattermost login`).
- Don't use `sudo`. Don't answer the "Trust this folder?" dialog for the user.
- Installing missing apps (Herdr, Claude Code, and so on) needs the user's approval, and only from their official source.
- Don't change files other than the ones `install.py` handles.

## 1. Check the requirements
```bash
python3 install.py --check
```
Anything marked `MISSING` has to be fixed first. Herdr: the desktop app, from https://github.com/herdrdev/herdr-app or https://herdr.dev/download/ (`herdrdev/herdr` is another program). If `hc` or the `mods` folder doesn't exist yet, ask the user to open the Herdr app once and let it finish setting up.

## 2. Ask the user (once, all together)
1. The folder that holds their repos (`--repo-root`, can be more than one).
2. GitHub, GitLab, both, or neither? (`--github`, `--gitlab-host <host>`). Check `gh auth status` / `glab auth status`; if they aren't logged in, ask the user to log in.
3. Record Claude's cost and limits on the board? (`--statusline`). Explain: this changes `statusLine` in `~/.claude/settings.json`; the old status line still shows, and there is a backup.
4. Do they use Mattermost or Slack? If not, skip step 5.
5. Do they want notifications even when the Herdr window is closed? If not, skip step 6.

Don't ask about the worker limit or the laptop mode: both are picked from RAM. At the end, say which mode was picked and how to change it (`--laptop orang-have` for "Well-Off", or `programmer-gaji-umr` for "Minimum-Wage Programmer").

## 3. Install
Show what will change first, then install with the same options without `--dry-run`:
```bash
python3 install.py --repo-root ~/code --github --dry-run
```
Rani's default folder is `~/rani` (`--rani-home` for another one). Existing files that differ are backed up to `~/.config/herdr-app/backups/`.

## 4. Activate and check
```bash
herdr-app check ~/.config/herdr-app/mods/rani
herdr-app do layout.switch '{"name":"rani"}'
herdr-app status
python3 -I ~/rani/scripts/forge.py refresh
python3 -I ~/rani/scripts/start.py
```
Sessions that were already open keep the old guard hook, so ask the user to restart those of Rani and the workers after an update. Then run `python3 install.py --doctor` and take care of anything marked `FIX`.

`errors` in `status` must be empty. If the font hasn't changed: `herdr-app do app.restart`. Skip `forge.py` if neither GitHub nor GitLab is used. `herdr-app` or `hc` not on PATH? Try `~/.local/bin/`.

Then ask the user to open the **rani** tab and answer the trust dialog themselves.

## 5. Adapters (optional)
**Mattermost.** Needs the [mattermost-agent](https://github.com/egagofur/Mattermost-Agent) CLI installed, and the user must have run `mattermost login`.
```bash
python3 -I ~/rani/scripts/adapter.py check mattermost
python3 -I ~/rani/scripts/adapter.py enable mattermost --set url=https://chat.example.com
python3 -I ~/rani/scripts/adapter.py refresh mattermost
```
To remove it: `adapter.py disable mattermost`.

**Slack.** Follow `~/rani/adapters/slack/GUIDE.md`. The user creates the Slack app and stores its token, in their own terminal. Don't ask for the token and don't run `token_command`. After that:
```bash
python3 -I ~/rani/scripts/adapter.py check slack
python3 -I ~/rani/scripts/adapter.py enable slack
```

## 6. Notifications (optional, macOS)
```bash
python3 -I ~/rani/scripts/notify.py test
python3 -I ~/rani/scripts/notify.py enable
python3 -I ~/rani/scripts/notify.py status
```
Before enabling, ask whether the `test` notification really appeared on screen. If not, ask the user to allow Script Editor in System Settings > Notifications.

## 7. Profiles (optional)
Only if the user wants to keep, for example, personal work and a job apart. Ask for the space name, GitHub login, Claude email, and git name and email of each profile. Then:
```bash
python3 -I ~/rani/scripts/profile.py add work --name Work --first-name Personal --space <name> --github <login> --claude-email <email> --git-name "<name>" --git-email <email>
python3 -I ~/rani/scripts/profile.py check
```
- The user does every login that `check` asks for, in their own terminal. Never use `gh auth switch`: it changes the account for every terminal.
- To give the first profile its own accounts too: `profile.py set <id> --claude-dir own ...`. Finish its running workers first: a restarted Rani in another Claude folder can't reach them with SendMessage. Offer `profile.py memory <id>` afterwards.
- Offer to rename the space, whose default name `kerja` is Indonesian for "work": `profile.py set <id> --space "<name>"`.
- Repo folders can come later: `profile.py folder add <path> --profile <id>`.

## 8. Wrap up
Report what was installed, what was skipped, and what failed. Give a first example for the rani tab: `start a worker for project <repo name>`. If the user wants to see the screens first, offer `python3 -I ~/rani/scripts/demo.py on`, and `off` to remove the samples.

## Update and remove
- Update: `git pull --ff-only`, then `python3 install.py`. Config and data stay. Also run it after Herdr is updated.
- Remove: `python3 install.py --uninstall`. Rani's folder with the config and data stays; delete it only if the user asks.

## Changing this repo
- Tests: `python3 -m unittest discover -s tests`. Mod: `herdr-app check herdr/mods/rani` (needs `local.js`, which the installer writes, so check the installed copy).
- Don't commit `config.json`, `profiles.json`, `data/`, `gh/`, or personal addresses and names. Use made-up examples such as `acme.example`.
- The guard asks before an agent changes Rani's folders, `~/.claude*`, Herdr's folder or LaunchAgents, or runs `install.py` for real (`--dry-run`, `--check` and `--doctor` are free). Places are in `rani/scripts/places.py`; every guard change needs a test for what must be held and for what must still pass.
- New adapter: see the Adapters section in the README.
