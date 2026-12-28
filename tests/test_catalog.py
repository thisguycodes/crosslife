"""Publishes to a catalog branch in a local repository, many builds at a time."""

import json
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "publish_catalog.py"


def entry(name, run):
    return {"name": name, "title": name.title(), "version": f"0.2.{run}", "base": f"https://example.test/{name}/{run}/"}


class Catalog(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.remote = self.root / "remote.git"
        self.git("init", "--quiet", "--bare", str(self.remote))
        self.builds = 0

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout

    def start(self, *entries):
        """One build's publish step, in its own checkout."""
        self.builds += 1
        work = self.root / f"build-{self.builds}"
        self.git("init", "--quiet", str(work))
        self.git("remote", "add", "origin", str(self.remote), cwd=work)
        (work / "entries.json").write_text(json.dumps(entries))
        return subprocess.Popen([sys.executable, str(SCRIPT), "entries.json"], cwd=work,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def finish(self, *builds):
        for build in builds:
            output = build.communicate(timeout=60)[0]
            self.assertEqual(build.returncode, 0, output)

    def catalog(self):
        plugins = json.loads(self.git("show", "catalog:catalog.json", cwd=self.remote))["plugins"]
        return {plugin["name"]: plugin["version"] for plugin in plugins}

    def test_only_its_own_entries_change(self):
        self.finish(self.start(entry("crosslife", 4), entry("updates", 1)))
        self.finish(self.start(entry("dev", 5)))
        self.assertEqual(self.catalog(), {"crosslife": "0.2.4", "updates": "0.2.1", "dev": "0.2.5"})
        self.assertEqual(self.git("rev-list", "--count", "catalog", cwd=self.remote).strip(), "1")

    def test_an_older_build_changes_nothing(self):
        self.finish(self.start(entry("dev", 10)))
        before = self.git("rev-parse", "catalog", cwd=self.remote)
        self.finish(self.start(entry("dev", 9)))
        self.assertEqual(self.git("rev-parse", "catalog", cwd=self.remote), before)

    def test_many_builds_at_once(self):
        runs = list(range(1, 13))
        random.shuffle(runs)
        # Every third run is on main and publishes both apps, in two separate jobs.
        jobs = [("dev", run) for run in runs] + [("crosslife", run) for run in runs if run % 3 == 0]
        self.finish(*[self.start(entry(*job)) for job in jobs])
        self.assertEqual(self.catalog(), {"dev": "0.2.12", "crosslife": "0.2.12"})


if __name__ == "__main__":
    unittest.main()
