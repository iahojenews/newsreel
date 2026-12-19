// Captures one official page for an evidence shot (newsreel/evidence.py), with the headless Chrome the renderer
// already uses (HyperFrames' own `browser path`) and the puppeteer-core that HyperFrames installs: no second browser.
//
// Input: one JSON object on stdin {engine, browser, url, quote, selectors, out, blur, width, height, ua, timeout}.
// Output: one JSON object on stdout: {ok, reason?, final_url, status, title, wh, words, box, blur, text}.
//
// The page is data: its scripts are switched off (setJavaScriptEnabled(false)), only the document, its styles,
// images and fonts load, no link is followed and nothing is typed. The measuring code below runs in the browser's
// isolated world, not as the page's own script.
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { existsSync } from 'node:fs';

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const job = JSON.parse(Buffer.concat(chunks).toString('utf8'));
const say = (o) => { process.stdout.write(JSON.stringify(o)); };

const require = createRequire(join(job.engine, 'package.json'));
const puppeteer = (await import(pathToFileURL(require.resolve('puppeteer-core')).href)).default;
const args = ['--disable-extensions', '--mute-audio', '--hide-scrollbars'];
// inside a container (Docker, Podman, a devcontainer) Chrome has no user namespaces for its sandbox and will not start;
// as root it refuses the sandbox anyway
const inContainer = existsSync('/.dockerenv') || existsSync('/run/.containerenv');
if ((process.getuid && process.getuid() === 0) || inContainer) args.push('--no-sandbox');
const browser = await puppeteer.launch({ executablePath: job.browser, headless: true, args });
try {
  const page = await browser.newPage();
  await page.setJavaScriptEnabled(false);
  if (job.ua) await page.setUserAgent(job.ua);
  await page.setViewport({ width: job.width || 1280, height: job.height || 900, deviceScaleFactor: 1 });
  await page.setRequestInterception(true);
  const keep = new Set(['document', 'stylesheet', 'image', 'font']);
  const local = (u) => { try { const h = new URL(u).hostname; return /^(localhost|127\.|10\.|192\.168\.|169\.254\.|0\.|\[?::1\]?$|172\.(1[6-9]|2\d|3[01])\.)/.test(h); } catch { return true; } };
  const scheme = job.url.startsWith('file:') ? /^(file|data):/ : /^(https?|data):/;  // a web page never reads this computer's files
  page.on('request', (r) => {
    const sub = r.resourceType() === 'document' && r.frame() !== page.mainFrame();
    if (!keep.has(r.resourceType()) || sub || !scheme.test(r.url()) || (r.url().startsWith('http') && local(r.url()))) r.abort('blockedbyclient');
    else r.continue();
  });
  let resp;
  try {
    resp = await page.goto(job.url, { waitUntil: 'networkidle2', timeout: job.timeout || 30000 });
  } catch (e) {
    say({ ok: false, reason: `the page did not load (${String(e.message || e).split('\n')[0]})` });
    process.exit(0);
  }
  const status = resp ? resp.status() : 0;
  if (status >= 400) { say({ ok: false, reason: `the page answered HTTP ${status}`, status }); process.exit(0); }
  const found = await page.evaluate((quote, selectors, blurList) => {
    const fold = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[\u2018\u2019\u201B]/g, "'")
      .replace(/[\u201C\u201D\u201E]/g, '"').replace(/[\u2010-\u2015]/g, '-').replace(/\u00A0/g, ' ').toLowerCase();
    // fixed and sticky layers (cookie banners, headers) would cover the passage: they leave the capture
    for (const el of document.querySelectorAll('body *')) {
      const p = getComputedStyle(el).position;
      if (p === 'fixed' || p === 'sticky') el.style.setProperty('display', 'none', 'important');
    }
    const visible = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
    const login = [...document.querySelectorAll('input[type=password]')].some(visible);
    let paywall = [...document.querySelectorAll('[class*=paywall i],[id*=paywall i],[class*=subscriber-only i],[class*=metered i]')].some(visible);
    for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
      if (/"isAccessibleForFree"\s*:\s*(false|"false")/i.test(s.textContent || '')) paywall = true;
    }
    // the visible text, one character at a time mapped back to its node, whitespace collapsed
    // (no filter callback: with the page's scripts off, a callback into the page's world cannot run)
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const shown = (n) => n.parentElement && !/^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(n.parentElement.tagName) && visible(n.parentElement);
    let flat = ''; const map = []; let space = true;
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (!shown(n)) continue;
      const t = n.nodeValue;
      for (let i = 0; i < t.length; i++) {
        const c = /\s/.test(t[i]) ? ' ' : t[i];
        if (c === ' ' && space) continue;
        space = c === ' ';
        const f = fold(c);
        for (const fc of f) { flat += fc; map.push([n, i]); }
      }
      if (!space) { flat += ' '; map.push([n, t.length]); space = true; }
    }
    const sx = window.scrollX, sy = window.scrollY;
    const rectsOf = (a, b) => {  // the boxes of flat[a..b) in page coordinates
      const r = document.createRange(); r.setStart(map[a][0], map[a][1]);
      const [en, eo] = map[b - 1]; r.setEnd(en, Math.min(eo + 1, en.nodeValue.length));
      return [...r.getClientRects()].filter((x) => x.width > 1 && x.height > 1).map((x) => [x.left + sx, x.top + sy, x.width, x.height]);
    };
    const out = { login, paywall, title: document.title, words: [], text: '', blur: [], doc: [document.documentElement.scrollWidth, document.documentElement.scrollHeight] };
    if (quote) {
      const q = fold(quote).replace(/\s+/g, ' ').trim();
      const at = flat.indexOf(q);
      if (at >= 0) {
        out.text = quote;
        const re = /\S+/g; let m;
        while ((m = re.exec(q))) out.words.push(rectsOf(at + m.index, at + m.index + m[0].length));
      }
    } else {
      for (const sel of selectors || []) {
        const el = [...document.querySelectorAll(sel)].find(visible);
        if (!el) continue;
        const r = el.getBoundingClientRect();
        out.words.push([[r.left + sx, r.top + sy, r.width, r.height]]);
        out.text = (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 200);
        break;
      }
    }
    // personal data never shows: e-mail addresses and the channel's blur list are found and blurred
    const marks = [];
    const mail = /[\w.+-]+@[\w-]+(\.[\w-]+)+/g; let m;
    while ((m = mail.exec(flat))) marks.push([m.index, m.index + m[0].length]);
    for (const b of blurList || []) {
      const f = fold(b).trim(); if (!f) continue;
      for (let i = flat.indexOf(f); i >= 0; i = flat.indexOf(f, i + 1)) marks.push([i, i + f.length]);
    }
    for (const [a, b] of marks) out.blur.push(...rectsOf(a, b));
    return out;
  }, job.quote || '', job.selectors || [], job.blur || []);
  if (found.login) { say({ ok: false, reason: 'the page asks for a login', status }); process.exit(0); }
  if (found.paywall) { say({ ok: false, reason: 'the page is behind a paywall', status }); process.exit(0); }
  const rects = found.words.flat();
  if (!rects.length) { say({ ok: false, reason: job.quote ? 'the quoted text is not on the page' : 'the element is not on the page', status, title: found.title }); process.exit(0); }
  // a passage, not the whole article: the clip is one viewport tall around the words
  const W = job.width || 1280, H = job.height || 900;
  const top = Math.min(...rects.map((r) => r[1])), bottom = Math.max(...rects.map((r) => r[1] + r[3]));
  let y = Math.max(0, Math.round((top + bottom) / 2 - H * 0.42));
  y = Math.max(0, Math.min(y, found.doc[1] - H));
  await page.screenshot({ path: job.out, type: 'png', clip: { x: 0, y, width: W, height: H }, captureBeyondViewport: true });
  const rel = (r) => [Math.round(r[0]), Math.round(r[1] - y), Math.round(r[2]), Math.round(r[3])];
  say({ ok: true, status, final_url: page.url(), title: found.title, wh: [W, H], text: found.text,
        words: found.words.map((w) => w.map(rel)), blur: found.blur.map(rel).filter((r) => r[1] + r[3] > 0 && r[1] < H) });
} finally {
  await browser.close();
}
