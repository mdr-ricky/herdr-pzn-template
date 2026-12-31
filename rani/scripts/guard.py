"""PreToolUse hook: hold actions that reach beyond this computer until the user approves them.

It reads shell commands, the files that tools and commands change, and MCP tool names. This is a fence for agents that make mistakes, not a sandbox for programs that hide on purpose.
What it can't be sure about is held too. A worker may push normally to its own branch.
"""
import contextlib, json, os, re, shlex, signal, subprocess, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import launch, places

# Words that make a command worth a question when the guard can't read it.
OUTWARD = re.compile(r"(?i)(?<![a-z])(?:push|publish|deploy|release|merge|send|send-email|upload|post|put|patch|delete|mutation|comment|approve|gh|glab|curl|wget|ssh|scp|sftp|rsync|rclone|mail|mattermost|slack|kubectl|terraform|aws|gcloud)(?![a-z])")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
CODE = {"python", "node", "ruby", "perl", "php", "deno", "bun", "osascript"}
# Programs that run the rest of their arguments, with the options that take a value.
WRAP = {"sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-R", "-T", "-U", "-r", "-t", "--user", "--group", "--host", "--prompt", "--chdir", "--chroot", "--role", "--type", "--command-timeout"}, "env": set(), "command": set(), "builtin": set(), "exec": {"-a"}, "nohup": set(), "time": {"-o", "-f"},
        "nice": {"-n"}, "ionice": {"-c", "-n"}, "caffeinate": {"-t", "-w"}, "timeout": {"-s", "-k", "--signal", "--kill-after"}, "gtimeout": {"-s", "-k"}, "stdbuf": {"-i", "-o", "-e"},
        "xargs": {"-I", "-n", "-P", "-L", "-d", "-a", "-E", "-s", "-J", "-R"}, "setsid": set(), "doas": {"-u"}, "rtk": set(), "watch": {"-n"},
        "npx": {"-p", "--package"}, "bunx": set(), "pnpx": set(), "dlx": set(), "mise": set(), "direnv": set(), "dotenv": {"-e"}, "op": set(),
        "xcrun": {"--sdk", "-sdk", "--toolchain", "-toolchain"}, "arch": {"-arch", "-e", "-d"}, "unbuffer": set(), "chronic": set()}
WORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "done", "fi", "esac"}
OWN = {("cleanup.py", "remove"): "deletes a worker's worktree", ("worker.py", "relink"): "gives a session a worker's identity and its right to push",
       ("profile.py", "add"): "adds a profile", ("profile.py", "set"): "changes a profile's accounts or space", ("profile.py", "remove"): "removes a profile", ("profile.py", "folder"): "changes a profile's repo folders", ("profile.py", "memory"): "copies memory between Claude folders"}
DANGER = re.compile(r"""\bworker(?:\.py)?\b[^\n;|&]{0,60}?\brelink\b|\bprofile\.py\b[^\n;|&]{0,60}?\b(?:add|set|remove|folder|memory)\b|\bgit\b[^\n;|&]{0,60}?\b(?:push|send-email)\b|\b(?:gh|glab)\b[^\n;|&]{0,60}?\b(?:create|merge|comment|note|close|reopen|edit|update|delete|approve|review|upload|retry)\b
    |\b(?:gh|glab)\s+api\b[^\n;|&]*?(?:\s-X|--method|\s-[fF]\b|field|--input|\bmutation\b)|application\s+"?(?:Messages|Mail)\b
    |\b(?:npm|pnpm|yarn|bun|cargo)\b[^\n;|&]{0,30}?\bpublish\b|\b(?:docker|podman)\b[^\n;|&]{0,30}?\bpush\b|\bmattermost\b[^\n;|&]{0,40}?\b(?:send|reply|edit|react)\b
    |\bhc\s+(?:-\S+\s+)*(?:send|keys|put|connect)\b|\bherdr-app\s+do\s+(?:terminal\.(?:send_key|paste)|(?:space\.new|tab\.new|pane\.split|terminal\.open)\b[^\n;|&]*?(?:argv|task|machine|[$`]))
    |\b(?:inbox|forge|tracker)\.py\s+(?:-\S+\s+)*send\b|\binbox\.py\s+(?:-\S+\s+)*capture\b""", re.X)
READ = {"view", "list", "ls", "status", "diff", "checks", "watch", "download", "clone", "checkout", "search", "get", "trace", "lint", "show", "verify", "help", "log", "logs", "config", "field-list", "item-list", "develop-list"}
FORGE_OK = {"gh": {"search", "browse", "status", "help", "version", "completion", "licenses", "ruleset", "event"},
            "glab": {"search", "help", "version", "completion", "check-update", "whatsnew", "changelog"}}
SCRIPT = re.compile(r"(?:^|[-_:./])(?:deploy|publish|release|ship|upload|rollout)(?:$|[-_:./])", re.I)
CLOUD_READ = re.compile(r"^(?:get|list|ls|describe|show|view|logs?|head|wait|help|version|config|configure|whoami|info|status|search|tail|top|explain|api-resources|cluster-info|diff|plan|validate|fmt|init|output|graph|providers|template|lint|repo|history|dev|link|inspect|login|logout|auth|account|start|stop|gen|build|test|emulators)(?:$|[-:])")
CLOUD = {"kubectl", "oc", "helm", "terraform", "tofu", "pulumi", "aws", "gcloud", "az", "vercel", "netlify", "wrangler", "firebase", "fly", "flyctl", "railway", "heroku", "eas", "serverless", "sls", "cdk", "supabase", "surge", "doctl", "ansible-playbook", "cap", "kamal"}
LOCAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*://)?(?:[^/@]*@)?(?:localhost|127\.\d+\.\d+\.\d+|0\.0\.0\.0|\[::1\]|[\w.-]+\.(?:localhost|test))(?:[:/?#]|$)", re.I)
MCP_READ = {"get", "list", "read", "search", "find", "fetch", "view", "query", "describe", "whoami", "status", "check", "show", "lookup", "inspect", "resolve", "unread", "count", "download", "export", "preview", "screenshot", "help", "guide"}


FILE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit", "Create", "ApplyPatch"}  # the last two are Droid's
LIMIT = 20  # seconds. The hook may take 30, and one that takes longer lets the call through; so stop well before that and ask.


class Ask(Exception): """This command reaches someone else, or can't be judged."""


def late(*_): raise Ask("the guard's check took too long")


def skip(option, valued):
    """How many words an option takes. In a cluster like -nu the first letter that wants a value takes the rest of the word, or else the next one."""
    if option in valued: return 2
    if re.match(r"-[A-Za-z0-9]{2}", option):
        for i, c in enumerate(option[1:], 1):
            if "-" + c in valued: return 2 if i == len(option) - 1 else 1
    return 1


# Settings that send gh, git or glab to another account or place. Looked for in the whole command with its quotes taken out,
# so it makes no difference how they are set (prefix, export, unset, env -u), in which order, or how deep.
GH_VAR = re.compile(r"(?:GH|GITHUB)_[A-Z_]*(?:TOKEN|CONFIG_DIR|HOST)")
PUSH_VAR = re.compile(r"(?i)(?:GH|GITHUB|GITLAB|GLAB)_[A-Z]\w*|GIT_(?!(?:PAGER|EDITOR|TERMINAL_PROMPT|OPTIONAL_LOCKS)\b)[A-Z]\w*|\b(?:HOME|XDG_CONFIG_HOME)=|\b(?:unset|-u)\s*(?:HOME|XDG_CONFIG_HOME)\b"
                      r"|(?<![\w$])(?<!\$\{)(?-i:HOME|XDG_CONFIG_HOME)\b|-[A-Za-z0]*u(?:HOME|XDG_CONFIG_HOME)\b")  # any mention of HOME that isn't just reading $HOME
UPLOAD_VAR = re.compile(r"(?i)\b(?:GITLAB|GLAB|GIT)_\w+\+?=")  # an image upload allows none of these, not even the harmless ones


def joined(text): return text.replace("\\\n", "")


def risky(text): return DANGER.search(text) or DANGER.search(joined(text))


def env_words(rest):
    """What `env` runs, as (words, whether it starts from an empty environment, folder it changes to). An option it doesn't know is asked about."""
    bare, folder = False, None
    while rest and rest[0].startswith("-"):
        x, rest = rest[0], rest[1:]
        if x == "--": break
        if x in ("-", "--ignore-environment"): bare = True; continue
        name, eq, value = x.partition("=")
        m = re.fullmatch(r"-([0iv]*)(?:([uCPSa])(.*))?", x, re.S)
        if m:
            bare |= "i" in m[1]
            if not m[2]: continue
            option, value, eq = m[2], m[3], m[3]
        elif name in ("--unset", "--chdir", "--argv0", "--split-string"): option = {"--unset": "u", "--chdir": "C", "--argv0": "a", "--split-string": "S"}[name]
        elif name in ("--null", "--debug", "--help", "--version", "--block-signal", "--default-signal", "--ignore-signal", "--list-signal-handling"): continue
        else: raise Ask(f"env has an option the guard doesn't know ({name})")
        if not eq: value, rest = "".join(rest[:1]), rest[1:]
        if option == "C":
            if not value or re.search(r"[$`*?]", value): raise Ask("env changes to a folder the guard can't read")
            folder = os.path.join(folder or "", os.path.expanduser(value))
        if option == "S":
            if re.search(r"[\\$#]", value): raise Ask("env splits a text the guard can't read")
            rest = shlex.split(value) + rest
    if rest and rest[0].startswith("-"): raise Ask("env runs something the guard can't read")
    return rest, bare, folder


# These send a message that Rani reads as the user's own words. Only the board uses them.
AS_USER = {"inbox.py": {"send", "capture"}, "forge.py": {"send"}, "tracker.py": {"send"}}
AGENTS = {"claude", "droid", "agy", "codex", "gemini", "opencode", "aider", "cursor-agent", "amp", "pi", "goose", "qwen", "crush"}
AGENT_ADMIN = {"mcp", "config", "plugin", "plugins", "auth", "login", "logout", "install", "update", "upgrade", "doctor", "models", "setup-token", "migrate-installer", "help", "status"}  # claude's own ones are judged in Guard.claude


