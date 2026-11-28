# Copyright 2021-2026 Paulo Mateus
# SPDX-License-Identifier: Apache-2.0
"""A small LV2 host for the built range-octaver-midi: URID map, a worker that can be made slow, MIDI output."""
import ctypes
import re
import struct
from ctypes import CFUNCTYPE, POINTER, Structure, c_char_p, c_double, c_int, c_uint32, c_void_p
from pathlib import Path

import numpy as np

from data import ROOT

BUNDLE = ROOT / "plugins" / "resources" / "range-octaver-midi.lv2"
BINARY = BUNDLE / "range-octaver-midi.so"
URI = b"http://srmourasilva.github.io/plugins/range-octaver-midi"
MIDI_PORT = 4
AUDIO = ("in", "out", "octave_out", "range_out")
CAPACITY = 2048


def ports():
    """The symbols, defaults and limits of the ports, from the TTL: [(symbol, default, minimum, maximum)] by index."""
    text = (BUNDLE / "range-octaver-midi.ttl").read_text()
    found = {}
    for block in text.split("lv2:port\n", 1)[1].split(" ,\n    [\n"):
        index = int(re.search(r"lv2:index (\d+)", block).group(1))
        number = lambda name: (m := re.search(rf"lv2:{name} (-?[\d.]+)", block)) and float(m.group(1))
        found[index] = (re.search(r'lv2:symbol "(\w+)"', block).group(1), number("default"), number("minimum"),
                        number("maximum"))
    assert sorted(found) == list(range(len(found)))
    return [found[i] for i in range(len(found))]


class Feature(Structure):
    _fields_ = [("uri", c_char_p), ("data", c_void_p)]


MAP = CFUNCTYPE(c_uint32, c_void_p, c_char_p)
SCHEDULE = CFUNCTYPE(c_int, c_void_p, c_uint32, c_void_p)
RESPOND = CFUNCTYPE(c_int, c_void_p, c_uint32, c_void_p)


class UridMap(Structure):
    _fields_ = [("handle", c_void_p), ("map", MAP)]


class Schedule(Structure):
    _fields_ = [("handle", c_void_p), ("schedule", SCHEDULE)]


class Worker(Structure):
    _fields_ = [("work", CFUNCTYPE(c_int, c_void_p, RESPOND, c_void_p, c_uint32, c_void_p)),
                ("work_response", CFUNCTYPE(c_int, c_void_p, c_uint32, c_void_p)), ("end_run", c_void_p)]


class Descriptor(Structure):
    _fields_ = [("uri", c_char_p),
                ("instantiate", CFUNCTYPE(c_void_p, c_void_p, c_double, c_char_p, c_void_p)),
                ("connect_port", CFUNCTYPE(None, c_void_p, c_uint32, c_void_p)),
                ("activate", CFUNCTYPE(None, c_void_p)),
                ("run", CFUNCTYPE(None, c_void_p, c_uint32)),
                ("deactivate", c_void_p),
                ("cleanup", CFUNCTYPE(None, c_void_p)),
                ("extension_data", CFUNCTYPE(c_void_p, c_char_p))]


