"""Drives app.bin in dessen's desktop runner: usage test_life.py <runner> <app.bin> [pictures folder]"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RUNNER, APP = (str(Path(p).resolve()) for p in sys.argv[1:3])
PICTURES = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None
W, H = 480, 800


class Life(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "app").mkdir()
        self.file = self.root / "app" / "life.json"
        self.rows = self.setup_rows()

    def run_app(self, keys, picture=None, fs=True):
        env = {**os.environ, "DESSEN_BOARD": "touch", "DESSEN_SCREEN": f"{W}x{H}", "DESSEN_TRACE": "detail"}
        env["DESSEN_SNAPSHOT"] = str(picture or self.root / "last.png")
        if fs:
            env["DESSEN_FS_ROOT"] = str(self.root)
        done = subprocess.run([RUNNER, APP], input=keys, env=env, capture_output=True, text=True, timeout=20)
        self.assertNotIn(done.returncode, (101, 102, 103, 112), done.stderr)
        return done

    def setup_rows(self):
        """Centre of each setup row, by its label, read from what the app drew."""
        line = next(l for l in self.run_app("").stdout.splitlines() if "2 Players" in l)
        self.sample = line
        lh = self.line_height()
        return {name: 2 * lh + 32 + i * (2 * lh + 16) + lh
                for i, name in enumerate(("resume", 2, 3, 4, "start"))}

    def line_height(self):
        # The row's text box is two title lines tall: "... x,y wxh ..."
        import re
        x, y, w, h = map(int, re.search(r"(\d+),(\d+) (\d+)x(\d+)", self.sample).groups())
        return h // 2

    def pick(self, row):
        return f"t{W // 2},{self.rows[row]};"

    def saved(self):
        return json.loads(self.file.read_text())

    @staticmethod
    def spot(players, player, step):
        """Where a player taps for a step, from their own side of the device."""
        top = players // 2
        flipped = player < top
        across = top if flipped else players - top
        col = player if flipped else player - top
        w, h = W // across, H // 2
        x = w // 4 if step < 0 else 3 * w // 4
        y = h - 20 if abs(step) == 10 else 60
        if flipped:
            x, y = w - 1 - x, h - 1 - y
        return f"t{col * w + x},{y if flipped else h + y};"

    def test_every_control_of_every_panel(self):
        for players in (2, 3, 4):
            for player in range(players):
                for step in (-10, -1, 1, 10):
                    with self.subTest(players=players, player=player, step=step):
                        self.file.unlink(missing_ok=True)
                        self.run_app(self.pick(players) + self.spot(players, player, step))
                        expected = [40] * players
                        expected[player] += step
                        self.assertEqual(self.saved(), {"start": 40, "life": expected})

    def test_whole_screen_responds(self):
        # A 4-player tap anywhere changes exactly one total by 1 or 10.
        for x in (0, 119, 120, 239, 240, 359, 360, 479):
            for y in (0, 99, 100, 399, 400, 699, 700, 799):
                self.file.unlink(missing_ok=True)
                self.run_app(self.pick(4) + f"t{x},{y};")
                changes = [abs(n - 40) for n in self.saved()["life"] if n != 40]
                self.assertIn(changes, ([1], [10]), (x, y))

    def test_long_press_counts_once(self):
        self.run_app(self.pick(2) + self.spot(2, 1, 1).replace("t", "T"))
        self.assertEqual(self.saved()["life"], [40, 41])

    def test_limits(self):
        self.run_app(self.pick(2) + self.spot(2, 0, -10) * 20 + self.spot(2, 1, 10) * 100)
        self.assertEqual(self.saved()["life"], [-99, 999])

    def test_starting_life(self):
        self.run_app(self.pick("start") + self.pick(2) + self.spot(2, 0, -1))
        self.assertEqual(self.saved(), {"start": 20, "life": [19, 20]})
        # It is remembered for the next game.
        self.run_app(self.pick(3) + self.spot(3, 0, 1))
        self.assertEqual(self.saved(), {"start": 20, "life": [21, 20, 20]})

    def test_resume_after_restart_and_after_back(self):
        self.run_app(self.pick(3) + self.spot(3, 2, -10))
        self.run_app(self.pick("resume") + self.spot(3, 2, -1) + "b" + self.pick("resume") + self.spot(3, 2, -1))
        self.assertEqual(self.saved()["life"], [40, 40, 28])

    def test_untouched_new_game_keeps_the_saved_one(self):
        self.run_app(self.pick(3) + self.spot(3, 0, -10))
        self.run_app(self.pick(2) + "b" + self.pick("resume") + self.spot(3, 0, -1))
        self.assertEqual(self.saved()["life"], [29, 40, 40])

    def test_damaged_files_are_ignored(self):
        for text in ("", "{", '{"start":40}', '{"start":40,"life":[40]}', '{"start":40,"life":[1,2,3,4,5]}',
                     '{"start":30,"life":[1,2]}', '{"start":40,"life":[1,2', '{"start":40,"life":[1,99999]}',
                     '{"start":40,"life":[1,-100]}', '{"start":40,"life":[1,]}', "x" * 500):
            with self.subTest(text=text[:40]):
                self.file.write_text(text)
                self.assertNotIn("Resume", self.run_app("").stdout)
        self.file.write_text('{ "start": 20,\n "life": [ 7, -3 ] }\n')
        self.assertIn("Resume  7 / -3", self.run_app("").stdout)

    def test_failed_save_is_shown_and_keeps_the_game(self):
        out = self.run_app(self.pick(2) + self.spot(2, 0, -10) + "b", fs=False).stdout
        self.assertIn("Not saved to SD", out)
        self.assertIn("Resume  30 / 40", out)

    def test_back_leaves(self):
        self.assertEqual(self.run_app("b").returncode, 0)
        self.assertEqual(self.run_app(self.pick(2) + "bb").returncode, 0)

    @unittest.skipUnless(PICTURES, "no pictures folder given")
    def test_pictures(self):
        PICTURES.mkdir(parents=True, exist_ok=True)
        for name, life in (("2", [18, 40]), ("3", [40, 7, 21]), ("4", [999, -99, 40, 35])):
            self.file.write_text(json.dumps({"start": 40, "life": life}))
            self.run_app(self.pick("resume"), PICTURES / f"{name}-players.png")
        self.run_app("", PICTURES / "setup.png")


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
