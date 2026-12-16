// Keeps each color picker and its text field in step (no inline scripts: the CSP allows only 'self').
document.addEventListener('input', (e) => {
  const t = e.target;
  if (t.type === 'color' && t.dataset.for) document.getElementById(t.dataset.for).value = t.value;
  if (t.type === 'text' && t.id && t.id.startsWith('c-')) {
    const p = document.querySelector(`input[type=color][data-for="${t.id}"]`);
    if (p && /^#[0-9a-fA-F]{6}$/.test(t.value)) p.value = t.value;
  }
});
// The language selector submits on change (no inline handlers: the CSP allows only 'self').
document.addEventListener('change', (e) => { if (e.target.matches('select[data-autosubmit]')) e.target.form.submit(); });

// Searchable select: any <select data-search="placeholder"> gets a type-to-filter box. The select stays
// in the form (hidden) and keeps the value, so nothing changes for the server or without JavaScript.
const fold = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
function combo(sel) {
  const wrap = document.createElement('div'); wrap.className = 'combo';
  sel.parentNode.insertBefore(wrap, sel); wrap.appendChild(sel);
  const box = document.createElement('input'); box.type = 'text'; box.setAttribute('role', 'combobox');
  box.setAttribute('aria-autocomplete', 'list'); box.setAttribute('aria-expanded', 'false'); box.autocomplete = 'off'; box.spellcheck = false;
  const list = document.createElement('ul'); list.setAttribute('role', 'listbox'); list.hidden = true;
  list.id = (sel.id || sel.name) + '-list'; box.setAttribute('aria-controls', list.id);
  if (sel.getAttribute('aria-label')) box.setAttribute('aria-label', sel.getAttribute('aria-label'));
  wrap.append(box, list);
  const opts = [...sel.options].map((o) => ({ value: o.value, label: o.text, key: fold(o.text + ' ' + o.value) }));
  let shown = [], active = -1;
  const sync = () => { box.value = ''; box.placeholder = sel.selectedOptions[0] ? sel.selectedOptions[0].text : ''; };
  const render = () => {
    const q = fold(box.value.trim()); shown = opts.filter((o) => !q || q.split(/\s+/).every((w) => o.key.includes(w))).slice(0, 200);
    list.innerHTML = '';
    shown.forEach((o, i) => { const li = document.createElement('li'); li.setAttribute('role', 'option'); li.id = list.id + '-' + i;
      li.textContent = o.label; li.setAttribute('aria-selected', String(i === active)); li.dataset.i = i; list.appendChild(li); });
    if (!shown.length) { const li = document.createElement('li'); li.className = 'none'; li.textContent = sel.dataset.empty || '—'; list.appendChild(li); }
    if (active >= 0 && list.children[active]) { box.setAttribute('aria-activedescendant', list.children[active].id); list.children[active].scrollIntoView({ block: 'nearest' }); }
  };
  const open = () => { active = shown.findIndex((o) => o.value === sel.value); render(); list.hidden = false; box.setAttribute('aria-expanded', 'true'); };
  const close = () => { list.hidden = true; box.setAttribute('aria-expanded', 'false'); box.removeAttribute('aria-activedescendant'); sync(); };
  const pick = (i) => { const o = shown[i]; if (o) { sel.value = o.value; sel.dispatchEvent(new Event('change', { bubbles: true })); } close(); };
  box.addEventListener('focus', open);
  box.addEventListener('input', () => { active = 0; render(); list.hidden = false; box.setAttribute('aria-expanded', 'true'); });
  box.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (list.hidden) open();
      active = Math.max(0, Math.min(shown.length - 1, active + (e.key === 'ArrowDown' ? 1 : -1))); render(); }
    else if (e.key === 'Enter') { if (!list.hidden) { e.preventDefault(); e.stopPropagation(); pick(Math.max(active, 0)); } }
    else if (e.key === 'Escape') { if (!list.hidden) { e.preventDefault(); e.stopPropagation(); close(); } }
  });
  list.addEventListener('mousedown', (e) => { const li = e.target.closest('li[data-i]'); if (li) { e.preventDefault(); pick(+li.dataset.i); } });
  box.addEventListener('blur', () => setTimeout(close, 0));
  sel.addEventListener('change', sync);
  sync(); sel._combo = { sync };
}
document.querySelectorAll('select[data-search]').forEach(combo);

