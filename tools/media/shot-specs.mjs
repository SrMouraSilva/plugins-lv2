// Copyright 2021-2026 Paulo Mateus
//
// SPDX-License-Identifier: Apache-2.0

// The pictures of the steps of the manuals: one object per picture, in plugins/resources/<plugin>.lv2/docs/images/<file>.
//
//   view       'shot' (the icon alone, on the dark of a pedalboard) or 'settings' (the settings page)
//   viewport   the browser window; a settings page is laid out for it (860 px wide: a tablet, with several pages)
//   setup      page expressions that put the plugin in the state the step is about (send({type: 'change', ...}), hostSelects(2))
//   highlight  selectors that get a ring (every match)
//   finger     the selector the finger points at (its lower-right part, so the element stays visible)
//   fingerAt   [x, y] as a fraction of that element, when the default would cover what matters (a text field)
//   crop       what the picture shows: a selector, or { closest: 'section', of: selector }
//   scrollTo   (settings) a selector: the page that holds it is brought into view first
//   query      more of the preview's query: jacks=1 keeps the jacks (the picture then includes them), device=390x844 is a phone
//   transparent  nothing behind the plugin (the dark of a pedalboard is the default); margin  pixels around the crop
//   scale      device pixel ratio (1.5 by default); wait  ms after setup before the picture (a toast stays about 2 s)
//   out        a path in the bundle instead of docs/images (modgui/screenshot.png), format 'png', width in pixels of the picture
//   pins       [[selector, fx, fy], ...]: prints the numbered pins of an annotated picture (html-manuals.md), at that fraction of each
//              element (its upper-right corner by default), as percentages of the picture: a starting point, to move by hand where a pin hides what it points at
//   crop 'window' is the whole window (a settings page as the user sees it)
//
// Run: node tools/media/shots.mjs all | <plugin>

const settings = (file, of, extra = {}) => ({
  file, view: 'settings', viewport: { width: 860, height: 540 }, scrollTo: of, highlight: [of], finger: of,
  crop: { closest: 'section', of }, ...extra,
});
const icon = (file, crop, extra = {}) => ({ file, view: 'shot', viewport: { width: 900, height: 640 }, crop, ...extra });
const tile = (symbol) => `[mod-port-symbol="${symbol}"]`;

// (The index of `preset=` in the query is the order of the preview's list, which is alphabetical.)
// The pictures of the cover and of the overviews: the plugin alone, nothing behind it, as it is (a settings page: the whole
// window, at the size of a laptop or of a phone). The states are the ones a reader finds when they open the plugin
const alone = (file, crop, extra = {}) => icon(file, crop, { transparent: true, margin: 2, scale: 1, ...extra });
// What MOD UI reads (they stay PNG): modgui/screenshot.png (500 px wide) and modgui/thumbnail.png (150 px), the plugin with
// its connectors (the sockets on both sides, as the other pedals' pictures have them) and nothing behind it: no plugs.
// The margin keeps the 2 px ring that the body casts (box-shadow) and the shadow of the sockets, which a tight crop cuts
const store = (crop, query, setup) => ['screenshot', 'thumbnail'].map((name) => icon(`${name}.png`, crop, {
  out: `modgui/${name}.png`, format: 'png', width: name === 'screenshot' ? 500 : 150, transparent: true, margin: 4, query: `${query}&plugs=0`, setup,
}));
const window_ = (file, width, height, extra = {}) => ({ file, view: 'settings', viewport: { width, height }, crop: 'window', scale: 1, ...extra });
// A phone: MOD UI has no viewport tag, so the page is laid out 1024 px wide and shrunk to the screen (see frame.html):
// the window is 1024 wide, and the picture is taken at 1.5 times the size of the phone's screen
const phone = (file, height, extra = {}) => window_(file, 1024, Math.round(height * 1024 / 390), { query: `device=390x${height}`, scale: 1.5 * 390 / 1024, ...extra });

