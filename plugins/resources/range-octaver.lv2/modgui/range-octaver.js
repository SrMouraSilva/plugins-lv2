function (event, funcs) {
  // One function serves every instance of the plugin, so nothing mutable lives in this closure:
  // the state of each instance is kept in event.data.

  const NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  const FIRST_NOTE = 23;                       // B0, the limits of range_low and range_high in the TTL
  const LAST_NOTE = 88;                        // E6
  const SILENT_DB = -60;
  const SEND_EVERY_MS = 40;                    // a knob that is being dragged sends at most this often
  const DRAG_PIXELS = 160;                     // from one end of a knob to the other

  // The knobs: the limits and the default of their ports, as in range-octaver.ttl. "log": a logarithmic port
  const KNOBS = {
    direct_level: { min: SILENT_DB, max: 12, value: 0, step: 0.5 },
    down1_level: { min: SILENT_DB, max: 12, value: 0, step: 0.5 },
    down2_level: { min: SILENT_DB, max: 12, value: SILENT_DB, step: 0.5 },
    up1_level: { min: SILENT_DB, max: 12, value: SILENT_DB, step: 0.5 },
    tone: { min: 100, max: 4000, value: 4000, step: 10, log: true },
  };
  const SWITCHES = ['lowest_only', 'mode', 'split'];
  // The neck: the open strings of standard tuning from the top of the picture (high E) down, and how many frets
  const STRINGS = [64, 59, 55, 50, 45, 40];
  const FRETS = 22;
  const FRET_NUMBERS = [3, 5, 7, 9, 12, 15, 17, 19, 22];
  const RANGE_DEFAULTS = { range_low: 23, range_high: 47 };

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
    values.map_view = 0;
    return { values, note: 0, bypass: false, held: null, lastSent: {}, timers: {} };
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
  // Drawing

  const draw = (event) => {
    const { state, el } = event.data;
    const values = state.values;
    const low = Math.min(values.range_low, values.range_high);
    const high = Math.max(values.range_low, values.range_high);

    el.ends.forEach((end) => {
      const symbol = end.getAttribute('data-end');
      end.querySelector('.ro-end-note').textContent = noteName(values[symbol]);
    });
    el.keys.forEach((key, i) => {
      const note = FIRST_NOTE + i;
      key.classList.toggle('in', note >= low && note <= high);
      key.classList.toggle('playing', note === state.note);
    });
    el.positions.forEach((position) => {
      const note = Number(position.getAttribute('data-note'));
      position.classList.toggle('in', note >= low && note <= high);
      position.classList.toggle('playing', note === state.note);
    });
    // The range may go below the lowest string: the neck says so under its open strings
    el.below.textContent = low < STRINGS[STRINGS.length - 1] ? `\u2193 ${noteName(low)}` : '';
    const neck = values.map_view >= 0.5;
    el.root.setAttribute('data-view', neck ? 'neck' : 'keys');
    el.views.forEach((button) => {
      button.setAttribute('aria-checked', (Number(button.getAttribute('data-view')) === 1) === neck ? 'true' : 'false');
    });
    el.note.textContent = state.note ? noteName(state.note) : '–';
    el.root.classList.toggle('is-bypassed', state.bypass);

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
      knob.parentNode.querySelector('output').textContent = text;
      knob.parentNode.classList.toggle('is-off', symbol !== 'tone' && value <= SILENT_DB + 0.05);
    });
    el.switches.forEach((button) => {
      button.setAttribute('aria-pressed', values[button.getAttribute('data-symbol')] >= 0.5 ? 'true' : 'false');
    });
    // The voice up and the tone of the octaves stay in the vintage mode; only the voices down are made differently
    el.root.classList.toggle('is-vintage', values.mode >= 0.5);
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
  const assignMap = (event) => {
    const map = event.data.el.map;
    const state = () => event.data.state;
    const noteAt = (e) => {
      const { keyRow, positions } = event.data.el;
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
      const box = keyRow.getBoundingClientRect();
      return clamp(FIRST_NOTE + Math.floor(((e.clientX - box.left) / box.width) * (LAST_NOTE - FIRST_NOTE + 1)), FIRST_NOTE, LAST_NOTE);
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

    el.knobs.forEach((knob) => assignKnob(event, knob));
    assignMap(event);
    el.views.forEach((button) => button.addEventListener('click', () => set(event, 'map_view', Number(button.getAttribute('data-view')))));
    el.ends.forEach((end) => {
      const symbol = end.getAttribute('data-end');
      end.querySelectorAll('.ro-step').forEach((button) => {
        button.addEventListener('click', () => setEnd(event, symbol, values()[symbol] + Number(button.getAttribute('data-step'))));
      });
    });
    el.switches.forEach((button) => {
      const symbol = button.getAttribute('data-symbol');
      button.addEventListener('click', () => set(event, symbol, values()[symbol] >= 0.5 ? 0 : 1));
    });
  };

  const cacheElements = (event) => {
    const root = event.icon.find('.range-octaver')[0];
    const keyRow = root.querySelector('.ro-keys');
    // One key for each note of the range of the ports; the names of the E strings and of every C under the map
    const marks = root.querySelector('.ro-marks');
    keyRow.textContent = '';
    marks.textContent = '';
    for (let note = FIRST_NOTE; note <= LAST_NOTE; note++) {
      const key = document.createElement('span');
      key.className = `ro-key${NOTES[note % 12].length > 1 ? ' black' : ''}`;
      keyRow.appendChild(key);
      const mark = document.createElement('span');
      mark.textContent = note % 12 === 4 ? noteName(note) : '';
      marks.appendChild(mark);
    }

    // The neck: a cell for each position, string by string; the numbers of some frets under it
    const neck = root.querySelector('.ro-neck');
    const frets = root.querySelector('.ro-frets');
    neck.textContent = '';
    frets.textContent = '';
    STRINGS.forEach((open, string) => {
      for (let fret = 0; fret <= FRETS; fret++) {
        const position = document.createElement('span');
        position.className = `ro-position${fret === 0 ? ' open' : ''}`;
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
    frets.firstChild.className = 'ro-below';

    event.data.el = {
      root,
      positions: Array.from(neck.children),
      below: frets.firstChild,
      views: Array.from(root.querySelectorAll('.ro-view')),
      keyRow,
      keys: Array.from(keyRow.children),
      map: root.querySelector('.ro-map'),
      note: root.querySelector('.ro-note'),
      ends: Array.from(root.querySelectorAll('.ro-end')),
      knobs: Array.from(root.querySelectorAll('.ro-knob')),
      switches: Array.from(root.querySelectorAll('.ro-chip')),
    };
  };

  // ---------------------------------------------------------------------------
  // Events from the plugin / MOD UI. Returns whether what is drawn may have changed

  const handlePort = (event, symbol, value) => {
    const state = event.data.state;
    const number = Number(value);

    if (symbol === 'lowest_note') {
      state.note = Math.round(number);
    } else if (symbol === ':bypass') {
      state.bypass = number >= 0.5;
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