// Welcome (first run): one question at a time, Enter to continue, Esc to go back.
(function welcome() {
  const form = document.getElementById('wl-form'); if (!form) return;
  const steps = [...form.querySelectorAll('.wl-step')]; const bar = document.getElementById('wl-bar');
  let at = 0;
  const show = (i) => {
    at = Math.max(0, Math.min(steps.length - 1, i));
    steps.forEach((s, k) => { s.hidden = k !== at; });
    if (bar) bar.style.width = (at / (steps.length - 1) * 100) + '%';
    const first = steps[at].querySelector('input:not([type=radio]):not([type=hidden]), textarea, input[type=radio]:checked');
    if (first && at > 0) first.focus({ preventScroll: true });
  };
  const valid = () => {
    const need = [...steps[at].querySelectorAll('[data-required]')].filter((el) => !el.value.trim());
    const hint = document.getElementById('wl-name-hint'); if (hint) hint.hidden = !need.length;
    if (need.length) need[0].focus();
    return !need.length;
  };
  form.addEventListener('click', (e) => {
    if (e.target.closest('[data-next]')) { if (valid()) show(at + 1); }
    else if (e.target.closest('[data-back]')) show(at - 1);
  });
  document.addEventListener('keydown', (e) => {
    if (!document.body.contains(form) || e.isComposing) return;
    if (e.key === 'Escape' && at > 0 && !e.target.closest('.combo')) { e.preventDefault(); show(at - 1); }
    if (e.key === 'Enter' && !e.target.matches('textarea, button, a, summary') && at < steps.length - 1) {
      e.preventDefault(); if (valid()) show(at + 1);
    }
  });
  // Time zone: start from this computer's own when the configuration has none yet.
  const tz = document.getElementById('wl-tz');
  if (tz && ![...tz.options].some((o) => o.defaultSelected)) {
    try { const here = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if ([...tz.options].some((o) => o.value === here)) { tz.value = here; tz._combo && tz._combo.sync(); } } catch (err) { /* keep the first */ }
  }
  // Developer mode: show what each answer writes, and remember the choice.
  const dev = document.getElementById('wl-dev-toggle'); const pre = document.getElementById('wl-preview');
  const preview = () => {
    if (!pre) return;
    const f = new FormData(form); const v = (k) => (f.get(k) || '').toString().trim();
    const tpl = v('template') || 'daily-news'; const type = { 'long-form': 'long-form', podcast: 'podcast' }[tpl] || 'news-episode';
    const channel = {}; ['name', 'language', 'timezone', 'promise', 'audience'].forEach((k) => { if (v(k)) channel[k] = v(k); });
    const handles = {}; [...f.keys()].filter((k) => k.startsWith('handle_')).forEach((k) => {
      const h = v(k).replace(/\s/g, ''); if (h) handles[k.slice(7)] = h.startsWith('@') ? h : '@' + h; });
    if (Object.keys(handles).length) { channel.handles = handles; channel.handle = handles.youtube || Object.values(handles)[0]; }
    const w = v('writer') || 'claude';
    const llm = w === 'claude' ? { provider: 'claude-code', mode: 'claude' } : { provider: w === 'local' ? 'openai-compatible' : 'claude-code', mode: w, local: { model: '…' } };
    pre.textContent = JSON.stringify({ channel, content: { type, template: tpl }, llm }, null, 2);
  };
  form.addEventListener('input', preview); form.addEventListener('change', preview); preview();
  // Only show what the chosen path needs (the local model box only for local or hybrid).
  const showFor = () => { const w = (new FormData(form).get('writer') || 'claude').toString();
    form.querySelectorAll('[data-show-for]').forEach((el) => { el.hidden = !el.dataset.showFor.split(' ').includes(w); }); };
  form.addEventListener('change', (e) => { if (e.target.name === 'writer') showFor(); }); showFor();
  if (dev) dev.addEventListener('change', () => {
    document.body.classList.toggle('dev', dev.checked);
    document.cookie = 'nr_dev=' + (dev.checked ? '1' : '0') + '; path=/; SameSite=Strict; max-age=31536000';
    form.querySelectorAll('.wl-more').forEach((d) => { d.open = dev.checked || d.open; });
  });
  // Every answer is kept on the server as it is typed (and on each screen change), so a reload or a
  // closed tab loses nothing; the server clears the draft once the channel is created.
  let timer = null;
  const saveDraft = () => {
    clearTimeout(timer); timer = null;
    const f = new FormData(form); f.set('step', String(at));
    fetch('/welcome/draft', { method: 'POST', body: f, credentials: 'same-origin' }).catch(() => {});
  };
  const later = () => { clearTimeout(timer); timer = setTimeout(saveDraft, 600); };
  form.addEventListener('input', later); form.addEventListener('change', later);
  form.addEventListener('click', (e) => { if (e.target.closest('[data-next], [data-back]')) setTimeout(saveDraft, 0); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === 'Escape') setTimeout(saveDraft, 0); });
  window.addEventListener('pagehide', () => { if (timer) { const f = new FormData(form); f.set('step', String(at)); navigator.sendBeacon('/welcome/draft', f); } });
  preview(); showFor();
  show(parseInt(form.dataset.start || '0', 10) || 0);
})();

