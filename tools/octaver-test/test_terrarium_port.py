#!/usr/bin/env python3
# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Tests of the LV2 port of terrarium-poly-octave: that it sounds as the project does, and that it behaves in a host.

    make -C plugins submodules && make -C plugins build-terrarium-poly-octave
    sh tools/octaver-test/third_party/terrarium.sh      # the reference: the project's code as written (C++20)
    python3 tools/octaver-test/test_terrarium_port.py
"""
import ctypes
import struct
import time
import unittest

import numpy as np

from measure import DATA, RATE, amplitude_at, chord, db, hz, onset_delay, takes, tone
from octaver import ROOT, _Descriptor

BINARY = ROOT / "plugins/resources/terrarium-poly-octave.lv2/terrarium-poly-octave.so"
REFERENCE = DATA / "third" / "terrarium.so"
CONTROLS = ["enabled", "dry", "down2", "down1", "up1"]
DEFAULTS = dict(enabled=1, dry=0.5, down2=0, down1=0.5, up1=0)
DELAY = 5  # samples


def level(position):
    """The gain of a knob position, as util/Mapping.h computes it (with the "fasterexp" of the Q library)."""
    f = lambda x: float(np.float32(x))
    offset = f(1 / 18)
    log_min = f(np.log(offset))
    p = f(1.442695040) * f(f(f(np.log(f(20 + offset)) - log_min) * position) + log_min)
    bits = int(f((1 << 23) * f(max(p, -126.0) + f(126.94269504))))
    return struct.unpack("f", struct.pack("I", bits))[0] - offset


class Port:
    def __init__(self, rate=RATE, **controls):
        library = ctypes.CDLL(str(BINARY))
        library.lv2_descriptor.restype = ctypes.POINTER(_Descriptor)
        self.descriptor = library.lv2_descriptor(0).contents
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


def reference(signal, up1, down1, down2):
    library = ctypes.CDLL(str(REFERENCE))
    library.process.argtypes = [ctypes.c_double, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int] + [ctypes.c_float] * 3
    signal = np.ascontiguousarray(signal, np.float32)
    out = np.zeros_like(signal)
    library.process(RATE, signal.ctypes.data, out.ctypes.data, len(signal), up1, down1, down2)
    return out


VOICES = (dict(down1=0.5), dict(down2=0.5), dict(up1=0.5), dict(up1=0.3, down1=0.7, down2=0.4))


def band_energies(x):
    """dB of the energy between the limits of third octaves, from 20 to 1600 Hz."""
    power = np.abs(np.fft.rfft(x)) ** 2
    axis = np.fft.rfftfreq(len(x), 1 / RATE)
    edges = 20 * 2 ** (np.arange(20) / 3)
    energies = np.array([power[(axis >= low) & (axis < high)].sum() for low, high in zip(edges[:-1], edges[1:])])
    return 10 * np.log10(energies + 1e-12)


@unittest.skipUnless(REFERENCE.exists(), "no reference: sh tools/octaver-test/third_party/terrarium.sh")
class Faithful(unittest.TestCase):
    """The octaves down choose a sign in each band from the whole history of the samples, so the last bit of a rounding
    can turn a band over. Measured on the 12 recordings, the project built twice (with and without fused multiply-add)
    differs from itself in those voices by up to 60 % of the peak sample by sample, 0.5 dB in level and 4.6 dB in a third
    octave. Sample by sample is therefore asked for the voice up, and for a short clean signal; for real recordings with
    the voices down, the port must be no further from the project than the project is from itself."""

    def both(self, signal, voices):
        gains = {name: level(voices[name]) if name in voices else 0.0 for name in ("up1", "down1", "down2")}
        expected = reference(signal, gains["up1"], gains["down1"], gains["down2"])
        got = Port(**{**dict(dry=0, down1=0), **voices}).run(signal, block=128)
        # after the gains have ramped in
        start, end = RATE // 5, len(signal) - 16
        expected, got = expected[start:end], got[start + DELAY:end + DELAY]
        self.assertGreater(np.abs(expected).max(), 0.01)
        return expected, got

    def same_samples(self, expected, got):
        self.assertLess(np.abs(got - expected).max() / np.abs(expected).max(), 5e-3)

    def test_a_chord_is_the_same_sample_by_sample(self):
        for voices in VOICES:
            with self.subTest(**voices):
                self.same_samples(*self.both(chord([40, 47, 52, 56], seconds=2.0, amplitude=0.1), voices))

    @unittest.skipUnless((DATA / "audio").is_dir(), "no recordings: python3 tools/octaver-test/fetch_audio.py")
    def test_recordings(self):
        for take in takes()[:4]:
            for voices in VOICES:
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


class Host(unittest.TestCase):
    SIGNAL = chord([40, 52], seconds=1.0, amplitude=0.2)

    def test_dry_alone_is_the_input_at_the_level_of_the_knob(self):
        # (the project computes the curve with a fast approximation: the middle is 0.965, not exactly 1)
        self.assertAlmostEqual(level(0.5), 1.0, delta=0.05)
        out = Port(down1=0).run(self.SIGNAL)
        np.testing.assert_allclose(out[RATE // 4:], level(0.5) * self.SIGNAL[RATE // 4:], atol=1e-4)

    def test_off_is_the_input(self):
        out = Port(enabled=0, down2=1, up1=1).run(self.SIGNAL)
        np.testing.assert_allclose(out[RATE // 10:], self.SIGNAL[RATE // 10:], atol=1e-6)

    def test_each_voice_sounds_at_its_pitch(self):
        for voice, ratio in (("down1", 0.5), ("down2", 0.25), ("up1", 2.0)):
            with self.subTest(voice=voice):
                # (an E2: the project's equaliser takes the high voice down by some 11 dB at higher notes)
                f = float(hz(40))
                out = Port(**{**dict(dry=0, down1=0), voice: 0.5}).run(tone(f, 1.5))
                part = out[int(0.7 * RATE):int(1.4 * RATE)]
                self.assertGreater(db(amplitude_at(part, f * ratio) / 0.2), -20)

    def test_any_block_size_gives_the_same_sound(self):
        expected = Port(dry=0).run(self.SIGNAL, block=128)
        for block in (1, 5, 6, 7, 256, 4096):
            with self.subTest(block=block):
                got = Port(dry=0).run(self.SIGNAL, block=block)
                np.testing.assert_allclose(got[RATE // 4:], expected[RATE // 4:], atol=2e-5)

    def test_processing_in_place(self):
        np.testing.assert_array_equal(Port().run(self.SIGNAL), Port().run(self.SIGNAL, in_place=True))

    def test_silence_broken_input_and_other_rates(self):
        plugin = Port(down2=0.5, up1=0.5)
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
        out = Port(dry=0).run(broken)
        self.assertTrue(np.isfinite(out[2000:]).all())
        self.assertGreater(np.abs(out[RATE:]).max(), 0.05)
        for rate in (44100, 96000):
            out = Port(rate).run(tone(float(hz(52)), 1.0, rate=rate))
            self.assertTrue(np.isfinite(out).all())
            self.assertLess(np.abs(out).max(), 2.0)

    def test_delay_is_reported(self):
        for note in (40, 45, 52, 57, 64):
            out = Port(dry=0).run(tone(float(hz(note)), 1.0))
            delay = onset_delay(out, 0.1)
            print(f"\n    delay of -1 octave, note {note}: {delay:.0f} ms", end="")
            self.assertLess(delay, 120)


if __name__ == "__main__":
    if not BINARY.exists():
        raise SystemExit(f"{BINARY} is missing: make -C plugins build-terrarium-poly-octave")
    unittest.main(verbosity=2)
