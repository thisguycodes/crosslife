"""Drives app.bin in dessen's desktop runner: usage test_life.py <runner> <app.bin> [pictures folder]"""

import json
import os
import re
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

    def run_app(self, keys, picture=None, fs=True, seed=1):
        env = {**os.environ, "DESSEN_BOARD": "touch", "DESSEN_SCREEN": f"{W}x{H}", "DESSEN_TRACE": "detail",
               "DESSEN_SEED": str(seed)}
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
        x, y, w, h = map(int, re.search(r"(\d+),(\d+) (\d+)x(\d+)", self.sample).groups())
        return h // 2

    def pick(self, row):
        return f"t{W // 2},{self.rows[row]};"

    def saved(self):
        return json.loads(self.file.read_text())

    @staticmethod
    def spot(players, player, step):
        """A tap on a player's - or + for a step of 1, or a long press for 10."""
        w = W // (players // 2 if player < players // 2 else players - players // 2)
        x = (w - 88) // 4
        return Life.at(players, player, x if step < 0 else w - 1 - x, 350, "T" if abs(step) == 10 else "t")

    @staticmethod
    def at(players, player, x, y, key="t"):
        """A tap (or, with T, a long press) at a player's own coordinates; x None is the middle."""
        top = players // 2
        flipped = player < top
        across = top if flipped else players - top
        col = player if flipped else player - top
        w, h = W // across, H // 2
        x = w // 2 if x is None else x
        if flipped:
            x, y = w - 1 - x, h - 1 - y
        return f"{key}{col * w + x},{y if flipped else h + y};"

    def hold(self, players, player):
        return self.at(players, player, 60, 120, "T")

    def tap_delta(self, players, player):
        return self.at(players, player, None, 350)

    CENTER = f"t{W // 2},{H // 2};"

    @staticmethod
    def game(life, damage=None, start=40):
        n = len(life)
        return {"start": start, "life": life, "damage": damage or [[0] * n for _ in range(n)]}

    def test_every_control_of_every_panel(self):
        for players in (2, 3, 4):
            for player in range(players):
                for step in (-10, -1, 1, 10):
                    with self.subTest(players=players, player=player, step=step):
                        self.file.unlink(missing_ok=True)
                        self.run_app(self.pick(players) + self.spot(players, player, step))
                        expected = [40] * players
                        expected[player] += step
                        self.assertEqual(self.saved(), self.game(expected))

    def test_only_the_buttons_change_life(self):
        # One panel of 4, in its player's own coordinates. The delta box starts out empty.
        for player in (0, 3):
            for x in (0, 40, 75, 76, 120, 163, 164, 200, 239):
                for y in (60, 150, 299, 300, 350, 399):
                    self.file.unlink(missing_ok=True)
                    self.run_app(self.pick(4) + self.at(4, player, x, y))
                    step = 0 if y < 300 or 76 <= x < 164 else -1 if x < 76 else 1
                    with self.subTest(player=player, x=x, y=y):
                        if step:
                            self.assertEqual(self.saved()["life"][player], 40 + step)
                        else:
                            self.assertFalse(self.file.exists())

    def test_only_the_buttons_change_commander_damage(self):
        self.run_app(self.pick(2) + self.hold(2, 0) + self.at(2, 1, 60, 150) + self.at(2, 1, 400, 150, "T")
                     + self.at(2, 1, None, 350))
        self.assertFalse(self.file.exists())

    def boxes(self, keys):
        """How many delta boxes the last screen shows (strokes 88 wide)."""
        last = self.run_app(keys).stdout.split("refresh")[-2]
        return sum(line.startswith("stroke") and " 88x" in line for line in last.splitlines())

    def test_delta_shows_the_sum_and_is_dismissed(self):
        for players in (2, 3, 4):
            for player in range(players):
                with self.subTest(players=players, player=player):
                    self.file.unlink(missing_ok=True)
                    game, plus, minus = self.pick(players), self.spot(players, player, 1), self.spot(players, player, -1)
                    dismiss = self.tap_delta(players, player)
                    self.assertEqual(self.boxes(game), 0)
                    self.assertEqual(self.boxes(game + plus), 1)
                    self.assertEqual(self.boxes(game + plus + minus), 0)
                    self.assertEqual(self.boxes(game + plus + dismiss), 0)
                    self.assertEqual(self.saved()["life"][player], 41)
                    self.assertEqual(self.boxes(game + plus + dismiss + minus), 1)

    def test_delta_is_not_saved(self):
        self.assertEqual(self.boxes(self.pick(2) + self.spot(2, 0, -10)), 1)
        self.assertEqual(self.saved(), self.game([30, 40]))
        self.assertEqual(self.boxes(self.pick("resume")), 0)

    def test_commander_damage(self):
        for players in (2, 3, 4):
            for attacker in range(players):
                with self.subTest(players=players, attacker=attacker):
                    self.file.unlink(missing_ok=True)
                    keys = self.pick(players) + self.hold(players, attacker)
                    life, damage = [40] * players, [[0] * players for _ in range(players)]
                    for other in range(players):
                        if other == attacker:
                            continue
                        keys += self.spot(players, other, 10) + self.spot(players, other, 1) * (other + 1)
                        damage[attacker][other] = 11 + other
                        life[other] -= 11 + other
                    # Tapping the attacker's panel goes back; then taps change life again.
                    keys += self.spot(players, attacker, 10) + self.spot(players, attacker, 1)
                    life[attacker] += 1
                    self.run_app(keys)
                    self.assertEqual(self.saved(), self.game(life, damage=damage))

    def test_commander_damage_is_corrected_and_never_negative(self):
        self.run_app(self.pick(2) + self.hold(2, 0) + self.spot(2, 1, 1) * 3 + self.spot(2, 1, -1) + self.spot(2, 1, -10))
        self.assertEqual(self.saved(), self.game([40, 40]))

    def test_commander_damage_stops_with_life(self):
        self.run_app(self.pick(2) + self.hold(2, 0) + self.spot(2, 1, 10) * 20)
        self.assertEqual(self.saved(), self.game([40, -99], damage=[[0, 139], [0, 0]]))

    def test_commander_damage_survives_resume_but_not_a_new_game(self):
        self.run_app(self.pick(2) + self.hold(2, 0) + self.spot(2, 1, 10))
        self.run_app(self.pick("resume") + self.hold(2, 0) + self.spot(2, 1, 1))
        self.assertEqual(self.saved()["damage"], [[0, 11], [0, 0]])
        self.run_app(self.pick(2) + self.spot(2, 0, 1))
        self.assertEqual(self.saved(), self.game([41, 40]))

    def test_back_leaves_commander_damage_and_rolls_first(self):
        for opened in (self.hold(2, 0), self.CENTER):
            self.file.unlink(missing_ok=True)
            self.run_app(self.pick(2) + opened + "b" + self.spot(2, 1, 1))
            self.assertEqual(self.saved(), self.game([40, 41]))

    def skulls(self, keys):
        """The panels showing a skull on the last screen, as (column, row) of the 2x2 halves."""
        last = self.run_app(keys).stdout.split("refresh")[-2]
        heads = [re.search(r"(\d+),(\d+) 88x68 ", line) for line in last.splitlines() if line.startswith("fill")]
        return [(int(m[1]), int(m[2]) // (H // 2)) for m in heads if m]

    def resume(self, life, damage=None):
        self.file.write_text(json.dumps(self.game(life, damage)))
        return self.pick("resume")

    def test_dead_by_life(self):
        for life, dead in ((1, 0), (0, 1), (-99, 1)):
            self.assertEqual(len(self.skulls(self.resume([life, 40]))), dead, life)
        # It comes and goes with the total, and the buttons keep working.
        game = self.resume([1, 40])
        self.assertEqual(len(self.skulls(game + self.spot(2, 0, -1))), 1)
        self.assertEqual(len(self.skulls(self.resume([1, 40]) + self.spot(2, 0, -1) + self.spot(2, 0, 1))), 0)
        self.assertEqual(self.saved()["life"], [1, 40])

    def test_dead_by_commander_damage(self):
        for from_a, from_b, dead in ((20, 0, 0), (20, 20, 0), (21, 0, 1), (0, 21, 1)):
            damage = [[0, 0, from_a], [0, 0, from_b], [0, 0, 0]]
            self.assertEqual(len(self.skulls(self.resume([40, 40, 100], damage))), dead, (from_a, from_b))
        # Seen at once while adding damage, and gone when it is corrected.
        hit = self.pick(2) + self.hold(2, 0) + self.spot(2, 1, 10) * 2
        self.assertEqual(len(self.skulls(hit)), 0)
        self.assertEqual(len(self.skulls(hit + self.spot(2, 1, 1))), 1)
        self.assertEqual(len(self.skulls(hit + self.spot(2, 1, 1) + "b")), 1)
        self.assertEqual(len(self.skulls(hit + self.spot(2, 1, 1) + self.spot(2, 1, -1) + "b")), 0)

    def test_dead_controls(self):
        game = self.resume([40, -99])
        self.assertEqual(len(self.skulls(game + self.hold(2, 1) + self.spot(2, 0, 1) + "b")), 1)
        self.assertEqual(self.saved(), self.game([39, -99], [[0, 0], [1, 0]]))

    def test_skull_on_every_panel(self):
        for players in (2, 3, 4):
            for player in range(players):
                with self.subTest(players=players, player=player):
                    top = players // 2
                    across, col = (top, player) if player < top else (players - top, player - top)
                    width = W // across
                    life = [40] * players
                    life[player] = -99
                    self.assertEqual(self.skulls(self.resume(life)),
                                     [(col * width + width // 2 - 44, 0 if player < top else 1)])

    def black(self, keys, area, seed=1):
        """Every solid black rectangle on the last screen inside `area` (x, y, right, bottom)."""
        last = self.run_app(keys, seed=seed).stdout.split("refresh")[-2]
        found = set()
        for m in re.finditer(r"^fill (\d+),(\d+) (\d+)x(\d+) c4$", last, re.M):
            x, y, w, h = map(int, m.groups())
            if area[0] <= x and area[1] <= y and x + w <= area[2] and y + h <= area[3]:
                found.add((x, y, x + w, y + h))
        return found

    @staticmethod
    def area(players, player, top, bottom):
        """Part of a panel on screen, from its player's `top` to `bottom`; inside the dividing lines."""
        first = players // 2
        flipped = player < first
        across, col = (first, player) if flipped else (players - first, player - first)
        width, half = W // across, H // 2
        y = (half - bottom, half - top) if flipped else (half + top, half + bottom)
        return (col * width + 3, y[0], (col + 1) * width - 3, y[1])

    # Between them these switch every segment of three digits on and off.
    TOTALS = (888, 0, 1, 2, 5, 40, 100, 111, 222, 555, 999)

    def test_digits_only_switch_on_and_off(self):
        for players in (2, 3, 4):
            for player in range(players):
                with self.subTest(players=players, player=player):
                    area, other = self.area(players, player, 40, 300), (player + 1) % players
                    lit = {}
                    for total in self.TOTALS + (-3, -20, -99):
                        life = [40] * players
                        life[player] = total
                        lit[total] = self.black(self.resume(life), area)
                        # The same total on a player killed by commander damage: only the skull is new.
                        damage = [[0] * players for _ in range(players)]
                        damage[other][player] = 21
                        dead = self.black(self.resume(life, damage), area)
                        self.assertEqual(dead, lit[total], total)
                    everywhere = set().union(*lit.values())
                    self.assertEqual(lit[888], everywhere)
                    self.assertEqual(len(everywhere), 3 * 7)
                    # Commander damage uses the same places.
                    for total in self.TOTALS:
                        damage = [[0] * players for _ in range(players)]
                        damage[other][player] = total
                        shown = self.black(self.resume([40] * players, damage) + self.hold(players, other), area)
                        self.assertEqual(shown, lit[total], total)

    def test_minus_has_one_place(self):
        area = self.area(4, 3, 40, 300)
        three, minus_three, minus_99, ninety_nine = (
            self.black(self.resume([40, 40, 40, n]), area) for n in (3, -3, -99, 99))
        self.assertEqual(len(minus_three - three), 1)
        self.assertEqual(minus_three - three, minus_99 - ninety_nine)

    def test_two_digits_are_centered_in_a_full_width_panel(self):
        for player in (0, 1):
            digits = self.black(self.resume([88, 88]), self.area(2, player, 40, 300))
            left, right = min(box[0] for box in digits), max(box[2] for box in digits)
            self.assertLessEqual(abs((left + right) / 2 - W / 2), 1)

    def test_nothing_overlaps(self):
        for players in (2, 3, 4):
            for player in range(players):
                with self.subTest(players=players, player=player):
                    life = [40] * players
                    life[player] = -99
                    digits = self.black(self.resume([888] * players), self.area(players, player, 40, 300))
                    last = self.run_app(self.resume(life)).stdout.split("refresh")[-2]
                    skull = [tuple(map(int, m)) for m in re.findall(r"^fill (\d+),(\d+) (\d+)x(\d+) c4 r", last, re.M)]
                    buttons = [tuple(map(int, m)) for m in re.findall(r"^stroke (\d+),(\d+) (\d+)x(\d+)", last, re.M)]
                    roll = [(W // 2 - 36, H // 2 - 36, 72, 72)]
                    self.assertEqual((len(skull), len(buttons)), (2, 2 * players))
                    for x, y, w, h in skull + buttons + roll:
                        for left, top, right, bottom in digits:
                            self.assertFalse(x < right and left < x + w and y < bottom and top < y + h)
                    for x, y, w, h in buttons + roll:
                        for sx, sy, sw, sh in skull:
                            self.assertFalse(x < sx + sw and sx < x + w and y < sy + sh and sy < y + h)

    def test_delta_only_switches_on_and_off(self):
        # A new game each time, so the delta is exactly these steps.
        for player in (0, 3):
            left, top, right, bottom = self.area(4, player, 300, 400)
            box = (left + 76, top, right - 76, bottom)
            plus, minus = (self.spot(4, player, step) for step in (1, -1))
            tens, minus_tens = (self.spot(4, player, step) for step in (10, -10))
            lit = {n: self.black(self.pick(4) + keys, box) for n, keys in {
                8: plus * 8, 1: plus, -1: minus, -2: minus * 2, -5: minus * 5, -8: minus * 8, 100: tens * 10, -100: minus_tens * 10,
                88: tens * 8 + plus * 8, -88: minus_tens * 8 + minus * 8}.items()}
            bar = lit[-1] & lit[-2] & lit[-5]  # 1, 2 and 5 share no segment
            self.assertEqual(len(bar), 1)  # the minus
            self.assertTrue(bar <= lit[-88] and bar <= lit[-100])
            self.assertEqual(len(lit[8] - lit[-8]), 1)  # and what turns it into a plus
            for n in (1, 8, 88, 100):
                self.assertEqual(lit[n] - lit[-n], lit[8] - lit[-8])
                self.assertEqual(lit[-n] - lit[n], set())

    def rolls(self, players, seed):
        """What each player rolled, read from the digits, and who has the winner's frame."""
        keys = self.pick(players) + self.CENTER
        last = self.run_app(keys, seed=seed).stdout.split("refresh")[-2]
        frames = [tuple(map(int, m)) for m in re.findall(r"^triangle (\d+),(\d+) .*c4$", last, re.M)]
        digits = {63: 0, 6: 1, 91: 2, 79: 3, 102: 4, 109: 5, 125: 6, 7: 7, 127: 8, 111: 9}
        rolled, framed = [], []
        for player in range(players):
            first = players // 2
            flipped = player < first
            across, col = (first, player) if flipped else (players - first, player - first)
            width, half = W // across, H // 2
            left, top = col * width, 0 if flipped else half
            lit = self.black(keys, (left + 3, top, left + width - 3, top + half), seed)
            if flipped:  # as the player sees it
                lit = {(left + width - r, half - b, left + width - x, half - y) for x, y, r, b in lit}
            else:
                lit = {(x - left, y - half, r - left, b - half) for x, y, r, b in lit}
            value = 0
            for x in (width // 2 - 45, width // 2 + 5):  # two places, 40x80 and 8 thick
                y = half // 2 - 40
                segments = ((x, y, x + 40, y + 8), (x + 32, y, x + 40, y + 44), (x + 32, y + 36, x + 40, y + 80),
                            (x, y + 72, x + 40, y + 80), (x, y + 36, x + 8, y + 80), (x, y, x + 8, y + 44),
                            (x, y + 36, x + 40, y + 44))
                bits = sum(1 << i for i, box in enumerate(segments) if box in lit)
                value = value * 10 + (digits[bits] if bits else 0)
            rolled.append(value)
            framed.append(any(left <= x < left + width and top <= y < top + half for x, y in frames))
        return rolled, framed

    def test_highest_roll_is_framed(self):
        ties = 0
        for players in (2, 3, 4):
            for seed in range(1, 31):
                rolled, framed = self.rolls(players, seed)
                with self.subTest(players=players, seed=seed, rolled=rolled):
                    self.assertTrue(all(1 <= roll <= 20 for roll in rolled))
                    self.assertEqual(framed, [roll == max(rolled) for roll in rolled])
                ties += framed.count(True) > 1
        self.assertGreater(ties, 0)  # so ties were really tried

    def test_rolls_only_switch_on_and_off(self):
        area = (3, H // 2 + 3, W // 2 - 3, H)
        lit = set()
        for seed in range(1, 60):
            lit |= self.black(self.pick(4) + self.CENTER, area, seed=seed)
        # The die's two upright edges, 0 to 9 on the right, and 1 or 2 on the left.
        self.assertLessEqual(len(lit), 2 + 7 + 6)

    def test_high_roll(self):
        for players in (2, 3, 4):
            # Any tap puts the rolls away, without changing a total or the saved file.
            self.file.unlink(missing_ok=True)
            self.run_app(self.pick(players) + self.CENTER + self.spot(players, 0, 10))
            self.assertFalse(self.file.exists())
            self.run_app(self.pick(players) + self.CENTER + self.spot(players, 0, 10) + self.spot(players, 0, 1))
            self.assertEqual(self.saved()["life"], [41] + [40] * (players - 1))

    def test_dividing_lines_never_change(self):
        for players in (2, 3, 4):
            screens = []
            views = [self.CENTER] + [self.hold(players, attacker) for attacker in range(players)]
            for keys in [self.pick(players)] + [self.pick(players) + view for view in views]:
                last = self.run_app(keys).stdout.split("refresh")[-2].splitlines()
                # The lines, and the white square in the middle that interrupts them.
                screens.append([line for line in last if re.match(r"fill \d+,\d+ (480x4|4x400) c4|fill 204,364 72x72 c1", line)])
            for screen in screens[1:]:
                self.assertEqual(screens[0], screen)
            self.assertEqual(len(screens[0]), players)  # one across, one down for each split row, and the square

    def test_crown_in_the_middle_leaves_commander_damage(self):
        for players in (2, 3, 4):
            for attacker in range(players):
                self.run_app(self.pick(players) + self.hold(players, attacker) + self.CENTER + self.spot(players, attacker, 1))
                self.assertEqual(self.saved(), self.game([40 + (i == attacker) for i in range(players)]))

    def test_rolls_differ(self):
        frames = set()
        for seed in range(1, 9):
            picture = self.root / "roll.png"
            self.run_app(self.pick(4) + self.CENTER, picture, seed=seed)
            frames.add(picture.read_bytes())
        self.assertGreater(len(frames), 4)

    def test_limits(self):
        self.run_app(self.pick(2) + self.spot(2, 0, -10) * 20 + self.spot(2, 1, 10) * 100)
        self.assertEqual(self.saved()["life"], [-99, 999])

    def test_starting_life(self):
        self.run_app(self.pick("start") + self.pick(2) + self.spot(2, 0, -1))
        self.assertEqual(self.saved(), self.game([19, 20], start=20))
        # It is remembered for the next game.
        self.run_app(self.pick(3) + self.spot(3, 0, 1))
        self.assertEqual(self.saved(), self.game([21, 20, 20], start=20))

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
                     '{"start":40,"life":[1,-100]}', '{"start":40,"life":[1,]}', "x" * 500,
                     '{"start":40,"life":[1,2],"damage":[[0,0]]}',
                     '{"start":40,"life":[1,2],"damage":[[0,0],[0]]}',
                     '{"start":40,"life":[1,2],"damage":[[0,-1],[0,0]]}'):
            with self.subTest(text=text[:40]):
                self.file.write_text(text)
                self.assertNotIn("Resume", self.run_app("").stdout)
        self.file.write_text('{ "start": 20,\n "life": [ 7, -3 ] }\n')
        self.assertIn("Resume  7 / -3", self.run_app("").stdout)

    def test_largest_file_fits(self):
        big = self.game([-99] * 4, [[999] * 4] * 4)
        self.file.write_text(json.dumps(big, separators=(",", ":")) + "\n")
        self.run_app(self.pick("resume") + self.spot(4, 0, 1))
        self.assertEqual(self.saved(), self.game([-98, -99, -99, -99], [[999] * 4] * 4))

    def test_failed_save_is_shown_and_keeps_the_game(self):
        out = self.run_app(self.pick(2) + self.spot(2, 0, -10) + "b", fs=False).stdout
        self.assertIn("Not saved", out)
        self.assertIn("Resume  30 / 40", out)

    def test_back_leaves(self):
        self.assertEqual(self.run_app("b").returncode, 0)
        self.assertEqual(self.run_app(self.pick(2) + "bb").returncode, 0)

    @unittest.skipUnless(PICTURES, "no pictures folder given")
    def test_pictures(self):
        PICTURES.mkdir(parents=True, exist_ok=True)
        for name, life in (("2", [18, 40]), ("3", [40, 7, 21]), ("4", [999, -99, 40, 35])):
            self.file.write_text(json.dumps(self.game(life)))
            self.run_app(self.pick("resume"), PICTURES / f"{name}-players.png")
            self.run_app(self.pick("resume") + self.CENTER, PICTURES / f"{name}-rolls.png")
            players = len(life)
            keys = self.pick("resume") + self.hold(players, 0)
            for other in range(1, players):
                keys += self.spot(players, other, 1) * other * 3
            self.run_app(keys, PICTURES / f"{name}-damage.png")
        self.run_app("", PICTURES / "setup.png")
        dead = [[0, 21, 0, 0], [0] * 4, [0] * 4, [0] * 4]
        for name, life, damage in (("a", [40, 7], None), ("b", [-3, 111], None), ("c", [21, 40, -99], None),
                                   ("d", [-3, 12, 40, 100], dead)):
            self.run_app(self.resume(life, damage), PICTURES / f"lcd-{name}.png")
        self.run_app(self.resume([-3, 12, 40, 0], dead) + self.hold(4, 0), PICTURES / "lcd-e.png")
        self.run_app(self.pick(4) + self.spot(4, 0, -10) * 2 + self.spot(4, 3, 1) + self.spot(4, 1, 10) * 11,
                     PICTURES / "lcd-f.png")
        for players in (2, 3, 4):
            tied = next(seed for seed in range(1, 200) if sum(self.rolls(players, seed)[1]) == 2)
            self.run_app(self.pick(players) + self.CENTER, PICTURES / f"roll-{players}.png", seed=4)
            self.run_app(self.pick(players) + self.CENTER, PICTURES / f"roll-{players}-tie.png", seed=tied)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
