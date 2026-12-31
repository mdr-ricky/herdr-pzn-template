"""Places an agent must not change unasked, because they decide what agents may do: Rani's folders, Claude's settings, Herdr's mods and login items.

Used by guard.py. Reading them is always fine, and so is writing what belongs to normal work there: Claude's memory and plans, and Rani's reports.
"""
import glob, os, re, shlex, tempfile
import core

FREE = re.compile(r"(?:projects/[^/]+/memory|agent-memory|plans)(?:/.*)?", re.S)  # inside a Claude folder
SETTINGS = re.compile(r"(?:^|/)\.claude/settings(?:\.local)?\.json$")  # a project's settings can turn hooks off
NAMED = re.compile(r"(?i)\.claude\b(?!/+worktrees)|\bherdr-app/|\bLaunchAgents\b")
# Code (python -c, node -e, ...) that changes files.
CHANGES = re.compile(r"""\bopen\s*\([^)]*,\s*(?:mode\s*=\s*)?["'][rbt]*[wax+]|(?<!stdout)(?<!stderr)\.write\s*\(|write_(?:text|bytes)|\b(?:unlink|rename|renames|rmtree|removedirs|rmdir|symlink|link|symlink_to|chmod|copy2?|copyfile|copytree|move|truncate|touch|mkdir|makedirs)(?:Sync)?\s*\(|\bos\.(?:remove|replace)\s*\(|\.replace\s*\(\s*(?:os|Path|pathlib)\b|\bdump\s*\(|(?:write|append|rm|cp|copy)(?:File)?(?:Sync)?\s*\(|\b(?:File|IO|FileUtils)\.(?:write|open|delete|rename|unlink|cp|mv|rm|ln|install)\w*|createWriteStream""")

# Programs that change the files they are given: all of them, or only the last one (the others are read).
ALL = {"tee", "touch", "truncate", "rm", "rmdir", "unlink", "shred", "srm", "trash", "chmod", "chown", "chgrp", "chflags", "xattr", "mkdir", "ln", "mv", "patch", "ed", "ex", "vi", "vim", "nvim", "nano", "emacs", "sponge", "plistbuddy",
       "set-content", "add-content", "out-file", "move-item", "remove-item", "new-item", "clear-content"}
LAST = {"cp", "install", "rsync", "ditto", "scp", "copy-item"}
WHOLE = {"rm", "mv", "chmod", "chown", "chgrp", "rmdir", "srm", "trash", "remove-item", "move-item", "ln", "chflags"}  # these also reach what is inside a folder
VALUED = {"touch": {"-t", "-r", "-d", "-A"}, "truncate": {"-s", "-r", "--size", "--reference"}, "install": {"-m", "-o", "-g", "-B", "-f"}, "mkdir": {"-m"}, "rsync": {"-e", "--rsh", "--exclude", "--include", "--filter", "-f", "--exclude-from", "--include-from", "--files-from"},
          "scp": {"-i", "-P", "-o", "-F", "-J", "-l", "-c", "-S"}, "patch": {"-p", "-i", "-d", "-D", "-F", "-B", "-V", "-z"}, "sort": {"-k", "-t", "-S", "-T"}, "xattr": set(), "curl": set()}


def fold(p): return p.casefold()  # macOS sees no difference between upper and lower case


def inside(path, root): return fold(path) == fold(root) or fold(path).startswith(fold(root).rstrip("/") + "/")


def rani_folders(): return list(dict.fromkeys([core.ROOT, core.MAIN, *(p["root"] for p in core.profiles())]))


def claude_folders():
    """Claude folders outside ~/.claude*: the ones this session and the profiles name."""
    named = [os.environ.get("CLAUDE_CONFIG_DIR") or "", *(core.own_config(r).get("account", {}).get("claude_dir") or "" for r in rani_folders())]
    return [os.path.abspath(os.path.expanduser(x)) for x in dict.fromkeys(named) if x]


