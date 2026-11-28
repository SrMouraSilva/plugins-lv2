function (event, funcs) {
  // One function serves every instance of the plugin: the state of each one is kept in event.data

  // The knobs of the pedal, as the ports in terrarium-poly-octave.ttl: 0..1, unity in the middle
  const DEFAULTS = { dry: 0.5, down2: 0, down1: 0.5, up1: 0 };
  const SEND_EVERY_MS = 40;
  const DRAG_PIXELS = 160;
  const clamp = (value) => Math.max(0, Math.min(1, value));

  // The level a position gives, as util/Mapping.h and util/EffectState.h of the project compute it
  const text = (position) => {
    const offset = 1 / 18;
    const level = Math.exp((Math.log(20 + offset) - Math.log(offset)) * position + Math.log(offset)) - offset;
    if (position <= 0.001) return 'Off';
    const db = 20 * Math.log10(level);
    return `${db > 0.05 ? '+' : ''}${(Math.abs(db) < 0.05 ? 0 : db).toFixed(1)} dB`;
  };

  const draw = (event) => {
    event.data.knobs.forEach((knob) => {
      const value = event.data.values[knob.getAttribute('data-symbol')];
      knob.style.setProperty('--turn', value.toFixed(4));
      knob.setAttribute('aria-valuemin', 0);
      knob.setAttribute('aria-valuemax', 1);
      knob.setAttribute('aria-valuenow', value);
      knob.setAttribute('aria-valuetext', text(value));
      knob.parentNode.querySelector('output').textContent = text(value);
    });
  };

  const send = (event, symbol) => {
    clearTimeout(event.data.timers[symbol]);
    event.data.lastSent[symbol] = Date.now();
    funcs.set_port_value(symbol, event.data.values[symbol]);
  };

  const set = (event, symbol, value, dragging) => {
    event.data.values[symbol] = Math.round(clamp(value) * 1000) / 1000;
    draw(event);
    const wait = SEND_EVERY_MS - (Date.now() - (event.data.lastSent[symbol] || 0));
    clearTimeout(event.data.timers[symbol]);
    if (!dragging || wait <= 0) send(event, symbol);
    else event.data.timers[symbol] = setTimeout(() => send(event, symbol), wait);
  };

  const assignKnob = (event, knob) => {
    const symbol = knob.getAttribute('data-symbol');
    // MOD UI drags the pedal and pans the pedalboard with these: a knob keeps them to itself
    ['mousedown', 'touchstart'].forEach((type) => knob.addEventListener(type, (e) => e.stopPropagation()));
    knob.addEventListener('pointerdown', (down) => {
      if (down.button > 0) return;
      down.preventDefault();
      knob.focus({ preventScroll: true });
      try { knob.setPointerCapture(down.pointerId); } catch (e) { /* the pointer is already gone */ }
      const from = event.data.values[symbol];
      const scale = knob.getBoundingClientRect().height / knob.offsetHeight || 1;   // the zoom of the pedalboard
      event.data.held = symbol;
      const move = (e) => set(event, symbol, from + (down.clientY - e.clientY) / (DRAG_PIXELS * scale), true);
      const end = () => {
        knob.removeEventListener('pointermove', move);
        knob.removeEventListener('pointerup', end);
        knob.removeEventListener('pointercancel', end);
        event.data.held = null;
        send(event, symbol);
      };
      knob.addEventListener('pointermove', move);
      knob.addEventListener('pointerup', end);
      knob.addEventListener('pointercancel', end);
    });
    knob.addEventListener('dblclick', () => set(event, symbol, DEFAULTS[symbol]));
    knob.addEventListener('keydown', (e) => {
      const steps = { ArrowUp: 0.025, ArrowRight: 0.025, ArrowDown: -0.025, ArrowLeft: -0.025, PageUp: 0.1, PageDown: -0.1, Home: -1, End: 1 };
      if (!(e.key in steps)) return;
      e.preventDefault();
      e.stopPropagation();
      set(event, symbol, event.data.values[symbol] + steps[e.key]);
    });
  };

  const handlePort = (event, symbol, value) => {
    // what a finger is holding has the last word until it lets go
    if (!(symbol in event.data.values) || event.data.held === symbol) return false;
    event.data.values[symbol] = clamp(Number(value));
    return true;
  };

  if (event.type === 'start') {
    Object.assign(event.data, { values: Object.assign({}, DEFAULTS), held: null, lastSent: {}, timers: {} });
    event.data.knobs = Array.from(event.icon.find('.tpo-knob'));
    event.data.knobs.forEach((knob) => assignKnob(event, knob));
    for (const port of event.ports) handlePort(event, port.symbol, port.value);
    draw(event);
  } else if (event.data.values && event.type === 'change') {
    if (handlePort(event, event.symbol, event.value)) draw(event);
  }
}
