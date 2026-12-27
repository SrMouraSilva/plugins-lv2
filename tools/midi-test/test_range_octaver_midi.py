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
        plugin = Plugin(range_low=40, range_high=52, take=1)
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
                                          "range_high", "detection", "take", "mode", "direct_sound", "heavy"])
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


class SingleNote(unittest.TestCase):
    """The switch for one note at a time (single.c), and the direct sound that covers for the synth."""

    def play(self, signal, rate=48000, **controls):
        plugin = Plugin(rate, midi_notes=2, range_low=23, range_high=88, mode=1, **controls)
        plugin.run(signal)
        return plugin

    def test_every_note_from_the_b_string_of_a_bass(self):
        for note in (23, 25, 28, 33, 40, 52, 64, 76, 88):
            for worker in (0, None):
                plugin = self.play(pluck(note, seconds=0.7, length=1.4), worker=worker)
                self.assertEqual([n for _, n in started(plugin)], [note])
                self.assertEqual(plugin.sounding(), set())
                late = (started(plugin)[0][0] / RATE - 0.2) * 1000
                self.assertLess(late, 105 if note < 28 else 80 if note < 40 else 50, note)

    def test_sooner_than_the_network(self):
        for note in (40, 45, 52, 64):
            plugin = Plugin(midi_notes=2, range_low=23, range_high=88)
            plugin.run(pluck(note))
            self.assertLess(started(self.play(pluck(note)))[0][0], started(plugin)[0][0] - 0.005 * RATE, note)

    def test_a_line_is_one_note_at_a_time(self):
        line = [40, 43, 45, 45, 47, 52]
        signal = sum(pluck(note, seconds=0.28, at=0.2 + 0.3 * i, length=2.5) for i, note in enumerate(line))
        plugin = self.play(signal)
        self.assertEqual([n for _, n in started(plugin)], line)
        sounding = 0
        for _, status, *_ in plugin.midi:
            sounding += 1 if status & 0xF0 == ON else -1
            self.assertLessEqual(sounding, 1)

    def test_velocity_follows_the_level(self):
        found = [[m[3] for m in self.play(pluck(45, level=level)).midi if m[1] & 0xF0 == ON][0] for level in (0.01, 0.2)]
        self.assertLess(found[0], found[1] - 20, found)

    def test_changing_the_detector_ends_the_notes(self):
        plugin = Plugin()
        signal = pluck(45, seconds=1.5, length=1.4)
        plugin.run(signal[: int(0.6 * RATE)])
        self.assertEqual(len(plugin.sounding()), 1)
        plugin.set(mode=1)
        plugin.run(signal[int(0.6 * RATE): int(0.603 * RATE)])
        self.assertEqual(plugin.sounding(), set())
        plugin.run(signal[int(0.603 * RATE):])
        self.assertEqual(started(plugin)[-1][1], 45)

    def test_range_out_has_the_harmonics(self):
        signal = pluck(45, seconds=0.8)
        f = float(measure.hz(45))
        for heavy in (0, 1):
            _, _, separated = Plugin(range_low=40, range_high=52, heavy=heavy, mode=1).run(signal)
            for k in (1, 2, 3):
                self.assertGreater(measure.db(power(separated, k * f) / power(signal, k * f)), -6, f"partial {k}")

    def test_quick_and_vintage_start_the_octaves_sooner(self):
        """The octaves down of a picked note, against Single: sooner, at the right pitch, in Quick the same once it lasts."""
        def level(x, note):
            pitch = float(measure.hz(note))
            return np.sqrt(np.maximum(np.convolve(x.astype(float) ** 2, np.ones(480) / 480, mode="same"), 0)), pitch

        for note in (28, 35, 40, 45, 52):
            signal = pluck(note, seconds=0.9, length=2.0)
            for voice, share in (("down1_level", 2), ("down2_level", 4)):
                levels = {**{v: -60 for v in ("down1_level", "down2_level", "up1_level")}, voice: 0}
                outs = [Plugin(mode=mode, range_low=28, range_high=52, **levels).run(signal)[1] for mode in (1, 2, 3)]
                reached = []
                for out in outs:
                    shape, pitch = level(out, note)
                    reached.append(np.argmax(shape > 0.5 * np.median(shape[int(0.4 * RATE): int(0.8 * RATE)])) / RATE * 1000)
                    late = out[int(0.4 * RATE): int(0.8 * RATE)]
                    with self.subTest(note=note, voice=voice, mode=len(reached)):
                        self.assertGreater(measure.db(power(late, pitch / share) / power(signal[int(0.4 * RATE): int(0.8 * RATE)], pitch)), -6)
                with self.subTest(note=note, voice=voice):
                    self.assertLess(max(reached[1:]), reached[0] - 4, reached)
                    # once the filters have taken over, the octave is theirs, one way round or the other
                    a, b = (o[int(0.45 * RATE): int(0.8 * RATE)] for o in outs[:2])
                    self.assertLess(min(np.abs(a - b).max(), np.abs(a + b).max()), 1e-4 + 1e-3 * np.abs(a).max())

    def test_quick_and_vintage_leave_the_other_notes_out(self):
        """No more of them than in Single, once the detector knows (a harmonic of a note under the range may be in it)."""
        level = lambda x: np.sqrt(np.mean(x[int(0.35 * RATE): int(0.9 * RATE)] ** 2))
        for note in (33, 60, 67):       # under the range, and over it
            signal = pluck(note, seconds=0.8, length=2.0)
            single, *others = [level(Plugin(mode=mode, range_low=40, range_high=52).run(signal)[1]) for mode in (1, 2, 3)]
            for mode, left in zip((2, 3), others):
                self.assertLess(left, 1.05 * single + 0.005 * level(signal), (mode, note))

    def test_quick_and_vintage_listen_without_detection(self):
        signal = pluck(60, seconds=0.8, length=2.0)
        out = Plugin(mode=3, detection=0, midi_notes=0, range_low=40, range_high=52).run(signal)[1]
        self.assertLess(np.abs(out[int(0.35 * RATE):]).max(), 0.02 * np.abs(signal).max())

    def test_the_other_outputs_do_not_depend_on_quick(self):
        """The octave up, Range Out, Out and MIDI of Single, Quick and Vintage are the same."""
        signal = pluck(45) + pluck(50, at=0.7)
        plugins = [Plugin(mode=mode, down1_level=-60, up1_level=0, range_low=40, range_high=52) for mode in (1, 2, 3)]
        outs = [plugin.run(signal) for plugin in plugins]
        for plugin, out in zip(plugins[1:], outs[1:]):
            self.assertEqual(plugin.midi, plugins[0].midi)
            for a, b in zip(outs[0], out):
                self.assertLess(np.abs(a - b).max(), 1e-6)

    def test_changing_between_the_ways_does_not_click(self):
        signal = pluck(45, seconds=1.6, length=2.5)
        plugin = Plugin(range_low=40, range_high=52, mode=1)
        way = lambda p, start: p.set(mode=1 + start // 9600 % 3)
        out = plugin.run(signal, each_block=way)[1]
        steady = max(np.abs(np.diff(Plugin(range_low=40, range_high=52, mode=m).run(signal)[1])).max() for m in (1, 2, 3))
        self.assertLess(np.abs(np.diff(out)).max(), 1.5 * steady)

    def test_the_direct_sound_covers_for_the_synth(self):
        """All of it until the note goes out, almost nothing after, and all of the next pick at once."""
        signal = pluck(45, seconds=0.5, length=1.6) + pluck(50, seconds=0.5, at=0.75, length=1.6)
        for single in (0, 1):
            plugin = Plugin(direct_sound=2, mode=single, down1_level=-60, range_low=40, range_high=52)
            out = plugin.run(signal)[0]
            starts = [time for time, _ in started(plugin)]
            self.assertEqual([n for _, n in started(plugin)], [45, 50])
            level = lambda x, a, b: np.sqrt(np.mean(x[int(a): int(b)] ** 2))
            for pick, note in zip((0.2 * RATE, 0.75 * RATE), starts):
                self.assertGreater(level(out, pick + 0.004 * RATE, note) / level(signal, pick + 0.004 * RATE, note), 0.9)
                quiet = note + 0.08 * RATE, pick + 0.4 * RATE
                self.assertLess(level(out, *quiet) / level(signal, *quiet), 0.03)
            self.assertLess(np.abs(np.diff(out)).max(), 1.2 * np.abs(np.diff(signal)).max())

    def test_nothing_covers_without_midi(self):
        signal = pluck(45)
        reference = Plugin(midi_notes=0).run(signal)[0]
        self.assertTrue(np.array_equal(reference, Plugin(midi_notes=0, direct_sound=2).run(signal)[0]))


class WithoutTheRange(unittest.TestCase):
    """Out without the notes of the range: the input a few milliseconds late, minus them."""

    ALONE = dict(down1_level=-60, direct_sound=1, range_low=40, range_high=52)

    def late(self, rate, signal):
        """The delay of Out in samples, found where there is nothing to take out."""
        out = Plugin(rate, **{**self.ALONE, "range_low": 23, "range_high": 24}).run(signal)[0]
        lags = range(int(0.005 * rate), int(0.009 * rate))
        body = slice(int(0.3 * RATE), int(0.8 * RATE))   # (the signal has that many samples at any rate)
        wrong = [np.sum((out[body] - signal[body.start - lag: body.stop - lag]) ** 2) for lag in lags]
        return lags[int(np.argmin(wrong))], min(wrong) / np.sum(signal[body] ** 2)

    def test_the_range_leaves_and_the_rest_stays(self):
        low, high = pluck(43, seconds=1.2), pluck(64, seconds=1.2)
        lag, wrong = self.late(48000, low + high)
        self.assertLess(wrong, 1e-3)
        for heavy in (0, 1):
            out = Plugin(heavy=heavy, **self.ALONE).run(low + high)[0]
            body = slice(int(0.45 * RATE), int(1.0 * RATE))
            for note, least, most in ((43, -200, -15), (64, -1.5, 1.5)):
                f = float(measure.hz(note))
                change = measure.db(power(out[body], f) / power((low + high)[body], f))
                self.assertTrue(least < change < most, f"note {note}, heavy {heavy}: {change:.1f} dB")

    def test_the_two_add_up_to_the_input(self):
        """In the Heavy mode, whatever the detector says. At any rate the delay is right."""
        for rate in (44100, 48000, 96000):
            signal = pluck(43, seconds=1.2) + pluck(64, seconds=1.2)
            lag, _ = self.late(rate, signal)
            self.assertAlmostEqual(lag / rate * 1000, 6.7, delta=0.1)
            out, _, separated = Plugin(rate, heavy=1, **self.ALONE).run(signal)
            whole = out + separated
            wrong = whole[lag + 9600:] - signal[9600: len(signal) - lag]
            self.assertLess(np.sqrt(np.mean(wrong ** 2)), 1e-4 * np.abs(signal).max() + 1e-6, rate)

    def test_the_other_outputs_do_not_change(self):
        signal = pluck(43) + pluck(64)
        for heavy in (0, 1):
            full = Plugin(heavy=heavy, **{**self.ALONE, "direct_sound": 0, "down1_level": 0}).run(signal)
            rest = Plugin(heavy=heavy, **{**self.ALONE, "down1_level": 0}).run(signal)
            self.assertTrue(np.array_equal(full[2], rest[2]), f"Range Out, heavy {heavy}")
            self.assertLess(np.abs(full[1] - rest[1]).max(), 1e-4)

    def test_whole_without_detection_or_bypassed(self):
        signal = pluck(43)
        self.assertLess(np.abs(Plugin(enabled=0, **self.ALONE).run(signal)[0][9600:] - signal[9600:]).max(), 1e-5)
        self.assertLess(np.abs(Plugin(detection=0, **self.ALONE).run(signal)[0][9600:] - signal[9600:]).max(), 1e-5)

    def test_no_click_when_it_changes(self):
        signal = pluck(43, seconds=1.6, length=1.8) + pluck(64, seconds=1.6, length=1.8)

        def change(plugin, start):
            plugin.set(direct_sound=start // 9600 % 3)

        out = Plugin(midi_notes=0, **self.ALONE).run(signal, each_block=change)[0]
        self.assertLess(np.abs(np.diff(out)).max(), 1.5 * np.abs(np.diff(signal)).max())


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
        def first_note(rate, signal, worker, block, single):
            plugin = Plugin(rate, worker=worker, midi_notes=2, mode=single, range_low=28, range_high=88)
            plugin.run(signal, block=block)
            return next(time for time, status, *_ in plugin.midi if status & 0xF0 == ON)

        for rate, single in ((44100, 0), (48000, 0), (96000, 0), (44100, 1), (48000, 1)):
            for at in (0.2, 0.2137, 0.2291):
                signal = pluck(45, at=at, length=0.6)
                soonest = first_note(rate, signal, None, 16, single)
                for block in (32, 64, 128, 256, 512):
                    with self.subTest(rate=rate, at=at, block=block, single=single):
                        self.assertLessEqual(first_note(rate, signal, 0, block, single) - soonest, block + 16)

    def test_in_place_any_block_any_rate(self):
        for rate, heavy, mode in ((44100, 0, 0), (48000, 0, 2), (96000, 0, 3), (44100, 1, 1), (48000, 1, 1), (96000, 1, 2), (44100, 0, 3)):
            signal = pluck(45)
            more = dict(heavy=heavy, mode=mode, direct_sound=heavy, down2_level=0)
            reference = Plugin(rate, worker=None, **more).run(signal, block=64)
            same = Plugin(rate, worker=None, **more).run(signal, block=64, in_place=True)
            for a, b in zip(reference, same):
                self.assertTrue(np.array_equal(a, b))
            for block in (1, 17, 4096):
                for a in Plugin(rate, **more).run(signal, block=block):
                    self.assertTrue(np.isfinite(a).all())

    def test_bad_input(self):
        for heavy, single in ((0, 0), (1, 0), (0, 1), (1, 1), (0, 2), (1, 3)):
            with self.subTest(heavy=heavy, single=single):
                signal = pluck(45)
                signal[5000:5100] = np.nan
                signal[9000] = np.inf
                plugin = Plugin(harmonics=100, up1_level=0, down2_level=0, heavy=heavy, mode=single, direct_sound=2 * (single > 0))
                outputs = plugin.run(signal)
                self.assertTrue(all(np.isfinite(o[12000:]).all() for o in outputs[1:]))
                _, octaves, separated = plugin.run(pluck(45))
                self.assertTrue(np.isfinite(octaves).all() and np.isfinite(separated).all())
                self.assertGreater(np.abs(separated).max(), 0.01)
                self.assertIn(45, {n for _, n in started(plugin)})

    def test_silence(self):
        for heavy, single in ((0, 0), (1, 0), (0, 1), (0, 2), (0, 3)):
            with self.subTest(heavy=heavy, single=single):
                plugin = Plugin(midi_notes=2, heavy=heavy, mode=single)
                outputs = plugin.run(np.zeros(3 * RATE))
                self.assertEqual(plugin.midi, [])
                self.assertTrue(all(np.abs(o).max() < 1e-6 for o in outputs))
                noise = (np.random.default_rng(1).standard_normal(3 * RATE) * 1e-4).astype(np.float32)
                plugin.run(noise)
                self.assertEqual(plugin.midi, [], "a quiet hiss makes notes")


if __name__ == "__main__":
    unittest.main(verbosity=2)
