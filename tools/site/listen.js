/* Copyright 2021-2026 Paulo Mateus -- SPDX-License-Identifier: Apache-2.0

   "Listen", on the cards of the landing page: a guitar through the plugin itself (the same WebAssembly and worklet as the Try it pages,
   tools/web-demo), once, with a switch to hear it without the effect. Nothing is loaded before the tap. listen.json is written by
   tools/web-demo/page.py. */
(function () {
  'use strict';

  var Context = window.AudioContext || window.webkitAudioContext;
  if (!Context || !window.AudioWorkletNode || !window.WebAssembly) { return; }
  var context = null, analyser = null, clips = {}, turn = 0, stopLast = null;

  function get(address, kind) { return fetch(address).then(function (r) { if (!r.ok) { throw new Error(address); } return r[kind](); }); }
  function gain(value, to) { var node = context.createGain(); node.gain.value = value; node.connect(to); return node; }
  function clip(id) {
    if (!clips[id]) {
      clips[id] = get('demo/' + id + '.mp3', 'arrayBuffer').then(function (bytes) { return context.decodeAudioData(bytes); });
      clips[id].catch(function () { delete clips[id]; });
    }
    return clips[id];
  }
  var worklet = null;
  function begin() {      // in the tap: the browser lets nothing else start the sound
    if (!context) {
      context = new Context();
      analyser = context.createAnalyser();
      analyser.connect(context.destination);
    }
    context.resume();
    if (!worklet) { worklet = context.audioWorklet.addModule('demo/worklet.js'); worklet.catch(function () { worklet = null; }); }
    return worklet;
  }

  [].forEach.call(document.querySelectorAll('.plugin-listen'), function (box) {
    var name = box.dataset.plugin, title = box.dataset.name;
    var button = box.querySelector('.listen'), label = button.querySelector('span'), effect = box.querySelector('.effect');
    var wet = null, clean = null, on = true, stop = null;

    function say(text, now) { label.textContent = text; button.setAttribute('aria-label', text + ': ' + title); box.classList.toggle('is-on', !!now); }
    function mix() {
      effect.textContent = on ? 'Effect on' : 'Effect off';
      effect.classList.toggle('is-off', !on);
      if (wet) { wet.gain.setTargetAtTime(on ? 1 : 0, context.currentTime, 0.012); clean.gain.setTargetAtTime(on ? 0 : 1, context.currentTime, 0.012); }
    }
    function end() { turn++; if (stop) { stop(); } stop = null; stopLast = null; wet = clean = null; effect.hidden = true; say('Listen'); }

    function start() {
      if (stopLast) { stopLast(); }
      var mine = ++turn, ready = begin();
      stopLast = end;
      on = true; say('Loading', true);
      Promise.all([get('plugins/' + name + '/listen.json', 'json'), get('plugins/' + name + '/' + name + '.wasm', 'arrayBuffer'), ready]).then(function (got) {
        var spec = got[0];
        return clip(spec.clip).then(function (buffer) {
          if (mine !== turn) { return; }
          var plugin = new AudioWorkletNode(context, 'lv2-plugin', {
            numberOfInputs: 1, numberOfOutputs: spec.outs.length, outputChannelCount: spec.outs.map(function () { return 1; }),
            channelCount: spec.ins.length, channelCountMode: 'explicit',
            processorOptions: { bytes: got[1], ports: spec.ports, ins: spec.ins, outs: spec.outs, watch: [] },
          });
          var master = gain(0, analyser), source = context.createBufferSource();
          wet = gain(1, master); clean = gain(0, master);
          spec.jacks.forEach(function (jack) {
            var to = wet;
            if (jack.pan && context.createStereoPanner) { to = context.createStereoPanner(); to.pan.value = jack.pan; to.connect(wet); }
            plugin.connect(to, jack.output);
          });
          source.buffer = buffer; source.connect(plugin); source.connect(clean);
          source.onended = function () { if (mine === turn) { end(); } };
          plugin.onprocessorerror = function () { if (mine === turn) { end(); say('No sound here'); } };
          stop = function () {
            master.gain.setTargetAtTime(0, context.currentTime, 0.02);
            source.onended = null; source.stop(context.currentTime + 0.15);
            setTimeout(function () { plugin.port.postMessage('end'); plugin.disconnect(); master.disconnect(); }, 200);
          };
          master.gain.setTargetAtTime(0.69, context.currentTime, 0.02);
          source.start(0, 0, spec.seconds);
          effect.hidden = false; mix(); say('Stop', true);
        });
      }).catch(function () { if (mine === turn) { end(); say('No sound here'); } });
    }

    button.addEventListener('click', function () { if (box.classList.contains('is-on')) { end(); } else { start(); } });
    effect.addEventListener('click', function () { on = !on; mix(); });
    say('Listen');
    box.hidden = false;
  });

  addEventListener('pagehide', function () { if (stopLast) { stopLast(); } });

  // For the check in a browser (tools/web-demo/check_site.mjs)
  window.listenLevel = function () {
    if (!analyser) { return 0; }
    var samples = new Float32Array(analyser.fftSize), sum = 0;
    analyser.getFloatTimeDomainData(samples);
    samples.forEach(function (v) { sum += v * v; });
    return Math.sqrt(sum / samples.length);
  };
})();
