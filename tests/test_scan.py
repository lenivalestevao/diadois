import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import scan  # noqa: E402

# Built at runtime so this file never contains something shaped like a real key.
FAKE_AWS = "AKIA" + "Q" * 16


class ScanTestCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.email=t@t.invalid",
                        "-c", "user.name=t", "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True)

    def check(self, report, key):
        return next(c for c in report["health"]["checks"] if c["id"] == key)


class StackTests(ScanTestCase):
    def test_node_project(self):
        self.write("package.json", json.dumps({
            "scripts": {"dev": "vite", "test": "vitest", "build": "vite build"},
            "dependencies": {"react": "^18"}, "devDependencies": {"vite": "^5"}}))
        self.write("src/main.tsx", "export {}\n")
        report = scan.scan(self.root)
        self.assertEqual(report["frameworks"], ["React", "Vite"])
        self.assertIn("src/main.tsx", report["entry_points"])
        commands = {c["command"] for c in report["commands"]}
        self.assertTrue({"npm install", "npm run dev", "npm run test"} <= commands)

    def test_default_npm_test_script_is_ignored(self):
        self.write("package.json", json.dumps(
            {"scripts": {"test": "echo \"Error: no test specified\" && exit 1"}}))
        kinds = {c["kind"] for c in scan.scan(self.root)["commands"]}
        self.assertNotIn("test", kinds)

    def test_flutter_project(self):
        self.write("pubspec.yaml", "dependencies:\n  flutter:\n    sdk: flutter\n")
        self.write("lib/main.dart", "void main() {}\n")
        self.write("test/widget_test.dart", "void main() {}\n")
        report = scan.scan(self.root)
        self.assertIn("Flutter", report["frameworks"])
        self.assertEqual(report["tests"]["count"], 1)

    def test_laravel_project(self):
        self.write("composer.json", json.dumps({"require": {"laravel/framework": "^11"}}))
        report = scan.scan(self.root)
        self.assertIn("Laravel", report["frameworks"])
        self.assertIn("php artisan test", {c["command"] for c in report["commands"]})

    def test_broken_manifest_does_not_crash(self):
        self.write("package.json", "{not json")
        self.write("composer.json", "[1, 2]")
        self.assertEqual(scan.scan(self.root)["frameworks"], [])

    def test_ignored_folders(self):
        self.write("node_modules/x/index.js", "// TODO: not mine\n")
        self.write("index.js", "console.log(1)\n")
        report = scan.scan(self.root)
        self.assertEqual(report["file_count"], 1)
        self.assertEqual(report["todos"], [])


class SafetyTests(ScanTestCase):
    def test_secret_is_reported_without_its_value(self):
        self.write("config.py", "KEY = '%s'\n" % FAKE_AWS)
        report = scan.scan(self.root)
        self.assertEqual(report["secrets"][0]["line"], 1)
        self.assertNotIn(FAKE_AWS, json.dumps(report))
        self.assertNotIn(FAKE_AWS, scan.to_markdown(report))
        self.assertLessEqual(report["health"]["score"], 59)

    def test_secret_inside_todo_is_redacted(self):
        self.write("a.py", "# TODO: remove %s\n" % FAKE_AWS)
        self.assertNotIn(FAKE_AWS, json.dumps(scan.scan(self.root)))

    def test_placeholders_and_variables_are_not_secrets(self):
        self.write("a.py", "password = 'changeme123'\napi_key = '${API_KEY}'\n"
                           "secret = 'your-secret-here'\npassword = 'password_confirmation'\n")
        self.assertEqual(scan.scan(self.root)["secrets"], [])

    def test_committed_env_file_is_flagged_and_never_read_out(self):
        self.write(".env", "TOKEN=zzz-private-value-123\n")
        self.git("init", "-q")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "x")
        report = scan.scan(self.root)
        self.assertEqual(report["secrets"][0]["type"], "committed .env file")
        self.assertNotIn("zzz-private-value", json.dumps(report))

    def test_ignored_env_file_is_fine(self):
        self.write(".gitignore", ".env\n")
        self.write(".env", "TOKEN=abc\n")
        self.git("init", "-q")
        self.git("add", ".gitignore")
        self.git("commit", "-qm", "x")
        self.assertEqual(scan.scan(self.root)["secrets"], [])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "needs symlinks")
    def test_symlinks_are_not_followed(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        with open(os.path.join(outside, "x.py"), "w") as handle:
            handle.write("# TODO: outside\n")
        os.symlink(outside, os.path.join(self.root, "link"))
        os.symlink(os.path.join(outside, "x.py"), os.path.join(self.root, "x.py"))
        self.assertEqual(scan.scan(self.root)["file_count"], 0)

    def test_scan_writes_nothing(self):
        self.write("a.py", "print(1)\n")
        before = sorted(os.listdir(self.root))
        scan.scan(self.root)
        self.assertEqual(sorted(os.listdir(self.root)), before)


class HealthTests(ScanTestCase):
    def test_env_variables_must_be_documented(self):
        self.write("a.js", "const a = process.env.API_URL, b = process.env.DB_HOST\n")
        self.write(".env.example", "API_URL=\n")
        report = scan.scan(self.root)
        self.assertEqual([e["name"] for e in report["env"]["undocumented"]], ["DB_HOST"])
        self.assertEqual(self.check(report, "env")["status"], "fail")

    def test_test_files_do_not_require_env_documentation(self):
        self.write("tests/a.test.js", "process.env.ONLY_IN_TESTS\n")
        self.assertEqual(scan.scan(self.root)["env"]["undocumented"], [])

    def test_todo_inside_a_string_is_ignored(self):
        self.write("a.py", 'label = "## TODO notes"\nx = 1  # TODO: real one\n')
        self.assertEqual([t["line"] for t in scan.scan(self.root)["todos"]], [2])

    def test_project_without_code_skips_code_checks(self):
        self.write("README.md", "# Docs only\n")
        ids = {c["id"] for c in scan.scan(self.root)["health"]["checks"]}
        self.assertFalse(ids & {"tests", "ci", "commands"})

    def test_complete_project_scores_high(self):
        self.write("README.md", "# App\n" + "How to run it. " * 50)
        self.write("LICENSE", "MIT\n")
        self.write("CLAUDE.md", "# Notes\n")
        self.write(".gitignore", "build/\n")
        self.write(".github/workflows/ci.yml", "name: ci\n")
        self.write("package.json", json.dumps({"scripts": {"start": "node .", "test": "node --test"}}))
        self.write("index.js", "module.exports = 1\n")
        self.write("test/index.test.js", "require('..')\n")
        health = scan.scan(self.root)["health"]
        self.assertEqual((health["score"], health["grade"]), (100, "A"))

    def test_empty_folder(self):
        report = scan.scan(self.root)
        self.assertEqual(report["file_count"], 0)
        self.assertLess(report["health"]["score"], 60)

    def test_git_history(self):
        self.write("a.py", "x = 1\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "one")
        self.write("a.py", "x = 2\n")
        self.git("commit", "-qam", "two")
        facts = scan.scan(self.root)["git"]
        self.assertEqual(facts["commits"], 2)
        self.assertEqual(facts["hot_files"], [{"file": "a.py", "changes": 2}])

    def test_fail_under_exit_code(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(scan.main(["--root", self.root, "--fail-under", "90"]), 1)
            self.assertEqual(scan.main(["--root", self.root, "--fail-under", "0"]), 0)


if __name__ == "__main__":
    unittest.main()