PACKAGES = {"claude-code": "claude", "gemini-cli": "gemini", "opencode-ai": "opencode", "qwen-code": "qwen"}  # what npx and the like call them


def starts_agent(name, args):
    """Whether this starts another agent, not just its help, version or settings."""
    if name not in AGENTS or wants_help(args) or args == ["--version"] or name != "aider" and (args in (["-v"], ["-V"]) or set(args[:1]) & AGENT_ADMIN): return False
    return name != "goose" or args[:1] in (["run"], ["session"])  # goose is also a tool for databases


COPIES = {*AS_USER, "core.py", "name.py", "worker.py"}  # Rani's scripts that send messages


def filled_in(words, known):
    """The words with the variables set earlier in the command filled in, split as the shell does when they aren't quoted."""
    out = []
    for x in words:
        m = re.fullmatch(r"\$(?:\{(\w+)\}|(\w+))", x)
        if m and (m[1] or m[2]) in known: out += known[m[1] or m[2]].split()
        else: out.append(re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: known.get(m[1] or m[2], m[0]), x))
    return out


def own_action(words):
    """Rani's scripts that need an ok, wherever they are in the command: after python options, `-m`, `uv run`, ..."""
    for i, x in enumerate(words):
        name = os.path.basename(x).lower()
        m = re.fullmatch(r"-[a-z]*m(.+)", x, re.I)
        if m or i and re.fullmatch(r"-[a-z]*m", words[i - 1], re.I): name = (m[1] if m else name).lower().split(".")[-1] + ".py"
        rest = words[i + 1:]
        verbs = {y for z in options(rest)[:1] for y in places.braces(z)}
        if (name in AS_USER or name in {f for f, _ in OWN} and "scripts/" in x) and any(re.search(r"[$`]", y) for y in verbs): raise Ask(f"what {name} does here is only known when it runs")
        if re.search(r"[$`].*\.py$", name) and verbs & {"send", "capture"}: raise Ask("may speak to the coordinator in your name")
        if name in AS_USER and verbs & AS_USER[name] and not wants_help(rest): raise Ask("speaks to the coordinator in your name")
        if name == "adapter.py" and options(rest)[:1] == ["enable"] and any(re.match(r"(?:--s\w*=)?\s*(?:(?:token_)?command\s*=|.*[$`])", y) for y in rest[1:]): raise Ask("chooses a program that an adapter runs on every refresh")
        if name == "worker.py" and rest[:1] == ["start"]:
            for i, y in enumerate(rest):
                flag, eq, value = y.partition("=")
                if len(flag) > 2 and "--agent".startswith(flag) and (value if eq else "".join(rest[i + 1:i + 2])) != "claude": raise Ask("starts a worker of another agent, which sends the project's code to its provider")
        if name not in {f for f, _ in OWN} or wants_help(rest): continue
        for y in rest:
            if (name, y) in OWN: raise Ask(OWN[name, y])
        if name == "worker.py" and any(y.startswith("--o") for y in rest): raise Ask("starts a worker on a repo of another profile or identity")


def git_try(folder, *args):
    """What git says, or None when it failed or took too long."""
    try: r = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired, ValueError): return None
    return r.stdout.strip() if r.returncode == 0 else None


def git_out(folder, *args): return git_try(folder, *args) or ""


WORKFLOWS = ":(top,icase).github/workflows"
FLOW_PATH = re.compile(r"/\.github(?:/workflows(?:/.*)?)?$", re.S)
FETCH_VALUED = {"--depth", "--deepen", "--shallow-since", "--shallow-exclude", "--refmap", "-o", "--server-option", "-j", "--jobs", "--upload-pack", "--negotiation-tip", "--filter", "-X", "--strategy-option", "-s", "--strategy"}
# Words after these are no commits. The same letter differs per subcommand: `cherry-pick -x` takes no word.
STRATEGY = {"-X", "--strategy-option", "--strategy"}
MOVE_VALUED = {"merge": {"-m", "--message", "-F", "--file", "-s", "--into-name", "--cleanup", *STRATEGY}, "rebase": {"-s", "-x", "--exec", *STRATEGY}, "cherry-pick": {"-m", "--mainline", "--cleanup", *STRATEGY},
               "checkout": {"-b", "-B", "--orphan"}, "switch": {"-c", "-C", "--orphan"}}


def own_branch(refspec):
    """Whether a fetch writes a branch of the server under its own name, or doesn't write to refs/remotes/origin at all. A pull request's ref is not a branch: anyone can fill it."""
    source, _, to = re.sub(r"^(?:--refmap=)?\+?", "", refspec).partition(":")
    to = re.sub(r"^(?:refs/)?remotes/", "", to); source = source.removeprefix("refs/heads/")
    if not re.match(r"origin(?:/|$)|[^/]*\*", to): return True
    return to == "origin/" + source and not re.match(r"(?:refs|heads|remotes|tags|pull|merge-requests|changes)/", source)


UNPACKS = {"tar", "bsdtar", "unzip", "patch", "rsync", "ditto"}  # these can put many files in a folder
STAGES = {"add", "stage", "commit", "rm", "mv"}
MOVES = {"merge", "rebase", "reset", "checkout", "switch", "branch", "pull"}  # these can bring in commits that already exist
REWRITES = {"am", "apply", "revert", "read-tree", "update-index", "commit-tree", "fast-import", "filter-branch", "replace", "update-ref"}


def as_shell(text):
    """The command as the shell reads it: lines ending in a backslash joined (not in single quotes, comments or a quoted heredoc), comments and
    heredoc bodies taken out, and other line ends as `;`. Returns (text, bodies, whether every quote and bracket is closed)."""
    out, bodies, waiting, open_, i = [], [], [], [], 0
    while i < len(text):
        c, top, start = text[i], open_[-1] if open_ else "", i
        if c == "\\":
            if text[i + 1:i + 2] != "\n": out.append(text[i:i + 2])
            i += 2; continue
        i += 1
        if c == "`":
            if "`" in open_: del open_[open_.index("`"):]
            else: open_.append("`")
        elif text.startswith("$((", start): open_.append("(("); i += 2
        elif text.startswith("$(", start): open_.append("("); i += 1
        elif c == '"': open_.pop() if top == '"' else open_.append('"')
        elif top == '"': pass
        elif c == "'":
            m = re.compile(r"(?:[^'\\]|\\.)*'" if out and out[-1] == "$" else r"[^']*'", re.S).match(text, i)
            if not m: open_.append("'")
            i = m.end() if m else len(text)
        elif text.startswith("((", start): open_.append("(("); i += 1
        elif c == "(": open_.append("(")
        elif top == "((" and text.startswith("))", start): open_.pop(); i += 1
        elif c == ")" and top == "(": open_.pop()
        elif c == "#" and (not out or out[-1][-1] in " \t;|&()`"):
            while i < len(text) and text[i] != "\n" and not (text[i] == "`" and "`" in open_): i += 1
            continue
        elif text.startswith("<<<", start): i += 2
        elif text.startswith("<<", start) and "((" not in open_:
            m = re.compile(r"<<(-?)[ \t]*((?:'[^']*'|\"[^\"]*\"|\\.|[^\s;|&<>()'\"\\])+)", re.S).match(text, start)
            if m: waiting.append((m[1], re.sub(r"""["'\\]""", "", joined(m[2])), re.search(r"""["'\\]""", joined(m[2])))); i = m.end()
        elif c == "\n":
            out.append(" ; ")
            for dash, end, quoted in waiting:
                body = []
                while i < len(text):
                    line = ""
                    while True:  # one line, with the ones a backslash joins to it
                        stop = text.find("\n", i); stop = len(text) if stop < 0 else stop
                        line += text[i:stop]; i = stop + 1
                        if quoted or i >= len(text) or not re.search(r"(?<!\\)(?:\\\\)*\\$", line): break
                        line = line[:-1]
                    if (line.lstrip("\t") if dash else line) == end: break
                    body.append(line)
                bodies.append("\n".join(body))
            waiting = []; continue
        out.append(text[start:i])
    return "".join(out), bodies, not open_


def heredocs(text):
    """Take heredoc bodies out of the command line. Returns (text, bodies)."""
    out, bodies, lines, i = [], [], text.split("\n"), 0
    while i < len(lines):
        out.append(lines[i])
        ends = [(m[1], m[3]) for m in re.finditer(r"(?<!<)<<(-?)\s*(['\"\\]?)([A-Za-z_][\w.-]*)", lines[i])]
        i += 1
        for dash, end in ends:
            body = []
            while i < len(lines) and (lines[i].lstrip("\t") if dash else lines[i]) != end: body.append(lines[i]); i += 1
            i += 1; bodies.append("\n".join(body))
    return "\n".join(out), bodies


def nested(text):
    """Commands inside $( ), backticks and <( ), which run even inside double quotes. Returns them, and the text with `$_` in their place."""
    found, out, last, i, single, double = [], [], 0, 0, False, False
    while i < len(text):
        c = text[i]
        if c == "\\" and not single: i += 2; continue
        if c == "'" and not double: single = not single
        elif c == '"' and not single: double = not double
        elif not single and c == "`":
            end = text.find("`", i + 1)
            if end < 0: raise Ask("unclosed ` in the command")
            found.append(text[i + 1:end]); out += [text[last:i], "$_"]; i = end; last = end + 1
        elif not single and (text.startswith("$(", i) or not double and text[i:i + 2] in ("<(", ">(")):
            depth, j = 1, i + 2
            while j < len(text) and depth: depth += {"(": 1, ")": -1}.get(text[j], 0); j += 1
            inner = text[i + 2:j if depth else j - 1]
            found.append(inner); out += [text[last:i], "$_mktemp" if re.fullmatch(r"\s*mktemp(?:\s+-[dqu]+)*\s*", inner) else "$_"]; i = j - 1; last = j
        i += 1
    return found, "".join(out) + text[last:]


