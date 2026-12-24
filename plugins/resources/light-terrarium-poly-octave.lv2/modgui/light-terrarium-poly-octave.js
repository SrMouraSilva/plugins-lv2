function (event, funcs) {
  // One function serves every instance of the plugin: the state of each one is kept in event.data

  // The knobs of the pedal, as the ports in light-terrarium-poly-octave.ttl: 0..1, unity in the middle
  const DEFAULTS = { dry: 0.5, down2: 0, down1: 0.5, up1: 0 };
  const SEND_EVERY_MS = 40;
  const DRAG_PIXELS = 160;
  const SLIDER_STEPS = 1000;                   // the positions of a slider of the settings page
  // The widths from which more panels of the settings page go together, and the height below which it gets tighter
  const WIDE_PX = 1100;
  const MEDIUM_PX = 760;
  const SHORT_PX = 700;
  const TINY_PX = 480;                         // a phone held sideways
  const MODE_NAMES = ['Original', 'Optimized', 'Fast', 'Fastest'];
  const DEFAULT_MODE = 1;
  const clamp = (value, min = 0, max = 1) => Math.max(min, Math.min(max, value));
  const setText = (element, text) => { if (element.textContent !== text) element.textContent = text; };

  // The level a position gives, as lt_level of src/light-terrarium/lt-dsp.c computes it (the curve of the original)
  const text = (position) => {
    const offset = 1 / 18;
    const level = Math.exp((Math.log(20 + offset) - Math.log(offset)) * position + Math.log(offset)) - offset;
    if (position <= 0.001) return 'Off';
    const db = 20 * Math.log10(level);
    return `${db > 0.05 ? '+' : ''}${(Math.abs(db) < 0.05 ? 0 : db).toFixed(1)} dB`;
  };

  // The state of the plugin on the icon and on the settings page
  const draw = (event) => {
    const { el, values, held, mode } = event.data;
    el.knobs.forEach((knob) => {
      const value = values[knob.getAttribute('data-symbol')];
      knob.style.setProperty('--turn', value.toFixed(4));
      knob.setAttribute('aria-valuemin', 0);
      knob.setAttribute('aria-valuemax', 1);
      knob.setAttribute('aria-valuenow', value);
      knob.setAttribute('aria-valuetext', text(value));
      setText(knob.parentNode.querySelector('output'), text(value));
    });
    el.sliders.forEach((slider) => {
      const symbol = slider.getAttribute('data-symbol');
      const value = values[symbol];
      // what a finger is dragging is where the finger put it
      if (held !== symbol) slider.value = String(Math.round(value * SLIDER_STEPS));
      slider.style.setProperty('--ltpos-fill', `${(value * 100).toFixed(1)}%`);
      slider.setAttribute('aria-valuetext', text(value));
    });
    el.readouts.forEach((output) => setText(output, text(values[output.getAttribute('data-symbol')])));
    // the mode: one button of each group is lit
    el.choices.forEach((choice) => {
      const on = Number(choice.getAttribute('data-mode')) === mode;
      choice.classList.toggle('on', on);
      choice.setAttribute('aria-checked', on ? 'true' : 'false');
      choice.setAttribute('tabindex', on ? '0' : '-1');
    });
    if (el.modeNow) setText(el.modeNow, MODE_NAMES[mode]);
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

  const setMode = (event, mode) => {
    event.data.mode = mode;
    draw(event);
    funcs.set_port_value('mode', mode);
  };

  const assignChoice = (event, choice) => {
    // MOD UI drags the pedal and pans the pedalboard with these: a button keeps them to itself
    ['mousedown', 'touchstart'].forEach((type) => choice.addEventListener(type, (e) => e.stopPropagation()));
    choice.addEventListener('click', () => setMode(event, Number(choice.getAttribute('data-mode'))));
    choice.addEventListener('keydown', (e) => {
      const steps = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
      if (!(e.key in steps)) return;
      e.preventDefault();
      e.stopPropagation();
      const count = MODE_NAMES.length;
      const next = (event.data.mode + steps[e.key] + count) % count;
      setMode(event, next);
      choice.parentNode.querySelector(`[data-mode="${next}"]`).focus({ preventScroll: true });
    });
  };

  // ---------------------------------------------------------------------------
  // The settings page: panels spread over as many pages as the screen needs (docs/custom-settings-pages.md)

  const findPage = (root) => {
    const panel = (name) => root.querySelector(`[data-panel="${name}"]`);
    return {
      root,
      pager: root.querySelector('.ltpos-pager'),
      stock: root.querySelector('.ltpos-stock'),
      panels: ['voices', 'mode', 'presets'].map(panel),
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
      const page = box('ltpos-page', nodes);
      view.pager.append(page);
      return page;
    });
  };

  const fits = (page) => [page, ...page.querySelectorAll('.ltpos-panel, .ltpos-column, .ltpos-row')]
    .every((el) => el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1);

  // What goes on which page, from the layout that keeps the most together to one panel a page
  const arrangements = (view, width) => {
    const [voices, mode, presets] = view.panels;
    const row = (...nodes) => box('ltpos-row', nodes);
    return [
      ...(width >= WIDE_PX ? [() => [[row(voices, mode, presets)]]] : []),
      ...(width >= MEDIUM_PX ? [() => [[row(voices, mode)], [presets]]] : []),
      () => [[voices], [mode], [presets]],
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
    const dots = root.querySelector('.ltpos-dots');
    view.page = clamp(Math.round(pager.scrollLeft / (pager.clientWidth || 1)), 0, Math.max(0, count - 1));
    if (dots.children.length !== count) {
      dots.textContent = '';
      for (let i = 0; i < count; i++) {
        const dot = box('ltpos-dot', []);
        dot.setAttribute('data-page', i);
        dots.append(dot);
      }
    }
    Array.from(dots.children).forEach((dot, i) => dot.classList.toggle('is-current', i === view.page));
    root.querySelector('.ltpos-prev').disabled = view.page <= 0;
    root.querySelector('.ltpos-next').disabled = view.page >= count - 1;
    root.querySelector('.ltpos-page-status').textContent = `Page ${view.page + 1} of ${count}`;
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
    root.toggleAttribute('data-tiny', height < TINY_PX);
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
    root.querySelector('.ltpos-prev').addEventListener('click', () => step(-1));
    root.querySelector('.ltpos-next').addEventListener('click', () => step(1));
    root.querySelector('.ltpos-dots').addEventListener('click', (e) => {
      const dot = e.target.closest('.ltpos-dot');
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

  const cacheElements = (event) => {
    const icon = event.icon.find('.ltpo')[0];
    // the settings window may hold the page as its only element, or inside it
    const settings = event.settings && event.settings[0];
    const page = settings && (settings.matches('.ltpos') ? settings : settings.querySelector('.ltpos'));
    const roots = [icon, page].filter(Boolean);
    const all = (selector) => roots.reduce((found, root) => found.concat(Array.from(root.querySelectorAll(selector))), []);

    event.data.el = {
      knobs: all('.ltpo-knob'),
      sliders: all('.ltpos-slider'),
      readouts: all('output[data-symbol]'),
      choices: all('.ltpo-choice'),
      modeNow: page && page.querySelector('.ltpos-mode-now'),
      page: page && findPage(page),
    };
  };

  const assignSlider = (event, slider) => {
    const symbol = slider.getAttribute('data-symbol');
    const value = () => Number(slider.value) / SLIDER_STEPS;
    slider.addEventListener('input', () => {
      event.data.held = symbol;
      set(event, symbol, value(), true);
    });
    // let go: the last value goes at once, and the host has the last word again
    slider.addEventListener('change', () => {
      event.data.held = null;
      set(event, symbol, value());
    });
  };

  const handlePort = (event, symbol, value) => {
    if (symbol === 'mode') {
      event.data.mode = clamp(Math.round(Number(value)), 0, MODE_NAMES.length - 1);
      return true;
    }
    // what a finger is holding has the last word until it lets go
    if (!(symbol in event.data.values) || event.data.held === symbol) return false;
    event.data.values[symbol] = clamp(Number(value));
    return true;
  };

  if (event.type === 'start') {
    Object.assign(event.data, { values: Object.assign({}, DEFAULTS), held: null, lastSent: {}, timers: {}, mode: DEFAULT_MODE });
    cacheElements(event);
    event.data.el.knobs.forEach((knob) => assignKnob(event, knob));
    event.data.el.sliders.forEach((slider) => assignSlider(event, slider));
    event.data.el.choices.forEach((choice) => assignChoice(event, choice));
    if (event.data.el.page) assignPage(event);
    for (const port of event.ports) handlePort(event, port.symbol, port.value);
    draw(event);
  } else if (event.data.values && event.type === 'change') {
    if (handlePort(event, event.symbol, event.value)) draw(event);
  }
}