// Job logs and the production card refresh themselves: keep each log open/closed as the person left it, and keep their place in the
// log (newest line is on top, so new lines push the old ones down; reading further down stays put).
let jobView = {};
document.body.addEventListener('htmx:beforeSwap', (e) => {
  if (!e.detail.target) return;  // the jobs list, or a production card that refreshes itself
  e.detail.target.querySelectorAll('details[data-job]').forEach((d) => {
    const pre = d.querySelector('pre');
    jobView[d.dataset.job] = { open: d.open, top: pre ? pre.scrollTop : 0, height: pre ? pre.scrollHeight : 0 };
  });
});
document.body.addEventListener('htmx:afterSwap', () => {
  document.querySelectorAll('details[data-job]').forEach((d) => {
    const v = jobView[d.dataset.job]; if (!v) return;
    d.open = v.open;
    const pre = d.querySelector('pre');
    if (pre && v.top > 0) pre.scrollTop = v.top + (pre.scrollHeight - v.height);
  });
});

// Welcome: visual identity. The thumbnail preview follows the palette, custom colors, fonts and logo live.
(function brand() {
  const thumb = document.getElementById('wl-thumb'); const form = document.getElementById('wl-form');
  if (!thumb || !form) return;
  const loaded = {};
  const loadFont = (family) => {
    if (!family || loaded[family]) return loaded[family];
    const face = new FontFace(family, `url(/welcome/font/${encodeURIComponent(family)})`);
    loaded[family] = face.load().then((f) => { document.fonts.add(f); return f; }).catch(() => null);
    return loaded[family];
  };
  const apply = () => {
    const p = form.querySelector('input[name=palette]:checked');
    if (p) {
      const d = p.dataset;
      const set = { bg: d.bg, surface: d.surface, primary: d.primary, accent: d.accent, highlight: d.highlight, ink: d.ink, soft: d.soft };
      Object.entries(set).forEach(([k, v]) => thumb.style.setProperty('--' + k, v));
      form.querySelectorAll('input[type=color][data-color]').forEach((c) => {
        const key = c.dataset.color; const prop = key === 'background' ? 'bg' : key;
        if (c.hasAttribute('name')) thumb.style.setProperty('--' + prop, c.value);
        else c.value = (key === 'background' ? d.bg : d[key]) || c.value;
      });
    }
    const f = form.querySelector('input[name=fonts]:checked');
    if (f) {
      loadFont(f.dataset.display); loadFont(f.dataset.body);
      thumb.style.setProperty('--display-font', `"${f.dataset.display}", system-ui`);
      thumb.style.setProperty('--body-font', `"${f.dataset.body}", system-ui`);
    }
    const name = form.querySelector('input[name=name]'); const label = document.getElementById('wl-thumb-name');
    if (name && label && name.value.trim()) label.textContent = name.value.trim();
  };
  form.querySelectorAll('.ff[data-family]').forEach((el) => { loadFont(el.dataset.family); el.style.fontFamily = `"${el.dataset.family}", system-ui`; });
  form.addEventListener('input', (e) => {
    if (e.target.matches('input[type=color][data-color]') && !e.target.hasAttribute('name')) {
      e.target.setAttribute('name', e.target.dataset.name); e.target.removeAttribute('data-name');
    }
    apply();
  });
  form.addEventListener('change', apply);
  const file = document.getElementById('wl-logo');
  if (file) file.addEventListener('change', async () => {
    const err = document.getElementById('wl-logo-err'); err.hidden = true;
    if (!file.files[0]) return;
    const body = new FormData(); body.append('logo', file.files[0]);
    const r = await fetch('/welcome/logo', { method: 'POST', body, credentials: 'same-origin' });
    if (!r.ok) { err.textContent = await r.text(); err.hidden = false; return; }
    const img = document.getElementById('wl-thumb-logo'); img.src = '/welcome/logo?v=' + Date.now(); img.hidden = false;
    document.getElementById('wl-logo-label').textContent = file.files[0].name;
  });
  apply();
})();

