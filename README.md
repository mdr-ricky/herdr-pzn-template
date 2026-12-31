# Herdr PZN Template

An English fork of [egagofur/herdr-pzn-template](https://github.com/egagofur/herdr-pzn-template), which is in Indonesian. All credit for the template goes to its author.

![Template mockup: Explorer, chat with Rani, and the Board, with sample data](docs/mockup.png)

*The mockup shows the original Indonesian screens. In this fork the same screens are in English.*

One coordinator agent named **Rani** and many workers, on one [Herdr](https://github.com/herdrdev/herdr) screen. Inspired by a Programmer Zaman Now video, [Programmer Wajib Punya AI Agent Harness](https://www.youtube.com/watch?v=4SwP4-2CL54) (in Indonesian). This is a community project, not an official PZN or Herdr one.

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

You need [Herdr](https://github.com/herdrdev/herdr), [Claude Code](https://claude.com/claude-code), Git, and Python 3.9+. `gh` and `glab` are optional.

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

The PR screen shows CI, conflict, and review status from GitHub and GitLab. The NEEDS FIX filter holds your PRs with failed CI, a conflict, or requested changes. The ASK RANI TO FIX IT button sends Rani a message with the names of the failed checks; it pushes nothing. A "?" means the status is not known yet, not that it passed.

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

## Settings

`~/rani/config.json`:

| Key | Meaning |
|---|---|
| `laptop` | [Laptop mode](#laptop-modes): `auto`, `programmer-gaji-umr`, or `orang-have` |
| `max_workers` | Worker limit. Empty (`null`) = follow the laptop mode |
| `agent`, `agents` | Default worker agent, and each agent's command |
| `repo_roots` | Folders where Rani looks for repos |
| `github`, `gitlab_hosts` | Where PRs and issues come from |
| `boss`, `coordinator`, `space` | Your name, so Rani and the workers can use it (`Partner` = not given), the coordinator's name (change it with `name.py`), the space's name |
| `local_mcp` | MCP servers that only work on this computer, so the guard doesn't hold them |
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

**Mattermost** adds mentions and DMs you haven't answered, and closes the item once you answer. It needs the [mattermost-agent](https://github.com/egagofur/Mattermost-Agent) CLI, already logged in.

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
- Messages, issues, and PRs you forward to Rani are also sent to your AI model provider. Check your company's rules.
- All board data is stored locally in `~/rani/data/`.

### Outbound action guard

The goal: agents work on their own, and you are only asked about things that reach other people. This guard doesn't hold local commands such as tests, builds, commits, or stopping a dev server. A Claude command the guard can't read is held only if it contains an outbound word such as `push`, `deploy`, or `curl`; the rest is left to Claude Code's own permissions. In auto mode, those rarely ask.

The "Trust this folder?" dialog comes from Claude Code, once per repo, and worker worktrees follow their parent repo. This template deliberately doesn't answer it for you, because the contents of a trusted repo can run commands on your computer.

Before Rani or a worker runs a shell command or an MCP tool, a hook (`~/rani/scripts/guard.py`) checks it. Actions that reach beyond your computer bring up a confirmation in their tab, even when Claude Code is in auto mode:

- push, PR/MR, merge, comment, issue, release, and other changes through `git`, `gh`, or `glab`
- publishing packages, pushing images, deploys, `ssh`, and sending files to another computer
- sending messages, and requests that carry data to a server other than localhost
- MCP tools that aren't read tools, except servers in `local_mcp`

There are two exceptions for workers: a normal push to their own branch from their own worktree, and uploading evidence images from that worktree to their own GitLab project. Others only see such an image once an MR or comment links to it, which is still asked about, but the guard doesn't check what the image shows. Force pushes, branch deletion, and pushes to other branches are still held. If the hook fails to run, the action is refused.

**Its limits.** This is a fence for agents that make mistakes, not a sandbox. It doesn't catch programs that hide what they do (such as a script that calls an API by itself), clicks in a browser, other agents started from inside a session, or Claude sessions you open yourself outside the template. Database migrations aren't held either; Rani is only told to ask. For important branches, keep branch protection on in GitHub or GitLab.

## Update or remove

```bash
git pull --ff-only && python3 install.py
```

```bash
python3 install.py --uninstall
```

`--uninstall` restores the default layout and the old status line, and turns notifications off. The config and data in `~/rani` are left alone.

## License

[MIT](LICENSE). Fonts, icons, and parts of Herdr have their own licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