OPERATOR = re.compile(r"&>>|&>|>>|>\||>&|<<<|<<-?|<>|<&|<|>|;;&?|;&|\|\||\|&|&&|[;|&()]")
MARK = {c: chr(0xE000 + i) for i, c in enumerate(";|&()<>")}
UNMARK = {ord(v): k for k, v in MARK.items()}


def quoted(text):
    """The text with operators that are quoted or escaped replaced by stand-ins, so `grep '>' x` isn't taken for writing to x."""
    out, quote, i = [], "", 0
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'":
            out.append(c + MARK.get(text[i + 1:i + 2], text[i + 1:i + 2])); i += 2; continue
        if c in "'\"" and quote in ("", c): quote = "" if quote else c
        out.append(MARK.get(c, c) if quote else c); i += 1
    return "".join(out)


def split(text):
    """Simple commands as (words, piped_into, files it writes to, the subshells it is in, the operator after it)."""
    lex = shlex.shlex(quoted(text), posix=True, punctuation_chars=";|&()<>")
    lex.whitespace_split, lex.commenters = True, ""
    out, cur, files, piped, skip, inside, count = [], [], [], False, "", (), 0
    def end(op=""):
        nonlocal cur, files, inside, count
        if cur or files: out.append((cur, piped, files, inside, op))
        cur, files = [], []
        if op == "(": count += 1; inside += (count,)
        elif op == ")": inside = inside[:-1]
    for raw in lex:
        w = raw.translate(UNMARK)
        if skip:
            if raw == w and set(w) <= set(";|&()<>") and w: skip = ""  # nothing after the redirect
            else:
                if skip not in ("<", "<<", "<<-", "<<<", "<&", "quoted") and not re.fullmatch(r"\d+-?|-", w) and cur[:1] != ["[["]: files.append(w)
                skip = ""; continue
        if not w or not set(w) <= set(";|&()<>"): cur.append(w); continue
        for op in OPERATOR.findall(w):
            if set(op) & set("<>"):
                if cur and cur[-1].isdigit(): cur.pop()
                skip = op if raw == w else "quoted"
            else:
                end(op); piped = op in ("|", "|&"); skip = ""
    end()
    return out


def options(args, valued=()):
    """Words that are not options."""
    out, skip = [], False
    for x in args:
        if skip: skip = False
        elif x.startswith("-") and x != "-": skip = x in valued
        else: out.append(x)
    return out


def wants_help(args, *names):
    """Whether a program only shows its help. A help flag right after another option may be that option's value, and after `--` it is only text."""
    args = args[:args.index("--")] if "--" in args else args
    return not any(x.startswith("--help=") for x in args) and any(x in (names or ("-h", "--help")) and (not i or not args[i - 1].startswith("-") or "=" in args[i - 1] or args[i - 1] in ("-h", "--help")) for i, x in enumerate(args))


def parse(args, short, long, plain=("--include", "--paginate", "--silent", "--slurp", "--verbose", "--help", "--insecure")):
    """Options as gh, glab and curl read them: (name, value) pairs with clusters like -iXDELETE taken apart, other words, and long options that aren't known.
    `short`: letters that take a value. `long`: long options that take one; without any, long options are left alone."""
    given, words, odd, rest = [], [], [], list(args)
    while rest:
        x = rest.pop(0)
        if x == "--": words += rest; break
        if x.startswith("--"):
            name, eq, value = x.partition("=")
            if name in long: given.append((name, value if eq else "".join(rest[:1]))); rest = rest if eq else rest[1:]
            elif long and name not in plain: odd.append(name)
        elif x.startswith("-") and x != "-":
            for i, c in enumerate(x[1:], 2):
                if c not in short: given.append(("-" + c, None)); continue
                value = x[i:]
                if not value and rest: value = rest.pop(0)
                given.append(("-" + c, value.removeprefix("=") if long else value)); break
        else: words.append(x)
    return given, words, odd


API_VALUED = {"--header", "--method", "--jq", "--template", "--field", "--raw-field", "--input", "--form", "--preview", "--cache", "--hostname", "--output", "--repo"}
CURL_SHORT = "AbcCdDeEFhHKmoPQrtTuUwxXyYz"
# Options that may stand before a cloud program's command, and take a value.
CLOUD_VALUED = {"-n", "--namespace", "--context", "--profile", "--region", "--project", "-p", "--cwd", "--scope", "--kubeconfig", "--cluster", "--user", "--server", "-s", "--kube-context", "--app", "-a", "--remote", "-r", "--stage", "--config", "-c", "--log-level", "--output", "-o", "--query",
                "--endpoint-url", "--color", "--ca-bundle", "--cli-read-timeout", "--cli-connect-timeout", "--cli-binary-format", "--account", "--configuration", "--format", "--verbosity", "--impersonate-service-account", "--billing-project", "--subscription", "--workdir", "--stack", "--request-timeout"}
CLOUD_PLAIN = {"--debug", "--verbose", "-v", "-q", "--quiet", "--json", "--no-color", "--no-cli-pager", "--no-paginate", "--no-verify-ssl", "--no-sign-request", "--only-show-errors", "--insecure-skip-tls-verify", "--non-interactive", "--cli-auto-prompt", "--no-cli-auto-prompt"}
BIG_READ = re.compile(r"(?:get|list|ls|describe|show|view|log|logs|head|wait|help|version|whoami|info|status|search|tail|top|explain|diff|validate|history|inspect|login|logout)(?:$|-)|(?:start|stop)-query$|start-live-tail$")
GROUPS = re.compile(r"(?:alpha|beta|preview|compute|run|container|config|configure|auth|iam|sql|app|artifacts|logging|storage|dns|ai|ai-platform|kms|network|network-.*|org-policy|resource-manager|composer|dataproc|bigtable|spanner|filestore|memcache|redis|scheduler|monitoring|billing|source|deploy|eventarc|pubsub|workspace|.*[^s]s)$")
NOT_GROUPS = {"access", "process", "compress", "ssh-keys-add"}
CHANGE = re.compile(r"(?:push|deploy|apply|publish|reconcile)$")


PUSH_PLAIN = {"-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--progress", "--no-progress", "--porcelain", "--tags", "--follow-tags", "--all", "--mirror", "--prune", "--atomic", "--no-verify", "--verify", "-f", "--force", "--force-with-lease", "--force-if-includes", "-d", "--delete", "--push-option", "--repo", "--thin", "--no-thin"}
CURL_LONG = ["--data", "--data-ascii", "--data-binary", "--data-raw", "--data-urlencode", "--json", "--form", "--form-string", "--upload-file", "--config", "--proxy", "--preproxy", "--socks4", "--socks4a", "--socks5", "--socks5-hostname", "--resolve", "--connect-to", "--request", "--url", "--get"]


def full_curl(x):
    """curl takes the start of a long option for the whole one."""
    name, eq, value = x.partition("=")
    return x if not re.match(r"--\w{2}", x) or name in CURL_LONG else next((o for o in CURL_LONG if o.startswith(name)), name) + eq + value


def commands(args, valued=(), plain=()):
    """The words from the program's command on. After an option the guard doesn't know, the next word may be its value, so what follows counts as well."""
    spots, skip = [], False
    for i, x in enumerate(args):
        if skip: skip = False
        elif x.startswith("-") and x != "-": skip = x in valued
        else: spots.append(i)
    for k, i in enumerate(spots):
        yield [args[j] for j in spots[k:]]
        if not i or not args[i - 1].startswith("-") or "=" in args[i - 1] or args[i - 1] in plain or args[i - 1] == "--": break


def cloud_reads(name, args):
    """Whether a cloud command only reads or works here. Only the command's own words count, never the value of an option or a name given to it."""
    if wants_help(args, "--help", *([] if name == "aws" else ["-h"])) or not options(args) and "--version" in args: return True
    words, rest, started, odd = [], list(args), False, False
    while rest:
        x = rest.pop(0)
        if not x.startswith("-"): words.append(x); continue
        if words and name in ("az", "aws") and len(words) > 1: break  # their commands end at the first option after it
        flag = x.partition("=")[0]
        if flag in CLOUD_VALUED: rest = rest if "=" in x else rest[1:]
        elif len(words) < 2 and "=" not in x and flag not in CLOUD_PLAIN: odd = not words or name in ("aws", "gcloud", "az")
        if odd: return False
    if name == "aws":
        if words[1:2] in (["configure"],): words = words[1:]
        return not args or bool(words[1:] and BIG_READ.match(words[1]))
    if name == "az": return not args or bool(words[1:] and BIG_READ.match(words[-1]))
    if name == "gcloud":
        for i, x in enumerate(words):
            if i and BIG_READ.match(x): return True
            if not GROUPS.match(x) or x in NOT_GROUPS or i and x == "deploy": return False
        return not args
    if not words: return name not in ("vercel", "surge", "cap", "ansible-playbook")
    verb, _, more = words[0].partition(":")
    if not CLOUD_READ.match(words[0]) or name == "eas" and any(x.startswith("--auto-submit") for x in args): return False
    if more and verb != "emulators" and not CLOUD_READ.match(more): return False
    return not (verb in ("config", "auth") and words[1:] and CHANGE.match(words[1]))


# Programs the guard judges by their own rules, or that never run what they are given.
HANDLED = places.READERS | SHELLS | CODE | CLOUD | {"npm", "pnpm", "yarn", "bun", "mattermost", "curl", "wget", "http", "https", "xh", "scp", "rsync", "sftp", "rclone", "ssh", "docker", "podman", "nerdctl", "mail", "sendmail", "mutt", "msmtp", "telegram-send", "slack",
                                                    "cargo", "gem", "twine", "poetry", "uv", "flit", "hatch", "mvn", "gradle", "gradlew", "mvnw", "make", "just", "task", "rake", "composer", "notify-send"} | places.ALL | places.LAST