class Plugin:
    """`worker`: None for a host without one (the detector runs inside run), or the number of blocks an answer takes."""

    def __init__(self, rate=48000, binary=BINARY, worker=0, **controls):
        library = ctypes.CDLL(str(binary))
        library.lv2_descriptor.restype = POINTER(Descriptor)
        library.lv2_descriptor.argtypes = [c_uint32]
        self.descriptor = library.lv2_descriptor(0).contents
        assert self.descriptor.uri == URI and not library.lv2_descriptor(1)
        self.uris = {}
        self._map = UridMap(None, MAP(lambda _, uri: self.uris.setdefault(uri, len(self.uris) + 1)))
        self.worker_delay = worker
        self.requests, self.replies = [], []
        self.drop = 0               # the share of answers the host cannot take (its buffer is full)
        self._random = np.random.default_rng(7)
        self._schedule = Schedule(None, SCHEDULE(self._schedule_work))
        features = [Feature(b"http://lv2plug.in/ns/ext/urid#map", ctypes.addressof(self._map))]
        if worker is not None:
            features.append(Feature(b"http://lv2plug.in/ns/ext/worker#schedule", ctypes.addressof(self._schedule)))
        self._features = features
        array = (c_void_p * (len(features) + 1))(*[ctypes.addressof(f) for f in features], None)
        self.handle = self.descriptor.instantiate(None, rate, str(BUNDLE).encode(), ctypes.byref(array))
        assert self.handle
        if worker is not None:
            address = self.descriptor.extension_data(b"http://lv2plug.in/ns/ext/worker#interface")
            self.interface = ctypes.cast(address, POINTER(Worker)).contents
        self.ports = ports()
        self.controls = {}
        for index, (symbol, default, *_) in enumerate(self.ports):
            if symbol not in AUDIO and index != MIDI_PORT:
                self.controls[symbol] = ctypes.c_float(default or 0.0)
                self.descriptor.connect_port(self.handle, index, ctypes.byref(self.controls[symbol]))
        self.atom = ctypes.create_string_buffer(CAPACITY + 8)
        self.descriptor.connect_port(self.handle, MIDI_PORT, ctypes.addressof(self.atom))
        self.set(**controls)
        self.time = 0
        self.midi = []              # (sample, status, note, velocity)
        self._respond = RESPOND(self._reply)
        self.descriptor.activate(self.handle)

    def __del__(self):
        if getattr(self, "handle", None):
            self.descriptor.cleanup(self.handle)

    def _schedule_work(self, _, size, data):
        self.requests.append([self.worker_delay, ctypes.string_at(data, size)])
        return 0

    def _reply(self, _, size, data):
        if self._random.random() < self.drop:
            return 2                # LV2_WORKER_ERR_NO_SPACE
        self.replies.append(ctypes.string_at(data, size))
        return 0

    def set(self, **controls):
        for name, value in controls.items():
            self.controls[name].value = value

    def get(self, name):
        return self.controls[name].value

    def run(self, signal, block=128, in_place=False, each_block=None):
        """Returns (out, octave_out, range_out). `each_block(plugin, start)` may change controls while it runs."""
        signal = np.array(signal, np.float32)
        out = signal if in_place else np.zeros_like(signal)
        octaves, separated = np.zeros_like(signal), np.zeros_like(signal)
        for start in range(0, len(signal), block):
            size = min(block, len(signal) - start)
            if each_block:
                each_block(self, start)
            for index, buffer in enumerate((signal, out, octaves, separated)):
                self.descriptor.connect_port(self.handle, index, buffer[start:].ctypes.data)
            struct.pack_into("II", self.atom, 0, CAPACITY, self.uris.get(b"http://lv2plug.in/ns/ext/atom#Chunk", 0))
            self.descriptor.run(self.handle, size)
            self._read_midi(self.time)
            self.time += size
            self._work()
        return out, octaves, separated

    def _work(self):
        """What the host does between two blocks: the worker, and its answers."""
        if self.worker_delay is None:
            return
        if self.requests:
            if self.requests[0][0] > 0:
                self.requests[0][0] -= 1
            else:
                _, data = self.requests.pop(0)
                self.interface.work(self.handle, self._respond, None, len(data), data)
        replies, self.replies = self.replies, []
        for reply in replies:
            self.interface.work_response(self.handle, len(reply), reply)

    def _read_midi(self, now):
        raw = self.atom.raw
        size, kind = struct.unpack_from("II", raw, 0)
        assert kind == self.uris[b"http://lv2plug.in/ns/ext/atom#Sequence"], "the MIDI port holds no sequence"
        offset, end = 16, 8 + size
        midi = self.uris[b"http://lv2plug.in/ns/ext/midi#MidiEvent"]
        while offset < end:
            frames, length, kind = struct.unpack_from("qII", raw, offset)
            assert kind == midi and length == 3
            self.midi.append((now + frames, *raw[offset + 16: offset + 19]))
            offset += 16 + (length + 7) // 8 * 8

    def sounding(self):
        """The MIDI notes on and not yet off, as (channel, note), checking that the messages pair up."""
        on = set()
        for _, status, note, velocity in self.midi:
            key = (status & 15, note)
            if status & 0xF0 == 0x90:
                assert velocity > 0 and key not in on, f"note on twice: {key}"
                on.add(key)
            else:
                assert status & 0xF0 == 0x80 and key in on, f"note off without on: {key}"
                on.remove(key)
        return on
