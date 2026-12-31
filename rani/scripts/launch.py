"""What other programs start: commands inside code, requests that code sends, and database migrations. Used by guard.py."""
import os, re

# Code that starts a program. What follows is its command, as one text or as a list of words.
STARTS = re.compile(r"\bos\.(?:system|popen)|\bsubprocess\.\w+|\bPopen|\bcheck_(?:output|call)|\bgetoutput|\bexec(?:File)?(?:Sync)?\b|\bspawn(?:Sync)?\b|\bsystem\b|\bshell_exec|\bpassthru|\bpopen\w*|\bdo\s+shell\s+script|\bexeca\w*|\$(?=`)")
TEXT = re.compile(r"""[\s,(\[]*(?:[frbu]{1,2}(?=["']))?(?:"((?:[^"\\\n]|\\.)*)"|'((?:[^'\\\n]|\\.)*)'|`((?:[^`\\]|\\.)*)`)""", re.S)
SENDS = re.compile(r"\b(?:requests|httpx|axios|got|ky|superagent|Net::HTTP)\.(?:post|put|patch|delete|post_form)\s*(?=\()|\b(?:requests|httpx)\.request\s*(?=\()|\b(?:urlopen|Request|fetch|axios)\s*(?=\()|\bsmtplib\.SMTP\w*\s*(?=\()")
WRITES = re.compile(r"""\bdata\s*=|\bmethod["']?\s*[:=]\s*["'](?!GET|HEAD|OPTIONS)[A-Za-z]|^\(\s*["'](?:POST|PUT|PATCH|DELETE)""", re.I)

# Programs worth a look when another program is told to run them.
OUTBOUND = {"git", "gh", "glab", "npm", "pnpm", "yarn", "npx", "ssh", "scp", "sftp", "rsync", "rclone", "curl", "wget", "mattermost", "docker", "podman", "twine", "cargo", "sendmail", "sh", "bash", "zsh", "rails", "rake", "prisma",
            "kubectl", "helm", "terraform", "tofu", "pulumi", "aws", "gcloud", "vercel", "netlify", "wrangler", "firebase", "flyctl", "railway", "heroku", "supabase", "doctl", "ansible-playbook", "kamal",
            "hc", "herdr-app", "claude", "codex", "droid", "agy"}
INSTALLERS = {"brew", "apt", "apt-get", "yum", "dnf", "apk", "pacman", "port", "pip", "pip3", "pipx", "conda", "asdf", "snap", "nix-env", "choco", "winget"}
RUNNERS = {"uv": "run", "poetry": "run", "pipenv": "run", "pdm": "run", "rye": "run", "hatch": "run", "conda": "run", "bundle": "exec"}
PROSE = {"-m", "--message", "--title", "--body", "--description", "--text", "-t", "--comment", "--notes", "--subject", "--name"}

TEST_ENV = {"rails": ("RAILS_ENV", "RACK_ENV"), "rake": ("RAILS_ENV", "RACK_ENV"), "mix": ("MIX_ENV",), "knex": ("NODE_ENV",), "sequelize": ("NODE_ENV",), "sequelize-cli": ("NODE_ENV",), "artisan": ("APP_ENV",)}
MIGRATE = {"prisma": r"migrate (?:deploy|reset|resolve)|db (?:push|execute)", "rails": r"db:(?:migrate(?!:status)|rollback|forward|reset|drop|schema:load)", "rake": r"db:(?:migrate(?!:status)|rollback|forward|reset|drop|schema:load)",
           "django-admin": r"migrate\b", "manage.py": r"migrate\b", "artisan": r"migrate(?!:status)", "flask": r"db (?:upgrade|downgrade)", "alembic": r"upgrade|downgrade|stamp", "knex": r"migrate:(?:latest|up|down|rollback)",
           "sequelize": r"db:migrate(?!:status)", "sequelize-cli": r"db:migrate(?!:status)", "typeorm": r"migration:(?:run|revert)", "drizzle-kit": r"push|migrate", "flyway": r"migrate|clean|undo|repair", "liquibase": r"update|rollback",
           "goose": r"(?:.* )?(?:up|down|reset)", "dbmate": r"up|migrate|down|rollback|drop", "atlas": r"(?:migrate|schema) apply", "mix": r"ecto\.(?:migrate|rollback|reset|drop)", "diesel": r"migration (?:run|revert|redo)", "sqlx": r"migrate (?:run|revert)"}


