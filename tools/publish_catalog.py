"""Puts entries into catalog.json on the generated `catalog` branch: publish_catalog.py <entries.json>

Several builds can do this at once, and finish in any order:
- Only the given entries change; everything else in the catalog is kept.
- The push names the commit that was read (--force-with-lease). If another build got there first,
  GitHub refuses it, and this one reads the catalog again and retries.
- Versions carry the workflow's run number. A build older than the one listed changes nothing.

The first entry's version decides for all of them. The branch always has a single commit.
"""

import json
import random
import subprocess
import sys
import time

REF = "refs/heads/catalog"
ATTEMPTS = 30
EMPTY = {"name": "Crosslife", "schema_version": 1, "plugins": []}
IDENTITY = ["-c", "user.name=github-actions[bot]",
            "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]


def git(*args, stdin=None):
    return subprocess.run(["git", *IDENTITY, *args], input=stdin, check=True, text=True, stdout=subprocess.PIPE).stdout


def number(version):
    return tuple(int(part) for part in version.split("."))


def merge(catalog, entries):
    """The catalog with the entries in it, or None when it already lists a newer build."""
    listed = {plugin["name"]: plugin for plugin in catalog["plugins"]}
    first = entries[0]
    if first["name"] in listed and number(listed[first["name"]]["version"]) > number(first["version"]):
        return None
    listed.update((entry["name"], entry) for entry in entries)
    return {**catalog, "plugins": sorted(listed.values(), key=lambda plugin: plugin["title"])}


def remote_commit():
    return git("ls-remote", "origin", REF).partition("\t")[0]


def publish(entries):
    for _ in range(ATTEMPTS):
        before = remote_commit()
        catalog = EMPTY
        if before:
            try:
                git("fetch", "--quiet", "--no-tags", "--depth=1", "origin", REF)
                before = git("rev-parse", "FETCH_HEAD").strip()  # what was really read
            except subprocess.CalledProcessError:
                time.sleep(random.uniform(0.2, 1))
                continue
            catalog = json.loads(git("show", f"{before}:catalog.json"))
        merged = merge(catalog, entries)
        if merged is None:
            print(f"The catalog already lists a newer {entries[0]['name']} than {entries[0]['version']}.")
            return
        blob = git("hash-object", "-w", "--stdin", stdin=json.dumps(merged, indent=2) + "\n").strip()
        tree = git("mktree", stdin=f"100644 blob {blob}\tcatalog.json\n").strip()
        message = f"{entries[0]['title']} {entries[0]['version']}"
        commit = git("commit-tree", tree, "-m", message).strip()
        pushed = subprocess.run(["git", "push", "--quiet", f"--force-with-lease={REF}:{before}", "origin", f"{commit}:{REF}"])
        if pushed.returncode == 0:
            print(f"Published {message}.")
            return
        time.sleep(random.uniform(0.2, 1))
    sys.exit("Could not update the catalog.")


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as file:
        publish(json.load(file))