// The display shows the control that moved last: the footswitch on the pedal, the knob in the settings page
const gossiper = (symbol, value) => `send({ type: 'change', symbol: '${symbol}', value: ${value} })`;
// Kill Switch: on, and the custom pattern on (Pattern = Custom), with its three levels in use
const KS_ON = `send({ type: 'change', symbol: 'kill', value: 1 })`;
const KS_CUSTOM = `send({ type: 'change', symbol: 'pattern', value: 19 })`;
const GOSSIPER_PEDAL = [gossiper('Potentiometer_1', 0.2), gossiper('Potentiometer_3', 0.63), gossiper('Footswitch_2', 1)];
const GOSSIPER_SETTINGS = [gossiper('Potentiometer_1', 0.2), gossiper('Footswitch_2', 1), gossiper('Potentiometer_3', 0.63)];

// Where the numbers of the tables of the manuals point (section "The plugin on the pedalboard"): the upper-right corner of each part
const GOSSIPER_PINS = [['.gp-display'], ['.gp-fs[data-n="1"]'], ['.gp-fs[data-n="1"] .gp-label', 1, .5], ['.gp-pot[data-n="1"]'], ['.gp-open'], ['.gp-jacks']];
const HEPT7_PINS = [['.h7-info', 1.05, 0], ['.h7-outs', 1.02, 0], ['.h7-pad.p7'], ['.h7-open'], ['.h7-jacks'], ['.mod-output:last-child', .45, .12]];
const KILL_PINS = [['.ks-mono'], ['.ks-open'], ['.ks-pattern-name', 1, 0], ['.ks-lane[data-side="r"]', 1, 1], ['.ks-mode[data-mode="0"]'], ['.ks-tempo'], ['.ks-speed'], ['.ks-depth'], ['.ks-edge'], ['.ks-foot', .9, .1], ['.mod-input', .9, 1.4], ['.mod-output', .35, 1.4]];

// Range Octaver: a low note playing, so the map and the read-out show it
const RO_PLAYING = `send({ type: 'change', symbol: 'lowest_note', value: 43 })`;
const ro = (symbol, value) => `send({ type: 'change', symbol: '${symbol}', value: ${value} })`;
const RO_PINS = [['.ro-playing', 1, 0], ['.ro-end[data-end="range_low"]', 0, 0], ['.ro-end[data-end="range_high"]', 1, 0], ['.ro-map', 1, 1],
  ['.ro-knob[data-symbol="direct_level"]', 1, .72], ['.ro-knob[data-symbol="down2_level"]', 1, .72], ['.ro-knob[data-symbol="tone"]', 1, .72], ['.ro-chip[data-symbol="lowest_only"]'],
  ['.ro-chip[data-symbol="mode"]'], ['.ro-chip[data-symbol="split"]'], ['.ro-foot', .9, .1], ['.mod-input', .9, 1.4], ['.mod-output', .62, .5], ['.mod-output:last-child', .62, .5], ['.ro-views', 1, 0]];

// Range Octaver MIDI: two notes of the range being heard
const ROM_PLAYING = [`send({ type: 'change', symbol: 'range_low', value: 40 })`, `send({ type: 'change', symbol: 'range_high', value: 52 })`,
  `send({ type: 'change', symbol: 'note_1', value: 40 })`, `send({ type: 'change', symbol: 'note_2', value: 47 })`];
const ROM_PINS = [['.rom-playing', 1, 0], ['.rom-end[data-end="range_low"]', 0, 0], ['.rom-end[data-end="range_high"]', 1, 0], ['.rom-map', 1, 1],
  ['.rom-knob[data-symbol="direct_level"]', 1, .72], ['.rom-knob[data-symbol="range_level"]', 1, .72], ['.rom-knob[data-symbol="harmonics"]', 1, .72],
  ['.rom-knob[data-symbol="down1_level"]', 1, .72], ['.rom-knob[data-symbol="tone"]', 1, .72], ['.rom-chip[data-symbol="take"]'],
  ['.rom-chip[data-symbol="detection"]'], ['.rom-chip[data-symbol="split"]'], ['.rom-sends', 1, 0], ['.rom-transpose', 1, 0], ['.rom-foot', .9, .1],
  ['.mod-input', .9, 1.4], ['.mod-output', .62, .5], ['.mod-output:nth-child(2)', .62, .5], ['.mod-output:nth-child(3)', .62, .5],
  ['.mod-output:last-child', .62, .5], ['.rom-views', 1, 0], ['.rom-chip[data-symbol="heavy"]'],
  ['.rom-chip[data-symbol="mode"]'], ['.rom-chip[data-symbol="direct_sound"]'], ['.rom-delay[data-delay="midi"]', 0, .5]];

