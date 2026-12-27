#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Tests of Light Terrarium Poly Octave: that "Original" is terrarium-poly-octave, that "Optimized" sounds as it does and
costs less, that "Fast" and "Fastest" answer sooner without losing level or much of the separation of notes, and that
the plugin behaves in a host.

    make -C plugins submodules && make -C plugins build-light-terrarium-poly-octave
    sh tools/octaver-test/third_party/terrarium.sh      # the reference: the project's code as written (C++20)
    python3 tools/octaver-test/test_light_terrarium.py    # `--table` prints the measurements of the rewritten modes

The limits of the modes come from the measurements of the table in plugins/src/light-terrarium/lt-dsp.md. A change that only
passes with looser limits is a regression to explain.
"""
import ctypes
import functools
import re
import struct
import sys
import time
import unittest

import numpy as np
from scipy import signal as sp

import light_terrarium as lt
from measure import DATA, RATE, amplitude_at, chord, db, evaluate, hz, onset_delay, purity, takes, tone
from octaver import ROOT, _Descriptor

BINARY = ROOT / "plugins/resources/light-terrarium-poly-octave.lv2/light-terrarium-poly-octave.so"
URI = b"http://srmourasilva.github.io/plugins/light-terrarium-poly-octave"
REFERENCE = DATA / "third" / "terrarium.so"
CONTROLS = ["enabled", "dry", "down2", "down1", "up1", "mode"]
# The values of the port `mode`; the processing of the test (lt.Dsp) numbers the three rewritten ones from 0
MODE_NAMES = ("original", "optimized", "fast", "fastest")
ORIGINAL, OPTIMIZED, FAST, FASTEST = range(4)
DEFAULTS = dict(enabled=1, dry=0.5, down2=0, down1=0.5, up1=0, mode=OPTIMIZED)
DELAY = 5  # samples: the octaves of the plugin are this much later than those of the project's own code
VOICES = {"down1": 0.5, "down2": 0.25, "up1": 2.0}     # the pitch of each voice, times that of the note
PARTIALS = (1.0, 0.5, 0.35, 0.2, 0.1)
NOTES = range(40, 77)
CLOSE = ([40, 43], [40, 44], [40, 47], [45, 48], [43, 47, 50], [48, 52, 55], [52, 53])
HAS_RECORDINGS = (DATA / "audio").is_dir()


def level(position):
    """The gain of a knob position, as util/Mapping.h computes it (with the "fasterexp" of the Q library)."""
    f = lambda x: float(np.float32(x))
    offset = f(1 / 18)
    log_min = f(np.log(offset))
    p = f(1.442695040) * f(f(f(np.log(f(20 + offset)) - log_min) * position) + log_min)
    bits = int(f((1 << 23) * f(max(p, -126.0) + f(126.94269504))))
    return struct.unpack("f", struct.pack("I", bits))[0] - offset


def reference(signal, up1, down1, down2):
    library = ctypes.CDLL(str(REFERENCE))
    library.process.argtypes = [ctypes.c_double, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int] + [ctypes.c_float] * 3
    signal = np.ascontiguousarray(signal, np.float32)
    out = np.zeros_like(signal)
    library.process(RATE, signal.ctypes.data, out.ctypes.data, len(signal), up1, down1, down2)
    return out


def band_energies(x):
    """dB of the energy between the limits of third octaves, from 20 to 1600 Hz."""
    power = np.abs(np.fft.rfft(x)) ** 2
    axis = np.fft.rfftfreq(len(x), 1 / RATE)
    edges = 20 * 2 ** (np.arange(20) / 3)
    energies = np.array([power[(axis >= low) & (axis < high)].sum() for low, high in zip(edges[:-1], edges[1:])])
    return 10 * np.log10(energies + 1e-12)


class Plugin:
    """The built plugin, driven like a host does."""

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

    def __del__(self):
        if getattr(self, "handle", None):
            self.descriptor.cleanup(self.handle)

    def run(self, signal, block=128, in_place=False):
        signal = np.array(signal, np.float32)
        out = signal if in_place else np.zeros_like(signal)
        for start in range(0, len(signal), block):
            self.descriptor.connect_port(self.handle, 0, signal[start:].ctypes.data)
            self.descriptor.connect_port(self.handle, 1, out[start:].ctypes.data)
            self.descriptor.run(self.handle, min(block, len(signal) - start))
        return out


def voices_alone(mode, voice, knob=0.5):
    return Plugin(mode=mode, **{**dict(dry=0, down1=0), voice: knob})


HIGH_PASS = sp.butter(4, 25, "highpass", fs=RATE, output="sos")


def without_offset(x):
    """The voice up has a constant offset after the start of a note (in the project too): left out of the measurements."""
    return sp.sosfiltfilt(HIGH_PASS, x)


# (the measurements below are of the processing of the rewritten modes: 0 optimized, 1 fast, 2 fastest)

@functools.lru_cache(maxsize=None)
def measured(mode, voice):
    """(mean level in dB over the neck, median delay in ms, purity) of one voice of a mode, on notes with partials."""
    levels, delays, pure = [], [], []
    for note in NOTES:
        f = float(hz(note))
        out = without_offset(lt.Dsp(mode).process(tone(f, 1.6, partials=PARTIALS, amplitude=0.12), **{voice: 1.0}))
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
        out = without_offset(lt.Dsp(mode).process(x, **{voice: 1.0}))[int(0.6 * RATE):int(1.9 * RATE)]
        pure.append(purity(out, [float(hz(n)) * k * VOICES[voice] for n in notes for k in range(1, 6)], width=2.5))
    return float(np.mean(pure))


@functools.lru_cache(maxsize=None)
def on_recordings(mode):
    """(median level of the notes against theirs in dB, share of the energy where octaves belong), the voice -1."""
    inside, clean = [], []
    for take in takes()[::2]:
        audio = take.audio[:12 * RATE]
        take = type(take)(take.name, audio, take.notes)
        result = evaluate(take, lt.Dsp(mode).process(audio, down1=1.0), 40, 88, latency=0.01)
        inside += result[0]
        clean += result[2]
    return float(np.median(inside)), float(np.mean(clean))


@unittest.skipUnless(REFERENCE.exists(), "no reference: sh tools/octaver-test/third_party/terrarium.sh")
class OriginalIsTheProject(unittest.TestCase):
    """The plugin against the project's own code, built with a C++20 compiler and its own libraries; the plugin 5 samples
    later. The octaves down choose a sign in each band from the whole history of the samples, so the last bit of a
    rounding can turn a band over. Measured on the 12 recordings, the project built twice (with and without fused
    multiply-add) differs from itself in those voices by up to 60 % of the peak sample by sample, 0.5 dB in level and
    4.6 dB in a third octave. Sample by sample is therefore asked for the voice up, and for a short clean signal; for real
    recordings with the voices down, the plugin must be no further from the project than the project is from itself."""

    MODE = ORIGINAL
    SAMPLE_TOLERANCE = 5e-3
    VOICE_SETS = (dict(down1=0.5), dict(down2=0.5), dict(up1=0.5), dict(up1=0.3, down1=0.7, down2=0.4))

    def both(self, signal, voices):
        gains = {name: level(voices[name]) if name in voices else 0.0 for name in ("up1", "down1", "down2")}
        expected = reference(signal, gains["up1"], gains["down1"], gains["down2"])
        got = Plugin(**{**dict(dry=0, down1=0, mode=self.MODE), **voices}).run(signal, block=128)
        # after the gains have ramped in
        start, end = RATE // 5, len(signal) - 16
        expected, got = expected[start:end], got[start + DELAY:end + DELAY]
        self.assertGreater(np.abs(expected).max(), 0.01)
        return expected, got

    def same_samples(self, expected, got):
        self.assertLess(np.abs(got - expected).max() / np.abs(expected).max(), self.SAMPLE_TOLERANCE)

    def test_a_chord_is_the_same_sample_by_sample(self):
        for voices in self.VOICE_SETS:
            with self.subTest(**voices):
                self.same_samples(*self.both(chord([40, 47, 52, 56], seconds=2.0, amplitude=0.1), voices))

    @unittest.skipUnless(HAS_RECORDINGS, "no recordings: python3 tools/octaver-test/fetch_audio.py")
    def test_recordings(self):
        for take in takes()[:4]:
            for voices in self.VOICE_SETS:
                with self.subTest(signal=take.name, **voices):
                    expected, got = self.both(take.audio[:8 * RATE], voices)
                    if set(voices) == {"up1"}:
                        self.same_samples(expected, got)
                        continue
                    rms = lambda x: float(np.sqrt(np.mean(x ** 2)))
                    self.assertLess(abs(db(rms(got) / rms(expected))), 0.6)
                    theirs, ours = band_energies(expected), band_energies(got)
                    heard = theirs > theirs.max() - 30
                    self.assertLess(np.abs(ours - theirs)[heard].max(), 5.0)


@unittest.skipUnless(REFERENCE.exists(), "no reference: sh tools/octaver-test/third_party/terrarium.sh")
class OptimizedSoundsAsTheProject(OriginalIsTheProject):
    """The same comparisons, and one tighter."""

    MODE = OPTIMIZED
    SAMPLE_TOLERANCE = 4e-3


class Modes(unittest.TestCase):
    def test_the_fast_modes_answer_sooner(self):
        # at most this share of the delay of "Optimized" (measured: Fast 0.61, 0.66, 0.72; Fastest 0.47, 0.61, 0.53)
        limits = {1: {"down1": 0.70, "down2": 0.75, "up1": 0.80}, 2: {"down1": 0.55, "down2": 0.70, "up1": 0.60}}
        for mode, voices in limits.items():
            for voice, share in voices.items():
                with self.subTest(mode=lt.MODES[mode], voice=voice):
                    self.assertLess(measured(mode, voice)[1], share * measured(0, voice)[1])

    def test_the_fast_modes_keep_the_level_and_the_pitch(self):
        for mode in (1, 2):
            for voice in VOICES:
                with self.subTest(mode=lt.MODES[mode], voice=voice):
                    self.assertAlmostEqual(measured(mode, voice)[0], measured(0, voice)[0], delta=0.5)
                    self.assertGreater(measured(mode, voice)[2], 0.98)

    def test_close_notes_stay_apart(self):
        # measured: down 0.97/0.98 for both; up 0.94 (56 bands) and 0.85 (40 bands), against 0.93 with 80
        limits = {1: {"down1": 0.95, "down2": 0.96, "up1": 0.91}, 2: {"down1": 0.94, "down2": 0.95, "up1": 0.82}}
        for mode, voices in limits.items():
            for voice, least in voices.items():
                with self.subTest(mode=lt.MODES[mode], voice=voice):
                    self.assertGreater(separation(mode, voice), least)

    @unittest.skipUnless(HAS_RECORDINGS, "no recordings: python3 tools/octaver-test/fetch_audio.py")
    def test_recordings(self):
        heard, clean = on_recordings(0)
        for mode in (1, 2):
            with self.subTest(mode=lt.MODES[mode]):
                self.assertAlmostEqual(on_recordings(mode)[0], heard, delta=1.0)
                self.assertGreater(on_recordings(mode)[1], clean - 0.012)

    def test_short_filters_have_the_responses_of_the_project(self):
        text = (lt.SOURCES / "lt-filters.h").read_text()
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


def factory_presets():
    """What presets.ttl sets: {label: {control: value}}."""
    blocks = (BINARY.parent / "presets.ttl").read_text().split("a pset:Preset")[1:]
    return {re.search(r'rdfs:label "([^"]+)"', block)[1]:
            {name: float(value) for name, value in re.findall(r'lv2:symbol "(\w+)" ; pset:value (-?[\d.]+)', block)}
            for block in blocks}


class Presets(unittest.TestCase):
    def test_each_lists_every_control_and_is_in_the_manifest(self):
        manifest = (BINARY.parent / "manifest.ttl").read_text()
        presets = factory_presets()
        self.assertEqual(list(presets), re.findall(r'rdfs:label "([^"]+)"', manifest))
        self.assertEqual(re.findall(r"#preset-[\w-]+", (BINARY.parent / "presets.ttl").read_text()),
                         re.findall(r"#preset-[\w-]+", manifest))
        for label, controls in presets.items():
            with self.subTest(preset=label):
                self.assertEqual(set(controls), set(CONTROLS) - {"enabled"})

    @unittest.skipUnless(HAS_RECORDINGS, "python3 tools/octaver-test/fetch_audio.py")
    def test_they_are_about_as_loud_as_the_guitar(self):
        excerpts = [take.audio[len(take.audio) // 3:][:8 * RATE] for take in takes()]
        for label, controls in factory_presets().items():
            with self.subTest(preset=label):
                changes = []
                for x in excerpts:
                    out = Plugin(**controls).run(x)[RATE // 4:]
                    changes.append(db(np.sqrt(np.mean(out ** 2) / np.mean(x[RATE // 4:] ** 2))))
                    self.assertLess(db(np.abs(out).max() / np.abs(x).max()), 6, "peak (dB)")
                self.assertLess(abs(np.median(changes)), 3, "level (dB)")


class Host(unittest.TestCase):
    SIGNAL = chord([40, 52], seconds=1.0, amplitude=0.2)

    def each_mode(self):
        for mode, name in enumerate(MODE_NAMES):
            with self.subTest(mode=name):
                yield mode

    def test_dry_alone_is_the_input_at_the_level_of_the_knob(self):
        # (the project computes the curve with a fast approximation: the middle is 0.965, not exactly 1)
        self.assertAlmostEqual(level(0.5), 1.0, delta=0.05)
        for mode in self.each_mode():
            out = Plugin(down1=0, mode=mode).run(self.SIGNAL)
            np.testing.assert_allclose(out[RATE // 4:], level(0.5) * self.SIGNAL[RATE // 4:], atol=1e-4)

    def test_knobs_at_the_minimum(self):
        for mode in self.each_mode():
            out = Plugin(dry=0, down1=0, mode=mode).run(self.SIGNAL)[RATE // 10:]
            if mode == ORIGINAL:
                # the project's curve is not quite zero at the minimum: some -76 dB
                self.assertTrue(0 < np.abs(out).max() < 3e-4)
            else:
                np.testing.assert_array_equal(out, 0)

    def test_off_is_the_input(self):
        for mode in self.each_mode():
            out = Plugin(enabled=0, down2=1, up1=1, mode=mode).run(self.SIGNAL)
            np.testing.assert_array_equal(out, self.SIGNAL)

    def test_off_and_on_again(self):
        signal = tone(float(hz(52)), 3.0)
        for mode in self.each_mode():
            plugin = Plugin(dry=0, mode=mode)
            first = plugin.run(signal[:RATE])
            plugin.controls["enabled"].value = 0
            off = plugin.run(signal[RATE:2 * RATE])
            np.testing.assert_allclose(off[RATE // 10:], signal[RATE + RATE // 10:2 * RATE], atol=1e-4)
            plugin.controls["enabled"].value = 1
            again = plugin.run(signal[2 * RATE:])
            self.assertGreater(np.abs(again[RATE // 2:]).max(), 0.5 * np.abs(first[RATE // 2:]).max())
            self.assertLess(np.abs(np.diff(np.concatenate([off[-100:], again]))).max(), 0.1)

    def test_each_voice_sounds_at_its_pitch(self):
        for mode in self.each_mode():
            for voice, ratio in VOICES.items():
                with self.subTest(voice=voice):
                    # (an E2: the project's equaliser takes the high voice down by some 11 dB at higher notes)
                    f = float(hz(40))
                    out = voices_alone(mode, voice).run(tone(f, 1.5))
                    part = out[int(0.7 * RATE):int(1.4 * RATE)]
                    self.assertGreater(db(amplitude_at(part, f * ratio) / 0.2), -20)

    def test_changing_mode_while_playing(self):
        signal = tone(float(hz(52)), 4.0)
        for first, second in ((0, 1), (1, 2), (2, 3), (3, 0), (0, 3), (3, 1)):
            with self.subTest(first=MODE_NAMES[first], second=MODE_NAMES[second]):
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
        alone = [lt.Dsp(m).process(self.SIGNAL, down1=level(0.5))[RATE // 4:] for m in range(3)]
        expected = [alone[0], alone[0], alone[1], alone[2]]      # (the original sounds as "optimized" does)
        for mode in self.each_mode():
            out = Plugin(mode=mode, dry=0).run(self.SIGNAL)[RATE // 4:]
            # (the processing of the test is built by another compiler than the plugin may be: close, not equal)
            far = [np.abs(out - other).max() / np.abs(other).max() for other in expected]
            self.assertLess(far[mode], 5e-3)
            self.assertTrue(all(far[other] > 10 * far[mode] for other in range(4)
                                if expected[other] is not expected[mode]))

    def test_any_block_size_gives_the_same_sound(self):
        for mode in self.each_mode():
            expected = Plugin(dry=0, mode=mode).run(self.SIGNAL, block=128)
            for block in (1, 5, 6, 7, 255, 257, 4096):
                with self.subTest(block=block):
                    got = Plugin(dry=0, mode=mode).run(self.SIGNAL, block=block)
                    np.testing.assert_allclose(got[RATE // 4:], expected[RATE // 4:], atol=2e-5)

    def test_processing_in_place(self):
        for mode in self.each_mode():
            np.testing.assert_array_equal(Plugin(mode=mode).run(self.SIGNAL),
                                          Plugin(mode=mode).run(self.SIGNAL, in_place=True))

    def test_silence_broken_input_and_other_rates(self):
        for mode in self.each_mode():
            plugin = Plugin(down2=0.5, up1=0.5, mode=mode)
            plugin.run(self.SIGNAL)
            plugin.run(np.zeros(5 * RATE, np.float32))
            start = time.process_time()
            quiet = plugin.run(np.zeros(5 * RATE, np.float32))
            self.assertLess(time.process_time() - start, 1.5, "denormals?")
            self.assertTrue(np.isfinite(quiet).all())
            self.assertLess(np.abs(quiet).max(), 1e-5)
            # and it plays again afterwards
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
        for mode in self.each_mode():
            for voice in VOICES:
                with self.subTest(voice=voice):
                    out = voices_alone(mode, voice).run(signal)
                    heard = [db(np.std(out[s * RATE:(s + 1) * RATE])) for s in range(2, 20)]
                    self.assertLess(max(heard) - min(heard), 0.5)

    def test_the_other_modes_cost_less_than_the_original(self):
        signal = np.tile(chord([40, 47, 52, 56], seconds=2.0, amplitude=0.1), 10)
        knobs = dict(dry=0.5, down2=0.5, down1=0.5, up1=0.5)

        def seconds(**controls):
            def once():
                plugin = Plugin(**{**knobs, **controls})
                start = time.process_time()
                plugin.run(signal, block=4096)     # few calls: their cost in Python is not the plugin's
                return time.process_time() - start
            return min(once() for _ in range(5))

        cost = [seconds(mode=mode) for mode in range(4)]
        for mode in (OPTIMIZED, FAST, FASTEST):
            print(f"\n    {MODE_NAMES[mode]}: {cost[ORIGINAL] / cost[mode]:.1f} times cheaper than the original", end="")
        # (measured on an Apple M-series processor: above 4 for every rewritten mode; on a MOD Dwarf, 2.7 to 4.6)
        for mode in (OPTIMIZED, FAST, FASTEST):
            self.assertLess(cost[mode], cost[ORIGINAL] / 2)
        self.assertLess(cost[FASTEST], 0.95 * cost[OPTIMIZED])
        self.assertLess(seconds(enabled=0), cost[FASTEST] / 5)

    def test_delay_is_reported(self):
        for note in (40, 45, 52, 57, 64):
            delays = [onset_delay(Plugin(dry=0, mode=mode).run(tone(float(hz(note)), 1.0)), 0.1) for mode in range(4)]
            print(f"\n    delay of -1 octave, note {note}: " + ", ".join(f"{d:.0f}" for d in delays) + " ms", end="")
            self.assertLess(max(delays), 120)


def table():
    print("mode | voice | level dB | delay ms | pure | close notes")
    for mode in range(3):
        for voice in VOICES:
            heard, delay, pure = measured(mode, voice)
            print(f"{lt.MODES[mode]} | {voice} | {heard:.1f} | {delay:.1f} | {pure:.3f} | {separation(mode, voice):.3f}")
    if HAS_RECORDINGS:
        for mode in range(3):
            heard, clean = on_recordings(mode)
            print(f"{lt.MODES[mode]} | recordings | {heard:.1f} dB | clean {100 * clean:.1f} %")


if __name__ == "__main__":
    if "--table" in sys.argv:
        table()
        sys.exit()
    if not BINARY.exists():
        raise SystemExit(f"{BINARY} is missing: make -C plugins build-light-terrarium-poly-octave")
    unittest.main(verbosity=2)
