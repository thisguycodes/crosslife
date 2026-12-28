"""Changes the generated `catalog` branch.

  catalog.json       every app; Plugin Hub's web page reads this, and so does this script
  releases.json      only the permanent apps  } the two lists of Crosslife Updates,
  test-builds.json   only pull requests       } written from catalog.json every time

  catalog.py publish <entries.json>   add or update these entries
  catalog.py cleanup                  remove the test apps and test releases of closed pull requests

Several jobs can do this at once, and finish in any order:
- Only the entries concerned change; everything else in the catalog is kept.
- The push names the commit that was read (--force-with-lease). If another job got there first,
  GitHub refuses it, and this one reads the catalog again and retries.
- Versions only go up, with the commits on main or the workflow's run number. A build older than
  the one listed changes nothing.
- A test build can finish after its pull request was merged and list itself again. The next
  cleanup removes it.

The branch always has a single commit.
"""

import json
import os
import random
import re
import subprocess
import sys
import time

REF = "refs/heads/catalog"
ATTEMPTS = 30
EMPTY = {"name": "Crosslife", "schema_version": 1, "plugins": []}
PERMANENT = ("crosslife", "crosslife-updates")
IDENTITY = ["-c", "user.name=github-actions[bot]",
            "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]


def run(*command, stdin=None):
    return subprocess.run(command, input=stdin, check=True, text=True, stdout=subprocess.PIPE).stdout


def git(*args, stdin=None):
    return run("git", *IDENTITY, *args, stdin=stdin)


def number(version):
    return tuple(int(part) for part in version.split("."))


def order(plugin):
    """The permanent apps first, then the newest pull request."""
    name = plugin["name"]
    return (PERMANENT.index(name), 0) if name in PERMANENT else (len(PERMANENT), -(pull_request(name) or 0))


def pull_request(name):
    """The pull request a test app (crosslife-pr-5) or test release (v0.2.16-pr5.18) belongs to.

    Test releases were called pr-5-0.2.14 at first.
    """
    match = re.match(r"(?:crosslife-pr-|pr-|v[\d.]+-pr)(\d+)(?:[-.]|$)", name)
    return int(match[1]) if match else None


def change_catalog(change, message):
    """Applies change(plugins) -> new plugins, or None to leave the catalog as it is."""
    for _ in range(ATTEMPTS):
        before = git("ls-remote", "origin", REF).partition("\t")[0]
        catalog = EMPTY
        if before:
            try:
                git("fetch", "--quiet", "--no-tags", "--depth=1", "origin", REF)
            except subprocess.CalledProcessError:  # replaced since ls-remote
                time.sleep(random.uniform(0.2, 1))
                continue
            before = git("rev-parse", "FETCH_HEAD").strip()  # what was really read
            catalog = json.loads(git("show", f"{before}:catalog.json"))
        plugins = change(catalog["plugins"])
        if plugins is None:
            print("The catalog stays as it is.")
            return
        plugins = sorted(plugins, key=order)
        files = {
            "catalog.json": plugins,
            "releases.json": [plugin for plugin in plugins if plugin["name"] in PERMANENT],
            "test-builds.json": [plugin for plugin in plugins if plugin["name"] not in PERMANENT],
        }
        listing = ""
        for name, content in files.items():
            text = json.dumps({**catalog, "plugins": content}, indent=2) + "\n"
            blob = git("hash-object", "-w", "--stdin", stdin=text).strip()
            listing += f"100644 blob {blob}\t{name}\n"
        tree = git("mktree", stdin=listing).strip()
        commit = git("commit-tree", tree, "-m", message).strip()
        if subprocess.run(["git", "push", "--quiet", f"--force-with-lease={REF}:{before}", "origin",
                           f"{commit}:{REF}"]).returncode == 0:
            print(f"Catalog changed: {message}.")
            return
        time.sleep(random.uniform(0.2, 1))
    sys.exit("Could not change the catalog.")


def publish(entries):
    first = entries[0]  # its version decides for all of them

    def change(plugins):
        listed = {plugin["name"]: plugin for plugin in plugins}
        if first["name"] in listed and number(listed[first["name"]]["version"]) > number(first["version"]):
            return None
        listed.update((entry["name"], entry) for entry in entries)
        return list(listed.values())

    change_catalog(change, f"{first['title']} {first['version']}")


def is_open(pull):
    return run("gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/pulls/{pull}", "--jq", ".state").strip() == "open"


def cleanup():
    # The releases are listed before asking which pull requests are open: one that is reopened
    # after that makes a new release, which is not in this list.
    tags = run("gh", "release", "list", "--limit", "1000", "--json", "tagName", "--jq", ".[].tagName").split()

    def change(plugins):
        kept = [plugin for plugin in plugins if plugin["name"] in PERMANENT
                or pull_request(plugin["name"]) and is_open(pull_request(plugin["name"]))]
        return kept if len(kept) < len(plugins) else None

    change_catalog(change, "Remove closed pull requests")
    closed = {pull for pull in map(pull_request, tags) if pull and not is_open(pull)}
    for tag in tags:
        if pull_request(tag) in closed:
            # Another cleanup may be deleting the same ones.
            subprocess.run(["gh", "release", "delete", tag, "--yes", "--cleanup-tag"])


if __name__ == "__main__":
    if sys.argv[1] == "publish":
        with open(sys.argv[2], encoding="utf-8") as file:
            publish(json.load(file))
    elif sys.argv[1] == "cleanup":
        cleanup()
    else:
        sys.exit(__doc__)
