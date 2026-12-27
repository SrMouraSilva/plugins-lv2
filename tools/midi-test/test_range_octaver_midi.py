#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Tests of Range Octaver MIDI, on the built plugin.

    cd plugins && make build-range-octaver-midi ...
    python3 tools/midi-test/fetch_data.py           # once: real recordings
    python3 tools/midi-test/test_range_octaver_midi.py

The limits are what the model that is shipped does, with room for the differences between compilers. One that only passes
with a looser limit is a regression to explain.
"""
import sys
import unittest

import numpy as np

import data
import evaluate
import separation
from data import HERE, RATE
from host import MIDI_PORT, Plugin

sys.path.insert(0, str(HERE.parent / "octaver-test"))
import measure  # noqa: E402

ON, OFF = 0x90, 0x80


def pluck(note, seconds=0.6, at=0.2, length=1.2, level=0.15):
    """Something like a plucked string: a note with six partials that decay, silence around it."""
    t = np.arange(int(length * RATE)) / RATE
    out = np.zeros_like(t)
    f = float(measure.hz(note))
    for k, amplitude in enumerate((1.0, 0.7, 0.5, 0.35, 0.25, 0.15), 1):
        out += amplitude * np.sin(2 * np.pi * f * k * t + k) * np.exp(-np.maximum(t - at, 0) * (1.5 + 0.6 * k))
    envelope = np.clip((t - at) / 0.003, 0, 1) * np.clip((at + seconds - t) / 0.02, 0, 1)
    return (level * out * envelope).astype(np.float32)


def started(plugin):
    return [(time, note) for time, status, note, _ in plugin.midi if status & 0xF0 == ON]


def power(x, frequency, a=0.3, b=0.7):
    return measure.amplitude_at(x[int(a * RATE): int(b * RATE)], frequency)


class Midi(unittest.TestCase):
    def test_a_note_is_sent_once_and_ends(self):
        for note in (40, 45, 47):
            plugin = Plugin()
            plugin.run(pluck(note))
            self.assertEqual([n for _, n in started(plugin)], [note])
            self.assertEqual(plugin.sounding(), set())
            late = (started(plugin)[0][0] / RATE - 0.2) * 1000
            self.assertLess(late, 120, f"{note}: {late:.0f} ms")
            self.assertGreater(late, 0)

    def test_only_the_notes_of_the_range(self):
        both = pluck(40) + pluck(64)
        plugin = Plugin(range_low=40, range_high=47)
        plugin.run(both)
        self.assertEqual({n for _, n in started(plugin)}, {40})
        plugin = Plugin(range_low=40, range_high=47, midi_notes=2)
        plugin.run(both)
        self.assertLessEqual({40, 64}, {n for _, n in started(plugin)})
        plugin = Plugin(midi_notes=0)
        plugin.run(both)
        self.assertEqual(plugin.midi, [])

    def test_lowest_note_only(self):
        both = pluck(40) + pluck(47)
        plugin = Plugin(range_low=40, range_high=52, lowest_only=1)
        plugin.run(both)
        self.assertEqual(max(self.together(plugin)), 1)
        self.assertIn(40, {n for _, n in started(plugin)})
        plugin = Plugin(range_low=40, range_high=52)
        plugin.run(both)
        self.assertEqual({n for _, n in started(plugin)}, {40, 47})

    def together(self, plugin):
        """How many MIDI notes sound, after each moment at which something is sent."""
        count, after = 0, {}
        for time, status, _, _ in plugin.midi:
            count += 1 if status & 0xF0 == ON else -1
            after[time] = count
        return [0, *after.values()]

    def test_channel_transpose_and_velocity(self):
        plugin = Plugin(midi_channel=5, midi_transpose=-12, midi_velocity=99)
        plugin.run(pluck(45))
        ons = [m for m in plugin.midi if m[1] & 0xF0 == ON]
        self.assertEqual([(m[1] & 15, m[2], m[3]) for m in ons], [(4, 33, 99)])
        self.assertEqual(plugin.sounding(), set())

    def test_velocity_follows_the_level(self):
        found = []
        for level in (0.01, 0.2):
            plugin = Plugin()
            plugin.run(pluck(45, level=level))
            found.append([m[3] for m in plugin.midi if m[1] & 0xF0 == ON][0])
        self.assertLess(found[0], found[1] - 20, found)

    def test_a_host_without_a_worker(self):
        plugin = Plugin(worker=None)
        plugin.run(pluck(45))
        self.assertEqual([n for _, n in started(plugin)], [45])
        self.assertEqual(plugin.sounding(), set())

    def test_no_note_is_left_hanging(self):
        """Everything is changed while notes sound, with the worker late and sometimes far behind."""
        random = np.random.default_rng(5)
        take = data.guitarset(("05",))[0]
        audio = take.audio()[: 20 * RATE]
        for delay, drop in ((0, 0), (5, 0), (200, 0), (0, 0.2)):
            plugin = Plugin(worker=delay, range_low=40, range_high=70)
            plugin.drop = drop

            def change(p, start):
                if random.random() < 0.03:
                    name = random.choice(["enabled", "midi_notes", "midi_channel", "midi_transpose", "range_low",
                                          "range_high", "detection", "lowest_only"])
                    _, _, low, high = next(port for port in p.ports if port[0] == name)
                    p.set(**{name: int(random.integers(low, high + 1))})
                if random.random() < 0.002:
                    p.descriptor.activate(p.handle)

            for part in np.array_split(audio, 20):
                plugin.run(part, block=int(random.choice([16, 64, 128, 256, 1024])), each_block=change)
                # every message paired, whatever happened (activate forgets what was sent, as a host expects)
            plugin.midi.clear()
            plugin.drop = 0
            plugin.descriptor.activate(plugin.handle)
            plugin.set(enabled=1, midi_notes=2, detection=1)
            plugin.run(audio[: 5 * RATE])
            plugin.run(np.zeros(3 * RATE))
            self.assertEqual(plugin.sounding(), set(), f"delay {delay}")

    def test_a_slow_worker_recovers(self):
        """So slow that the audio waiting for it overflows: the notes heard after it catches up are right."""
        plugin = Plugin(worker=400)
        plugin.run(np.zeros(3 * RATE))
        plugin.worker_delay = 0
        plugin.run(np.zeros(2 * RATE))
        plugin.midi.clear()
        plugin.run(pluck(45))
        self.assertEqual([n for _, n in started(plugin)], [45])
        self.assertEqual(plugin.sounding(), set())

    def test_bypass_and_off_end_the_notes(self):
        for change in (dict(enabled=0), dict(midi_notes=0)):
            plugin = Plugin()
            signal = pluck(45, seconds=1.5, length=1.0)
            plugin.run(signal[: int(0.6 * RATE)])
            self.assertEqual(len(plugin.sounding()), 1)
            plugin.set(**change)
            plugin.run(signal[int(0.6 * RATE): int(0.7 * RATE)])
            self.assertEqual(plugin.sounding(), set(), change)

    def test_real_playing(self):
        """The notes of takes the model was not trained on, as the plugin sends them."""
        tally = evaluate.Tally()
        for take in data.guitarset(("05",))[::6]:
            plugin = Plugin(midi_notes=2, range_low=28, range_high=88)
            plugin.run(take.audio())
            notes, open_notes = [], {}
            for time, status, note, _ in plugin.midi:
                if status & 0xF0 == ON:
                    open_notes[note] = time / RATE
                else:
                    notes.append((open_notes.pop(note), time / RATE, note))
            tally.add(take.notes, sorted(notes))
        result = tally.result()
        print("\nreal playing:", {k: round(v, 3) for k, v in result.items() if isinstance(v, float)})
        self.assertGreater(result["found"], LIMITS["found"])
        self.assertGreater(result["frame"], LIMITS["frame"])
        self.assertLess(result["latency_ms"], LIMITS["latency_ms"])


# measured: found 0.858, frame 0.801, latency 43 ms
LIMITS = {"found": 0.80, "frame": 0.76, "latency_ms": 70.0}


class Sound(unittest.TestCase):
    def test_bypass_is_the_input(self):
        signal = pluck(45) + pluck(64)
        plugin = Plugin(enabled=0)
        out, octaves, separated = plugin.run(signal)
        self.assertLess(np.abs(out - signal)[RATE // 10:].max(), 1e-4)
        self.assertLess(max(np.abs(octaves[RATE // 10:]).max(), np.abs(separated[RATE // 10:]).max()), 1e-4)

    def test_range_out_holds_the_range(self):
        signal = pluck(45, seconds=0.8) + pluck(68, seconds=0.8)
        f_in, f_out = float(measure.hz(45)), float(measure.hz(68))
        for heavy in (0, 1):
            _, _, separated = Plugin(range_low=40, range_high=52, heavy=heavy).run(signal)
            for k in (1, 2, 3):
                self.assertGreater(measure.db(power(separated, k * f_in) / power(signal, k * f_in)), -6, f"partial {k}")
            # the other note is a semitone from the fourth harmonic of the note of the range, which is heard: -23 dB there
            for k, limit in ((1, -20), (2, -25)):
                self.assertLess(measure.db(power(separated, k * f_out) / power(signal, k * f_out)), limit, f"other {k}")

    def test_range_out_is_the_note_as_played(self):
        """A note of the range and one outside it whose harmonics fall near: the range is close to its note alone, the more so
        in the heavy mode."""
        for inside, outside in ((45, 68), (45, 61), (43, 59), (47, 64)):
            wanted = pluck(inside, seconds=1.2)
            for heavy, limit in ((0, 6.5), (1, 9.2)):
                plugin = Plugin(range_low=40, range_high=52, heavy=heavy)
                _, _, separated = plugin.run(wanted + pluck(outside, seconds=1.2))
                estimate, reference, _ = separation.aligned(separated, wanted)
                self.assertGreater(separation.si_sdr(estimate, reference), limit, f"{inside} with {outside}, heavy {heavy}")

    def test_heavy_changes_only_range_out_and_without_a_click(self):
        signal = pluck(45, seconds=1.0, length=1.4) + pluck(68, seconds=1.0, length=1.4)

        def switch(plugin, start):
            plugin.set(heavy=start // 6400 % 2)

        plugins = [Plugin(range_low=40, range_high=52) for _ in range(2)]
        plugins.append(Plugin(range_low=40, range_high=52, heavy=1))
        runs = [plugin.run(signal, each_block=switch if i == 1 else None) for i, plugin in enumerate(plugins)]
        for plugin, run in zip(plugins[1:], runs[1:]):
            self.assertEqual(plugin.midi, plugins[0].midi)
            self.assertTrue(np.array_equal(run[0], runs[0][0]) and np.array_equal(run[1], runs[0][1]))
        steps = [np.abs(np.diff(run[2])).max() for run in runs]
        self.assertLess(steps[1], 1.3 * max(steps[0], steps[2]))

    def test_harmonics_need_detection(self):
        signal = pluck(45, seconds=0.8)
        f = float(measure.hz(45))
        for changes in (dict(detection=0), dict(harmonics=0), dict(detection=0, heavy=1), dict(harmonics=0, heavy=1)):
            _, _, separated = Plugin(range_low=40, range_high=47, **changes).run(signal)
            self.assertGreater(measure.db(power(separated, f) / power(signal, f)), -4, changes)
            self.assertLess(measure.db(power(separated, 3 * f) / power(signal, 3 * f)), -25, changes)

    def test_octave(self):
        signal = pluck(45, seconds=0.8)
        _, octaves, _ = Plugin(range_low=40, range_high=52, harmonics=0).run(signal)
        f = float(measure.hz(45))
        self.assertGreater(measure.db(power(octaves, f / 2) / power(signal, f)), -4)

    def test_the_sound_does_not_wait_for_the_detector(self):
        """The first milliseconds of Range Out are the same however late the detector answers."""
        signal = pluck(45) + pluck(64)
        first = [Plugin(worker=w).run(signal[: int(0.225 * RATE)])[2] for w in (0, 1000)]
        self.assertTrue(np.array_equal(*first))
        self.assertGreater(np.abs(first[0]).max(), 0.005)

    def test_notes_do_not_wait_for_more_than_a_block(self):
        """With a worker that is quick, a note comes at most a block after the detector could tell it, whatever the block."""
        def first_note(rate, signal, worker, block):
            plugin = Plugin(rate, worker=worker, midi_notes=2, range_low=28, range_high=88)
            plugin.run(signal, block=block)
            return next(time for time, status, *_ in plugin.midi if status & 0xF0 == ON)

        for rate in (44100, 48000, 96000):
            for at in (0.2, 0.2137, 0.2291):
                signal = pluck(45, at=at, length=0.6)
                soonest = first_note(rate, signal, None, 16)
                for block in (32, 64, 128, 256, 512):
                    with self.subTest(rate=rate, at=at, block=block):
                        self.assertLessEqual(first_note(rate, signal, 0, block) - soonest, block + 16)

    def test_in_place_any_block_any_rate(self):
        for rate, heavy in ((44100, 0), (48000, 0), (96000, 0), (44100, 1), (48000, 1), (96000, 1)):
            signal = pluck(45)
            reference = Plugin(rate, worker=None, heavy=heavy).run(signal, block=64)
            same = Plugin(rate, worker=None, heavy=heavy).run(signal, block=64, in_place=True)
            for a, b in zip(reference, same):
                self.assertTrue(np.array_equal(a, b))
            for block in (1, 17, 4096):
                for a in Plugin(rate, heavy=heavy).run(signal, block=block):
                    self.assertTrue(np.isfinite(a).all())

    def test_bad_input(self):
        for heavy in (0, 1):
            with self.subTest(heavy=heavy):
                signal = pluck(45)
                signal[5000:5100] = np.nan
                signal[9000] = np.inf
                plugin = Plugin(harmonics=100, up1_level=0, down2_level=0, heavy=heavy)
                outputs = plugin.run(signal)
                self.assertTrue(all(np.isfinite(o[12000:]).all() for o in outputs[1:]))
                _, octaves, separated = plugin.run(pluck(45))
                self.assertTrue(np.isfinite(octaves).all() and np.isfinite(separated).all())
                self.assertGreater(np.abs(separated).max(), 0.01)

    def test_silence(self):
        for heavy in (0, 1):
            with self.subTest(heavy=heavy):
                plugin = Plugin(midi_notes=2, heavy=heavy)
                outputs = plugin.run(np.zeros(3 * RATE))
                self.assertEqual(plugin.midi, [])
                self.assertTrue(all(np.abs(o).max() < 1e-6 for o in outputs))
                noise = (np.random.default_rng(1).standard_normal(3 * RATE) * 1e-4).astype(np.float32)
                plugin.run(noise)
                self.assertEqual(plugin.midi, [], "a quiet hiss makes notes")


if __name__ == "__main__":
    unittest.main(verbosity=2)
