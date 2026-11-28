#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Tests of Mod Terrarium Poly Octave: that "Less CPU" sounds as terrarium-poly-octave does and costs less, that the
other modes answer sooner without losing level or much of the separation of notes, and that the plugin behaves in a host.

    make -C plugins submodules && make -C plugins build-mod-terrarium-poly-octave build-terrarium-poly-octave
    sh tools/octaver-test/third_party/terrarium.sh      # the reference: the project's code as written (C++20)
    python3 tools/octaver-test/test_mod_terrarium.py    # `--table` prints the measurements of the modes

The limits come from the measurements of the table in plugins/src/mod-terrarium/mt-dsp.md. A change that only passes with
looser limits is a regression to explain.
"""
import ctypes
import functools
import re
import sys
import time
import unittest

import numpy as np
from scipy import signal as sp

import mod_terrarium as mt
import test_terrarium_port as port
from measure import RATE, amplitude_at, chord, db, evaluate, hz, onset_delay, purity, takes, tone
from octaver import ROOT, _Descriptor

BINARY = ROOT / "plugins/resources/mod-terrarium-poly-octave.lv2/mod-terrarium-poly-octave.so"
URI = b"http://srmourasilva.github.io/plugins/mod-terrarium-poly-octave"
CONTROLS = ["enabled", "dry", "down2", "down1", "up1", "mode"]
DEFAULTS = dict(enabled=1, dry=0.5, down2=0, down1=0.5, up1=0, mode=0)
VOICES = {"down1": 0.5, "down2": 0.25, "up1": 2.0}     # the pitch of each voice, times that of the note
PARTIALS = (1.0, 0.5, 0.35, 0.2, 0.1)
NOTES = range(40, 77)
CLOSE = ([40, 43], [40, 44], [40, 47], [45, 48], [43, 47, 50], [48, 52, 55], [52, 53])
HAS_RECORDINGS = (port.DATA / "audio").is_dir()


class Plugin(port.Port):
    def __init__(self, rate=RATE, binary=None, **controls):
        library = ctypes.CDLL(str(binary or BINARY))
        library.lv2_descriptor.restype = ctypes.POINTER(_Descriptor)
        library.lv2_descriptor.argtypes = [ctypes.c_uint32]
        self.descriptor = library.lv2_descriptor(0).contents
        assert self.descriptor.uri == URI
        assert not library.lv2_descriptor(1)
        features = (ctypes.c_void_p * 1)(None)
        self.handle = self.descriptor.instantiate(None, rate, b"", ctypes.byref(features))
        assert self.handle
        self.controls = {name: ctypes.c_float(controls.get(name, DEFAULTS[name])) for name in CONTROLS}
        for index, name in enumerate(CONTROLS, 2):
            self.descriptor.connect_port(self.handle, index, ctypes.byref(self.controls[name]))
        self.descriptor.activate(self.handle)


def voices_alone(mode, voice, level=0.5, **kwargs):
    return Plugin(mode=mode, **{**dict(dry=0, down1=0), voice: level}, **kwargs)


HIGH_PASS = sp.butter(4, 25, "highpass", fs=RATE, output="sos")


def without_offset(x):
    """The voice up has a constant offset after the start of a note (in the project too): left out of the measurements."""
    return sp.sosfiltfilt(HIGH_PASS, x)


@functools.lru_cache(maxsize=None)
def measured(mode, voice):
    """(mean level in dB over the neck, median delay in ms, purity) of one voice of a mode, on notes with partials."""
    levels, delays, pure = [], [], []
    for note in NOTES:
        f = float(hz(note))
        out = without_offset(mt.Dsp(mode).process(tone(f, 1.6, partials=PARTIALS, amplitude=0.12), **{voice: 1.0}))
        part = out[int(0.6 * RATE):int(1.5 * RATE)]
        levels.append(db(np.sqrt(2 * np.mean(part ** 2)) / 0.12))
        delays.append(onset_delay(out, 0.1))
        pure.append(purity(part, [f * VOICES[voice] * k for k in range(1, 6)], width=3.0))
    return float(np.mean(levels)), float(np.median(delays)), float(np.mean(pure))


@functools.lru_cache(maxsize=None)
def separation(mode, voice):
    """The share of the energy of a voice that is where the octaves of close notes belong."""
    pure = []
    for notes in CLOSE:
        x = sum(tone(float(hz(n)), 2.0, amplitude=0.08, partials=PARTIALS) for n in notes).astype(np.float32)
        out = without_offset(mt.Dsp(mode).process(x, **{voice: 1.0}))[int(0.6 * RATE):int(1.9 * RATE)]
        pure.append(purity(out, [float(hz(n)) * k * VOICES[voice] for n in notes for k in range(1, 6)], width=2.5))
    return float(np.mean(pure))


@functools.lru_cache(maxsize=None)
def on_recordings(mode):
    """(median level of the notes against theirs in dB, share of the energy where octaves belong), the voice -1."""
    inside, clean = [], []
    for take in takes()[::2]:
        audio = take.audio[:12 * RATE]
        take = type(take)(take.name, audio, take.notes)
        result = evaluate(take, mt.Dsp(mode).process(audio, down1=1.0), 40, 88, latency=0.01)
        inside += result[0]
        clean += result[2]
    return float(np.median(inside)), float(np.mean(clean))


@unittest.skipUnless(port.REFERENCE.exists(), "no reference: sh tools/octaver-test/third_party/terrarium.sh")
class LessCpuIsTheProject(port.Faithful):
    """The same comparisons the faithful port passes (and one tighter), the plugin 5 samples later as the port is."""

    def both(self, signal, voices):
        gains = {name: port.level(voices[name]) if name in voices else 0.0 for name in ("up1", "down1", "down2")}
        expected = port.reference(signal, gains["up1"], gains["down1"], gains["down2"])
        got = Plugin(**{**dict(dry=0, down1=0), **voices}).run(signal, block=128)
        start, end = RATE // 5, len(signal) - 16
        expected, got = expected[start:end], got[start + port.DELAY:end + port.DELAY]
        self.assertGreater(np.abs(expected).max(), 0.01)
        return expected, got

    def same_samples(self, expected, got):
        self.assertLess(np.abs(got - expected).max() / np.abs(expected).max(), 4e-3)


class Modes(unittest.TestCase):
    def test_the_modes_answer_sooner(self):
        # at most this share of the delay of "Less CPU" (measured: 0.61, 0.66, 0.72 and 0.47, 0.61, 0.53)
        limits = {1: {"down1": 0.70, "down2": 0.75, "up1": 0.80}, 2: {"down1": 0.55, "down2": 0.70, "up1": 0.60}}
        for mode, voices in limits.items():
            for voice, share in voices.items():
                with self.subTest(mode=mt.MODES[mode], voice=voice):
                    self.assertLess(measured(mode, voice)[1], share * measured(0, voice)[1])

    def test_the_modes_keep_the_level_and_the_pitch(self):
        for mode in (1, 2):
            for voice in VOICES:
                with self.subTest(mode=mt.MODES[mode], voice=voice):
                    self.assertAlmostEqual(measured(mode, voice)[0], measured(0, voice)[0], delta=0.5)
                    self.assertGreater(measured(mode, voice)[2], 0.98)

    def test_close_notes_stay_apart(self):
        # measured: down 0.97/0.98 for both; up 0.94 (56 bands) and 0.85 (40 bands), against 0.93 with 80
        limits = {1: {"down1": 0.95, "down2": 0.96, "up1": 0.91}, 2: {"down1": 0.94, "down2": 0.95, "up1": 0.82}}
        for mode, voices in limits.items():
            for voice, least in voices.items():
                with self.subTest(mode=mt.MODES[mode], voice=voice):
                    self.assertGreater(separation(mode, voice), least)

    @unittest.skipUnless(HAS_RECORDINGS, "no recordings: python3 tools/octaver-test/fetch_audio.py")
    def test_recordings(self):
        level, clean = on_recordings(0)
        for mode in (1, 2):
            with self.subTest(mode=mt.MODES[mode]):
                self.assertAlmostEqual(on_recordings(mode)[0], level, delta=1.0)
                self.assertGreater(on_recordings(mode)[1], clean - 0.012)

    def test_short_filters_have_the_responses_of_the_project(self):
        text = (mt.SOURCES / "mt-filters.h").read_text()
        tables = {name: np.array([float(v) for v in re.findall(r"(-?[\d.]+e[-+]\d+)f", body)])
                  for name, body in re.findall(r"float (\w+)\[\d+\] = \{(.*?)\};", text, re.S)}

        def whole(kind, name):
            """The filters of a rate as one filter: the phases of the interpolators put back in turn."""
            phases = {"interpolator1": "ab", "interpolator2": "abc"}.get(name)
            if not phases:
                return tables[f"{kind}_{name}"]
            parts = [tables[f"{kind}_{name}{p}"] for p in phases]
            out = np.zeros(len(parts) * len(parts[0]))
            for i, part in enumerate(parts):
                out[i::len(parts)] = part
            return out

        for name, rate in (("decimator1", 48000), ("decimator2", 16000), ("interpolator1", 16000),
                           ("interpolator2", 48000)):
            with self.subTest(filter=name):
                f = np.linspace(0, rate / 2, 3000)
                linear, minimum = (np.abs(sp.freqz(whole(k, name), worN=f, fs=rate)[1]) for k in ("linear", "minimum"))
                passed = linear > 0.3 * linear[0]
                self.assertLess(np.abs(db(minimum[passed] / linear[passed])).max(), 0.1)
                stopped = linear < 3e-4 * linear[0]
                self.assertLess(db(minimum[stopped].max() / linear[0]), -68)


class Host(unittest.TestCase):
    SIGNAL = chord([40, 52], seconds=1.0, amplitude=0.2)

    def test_dry_alone_is_the_input_at_the_level_of_the_knob(self):
        for mode in range(3):
            out = Plugin(down1=0, mode=mode).run(self.SIGNAL)
            np.testing.assert_allclose(out[RATE // 4:], port.level(0.5) * self.SIGNAL[RATE // 4:], atol=1e-4)

    def test_knobs_at_the_minimum_are_silent(self):
        for mode in range(3):
            out = Plugin(dry=0, down1=0, mode=mode).run(self.SIGNAL)
            np.testing.assert_array_equal(out[RATE // 10:], 0)

    def test_off_is_the_input(self):
        out = Plugin(enabled=0, down2=1, up1=1).run(self.SIGNAL)
        np.testing.assert_array_equal(out, self.SIGNAL)

    def test_off_and_on_again(self):
        signal = tone(float(hz(52)), 3.0)
        plugin = Plugin(dry=0)
        first = plugin.run(signal[:RATE])
        plugin.controls["enabled"].value = 0
        off = plugin.run(signal[RATE:2 * RATE])
        np.testing.assert_array_equal(off[RATE // 10:], signal[RATE + RATE // 10:2 * RATE])
        plugin.controls["enabled"].value = 1
        again = plugin.run(signal[2 * RATE:])
        self.assertGreater(np.abs(again[RATE // 2:]).max(), 0.5 * np.abs(first[RATE // 2:]).max())
        self.assertLess(np.abs(np.diff(np.concatenate([off[-100:], again]))).max(), 0.1)

    def test_each_voice_sounds_at_its_pitch(self):
        for mode in range(3):
            for voice, ratio in VOICES.items():
                with self.subTest(mode=mt.MODES[mode], voice=voice):
                    f = float(hz(40))
                    out = voices_alone(mode, voice).run(tone(f, 1.5))
                    part = out[int(0.7 * RATE):int(1.4 * RATE)]
                    self.assertGreater(db(amplitude_at(part, f * ratio) / 0.2), -20)

    def test_changing_mode_while_playing(self):
        signal = tone(float(hz(52)), 4.0)
        for first, second in ((0, 1), (1, 2), (2, 0), (0, 2)):
            with self.subTest(first=first, second=second):
                plugin = Plugin(mode=first, dry=0, down1=0.5, up1=0.5)
                before = plugin.run(signal[:RATE])
                plugin.controls["mode"].value = second
                after = plugin.run(signal[RATE:2 * RATE])
                joined = np.concatenate([before[RATE // 2:], after])
                # no click: no step larger than the sound itself makes
                self.assertLess(np.abs(np.diff(joined)).max(), 1.5 * np.abs(np.diff(before[RATE // 2:])).max())
                # and then it is exactly the sound of the new mode (the same levels, however the bands began)
                fresh = Plugin(mode=second, dry=0, down1=0.5, up1=0.5).run(signal[:2 * RATE])
                self.assertAlmostEqual(db(np.std(after[RATE // 2:]) / np.std(fresh[3 * RATE // 2:])), 0, delta=1.0)

    def test_the_mode_asked_before_playing_is_the_one_that_plays(self):
        alone = [mt.Dsp(mode).process(self.SIGNAL, down1=port.level(0.5))[RATE // 4:] for mode in range(3)]
        for mode in range(3):
            out = Plugin(mode=mode, dry=0).run(self.SIGNAL)[RATE // 4:]
            # (the processing of the test is built by another compiler than the plugin may be: close, not equal)
            far = [np.abs(out - other).max() / np.abs(other).max() for other in alone]
            self.assertLess(far[mode], 4e-3)
            self.assertTrue(all(far[other] > 10 * far[mode] for other in range(3) if other != mode))

    def test_any_block_size_gives_the_same_sound(self):
        for mode in range(3):
            expected = Plugin(dry=0, mode=mode).run(self.SIGNAL, block=128)
            for block in (1, 5, 6, 7, 255, 257, 4096):
                with self.subTest(mode=mt.MODES[mode], block=block):
                    got = Plugin(dry=0, mode=mode).run(self.SIGNAL, block=block)
                    np.testing.assert_allclose(got[RATE // 4:], expected[RATE // 4:], atol=2e-5)

    def test_processing_in_place(self):
        for mode in range(3):
            np.testing.assert_array_equal(Plugin(mode=mode).run(self.SIGNAL),
                                          Plugin(mode=mode).run(self.SIGNAL, in_place=True))

    def test_silence_broken_input_and_other_rates(self):
        for mode in range(3):
            with self.subTest(mode=mt.MODES[mode]):
                plugin = Plugin(down2=0.5, up1=0.5, mode=mode)
                plugin.run(self.SIGNAL)
                plugin.run(np.zeros(5 * RATE, np.float32))
                start = time.process_time()
                quiet = plugin.run(np.zeros(5 * RATE, np.float32))
                self.assertLess(time.process_time() - start, 0.5, "denormals?")
                self.assertTrue(np.isfinite(quiet).all())
                self.assertLess(np.abs(quiet).max(), 1e-5)
                again = plugin.run(self.SIGNAL)
                self.assertTrue(np.isfinite(again).all())
                self.assertGreater(np.abs(again[RATE // 2:]).max(), 0.1)
                broken = tone(float(hz(52)), 2.0)
                broken[1000:1004] = [np.nan, np.inf, -np.inf, 1e30]
                out = Plugin(dry=0, down2=0.5, up1=0.5, mode=mode).run(broken)
                self.assertTrue(np.isfinite(out[2000:]).all())
                self.assertGreater(np.abs(out[RATE:]).max(), 0.05)
                for rate in (44100, 96000):
                    out = Plugin(rate, mode=mode, down2=0.5, up1=0.5).run(tone(float(hz(52)), 1.0, rate=rate))
                    self.assertTrue(np.isfinite(out).all())
                    self.assertLess(np.abs(out).max(), 2.0)

    def test_long_notes_do_not_drift(self):
        signal = tone(float(hz(45)), 20.0, partials=PARTIALS, amplitude=0.12)
        for mode in range(3):
            for voice in VOICES:
                with self.subTest(mode=mt.MODES[mode], voice=voice):
                    out = voices_alone(mode, voice).run(signal)
                    level = [db(np.std(out[s * RATE:(s + 1) * RATE])) for s in range(2, 20)]
                    self.assertLess(max(level) - min(level), 0.5)

    @unittest.skipUnless(port.BINARY.exists(), "the port is not built: make -C plugins build-terrarium-poly-octave")
    def test_costs_less_than_the_port(self):
        signal = np.tile(chord([40, 47, 52, 56], seconds=2.0, amplitude=0.1), 10)
        knobs = dict(dry=0.5, down2=0.5, down1=0.5, up1=0.5)

        def seconds(make):
            def once():
                plugin = make()
                start = time.process_time()
                plugin.run(signal, block=4096)     # few calls: their cost in Python is not the plugin's
                return time.process_time() - start
            return min(once() for _ in range(5))

        original = seconds(lambda: port.Port(**knobs))
        cost = [seconds(lambda: Plugin(mode=mode, **knobs)) for mode in range(3)]
        for mode in range(3):
            print(f"\n    {mt.MODES[mode]}: {original / cost[mode]:.1f} times cheaper than the port", end="")
        # (measured on an Apple M-series processor: above 4 for every mode)
        self.assertLess(cost[0], original / 2)
        self.assertLess(cost[2], 0.95 * cost[0])
        idle = seconds(lambda: Plugin(enabled=0, **knobs))
        self.assertLess(idle, cost[2] / 5)


def table():
    print("mode | voice | level dB | delay ms | pure | close notes")
    for mode in range(3):
        for voice in VOICES:
            level, delay, pure = measured(mode, voice)
            print(f"{mt.MODES[mode]} | {voice} | {level:.1f} | {delay:.1f} | {pure:.3f} | {separation(mode, voice):.3f}")
    if HAS_RECORDINGS:
        for mode in range(3):
            level, clean = on_recordings(mode)
            print(f"{mt.MODES[mode]} | recordings | {level:.1f} dB | clean {100 * clean:.1f} %")


if __name__ == "__main__":
    if "--table" in sys.argv:
        table()
        sys.exit()
    if not BINARY.exists():
        raise SystemExit(f"{BINARY} is missing: make -C plugins build-mod-terrarium-poly-octave")
    # (the tests of the port come with the class that is extended: only those of this file are run)
    del port.Faithful
    unittest.main(verbosity=2)