// Welcome: host tone chips, voice recording/upload, speed label, and the schedule summary.
(function moreSteps() {
  const form = document.getElementById('wl-form'); if (!form) return;
  form.querySelectorAll('[data-chips-for]').forEach((box) => {
    const input = document.getElementById(box.dataset.chipsFor);
    box.addEventListener('click', (e) => {
      const chip = e.target.closest('.chip'); if (!chip || !input) return;
      const parts = input.value.split(',').map((s) => s.trim()).filter(Boolean);
      const w = chip.textContent.trim(); const i = parts.indexOf(w);
      if (i >= 0) parts.splice(i, 1); else parts.push(w);
      input.value = parts.join(', '); input.dispatchEvent(new Event('input', { bubbles: true }));
    });
  });
  const voiceBox = form.querySelector('[data-show-for-voice]');
  form.addEventListener('change', (e) => { if (e.target.name === 'voice_mode' && voiceBox) voiceBox.hidden = e.target.value !== 'mine'; });
  const status = document.getElementById('wl-rec-status');
  const send = async (blob, name) => {
    status.textContent = '…';
    const body = new FormData(); body.append('voice', blob, name);
    const r = await fetch('/welcome/voice-ref', { method: 'POST', body, credentials: 'same-origin' });
    status.textContent = r.ok ? '✓ ' + (status.dataset.saved || 'OK') : await r.text();
  };
  if (status) status.dataset.saved = document.documentElement.lang === 'pt-BR' ? 'Voz de referência salva.' : 'Reference voice saved.';
  const file = document.getElementById('wl-voice-file');
  if (file) file.addEventListener('change', () => { if (file.files[0]) send(file.files[0], file.files[0].name); });
  const rec = document.getElementById('wl-rec'); let mr = null; let chunks = [];
  if (rec) rec.addEventListener('click', async () => {
    if (mr && mr.state === 'recording') { mr.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      mr = new MediaRecorder(stream); chunks = []; const label = rec.textContent;
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = () => { stream.getTracks().forEach((t) => t.stop()); rec.classList.remove('rec'); rec.textContent = label;
        send(new Blob(chunks, { type: mr.mimeType || 'audio/webm' }), 'recording.webm'); };
      mr.start(); rec.classList.add('rec'); rec.textContent = '■ ' + (document.documentElement.lang === 'pt-BR' ? 'Parar' : 'Stop');
    } catch (err) { status.textContent = String(err.message || err); }
  });
  const speed = document.getElementById('wl-speed'); const sv = document.getElementById('wl-speed-v');
  if (speed && sv) speed.addEventListener('input', () => { sv.textContent = speed.value + '×'; });
  const sum = document.getElementById('wl-sched-summary');
  const summary = () => {
    if (!sum) return;
    const d = sum.dataset; const labels = d.labels.split(',');
    const days = [...form.querySelectorAll('input[data-day]')].map((c, i) => [c.checked, labels[i]]);
    const on = days.filter((x) => x[0]).map((x) => x[1]);
    if (!on.length) { sum.textContent = d.none; return; }
    const dayText = on.length === 7 ? d.every : (on.length === 5 && days.slice(0, 5).every((x) => x[0])) ? d.weekdays : on.join(', ');
    const pub = (form.querySelector('#wl-pub') || {}).value || '--:--';
    const mode = (new FormData(form).get('produce_mode') || 'before').toString();
    const approval = form.querySelector('#wl-approve') && form.querySelector('#wl-approve').checked ? d.approval : '';
    let make = (form.querySelector('#wl-fixed') || {}).value || '--:--';
    if (mode === 'before') {
      const [h, m] = pub.split(':').map(Number); const hb = parseInt((form.querySelector('#wl-hours') || {}).value || '4', 10);
      const tmin = (((h * 60 + m - hb * 60) % 1440) + 1440) % 1440; make = String(Math.floor(tmin / 60)).padStart(2, '0') + ':' + String(tmin % 60).padStart(2, '0');
    }
    const tpl = mode === 'batch' ? d.tplBatch : d.tplBefore;
    sum.textContent = tpl.replace('{days}', dayText).replace('{make}', make).replace('{pub}', pub)
      .replace('{n}', (form.querySelector('#wl-batch') || {}).value || '3').replace('{approval}', approval);
  };
  form.addEventListener('input', summary); form.addEventListener('change', summary); summary();
})();