def migration(words, env):
    """Whether this changes a database's structure. Not for a test environment."""
    if {"--help", "-h"} & set(words[-1:]) and not words[-2].startswith("-"): return False
    for i, x in enumerate(words[:3]):
        rule = MIGRATE.get(os.path.basename(x))
        if rule and (not i or re.match(r"python|php|ruby", os.path.basename(words[0]))):
            names = TEST_ENV.get(os.path.basename(x), ())
            chosen = next((env[k] for k in names if env.get(k)), None)  # the program takes the first one that is set
            if chosen == "test" and not any(y in ("-e", "--env", "--environment") or y.partition("=")[0] in (*names, "--env", "--environment") for y in words[i + 1:]): return False
            spots = [k for k in range(i + 1, len(words)) if not words[k].startswith("-")]
            for n, k in enumerate(spots):  # the word after an option may be its value, so what follows counts too
                if re.match(rule, " ".join(words[j] for j in spots[n:])): return True
                if not words[k - 1].startswith("-") or "=" in words[k - 1]: break
            return False
    return False


def uncommented(text): return re.sub(r"(?m)^\s*(?:#|//).*$", "", text)


def commands(text):
    """The commands that code starts, each a text for the shell or a list of words."""
    for m in STARTS.finditer(uncommented(text)):
        rest, found = m.string[m.end():m.end() + 2000], []
        many = bool(re.match(r"\s*\(?\s*\[", rest))
        while True:
            t = TEXT.match(rest)
            if not t: break
            found.append(re.sub(r"\\(.)", r"\1", next(x for x in t.groups() if x is not None))); rest = rest[t.end():]
            if not re.match(r"\s*,", rest): break
        if found: yield found if many or len(found) > 1 else found[0]


def call(text, start):
    """The part between a call's brackets."""
    depth, i = 0, start
    while i < min(len(text), start + 3000):
        depth += {"(": 1, ")": -1}.get(text[i], 0); i += 1
        if not depth: break
    return text[start:i]


def arguments(inner):
    """The arguments of a call, split at its own commas only."""
    out, depth, quote, start, i = [], 0, "", 1, 1
    while i < len(inner):
        c = inner[i]
        if quote:
            if c == "\\": i += 1
            elif c == quote: quote = ""
        elif c in "\"'`": quote = c
        elif c in "([{": depth += 1
        elif c in ")]}" and depth: depth -= 1
        elif c == "," and not depth or c in ")]}": out.append(inner[start:i].strip()); start = i + 1
        i += 1
    return [x for x in out if x]


def requests(text, local, known_only):
    """Whether code sends data to another computer. With known_only an address that can't be read is let through."""
    text = uncommented(text)
    for m in SENDS.finditer(text):
        inner, mail = call(text, m.end()), "SMTP" in m[0]
        if re.match(r"(?:requests|httpx)\.request|urlopen|Request|fetch|axios\s*$", m[0]) and not WRITES.search(inner): continue
        # Only the address itself counts, never one in another argument: the first argument, the second of .request(), or url=.
        own = arguments(inner)
        if own and own[0].startswith("{"): own = arguments(own[0])  # axios({url: ...})
        named = [re.sub(r"""^["']?url["']?\s*[=:]\s*""", "", x) for x in own if re.match(r"""(?:url|"url"|'url')\s*[=:](?!=)""", x)]
        plain = [x for x in own if not re.match(r"""(?:\w+|"\w+"|'\w+')\s*[=:](?!=)""", x)][m[0].rstrip().endswith(".request"):]
        for word in [*plain[:1], *named] or [""]:  # which one wins differs per library, so each has to be fine
            found = addresses(word, text, mail)
            if any(x and (not local.match(x) or "@" in x) for x in found) or not known_only and (not found or None in found): return True
    return False


def addresses(word, text, mail):
    """The addresses that one argument may stand for: written there, or given to the variable it names. None for a part that can't be read."""
    places = [word]
    if re.fullmatch(r"[A-Za-z_]\w*", word): places = [next(iter(arguments("(" + m[1] + ")")), "") for m in re.finditer(rf"""(?<![\w.]){word}\s*=(?!=)\s*([^\n;]*)""", text)]
    out = []
    for x in places:
        texts = [next(y for y in m.groups() if y is not None) for m in re.finditer(r"""\"([^"\n]*)\"|'([^'\n]*)'|`([^`]*)`""", x)]
        texts = texts[:1] if mail else [y for y in texts if re.match(r"(?i)https?://", y)]
        out += texts if texts and re.match(r"""[frbu]{0,2}["'`]""", x) else [*texts, None]
    return out