def picture(d):
    """Whether these bytes are one whole picture, with nothing after it: the first bytes alone could stand before any other text."""
    if d.startswith(b"\x89PNG\r\n\x1a\n"):
        i, kinds = 8, []
        while i + 12 <= len(d):
            size, kind = int.from_bytes(d[i:i + 4], "big"), d[i + 4:i + 8]
            if i + 12 + size > len(d) or zlib.crc32(d[i + 4:i + 8 + size]) != int.from_bytes(d[i + 8 + size:i + 12 + size], "big"): return False
            kinds.append(kind); i += 12 + size
            if kind == b"IEND": break
        return i == len(d) and kinds[:1] == [b"IHDR"] and b"IDAT" in kinds and kinds[-1] == b"IEND"
    if d.startswith(b"\xff\xd8\xff"):
        i = 2
        while i + 4 <= len(d) and d[i] == 0xFF and d[i + 1] != 0xDA: i += 2 + int.from_bytes(d[i + 2:i + 4], "big")
        return d[i:i + 2] == b"\xff\xda" and d.find(b"\xff\xd9", i) == len(d) - 2
    if d.startswith((b"GIF87a", b"GIF89a")): return len(d) > 20 and d.endswith(b"\0;")
    return d[:4] == b"RIFF" and d[8:12] == b"WEBP" and d[12:15] == b"VP8" and int.from_bytes(d[4:8], "little") + 8 == len(d)


