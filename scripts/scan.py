#!/usr/bin/env python3
"""diadois scanner: collects verifiable facts about an existing project.

Standard library only, Python 3.8+. It never executes project code, never
touches the network, never writes inside the project and never prints the
value of a suspected secret.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter

VERSION = "0.1.0"

IGNORED_DIRS = {
    ".git", "node_modules", "vendor", "build", "dist", "out", "target", "bin",
    "obj", ".dart_tool", ".venv", "venv", "env", "__pycache__", ".next",
    ".nuxt", "coverage", ".gradle", ".idea", ".vscode", "Pods",
    ".pytest_cache", ".mypy_cache",
}

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".php": "PHP", ".dart": "Dart", ".cs": "C#",
    ".java": "Java", ".kt": "Kotlin", ".go": "Go", ".rs": "Rust",
    ".rb": "Ruby", ".swift": "Swift", ".c": "C", ".h": "C", ".cpp": "C++",
    ".hpp": "C++", ".pas": "Pascal/Delphi", ".dpr": "Pascal/Delphi",
    ".vb": "Visual Basic", ".html": "HTML", ".css": "CSS", ".scss": "CSS",
    ".vue": "Vue", ".svelte": "Svelte", ".sql": "SQL", ".sh": "Shell",
    ".ps1": "PowerShell",
}

# Languages that count as markup, not as program code.
MARKUP = {"HTML", "CSS"}

MAX_FILE_BYTES = 1_000_000
MAX_LIST = 40

FRAMEWORKS = {
    "npm": {
        "react": "React", "next": "Next.js", "vue": "Vue", "nuxt": "Nuxt",
        "@angular/core": "Angular", "svelte": "Svelte", "express": "Express",
        "fastify": "Fastify", "@nestjs/core": "NestJS", "vite": "Vite",
        "react-native": "React Native", "electron": "Electron",
        "tailwindcss": "Tailwind CSS", "typescript": "TypeScript",
    },
    "composer": {
        "laravel/framework": "Laravel", "symfony/framework-bundle": "Symfony",
        "slim/slim": "Slim", "livewire/livewire": "Livewire",
    },
    "python": {
        "django": "Django", "flask": "Flask", "fastapi": "FastAPI",
        "pytest": "pytest", "sqlalchemy": "SQLAlchemy", "pandas": "pandas",
    },
}

SECRET_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("hardcoded credential", re.compile(
        r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b"
        r"[\"']?\s*(?:=|:|=>)\s*[\"']([^\"'\s$<{]{8,})[\"']")),
]

PLACEHOLDER = re.compile(
    r"(?i)(example|sample|dummy|fake|test|changeme|change[_-]me|your[_-]|xxxx|\*{4}|placeholder|password)")

TODO_PATTERN = re.compile(r"(?://|#|/\*|<!--|\*|--)\s*\b(TODO|FIXME|HACK|XXX)\b[:\s-]*(.*)")

ENV_PATTERNS = [
    re.compile(r"process\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"process\.env\[[\"']([A-Z][A-Z0-9_]+)[\"']\]"),
    re.compile(r"import\.meta\.env\.([A-Z][A-Z0-9_]+)"),
    re.compile(r"os\.environ(?:\.get)?[\(\[]\s*[\"']([A-Z][A-Z0-9_]+)[\"']"),
    re.compile(r"os\.getenv\(\s*[\"']([A-Z][A-Z0-9_]+)[\"']"),
    re.compile(r"\benv\(\s*[\"']([A-Z][A-Z0-9_]+)[\"']"),
    re.compile(r"Environment\.GetEnvironmentVariable\(\s*\"([A-Z][A-Z0-9_]+)\""),
]

BUILTIN_ENV = {"NODE_ENV", "PATH", "HOME", "DEV", "PROD", "MODE", "BASE_URL"}


def git(root, *args):
    """Runs a read-only git command with hooks that could execute code disabled."""
    try:
        done = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
             "-c", "core.quotePath=false", "-c", "log.showSignature=false",
             "-C", root, *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def list_files(root):
    """Returns (relative paths, set of git-tracked paths or None)."""
    tracked = None
    listing = git(root, "ls-files", "-z")
    if listing is not None:
        tracked = {p for p in listing.split("\0") if p}

    found = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED_DIRS
                         and not os.path.islink(os.path.join(folder, d)))
        for name in sorted(names):
            path = os.path.join(folder, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            found.append(os.path.relpath(path, root).replace(os.sep, "/"))

    if tracked:
        # Keep tracked files plus new ones that git does not ignore.
        others = git(root, "ls-files", "-z", "--others", "--exclude-standard") or ""
        visible = tracked | {p for p in others.split("\0") if p}
        # .env files matter for the report even when ignored.
        found = [p for p in found if p in visible or os.path.basename(p).startswith(".env")]
    return found, tracked


def read_text(root, rel):
    path = os.path.join(root, rel)
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return None
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError:
        return None
    if b"\0" in raw[:4096]:
        return None
    return raw.decode("utf-8", errors="replace")


def load_json(root, rel):
    text = read_text(root, rel)
    if text is None:
        return {}
    try:
        data = json.loads(text.lstrip("﻿"))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def as_dict(value):
    return value if isinstance(value, dict) else {}


def detect_stack(root, files):
    """Finds manifests, frameworks and run/test/build commands with their source."""
    manifests, frameworks, commands = [], set(), []

    def add(kind, command, source):
        entry = {"kind": kind, "command": command, "source": source}
        if entry not in commands:
            commands.append(entry)

    for rel in files:
        if rel.count("/") > 2:
            continue
        name = os.path.basename(rel)
        folder = os.path.dirname(rel)
        prefix = "cd %s && " % folder if folder else ""

        if name == "package.json":
            manifests.append(rel)
            data = load_json(root, rel)
            deps = {**as_dict(data.get("dependencies")), **as_dict(data.get("devDependencies"))}
            frameworks.update(v for k, v in FRAMEWORKS["npm"].items() if k in deps)
            runner = "npm"
            siblings = {os.path.basename(f) for f in files if os.path.dirname(f) == folder}
            if "pnpm-lock.yaml" in siblings:
                runner = "pnpm"
            elif "yarn.lock" in siblings:
                runner = "yarn"
            add("install", prefix + runner + " install", rel)
            scripts = as_dict(data.get("scripts"))
            for script, kind in (("dev", "run"), ("start", "run"), ("test", "test"),
                                 ("build", "build"), ("lint", "lint")):
                if script in scripts and "no test specified" not in str(scripts[script]):
                    add(kind, "%s%s run %s" % (prefix, runner, script), rel)
        elif name == "composer.json":
            manifests.append(rel)
            data = load_json(root, rel)
            deps = {**as_dict(data.get("require")), **as_dict(data.get("require-dev"))}
            frameworks.update(v for k, v in FRAMEWORKS["composer"].items() if k in deps)
            add("install", prefix + "composer install", rel)
            if "laravel/framework" in deps:
                add("run", prefix + "php artisan serve", rel)
                add("test", prefix + "php artisan test", rel)
            elif "phpunit/phpunit" in deps:
                add("test", prefix + "vendor/bin/phpunit", rel)
        elif name == "pubspec.yaml":
            manifests.append(rel)
            text = read_text(root, rel) or ""
            if re.search(r"sdk:\s*flutter", text):
                frameworks.add("Flutter")
                add("install", prefix + "flutter pub get", rel)
                add("run", prefix + "flutter run", rel)
                add("test", prefix + "flutter test", rel)
                add("lint", prefix + "flutter analyze", rel)
            else:
                add("install", prefix + "dart pub get", rel)
                add("test", prefix + "dart test", rel)
        elif name in ("requirements.txt", "pyproject.toml", "Pipfile"):
            manifests.append(rel)
            text = (read_text(root, rel) or "").lower()
            for package, label in FRAMEWORKS["python"].items():
                if re.search(r"(?m)(^|[\"'\s])%s([\"'\s\[<>=~!;]|$)" % re.escape(package), text):
                    frameworks.add(label)
            if name == "requirements.txt":
                add("install", "pip install -r " + rel, rel)
            if "pytest" in text:
                add("test", prefix + "pytest", rel)
        elif name == "manage.py":
            add("run", prefix + "python manage.py runserver", rel)
            add("test", prefix + "python manage.py test", rel)
        elif name.endswith((".csproj", ".sln")):
            manifests.append(rel)
            text = read_text(root, rel) or ""
            if "Microsoft.NET.Sdk.Web" in text:
                frameworks.add("ASP.NET Core")
            if name.endswith(".csproj"):
                add("build", "dotnet build " + rel, rel)
        elif name == "go.mod":
            manifests.append(rel)
            add("build", prefix + "go build ./...", rel)
            add("test", prefix + "go test ./...", rel)
        elif name == "Cargo.toml":
            manifests.append(rel)
            add("build", prefix + "cargo build", rel)
            add("test", prefix + "cargo test", rel)
        elif name == "pom.xml":
            manifests.append(rel)
            add("build", prefix + "mvn package", rel)
            add("test", prefix + "mvn test", rel)
        elif name in ("build.gradle", "build.gradle.kts"):
            manifests.append(rel)
            add("build", prefix + "gradle build", rel)
        elif name in ("Gemfile",):
            manifests.append(rel)
            add("install", prefix + "bundle install", rel)
        elif name == "Makefile":
            manifests.append(rel)
            text = read_text(root, rel) or ""
            for target in re.findall(r"(?m)^(run|test|build|lint|install)\s*:(?!=)", text):
                add(target, prefix + "make " + target, rel)
        elif name in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yaml"):
            manifests.append(rel)
            frameworks.add("Docker")

    return manifests, sorted(frameworks), commands


def is_test_file(rel):
    name = os.path.basename(rel)
    parts = rel.lower().split("/")[:-1]
    if os.path.splitext(name)[1] not in LANGUAGES:
        return False
    if any(p in ("test", "tests", "__tests__", "spec") or p.endswith(".tests") for p in parts):
        return True
    return bool(re.search(r"(^test_.+\.py$)|(_test\.(py|go|dart)$)|(\.(test|spec)\.[jt]sx?$)"
                          r"|([a-z0-9]Tests?\.(cs|java|kt|php)$)", name))


def entry_points(files):
    known = {
        "main.py", "app.py", "manage.py", "__main__.py", "index.js", "index.ts",
        "main.js", "main.ts", "main.tsx", "main.jsx", "server.js", "server.ts",
        "app.js", "app.ts", "index.php", "artisan", "main.dart", "Program.cs",
        "main.go", "main.rs", "index.html",
    }
    hits = [f for f in files if os.path.basename(f) in known and f.count("/") <= 2
            and not is_test_file(f)]
    return sorted(hits, key=lambda f: (f.count("/"), f))[:15]


def looks_like_secret(label, match):
    if label != "hardcoded credential":
        return True
    value = match.group(1)
    if PLACEHOLDER.search(value):
        return False
    # Real credentials usually mix letters with digits or symbols.
    return bool(re.search(r"[A-Za-z]", value) and re.search(r"[^A-Za-z_\-.]", value))


def redact(text):
    for _, pattern in SECRET_PATTERNS:
        text = pattern.sub("[redacted]", text)
    return re.sub(r"[A-Za-z0-9+/_\-]{24,}", "[redacted]", text)


def inside_string(line, position):
    """True when an odd number of quotes comes before the position."""
    before = line[:position]
    return before.count('"') % 2 == 1 or before.count("'") % 2 == 1


def scan_contents(root, files, tracked):
    languages = Counter()
    lines_by_language = Counter()
    todos, secrets, large = [], [], []
    env_used = {}
    test_files = []

    for rel in files:
        name = os.path.basename(rel)
        extension = os.path.splitext(name)[1].lower()
        language = LANGUAGES.get(extension)
        try:
            size = os.path.getsize(os.path.join(root, rel))
        except OSError:
            continue
        if size > MAX_FILE_BYTES:
            large.append({"file": rel, "bytes": size})

        if re.match(r"^\.env(\..+)?$", name) and not re.search(r"(example|sample|template|dist)", name):
            committed = tracked is not None and rel in tracked
            if committed:
                secrets.append({"file": rel, "line": None, "type": "committed .env file"})
            continue

        text = read_text(root, rel)
        if text is None:
            continue
        if is_test_file(rel):
            test_files.append(rel)
        if language:
            languages[language] += 1
            lines_by_language[language] += text.count("\n") + (0 if text.endswith("\n") or not text else 1)

        minified = ".min." in name
        for number, line in enumerate(text.splitlines(), 1):
            if len(line) > 2000:
                continue
            for label, pattern in SECRET_PATTERNS:
                match = pattern.search(line)
                if match and looks_like_secret(label, match) and not is_test_file(rel):
                    secrets.append({"file": rel, "line": number, "type": label})
                    break
            if not language or minified:
                continue
            todo = TODO_PATTERN.search(line)
            if todo and not inside_string(line, todo.start()):
                note = redact(todo.group(2).strip().rstrip("*/->").strip())[:140]
                todos.append({"file": rel, "line": number, "tag": todo.group(1), "text": note})
            if is_test_file(rel):
                continue
            for pattern in ENV_PATTERNS:
                for variable in pattern.findall(line):
                    if variable not in BUILTIN_ENV:
                        env_used.setdefault(variable, "%s:%d" % (rel, number))

    return {
        "languages": [
            {"name": name, "files": count, "lines": lines_by_language[name]}
            for name, count in sorted(languages.items(),
                                      key=lambda kv: (kv[0] in MARKUP, -lines_by_language[kv[0]], kv[0]))
        ],
        "todos": todos,
        "secrets": secrets,
        "large_files": large,
        "env_used": env_used,
        "test_files": test_files,
    }


def documented_env(root, files):
    names = set()
    for rel in files:
        base = os.path.basename(rel)
        if base.startswith(".env") and re.search(r"(example|sample|template|dist)", base):
            text = read_text(root, rel) or ""
            names.update(re.findall(r"(?m)^\s*#?\s*(?:export\s+)?([A-Z][A-Z0-9_]+)\s*=", text))
    return names


def git_facts(root):
    count = git(root, "rev-list", "--count", "HEAD")
    if count is None:
        return None
    shallow = (git(root, "rev-parse", "--is-shallow-repository") or "").strip() == "true"
    last = (git(root, "log", "-1", "--format=%cs") or "").strip()
    log = git(root, "log", "-200", "--name-only", "--format=", "--no-renames") or ""
    churn = Counter(line for line in log.splitlines()
                    if line and os.path.isfile(os.path.join(root, line)))
    return {
        "commits": int(count.strip() or 0),
        "shallow": shallow,
        "last_commit": last,
        "hot_files": [{"file": f, "changes": n} for f, n in churn.most_common(10) if n > 1],
    }


def health(report):
    """Weighted checklist. Every check carries the evidence behind its result."""
    files = report["_files"]
    lower = {f.lower() for f in files}
    code_files = sum(l["files"] for l in report["languages"] if l["name"] not in MARKUP)

    readme = next((f for f in files if re.match(r"(?i)^readme(\.[a-z]+)?$", f)), None)
    readme_chars = len(report["_readme"])
    ci = [f for f in files if f.startswith(".github/workflows/") or f in
          (".gitlab-ci.yml", "azure-pipelines.yml", "bitbucket-pipelines.yml", ".circleci/config.yml")]
    tests = report["tests"]["files"]
    missing_env = report["env"]["undocumented"]
    kinds = {c["kind"] for c in report["commands"]}

    checks = []

    def check(key, weight, ratio, evidence, fix):
        checks.append({"id": key, "weight": weight, "points": round(weight * ratio),
                       "status": "ok" if ratio >= 1 else ("warn" if ratio > 0 else "fail"),
                       "evidence": evidence, "fix": "" if ratio >= 1 else fix})

    check("readme", 15, 0 if not readme else (1 if readme_chars >= 600 else 0.5),
          "%s, %d characters" % (readme, readme_chars) if readme else "no README",
          "Write a README that says what it is and how to run it")
    check("license", 5, 1 if any(re.match(r"(license|licence|copying)(\.|$)", f) for f in lower) else 0,
          "license file looked for at the root", "Add a LICENSE file")
    check("gitignore", 5, 1 if ".gitignore" in lower else 0, ".gitignore at the root",
          "Add a .gitignore")
    if code_files:
        ratio = 0 if not tests else min(1.0, 0.4 + (len(tests) / code_files) * 3)
        check("tests", 20, ratio, "%d test files for %d code files" % (len(tests), code_files),
              "Add tests for the main flow")
    if code_files:
        check("ci", 10, 1 if ci else 0, ", ".join(ci[:3]) or "no CI configuration",
              "Add a CI workflow that runs the tests")
        check("commands", 10, (("test" in kinds) + bool(kinds & {"run", "build"})) / 2,
              "detected: " + (", ".join(sorted(kinds)) or "none"),
              "Declare run and test commands in the manifest")
    check("secrets", 20, 0 if report["secrets"] else 1,
          "%d possible secrets" % len(report["secrets"]),
          "Rotate the credential, then remove it from the code and the history")
    check("env", 5, 0 if missing_env else 1,
          "%d variables used but not in an example file" % len(missing_env),
          "List them in .env.example")
    todo_count = len(report["todos"])
    check("todos", 5, 1 if todo_count <= 10 else (0.5 if todo_count <= 40 else 0),
          "%d TODO/FIXME notes" % todo_count, "Turn the important ones into tasks")
    check("ai_context", 5, 1 if "claude.md" in lower else 0, "CLAUDE.md at the root",
          "Run /diadois:docs to create CLAUDE.md")

    total = sum(c["weight"] for c in checks)
    score = round(100 * sum(c["points"] for c in checks) / total)
    if report["secrets"]:
        score = min(score, 59)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "E"
    return {"score": score, "grade": grade, "checks": checks}


def scan(root):
    root = os.path.abspath(root)
    files, tracked = list_files(root)
    manifests, frameworks, commands = detect_stack(root, files)
    content = scan_contents(root, files, tracked)
    documented = documented_env(root, files)
    undocumented = [{"name": k, "first_use": v} for k, v in sorted(content["env_used"].items())
                    if k not in documented]
    readme = next((f for f in files if re.match(r"(?i)^readme(\.[a-z]+)?$", f)), None)

    report = {
        "scanner": VERSION,
        "project": os.path.basename(root),
        "file_count": len(files),
        "languages": content["languages"],
        "frameworks": frameworks,
        "manifests": manifests,
        "commands": commands,
        "entry_points": entry_points(files),
        "top_folders": [{"folder": f, "files": n} for f, n in Counter(
            p.split("/")[0] for p in files if "/" in p).most_common(15)],
        "tests": {"count": len(content["test_files"]), "files": content["test_files"]},
        "docs": [f for f in files if f.lower().endswith(".md")][:MAX_LIST],
        "env": {"used": sorted(content["env_used"]), "undocumented": undocumented},
        "todos": content["todos"],
        "secrets": content["secrets"],
        "large_files": content["large_files"],
        "git": git_facts(root),
        "_files": files,
        "_readme": (read_text(root, readme) or "") if readme else "",
    }
    report["health"] = health(report)
    del report["_files"], report["_readme"]

    report["totals"] = {"todos": len(report["todos"]), "secrets": len(report["secrets"])}
    report["todos"] = report["todos"][:MAX_LIST]
    report["secrets"] = report["secrets"][:MAX_LIST]
    report["large_files"] = report["large_files"][:MAX_LIST]
    report["tests"]["files"] = report["tests"]["files"][:MAX_LIST]
    return report


def to_markdown(report):
    out = ["# diadois scan: %s" % report["project"], ""]
    h = report["health"]
    out += ["**Health: %d/100 (grade %s)**" % (h["score"], h["grade"]), "",
            "| Check | Result | Points | Evidence | Fix |", "|---|---|---|---|---|"]
    for c in h["checks"]:
        out.append("| %s | %s | %d/%d | %s | %s |" % (
            c["id"], c["status"], c["points"], c["weight"],
            c["evidence"].replace("|", "\\|"), c["fix"]))
    out += ["", "## Stack", "",
            "- Files: %d" % report["file_count"],
            "- Languages: " + (", ".join("%s (%d files, %d lines)" % (
                l["name"], l["files"], l["lines"]) for l in report["languages"]) or "none detected"),
            "- Frameworks: " + (", ".join(report["frameworks"]) or "none detected"),
            "- Entry points: " + (", ".join(report["entry_points"]) or "none detected"),
            "", "## Commands", ""]
    out += ["- %s: `%s` (from %s)" % (c["kind"], c["command"], c["source"])
            for c in report["commands"]] or ["- none detected"]
    if report["secrets"]:
        out += ["", "## Possible secrets (values never shown)", ""]
        out += ["- %s%s: %s" % (s["file"], ":%d" % s["line"] if s["line"] else "", s["type"])
                for s in report["secrets"]]
    if report["env"]["undocumented"]:
        out += ["", "## Undocumented environment variables", ""]
        out += ["- %s (%s)" % (e["name"], e["first_use"]) for e in report["env"]["undocumented"]]
    if report["todos"]:
        out += ["", "## TODO notes (%d total)" % report["totals"]["todos"], ""]
        out += ["- %s:%d %s %s" % (t["file"], t["line"], t["tag"], t["text"]) for t in report["todos"]]
    if report["git"] and report["git"]["hot_files"]:
        out += ["", "## Most changed files", ""]
        out += ["- %s (%d changes)" % (f["file"], f["changes"]) for f in report["git"]["hot_files"]]
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect facts about an existing project.")
    parser.add_argument("--root", default=".", help="project folder (default: current)")
    parser.add_argument("--format", choices=("json", "md"), default="json")
    parser.add_argument("--fail-under", type=int, metavar="N",
                        help="exit with code 1 when the health score is below N (for CI)")
    args = parser.parse_args(argv)
    if not os.path.isdir(args.root):
        print("not a folder: %s" % args.root, file=sys.stderr)
        return 2
    report = scan(args.root)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.format == "md":
        sys.stdout.write(to_markdown(report))
    else:
        json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
        sys.stdout.write("\n")
    if args.fail_under is not None and report["health"]["score"] < args.fail_under:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