export const shots = {
  'range-octaver-midi': [
    ...store('.range-octaver-midi', 'jacks=1', ROM_PLAYING),
    // The cover of the manual (2x)
    alone('panel.webp', '.range-octaver-midi', { margin: 0, scale: 2, query: 'jacks=1', setup: ROM_PLAYING, pins: ROM_PINS }),
    // Quick start: the two ends of the range
    icon('step-range.webp', '.range-octaver-midi', {
      setup: ROM_PLAYING, highlight: ['.rom-ends', '.rom-map'], finger: '.rom-end[data-end="range_high"] .rom-step[data-step="1"]',
    }),
    // The settings page, on a laptop and on a phone
    window_('settings.webp', 1440, 800, { setup: ROM_PLAYING }),
    phone('settings-phone.webp', 760, { setup: ROM_PLAYING }),
    // The separated notes on their own output
    icon('step-range-out.webp', '.range-octaver-midi', {
      query: 'jacks=1', setup: ROM_PLAYING, highlight: ['.rom-group-sound'], finger: '.rom-knob[data-symbol="range_level"]',
    }),
    // Note detection
    icon('step-detect.webp', '.range-octaver-midi', {
      setup: ROM_PLAYING, highlight: ['.rom-chip[data-symbol="detection"]'], finger: '.rom-chip[data-symbol="detection"]',
    }),
    // One note at a time, and the direct sound that covers for the synth
    icon('step-single.webp', '.range-octaver-midi', {
      setup: [...ROM_PLAYING, `send({ type: 'change', symbol: 'mode', value: 1 })`], highlight: ['.rom-chip[data-symbol="mode"]'],
      finger: '.rom-chip[data-symbol="mode"]',
    }),
    icon('step-quick.webp', '.range-octaver-midi', {
      setup: [...ROM_PLAYING, `send({ type: 'change', symbol: 'mode', value: 2 })`], highlight: ['.rom-chip[data-symbol="mode"]'],
      finger: '.rom-chip[data-symbol="mode"]', fingerAt: [.88, .5],
    }),
    icon('step-fade.webp', '.range-octaver-midi', {
      setup: [...ROM_PLAYING, `send({ type: 'change', symbol: 'direct_sound', value: 2 })`], highlight: ['.rom-chip[data-symbol="direct_sound"]'],
      finger: '.rom-chip[data-symbol="direct_sound"]',
    }),
    // Out without the range
    icon('step-no-range.webp', '.range-octaver-midi', {
      query: 'jacks=1', setup: [...ROM_PLAYING, `send({ type: 'change', symbol: 'direct_sound', value: 1 })`], highlight: ['.rom-chip[data-symbol="direct_sound"]'],
      finger: '.rom-chip[data-symbol="direct_sound"]',
    }),
    // Normal and Heavy
    icon('step-heavy.webp', '.range-octaver-midi', {
      setup: [...ROM_PLAYING, `send({ type: 'change', symbol: 'heavy', value: 1 })`], highlight: ['.rom-chip[data-symbol="heavy"]'],
      finger: '.rom-chip[data-symbol="heavy"]',
    }),
    // MIDI
    icon('step-midi.webp', '.range-octaver-midi', {
      setup: [...ROM_PLAYING, `send({ type: 'change', symbol: 'midi_transpose', value: -12 })`], highlight: ['.rom-midi'],
      finger: '.rom-shift[data-step="-1"]',
    }),
  ],

  'light-terrarium-poly-octave': [
    ...store('.ltpo', 'jacks=1'),
    alone('panel.webp', '.ltpo', { margin: 0, scale: 2, query: 'jacks=1' }),
    icon('step-voices.webp', '.ltpo', {
      setup: [`send({ type: 'change', symbol: 'down2', value: 0.4 })`], highlight: ['.ltpo-knobs'],
      finger: '.ltpo-control:nth-child(2) .ltpo-knob',
    }),
    icon('step-mode.webp', '.ltpo', {
      setup: [`send({ type: 'change', symbol: 'mode', value: 2 })`], highlight: ['.ltpo-mode'],
      finger: '.ltpo-choice[data-mode="2"]',
    }),
    // The settings page, on a laptop and on a phone
    window_('settings.webp', 1440, 800, { setup: [`send({ type: 'change', symbol: 'down2', value: 0.4 })`] }),
    phone('settings-phone.webp', 760, { setup: [`send({ type: 'change', symbol: 'down2', value: 0.4 })`] }),
  ],

  'range-octaver': [
    ...store('.range-octaver', 'jacks=1', [RO_PLAYING]),
    // The cover of the manual (2x)
    alone('panel.webp', '.range-octaver', { margin: 0, scale: 2, query: 'jacks=1', setup: [RO_PLAYING], pins: RO_PINS }),
    // The settings page, on a laptop and on a phone
    window_('settings.webp', 1440, 800, { setup: [RO_PLAYING] }),
    phone('settings-phone.webp', 760, { setup: [RO_PLAYING] }),
    // Quick start: the two ends of the range
    icon('step-range.webp', '.range-octaver', {
      setup: [RO_PLAYING, ro('range_low', 40), ro('range_high', 47)], highlight: ['.ro-ends', '.ro-map'],
      finger: '.ro-end[data-end="range_high"] .ro-step[data-step="1"]',
    }),
    // The neck view
    icon('step-neck.webp', '.range-octaver', {
      setup: [RO_PLAYING, ro('map_view', 1), ro('range_low', 40), ro('range_high', 55)], highlight: ['.ro-views', '.ro-map'],
      finger: '.ro-position[data-string="4"][data-fret="5"]',
    }),
    // The levels of the voices
    icon('step-levels.webp', '.range-octaver', {
      setup: [ro('direct_level', -3), ro('down1_level', 0), ro('down2_level', -9)], highlight: ['.ro-knobs'],
      finger: '.ro-knob[data-symbol="down1_level"]',
    }),
    // Lowest note only
    icon('step-lowest.webp', '.range-octaver', {
      setup: [RO_PLAYING, ro('lowest_only', 1), ro('range_high', 55)], highlight: ['.ro-chip[data-symbol="lowest_only"]'],
      finger: '.ro-chip[data-symbol="lowest_only"]',
    }),
    // The octaves on their own output
    icon('step-split.webp', '.range-octaver', {
      query: 'jacks=1', setup: [ro('split', 1)], highlight: ['.ro-chip[data-symbol="split"]'], finger: '.ro-chip[data-symbol="split"]',
    }),
  ],

  'tetr4-switch': [
    ...store('.tetr4-switch', 'jacks=1'),
    // The cover of the manual (2x) and the overview of the settings page, on a laptop and on a phone
    alone('panel.webp', '.tetr4-switch', { margin: 0, scale: 2 }),
    window_('settings.webp', 1440, 800, { query: 'addressed=Preset_selector_1' }),
    phone('settings-phone.webp', 740),
    // Quick start, step 4: Config 1 all down, Config 2 with switches 1 and 2 up
    icon('step-dip-switches.webp', '.tetr4-switch', {
      setup: [`send({type:'change',symbol:'Preset_1_output_1',value:0})`, `send({type:'change',symbol:'Preset_2_output_1',value:1})`],
      highlight: ['.t4-unit.p1 .t4-bank', '.t4-unit.p2 .t4-bank'], finger: '.t4-dip[data-preset="2"][data-output="1"]',
    }),
    // Step 5: the footswitches of the panel
    icon('step-footswitches.webp', '.tetr4-switch', {
      setup: [`send({type:'change',symbol:'Preset_1_output_1',value:0})`, `send({type:'change',symbol:'Preset_2_output_1',value:1})`, 'hostSelects(2)'],
      highlight: ['.t4-foot[data-preset="1"]', '.t4-foot[data-preset="2"]'], finger: '.t4-foot[data-preset="2"]',
    }),
    // The MIDI out panel: the channel is the first thing to set
    {
      file: 'step-midi.webp', view: 'settings', viewport: { width: 860, height: 540 }, scrollTo: '.t4s-midi-panel', crop: '.t4s-midi-panel',
      highlight: ['.t4s-midi-group[data-group="sending"] .t4s-field'], finger: '.t4s-num[data-symbol="MIDI_channel"] [data-dir="1"]',
    },
    // Step 6 and Option A: assign the presets to device footswitches
    settings('step-assign-preset-buttons.webp', tile('Preset_selector_1'), { highlight: [tile('Preset_selector_1'), tile('Preset_selector_2')] }),
    // Option B: one footswitch that cycles through the presets
    settings('step-assign-current-preset.webp', tile('Preset_combobox')),
    // Option C: the pop-up
    settings('step-assign-notify.webp', tile('Assign_to_notify_1')),
  ],

  'hept7-switch': [
    ...store('.hept7', 'jacks=1'),
    // "Seven-scene guitar rig" with preset 3 on: the display, the buttons and the jacks as the user sees them
    alone('hept7-pedalboard.webp', '.hept7', { query: 'jacks=1&preset=2', setup: ['hostSelects(3)'], wait: 2800 }),
    // The same, sharper, for the annotated picture of section 2
    alone('panel.webp', '.hept7', { query: 'jacks=1&preset=2', setup: ['hostSelects(3)'], wait: 2800, margin: 0, scale: 2, pins: HEPT7_PINS }),
    // ... and the display a moment after the change: it announces the preset (the toast stays for about two seconds)
    alone('hept7-announce.webp', '.hept7', { query: 'jacks=1&preset=2', setup: ['hostSelects(3)'], wait: 300 }),
    window_('hept7-settings.webp', 1366, 800, { query: 'preset=1' }),
    phone('hept7-settings-phone.webp', 844, { query: 'device=390x844&preset=1' }),
    settings('step-assign-preset-buttons.webp', tile('Preset_selector_1'), { highlight: [tile('Preset_selector_1'), tile('Preset_selector_2')] }),
    // The MIDI out panel: the channel is the first thing to set
    {
      file: 'step-midi.webp', view: 'settings', viewport: { width: 860, height: 540 }, scrollTo: '.h7s-midi-panel', crop: '.h7s-midi-panel',
      highlight: ['.h7s-midi-group[data-group="sending"] .h7s-field'], finger: '.h7s-num[data-symbol="MIDI_channel"] [data-dir="1"]',
    },
    // Section 3: leave the presets you do not use out of the cycle of Current preset
    {
      file: 'step-cycle.webp', view: 'settings', viewport: { width: 1200, height: 760 },
      setup: [3, 4, 6, 7].map((n) => `send({type:'change',symbol:'Preset_${n}_in_cycle',value:0})`),
      highlight: ['.h7s-cell-cycle[data-preset="3"]', '.h7s-cell-cycle[data-preset="4"]', '.h7s-cell-cycle[data-preset="6"]', '.h7s-cell-cycle[data-preset="7"]'],
      finger: '.h7s-cell-cycle[data-preset="4"]', crop: { closest: '.h7s-panel', of: '.h7s-cell-cycle[data-preset="4"]' },
    },
    // Section 3: the buttons that go through the presets, one footswitch each
    settings('step-assign-navigation.webp', tile('Next_preset'), {
      highlight: [tile('Previous_preset'), tile('Next_preset')], crop: { closest: 'section', of: tile('Next_preset') },
    }),
    // Section 4: the pop-up
    settings('step-assign-notify.webp', tile('Assign_to_notify_1')),
  ],

  'kill-switch': [
    ...store('.kill-switch', 'jacks=1', [KS_ON]),
    // The cover of the manual (2x)
    alone('panel.webp', '.kill-switch', { margin: 0, scale: 2, query: 'jacks=1', setup: [KS_ON], pins: KILL_PINS }),
    // Quick start, step 4: the arrows and the two rows
    icon('step-pattern.webp', '.kill-switch', {
      setup: [KS_ON, 'send({type:"change",symbol:"pattern",value:17})', 'send({type:"change",symbol:"bpm",value:90})'],
      highlight: ['.ks-prev', '.ks-next', '.ks-lane'], finger: '.ks-next',
    }),
    // Step 6: the Endings tab, and the ending drawn along its time
    icon('step-endings.webp', '.kill-switch', {
      setup: [KS_ON, 'send({type:"change",symbol:"mode",value:1})', 'send({type:"change",symbol:"ending",value:0})'],
      highlight: ['.ks-mode[data-mode="1"]', '.ks-lane'], finger: '.ks-mode[data-mode="1"]',
    }),
    // The helicopter, along its time (section 4)
    icon('ending-helicopter.webp', '.ks-display', {
      setup: [KS_ON, 'send({type:"change",symbol:"mode",value:1})', 'send({type:"change",symbol:"ending",value:1})'], margin: 6,
    }),
    // Step 5: Depth and Edge
    icon('step-feel.webp', '.kill-switch', {
      setup: [KS_ON, 'send({type:"change",symbol:"depth",value:60})', 'send({type:"change",symbol:"edge",value:6})'],
      highlight: ['.ks-depth', '.ks-edge'], finger: '.ks-edge-input', fingerAt: [0.8, 0.5],
    }),
    // Step 7: Kill on a footswitch of the device (the button beside it in the top bar of the settings page)
    {
      file: 'step-assign-kill.webp', view: 'settings', viewport: { width: 860, height: 540 }, setup: [KS_ON],
      highlight: [tile('kill')], finger: tile('kill'), crop: '.kss-onoff', margin: 10,
    },
    // The settings page: the choice, the LEDs and the tempo and feel
    window_('settings.webp', 1366, 800, { setup: [KS_ON, KS_CUSTOM] }),
    phone('settings-phone.webp', 844, { setup: [KS_ON, KS_CUSTOM] }),
    // The LEDs of a built-in pattern: a tap on a step asks whether to make a Custom pattern from it (section 5)
    {
      file: 'step-make-custom.webp', view: 'settings', viewport: { width: 860, height: 540 },
      setup: [KS_ON, 'send({type:"change",symbol:"pattern",value:17})', `document.querySelector('.kss-cell[data-side="r"][data-step="1"]').click()`],
      scrollTo: '.kss-led-steps', crop: 'window',
    },
    // The custom pattern: tapping a step goes to its next level
    settings('step-custom-pattern.webp', '.kss-led-steps', {
      setup: [KS_ON, KS_CUSTOM], highlight: ['.kss-led-cells[data-side="l"] .kss-cell:nth-child(3)', '.kss-led-cells[data-side="r"] .kss-cell:nth-child(3)'],
      finger: '.kss-led-cells[data-side="r"] .kss-cell:nth-child(3)', crop: '.kss-led-block', margin: 16, viewport: { width: 860, height: 700 },
    }),
  ],

  'gossiper': [
    ...store('.gossiper', 'jacks=1'),
    // Footswitch 2 is on, Pot 1 at 20% and Pot 3 at 63%: the display says which control moved last
    alone('gossiper-overview.webp', '.gossiper', {
      query: 'jacks=1', setup: GOSSIPER_PEDAL, wait: 1200, margin: 0, scale: 2, pins: GOSSIPER_PINS,
    }),
    window_('plugin-settings.webp', 1366, 800, { setup: GOSSIPER_SETTINGS, wait: 1200 }),
    settings('settings-step1-assign-footswitch.webp', tile('Footswitch_1')),
    settings('settings-step2-assign-to-notify.webp', tile('Assign_to_notify_1')),
    // Renaming a footswitch, on the pedal
    icon('step-rename.webp', '.gossiper', {
      setup: [`(() => { const el = document.querySelector('.gp-label[data-n="2"]'); el.focus(); el.value = 'Lead'; $(el).trigger('input'); })()`],
      highlight: ['.gp-label[data-n="2"]'], finger: '.gp-label[data-n="2"]', fingerAt: [0.93, 0.8],
      query: 'jacks=1',
    }),
    // The range of a potentiometer
    settings('step-min-max.webp', '#gps-min-1', { highlight: ['#gps-min-1', '#gps-max-1'] }),
  ],
};
