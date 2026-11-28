#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Automated tests of Range Octaver, run on the built plugin.

    cd plugins && make build-range-octaver && cd ..
    python3 tools/octaver-test/fetch_audio.py          # once: the real recordings
    python3 tools/octaver-test/test_range_octaver.py   # all the tests

The tests of the real recordings are skipped when they were not downloaded. See README.md in this folder.
"""
import re
import time
import unittest

import numpy as np

from measure import DATA, RANGES, RATE, amplitude_at, chord, db, evaluate, hz, onset_delay, purity, score, takes, tone
from octaver import CONTROLS, DEFAULTS, PLUGIN_BINARY, ROOT, Plugin

NOTES = range(28, 77, 3)  # E1 to E5
VOICES = {"down1_level": 0.5, "down2_level": 0.25, "up1_level": 2.0}
SILENT = {name: -60 for name in VOICES}


def only(voice, **more):
    return {**SILENT, voice: 0, "range_low": 23, "range_high": 88, **more}


def steady(signal, rate=RATE):
    return signal[int(0.7 * rate):int(1.4 * rate)]


class Bundle(unittest.TestCase):
    def test_ttl_matches_the_ports_of_the_binary(self):
        ttl = (ROOT / "plugins/resources/range-octaver.lv2/range-octaver.ttl").read_text()
        ports = sorted((int(i), s) for i, s in re.findall(r'lv2:index (\d+) ;\s+lv2:symbol "(\w+)"', ttl))
        self.assertEqual([s for _, s in ports], ["in", "out", "octave_out"] + CONTROLS)
        self.assertEqual([i for i, _ in ports], list(range(len(ports))))
        defaults = {s: float(v) for s, v in re.findall(
            r'lv2:symbol "(\w+)" ;(?:(?!lv2:symbol).)*?lv2:default (-?[\d.]+)', ttl, re.S)}
        self.assertEqual(defaults, {k: float(v) for k, v in DEFAULTS.items()})

    def test_factory_presets_list_every_control(self):
        presets = (ROOT / "plugins/resources/range-octaver.lv2/presets.ttl").read_text()
        blocks = presets.split("a pset:Preset")[1:]
        self.assertGreaterEqual(len(blocks), 5)
        # (the view of the map is not part of a sound: a preset leaves it as it is)
        wanted = set(CONTROLS) - {"enabled", "map_view", "lowest_note"}
        for block in blocks:
            self.assertEqual(set(re.findall(r'lv2:symbol "(\w+)"', block)), wanted)


class Voices(unittest.TestCase):
    def test_each_voice_is_in_tune_clean_and_level_over_the_neck(self):
        for voice, ratio in VOICES.items():
            for note in NOTES:
                with self.subTest(voice=voice, note=note):
                    f = float(hz(note))
                    _, out = Plugin(**only(voice)).run(tone(f, 1.5))
                    self.assertLess(abs(db(amplitude_at(steady(out), f * ratio) / 0.2)), 1.5, "level (dB)")
                    self.assertGreater(purity(steady(out), [f * ratio]), 0.97)

    def test_the_octave_does_not_break_up_over_a_long_note(self):
        # (a sign that was lost once a second showed only on notes longer than that)
        for voice, ratio in VOICES.items():
            for note in (40, 50, 62, 67):
                with self.subTest(voice=voice, note=note):
                    f = float(hz(note))
                    _, out = Plugin(**only(voice)).run(tone(f, 8.0))
                    levels = [db(amplitude_at(out[s:s + 9600], f * ratio) / 0.2)
                              for s in range(RATE // 2, len(out) - 9600, 4800)]
                    self.assertGreater(min(levels), -1.5)
                    self.assertLess(max(levels), 1.5)

    def test_a_note_with_harmonics_keeps_them_an_octave_down(self):
        partials = (1.0, 0.5, 0.3, 0.2)
        f = float(hz(45))
        _, out = Plugin(**only("down1_level")).run(tone(f, 1.5, amplitude=0.15, partials=partials))
        for i, level in enumerate(partials, 1):
            with self.subTest(partial=i):
                self.assertLess(abs(db(amplitude_at(steady(out), f * i / 2) / (0.15 * level))), 2.5)

    def test_the_octave_starts_quickly(self):
        for voice in VOICES:
            for note, limit in ((28, 35), (40, 30), (52, 22), (64, 18), (76, 15)):
                with self.subTest(voice=voice, note=note):
                    _, out = Plugin(**only(voice)).run(tone(float(hz(note)), 1.0))
                    self.assertLess(onset_delay(out, 0.1), limit)

    def test_vintage_divides_the_frequency(self):
        for note in (28, 40, 52, 64, 76):
            with self.subTest(note=note):
                f = float(hz(note))
                _, out = Plugin(**only("down1_level", mode=1)).run(tone(f, 1.5))
                s = steady(out)
                self.assertLess(abs(db(amplitude_at(s, f / 2) / 0.2)), 2.5)
                # the sound of the old pedals: a sine turned over every other cycle has the octave and, from 60 % of
                # its level down, odd harmonics of it
                self.assertGreater(amplitude_at(s, f / 2), 1.5 * amplitude_at(s, f * 3 / 2))
                self.assertGreater(purity(s, [f / 2 * k for k in (1, 3, 5, 7, 9)]), 0.97)
                _, two = Plugin(**only("down2_level", mode=1)).run(tone(f, 1.5))
                self.assertGreater(amplitude_at(steady(two), f / 4), 0.05)


class Range(unittest.TestCase):
    CHORD = [40, 47, 52, 56]  # E2 B2 E3 G#3

    def levels(self, **controls):
        """dB of the octave below each note of the chord, relative to the note."""
        _, out = Plugin(**{**only("down1_level"), **controls}).run(chord(self.CHORD, seconds=1.5, amplitude=0.1))
        return [float(db(amplitude_at(steady(out), hz(n) / 2) / 0.1)) for n in self.CHORD]

    def check(self, inside, **controls):
        for note, level in zip(self.CHORD, self.levels(**controls)):
            with self.subTest(note=note, **controls):
                if note in inside:
                    self.assertLess(abs(level), 2.0)
                else:
                    self.assertLess(level, -20.0)

    def test_only_the_notes_of_the_range_are_octaved(self):
        self.check(self.CHORD, range_low=23, range_high=88)
        self.check([40], range_low=40, range_high=41)
        self.check([40, 47], range_low=40, range_high=48)
        self.check([47, 52], range_low=45, range_high=53)
        self.check([52, 56], range_low=51, range_high=57)
        self.check([], range_low=60, range_high=72)

    def test_the_ends_of_the_range_may_be_swapped(self):
        self.check([40, 47], range_low=48, range_high=40)

    def test_lowest_note_only(self):
        self.check([40], lowest_only=1)
        # the lowest of the range, not of what is played
        self.check([47], lowest_only=1, range_low=43)

    def test_the_lowest_note_is_followed(self):
        first = chord([45, 52, 57], seconds=0.8, amplitude=0.1, onset=0.05)
        second = chord([50, 57, 62], seconds=0.8, amplitude=0.1, onset=0.01)
        lower = chord([40, 52, 56], seconds=0.8, amplitude=0.1, onset=0.01)
        signal = np.concatenate([first, second, lower, np.zeros(RATE // 2, np.float32)])
        seen = {}

        def look(plugin, start):
            seen[start] = int(plugin.get("lowest_note"))

        plugin = Plugin(**only("down1_level", lowest_only=1))
        _, out = plugin.run(signal, each_block=look)
        at = lambda t: seen[min(seen, key=lambda s: abs(s - t * RATE))]
        self.assertEqual([at(0.5), at(1.3), at(2.1), at(2.85)], [45, 50, 40, 0])
        for start, wanted, others in ((0.35, 45, [52, 57]), (1.15, 50, [57, 62]), (1.95, 40, [52, 56])):
            part = out[int(start * RATE):int((start + 0.4) * RATE)]
            self.assertLess(abs(db(amplitude_at(part, hz(wanted) / 2) / 0.1)), 2.5)
            for note in others:
                if abs(hz(note) / 2 - hz(wanted)) > 10:
                    self.assertLess(db(amplitude_at(part, hz(note) / 2) / 0.1), -18.0)

    def test_jumping_to_another_range_does_not_click(self):
        # as a preset does: from one end of the neck to the other at once, while notes ring
        signal = chord(self.CHORD, seconds=3.0, amplitude=0.1)
        for offset in range(0, 6400, 800):
            with self.subTest(offset=offset):
                def jump(plugin, start):
                    high = start >= RATE + offset and start < 2 * RATE + offset
                    plugin.set(range_low=70 if high else 40, range_high=80 if high else 48)

                _, out = Plugin(**only("down1_level")).run(signal, block=32, each_block=jump)
                self.assertLess(np.max(np.abs(np.diff(out))), 0.012)

    def test_moving_the_range_while_playing_does_not_click(self):
        signal = chord(self.CHORD, seconds=4.0, amplitude=0.1)

        def move(plugin, start):
            step = (start // 4096) % 24
            plugin.set(range_low=35 + step, range_high=45 + step, lowest_only=(start // 30000) % 2,
                       mode=(start // 50000) % 2)

        _, out = Plugin(**only("down1_level")).run(signal, each_block=move)
        # a sine of this level and below 1 kHz moves less than 0.03 from a sample to the next
        self.assertLess(np.max(np.abs(np.diff(out))), 0.04)


class Outputs(unittest.TestCase):
    SIGNAL = chord([40, 52], seconds=1.0, amplitude=0.2)

    def test_out_has_both_and_octave_out_only_the_octaves(self):
        out, octave = Plugin().run(self.SIGNAL)
        late = slice(RATE // 2, None)
        np.testing.assert_allclose(out[late], (self.SIGNAL + octave)[late], atol=1e-5)
        self.assertGreater(np.abs(octave[late]).max(), 0.1)
        self.assertLess(amplitude_at(octave[late], hz(40)), 0.01)

    def test_split_takes_the_octaves_out_of_out(self):
        out, octave = Plugin(split=1).run(self.SIGNAL)
        late = slice(RATE // 2, None)
        np.testing.assert_allclose(out[late], self.SIGNAL[late], atol=1e-5)
        self.assertGreater(np.abs(octave[late]).max(), 0.1)

    def test_the_direct_level(self):
        for level, gain in ((-60, 0.0), (-6, 0.501), (6, 1.995)):
            with self.subTest(level=level):
                out, _ = Plugin(direct_level=level, split=1).run(self.SIGNAL)
                np.testing.assert_allclose(out[RATE // 2:], gain * self.SIGNAL[RATE // 2:], atol=1e-3)

    def test_bypass(self):
        out, octave = Plugin(enabled=0, direct_level=-60, split=1).run(self.SIGNAL)
        np.testing.assert_allclose(out[RATE // 10:], self.SIGNAL[RATE // 10:], atol=1e-5)
        self.assertEqual(np.abs(octave).max(), 0.0)

    def test_tone_darkens_the_octaves_only(self):
        x = tone(float(hz(76)), 1.5)
        f = float(hz(76)) / 2
        _, open_ = Plugin(range_high=88).run(x)
        out, closed = Plugin(range_high=88, tone=100).run(x)
        self.assertLess(db(amplitude_at(steady(closed), f) / amplitude_at(steady(open_), f)), -18)
        self.assertLess(abs(db(amplitude_at(steady(out), 2 * f) / 0.2)), 0.5)

    def test_processing_in_place(self):
        out, octave = Plugin().run(self.SIGNAL)
        same, octave_same = Plugin().run(self.SIGNAL, in_place=True)
        np.testing.assert_array_equal(out, same)
        np.testing.assert_array_equal(octave, octave_same)


class Robustness(unittest.TestCase):
    def test_any_block_size_gives_the_same_sound(self):
        signal = chord([40, 47, 56], seconds=1.0, amplitude=0.15)
        _, reference = Plugin().run(signal, block=128)
        for block in (1, 7, 64, 256, 1024, 8192):
            with self.subTest(block=block):
                _, octave = Plugin().run(signal, block=block)
                late = slice(RATE // 4, None)
                self.assertLess(np.abs(octave[late] - reference[late]).max(), 2e-3)

    def test_other_sample_rates(self):
        for rate in (44100, 88200, 96000, 192000):
            for voice, ratio in VOICES.items():
                for note in (33, 45, 64):
                    with self.subTest(rate=rate, voice=voice, note=note):
                        f = float(hz(note))
                        _, out = Plugin(rate, **only(voice)).run(tone(f, 1.5, rate=rate))
                        s = steady(out, rate)
                        self.assertLess(abs(db(amplitude_at(s, f * ratio, rate) / 0.2)), 2.0)
                        self.assertGreater(purity(s, [f * ratio], rate), 0.96)

    def test_silence_stays_silent_and_cheap(self):
        plugin = Plugin(down2_level=0, up1_level=0, range_high=88)
        plugin.run(chord([40, 52], seconds=0.5))
        plugin.run(np.zeros(10 * RATE, np.float32))
        start = time.process_time()
        out, octave = plugin.run(np.zeros(10 * RATE, np.float32))
        self.assertLess(time.process_time() - start, 2.0, "denormals?")
        self.assertLess(np.abs(octave).max(), 1e-6)
        self.assertLess(np.abs(out).max(), 1e-6)

    def test_broken_input_does_not_stay_in_the_filters(self):
        signal = tone(float(hz(40)), 2.0)
        broken = signal.copy()
        broken[1000:1010] = [np.nan, np.inf, -np.inf, 1e30, -1e30] * 2
        _, octave = Plugin(split=1).run(broken)
        self.assertTrue(np.isfinite(octave).all())
        self.assertLess(abs(db(amplitude_at(steady(octave), hz(40) / 2) / 0.2)), 1.5)

    def test_random_controls_and_loud_noise(self):
        random = np.random.default_rng(1)
        signal = random.uniform(-1, 1, 20 * RATE).astype(np.float32)

        def shake(plugin, start):
            if start % 2048 == 0:
                plugin.set(enabled=random.integers(2), range_low=random.integers(0, 130),
                           range_high=random.integers(0, 130), lowest_only=random.integers(2), mode=random.integers(2),
                           direct_level=random.uniform(-80, 30), down1_level=random.uniform(-80, 30),
                           down2_level=random.uniform(-80, 30), up1_level=random.uniform(-80, 30),
                           tone=random.uniform(0, 30000), split=random.integers(2))

        out, octave = Plugin().run(signal, each_block=shake)
        for buffer in (out, octave):
            self.assertTrue(np.isfinite(buffer).all())
            self.assertLess(np.abs(buffer).max(), 40.0)


@unittest.skipUnless((DATA / "audio").is_dir(), "no recordings: python3 tools/octaver-test/fetch_audio.py")
class Recordings(unittest.TestCase):
    """Real guitar (GuitarSet), judged by its note by note annotation. The limits are a little looser than what was
    measured when they were written (see README.md), so they catch a regression without breaking on another compiler."""

    @classmethod
    def setUpClass(cls):
        cls.takes = takes()

    def measure(self, ranges=RANGES, **controls):
        results = []
        for low, high in ranges.values():
            for take in self.takes:
                plugin = Plugin(range_low=low, range_high=high, direct_level=-60, **controls)
                _, octave = plugin.run(take.audio, block=256)
                self.assertTrue(np.isfinite(octave).all())
                results.append(evaluate(take, octave, low, high, lowest_only=bool(controls.get("lowest_only"))))
        result = score(results)
        print(f"\n    {controls or 'poly'}: {result}", flush=True)
        return result

    def test_the_range_on_real_playing(self):
        result = self.measure()
        self.assertLess(abs(result.inside_db), 1.5, "level of the notes of the range")
        self.assertLess(result.outside_db, -40.0, "level of the other notes")
        self.assertGreater(result.hit, 0.98)
        self.assertLess(result.false, 0.035)
        self.assertGreater(result.clean, 0.85)

    def test_lowest_note_only_on_real_playing(self):
        result = self.measure(lowest_only=1)
        self.assertLess(abs(result.inside_db), 1.5)
        self.assertGreater(result.hit, 0.90)
        self.assertLess(result.false, 0.025)


if __name__ == "__main__":
    if not PLUGIN_BINARY.exists():
        raise SystemExit(f"{PLUGIN_BINARY} is missing: cd plugins && make build-range-octaver")
    unittest.main(verbosity=2)