class Guard:
    def __init__(self, cwd, worker=None, strict=False):
        self.cwd, self.worker, self.strict, self.depth, self.whole, self.bare, self.known, self.simple, self.vars = cwd, worker, strict, 0, "", False, None, False, {}
        # Where a relative path may lead: more than one folder when a `cd` may have failed, None when it can't be read. `self.cwd` is stricter and decides about pushes.
        self.at, self.stack, self.last, self.left, self.script, self.looked, self.maybe, self.stayed = [cwd], [], [cwd], [cwd], False, set(), False, []
        # What this command did to the repo before (or, in a loop, after) a push: git's subcommands with their words, and whether it changed a workflow file.
        self.did, self.flows = [], False

    def seen(self): return self.whole + "\n" + joined(self.whole)

    def plain(self): return re.sub(r"""["'\\]""", "", self.seen())

    def unsure(self, why):
        """Claude's own permission check still judges what passes here; agents without one stay strict."""
        if self.script: return  # a script that only might do something is not worth a question
        if self.strict or OUTWARD.search(self.seen()): raise Ask(why)

    def own_tree(self): return self.worker["worktree"] if self.worker else None

    def writes(self, words, whole=False):
        """Hold a change to the guard itself, Claude's settings and the like."""
        for x, at in ((x, d) for x in words for d in self.at):
            paths = places.resolve(x, at, self.vars)
            if paths is None and places.mentioned(self.seen()): raise Ask(f"may change Claude's settings or Rani's files ({x})")
            for p in paths or []:
                self.flows |= bool(FLOW_PATH.search(places.fold(os.path.normpath(p))))
                why = places.protected(p, self.own_tree(), whole)
                if why: raise Ask(f"changes {why} ({os.path.basename(p.rstrip('/'))})")

    def paths(self, word): return [p for d in self.at for p in places.resolve(word, d, self.vars) or []]

    def over_flows(self, words):
        """Whether one of these is a folder that holds the worker's .github/workflows."""
        flows = places.fold(os.path.realpath(self.worker["worktree"]) + "/.github/workflows") if self.worker else ""
        return any(places.inside(flows, os.path.realpath(p)) for p in self.paths_of(words)) if flows else False

    def paths_of(self, words): return [p for x in words for p in self.paths(x)]

    def project_settings(self, name, args):
        """A whole .claude folder put in place: it may bring settings that turn hooks off."""
        words = places.operands(args, places.VALUED.get(name, ()))
        if name not in places.LAST | {"mv", "ln"} or len(words) < 2: return
        for to in map(os.path.normpath, self.paths(words[-1])):
            for x in words[:-1]:
                for source in self.paths(x):
                    base = os.path.basename(to).casefold() == ".claude" and (x.endswith(("/", "/.")) or not os.path.isdir(to) or name == "ln")
                    if (base or os.path.isdir(to) and os.path.basename(source).casefold() == ".claude") and any(os.path.exists(os.path.join(source, f)) for f in ("settings.json", "settings.local.json")): raise Ask("changes a project's Claude settings (.claude)")

    def enter(self, name, args, after):
        """Follow cd, pushd and popd."""
        old, words = self.at, [x for x in options(args) if x] if "-" not in args else ["-"]
        if name == "popd": new = self.stack.pop() if self.stack else [None]
        elif words[:1] == ["-"]: new = self.last
        else:
            to = words[0] if words else "~"
            new = list(dict.fromkeys(p for d in old for p in places.resolve(to, d, self.vars) or [None]))
            if name == "pushd": self.stack.append(old)
        # The shell stays where it was when the folder isn't there, or when the `cd` itself may be skipped. In the same `&&` chain neither matters.
        if self.maybe or not all(d and os.path.isdir(d) for d in new): self.stayed += old
        self.at, self.last = new, old

    def shell(self, text, cwd=None):
        if not self.depth:  # Read it twice: line by line, and as the shell does. What either reading holds is held.
            start = self.cwd
            for self.simple in (True, False): self.cwd, self.vars, self.at, self.stack, self.last, self.looked = start, {}, [start], [], [start], set(); self.read(text, cwd)
        else: self.read(text, cwd)

    def read(self, text, cwd):
        self.depth += 1
        if text not in self.whole: self.whole += "\n" + text  # an alias or a script adds its own text
        if self.depth > 8: raise Ask("the command is nested too deeply")
        before, was, stayed, self.cwd, self.stayed = self.cwd, self.at, self.stayed, cwd or self.cwd, []
        if cwd: self.at = [cwd]
        if self.simple: line, bodies = heredocs(text)
        else:
            line, bodies, closed = as_shell(text)
            if not closed: self.unsure("the quoting in this command can't be read")
        lines = (lambda x: x.replace("\\\n", " ").replace("\n", " ; ")) if self.simple else lambda x: x
        parts, plain = nested(line)
        for part in parts: self.shell(part)
        # A heredoc is only text, unless a shell or an interpreter reads it.
        for body in bodies:
            for part in nested(body)[0]: self.shell(part)
        try: commands = split(lines(plain))
        except ValueError:  # an apostrophe in a comment is the usual cause
            try: commands = split(lines(re.sub(r"(?m)(^|\s)#.*$", "", plain)) if self.simple else plain)
            except ValueError: self.unsure("the quoting in this command can't be read"); commands = []
        saved, blocks, prior = [], 0, ""  # `saved`: the folders to go back to when a subshell ends
        for words, piped, files, inside, after in commands:
            while saved and saved[-1][0] != inside[:len(saved[-1][0])]: self.at = saved.pop()[1]
            if inside and (not saved or saved[-1][0] != inside): saved.append((inside, self.at))
            self.writes(files)
            here = self.at
            first = words[0] if words else ""
            blocks = max(0, blocks + (first in ("if", "while", "until", "for", "case", "select")) - (first in ("fi", "done", "esac")))
            self.maybe = blocks > 0 or prior in ("&&", "||")
            self.command(words, piped, bodies, text, after)
            prior = after
            if piped or after in ("|", "|&", "&"): self.at = here  # its own process
            if after != "&&": self.at, self.stayed = list(dict.fromkeys([*self.at, *self.stayed])), []
        while saved: self.at = saved.pop()[1]
        self.left, self.stayed = self.at, stayed
        if self.depth > 1: self.cwd, self.at = before, was
        self.depth -= 1

    def code(self, text):
        if risky(re.sub(r"""["',\[\]()]+""", " ", text)): raise Ask("this code runs an outbound action")
        before, self.script = self.script, True
        try:
            for x in launch.commands(text):
                with self.aside(): self.shell(x) if isinstance(x, str) else self.command(x)
        finally: self.script = before

    @contextlib.contextmanager
    def aside(self):
        """For what another program starts: a `cd` or a variable in there does not reach this shell."""
        keep = {k: getattr(self, k) for k in ("cwd", "at", "last", "stayed", "bare")}
        stack, known = list(self.stack), dict(self.vars)
        try: yield
        finally:
            self.__dict__.update(keep); self.stack, self.vars = stack, known

    def inline(self, text):
        """Code written in the command itself."""
        self.code(text); self.as_user(text); self.code_flows(text)
        if launch.requests(text, LOCAL, False): raise Ask("this code sends data to a server")
        why = next((w for d in self.at for w in [places.code_changes(text, d, self.own_tree())] if w), None)
        if why: raise Ask(f"this code changes {why}")

    def code_flows(self, text):
        """Code that changes files and names the workflows, or runs in their folder."""
        if places.CHANGES.search(text) and (re.search(r"(?i)\.github\b|\bworkflows\b", text) or any(d and FLOW_PATH.search(places.fold(d)) for d in self.at)): self.flows = True

    @staticmethod
    def as_user(text):
        if re.search(r"\bto_coordinator\b", launch.uncommented(text)): raise Ask("speaks to the coordinator in your name")

    def stored(self, text):
        """Code in a script file."""
        self.code(text); self.code_flows(text)
        if launch.requests(text, LOCAL, True): raise Ask("this script sends data to a server")
        why = places.script_changes(text, self.at[0], self.own_tree())
        if why: raise Ask(f"this script changes {why}")

    def command(self, words, piped=False, bodies=(), text="", after=""):
        env, fed, outside = {}, False, False
        if words[:1] == ["for"] and words[2:3] == ["in"]: self.vars[words[1]] = "{" + ",".join(words[3:]) + "}" if len(words) > 4 else "".join(words[3:])
        while words:
            if words[0] in WORDS: words = words[1:]; continue
            m = re.match(r"([A-Za-z_]\w*)\+?=(.*)", words[0], re.S)
            if m:
                env[m[1]] = m[2]; words = words[1:]; continue
            name = os.path.basename(words[0])
            if name not in WRAP: break
            outside |= name not in ("command", "builtin", "exec", "time")
            if name == "xargs": fed = next(iter(places.after(words[1:], "-I", "-J") or [x.partition("=")[2] or "{}" for x in words if x.startswith("--replace")]), None) or "last"
            rest, valued = words[1:], WRAP[name]
            # These drop the session's environment, and with it the profile's GitHub login.
            if name in ("sudo", "doas"): self.bare = True
            if name == "env":
                rest, bare, folder = env_words(rest); self.bare |= bare
                if folder:  # only for this one command
                    was, self.at = self.at, [p for d in self.at for p in places.resolve(folder, d, self.vars) or [None]]
                    before, self.cwd = self.cwd, os.path.realpath(os.path.join(self.cwd or "/", folder)) if self.cwd or os.path.isabs(folder) else None  # chdir follows links before "..", unlike cd
                    try: return self.command([*(f"{k}={v}" for k, v in env.items()), *rest], piped, bodies, text)
                    finally: self.cwd, self.at = before, was
            if name == "command" and rest[:1] and rest[0] in ("-v", "-V"): return
            if name == "mise" or name == "direnv" or name == "op": rest = rest[rest.index("--") + 1:] if "--" in rest else rest[1:]
            while name != "env" and rest and rest[0].startswith("-"):
                if name in ("npx",) and rest[0] in ("-c", "--call") and rest[1:]: self.shell(rest[1]); return
                if name == "exec" and re.match(r"-[acl]*c", rest[0]): self.bare = True
                rest = rest[skip(rest[0], valued):]
            if name in ("timeout", "gtimeout") and rest: rest = rest[1:]
            if name == "rtk" and rest[:1] == ["proxy"]: rest = rest[1:]
            if name == "watch" and rest:
                with self.aside(): return self.shell(" ".join(rest))
            words = rest
        if not words or words[0] in ("export", "declare", "typeset", "local", "readonly"):
            self.vars.update({k: v for k, eq, v in (x.partition("=") for x in words[1:]) if eq} if words else env)
        if not words: return
        own_action(filled_in(words, self.vars))
        if launch.migration(words, {**self.vars, **env}): raise Ask("changes a database's structure")
        if places.installs(words, self.cwd, self.vars): raise Ask("installs or removes Rani's files, the guard included")
        name, args = os.path.basename(words[0]), words[1:]
        if "$" in words[0]: return self.unsure("the program's name is only known when it runs")
        agent = re.sub(r"(?<=.)@.*", "", name); agent = PACKAGES.get(agent, agent)
        if agent in AGENTS: name = agent
        if starts_agent(name, args): raise Ask("starts another agent, outside this session's guard")
        base = re.sub(r"[\d.]+$", "", name)
        files, whole = places.written(name, args, lambda x: any(map(os.path.isdir, self.paths(x))))
        self.writes(files, whole)
        if name in UNPACKS or name == "cp" and any(re.match(r"-[A-Za-z]*[rRa]", x) for x in args): self.flows |= self.over_flows([*files, "."] if name == "patch" else files)
        self.project_settings(name, args)
        inplace = name.lower() in places.ALL or name in ("sed", "gsed", "perl", "ruby") and any(places.IN_PLACE.match(x) for x in args) or name in ("awk", "gawk") and "inplace" in args
        if fed:  # the files come from another command
            if inplace: self.writes(["."])
            if (inplace or files and (name not in places.LAST or any(fed in x for x in places.operands(args)[-1:] + places.after(args, "-t", "--target-directory"))) or name in places.LAST and fed == "last" or name.lower() not in places.KNOWN) and places.mentioned(self.seen()): raise Ask("may change Claude's settings or Rani's files")
        code = base in CODE or base in ("tsx", "ts-node")
        if not code and name not in SHELLS: self.writes(places.given_to(name, args, self.at))
        if name in ("cd", "pushd", "popd") and not outside: self.enter(name, args, after)
        if name in launch.RUNNERS and launch.RUNNERS[name] in args:
            for w in commands(args[args.index(launch.RUNNERS[name]) + 1:], {"--with", "--python", "-p", "--project", "--directory", "--env-file", "--extra", "--group", "-n", "--name"}):
                with self.aside(): self.command(w)
        elif name in ("fd", "fdfind"):
            for i, x in enumerate(args):
                m = re.match(r"(?:-[a-zA-Z0-9]*?[xX]|--exec(?:-batch)?=?)(.*)", x, re.S)
                if m:
                    rest, before = [*([m[1]] if m[1] else []), *args[i + 1:]], args[:i]
                    # Any word may be a folder to search: options can take a value the guard doesn't know.
                    where = options(before, {"-e", "--extension", "-t", "--type", "-d", "--max-depth", "-E", "--exclude"}) + places.after(before, "--search-path", "--base-directory") + ["."]
                    with self.aside(): self.command(rest if any("{}" in y for y in rest) else [*rest, "{}"])
                    for w in where:
                        with self.aside(): self.command([w if y == "{}" else y for y in rest] + ([] if "{}" in rest else [w]))
        elif name not in HANDLED or name in ("docker", "podman", "nerdctl") and {"run", "exec"} & set(args): self.launched(name, args)
        if (name == "cd" or name == "pushd") and outside: pass
        elif name == "cd" or name == "pushd":
            to = (options(args) or ["~"])[0]
            self.cwd = os.path.normpath(os.path.join(self.cwd, os.path.expanduser(to))) if self.cwd and not re.search(r"[$`*?]", to) and to != "-" else None
        elif name == "eval": self.shell(" ".join(args)); self.at = self.left
        elif name in SHELLS or name in ("source", "."): self.run_shell(name, args, piped, bodies, text)
        elif base in CODE and not (base == "bun" and args[:1] and args[0] in ("run", "publish", "x")):
            if "-m" in args and base == "python": return self.command(args[args.index("-m") + 1:])
            for i, x in enumerate(args):
                if x in ("-c", "-e", "-p", "-r", "--eval", "--print", "eval") and args[i + 1:]:
                    self.inline(args[i + 1])
                    if places.CHANGES.search(args[i + 1]): self.writes(places.given_to(base, args[i + 2:], self.at, True))
            if "<<<" in text: self.inline(text)
            if not options(args) or "-" in args: self.inline("\n".join(bodies) + (text if piped else ""))
            else:
                script = options(args)[0]
                self.file(script, self.stored)
                if not any(self.own_script(p) for p in self.paths(script)) and not any(x in ("-c", "-e", "-p", "-r", "--eval", "--print", "eval") or re.match(r"-[a-z]*e$", x) for x in args): self.writes(places.given_to(base, args[args.index(script) + 1:], self.at, True))
        elif name == "claude": self.claude(args)
        elif name == "git": self.git(args, env)
        elif name in ("gh", "glab"): self.forge(name, args)
        elif name in ("npm", "pnpm", "yarn", "bun"): self.package(name, args)
        elif name == "mattermost": self.mattermost(args)
        elif name in ("curl", "wget", "http", "https", "xh"): self.web(name, args)
        elif name in ("scp", "rsync", "sftp", "rclone"):
            to = options(args, {"-e", "-i", "-P", "-p", "-o", "--rsh", "--exclude", "--include"})
            if name in ("sftp", "rclone") or to and re.match(r"(?:[\w.-]+@)?[\w.-]+:", to[-1]): raise Ask("sends files to another computer")
        elif name == "ssh":
            words = options(args, {"-i", "-p", "-l", "-o", "-F", "-J", "-L", "-R", "-D", "-W", "-b", "-c", "-m"})
            raise Ask("runs a command on another computer" if words[1:] else "logs in to another computer")
        elif name in ("docker", "podman", "nerdctl"):
            if "push" in options(args) or "--push" in args or "login" in args[:1]: raise Ask("sends an image to a registry")
        elif name in CLOUD:
            if not cloud_reads(name, args): raise Ask(f"{name} can change a server or deploy")
        elif name in ("mail", "sendmail", "mutt", "msmtp", "telegram-send", "slack"): raise Ask("sends a message")
        elif name in ("cargo", "gem", "twine", "poetry", "uv", "flit", "hatch", "mvn", "gradle", "gradlew", "mvnw"):
            if {"publish", "upload", "deploy", "yank"} & set(options(args)) or name == "gem" and args[:1] == ["push"]: raise Ask("publishes a package")
        elif name in ("make", "just", "task", "rake", "composer"):
            if any(SCRIPT.search(x) for x in options(args, {"-C", "-f"})): raise Ask(f"runs {name} to deploy or release")
        elif name == "hc": self.terminal(args)
        elif name == "herdr-app": self.herdr(args)
        elif "/" in words[0]:
            if SCRIPT.search(os.path.splitext(name)[0]): raise Ask(f"runs the script {name}")
            self.file(words[0], None)
        elif name == "find":
            where = [x for x in args[:next((i for i, x in enumerate(args) if re.match(r"[-(!]", x) and x not in ("-H", "-L", "-P")), len(args))] if x[:1] != "-"] or ["."]
            if "-delete" in args: self.writes(where, True)
            self.writes([x for i, x in enumerate(args) if args[max(i - 1, 0)] in ("-fprint", "-fprint0", "-fls", "-fprintf")])
            for flag in ("-exec", "-execdir", "-ok", "-okdir"):
                if flag in args:
                    rest = args[args.index(flag) + 1:]
                    self.command(rest)
                    if any("{}" in x for x in rest): self.command([y for x in rest for y in (where if x == "{}" else [x])])

    def launched(self, name, args):
        """A program the guard doesn't know may run what it is given."""
        with self.aside(): self.started(name, args)

    def started(self, name, args):
        if name in launch.INSTALLERS: return
        if name == "script":
            for i, x in enumerate(args):
                if re.fullmatch(r"-[a-z]*c", x) and args[i + 1:]: return self.shell(args[i + 1])
            i = 0
            while i < len(args) and args[i].startswith("-"): i += 2 if args[i] in ("-t", "-T") else 1
            return self.command(args[i + 1:])
        for i, x in enumerate(args):
            if i and args[i - 1] in launch.PROSE: continue
            if name in ("tmux", "screen", "zellij") and os.path.basename(x) in AGENTS and args[i - 1] not in ("-s", "-n", "-S", "-L", "--session"): self.command(args[i:])
            m = re.match(r"\s*(?:\w+=\S+\s+)*(\S+)\s", x)
            if m and os.path.basename(m[1]) in launch.OUTBOUND: self.shell(x)
            elif os.path.basename(x) in launch.OUTBOUND and args[i + 1:]: self.command(args[i:])

    def terminal(self, args):
        """Herdr's `hc`: what it types into other terminals, starts, or does on other computers."""
        words = options(args, {"--on"})
        if not words or wants_help(args): return
        sub = words[0]
        if sub in ("send", "keys", "put"): raise Ask("types into another terminal")
        if sub == "connect" or sub == "machine" and words[1:2] != ["ls"]: raise Ask("gives access to terminals or other computers")
        if any(x == "--on" or x.startswith("--on=") for x in args): raise Ask("works on another computer")
        if sub == "file" and words[1:2] in (["write"], ["edit"]): self.writes(words[2:3])
        if sub in ("run", "exec"):
            rest = args[args.index(sub) + 1:]
            for i, x in enumerate(rest):  # the word after an option may be its value, so what follows counts too
                if x.startswith("-"): continue
                with self.aside(): self.shell(x) if not rest[i + 1:] and re.search(r"\s", x) else self.command(rest[i:])
                if not i or not rest[i - 1].startswith("-") or rest[i - 1] == "--" or "=" in rest[i - 1]: break

    def herdr(self, args):
        """Herdr's app commands that start a program or press keys. The rest only changes what is shown."""
        if args[:1] != ["do"] or not args[1:]: return
        if args[1] in ("terminal.send_key", "terminal.paste", "terminal.paste_image"): raise Ask("types into another terminal")
        if args[1] in ("space.new", "tab.new", "pane.split", "terminal.open") and re.search(r"argv|task|machine|[$`]", " ".join(args[2:])): raise Ask("starts a program outside this session's guard")

    def claude(self, args):
        """Claude's own commands that change its settings, servers, plugins or login."""
        words = options(args)[:4]
        for i, x in enumerate(words[:2]):
            verb = words[i + 1] if words[i + 1:] else ""
            if x in ("install", "update", "upgrade", "setup-token", "migrate-installer") and (i or len(words) == 1 or x == "install") or x in ("config", "mcp", "plugin", "plugins", "auth") and verb not in ("", "list", "ls", "get", "status", "validate", "help") and not (verb == "marketplace" and words[i + 2:i + 3] == ["list"]):
                if not wants_help(args): raise Ask(f"claude {x} {verb}".strip() + " changes Claude's settings")

    def run_shell(self, name, args, piped, bodies, text):
        for i, x in enumerate(args):
            if name in SHELLS and re.fullmatch(r"-[a-z]*c", x):
                if args[i + 1:]: self.shell(args[i + 1])
                return
        files = options(args, {"-o"})
        if files:
            if SCRIPT.search(os.path.splitext(os.path.basename(files[0]))[0]): raise Ask(f"runs the script {os.path.basename(files[0])}")
            self.file(files[0], None)
        elif "<<<" in text or piped and risky(text): raise Ask("the command is piped into a shell")
        else:
            for body in bodies: self.shell(body)

    @staticmethod
    def own_script(path): return os.path.dirname(os.path.realpath(path)) == os.path.dirname(os.path.realpath(__file__))

    def file(self, path, scan):
        """Look inside a script before it runs. scan=None means a shell script, judged command by command."""
        path = os.path.join(self.cwd or "/", os.path.expanduser(path))
        if self.own_script(path): return  # Rani's own scripts reach nobody else
        try:
            with open(path, "rb") as f: data = f.read(200_000)
        except OSError: return
        if b"\0" in data[:2000]: return
        text = data.decode("utf-8", "replace")
        # A copy of Rani's scripts, such as this template's repo, is judged by the script's name and subcommand.
        if not (os.path.basename(path) in COPIES and os.path.exists(os.path.join(os.path.dirname(path), "guard.py"))): self.as_user(text)
        if scan: scan(text)
        elif re.match(r"#!.*\b(?:python|node|ruby|perl|php|deno|bun)", text): self.stored(text)
        elif risky(re.sub(r"(?m)^\s*#.*$", "", text)): raise Ask(f"the script {os.path.basename(path)} contains an outbound action")
        elif os.path.realpath(path) not in self.looked:
            self.stored_shell(f"the script {os.path.basename(path)}", text, os.path.realpath(path))

    def stored_shell(self, name, text, key):
        """Shell commands kept in a file, judged one by one. `looked` only keeps a script that runs itself from going round."""
        self.looked.add(key)
        before = self.whole, self.simple, self.script, self.vars, self.stack
        self.simple, self.script, self.vars = False, True, dict(self.vars)
        try: self.shell(text)
        except Ask as e: raise Ask(f"{name}: {e}")
        finally: self.whole, self.simple, self.script, self.vars, self.stack = before; self.looked.discard(key)

    def git(self, args, env):
        where, trees = "", [v for v in (env.get("GIT_WORK_TREE"), self.vars.get("GIT_WORK_TREE"), os.environ.get("GIT_WORK_TREE")) if v]
        folder, odd = self.cwd, [k for k in env if k.startswith("GIT_") and k not in ("GIT_PAGER", "GIT_EDITOR", "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS")]
        while args and args[0].startswith("-"):
            x = args[0]
            if x == "-C" and args[1:]: where = args[1] if re.match(r"[~/$]", args[1]) else os.path.join(where, args[1])
            if x == "--work-tree": trees += args[1:2]
            elif x.startswith("--work-tree="): trees.append(x[12:])
            if x == "-C" and args[1:]: folder = os.path.realpath(os.path.join(folder, os.path.expanduser(args[1]))) if folder and "$" not in args[1] else None; args = args[2:]; continue
            if x == "-c" or x.startswith(("--git-dir", "--work-tree", "--namespace", "--exec-path=", "--config-env")): odd.append(args[1] if x == "-c" and args[1:] else x)
            args = args[2 if x in ("-c", "--git-dir", "--work-tree", "--namespace", "--config-env") else 1:]
        if not args: return
        sub, rest = args[0], args[1:]
        if "$" in sub: raise Ask("the git command is only known when it runs")
        in_repo = lambda x: x if re.match(r"[~/$]", x) else os.path.join(where, x) if where else x
        if sub in places.GIT_WRITES and not (sub == "stash" and rest[:1] in (["list"], ["show"])): self.writes([where or ".", *map(in_repo, trees)])
        if sub in ("clone", "worktree", "bundle", "init"): self.writes(map(in_repo, options(rest)[sub != "init":]))
        if sub != "config": self.writes(map(in_repo, places.after(rest, "--output", "--output-directory", "--separate-git-dir") + (places.after(rest, "-o") if sub in ("archive", "format-patch") else [])))
        elif not {"--get", "--get-all", "--get-regexp", "--list", "-l", "get", "list"} & set(rest): self.writes(map(in_repo, places.after(rest, "--file", "-f")))
        if any(x.lower().startswith("alias.") for x in odd): raise Ask("git uses a one-off alias")
        # The guard tells what a push adds from what origin already has, so only a real fetch from origin may write that down.
        theirs = [x for x in rest if re.search(r"(?:^|:)\+?(?:refs/)?remotes/", x)]
        if sub == "update-ref" and (theirs or "--stdin" in rest) or sub == "symbolic-ref" and theirs and len(options(rest, {"-m"})) > 1: raise Ask("changes by hand what git knows about the server")
        if sub in ("fetch", "pull") and (any(not own_branch(x) or options(rest, FETCH_VALUED)[:1] != ["origin"] for x in theirs if ":" in x) or any(re.match(r"(?i)(?:remote|url)\.", x) for x in odd)): raise Ask("changes by hand what git knows about the server")
        if sub in STAGES | MOVES | REWRITES | {"cherry-pick", "stash", "restore", "fetch"}: self.did.append((sub, rest))
        if sub in ("checkout", "restore") and self.worker: self.flows |= self.over_flows(map(in_repo, options(rest))) or any(FLOW_PATH.search("/" + places.fold(x)) for x in rest)
        if sub in ("mv", "rm"): self.writes(map(in_repo, places.written(sub, rest, lambda x: any(map(os.path.isdir, self.paths(in_repo(x)))))[0]))
        if sub == "fast-import": raise Ask("changes by hand what git knows about the server")
        if sub == "push": self.push(folder, rest, odd)
        elif sub == "send-email" or (sub, rest[:1]) in (("subtree", ["push"]), ("lfs", ["push"]), ("svn", ["dcommit"]), ("p4", ["submit"])): raise Ask("sends commits to a server")
        elif sub == "remote" and {"add", "set-url", "rename", "remove", "rm", "set-branches"} & set(options(rest)[:1]): raise Ask("changes where the repo pushes to")
        elif sub == "config" and any(re.match(r"(?:remote|url|alias|branch|push|credential|include\w*|core\.(?:hookspath|sshcommand|gitproxy)|http\.(?:.*\.)?proxy)\.?", x, re.I) for x in options(rest)[:2]) and len(options(rest)) > 1 and options(rest)[0] not in ("get", "list"): raise Ask("changes a git destination or alias")
        elif sub in ("submodule", "rebase", "bisect") and DANGER.search(" ".join(rest)): raise Ask("runs an outbound action through git")
        elif folder and re.fullmatch(r"[\w-]+", sub):
            alias = git_out(folder, "config", "--get", "alias." + sub)
            if alias.startswith("!"): self.shell(alias[1:], folder)
            elif alias:
                words = shlex.split(alias)
                if words[0] != sub: self.git([*(["-C", folder]), *words, *rest], env)

    @staticmethod
    def only_shows(args):
        """`git push` with --help or --dry-run; git goes by the last of --dry-run and --no-dry-run."""
        dry, rest = False, list(args)
        while rest:
            x = rest.pop(0)
            if x == "--": break
            if x in ("-o", "--push-option", "--repo"): rest = rest[1:]
            elif x in ("-h", "--help"): return True
            elif x in ("-n", "--dry-run", "--no-dry-run"): dry = x != "--no-dry-run"
            elif x.startswith("-") and x.partition("=")[0] not in PUSH_PLAIN: return False  # also a shortened option, or one that runs a program
        return dry and not any("::" in x for x in args)

    def push(self, folder, args, odd):
        """Only a plain push of the worker's own branch, from its own worktree, to origin."""
        if self.only_shows(args) and not odd: return
        w = self.worker
        if not w: raise Ask("pushes to a git server")
        if self.bare or PUSH_VAR.search(self.plain()): raise Ask("pushes with other settings than this session's")
        if folder and re.match(r"https?://", git_out(folder, "remote", "get-url", "--push", "origin")): self.account()  # git may borrow gh's login
        if w.get("push_url") and git_out(folder or "/", "remote", "get-url", "--push", "--all", "origin") != w["push_url"]: raise Ask("origin pushes to another address than when this worker started")
        branch, tree = w["branch"], os.path.realpath(w["worktree"])
        if odd or not folder or os.path.realpath(git_out(folder, "rev-parse", "--show-toplevel") or "/") != tree: raise Ask("pushes from outside this worker's worktree")
        flags = [x for x in args if x.startswith("-")]
        extra = [x for x in flags if x not in ("-u", "--set-upstream", "-q", "--quiet", "-v", "--verbose", "--progress", "--no-progress", "--porcelain")]
        if extra: raise Ask(f"pushes with the option {extra[0].split('=')[0]}")
        where, current = [x for x in args if not x.startswith("-")], git_out(folder, "branch", "--show-current")
        if len(where) < 2:
            if where not in ([], ["origin"]) or current != branch or git_out(folder, "rev-parse", "--abbrev-ref", "@{push}") != "origin/" + branch: raise Ask("pushes without naming the worker's branch")
            if git_out(folder, "config", "--get-all", "remote.origin.push"): raise Ask("the push uses a custom rule of this repo")
            return self.workflows(folder, branch)
        remote, *refs = where
        own = {branch, f"{branch}:{branch}", f"refs/heads/{branch}:refs/heads/{branch}", f"HEAD:{branch}", f"HEAD:refs/heads/{branch}"} | ({"HEAD"} if current == branch else set())
        if remote != "origin" or len(refs) != 1 or refs[0] not in own: raise Ask("pushes to something other than this worker's branch")
        self.workflows(folder, branch)

    def workflows(self, folder, branch):
        """GitHub runs a changed workflow as soon as it is pushed, with the repo's rights. What can't be checked is asked about."""
        def changed(*what):
            out = git_try(folder, "--no-replace-objects", "log", "--format=", "--name-only", "-m", *what, "--", WORKFLOWS)
            if out is None: raise Ask("may push a change to .github/workflows (the check failed)")
            if out: raise Ask("pushes a change to .github/workflows, which GitHub then runs")
        tips = ["refs/heads/" + branch, "HEAD"]
        subs = {x for x, _ in self.did}
        apart = "in the same command as the push, so the guard can't check it for changes to .github/workflows. Pushing separately avoids this question"
        if subs & REWRITES or any(x == "stash" and options(a)[:1] not in ([], ["push"], ["save"], ["list"], ["show"], ["drop"]) for x, a in self.did): raise Ask("changes files or commits through git " + apart)
        fetches = [options(a, FETCH_VALUED) for x, a in self.did if x == "fetch"]
        # A fetch in this command can still change what a name stands for. origin's own branches are fine: what they bring is on the server already.
        moving = any(f[:1] not in ([], ["origin"]) or any(":" in y for y in f[1:]) for f in fetches) or any(x == "fetch" and {"--all", "--multiple"} & set(a) for x, a in self.did)
        for sub, args in self.did:
            if sub == "pull":
                remote, *refs = options(args, FETCH_VALUED) or ["origin"]
                if remote != "origin" or "--all" in args or any(":" in x or git_try(folder, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + x.removeprefix("refs/heads/")) is None for x in refs): raise Ask("pulls something else than a known branch of origin " + apart)
                continue
            if sub not in MOVES | {"cherry-pick"}: continue
            args = args[:args.index("--")] if "--" in args else args
            for x in options(args, MOVE_VALUED.get(sub, ())) + [x[7:] for x in args if x.startswith("--onto=")]:
                x = "@{-1}" if x == "-" else x
                if re.search(r"[$`]", x): raise Ask(f"runs git {sub} on something only known when it runs, {apart}")
                known = git_try(folder, "rev-parse", "--quiet", "--revs-only", x)
                if not known:
                    if sub == "branch" or os.path.lexists(os.path.join(folder, x)): continue  # a new branch, or a file
                    raise Ask(f"runs git {sub} on something the guard can't find yet ({x}) {apart}")
                if not re.match(r"[0-9a-f]{7,}$", x) and (moving and not x.startswith("origin/") or fetches and (sub == "cherry-pick" or "FETCH_HEAD" in x)): raise Ask(f"fetches and runs git {sub} {apart}")
                if sub == "cherry-pick": changed("--no-walk", x)  # a copy is a new commit, even of one that origin has
                elif git_try(folder, "rev-parse", "--verify", "--quiet", x + "^{commit}"): tips.append(x)
                elif not os.path.lexists(os.path.join(folder, x)): raise Ask(f"runs git {sub} on a commit that isn't here yet ({x}) {apart}")  # git repeats a full hash without looking for it
        changed(*tips, "--not", "--remotes=origin")
        if subs & (STAGES | {"merge", "cherry-pick", "rebase", "pull"}):  # the commit may not exist yet
            files = git_try(folder, "status", "--porcelain", "--untracked-files=all", "--ignored=matching", "--", WORKFLOWS)
            if files is None: raise Ask("may push a change to .github/workflows (the check failed)")
            if files or self.flows: raise Ask("commits and pushes a change to .github/workflows, which GitHub then runs")

    def account(self):
        """The GitHub account gh would use right now, or None when this profile names none. gh takes another account when a login is missing, so GitHub is asked each time."""
        import accounts, core
        want, env = core.CFG["account"]["github"], core.gh_env()
        if not want: return None
        if GH_VAR.search(self.plain()): raise Ask(f"chooses its own GitHub login instead of {want}")
        if self.bare: raise Ask(f"runs without this session's settings, so gh may not use {want}")
        if self.known: return want
        if any(os.environ.get(k, "") != v for k, v in env.items()): raise Ask(f"this session does not use the profile's GitHub login ({want}); it was started before that was set")
        wrong = accounts.github_problem()
        if wrong: raise Ask(core.short(wrong, 400))
        self.known = True
        return want

    def forge(self, name, args):
        words = options(args, {"-R", "--repo", "--hostname"})
        who = self.account() if name == "gh" and words and words[0] not in ("help", "version", "completion", "config", "auth") and not wants_help(args) else None
        try: self.forge_rules(name, args)
        except Ask as e: raise Ask(f"{e}, as {who}" if who else str(e))

    def forge_rules(self, name, args):
        words = options(args, {"-R", "--repo", "--hostname", "-g", "--group"})
        if not words or wants_help(args): return
        group, verb = words[0], words[1] if words[1:] else ""
        # gh reads the word after an option it doesn't know yet as its value, so the command could be another one.
        before = list(args)
        while before and before[0] != group:
            x = before.pop(0)
            if x in ("-R", "--repo", "--hostname", "-g", "--group"): before = before[1:]
            elif not x.startswith(("-R", "--repo=", "--hostname=", "--group=")): raise Ask(f"{name} has an option before its command that the guard doesn't know ({x.partition('=')[0]})")
        if group != "api" and group not in FORGE_OK[name] and group not in ("co", "pv"):
            before = before[1:]
            while verb and before and before[0] != verb:
                x = before.pop(0)
                if x in ("-R", "--repo", "--hostname", "-g", "--group"): before = before[1:]
                elif not x.startswith(("-R", "--repo=", "--hostname=", "--group=")): raise Ask(f"{name} {group} has an option before its command that the guard doesn't know ({x.partition('=')[0]})")
        if "$" in group + verb: raise Ask(f"the {name} command is only known when it runs")
        if group == "api": return self.api(name, args)
        if group == "auth":
            if verb != "status" or {"-t", "--show-token"} & set(args): raise Ask(f"{name} auth touches a login or token")
            return
        if group in FORGE_OK[name] or group in ("co", "pv") or verb in READ or not verb and name == "glab": return
        if name == "gh" and (group, verb) in (("repo", "set-default"), ("repo", "gitignore"), ("repo", "license"), ("cache", "list")): return
        raise Ask(f"{name} {group} {verb}".strip() + " changes data on the server")

    def own_image(self, name, args):
        """One picture from the worker's own worktree, uploaded to its own GitLab project. It shows up nowhere until an MR or comment links it."""
        w, form = self.worker, [x for x in args if x.startswith("file=@")]
        rest = [x for x in args if x not in form]
        if name != "glab" or not w or self.bare or not self.cwd or len(form) != 1 or PUSH_VAR.search(self.plain()) or UPLOAD_VAR.search(self.seen()) or UPLOAD_VAR.search(self.plain()): return False
        if sorted(rest) not in (sorted(["api", flag, "POST", f"projects/{id}/uploads", "--form"]) for flag in ("--method", "-X") for id in (":fullpath", ":id")): return False
        if rest[rest.index("POST") - 1] not in ("--method", "-X") or args[args.index(form[0]) - 1] != "--form": return False
        tree, path = os.path.realpath(w["worktree"]), form[0][6:]
        if re.search(r"[$`*?\[;]", path) or os.path.realpath(git_out(self.cwd, "rev-parse", "--show-toplevel") or "/") != tree: return False
        path = os.path.realpath(os.path.join(self.cwd, path))
        if not path.startswith(tree + os.sep) or not re.search(r"(?i)\.(?:png|jpe?g|gif|webp)$", path): return False
        try:
            with open(path, "rb") as f: data = f.read(20_000_001)
        except OSError: return False
        return len(data) <= 20_000_000 and picture(data)

    def api(self, name, args):
        if self.own_image(name, args): return
        given, words, odd = parse(args[args.index("api") + 1:], "HXqtfFp" if name == "gh" else "HXfFR", API_VALUED)
        if odd: raise Ask(f"{name} api has an option the guard doesn't know ({odd[0]})")
        method, text = next((v for k, v in reversed(given) if k in ("-X", "--method")), None), " ".join(args)
        body = any(k in ("-f", "-F", "--field", "--raw-field", "--input", "--form") for k, _ in given)
        if words[:1] == ["graphql"]:
            if re.search(r"\bmutation\b", text) or "--input" in text or re.search(r"query=[@$]", text): raise Ask(f"{name} api graphql can change data")
        elif (method or ("POST" if body else "GET")).upper() != "GET": raise Ask(f"{name} api changes data on the server")

    def package(self, name, args):
        found = [w[1:] if name == "yarn" and w[0] == "npm" else w for w in commands(args, {"--filter", "-F", "--prefix", "-C", "--cwd", "-w", "--workspace", "--tag", "--registry"}, {"--silent", "-s", "-r", "--recursive", "-g", "--global"})]
        for words in found:
            if words and words[0] in ("publish", "unpublish", "deprecate", "dist-tag", "owner", "access", "token", "login", "adduser"): raise Ask(f"{name} {words[0]} changes the package registry")
        for words in found: self.package_script(name, words, args)

    def package_script(self, name, words, args):
        if not words: return
        if words[0] in ("exec", "dlx", "x"): return self.command(words[1:])
        script = words[1] if words[0] in ("run", "run-script") and words[1:] else words[0]
        if SCRIPT.search(script) and "--dry-run" not in args: raise Ask(f"runs the script {script}")
        if not self.cwd: return
        try:
            with open(os.path.join(self.cwd, "package.json"), encoding="utf-8") as f: scripts = json.load(f).get("scripts", {})
        except (OSError, ValueError, AttributeError): return
        if not isinstance(scripts, dict): return
        for x in ("pre" + script, script, "post" + script):  # npm runs all three
            body = scripts.get(x)
            if not isinstance(body, str) or not body: continue
            if risky(body): raise Ask(f"the script {x} contains an outbound action")
            if (self.cwd, x) not in self.looked: self.stored_shell(f"the script {x}", body, (self.cwd, x))

    def mattermost(self, args):
        for words in commands(args, {"-u", "--url", "-t", "--token", "-p", "--provider", "--team-id", "--channels-config", "--env", "--profile"}, {"--json"}):
            if words[0] in ("send", "reply", "edit", "react", "action", "enable", "tui", "ui", "server") or words[0] == "cron" and words[1:2] != ["list"]:
                if not wants_help(args): raise Ask(f"mattermost {words[0]} can send a message")

    def web(self, name, args):
        if name == "curl": args = [full_curl(x) for x in args]
        urls = [x for x in options(args, {"-H", "--header", "-o", "--output", "-w", "--write-out", "-A", "-u", "--user", "-m", "--max-time", "-b", "-c", "-e", "-x", "--connect-timeout", "--retry", "-X", "--request", "-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--json", "-F", "--form", "--form-string", "-T", "--upload-file", "--cacert", "--proxy", "--preproxy", "--resolve", "--connect-to", "--socks4", "--socks4a", "--socks5", "--socks5-hostname", "-O" if name == "wget" else "--"})]
        urls += [x[6:] for x in args if x.startswith("--url=")]
        method, sends, body = "", False, False
        for i, x in enumerate(args):
            m = re.fullmatch(r"(?:-[a-zA-Z]*X|--request=|--method=)([A-Za-z]+)", x)
            if m: method = m[1]
            elif x in ("-X", "--request", "--method"): method = (args[i + 1:] or ["?"])[0]
            elif re.match(r"--(?:data|json|form|upload-file|post|body)", x) or name == "curl" and re.match(r"-[a-zA-Z]*[dFT]", x) and not x.startswith("--"): sends = True
            elif x in ("-K", "--config"): raise Ask("curl reads its options from a file")
        if name == "curl":
            given, _, _ = parse(args, CURL_SHORT, ())
            if any(k == "-K" for k, _ in given): raise Ask("curl reads its options from a file")
            text = [v for k, v in given if k == "-d"] + [v for o in ("--data", "--data-binary", "--data-ascii", "--data-raw", "--data-urlencode", "--json") for v in places.after(args, o)]
            files = any(k in ("-F", "-T") for k, _ in given) or any(x.startswith(("--form", "--upload-file")) and x != "--form-escape" for x in args)
            # With -G the data becomes part of the address, which is only a search, unless it comes from a file.
            body = files or any(re.match(r"[^=@]*@", v or "") for v in text) if ("-G", None) in given or "--get" in args else files or bool(text)
        elif name == "wget": body = any(re.match(r"--(?:post-|body-)", x) for x in args)
        if name in ("http", "https", "xh"):
            if urls and re.fullmatch(r"[A-Za-z]+", urls[0]) and urls[1:]: method, urls = urls[0], urls[1:]
            sends = any(re.search(r"^[\w-]+:?=", x) for x in urls[1:]); body = any(not re.match(r"[^=:@]+(?::(?![=@])|==(?!@))", x) for x in urls[1:]); urls = urls[:1]
        if method.upper() in ("GET", "HEAD", "OPTIONS"): sends = False
        elif method: sends = True
        elif "-G" in args or "--get" in args: sends = False
        if not (sends or body): return
        # Another machine can sit between here and a local address.
        via = [v for o in ("--proxy", "--preproxy", "--socks4", "--socks4a", "--socks5", "--socks5-hostname") for v in places.after(args, o)] + [v.rsplit(":", 1)[-1] if o == "--resolve" else ":".join(v.split(":")[2:]) for o in ("--resolve", "--connect-to") for v in places.after(args, o)]
        if name == "curl": via += [v for k, v in given if k == "-x"]
        if name in ("http", "https", "xh"): via += [v.split(":", 1)[-1] for v in places.after(args, "--proxy")]
        if any(v and not LOCAL.match(v) for v in via) or re.search(r"(?i)\b(?:https?|all)_proxy=[^\s;]", self.plain()): raise Ask("sends data through another computer")
        if not (urls and all(LOCAL.match(u) and "@" not in u for u in urls)): raise Ask("sends data to a server")