def protected(path, free=None, whole=False):
    """What this absolute path is, when it must not be changed unasked, else None. `free` is a worker's own worktree. `whole`: the action also reaches what is inside the folder."""
    home = os.path.expanduser("~")
    for p in dict.fromkeys((os.path.normpath(path), os.path.realpath(path))):
        if SETTINGS.search(fold(p)): return "Claude's settings"
        if free and inside(os.path.realpath(p), os.path.realpath(free)): continue
        for h in dict.fromkeys((home, os.path.realpath(home))):
            for name, root in (("Herdr's mods and settings", h + "/.config/herdr-app"), ("programs that start by themselves", h + "/Library/LaunchAgents"), ("programs that start by themselves", "/Library/LaunchAgents"), ("programs that start by themselves", "/Library/LaunchDaemons")):
                if inside(p, root) or whole and inside(root, p): return name
            if inside(p, h):
                first, _, rest = os.path.relpath(fold(p), fold(h)).partition("/")
                if first == ".claude-accounts": rest = rest.partition("/")[2]
                if first.startswith(".claude") and not FREE.fullmatch(rest): return "Claude's settings"
        for root in rani_folders():
            for r in dict.fromkeys((root, os.path.realpath(root))):
                if inside(p, r) and not inside(p, r + "/data/reports") or whole and inside(r, p): return "Rani's own files"
        for root in claude_folders():
            for r in dict.fromkeys((root, os.path.realpath(root))):
                if inside(p, r) and not FREE.fullmatch(fold(p)[len(r.rstrip("/")) + 1:]) or whole and inside(r, p): return "Claude's settings"
        if whole and inside(home, p): return "Claude's settings"


def mentioned(text):
    """Whether a text names one of these places at all. Used when the exact path can't be read."""
    text = re.sub(r"[^\s\"'=:]*/(?:projects/[^/\s]+/memory|data/reports)(?:/[^\s\"']*)?", " ", re.sub(r"\\(.)", r"\1", text))
    home, low = os.path.expanduser("~"), fold(text)
    names = [x for r in rani_folders() + claude_folders() for x in (r, "~/" + os.path.relpath(r, home), "$HOME/" + os.path.relpath(r, home), "${HOME}/" + os.path.relpath(r, home))]
    return bool(NAMED.search(text)) or any(fold(n) in low for n in names)


def braces(word):
    m = re.search(r"\{([^{}]*,[^{}]*)\}", word)
    return [y for x in m[1].split(",") for y in braces(word[:m.start()] + x + word[m.end():])] if m else [word]


def resolve(word, cwd, known):
    """The absolute paths a word stands for, or None when that is only known at run time. `known` holds the variables set earlier in the command."""
    def value(m):
        name = m[1] or m[2]
        if name == "_mktemp": return tempfile.gettempdir() + "/mktemp"
        return known[name] if name in known else m[0] if name == "_" else os.environ.get(name, m[0])  # `$_` stands for the output of a command
    for _ in range(3): word = re.sub(r"\$(?:\{(\w+)\}|(\w+))", value, word)
    if re.search(r"[$`]", word): return None
    out = []
    for w in braces(word):
        w = os.path.expanduser(w)
        if not os.path.isabs(w):
            if not cwd: return None
            w = os.path.join(cwd, w)
        out += (glob.glob(w) if re.search(r"[*?\[]", w) else []) or [w]
    return out


def operands(args, valued=()):
    out, rest, only = [], list(args), False
    while rest:
        x = rest.pop(0)
        if x == "--" and not only: only = True
        elif only or not x.startswith("-") or x == "-": out.append(x)
        elif x in valued: rest[:1] = []
    return [x for x in out if x]


def after(args, *names):
    """Values of an option, written `-o x`, `-ox`, `-so x`, `--output x` or `--output=x`."""
    out = []
    for i, x in enumerate(args):
        for n in names:
            if x == n: out += args[i + 1:i + 2]
            elif n.startswith("--"): out += [x[len(n) + 1:]] if x.startswith(n + "=") else []
            elif re.match(r"-[A-Za-z]", x) and n[1] in x[1:]:
                rest = x[x.index(n[1], 1) + 1:]
                out += [rest] if rest else args[i + 1:i + 2]
    return out


