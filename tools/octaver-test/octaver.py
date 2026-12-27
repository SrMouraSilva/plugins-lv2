# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Builds the signal processing of Range Octaver and runs it on numpy arrays.

Two ways in: `Dsp` calls the processing directly (plugins/src/octaver), with any internal tuning; `Plugin` loads a
built LV2 binary through ctypes and drives it like a host does, with its ports.
"""
import ctypes
import os
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
BUILD = HERE / "data" / "build"
SOURCES = ROOT / "plugins" / "src" / "octaver"


class Tuning(ctypes.Structure):
    _fields_ = [(name, ctypes.c_float) for name in (
        "low_hz", "high_hz", "spacing_min_hz", "spacing_ratio", "bandwidth_min_hz", "bandwidth_ratio")] + [
        ("stages", ctypes.c_int)] + [(name, ctypes.c_float) for name in (
            "estimate_ms", "gain_attack_ms", "gain_release_ms", "own_width", "edge_inside", "edge_outside",
            "lowest_floor_db", "gate_db")] + [("align_signs", ctypes.c_bool)]


class Notes(ctypes.Structure):
    _fields_ = [("sounding", ctypes.c_uint8 * 128), ("likely", ctypes.c_uint8 * 128)]


class Settings(ctypes.Structure):
    _fields_ = [("range_low", ctypes.c_float), ("range_high", ctypes.c_float), ("lowest_only", ctypes.c_bool),
                ("vintage", ctypes.c_bool), ("down2", ctypes.c_float), ("down1", ctypes.c_float),
                ("up1", ctypes.c_float), ("notes", ctypes.POINTER(Notes)), ("harmonics", ctypes.c_float), ("heavy", ctypes.c_bool),
                ("divider", ctypes.c_int), ("heard", ctypes.c_int)]


_library = None


def library():
    global _library
    if _library is None:
        BUILD.mkdir(parents=True, exist_ok=True)
        # built aside and renamed: several test processes may be doing this at once
        target = BUILD / f"octaver-dsp-{os.getpid()}.so"
        subprocess.run(["cc", "-O3", "-ffast-math", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                        str(SOURCES / "octaver-dsp.c"), str(SOURCES / "divider.c"), str(SOURCES / "note-filter.c"), "-o", str(target), "-lm"], check=True)
        lib = ctypes.CDLL(str(target))
        target.unlink()
        lib.octaver_default_tuning.restype = Tuning
        lib.octaver_new.restype = ctypes.c_void_p
        lib.octaver_new.argtypes = [ctypes.c_double, ctypes.POINTER(Tuning)]
        lib.octaver_free.argtypes = [ctypes.c_void_p]
        lib.octaver_with_range.restype = ctypes.c_bool
        lib.octaver_with_range.argtypes = [ctypes.c_void_p]
        lib.octaver_process.argtypes = [ctypes.c_void_p, ctypes.POINTER(Settings), ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_uint32]
        lib.octaver_process_split.argtypes = [ctypes.c_void_p, ctypes.POINTER(Settings), ctypes.c_void_p,
                                              ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]
        lib.octaver_lowest_note.argtypes = [ctypes.c_void_p]
        _library = lib
    return _library


def default_tuning(**changes):
    tuning = library().octaver_default_tuning()
    for name, value in changes.items():
        if name not in dict(Tuning._fields_):
            raise KeyError(name)
        setattr(tuning, name, value)
    return tuning


class Dsp:
    def __init__(self, rate=48000, tuning=None):
        self.rate = rate
        self.tuning = tuning or default_tuning()
        self.handle = library().octaver_new(rate, ctypes.byref(self.tuning))
        assert self.handle

    def __del__(self):
        if getattr(self, "handle", None):
            library().octaver_free(self.handle)

    def process(self, signal, low=23, high=88, lowest_only=False, vintage=False, down2=0.0, down1=1.0, up1=0.0,
                block=128, notes=None):
        """The octave voices alone. `notes`, a list, receives (sample, lowest note) after every block."""
        signal = np.ascontiguousarray(signal, dtype=np.float32)
        out = np.zeros_like(signal)
        settings = Settings(low, high, lowest_only, vintage, down2, down1, up1)
        lib = library()
        for start in range(0, len(signal), block):
            size = min(block, len(signal) - start)
            lib.octaver_process(self.handle, ctypes.byref(settings), signal[start:].ctypes.data,
                                out[start:].ctypes.data, size)
            if notes is not None:
                notes.append((start + size, lib.octaver_lowest_note(self.handle)))
        return out


def octave(signal, rate=48000, tuning=None, **settings):
    return Dsp(rate, tuning).process(signal, **settings)


# ---------------------------------------------------------------------------------------------------------------------
# The built plugin, driven like a host does

PLUGIN_BINARY = ROOT / "plugins" / "resources" / "range-octaver.lv2" / "range-octaver.so"
PLUGIN_URI = b"http://srmourasilva.github.io/plugins/range-octaver"
# Audio ports first (in, out, octave_out), then the controls in the order of range-octaver.ttl
CONTROLS = ["enabled", "range_low", "range_high", "lowest_only", "mode", "direct_level", "down1_level",
            "down2_level", "up1_level", "tone", "split", "map_view", "lowest_note"]
DEFAULTS = dict(enabled=1, range_low=23, range_high=47, lowest_only=0, mode=0, direct_level=0, down1_level=0,
                down2_level=-60, up1_level=-60, tone=4000, split=0, map_view=0, lowest_note=0)


class _Descriptor(ctypes.Structure):
    _fields_ = [
        ("uri", ctypes.c_char_p),
        ("instantiate", ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_double, ctypes.c_char_p,
                                         ctypes.c_void_p)),
        ("connect_port", ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)),
        ("activate", ctypes.CFUNCTYPE(None, ctypes.c_void_p)),
        ("run", ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32)),
        ("deactivate", ctypes.c_void_p),
        ("cleanup", ctypes.CFUNCTYPE(None, ctypes.c_void_p)),
        ("extension_data", ctypes.c_void_p),
    ]


class Plugin:
    def __init__(self, rate=48000, binary=PLUGIN_BINARY, **controls):
        if not Path(binary).exists():
            raise FileNotFoundError(f"{binary}: build the plugin first (cd plugins && make build-range-octaver)")
        lib = ctypes.CDLL(str(binary))
        lib.lv2_descriptor.restype = ctypes.POINTER(_Descriptor)
        lib.lv2_descriptor.argtypes = [ctypes.c_uint32]
        self.descriptor = lib.lv2_descriptor(0).contents
        assert self.descriptor.uri == PLUGIN_URI
        assert not lib.lv2_descriptor(1)
        features = (ctypes.c_void_p * 1)(None)
        self.handle = self.descriptor.instantiate(None, rate, b"", ctypes.byref(features))
        assert self.handle
        self.controls = {name: ctypes.c_float(DEFAULTS[name]) for name in CONTROLS}
        for index, name in enumerate(CONTROLS, 3):
            self.descriptor.connect_port(self.handle, index, ctypes.byref(self.controls[name]))
        self.set(**controls)
        self.descriptor.activate(self.handle)

    def __del__(self):
        if getattr(self, "handle", None):
            self.descriptor.cleanup(self.handle)

    def set(self, **controls):
        for name, value in controls.items():
            self.controls[name].value = value

    def get(self, name):
        return self.controls[name].value

    def run(self, signal, block=128, in_place=False, each_block=None):
        """Returns (out, octave_out). `each_block(plugin, start)` may change controls while it runs."""
        signal = np.array(signal, dtype=np.float32)
        out = signal if in_place else np.zeros_like(signal)
        octave_out = np.zeros_like(signal)
        for start in range(0, len(signal), block):
            size = min(block, len(signal) - start)
            if each_block:
                each_block(self, start)
            for index, buffer in enumerate((signal, out, octave_out)):
                self.descriptor.connect_port(self.handle, index, buffer[start:].ctypes.data)
            self.descriptor.run(self.handle, size)
        return out, octave_out