def mcp(tool, local=()):
    """MCP tools carry only a name: reading passes, everything else asks, except servers that work on this computer."""
    server, _, action = tool[5:].partition("__")
    if server in local: return
    words = re.findall(r"[a-z]+|[A-Z][a-z]*", action)
    words = [w.lower() for w in words]
    names = {w.lower() for w in re.findall(r"[A-Za-z]+", server)}
    while len(words) > 1 and words[0] in names: words = words[1:]
    if not words or words[0] not in MCP_READ: raise Ask(f"the tool {action} on {server} can change data elsewhere")


def mcp_files(tool, given):
    """Paths given to an MCP tool that doesn't only read."""
    words = [w.lower() for w in re.findall(r"[a-z]+|[A-Z][a-z]*", tool[5:].partition("__")[2])]
    reads = words and words[0] in MCP_READ - {"download", "export", "screenshot"}
    return [x for k, v in given.items() if re.search(r"(?i)dest|target|output|save|out_?(?:file|path)" if reads else r"(?i)path|file|dir|folder|dest|target|output|save", k) for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and x and "\n" not in x]


def worker_of(session, item=None):
    """The worker this session is, from the tracker."""
    import core
    for it in core.read("tracker.json", {"items": {}})["items"].values():
        w = it.get("worker")
        if w and (it["id"] == item if item else w.get("session") == session) and it["status"] not in ("done", "dropped"): return w