// A form marked data-reload (cancel from a library card) reloads the page once it is done, so every card shows the new state.
document.body.addEventListener('htmx:afterRequest', (e) => {
  if (e.detail.elt && e.detail.elt.hasAttribute && e.detail.elt.hasAttribute('data-reload') && e.detail.successful) location.reload();
});

// Guided voice recordings (Voice page and welcome): record or upload one take per sentence; the server checks it
// and sends back the whole list, which replaces this block.
(function takes() {
  const pt = document.documentElement.lang === 'pt-BR';
  let mr = null; let busy = null;
  const box = () => document.getElementById('vt');
  const msg = (text) => { const m = document.getElementById('vt-msg'); if (m) m.textContent = text; };
  const swap = async (r) => {
    if (!r.ok) { msg(await r.text()); return; }
    const old = box(); if (!old) return;
    const holder = document.createElement('div'); holder.innerHTML = await r.text();
    const fresh = holder.firstElementChild; old.replaceWith(fresh);
    if (window.htmx) window.htmx.process(fresh);
  };
  const send = async (n, blob, name) => {
    msg(pt ? 'Conferindo a gravação…' : 'Checking the recording…');
    const body = new FormData(); body.append('n', n); body.append('voice', blob, name);
    await swap(await fetch('/voice/take', { method: 'POST', body, credentials: 'same-origin' }));
  };
  document.addEventListener('click', async (e) => {
    const rec = e.target.closest('#vt .take-rec');
    const del = e.target.closest('#vt .take-del');
    if (del) {
      const body = new FormData(); body.append('n', del.dataset.n);
      await swap(await fetch('/voice/take/remove', { method: 'POST', body, credentials: 'same-origin' }));
      return;
    }
    if (!rec) return;
    if (mr && mr.state === 'recording') { if (busy === rec) mr.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      const chunks = []; mr = new MediaRecorder(stream); busy = rec;
      const label = rec.textContent; const n = rec.dataset.n;
      mr.ondataavailable = (ev) => chunks.push(ev.data);
      mr.onstop = () => { stream.getTracks().forEach((t) => t.stop()); rec.classList.remove('rec'); rec.textContent = label; busy = null;
        send(n, new Blob(chunks, { type: mr.mimeType || 'audio/webm' }), 'take.webm'); };
      mr.start(); rec.classList.add('rec'); rec.textContent = '■ ' + (pt ? 'Parar' : 'Stop');
      msg(pt ? 'Gravando… leia a frase e clique em Parar.' : 'Recording… read the sentence, then click Stop.');
    } catch (err) { msg(String(err.message || err)); }
  });
  document.addEventListener('change', (e) => {
    const f = e.target.closest('#vt input[type=file]');
    if (f && f.files[0]) send(f.dataset.n, f.files[0], f.files[0].name);
  });
})();
