# Herdr PZN Template

An English fork of [egagofur/herdr-pzn-template](https://github.com/egagofur/herdr-pzn-template), which is in Indonesian. All credit for the template goes to its author.

![Template mockup: Explorer, chat with Rani, and the Board, with sample data](docs/mockup.png)

*The mockup shows the original Indonesian screens. In this fork the same screens are in English.*

One coordinator agent named **Rani** and many workers, on one [Herdr](https://github.com/herdrdev/herdr-app) screen. Inspired by a Programmer Zaman Now video, [Programmer Wajib Punya AI Agent Harness](https://www.youtube.com/watch?v=4SwP4-2CL54) (in Indonesian). This is a community project, not an official PZN or Herdr one.

You and Rani work as partners: you talk to Rani, and Rani picks the repo, starts workers, watches them, and asks when it needs your decision.

## Install with an agent

Paste this into Claude Code or another agent that can use a terminal:

```text
Install the Herdr template from https://github.com/mdr-ricky/herdr-pzn-template.
Clone it to ~/herdr-pzn-template, read AGENTS.md inside, and follow its steps.
Ask me about the options listed there first, and show me the --dry-run result before installing.
Don't ask for tokens or passwords; if a login is needed, I'll do it.
```

## Install by hand

You need [Herdr](https://github.com/herdrdev/herdr-app), [Claude Code](https://claude.com/claude-code), Git, and Python 3.9+. `gh` and `glab` are optional.

```bash
git clone https://github.com/mdr-ricky/herdr-pzn-template ~/herdr-pzn-template
cd ~/herdr-pzn-template
python3 install.py --check
python3 install.py --repo-root ~/code --github
herdr-app do layout.switch '{"name":"rani"}'
python3 -I ~/rani/scripts/start.py
```

Open the **rani** tab, answer the trust dialog, then type something like `start a worker for the online-store project`.

No work yet? Fill the Inbox and Kanban with samples first, then remove them again:

```bash
python3 -I ~/rani/scripts/demo.py on
```

```bash
python3 -I ~/rani/scripts/demo.py off
```

## If something is wrong

```bash
python3 install.py --doctor
```

This checks the programs, installed files, config, guard, logins, and Herdr, then suggests a fix for each problem. It changes nothing.

## What you get

| Screen | Purpose |
|---|---|
| Explorer | Every space and tab, with each agent's status |
| Board / Worker | Daily summary, what needs an answer, one worker's details |
| Inbox | Questions and notes. Pick an answer and it goes to Rani |
| PRs, Issues | From GitHub and GitLab, read-only |
| Kanban | Queued, in progress, needs answer, done, plus session history |
| Summary | Cost, items, permission prompts, and inbox per day |

The PR screen shows CI, conflict, and review status from GitHub and GitLab. The NEEDS FIX filter holds your PRs with failed CI, a conflict, or requested changes. The ASK RANI TO FIX IT button sends Rani a message with the problem; Rani looks up the names of the failed checks. It pushes nothing. A "?" means the status is not known yet, not that it passed.

Each worker is its own agent session in its own git worktree (`<repo>/.claude/worktrees/<item>`, branch `feature/<item>`).

Finished worktrees can be cleaned up one at a time: `python3 -I ~/rani/scripts/cleanup.py list` shows sizes and reasons, `cleanup.py remove <item>` removes one. Rani offers this after a PR is merged and always asks first. Removal is refused if the session is still running, or if there are uncommitted changes, unpushed commits, stashes, or files such as `.env`. The local branch only goes too when it is proven to be merged.

## Worker agents

Rani is always Claude Code. Workers are Claude Code by default too, but can be another agent per task: `start a droid worker for online-store`, or change `agent` in the config.

| `--agent` | Reports to Rani | Outbound actions | Cost and context on the board |
|---|---|---|---|
| `claude` | Directly | Confirmation in the worker's tab | Yes, with `--statusline` |
| `droid` (Factory) | Through the tracker | Refused; Rani runs them after you agree | Not available |
| `agy` (Antigravity CLI) | Through the tracker | The agent's own permissions: it asks for almost every command, and always for `git push`, `gh`, and the like | Not available |

Set a worker's model per agent in the config, or per task with `worker.py start --model <id>`. For example, to have every Droid worker use DeepSeek Flash:

```json
"agents": { "droid": { "model": "deepseek-v4.1-flash-1017" } }
```

`droid exec --help` lists Droid's models. Empty means that agent's own default model.

You can add other agents under `agents` in the config, for example `"codex": {"argv": ["codex"]}`. Available placeholders: `{tab}`, `{session}`, `{settings}`, `{worktree}`, `{item}`, `{model}`. Added agents have no guard from this template; only their own permission prompts apply.

Droid shows a trust dialog in the worker's tab for every new worktree; answer it so the task can start.

Using another agent means that project's code is also sent to its provider.

## Laptop modes

What eats RAM is usually not the agent but the MCP servers every session starts. On one 8 GB Mac with about 10 MCP servers, one Claude Code session took about 880 MB; without MCP, about 90 MB. So there are two modes, picked automatically from your RAM:

| Mode | For RAM | Workers | MCP servers | Checks PRs, issues, messages |
|---|---|---|---|---|
| **Minimum-Wage Programmer** (`programmer-gaji-umr`) | under 16 GB | 3 | Off | every 15 minutes |
| **Well-Off** (`orang-have`) | 16 GB and up | 5 (10 from 30 GB) | On | every 5 minutes |

Change it with the LAPTOP MODE buttons on the Board, or:

```bash
python3 -I ~/rani/scripts/laptop.py set programmer-gaji-umr
```

The other choices are `orang-have` and `auto`. The IDs are the original Indonesian ones, so existing configs keep working. A mode applies to sessions opened afterwards. MCP is only turned off for Rani and the Claude workers of this template, not for Claude Code sessions you open yourself. If a task needs MCP, such as Figma, ask Rani to start its worker with MCP (`worker.py start --mcp`).

## Rename Rani

Click **RENAME** on the Board (Worker tab), or:

```bash
python3 -I ~/rani/scripts/name.py set "Siti"
```

The tab, the running session, buttons, and messages follow the new name; the conversation stays. Stop running workers first, because they know the old name. The `rani` folder and the `rani.*` commands don't change.

## Profiles

Optional. Keep two kinds of work apart, for example Personal and Work: each profile has its own Herdr space, Rani, Inbox, Kanban, PRs and issues, repo folders, GitHub account, git identity and Claude account. Both can run at the same time. With one profile nothing changes.

```bash
cd ~/rani
python3 -I scripts/profile.py add work --name Work --first-name Personal --space acme.example \
  --github octo-work --claude-email you@acme.example --git-name "Your Name" --git-email you@acme.example
python3 -I scripts/profile.py check           # what is ready and what is missing, per profile
python3 -I scripts/profile.py folder add ~/code/acme --profile work
python3 -I scripts/profile.py switch work
```

| Command | What it does |
|---|---|
| `list`, `check [id]` | Show the profiles; check logins, git identity, folders, and space |
| `add <id>`, `remove <id>` | `add` makes a folder next to the first one (`~/rani-work`). `remove` keeps the data and config |
| `set [id] ...` | Change the name, space (also renamed in Herdr), or accounts |
| `folder add\|remove <path>` | Repo folders. A profile without any works too |
| `switch <id>` | Show its space and start its Rani if needed. Workers in the other profile keep running |
| `memory <id>` | Copy Rani's memory from `~/.claude` to the profile's own Claude folder. Never overwrites |

The Board shows the profile of the space on screen, with buttons to switch and a count of what waits in the others. The palette has **Switch profile**. Notifications name the profile and are turned on per profile. The worker limit and laptop mode count for all profiles together.

**GitHub.** Each profile names its login in its own gh folder (`GH_CONFIG_DIR`); the token stays in the system's keyring, and `gh auth switch` is never used. If a login is missing, gh quietly uses another account, so Rani asks GitHub who it is before and after every fetch, before starting a worker, and before every `gh` command an agent runs. On a mismatch you get an error, not the other account's data. Two accounts on the same GitLab host are not supported.

**Claude.** A new profile gets its own Claude folder, `~/.claude-accounts/<id>`. Log in there once: `CLAUDE_CONFIG_DIR=~/.claude-accounts/work claude auth login`. A `/login` elsewhere then can't change it, and nothing starts under the wrong account. To give the first profile its own folder too: `profile.py set personal --claude-dir own --claude-email you@example.com`.

| Shared with `~/.claude` (links) | Not shared |
|---|---|
| settings, global `CLAUDE.md`, skills, agents, commands, plugins, output styles, themes, key bindings | login, history and transcripts, memory, folder trust, and MCP servers added with `--scope user` |

**Git.** Agents commit with the profile's name and email, even if the repo has its own. SSH keys are still chosen by the host in the remote's URL. If a repo looks like it belongs to another profile, `worker.py start` stops and says why.

**After a `/login` in a running session** Claude Code can continue it as a copy, with a new id and no name. The guard then no longer knows the worker and asks before its pushes. Run `worker.py relink <item>` (always asks you) or, for Rani, `name.py restore`.

If you use the `profiles` mod for Herdr, Rani's space is put in the profile with the same id there (`work` for a profile added as `work`). `check` also tells you when the `claude-accounts` mod would use another account in that space.

## Settings

`~/rani/config.json`, one per profile:

| Key | Meaning |
|---|---|
| `laptop` | [Laptop mode](#laptop-modes): `auto`, `programmer-gaji-umr`, or `orang-have` |
| `max_workers` | Worker limit. Empty (`null`) = follow the laptop mode |
| `agent`, `agents` | Default worker agent, and each agent's command |
| `repo_roots` | Folders where Rani looks for repos |
| `github`, `gitlab_hosts` | Where PRs and issues come from |
| `account` | The accounts this profile must use; change them with `profile.py set` |
| `boss`, `coordinator`, `space` | Your name, so Rani and the workers can use it (`Partner` = not given), the coordinator's name (change it with `name.py`), the space's name |
| `local_mcp` | MCP servers that only work on this computer, so the guard doesn't hold them. Browser servers such as `playwright` don't belong here: they can click and send on any website |
| `notify` | Notifications; turn them on with `notify.py` |
| `adapters` | Managed with `adapter.py` |

Rani's style and rules are in `~/rani/CLAUDE.md`.

## Adapters

Outside messages reach the Inbox through adapters. They are all off by default.

```bash
python3 -I ~/rani/scripts/adapter.py list
python3 -I ~/rani/scripts/adapter.py enable mattermost --set url=https://chat.example.com
python3 -I ~/rani/scripts/adapter.py disable mattermost
```

**Mattermost** adds mentions and DMs you haven't answered, and closes the item once you answer. Its `command` is one program without arguments. It needs the [mattermost-agent](https://github.com/egagofur/Mattermost-Agent) CLI, already logged in.

**Slack** adds mentions and DMs you haven't answered, and closes the item once you answer in that thread or DM. It needs your own internal Slack app with read scopes; its token is stored in Keychain or secret-tool, not in the config. [GUIDE.md](rani/adapters/slack/GUIDE.md) shows how. Not tested with a real workspace yet.

PRs, issues, and adapters are fetched automatically only while the Herdr window is visible, to save RAM, unless [notifications](#notifications) are on. When you open it again, overdue data is fetched within about a minute.

To make a new adapter, add a folder `rani/adapters/<name>/` with

- `adapter.json`: `title`, `description`, `defaults` (must include `enabled` and `minutes`)
- `adapter.py`: `check(cfg, core)` and `fetch(cfg, state, waiting, core)`. `fetch` returns a list of `{key, title, from, source, ask, url, at, answered}`. Optional `validate(cfg)`: raise `ValueError` to refuse settings before they are saved
- `GUIDE.md`: how Rani replies through that app

## Notifications

Optional and off by default. They tell you about new adapter messages, workers that need a decision or permission, and PRs waiting for your review, even when the Herdr window is closed.

```bash
python3 -I ~/rani/scripts/notify.py test
python3 -I ~/rani/scripts/notify.py enable --minutes 5 --quiet-hours 22:00-07:00
python3 -I ~/rani/scripts/notify.py status
python3 -I ~/rani/scripts/notify.py disable
```

- One event, one notification. Message contents and PR titles are not shown.
- On macOS this is a LaunchAgent that runs briefly and exits. If notifications don't appear, allow Script Editor in System Settings > Notifications.
- Run `enable` again after changing `minutes` or moving `gh`, `glab`, or an adapter's CLI.
- Linux: the background service isn't supported yet. Set `notify.enabled` = true in `config.json`, then run `notify.py run` regularly from your own cron job or systemd timer.

## Safety

- No tokens in the repo, config, or data. Logins stay with `gh`, `glab`, and each adapter's CLI.
- The installer needs no sudo, downloads nothing, and backs up files it overwrites. `--dry-run` shows everything first.
- The board only reads from GitHub, GitLab, Mattermost, and Slack. The Slack token is read through `token_command` on every run and is not stored.
- Outbound actions by Rani and the workers are held by the [guard](#outbound-action-guard).
- The board sends Rani only your own words, the item's id, and the command that shows it. Titles, requests, options, names and check names written by others stay out of the chat, so they can't pose as you; Rani reads them as a command's output, marked as data. When you pick an option, only its number is sent.
- Messages, issues, and PRs you forward to Rani are also sent to your AI model provider. Check your company's rules.
- All board data is stored locally in `~/rani/data/`. Rani's folders are readable only by you.
- Pictures in issues, PRs and messages are shown as links, so opening an item loads nothing from other sites.

### Outbound action guard

The goal: agents work on their own, and you are only asked about things that reach other people. This guard doesn't hold local commands such as tests, builds, commits, or stopping a dev server. A Claude command the guard can't read is held only if it contains an outbound word such as `push`, `deploy`, or `curl`; the rest is left to Claude Code's own permissions. In auto mode, those rarely ask.

The "Trust this folder?" dialog comes from Claude Code, once per repo, and worker worktrees follow their parent repo. This template deliberately doesn't answer it for you, because the contents of a trusted repo can run commands on your computer.

Before Rani or a worker runs a shell command or an MCP tool, a hook (`~/rani/scripts/guard.py`) checks it. Actions that reach beyond your computer bring up a confirmation in their tab, even when Claude Code is in auto mode:

- push, PR/MR, merge, comment, issue, release, and other changes through `git`, `gh`, or `glab`
- publishing packages, pushing images, deploys, `ssh`, and sending files to another computer
- sending messages, and requests that carry data to a server other than localhost, also in code that is run
- database migrations (`prisma migrate deploy`, `rails db:migrate`, `manage.py migrate` and so on), except with `RAILS_ENV=test` or the like; `prisma migrate dev` is free
- any of these started by another program (`xcrun`, `uv run`, `docker exec`, `tmux`), a shell script or a package script
- MCP tools that aren't read tools, except servers in `local_mcp`
- changes to what decides the rules: Rani's folders, `~/.claude*`, a project's `.claude/settings.json`, Herdr's folder (`~/.config/herdr-app`) and LaunchAgents, whether through a file tool (Edit, Write, NotebookEdit), a local MCP tool, a shell command or a script; `claude config set`, `claude mcp add` and the like; and running this template's `install.py`
- typing into other terminals or starting programs there (`hc send`, `hc keys`, `herdr-app do tab.new` with a command), starting another agent from a session (`claude -p`, `codex exec`), a worker of another agent than Claude (`worker.py start --agent`), and choosing the program an adapter runs (`adapter.py enable --set command=...`)
- messages to Rani in your name (`inbox.py send`, `forge.py send`, `tracker.py send`, `inbox.py capture`); only the board needs those
- changes to where git pushes: remotes, `.git/config`, hooks, a whole `.git` folder put in place, `~/.gitconfig`, and what git remembers of the server (`refs/remotes`)
- giving a session a worker's identity (`worker.py relink`), changing profiles, and starting a worker on a repo that seems to belong to another profile

A program the guard doesn't know is asked about when it is given a path there, because it might change it. Reading with common tools (`cat`, `grep`, `jq`, `diff`, `ls` and so on) is never held, and neither is writing Claude's memory (`projects/*/memory`), its plans, Rani's reports (`~/rani/data/reports/`), or files in a worker's own worktree. Rani's scripts change their own data without a question.

When a profile names a GitHub account, the guard also checks the real login before any `gh` command, asks if it is wrong or can't be checked, and names the account in its question.

There are two exceptions for workers: a normal push to their own branch from their own worktree (unless `origin` points elsewhere than when the worker started, or the push changes `.github/workflows` or that can't be checked), and uploading evidence images from that worktree to their own GitLab project. Others only see such an image once an MR or comment links to it, which is still asked about, but the guard doesn't check what the image shows, only that the file is one whole picture. Force pushes, branch deletion, and pushes to other branches are still held. If the hook fails to run, the action is refused.

**Its limits.** This is a fence for agents that make mistakes, not a sandbox. It doesn't catch programs that hide what they do (a script is read before it runs, but not what it imports, nor an address it builds itself), clicks in a browser, what another agent does once you allowed it to start, a workflow file written by a program in the same command as the commit and the push, or Claude sessions you open yourself outside the template. The GitHub check happens just before the command runs or before you approve it, so a login that disappears after that moment is not noticed, and `gh` inside a script is only checked for changes, not for its account. For important branches, keep branch protection on in GitHub or GitLab.

## Update or remove

```bash
git pull --ff-only && python3 install.py
```

```bash
python3 install.py --uninstall
```

One run updates or removes the scripts in every profile's folder. `--doctor` reports a folder with another version.

`--uninstall` restores the default layout and the old status line, and turns notifications off. If you changed the status line after installing, it is left alone and you get a warning when it still points to Rani's script. Each change to Claude's `settings.json` keeps its own backup next to it (`settings.json.bak-rani-<time>`). The config and data in `~/rani` and the other profiles' folders are left alone, and so are the Claude folders.

To go back to a version without profiles, first remove the extra ones (`profile.py remove <id>`, which keeps their data and config), then check out the old version and run its `install.py`. The first profile goes on as before, but an old version ignores its account settings and uses `~/.claude` and gh's active account. After an update, `profile.py add` with the same id picks the data up again.

## License

[MIT](LICENSE). Fonts, icons, and parts of Herdr have their own licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
