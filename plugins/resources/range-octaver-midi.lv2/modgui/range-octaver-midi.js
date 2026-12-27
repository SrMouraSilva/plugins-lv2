function (event, funcs) {
  // One function serves every instance of the plugin, so nothing mutable lives in this closure:
  // the state of each instance is kept in event.data. The pedal (event.icon) and the settings page (event.settings) show
  // the same state and share the parts that look alike (the ends of the range, the map of the notes, the switches), which
  // have the same classes on both.

  const NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  const BLACK_KEYS = { 1: -0.12, 3: 0.04, 6: -0.12, 8: -0.04, 10: 0.12 };   // how far each is from the line between its white keys
  const FIRST_NOTE = 23;                       // B0, the limits of range_low and range_high in the TTL
  const LAST_NOTE = 88;                        // E6
  const SILENT_DB = -60;
  const SEND_EVERY_MS = 40;                    // a knob that is being dragged sends at most this often
  const DRAG_PIXELS = 160;                     // from one end of a knob to the other

  // The knobs: the limits and the default of their ports, as in range-octaver-midi.ttl. On the pedal they are knobs, on the settings page sliders. "log": a logarithmic port
  const KNOBS = {
    direct_level: { min: SILENT_DB, max: 12, value: 0, step: 0.5 },
    down1_level: { min: SILENT_DB, max: 12, value: 0, step: 0.5 },
    down2_level: { min: SILENT_DB, max: 12, value: SILENT_DB, step: 0.5 },
    up1_level: { min: SILENT_DB, max: 12, value: SILENT_DB, step: 0.5 },
    tone: { min: 100, max: 4000, value: 4000, step: 10, log: true },
    range_level: { min: SILENT_DB, max: 12, value: 0, step: 0.5 },
    harmonics: { min: 0, max: 100, value: 100, step: 1 },
    sensitivity: { min: 0, max: 100, value: 50, step: 1 },          // only on the settings page
    midi_velocity: { min: 0, max: 127, value: 0, step: 1 },         // only on the settings page
  };
  const SWITCHES = ['take', 'detection', 'split', 'heavy', 'mode', 'direct_sound'];
  // The keys: what they are called and, for each value of the port from 0 up, its word and its pictogram (24 x 18, drawn with
  // lines). A tap goes to the next value. The cap is dark at the value `dark` and lit at the others. `needs`: the class of an
  // option that does nothing without the detector, or without MIDI. `dots`, for more than two states: only the one in use is
  // written, over a dot for each, and each has its colour (`tone`)
  const TOGGLES = {
    detection: { name: 'Detect', dark: 0, options: [
      { word: 'Off', icon: '<path d="M2 9q2.5-7 5 0t5 0 5 0 5 0"/>' },
      { word: 'On', icon: '<path d="M2 9q2-6 4 0t4 0"/><path d="M19 12.500V3l3 2"/><circle class="solid" cx="16.5" cy="12.5" r="2.5"/>' }] },
    mode: { name: 'Mode', dark: 1, dots: true, options: [
      { word: 'Chords', icon: '<path d="M15 14.5V1"/><ellipse class="solid" cx="12" cy="15" rx="3.1" ry="1.9"/><ellipse class="solid" cx="12" cy="9.7" rx="3.1" ry="1.9"/><ellipse class="solid" cx="12" cy="4.4" rx="3.1" ry="1.9"/>' },
      { word: 'Single', icon: '<path d="M15 14V1"/><ellipse class="solid" cx="12" cy="14.4" rx="3.6" ry="2.7"/>' },
      { word: 'Quick', tone: 'quick', icon: '<path d="M18 14V1"/><ellipse class="solid" cx="15" cy="14.4" rx="3.6" ry="2.7"/><path d="M2 5h9M4 9.500h7M2 14h5"/>' },
      { word: 'Vintage', tone: 'vintage', icon: '<path d="M2 9V3h5v12h5V3h5v12h5V9"/>' }] },
    take: { name: 'Take', dark: 1, options: [
      { word: 'All', icon: '<path d="M5 4h14M5 9h14M5 14h14"/>' },
      { word: 'Lowest', icon: '<path class="faint" d="M5 4h14M5 9h14"/><path class="thick" d="M5 14h14"/>' }] },
    heavy: { name: 'Filter', dark: 0, options: [
      { word: 'Normal', icon: '<path d="M2 15c5 0 5-11 10-11s5 11 10 11"/>' },
      { word: 'Heavy', icon: '<path d="M2 15h2l2-11 2 11h2l2-11 2 11h2l2-11 2 11h2"/>' }] },
    split: { name: 'Octaves', dark: 0, options: [
      { word: 'Out + Oct', icon: '<path d="M2 4h4l5 5M2 14h4l5-5h10M18 6l3 3-3 3"/>' },
      { word: 'Oct only', icon: '<path d="M2 4h19M18 1l3 3-3 3M2 14h19M18 11l3 3-3 3"/>' }] },
    direct_sound: { name: 'Direct', dark: 0, dots: true, options: [
      { word: 'Full', tone: 'full', icon: '<path d="M4 5.5v7"/><path d="M8 2v14"/><path d="M12 4v10"/><path d="M16 2.5v13"/><path d="M20 6v6"/>' },
      { word: 'No range', tone: 'range', needs: 'needs-notes', icon: '<path d="M4 9h.01M8 9h.01"/><path d="M12 4v10"/><path d="M16 2.5v13"/><path d="M20 6v6"/>' },
      { word: 'Fades', tone: 'synth', needs: 'needs-midi', icon: '<path d="M4 2v14"/><path d="M8 3.5v11"/><path d="M12 5.25v7.5"/><path d="M16 7v4"/><path d="M20 8.995v0.01"/>' }] },
  };
  // How late each output is, in ms, measured with tools/midi-test/delays.py (the audio) and latency.py (MIDI, on a computer):
  // [note, delay], and in between a straight line. For MIDI under E2, a bass
  const DELAYS = {
    range: [[23, 21], [28, 19], [40, 14], [52, 13], [59, 10], [64, 9], [71, 6], [76, 5], [88, 4]],
    rangeHeavy: [[23, 21], [28, 15], [40, 11], [59, 11], [64, 10], [71, 8], [88, 6]],
    octave: [[23, 17], [40, 15], [52, 14], [59, 10], [64, 9], [71, 6], [88, 4]],
    // the octaves down of Quick and Vintage: of picked notes, not of pure tones (fast_octave.py), and a guess under E1
    octaveQuick: [[23, 14], [28, 12], [40, 6], [52, 5], [60, 4], [88, 4]],
    midi: [[39, 109], [40, 49], [47, 49], [54, 44], [66, 41], [80, 39]],
    midiSingle: [[39, 59], [40, 38], [47, 38], [54, 31], [66, 26], [80, 21]],
  };
  const REST_MS = 7;                           // Out without the range waits for the filters that take it out
  const DELAY_LINE_MS = 110;                   // the right end of the line under a delay
  const HEARD_LATE_MS = 30;                    // from here a delay is felt by whoever plays
  const HARDLY_LATE_MS = 20;                   // and up to here hardly anyone notices it
  const HEARD = 6;                             // the output ports note_1 to note_6
  const SHOWN_NAMES = 3;                       // names that fit the readout
  const TRANSPOSE_LIMIT = 36;
  // The neck: the open strings of standard tuning from the top of the picture (high E) down, and how many frets
  const STRINGS = [64, 59, 55, 50, 45, 40];
  const FRETS = 22;
  const FRET_NUMBERS = [3, 5, 7, 9, 12, 15, 17, 19, 22];
  const RANGE_DEFAULTS = { range_low: 23, range_high: 47 };
  const WHOLE = ['midi_notes', 'midi_transpose', 'midi_channel'];
  const SLIDER_STEPS = 1000;                   // the positions of a slider of the settings page
  // The settings page: from these widths (CSS pixels of the screen it is drawn on) more panels share a page
  const WIDEST_PX = 1500;
  const WIDE_PX = 1100;
  const MEDIUM_PX = 760;
  const SHORT_PX = 700;                        // below this height, the descriptions go and everything gets tighter

  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const noteName = (note) => `${NOTES[note % 12]}${Math.floor(note / 12) - 1}`;

  const toPosition = (knob, value) => (knob.log
    ? Math.log(value / knob.min) / Math.log(knob.max / knob.min)
    : (value - knob.min) / (knob.max - knob.min));
  const fromPosition = (knob, position) => {
    const p = clamp(position, 0, 1);
    const value = knob.log ? knob.min * Math.pow(knob.max / knob.min, p) : knob.min + p * (knob.max - knob.min);
    return clamp(Math.round(value / knob.step) * knob.step, knob.min, knob.max);
  };
  const knobText = (symbol, value) => {
    if (symbol === 'harmonics' || symbol === 'sensitivity') return `${Math.round(value)}%`;
    if (symbol === 'midi_velocity') return value < 0.5 ? 'Follows playing' : `${Math.round(value)}`;
    if (symbol === 'tone') return value >= 1000 ? `${(value / 1000).toFixed(1)} kHz` : `${Math.round(value)} Hz`;
    if (value <= SILENT_DB + 0.05) return 'Off';
    return `${value > 0 ? '+' : ''}${Number(value.toFixed(1))} dB`;
  };

  // ---------------------------------------------------------------------------
  // State: the values of the ports, the lowest note that plays, bypass, and what a finger is holding

  const newState = () => {
    const values = Object.assign({}, RANGE_DEFAULTS);
    Object.keys(KNOBS).forEach((symbol) => { values[symbol] = KNOBS[symbol].value; });
    SWITCHES.forEach((symbol) => { values[symbol] = 0; });
    values.detection = 1;
    values.map_view = 0;
    values.midi_notes = 1;
    values.midi_transpose = 0;
    values.midi_channel = 1;
    return { values, heard: new Array(HEARD).fill(0), note: 0, bypass: false, held: null, lastSent: {}, timers: {} };
  };

  // MOD UI does not send our own changes back as 'change' events, so what is drawn is what we last sent, until the host
  // says otherwise: a controller assigned to the port, a preset
  const send = (event, symbol, value) => {
    const state = event.data.state;
    clearTimeout(state.timers[symbol]);
    state.lastSent[symbol] = Date.now();
    funcs.set_port_value(symbol, value);
  };

  // While something is dragged: at most one message every SEND_EVERY_MS, and the last value always gets there
  const sendThrottled = (event, symbol, value) => {
    const state = event.data.state;
    const wait = SEND_EVERY_MS - (Date.now() - (state.lastSent[symbol] || 0));
    clearTimeout(state.timers[symbol]);
    if (wait <= 0) send(event, symbol, value);
    else state.timers[symbol] = setTimeout(() => send(event, symbol, value), wait);
  };

  const set = (event, symbol, value, dragging) => {
    event.data.state.values[symbol] = value;
    (dragging ? sendThrottled : send)(event, symbol, value);
    draw(event);
  };

  // Moves one end of the range; the other one is pushed along, so "from" never goes above "to"
  const setEnd = (event, end, note, dragging) => {
    const values = event.data.state.values;
    const value = clamp(Math.round(note), FIRST_NOTE, LAST_NOTE);
    const other = end === 'range_low' ? 'range_high' : 'range_low';
    if (end === 'range_low' ? value > values[other] : value < values[other]) set(event, other, value, dragging);
    set(event, end, value, dragging);
  };

  // ---------------------------------------------------------------------------
  // About how late each output is with these settings: { out, octave, range, midi }, each [soonest, latest] in ms over the
  // notes it may carry, or null when nothing leaves there

  const delayAt = (points, note) => {
    if (note <= points[0][0]) return points[0][1];
    for (let i = 1; i < points.length; i++) {
      const [from, before] = points[i - 1];
      const [to, after] = points[i];
      if (note <= to) return before + ((after - before) * (note - from)) / (to - from);
    }
    return points[points.length - 1][1];
  };

  // From the soonest note of the range to the latest, never a mean: a wide range would hide its slow low notes in it
  const delayOver = (points, low, high) => {
    let soonest = Infinity;
    let latest = 0;
    for (let note = low; note <= high; note++) {
      const ms = Math.round(delayAt(points, note));
      soonest = Math.min(soonest, ms);
      latest = Math.max(latest, ms);
    }
    return [soonest, latest];
  };

  const delays = (values, low, high, bypassed) => {
    const heard = (symbol) => values[symbol] > SILENT_DB + 0.05;
    const heavy = values.heavy >= 0.5 && values.detection >= 0.5;
    const down = heard('down1_level') || heard('down2_level');
    const octaves = down || heard('up1_level') ? delayOver(DELAYS.octave, low, high) : null;
    if (down && values.mode >= 1.5) {
      const quick = delayOver(DELAYS.octaveQuick, low, high);
      octaves[0] = Math.min(octaves[0], quick[0]);
      if (!heard('up1_level')) octaves[1] = quick[1];
    }
    const notes = values.midi_notes >= 1.5 ? [FIRST_NOTE, LAST_NOTE] : [low, high];
    if (bypassed) return { out: [0, 0], octave: null, range: null, midi: null };
    return {
      out: heard('direct_level') ? (values.direct_sound === 1 && values.detection >= 0.5 ? [REST_MS, REST_MS] : [0, 0]) : values.split < 0.5 ? octaves : null,
      octave: octaves,
      range: heard('range_level') ? delayOver(heavy ? DELAYS.rangeHeavy : DELAYS.range, low, high) : null,
      midi: values.midi_notes >= 0.5 ? delayOver(values.mode >= 0.5 ? DELAYS.midiSingle : DELAYS.midi, ...notes) : null,
    };
  };

  const delayText = ([soonest, latest]) => (latest === 0 ? '0 ms' : soonest === latest ? `\u2248 ${latest} ms` : `${soonest}\u2013${latest} ms`);

  // ---------------------------------------------------------------------------
  // Drawing

  const setText = (element, text) => { if (element.textContent !== text) element.textContent = text; };
  const isOn = (value) => (value ? 'true' : 'false');

  const draw = (event) => {
    const { state, el } = event.data;
    const values = state.values;
    const low = Math.min(values.range_low, values.range_high);
    const high = Math.max(values.range_low, values.range_high);
    const listening = values.detection >= 0.5;
    // the notes that light up: those that are heard, or without detection the lowest one, found from the sound
    const playing = listening ? state.heard.filter((note) => note > 0) : [state.note].filter((note) => note > 0);
    const neck = values.map_view >= 0.5;

    el.roots.forEach((root) => {
      root.setAttribute('data-view', neck ? 'neck' : 'keys');
      root.classList.toggle('is-bypassed', state.bypass);
      root.classList.toggle('is-deaf', !listening);
      root.classList.toggle('is-mute', values.midi_notes < 0.5);
      root.classList.toggle('is-idle', !listening && values.midi_notes < 0.5 && values.mode < 1.5); // (Quick and Vintage listen by themselves)
    });
    el.ends.forEach((end) => {
      setText(end.querySelector('.rom-end-note'), noteName(values[end.getAttribute('data-end')]));
    });
    el.maps.forEach((map) => {
      map.keys.forEach((key, i) => {
        const note = FIRST_NOTE + i;
        key.classList.toggle('in', note >= low && note <= high);
        key.classList.toggle('playing', playing.indexOf(note) >= 0);
      });
      map.positions.forEach((position) => {
        const note = Number(position.getAttribute('data-note'));
        position.classList.toggle('in', note >= low && note <= high);
        position.classList.toggle('playing', playing.indexOf(note) >= 0);
      });
      // The range may go below the lowest string: the neck says so under its open strings
      setText(map.below, low < STRINGS[STRINGS.length - 1] ? `\u2193 ${noteName(low)}` : '');
    });
    el.views.forEach((button) => button.setAttribute('aria-checked', isOn((Number(button.getAttribute('data-view')) === 1) === neck)));
    const names = playing.slice(0, SHOWN_NAMES).map(noteName).join(' ');
    el.labels.forEach((label) => setText(label, listening ? 'Heard' : 'Lowest'));
    el.notes.forEach((note) => setText(note, playing.length ? `${names}${playing.length > SHOWN_NAMES ? ' \u2026' : ''}` : '\u2013'));
    el.sends.forEach((button) => button.setAttribute('aria-checked', isOn(Number(button.getAttribute('data-notes')) === values.midi_notes)));
    el.semitones.forEach((output) => setText(output, `${values.midi_transpose > 0 ? '+' : ''}${values.midi_transpose}`));
    el.switches.forEach((button) => {
      const symbol = button.getAttribute('data-symbol');
      const { name, dark, options } = TOGGLES[symbol];
      const now = clamp(Math.round(values[symbol]), 0, options.length - 1);
      button.setAttribute('data-lit', isOn(now !== dark));
      button.setAttribute('data-tone', options[now].tone || '');
      button.setAttribute('aria-label', `${name}: ${options[now].word}`);
      Array.from(button.querySelectorAll('[data-option]')).forEach((part) => {
        part.classList.toggle('is-now', Number(part.getAttribute('data-option')) === now);
      });
    });

    const late = delays(values, low, high, state.bypass);
    el.delays.forEach((output) => {
      const range = late[output.getAttribute('data-delay')];
      const [soonest, latest] = range || [0, 0];
      setText(output, range ? delayText(range) : 'off');
      // the colour is the one of the latest note
      output.setAttribute('data-late', !range ? 'off' : latest <= HARDLY_LATE_MS ? 'hardly' : latest < HEARD_LATE_MS ? 'some' : 'heard');
      output.style.setProperty('--soonest', `${(100 * Math.min(soonest / DELAY_LINE_MS, 1)).toFixed(1)}%`);
      // (at least a visible dot, also when the notes are 1 ms apart)
      output.style.setProperty('--latest', `${latest ? (100 * Math.min(Math.max(latest, soonest + 4) / DELAY_LINE_MS, 1)).toFixed(1) : 0}%`);
      // the light of the jack: something leaves by it
      output.parentNode.classList.toggle('is-live', !!range);
    });

    el.knobs.forEach((knob) => {
      const symbol = knob.getAttribute('data-symbol');
      const spec = KNOBS[symbol];
      const value = values[symbol];
      const text = knobText(symbol, value);
      knob.style.setProperty('--turn', toPosition(spec, value).toFixed(4));
      knob.setAttribute('aria-valuemin', spec.min);
      knob.setAttribute('aria-valuemax', spec.max);
      knob.setAttribute('aria-valuenow', value);
      knob.setAttribute('aria-valuetext', text);
      setText(knob.parentNode.querySelector('output'), text);
      knob.parentNode.classList.toggle('is-off', spec.min === SILENT_DB && value <= SILENT_DB + 0.05);
      knob.parentNode.classList.toggle('needs-notes', symbol === 'harmonics');
    });

    // The settings page
    el.sliders.forEach((slider) => {
      const symbol = slider.getAttribute('data-symbol');
      const position = toPosition(KNOBS[symbol], values[symbol]);
      const text = knobText(symbol, values[symbol]);
      // the one under a finger is where the finger is
      if (state.held !== symbol) slider.value = String(Math.round(position * SLIDER_STEPS));
      slider.style.setProperty('--roms-fill', `${(100 * position).toFixed(1)}%`);
      slider.setAttribute('aria-valuetext', text);
      setText(slider.parentNode.querySelector('output'), text);
    });
    if (el.channel) setText(el.channel, String(values.midi_channel));
    if (el.rangeText) setText(el.rangeText, `${noteName(low)} \u2013 ${noteName(high)}`);
  };

  // ---------------------------------------------------------------------------
  // Fingers, mouse and keyboard

  // MOD UI drags the pedal and pans the pedalboard with these: what is dragged here must not reach them
  const keepToItself = (element) => {
    ['mousedown', 'touchstart'].forEach((type) => element.addEventListener(type, (e) => e.stopPropagation()));
  };

  // Follows a pointer from pointerdown until it is lifted
  const drag = (element, start, move, end) => {
    element.addEventListener('pointerdown', (down) => {
      if (down.button > 0) return;
      down.preventDefault();
      element.focus({ preventScroll: true });
      if (element.setPointerCapture) {
        try { element.setPointerCapture(down.pointerId); } catch (e) { /* the pointer is already gone */ }
      }
      const context = start(down);
      const onMove = (e) => { if (e.pointerId === down.pointerId) move(e, context); };
      const onEnd = (e) => {
        if (e.pointerId !== down.pointerId) return;
        element.removeEventListener('pointermove', onMove);
        element.removeEventListener('pointerup', onEnd);
        element.removeEventListener('pointercancel', onEnd);
        end(context);
      };
      element.addEventListener('pointermove', onMove);
      element.addEventListener('pointerup', onEnd);
      element.addEventListener('pointercancel', onEnd);
    });
  };

  const assignKnob = (event, knob) => {
    const symbol = knob.getAttribute('data-symbol');
    const spec = KNOBS[symbol];
    const state = () => event.data.state;
    const turn = (position, dragging) => set(event, symbol, fromPosition(spec, position), dragging);

    keepToItself(knob);
    drag(knob,
      (down) => {
        state().held = symbol;
        return { y: down.clientY, position: toPosition(spec, state().values[symbol]), box: knob.getBoundingClientRect() };
      },
      // (the pedalboard may be zoomed: the distance is measured against the size the knob has on the screen)
      (e, from) => turn(from.position + (from.y - e.clientY) / (DRAG_PIXELS * (from.box.height / knob.offsetHeight || 1)), true),
      () => {
        state().held = null;
        send(event, symbol, state().values[symbol]);
      });
    knob.addEventListener('dblclick', () => set(event, symbol, spec.value));
    knob.addEventListener('keydown', (e) => {
      const position = toPosition(spec, state().values[symbol]);
      const steps = { ArrowUp: 0.025, ArrowRight: 0.025, ArrowDown: -0.025, ArrowLeft: -0.025, PageUp: 0.1, PageDown: -0.1 };
      if (e.key in steps) turn(position + steps[e.key]);
      else if (e.key === 'Home') turn(0);
      else if (e.key === 'End') turn(1);
      else return;
      e.preventDefault();
      e.stopPropagation();
    });
  };

  // The map: the nearer end of the range goes to the note under the finger, and follows it
  const assignMap = (event, { map, keyRow, keys, positions }) => {
    const state = () => event.data.state;
    const noteAt = (e) => {
      if (state().values.map_view >= 0.5) {
        // the nearest position of the neck: the string by the height, the fret by the width
        const board = positions[0].parentNode.getBoundingClientRect();
        const string = clamp(Math.floor(((e.clientY - board.top) / board.height) * STRINGS.length), 0, STRINGS.length - 1);
        let fret = 0;
        for (let i = 0; i <= FRETS; i++) {
          if (e.clientX >= positions[string * (FRETS + 1) + i].getBoundingClientRect().left) fret = i;
        }
        return STRINGS[string] + fret;
      }
      // as on a keyboard: a black key where there is one, and the white key under it below its end
      const under = (key) => {
        const box = key.getBoundingClientRect();
        return e.clientX >= box.left && e.clientX < box.right && (!key.classList.contains('black') || e.clientY < box.bottom);
      };
      const black = keys.findIndex((key) => key.classList.contains('black') && under(key));
      if (black >= 0) return FIRST_NOTE + black;
      const box = keyRow.getBoundingClientRect();
      const whites = keys.filter((key) => !key.classList.contains('black'));
      const white = clamp(Math.floor(((e.clientX - box.left) / box.width) * whites.length), 0, whites.length - 1);
      return FIRST_NOTE + keys.indexOf(whites[white]);
    };

    keepToItself(map);
    drag(map,
      (down) => {
        const note = noteAt(down);
        const { range_low: low, range_high: high } = state().values;
        let end = Math.abs(note - low) < Math.abs(note - high) ? 'range_low' : 'range_high';
        if (note < low) end = 'range_low';
        if (note > high) end = 'range_high';
        state().held = 'range';
        setEnd(event, end, note, true);
        return { end };
      },
      (e, held) => setEnd(event, held.end, noteAt(e), true),
      () => {
        state().held = null;
        send(event, 'range_low', state().values.range_low);
        send(event, 'range_high', state().values.range_high);
      });
  };

  const assignEvents = (event) => {
    const el = event.data.el;
    const values = () => event.data.state.values;
    const click = (elements, action) => elements.forEach((element) => element.addEventListener('click', () => action(element)));
    const number = (element, name) => Number(element.getAttribute(name));

    el.knobs.forEach((knob) => assignKnob(event, knob));
    el.maps.forEach((map) => assignMap(event, map));
    el.sliders.forEach((slider) => assignSlider(event, slider));
    click(el.views, (button) => set(event, 'map_view', number(button, 'data-view')));
    click(el.sends, (button) => set(event, 'midi_notes', number(button, 'data-notes')));
    click(el.shifts, (button) => set(event, 'midi_transpose',
      clamp(values().midi_transpose + number(button, 'data-step'), -TRANSPOSE_LIMIT, TRANSPOSE_LIMIT)));
    click(el.channelSteps, (button) => set(event, 'midi_channel', clamp(values().midi_channel + number(button, 'data-step'), 1, 16)));
    el.ends.forEach((end) => {
      const symbol = end.getAttribute('data-end');
      click(Array.from(end.querySelectorAll('.rom-step')), (button) => setEnd(event, symbol, values()[symbol] + number(button, 'data-step')));
    });
    click(el.switches, (button) => {
      const symbol = button.getAttribute('data-symbol');
      set(event, symbol, (Math.round(values()[symbol]) + 1) % TOGGLES[symbol].options.length);
    });
    if (el.page) assignPage(event);
  };

  const assignSlider = (event, slider) => {
    const symbol = slider.getAttribute('data-symbol');
    const state = () => event.data.state;
    const value = () => fromPosition(KNOBS[symbol], Number(slider.value) / SLIDER_STEPS);
    slider.addEventListener('input', () => {
      state().held = symbol;
      set(event, symbol, value(), true);
    });
    // let go: the last value goes at once, and the host has the last word again
    slider.addEventListener('change', () => {
      state().held = null;
      set(event, symbol, value());
    });
  };

  // ---------------------------------------------------------------------------
  // The settings page: panels spread over as many pages as the screen needs (docs/custom-settings-pages.md)

  const findPage = (root) => {
    const panel = (name) => root.querySelector(`[data-panel="${name}"]`);
    return {
      root,
      pager: root.querySelector('.roms-pager'),
      stock: root.querySelector('.roms-stock'),
      panels: ['range', 'mix', 'octaves', 'midi', 'presets'].map(panel),
      page: 0,
      key: '',
    };
  };

  // MOD UI's page has no viewport meta tag, so a phone or a tablet shows it as a ~1024px page shrunk to the screen.
  // This draws the page in the size of the screen instead: its box is made as many CSS pixels wide as the screen has,
  // and scaled up to cover the window. Only touch screens that really are shrunk are touched
  const fitToScreen = (root) => {
    const style = root.style;
    const layoutW = Math.max(window.innerWidth, document.documentElement.scrollWidth);
    const layoutH = window.innerHeight;
    const screen = window.screen || {};
    const touch = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
    // screen.width follows the orientation on Android but not on iOS: take the long side when the page is wide
    const device = layoutW > layoutH ? Math.max(screen.width, screen.height) : Math.min(screen.width, screen.height);
    const ratio = touch && device > 0 ? device / layoutW : 1;

    if (ratio > 0.3 && ratio < 0.95) {
      style.right = style.bottom = 'auto';
      style.width = `${layoutW * ratio}px`;
      style.height = `${layoutH * ratio}px`;
      style.transformOrigin = '0 0';
      style.transform = `scale(${1 / ratio})`;
    } else {
      style.right = style.bottom = style.width = style.height = style.transformOrigin = style.transform = '';
    }
  };

  const box = (className, children) => {
    const element = document.createElement('div');
    element.className = className;
    element.append(...children);
    return element;
  };

  // Everything back in the stock, in the order it was written, and the pages (with their rows) thrown away
  const gather = (view) => {
    view.stock.append(...view.panels);
    view.pager.textContent = '';
  };

  const setPages = (view, groups) => {
    return groups.map((nodes) => {
      const page = box('roms-page', nodes);
      view.pager.append(page);
      return page;
    });
  };

  const fits = (page) => [page, ...page.querySelectorAll('.roms-panel, .roms-column, .roms-row')]
    .every((el) => el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1);

  // What goes on which page, from the layout that keeps the most together to one panel a page
  const arrangements = (view, width) => {
    const [range, mix, octaves, midi, presets] = view.panels;
    const row = (...nodes) => box('roms-row', nodes);
    const column = (...nodes) => box('roms-column', nodes);
    return [
      ...(width >= WIDEST_PX ? [() => [[row(range, column(mix, octaves), midi, presets)]]] : []),
      ...(width >= WIDE_PX ? [
        () => [[column(row(range, midi), row(mix, octaves))], [presets]],
        () => [[row(range, column(mix, octaves), midi)], [presets]],
      ] : []),
      ...(width >= MEDIUM_PX ? [
        () => [[row(range, midi)], [row(mix, octaves)], [presets]],
        () => [[range], [row(mix, octaves)], [midi], [presets]],
      ] : []),
      () => [[range], [mix], [octaves], [midi], [presets]],
    ];
  };

  const layoutPages = (view, width) => {
    let pages = [];
    for (const make of arrangements(view, width)) {
      gather(view);                        // before make(): it moves the panels into its rows
      pages = setPages(view, make());
      if (pages.every(fits)) return;
    }
    // What still does not fit scrolls, rather than being cut off
    pages.forEach((page) => page.classList.toggle('is-scroll', !fits(page)));
  };

  const goToPage = (view, index, smooth) => {
    const pager = view.pager;
    const left = clamp(index, 0, Math.max(0, pager.children.length - 1)) * pager.clientWidth;
    const still = !smooth || !window.matchMedia || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (still || !pager.scrollTo) pager.scrollLeft = left;
    else pager.scrollTo({ left, behavior: 'smooth' });
  };

  // The dots, the buttons and the status for screen readers
  const updateNav = (view) => {
    const { pager, root } = view;
    const count = pager.children.length;
    const dots = root.querySelector('.roms-dots');
    view.page = clamp(Math.round(pager.scrollLeft / (pager.clientWidth || 1)), 0, Math.max(0, count - 1));
    if (dots.children.length !== count) {
      dots.textContent = '';
      for (let i = 0; i < count; i++) {
        const dot = box('roms-dot', []);
        dot.setAttribute('data-page', i);
        dots.append(dot);
      }
    }
    Array.from(dots.children).forEach((dot, i) => dot.classList.toggle('is-current', i === view.page));
    root.querySelector('.roms-prev').disabled = view.page <= 0;
    root.querySelector('.roms-next').disabled = view.page >= count - 1;
    root.querySelector('.roms-page-status').textContent = `Page ${view.page + 1} of ${count}`;
  };

  const layoutSettings = (event) => {
    const view = event.data.el.page;
    const root = view.root;
    // Hidden (the window is closed): nothing to measure; it is laid out when it opens
    if (!root.getClientRects().length) {
      view.key = '';
      return;
    }
    fitToScreen(root);
    const width = root.clientWidth;
    const height = root.clientHeight;
    const key = `${width}x${height}`;
    if (!width || !height || key === view.key) return;
    view.key = key;
    view.laying = true;

    const keep = view.page;
    root.setAttribute('data-w', width >= WIDE_PX ? 'l' : width >= MEDIUM_PX ? 'm' : 's');
    root.setAttribute('data-h', height < SHORT_PX ? 's' : 'm');
    layoutPages(view, width);
    goToPage(view, keep, false);
    view.laying = false;
    updateNav(view);
  };

  const scheduleLayout = (event) => {
    const view = event.data.el.page;
    cancelAnimationFrame(view.layoutFrame);
    view.layoutFrame = requestAnimationFrame(() => layoutSettings(event));
  };

  // MOD UI's Performance view shows a second copy of the settings template, which no script ever sees: it would stay the
  // bare HTML. While that view shows this plugin, the live page takes the copy's place, and goes back to <body> (where
  // MOD UI keeps its window) when the view closes or shows another plugin
  const adoptInPerformanceView = (event) => {
    const host = document.querySelector('.js-performance-plugin-settings');
    const view = document.getElementById('performance');
    if (!host || !view || typeof MutationObserver !== 'function') return;
    const live = event.settings[0];
    const instance = live.getAttribute('mod-instance');
    let home = null;

    const release = () => {
      if (!live.hasAttribute('data-performance')) return;
      live.removeAttribute('data-performance');
      event.data.el.page.root.removeAttribute('data-performance');
      live.style.display = 'none';
      if (home) home.appendChild(live);
    };
    new MutationObserver(() => {
      const copy = Array.from(host.children).find((el) => el !== live && el.getAttribute('mod-instance') === instance);
      if (copy) {
        if (!live.hasAttribute('data-performance')) home = live.parentNode;
        copy.replaceWith(live);
        live.style.display = 'block';
        live.setAttribute('data-performance', '');
        event.data.el.page.root.setAttribute('data-performance', '');
      } else if (live.parentNode !== host) {
        release();
      }
    }).observe(host, { childList: true });
    new MutationObserver(() => {
      if (getComputedStyle(view).display === 'none') release();
    }).observe(view, { attributes: true, attributeFilter: ['class', 'style'] });
  };

  const assignPage = (event) => {
    const view = event.data.el.page;
    const root = view.root;
    const step = (direction) => goToPage(view, view.page + direction, true);
    root.querySelector('.roms-prev').addEventListener('click', () => step(-1));
    root.querySelector('.roms-next').addEventListener('click', () => step(1));
    root.querySelector('.roms-dots').addEventListener('click', (e) => {
      const dot = e.target.closest('.roms-dot');
      if (dot) goToPage(view, Number(dot.getAttribute('data-page')), true);
    });
    event.settings[0].addEventListener('keydown', (e) => {
      if (e.target.matches && e.target.matches('input, select')) return;     // a slider uses the arrows itself
      if (e.key === 'ArrowRight') step(1);
      else if (e.key === 'ArrowLeft') step(-1);
    });
    view.pager.addEventListener('scroll', () => {
      if (!view.navFrame && !view.laying) {
        view.navFrame = requestAnimationFrame(() => { view.navFrame = 0; updateNav(view); });
      }
    }, { passive: true });
    // The page is laid out when it is shown and whenever the window changes
    if (typeof ResizeObserver === 'function') {
      new ResizeObserver(() => scheduleLayout(event)).observe(event.settings[0]);
    } else {
      window.addEventListener('resize', () => scheduleLayout(event));
    }
    // a web font that arrives later changes what fits on a page
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => { view.key = ''; scheduleLayout(event); });
    }
    adoptInPerformanceView(event);
    scheduleLayout(event);
  };

  // A keyboard with one key for each note of the range of the ports (the black ones over the white ones, where a piano has
  // them), with the names of the E strings under their keys; and the neck: a cell
  // for each position, string by string, with the numbers of some frets under it
  const buildMap = (root) => {
    const keyRow = root.querySelector('.rom-keys');
    const marks = root.querySelector('.rom-marks');
    keyRow.textContent = '';
    marks.textContent = '';
    let whites = 0;                            // white keys so far: where a key starts, in widths of a white key
    for (let note = FIRST_NOTE; note <= LAST_NOTE; note++) {
      const shift = BLACK_KEYS[note % 12];
      const key = document.createElement('span');
      key.className = `rom-key${shift === undefined ? '' : ' black'}`;
      key.style.setProperty('--at', shift === undefined ? whites : whites + shift);
      keyRow.appendChild(key);
      if (note % 12 === 4) {
        const mark = document.createElement('span');
        mark.textContent = noteName(note);
        mark.style.setProperty('--at', whites);
        marks.appendChild(mark);
      }
      if (shift === undefined) whites++;
    }
    [keyRow, marks].forEach((row) => row.style.setProperty('--whites', whites));
    const neck = root.querySelector('.rom-neck');
    const frets = root.querySelector('.rom-frets');
    neck.textContent = '';
    frets.textContent = '';
    STRINGS.forEach((open, string) => {
      for (let fret = 0; fret <= FRETS; fret++) {
        const position = document.createElement('span');
        position.className = `rom-position${fret === 0 ? ' open' : ''}`;
        position.setAttribute('data-note', open + fret);
        position.setAttribute('data-string', string + 1);
        position.setAttribute('data-fret', fret);
        // the thinnest string is written in lower case, as on a tab: e B G D A E
        if (fret === 0) position.textContent = string === 0 ? NOTES[open % 12].toLowerCase() : NOTES[open % 12];
        neck.appendChild(position);
      }
    });
    for (let fret = 0; fret <= FRETS; fret++) {
      const number = document.createElement('span');
      number.textContent = FRET_NUMBERS.indexOf(fret) >= 0 ? fret : '';
      frets.appendChild(number);
    }
    frets.firstChild.className = 'rom-below';
    return {
      map: root.querySelector('.rom-map'),
      keyRow,
      keys: Array.from(keyRow.children),
      positions: Array.from(neck.children),
      below: frets.firstChild,
    };
  };

  const buildToggle = (button) => {
    const { name, options, dots } = TOGGLES[button.getAttribute('data-symbol')];
    const parts = (make) => options.map((option, value) => make(option, value)).join('');
    button.classList.toggle('rom-chip-dots', !!dots);
    button.innerHTML = `<span class="rom-toggle-name">${name}</span><span class="rom-key-cap">`
      + parts(({ icon }, value) => `<svg class="rom-icon" data-option="${value}" viewBox="0 0 24 18" aria-hidden="true">${icon}</svg>`)
      + parts(({ word, needs }, value) => `<span class="rom-word ${needs || ''}" data-option="${value}">${word}</span>`)
      + (dots ? `<span class="rom-dots">${parts((option, value) => `<i data-option="${value}"></i>`)}</span>` : '') + '</span>';
  };

  const cacheElements = (event) => {
    const icon = event.icon.find('.range-octaver-midi')[0];
    // the settings window may hold the page as its only element, or inside it
    const settings = event.settings && event.settings[0];
    const page = settings && (settings.matches('.roms') ? settings : settings.querySelector('.roms'));
    const roots = [icon, page].filter(Boolean);
    const all = (selector) => roots.reduce((found, root) => found.concat(Array.from(root.querySelectorAll(selector))), []);

    event.data.el = {
      roots,
      maps: roots.map(buildMap),
      views: all('.rom-view[data-view]'),
      sends: all('.rom-send'),
      shifts: all('.rom-shift'),
      semitones: all('.rom-semitones'),
      labels: all('.rom-playing-label'),
      notes: all('.rom-note'),
      ends: all('.rom-end[data-end]'),
      knobs: all('.rom-knob'),
      switches: all('.rom-chip'),
      delays: all('.rom-delay'),
      sliders: all('.roms-slider'),
      channelSteps: all('.roms-channel-step'),
      channel: page && page.querySelector('.roms-channel'),
      rangeText: page && page.querySelector('.roms-range-text'),
      page: page && findPage(page),
    };
    event.data.el.switches.forEach(buildToggle);
  };

  // ---------------------------------------------------------------------------
  // Events from the plugin / MOD UI. Returns whether what is drawn may have changed

  const handlePort = (event, symbol, value) => {
    const state = event.data.state;
    const number = Number(value);

    const heard = /^note_([1-6])$/.exec(symbol);
    if (heard) {
      state.heard[Number(heard[1]) - 1] = Math.round(number);
    } else if (symbol === 'lowest_note') {
      state.note = Math.round(number);
    } else if (symbol === ':bypass') {
      state.bypass = number >= 0.5;
    } else if (WHOLE.indexOf(symbol) >= 0) {
      state.values[symbol] = Math.round(number);
    } else if (symbol === 'map_view') {
      state.values.map_view = number >= 0.5 ? 1 : 0;
    } else if (symbol in state.values) {
      // what a finger is holding has the last word until it lets go
      if (state.held === symbol || (state.held === 'range' && symbol in RANGE_DEFAULTS)) return false;
      state.values[symbol] = symbol in RANGE_DEFAULTS ? clamp(Math.round(number), FIRST_NOTE, LAST_NOTE) : number;
    } else {
      return false;
    }
    return true;
  };

  if (event.type === 'start') {
    event.data.state = newState();
    cacheElements(event);
    assignEvents(event);

    for (const port of event.ports) {
      handlePort(event, port.symbol, port.value);
    }
    draw(event);

  } else if (event.data.state && event.type === 'change') {
    if (handlePort(event, event.symbol, event.value)) {
      draw(event);
    }
  }
}
