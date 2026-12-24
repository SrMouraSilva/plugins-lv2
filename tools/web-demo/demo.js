/* Copyright 2021-2026 Paulo Mateus -- SPDX-License-Identifier: Apache-2.0

   The "Try it" page of a plugin (tools/web-demo/README.md). It joins three things:
     * the interface: the frame of the interactive manuals (frame.html), whose ports are `frame.contentWindow.Live`;
     * the plugin: an AudioWorkletNode (worklet.js) with one output for each audio or CV jack;
     * what is around it: a guitar, a file or an instrument at the input and, for the plugins that only have CV outputs, a rig of
       effects that those outputs switch. The rig and the synthesizer belong to this page. */
(function () {
  'use strict';

  var config = JSON.parse(document.getElementById('demo-config').textContent);
  var root = document.getElementById('demo');
  var assets = '../../demo/';
  var symbols = {}, indices = {};
  config.ports.forEach(function (port) { symbols[port.index] = port.symbol; indices[port.symbol] = port.index; });

  // ------------------------------------------------------------------------------------------ the page
  function el(tag, attributes, children) {
    var node = document.createElement(tag);
    Object.keys(attributes || {}).forEach(function (key) {
      if (key === 'text') { node.textContent = attributes[key]; } else { node.setAttribute(key, attributes[key]); }
    });
    (children || []).forEach(function (child) { node.appendChild(child); });
    return node;
  }
  var button = function (text, attributes) { return el('button', Object.assign({ type: 'button', text: text }, attributes)); };
  function choice(label, options, chosen, pick) {
    var buttons = options.map(function (option) {
      var b = button(option[1], { 'aria-pressed': String(option[0] === chosen) });
      b.addEventListener('click', function () { show(option[0]); pick(option[0]); });
      return b;
    });
    var show = function (value) { buttons.forEach(function (b, i) { b.setAttribute('aria-pressed', String(options[i][0] === value)); }); };
    return { node: el('div', { class: 'demo-seg', role: 'group', 'aria-label': label }, buttons), show: show };
  }

  var play = button('Play', { class: 'demo-play', disabled: '' });
  var source = el('select', { 'aria-label': 'What plays' }, config.clips.map(function (clip) { return el('option', { value: clip.id, text: clip.label }); })
    .concat([el('option', { value: 'file', text: 'Your own file…' }), el('option', { value: 'live', text: 'Your instrument (audio input)' })]));
  source.value = config.clip;
  var file = el('input', { type: 'file', accept: 'audio/*', hidden: '' });
  var compare = choice('Compare', [['wet', config.rig ? 'With effects' : 'Plugin'], ['dry', 'Dry']], 'wet', function (value) { dry = value === 'dry'; mix(); });
  compare.node.classList.add('demo-compare');
  var volume = el('input', { type: 'range', min: '0', max: '100', value: '70' });
  var meter = el('i');
  var status = el('p', { class: 'demo-status', role: 'status', text: 'Loading the plugin…' });
  var views = config.settings ? choice('View', [['pedalboard', 'On the pedalboard'], ['settings', 'Settings page']], 'pedalboard', function (value) { if (host) { host.view(value); } }) : null;
  var frame = el('iframe', { class: 'demo-frame', title: config.title + ': the plugin' });
  var side = el('div', { class: 'demo-side' });

  root.textContent = '';
  root.appendChild(el('div', { class: 'demo-deck' }, [play, compare.node, source, file,
    el('label', { class: 'demo-volume' }, [el('span', { text: 'Volume' }), volume]), el('div', { class: 'demo-meter', 'aria-hidden': 'true' }, [meter])]));
  root.appendChild(el('div', { class: 'demo-row' }, views ? [views.node, status] : [status]));
  root.appendChild(frame);
  root.appendChild(side);

  // ------------------------------------------------------------------------------------------ the audio graph
  var Context = window.AudioContext || window.webkitAudioContext;
  if (!Context || !window.AudioWorkletNode || !window.WebAssembly) {
    status.textContent = 'This browser cannot run the plugin: it needs WebAssembly and AudioWorklet, over https.';
    return;
  }
  var context = new Context({ latencyHint: 'interactive' });
  var gain = function (value, to) { var node = context.createGain(); node.gain.value = value; if (to) { node.connect(to); } return node; };
  var master = gain(0);
  var analyser = context.createAnalyser();
  master.connect(analyser); analyser.connect(context.destination);
  var wet = gain(1, master), clean = gain(0, master), input = gain(1, clean);
  var plugin = null, host = null, live = null, waiting = [];
  var dry = false, playing = null, busy = 0;
  var to = function (param, value) { param.setTargetAtTime(value, context.currentTime, 0.012); };
  var mix = function () { to(wet.gain, dry ? 0 : 1); to(clean.gain, dry ? 1 : 0); };
  var setVolume = function () { to(master.gain, Math.pow(volume.value / 100, 2) * 1.4); };
  volume.addEventListener('input', setVolume);
  setVolume();

  function lfo(hz, depth, param) {
    var wave = context.createOscillator(), amount = gain(depth, param);
    wave.frequency.value = hz; wave.connect(amount); wave.start();
    return wave;
  }
  function filter(type, hz, q) { var f = context.createBiquadFilter(); f.type = type; f.frequency.value = hz; if (q !== undefined) { f.Q.value = q; } return f; }
  function delay(seconds) { var d = context.createDelay(1); d.delayTime.value = seconds; return d; }
  var chain = function (nodes) { nodes.reduce(function (a, b) { a.connect(b); return b; }); return nodes; };

  // Each effect joins `from` to `out`; `params` are what a knob of the rig can move: [AudioParam, change for each volt]
  var params = {};
  var EFFECTS = {
    drive: ['Drive', function (from, out) {
      var shape = context.createWaveShaper(), curve = new Float32Array(1025);
      for (var i = 0; i < curve.length; i++) { curve[i] = Math.tanh((i / 512 - 1) * 9); }
      shape.curve = curve; shape.oversample = '4x';
      chain([from, filter('highpass', 120), shape, filter('lowpass', 3200), gain(0.3, out)]);
    }],
    phaser: ['Phaser', function (from, out) {
      var stages = [300, 600, 1200, 2400].map(function (hz) { var f = filter('allpass', hz, 0.6); lfo(0.5, hz * 0.6, f.frequency); return f; });
      chain([from].concat(stages, [gain(0.7, out)])); from.connect(gain(0.7, out));
    }],
    chorus: ['Chorus', function (from, out) {
      var line = delay(0.018); lfo(0.9, 0.0035, line.delayTime);
      chain([from, line, gain(0.7, out)]); from.connect(gain(0.7, out));
    }],
    tremolo: ['Tremolo', function (from, out) {
      var level = gain(0.55, out), wave = lfo(4, 0.45, level.gain);
      from.connect(level); params.speed = [wave.frequency, 0.8];
    }],
    phone: ['Telephone', function (from, out) { chain([from, filter('highpass', 600), filter('lowpass', 1900), gain(2, out)]); }],
    delay: ['Delay', function (from, out) {
      var line = delay(0.36), again = gain(0.35, line);
      chain([from, line, again]); line.connect(gain(0.6, out)); from.connect(out); params.repeats = [again.gain, 0.045];
    }],
    reverb: ['Reverb', function (from, out) {
      var room = context.createConvolver(), size = Math.round(context.sampleRate * 2.2), tail = context.createBuffer(2, size, context.sampleRate);
      for (var c = 0; c < 2; c++) { var d = tail.getChannelData(c); for (var i = 0; i < size; i++) { d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / size, 3); } }
      room.buffer = tail; chain([from, room, gain(0.7, out)]); from.connect(gain(0.8, out));
    }],
    boost: ['Boost', function (from, out) { from.connect(gain(1.8, out)); }],
  };
  var PARAMS = { treble: 'Treble cut', speed: 'Tremolo speed', repeats: 'Delay repeats', volume: 'Volume cut' };

  // The voltage of a jack, without the click of a step
  function voltage(port) { var smooth = filter('lowpass', 25, -6); plugin.connect(smooth, config.outs.indexOf(indices[port])); return smooth; }

  function connectRig() {
    var treble = filter('lowpass', 12000, 0), level = gain(1, wet), end = input;
    params.treble = [treble.frequency, -1150]; params.volume = [level.gain, -0.1];
    config.rig.filter(function (e) { return e.effect; }).forEach(function (entry) {
      // 0 V: the signal goes past the effect. 10 V: through it
      var from = end, out = gain(1), past = gain(1, out), through = gain(0, out), cv = voltage(entry.port);
      from.connect(past);
      EFFECTS[entry.effect][1](from, through);
      cv.connect(gain(-0.1, past.gain)); cv.connect(gain(0.1, through.gain));
      end = out;
    });
    config.rig.filter(function (e) { return e.param; }).forEach(function (entry) {
      voltage(entry.port).connect(gain(params[entry.param][1], params[entry.param][0]));
    });
    chain([end, treble, level]);
  }

  function connectJacks() {
    config.jacks.forEach(function (jack) {
      var level = gain(jack.on || !jack.label ? 1 : 0), output = config.outs.indexOf(indices[jack.port]);
      plugin.connect(level, output);
      if (jack.pan && context.createStereoPanner) { var pan = context.createStereoPanner(); pan.pan.value = jack.pan; level.connect(pan); pan.connect(wet); } else { level.connect(wet); }
      jack.level = level;
    });
  }

  // ------------------------------------------------------------------------------------------ beside the plugin
  var lamps = {};
  function panel(title, node) { side.appendChild(el('section', {}, [el('h2', { text: title }), node])); }
  function toggle(label, on, change) {
    var box = el('input', { type: 'checkbox' }); box.checked = on;
    box.addEventListener('change', function () { change(box.checked); });
    return el('label', { class: 'demo-toggle' }, [box, el('span', { text: label })]);
  }
  if (config.rig) {
    panel('What the outputs are connected to here', el('ul', { class: 'demo-rig' }, config.rig.map(function (entry, i) {
      var volts = el('b', { text: '0 V' }), item = el('li', {}, [el('span', { text: entry.effect ? EFFECTS[entry.effect][0] : PARAMS[entry.param] }), volts]);
      item.insertBefore(el('small', { text: entry.param ? 'P' + entry.port.slice(-1) : String(i + 1) }), item.firstChild);
      lamps[indices[entry.port]] = function (value) { volts.textContent = Math.round(value * 10) / 10 + ' V'; item.classList.toggle('is-on', value > 0.05); };
      return item;
    })));
  }
  if (config.jacks && config.jacks.length > 1 && config.jacks[0].label) {
    panel('Jacks you hear', el('div', {}, config.jacks.map(function (jack) {
      return toggle(jack.label, !!jack.on, function (on) { jack.on = on; if (jack.level) { to(jack.level.gain, on ? 1 : 0); } });
    })));
  }
  var log = null, voices = {}, synth = false;
  if (config.midi) {
    log = el('ol', { class: 'demo-midi' }, [el('li', { text: 'Nothing sent yet' })]);
    var box = el('div', {}, [log]);
    if (config.synth) {
      box.insertBefore(toggle('Synth on the MIDI out', false, function (on) { synth = on; if (!on) { Object.keys(voices).forEach(release); } }), log);
    }
    panel('MIDI out', box);
  }
  var NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  function release(note) {
    var voice = voices[note];
    if (!voice) { return; }
    delete voices[note];
    voice.level.gain.setTargetAtTime(0, context.currentTime, 0.06);
    voice.wave.stop(context.currentTime + 0.5);
  }
  function midi(message) {
    var kind = message[0] >> 4, on = kind === 9 && message[2] > 0;
    if (kind === 8 || kind === 9) {
      release(message[1]);
      if (on && synth) {
        var level = gain(0, wet), tone = filter('lowpass', 1400, 2), wave = context.createOscillator();
        wave.type = 'sawtooth'; wave.frequency.value = 440 * Math.pow(2, (message[1] - 69) / 12);
        chain([wave, tone, level]); wave.start();
        level.gain.setTargetAtTime(0.25 * message[2] / 127, context.currentTime, 0.008);
        voices[message[1]] = { wave: wave, level: level };
      }
    }
    if (!log.dataset.used) { log.dataset.used = '1'; log.textContent = ''; }
    var text = kind === 11 ? 'CC ' + message[1] + ' = ' + message[2]
      : 'Note ' + NOTES[message[1] % 12] + (Math.floor(message[1] / 12) - 1) + (on ? ' on, velocity ' + message[2] : ' off');
    log.insertBefore(el('li', { text: text }), log.firstChild);
    while (log.children.length > 8) { log.removeChild(log.lastChild); }
  }

  // ------------------------------------------------------------------------------------------ the plugin
  function set(symbol, value) {
    if (indices[symbol] === undefined) { return; }     // ":bypass" and the like are the host's
    if (plugin) { plugin.port.postMessage([indices[symbol], value]); } else { waiting.push([indices[symbol], value]); }
  }
  function told(pair) {
    if (lamps[pair[0]]) { lamps[pair[0]](pair[1]); } else if (live && config.cv.indexOf(pair[0]) < 0) { live.fromPlugin(symbols[pair[0]], pair[1]); }
  }
  var fail = function (error) { status.textContent = 'The plugin could not start: ' + (error && error.message || error); if (window.console) { console.error(error); } };

  // On the pedalboard the frame is as high as the plugin needs, so that what is under it is near; the settings page has the height of demo.css
  function size() {
    if (!host || !host.natural) { return; }
    var width = frame.clientWidth, side = width < 500 ? 6 : 18;      // the margins of host.js
    var scale = Math.min(1, (width - 2 * side) / host.natural.width);
    frame.style.height = host.currentView() === 'settings' ? '' : Math.max(280, Math.round(host.natural.height * scale) + 80) + 'px';
  }
  window.addEventListener('resize', size);

  var interfaceReady = new Promise(function (resolve) {
    window.__ixReady = function (ready) {
      host = ready;
      live = frame.contentWindow.Live;
      live.onSet = set;
      host.handlers.view = function (view) { if (views) { views.show(view); } size(); };
      size();
      frame.contentWindow.addEventListener('load', size);
      if (config.controller) { host.setController(config.controller); }
      frame.contentDocument.addEventListener('click', wake, true);
      frame.contentDocument.addEventListener('keydown', wake, true);
      resolve();
    };
  });
  frame.src = 'frame.html';

  Promise.all([interfaceReady, context.audioWorklet.addModule(assets + 'worklet.js'), fetch(config.name + '.wasm').then(function (r) {
    if (!r.ok) { throw new Error('the plugin was not found'); }
    return r.arrayBuffer();
  })]).then(function (loaded) {
    plugin = new AudioWorkletNode(context, 'lv2-plugin', {
      numberOfInputs: 1, numberOfOutputs: config.outs.length, outputChannelCount: config.outs.map(function () { return 1; }),
      channelCount: config.ins.length || 1, channelCountMode: 'explicit',
      processorOptions: { bytes: loaded[2], ports: config.ports, ins: config.ins, outs: config.outs, watch: config.watch },
    });
    plugin.onprocessorerror = function () { fail('it stopped'); };
    plugin.port.onmessage = function (event) {
      var data = event.data;
      if (data.ready) { play.disabled = false; status.textContent = 'Ready. Press Play, then use the plugin.'; root.dataset.ready = '1'; }
      (data.changes || []).forEach(told);
      (data.values || []).forEach(told);
      (data.midi || []).forEach(midi);
    };
    waiting.splice(0).forEach(function (pair) { plugin.port.postMessage(pair); });
    input.connect(plugin);
    if (config.rig) {
      connectRig();
    } else { connectJacks(); }
    play.disabled = false;
    status.textContent = 'Ready. Press Play, then use the plugin.';
  }).catch(fail);

  // The browser only lets sound (and so the plugin) run after a tap: the first one on the plugin counts too
  function wake() { if (context.state !== 'running') { return context.resume(); } return Promise.resolve(); }
  document.addEventListener('click', wake, true);

  // ------------------------------------------------------------------------------------------ what plays
  var buffers = {};
  function clip(id) {
    if (!buffers[id]) {
      buffers[id] = fetch(assets + id + '.mp3').then(function (r) { if (!r.ok) { throw new Error('the recording was not found'); } return r.arrayBuffer(); })
        .then(function (bytes) { return context.decodeAudioData(bytes); });
      buffers[id].catch(function () { delete buffers[id]; });
    }
    return buffers[id];
  }
  function stop() {
    busy++;
    if (playing) { playing(); playing = null; }
    play.textContent = 'Play'; play.classList.remove('is-playing');
  }
  function start() {
    var id = source.value, turn = ++busy;
    var began = function (node, end, message) {
      if (turn !== busy) { end(); return; }     // something else was chosen meanwhile
      node.connect(input); playing = end;
      play.textContent = 'Stop'; play.classList.add('is-playing');
      status.textContent = message;
    };
    wake();
    if (id === 'live') {
      if (!navigator.mediaDevices) { status.textContent = 'This browser gives no audio input here.'; return; }
      navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }).then(function (stream) {
        var node = context.createMediaStreamSource(stream);
        began(node, function () { node.disconnect(); stream.getTracks().forEach(function (track) { track.stop(); }); },
          'Playing your input. The browser adds a delay that the plugin does not have on a MOD unit.');
      }).catch(function () { status.textContent = 'The browser did not give access to the audio input.'; });
      return;
    }
    if (id === 'file' && !buffers.file) { file.click(); return; }
    (id === 'file' ? buffers.file : clip(id)).then(function (buffer) {
      if (turn !== busy) { return; }
      var node = context.createBufferSource(), known = config.clips.filter(function (c) { return c.id === id; })[0];
      node.buffer = buffer; node.loop = true;
      if (known) { node.loopEnd = Math.min(known.seconds, buffer.duration); }   // a whole number of bars
      node.start();
      began(node, function () { node.stop(); node.disconnect(); }, 'Playing in a loop.');
    }).catch(function () { status.textContent = id === 'file' ? 'The browser cannot read that file.' : 'The recording could not be loaded.'; if (id === 'file') { delete buffers.file; } });
  }
  play.addEventListener('click', function () { if (playing) { stop(); status.textContent = 'Stopped.'; } else { start(); } });
  source.addEventListener('change', function () {
    var was = !!playing;
    stop();
    if (source.value === 'file') { file.click(); } else if (source.value === 'live') {
      status.textContent = 'Use headphones: with speakers, the microphone would hear the plugin and howl. Press Play to connect your input.';
    } else if (was) { start(); }
  });
  file.addEventListener('change', function () {
    if (!file.files[0]) { return; }
    stop();
    buffers.file = file.files[0].arrayBuffer().then(function (bytes) { return context.decodeAudioData(bytes); });
    file.value = '';
    start();
  });

  var samples = new Float32Array(analyser.fftSize), shown = 0;
  (function draw() {
    analyser.getFloatTimeDomainData(samples);
    var peak = 0;
    for (var i = 0; i < samples.length; i++) { peak = Math.max(peak, Math.abs(samples[i])); }
    shown = Math.max(peak, shown * 0.92);
    meter.style.transform = 'scaleX(' + Math.max(0, Math.min(1, 1 + Math.log10(shown + 1e-6) / 2.5)) + ')';
    requestAnimationFrame(draw);
  })();
  window.demoContext = context;       // for the check in a browser (check_site.mjs)
  window.demoLevel = function () { return shown; };
})();
