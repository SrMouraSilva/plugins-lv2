# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""Builds the signal processing of Light Terrarium Poly Octave and runs it on numpy arrays, with any tuning (to choose the
tunings of its modes) or the tuning of a mode."""
import ctypes
import os
import subprocess

import numpy as np

from octaver import BUILD, ROOT

SOURCES = ROOT / "plugins" / "src" / "light-terrarium"
MODES = ("less cpu", "less latency", "less cpu + less latency")


class Tuning(ctypes.Structure):
    _fields_ = [("bands", ctypes.c_int32), ("bandwidth_scale", ctypes.c_float), ("minimum_phase", ctypes.c_int32)]


_library = None


def library():
    global _library
    if _library is None:
        BUILD.mkdir(parents=True, exist_ok=True)
        target = BUILD / f"lt-dsp-{os.getpid()}.so"
        subprocess.run(["cc", "-O3", "-ffast-math", "-fno-associative-math", "-std=gnu99", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                        str(SOURCES / "lt-dsp.c"), "-o", str(target), "-lm"], check=True)
        lib = ctypes.CDLL(str(target))
        target.unlink()
        lib.lt_tuning.restype = Tuning
        lib.lt_tuning.argtypes = [ctypes.c_int]
        lib.lt_new.restype = ctypes.c_void_p
        lib.lt_new.argtypes = [ctypes.c_double, ctypes.POINTER(Tuning)]
        lib.lt_free.argtypes = [ctypes.c_void_p]
        lib.lt_level.restype = ctypes.c_float
        lib.lt_level.argtypes = [ctypes.c_float]
        lib.lt_process.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_uint32]
        _library = lib
    return _library


def tuning(mode=0, **changes):
    result = library().lt_tuning(mode)
    for name, value in changes.items():
        if name not in dict(Tuning._fields_):
            raise KeyError(name)
        setattr(result, name, value)
    return result


class Dsp:
    def __init__(self, mode=0, rate=48000, **changes):
        self.tuning = tuning(mode, **changes)
        self.handle = library().lt_new(rate, ctypes.byref(self.tuning))
        assert self.handle
        self.ramp = float(1 - np.exp(-1000 / (5 * rate)))

    def __del__(self):
        if getattr(self, "handle", None):
            library().lt_free(self.handle)

    def process(self, signal, down2=0.0, down1=0.0, up1=0.0, block=128):
        """The octaves alone; the arguments are linear gains."""
        signal = np.ascontiguousarray(signal, np.float32)
        out = np.zeros_like(signal)
        levels = (ctypes.c_float * 3)(down2, down1, up1)
        for start in range(0, len(signal), block):
            library().lt_process(self.handle, levels, self.ramp, signal[start:].ctypes.data, out[start:].ctypes.data,
                                 min(block, len(signal) - start))
        return out
