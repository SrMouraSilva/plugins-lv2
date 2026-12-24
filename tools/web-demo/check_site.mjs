// Copyright 2021-2026 Paulo Mateus
//
// SPDX-License-Identifier: Apache-2.0

// Opens the demos of a built site in headless Chrome (tools/media/cdp.mjs), presses Play and checks that they sound, and so does "Listen" on the
// cards; and that no page is wider than the screen, on a phone and on a computer:
//
//   node tools/web-demo/check_site.mjs _site [plugin ...] [--shots folder]
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { launch, sleep } from '../media/cdp.mjs';

const args = process.argv.slice(2);
const at = args.indexOf('--shots');
const shots = at < 0 ? null : args.splice(at, 2)[1];
const site = path.resolve(args.shift() || '_site');
const plugins = args.length ? args : fs.readdirSync(path.join(site, 'plugins')).filter((name) => fs.existsSync(path.join(site, 'plugins', name, 'try.html')));

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.wasm': 'application/wasm', '.mp3': 'audio/mpeg', '.webp': 'image/webp' };
const server = http.createServer((request, response) => {
  const file = path.join(site, decodeURIComponent(new URL(request.url, 'http://x').pathname));
  if (!file.startsWith(site) || !fs.existsSync(file) || !fs.statSync(file).isFile()) { response.writeHead(404).end(); return; }
  response.writeHead(200, { 'Content-Type': TYPES[path.extname(file)] || 'application/octet-stream' }).end(fs.readFileSync(file));
});
await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const address = `http://127.0.0.1:${server.address().port}`;

// A tap of the plugin in the frame, and what has to follow from the real plugin
const TAPS = {
  'tetr4-switch': [`Live.onSet('Preset_selector_3', 1)`, `top.document.querySelector('.demo-rig li:nth-child(3)').classList.contains('is-on') && Live.values.Preset_selector_1 === 0`],
  'hept7-switch': [`Live.onSet('Preset_selector_5', 1)`, `top.document.querySelector('.demo-rig li:nth-child(5)').classList.contains('is-on') && Live.values.Active_preset === 4`],
  gossiper: [`document.querySelector('.ix-ctl-button[data-n="2"]').click()`, `top.document.querySelector('.demo-rig li:nth-child(2)').classList.contains('is-on')`],
  'range-octaver': ['0', 'Live.values.lowest_note > 0'],
  'range-octaver-midi': ['0', `/Note/.test(top.document.querySelector('.demo-midi').textContent)`],
};

let failed = 0;
const page = await launch({ width: 1280, height: 1000 });
try {
  const until = async (expression, seconds = 10) => {
    for (let i = 0; i < seconds * 10; i++) { if (await page.eval(expression)) { return true; } await sleep(100); }
    return false;
  };
  const inFrame = (code) => `document.querySelector('.demo-frame').contentWindow.eval(${JSON.stringify(code)})`;
  // A real click: the browser lets nothing else start the sound
  const click = async (selector) => {
    const spot = await page.eval(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); e.scrollIntoView({ block: 'center', behavior: 'instant' }); const r = e.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`);
    for (const type of ['mousePressed', 'mouseReleased']) { await page.send('Input.dispatchMouseEvent', { type, ...spot, button: 'left', clickCount: 1 }); }
  };
  for (const name of plugins) {
    const problems = [];
    await page.send('Page.navigate', { url: `${address}/plugins/${name}/try.html` });
    await sleep(300);
    if (!await until(`!!document.querySelector('#demo[data-ready]') || /could not/.test(document.querySelector('.demo-status')?.textContent)`)) { problems.push('it does not get ready'); }
    await click('.demo-play');
    if (!await until('demoLevel() > 0.02')) { problems.push('no sound'); }
    if (TAPS[name]) {
      await page.eval(inFrame(TAPS[name][0]));
      if (!await until(inFrame(TAPS[name][1]), 8)) { problems.push('the plugin does not answer'); }
    }
    if (problems.length) { failed++; problems.push(await page.eval(`document.querySelector('.demo-status')?.textContent`)); }
    console.log(`${problems.length ? 'FAIL' : 'ok  '} ${name} ${problems.join(', ')}`);
    if (shots) { fs.mkdirSync(shots, { recursive: true }); fs.writeFileSync(path.join(shots, `${name}.png`), await page.image()); }
  }

  if (!args.length) {
    await page.send('Page.navigate', { url: `${address}/index.html` });
    await sleep(500);
    for (const name of await page.eval(`[...document.querySelectorAll('.plugin-listen')].map((e) => e.dataset.plugin)`)) {
      const box = `.plugin-listen[data-plugin="${name}"]`, problems = [];
      await click(`${box} .listen`);
      if (!await until('listenLevel() > 0.01')) { problems.push('no sound'); }
      await click(`${box} .effect`);
      await sleep(200);
      if (!await until('listenLevel() > 0.01', 3)) { problems.push('no sound without the effect'); }
      await click(`${box} .listen`);
      if (!await until('listenLevel() < 0.0001', 3)) { problems.push('it does not stop'); }
      if (problems.length) { failed++; }
      console.log(`${problems.length ? 'FAIL' : 'ok  '} listen: ${name} ${problems.join(', ')}`);
    }
    const pages = fs.readdirSync(site, { recursive: true }).filter((file) => file.endsWith('.html') && !file.endsWith('frame.html')).sort();
    let wide = 0;
    for (const width of [390, 1280]) {
      await page.send('Emulation.setDeviceMetricsOverride', { width, height: 844, deviceScaleFactor: 1, mobile: false });
      for (const file of pages) {
        await page.send('Page.navigate', { url: `${address}/${file}` });
        await sleep(150);
        await until(`document.readyState !== 'loading' && location.pathname === '/${file}'`);
        const extra = await page.eval('document.documentElement.scrollWidth - innerWidth');
        if (extra > 0) { wide++; console.log(`FAIL ${file} is ${extra} px wider than a screen of ${width} px`); }
      }
    }
    failed += wide;
    if (!wide) { console.log(`ok   ${pages.length} pages fit a phone and a computer`); }
  }
} finally { await page.close(); server.close(); }
process.exit(failed ? 1 : 0);
