/* Copyright 2021-2026 Paulo Mateus -- SPDX-License-Identifier: Apache-2.0

   Runs a plugin (WebAssembly: build_wasm.py, host.c) in the audio thread of the browser. `Plugin` is the plugin and its ports;
   the processor below it connects them to the Web Audio graph and to the page (demo.js). test_web_demo.mjs runs `Plugin` in Node. */
'use strict';

const FRAMES = 128;
const KIND = { control: 1, signal: 2, atomIn: 3, atomOut: 4 };   // host.c has the same numbers

class Plugin {
  /* ports: [{ index, kind: 'control' | 'signal' | 'atomIn' | 'atomOut', value }] */
  constructor(bytes, ports, rate) {
    const module = new WebAssembly.Module(bytes);
    // The C library asks for a few functions of the system (to print, to exit): nothing here uses them
    const imports = {};
    WebAssembly.Module.imports(module).forEach(({ module: from, name }) => { (imports[from] = imports[from] || {})[name] = () => 0; });
    const wasm = this.wasm = new WebAssembly.Instance(module, imports).exports;
    if (wasm._initialize) { wasm._initialize(); }
    if (!wasm.demo_new(rate)) { throw new Error('the plugin could not be made'); }
    const at = {};
    ports.forEach((port) => { at[port.index] = wasm.demo_port(port.index, KIND[port.kind]); });
    // The memory does not grow (build_wasm.py), so these stay good
    const memory = wasm.memory.buffer;
    this.values = {};
    this.signals = {};
    ports.forEach((port) => {
      if (port.kind === 'control') {
        this.values[port.index] = new Float32Array(memory, at[port.index], 1);
        this.values[port.index][0] = port.value || 0;
      } else if (port.kind === 'signal') { this.signals[port.index] = new Float32Array(memory, at[port.index], FRAMES); }
    });
    wasm.demo_activate();
  }

  run(frames) { this.wasm.demo_run(frames); }

  /* What the plugin asked of its own ports in the last cycle: [[index, value]] */
  changes() {
    const count = this.wasm.demo_change_count();
    if (!count) { return []; }
    const view = new DataView(this.wasm.memory.buffer, this.wasm.demo_changes(), count * 8);
    return Array.from({ length: count }, (_, i) => [view.getInt32(i * 8, true), view.getFloat32(i * 8 + 4, true)]);
  }

  /* The MIDI messages of the last cycle: [[status, data, data]] */
  midi() {
    const count = this.wasm.demo_midi_count();
    if (!count) { return []; }
    const bytes = new Uint8Array(this.wasm.memory.buffer, this.wasm.demo_midi(), count * 4);
    return Array.from({ length: count }, (_, i) => Array.from(bytes.subarray(i * 4, i * 4 + 3)));
  }
}

if (typeof registerProcessor === 'function') {
  registerProcessor('lv2-plugin', class extends AudioWorkletProcessor {
    /* options: { bytes, ports, ins: indices, outs: indices, watch: indices of the output ports the page wants to know } */
    constructor({ processorOptions: options }) {
      super();
      this.plugin = new Plugin(options.bytes, options.ports, sampleRate);
      this.options = options;
      this.told = {};
      this.blocks = 0;
      // [index, value] of a port, or 'end': the page does not need this plugin any more
      this.port.onmessage = ({ data }) => { if (data === 'end') { this.ended = true; } else if (this.plugin.values[data[0]]) { this.plugin.values[data[0]][0] = data[1]; } };
      this.port.postMessage({ ready: true });
    }

    process(inputs, outputs) {
      if (this.ended) { return false; }
      const { plugin, options } = this;
      const input = inputs[0];
      options.ins.forEach((index, i) => {
        if (input[i]) { plugin.signals[index].set(input[i]); } else { plugin.signals[index].fill(0); }
      });
      plugin.run(FRAMES);
      options.outs.forEach((index, i) => { outputs[i][0].set(plugin.signals[index]); });

      const changes = plugin.changes(), midi = plugin.midi();
      if (changes.length || midi.length) { this.port.postMessage({ changes, midi }); }

      // The output ports and the voltages, when they move, at most some 40 times a second
      if (this.blocks++ % 8 === 0) {
        const values = [];
        options.watch.forEach((index) => {
          const value = plugin.values[index] ? plugin.values[index][0] : plugin.signals[index][FRAMES - 1];
          if (value !== this.told[index]) { this.told[index] = value; values.push([index, value]); }
        });
        if (values.length) { this.port.postMessage({ values }); }
      }
      return true;
    }
  });
}
