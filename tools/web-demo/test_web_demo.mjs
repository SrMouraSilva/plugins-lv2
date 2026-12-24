// Copyright 2021-2026 Paulo Mateus
//
// SPDX-License-Identifier: Apache-2.0

// Runs the WebAssembly plugins of the demos in Node, through the same code as the page, and checks that they do their work:
//
//   python3 tools/web-demo/build_wasm.py --out _wasm && node tools/web-demo/test_web_demo.mjs _wasm
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { execFileSync } from 'node:child_process';

const HERE = import.meta.dirname;
const folder = path.resolve(process.argv[2] || '_wasm');
const RATE = 48000, FRAMES = 128;
const Plugin = vm.runInThisContext(fs.readFileSync(path.join(HERE, 'worklet.js'), 'utf8') + '\nPlugin;');
const models = JSON.parse(execFileSync('python3', [path.join(HERE, 'page.py')], { encoding: 'utf8', maxBuffer: 1 << 26 }));

let failed = 0;
const check = (name, ok, detail = '') => { if (!ok) { failed++; } console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`); };

function load(name) {
  const { ports } = models[name];
  const plugin = new Plugin(fs.readFileSync(path.join(folder, `${name}.wasm`)), ports, RATE);
  const index = Object.fromEntries(ports.map((p) => [p.symbol, p.index]));
  const changes = [], midi = [];
  return {
    changes, midi,
    set(symbol, value) { plugin.values[index[symbol]][0] = value; },
    get(symbol) { return (plugin.values[index[symbol]] || plugin.signals[index[symbol]])[0]; },
    // Runs `seconds` of input(t); returns the samples of the outputs asked for
    run(seconds, input = () => 0, ins = [], outs = []) {
      const blocks = Math.ceil(seconds * RATE / FRAMES);
      const result = outs.map(() => new Float32Array(blocks * FRAMES));
      for (let b = 0; b < blocks; b++) {
        ins.forEach((symbol) => { for (let i = 0; i < FRAMES; i++) { plugin.signals[index[symbol]][i] = input((b * FRAMES + i) / RATE); } });
        plugin.run(FRAMES);
        outs.forEach((symbol, o) => result[o].set(plugin.signals[index[symbol]], b * FRAMES));
        changes.push(...plugin.changes()); midi.push(...plugin.midi());
      }
      return result;
    },
  };
}
const rms = (x) => Math.sqrt(x.reduce((sum, v) => sum + v * v, 0) / x.length);
const tail = (x) => x.subarray(x.length >> 1);
const sine = (hz) => (t) => 0.25 * Math.sin(2 * Math.PI * hz * t);
// How much of a frequency there is in the second half
const tone = (x, hz) => { let a = 0, b = 0; const y = tail(x); y.forEach((v, i) => { a += v * Math.cos(2 * Math.PI * hz * i / RATE); b += v * Math.sin(2 * Math.PI * hz * i / RATE); }); return 2 * Math.hypot(a, b) / y.length; };

for (const [name, outputs] of [['tetr4-switch', 4], ['hept7-switch', 8]]) {
  const p = load(name);
  p.run(0.1);
  const volts = () => Array.from({ length: outputs }, (_, i) => p.get(`Cv_output_${i + 1}`)).join();
  const only = (n) => Array.from({ length: outputs }, (_, i) => (i === n ? 10 : 0)).join();
  check(`${name}: preset 1 gives 10 V on output 1`, volts() === only(0), volts());
  p.midi.length = 0;
  p.set('Preset_selector_3', 1); p.run(0.1);
  check(`${name}: preset 3 gives 10 V on output 3`, volts() === only(2), volts());
  check(`${name}: turns the selector of preset 1 off`, p.get('Preset_selector_1') === 0 && p.changes.length > 0);
  check(`${name}: sends the change as MIDI`, JSON.stringify(p.midi) === '[[176,22,127]]', JSON.stringify(p.midi));
  p.midi.length = 0;
  p.set('Preset_selector_2', 1); p.run(0.1);
  check(`${name}: and only what differs from the last one`, JSON.stringify(p.midi) === '[[176,21,127],[176,22,0]]', JSON.stringify(p.midi));
}
{
  const p = load('gossiper');
  p.set('Footswitch_2', 1); p.set('Potentiometer_1', 0.5); p.run(0.2);
  check('gossiper: a footswitch and a knob reach the CV outputs', p.get('Cv_output_2') > 0 && p.get('Cv_output_1') === 0 && Math.abs(p.get('Cv_pot_output_1') - 5) < 0.01, `${p.get('Cv_output_2')} V, ${p.get('Cv_pot_output_1')} V`);
}
{
  const p = load('kill-switch');
  const [clean] = p.run(0.5, sine(440), ['in_l', 'in_r'], ['out_l']);
  p.set('kill', 1);
  const [cut] = p.run(1, sine(440), ['in_l', 'in_r'], ['out_l']);   // Chop 8ths at 120: half the time cut
  const ratio = rms(cut) / rms(clean);
  check('kill-switch: chops half the time', Math.abs(ratio - Math.SQRT1_2) < 0.02, ratio.toFixed(3));
}
for (const mode of [0, 1, 2, 3]) {
  const p = load('light-terrarium-poly-octave');
  p.set('mode', mode);
  const [out] = p.run(1.5, sine(220), ['in'], ['out']);
  check(`light-terrarium-poly-octave: mode ${mode} makes the octave down`, tone(out, 110) > 0.03, tone(out, 110).toFixed(3));
}
for (const name of ['range-octaver', 'range-octaver-midi']) {
  const inside = load(name), outside = load(name);
  const [low] = inside.run(1.5, sine(110), ['in'], ['octave_out']);      // A2, in the range (B0 to B2)
  const [high] = outside.run(1.5, sine(440), ['in'], ['octave_out']);    // A4, out of it
  check(`${name}: an octave under a note of the range`, tone(low, 55) > 0.05, tone(low, 55).toFixed(3));
  check(`${name}: and nothing under the others`, rms(tail(high)) < 0.01, rms(tail(high)).toFixed(4));
}
{
  const p = load('range-octaver-midi');
  // A plucked A2 (harmonics, a decay), as the detector knows notes
  const pluck = (t) => (t < 0.3 ? 0 : [1, 2, 3, 4, 5, 6].reduce((sum, h) => sum + Math.sin(2 * Math.PI * 110 * h * t) / h, 0) * 0.15 * Math.exp(-(t - 0.3) * 2));
  p.run(1.2, pluck, ['in']);
  check('range-octaver-midi: hears a plucked A2 and sends note 45', p.midi.some((m) => m[0] === 0x90 && m[1] === 45), JSON.stringify(p.midi));
}
// The time each takes of the 2.67 ms of a block, also on the silence after a note (where tiny numbers can be slow)
for (const [name, ins, set] of [['range-octaver', ['in']], ['range-octaver-midi', ['in']], ['light-terrarium-poly-octave', ['in'], { mode: 0 }]]) {
  const p = load(name);
  Object.entries(set || {}).forEach(([symbol, value]) => p.set(symbol, value));
  p.run(1, sine(110), ins);
  const load_ = (input) => { const start = performance.now(); p.run(3, input, ins); return (performance.now() - start) / 30; };
  const playing = load_(sine(110)), silent = load_(() => 0);
  check(`${name}: fast enough for real time`, playing < 60 && silent < 60, `${playing.toFixed(1)}% playing, ${silent.toFixed(1)}% on silence`);
}
console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