def written(name, args, isdir=lambda p: False):
    """(words that name what this program changes, whether it reaches inside folders)."""
    name = name.lower(); name = name[1:] if name in ("gcp", "gmv", "grm", "gln", "gtee", "gsed", "gtouch", "gchmod", "gtar", "gdd", "ginstall", "gsort", "gmkdir", "gtruncate") else name
    words = [y for x in operands(args, VALUED.get(name, ())) for y in braces(x)]
    if name in ("chmod", "chown", "chgrp", "chflags") and not any(x.startswith("--reference") for x in args): words = words[1:]  # the first one is the mode or owner
    if name in ALL: return words + (after(args, "-t", "--target-directory") if name in ("mv", "ln") else []), name in WHOLE
    if name in LAST:
        to, sources = after(args, "-t", "--target-directory") if name in ("cp", "install") else [], words
        if not to: to, sources = words[-1:] if len(words) > 1 else [], words[:-1]
        if name == "rsync" and any(x.startswith("--remove-source") for x in args): to = to + sources
        # Into a folder: what changes is the file or folder with the source's name.
        return to + [f"{t.rstrip('/')}/{os.path.basename(s.rstrip('/'))}" for t in to for s in sources if isdir(t) and not s.endswith("/.")], any(x.startswith("--del") for x in args)
    if name in ("sed", "perl", "ruby"):
        if not any(re.match(r"-[A-Za-z0-9]*i", x) or x.startswith("--in-place") for x in args): return [], False
        script = any(re.match(r"-[A-Za-z0-9]*[ef]", x) or x.startswith(("--expression", "--file")) for x in args)
        words = operands(args, {x for x in args if re.fullmatch(r"-[A-Za-z0-9]*[ef]|--expression|--file", x)})
        return words if script else words[1:], False
    if name == "dd": return [x[3:] for x in args if x.startswith("of=")], False
    if name == "curl": return after(args, "-o", "--output", "-D", "--dump-header", "-c", "--cookie-jar", "--output-dir", "--trace", "--trace-ascii", "--stderr") + (["."] if any(re.match(r"-[A-Za-z]*O|--remote-name", x) for x in args) else []), False
    if name == "wget": return after(args, "-O", "--output-document", "-P", "--directory-prefix", "-o", "--output-file") or ["."], False
    if name in ("tar", "bsdtar"):
        mode = next((x for i, x in enumerate(args) if re.match(r"-[A-Za-z]*[xcru]" if i else r"-?[A-Za-z]*[xcru]", x)), "--create" if "--create" in args else "")
        if "--extract" in args or "x" in mode: return after([x for x in args if x != mode or "C" in x], "-C", "--directory", "--cd") or ["."], False
        if not mode: return [], False
        return after(args if mode.startswith("-") else ["-" + mode, *args[1:]], "-f", "--file"), False
    if name == "unzip": return ([] if any(re.match(r"-[A-Za-z]*[lptvz]", x) for x in args) else after(args, "-d") or ["."]), False
    if name == "sort": return after(args, "-o", "--output"), False
    if name == "plutil": return ([] if {"-p", "-lint"} & set(args) else words + after(args, "-o")), False
    if name == "defaults": return (args[1:2] if args[:1] and args[0] in ("write", "delete", "import", "rename") else []), False
    return [], False


GIT_WRITES = {"checkout", "switch", "restore", "reset", "stash", "apply", "am", "merge", "pull", "rebase", "cherry-pick", "revert", "clean", "rm", "mv", "init"}


def patch_files(text): return re.findall(r"(?m)^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", text)


def code_changes(text, cwd, free):
    """Whether code that changes files names a protected place."""
    if not CHANGES.search(text): return None
    for x in re.findall(r"""["']([^"'\n]+)["']""", text):
        paths = resolve(x, cwd, {}) or []
        if ("/" in x or cwd and os.path.exists(os.path.join(cwd, x))) and not x.startswith("/.claude/projects"):
            for p in paths:
                why = protected(p, free)
                if why: return why
    return "Claude's settings or Rani's files" if mentioned(text) else None


def installs(words, cwd, known):
    """Whether this runs the template's installer for real. It replaces the guard, the mods and the status line."""
    for i, x in enumerate(words):
        if os.path.basename(x) != "install.py" or i and not any(re.match(r"python|uv$", os.path.basename(y)) for y in words[:i]) or i and "py_compile" in words[:i]: continue
        if {"--dry-run", "--check", "--doctor", "-h", "--help"} & set(words[i + 1:]): return False
        paths = resolve(x, cwd, known)
        return paths is None or any(os.path.exists(os.path.join(os.path.dirname(os.path.realpath(p)), "rani", "scripts", "guard.py")) for p in paths)
