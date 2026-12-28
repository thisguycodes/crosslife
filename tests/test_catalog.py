"""Changes a catalog branch in a local repository, many jobs at a time."""

import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "catalog.py"

# Stands in for GitHub: pull requests are open when open/<number> exists, releases are files.
GH = """#!/bin/sh
cd "$FAKE_GITHUB"
case "$1 $2" in
  "release list") ls releases ;;
  "release delete") rm "releases/$3" ;;
  "api repos/"*) if [ -e "open/${2##*/}" ]; then echo open; else echo closed; fi ;;
  *) exit 1 ;;
esac
"""


def entry(name, run):
    return {"name": name, "title": name.title(), "version": f"0.2.{run}", "base": f"https://example.test/{name}/{run}/"}


class Catalog(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.remote = self.root / "remote.git"
        self.git("init", "--quiet", "--bare", str(self.remote))
        self.github = self.root / "github"
        for name in ("open", "releases", "bin"):
            (self.github / name).mkdir(parents=True)
        (self.github / "bin" / "gh").write_text(GH)
        (self.github / "bin" / "gh").chmod(0o755)
        self.jobs = 0

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    def start(self, *args, entries=()):
        """One job, in its own checkout."""
        self.jobs += 1
        work = self.root / f"job-{self.jobs}"
        self.git("init", "--quiet", str(work))
        self.git("remote", "add", "origin", str(self.remote), cwd=work)
        (work / "entries.json").write_text(json.dumps(entries))
        env = {**os.environ, "FAKE_GITHUB": str(self.github), "GITHUB_REPOSITORY": "a/b",
               "PATH": f"{self.github / 'bin'}:{os.environ['PATH']}"}
        return subprocess.Popen([sys.executable, str(SCRIPT), *args], cwd=work, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def publish(self, *entries):
        return self.start("publish", "entries.json", entries=entries)

    def finish(self, *jobs):
        for job in jobs:
            output = job.communicate(timeout=60)[0]
            self.assertEqual(job.returncode, 0, output)

    def pull(self, number, is_open, *runs):
        path = self.github / "open" / str(number)
        path.touch() if is_open else path.unlink(missing_ok=True)
        for run in runs:
            (self.github / "releases" / f"v0.2.16-pr{number}.{run}").touch()

    def plugins(self, name="catalog.json"):
        return json.loads(self.git("show", f"catalog:{name}", cwd=self.remote))["plugins"]

    def catalog(self):
        # The two smaller lists always hold the same apps between them, in the same order.
        self.assertEqual(self.plugins("releases.json") + self.plugins("test-builds.json"), self.plugins())
        return {plugin["name"]: plugin["version"] for plugin in self.plugins()}

    def releases(self):
        return sorted(path.name for path in (self.github / "releases").iterdir())

    def test_only_its_own_entries_change(self):
        self.finish(self.publish(entry("crosslife-pr-9", 3)))
        self.finish(self.publish(entry("crosslife", 4), entry("crosslife-updates", 1)))
        self.finish(self.publish(entry("crosslife-pr-10", 5)))
        self.assertEqual([plugin["name"] for plugin in self.plugins()],
                         ["crosslife", "crosslife-updates", "crosslife-pr-10", "crosslife-pr-9"])
        self.assertEqual([plugin["name"] for plugin in self.plugins("releases.json")],
                         ["crosslife", "crosslife-updates"])
        self.assertEqual([plugin["name"] for plugin in self.plugins("test-builds.json")],
                         ["crosslife-pr-10", "crosslife-pr-9"])
        self.assertEqual(self.git("rev-list", "--count", "catalog", cwd=self.remote).strip(), "1")

    def test_an_older_build_changes_nothing(self):
        self.finish(self.publish(entry("crosslife-pr-5", 10)))
        before = self.git("rev-parse", "catalog", cwd=self.remote)
        self.finish(self.publish(entry("crosslife-pr-5", 9)))
        self.assertEqual(self.git("rev-parse", "catalog", cwd=self.remote), before)

    def test_cleanup(self):
        self.finish(self.publish(entry("crosslife", 1), entry("crosslife-updates", 1)))
        for name in ("crosslife-pr-1", "crosslife-pr-12", "crosslife-dev"):
            self.finish(self.publish(entry(name, 2)))
        self.pull(1, False, 2, 3)
        self.pull(12, True, 4, 5)
        for tag in ("v0.2.1", "pr-1-0.2.14", "pr-12-0.2.15"):  # the last two are the first naming
            (self.github / "releases" / tag).touch()
        self.finish(self.start("cleanup"))
        self.assertEqual(set(self.catalog()), {"crosslife", "crosslife-updates", "crosslife-pr-12"})
        self.assertEqual(self.releases(), ["pr-12-0.2.15", "v0.2.1", "v0.2.16-pr12.4", "v0.2.16-pr12.5"])
        self.finish(self.start("cleanup"))  # nothing left to do

    def test_many_jobs_at_once(self):
        # Three open pull requests and main, four builds each; two others close at the same time.
        for number in (1, 2, 3):
            self.pull(number, True)
        for number in (4, 5):
            self.finish(self.publish(entry(f"crosslife-pr-{number}", 1)))
            self.pull(number, False, 1)
        jobs = [(name, run) for name in ("crosslife", "crosslife-pr-1", "crosslife-pr-2", "crosslife-pr-3")
                for run in (6, 7, 8, 9)] + ["cleanup"] * 3
        random.shuffle(jobs)
        self.finish(*[self.start(job) if job == "cleanup" else self.publish(entry(*job)) for job in jobs])
        self.assertEqual(self.catalog(), {"crosslife": "0.2.9", "crosslife-pr-1": "0.2.9", "crosslife-pr-2": "0.2.9",
                                          "crosslife-pr-3": "0.2.9"})
        self.assertEqual(self.releases(), [])


if __name__ == "__main__":
    unittest.main()