def judge(d, item=None):
    """None when the call may go its normal way, else the reason to ask. `item` names the worker for agents that don't start with a known session."""
    tool, given = d.get("tool_name", ""), d.get("tool_input") or {}
    try:
        signal.signal(signal.SIGALRM, late); signal.alarm(LIMIT)
        if "___" in tool and not tool.startswith("mcp__"): tool = "mcp__" + tool.replace("___", "__", 1)  # Droid
        if tool.startswith("mcp__"):
            import core
            mcp(tool, core.CFG.get("local_mcp", []))
        cwd = d.get("cwd") or os.getcwd()
        if tool in FILE_TOOLS or tool.startswith("mcp__"):
            for x in mcp_files(tool, given) if tool.startswith("mcp__") else [given.get(k) for k in ("file_path", "notebook_path", "path")] + [f for v in given.values() if isinstance(v, str) and "*** " in v for f in places.patch_files(v)]:
                why = x and places.protected(os.path.join(cwd, os.path.expanduser(x)))
                if why:  # only now look up whose worktree this is
                    w = worker_of(d.get("session_id"), item)
                    why = places.protected(os.path.join(cwd, os.path.expanduser(x)), w and w["worktree"])
                if why: raise Ask(f"changes {why} ({os.path.basename(x)})")
        if (tool in ("Bash", "Monitor", "PowerShell", "Execute") or tool.startswith("mcp__")) and isinstance(given.get("command"), str) and given["command"]:
            if tool.startswith("mcp__"):
                other = next((given[k] for k in given if re.fullmatch(r"(?i)cwd|work(?:ing)?_?dir(?:ectory)?|directory|dir|folder", k) and isinstance(given[k], str) and given[k]), None)
                if other and "$" in other: raise Ask("runs a command in a folder the guard can't read")
                if other: cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(other)))
            Guard(cwd, worker_of(d.get("session_id"), item), strict=bool(item)).shell(given["command"])
    except Ask as e: return str(e)
    finally: signal.alarm(0)


def main():
    item = sys.argv[2] if sys.argv[1:2] == ["--deny"] else None
    why = judge(json.load(sys.stdin), item)
    if why and item: print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": f"Guard: {why}. This agent can't run it. Don't look for another way: log it through tracker.py with --decision, and the coordinator runs it once it is approved."}}, ensure_ascii=False))
    elif why: print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": f"Guard: {why}. Approve only if this is really what you want."}}, ensure_ascii=False))


if __name__ == "__main__":
    try: main()
    except Exception as e:  # exit 2 blocks the call; any other failure would let it through
        print(f"The guard's check failed ({type(e).__name__}), so this action is held.", file=sys.stderr); raise SystemExit(2)
