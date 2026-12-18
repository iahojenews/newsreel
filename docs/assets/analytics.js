// newsreel website analytics: Google Tag Manager (GTM-P4KDF7SF) feeding Google Analytics 4, only with consent.
//
// Load this file in <head> without async/defer, before anything else that uses the dataLayer.
// - Consent Mode v2: every storage type starts "denied". Analytics turns on only after the visitor accepts in the
//   banner (LGPD/GDPR opt-in). The banner shows to every visitor who has not chosen yet. A browser that sends Global
//   Privacy Control (or Do Not Track) keeps analytics off unless the visitor accepts anyway, and the banner says that
//   it saw the signal (US state laws such as the CCPA/CPRA). Advertising storage is always denied: the site shows no ads.
// - The choice is kept in localStorage under "newsreel-consent" for 12 months; "Cookie settings" in the footer
//   ([data-consent-open]) reopens the banner.
// - Events use GA4's own names and parameters so no custom definitions are needed in GA4:
//   file_download (file_name, file_extension, link_url, link_text, link_id), click (link_url, link_domain,
//   link_text, link_id, outbound), select_content (content_type, content_id), scroll (percent_scrolled).
//   page_view comes from the Google tag. Every push resets the other parameters, because GTM's data layer keeps
//   values between pushes.
(function () {
  var w = window, d = document, KEY = 'newsreel-consent', TTL = 365 * 864e5;
  w.dataLayer = w.dataLayer || [];
  function gtag() { w.dataLayer.push(arguments); }
  w.gtag = w.gtag || gtag;

  function stored() {
    try {
      var v = JSON.parse(localStorage.getItem(KEY) || 'null');
      return v && Date.now() - v.t < TTL ? v.c : null;
    } catch (e) { return null; }
  }
  var nav = navigator, optOut = nav.globalPrivacyControl === true || nav.doNotTrack === '1' || w.doNotTrack === '1';
  var choice = stored();

  gtag('consent', 'default', {
    ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied',
    analytics_storage: choice === 'granted' ? 'granted' : 'denied',
    functionality_storage: 'granted', security_storage: 'granted', wait_for_update: 500
  });
  gtag('set', 'ads_data_redaction', true);
  var lang = (d.documentElement.getAttribute('lang') || 'en');
  var path = location.pathname;
  var group = /\/(privacy|terms|deauthorize)\.html$/.test(path) ? 'legal' : /\/about\.html$/.test(path) ? 'about' : 'home';
  w.dataLayer.push({ content_group: group, page_language: lang });

  (function (s, i) {
    w.dataLayer.push({ 'gtm.start': new Date().getTime(), event: 'gtm.js' });
    var f = d.getElementsByTagName(s)[0], j = d.createElement(s);
    j.async = true; j.src = 'https://www.googletagmanager.com/gtm.js?id=' + i;
    f.parentNode.insertBefore(j, f);
  })('script', 'GTM-P4KDF7SF');

  var PARAMS = ['file_name', 'file_extension', 'link_url', 'link_domain', 'link_text', 'link_id', 'outbound',
    'content_type', 'content_id', 'percent_scrolled'];
  function track(event, params) {
    var o = { event: event };
    PARAMS.forEach(function (k) { o[k] = undefined; });
    for (var k in params) o[k] = params[k];
    w.dataLayer.push(o);
  }
  w.newsreelTrack = track;

  // ---- consent banner ----
  var TEXT = {
    en: ['We use Google Analytics, only if you allow it, to count visits and see which parts of the site help people. No ads, no selling of data.',
      'Accept', 'Reject', 'Privacy policy', 'privacy.html#website',
      'Your browser asks sites not to track you (Global Privacy Control or Do Not Track), so analytics stays off unless you accept.'],
    pt: ['Usamos o Google Analytics, só se você permitir, para contar visitas e entender o que ajuda as pessoas no site. Sem anúncios e sem venda de dados.',
      'Aceitar', 'Recusar', 'Política de privacidade', 'pt-br/privacy.html#site',
      'Seu navegador pede aos sites que não rastreiem você (Global Privacy Control ou Do Not Track), então a análise fica desligada a menos que você aceite.'],
    'pt-PT': ['Utilizamos o Google Analytics, apenas se o permitir, para contar visitas e perceber o que ajuda as pessoas no site. Sem anúncios e sem venda de dados.',
      'Aceitar', 'Rejeitar', 'Política de privacidade', 'pt-pt/privacy.html#site',
      'O seu navegador pede aos sites que não o rastreiem (Global Privacy Control ou Do Not Track), por isso a análise fica desligada a menos que aceite.']
  };
  function save(c) {
    try { localStorage.setItem(KEY, JSON.stringify({ c: c, t: Date.now() })); } catch (e) { /* private mode */ }
    gtag('consent', 'update', { analytics_storage: c });
    w.dataLayer.push({ event: 'consent_update', analytics_consent: c });
    if (c === 'denied') clearCookies();
  }
  function clearCookies() {
    d.cookie.split(';').forEach(function (c) {
      var n = c.split('=')[0].trim();
      if (/^_ga/.test(n)) {
        var host = location.hostname;
        d.cookie = n + '=; Max-Age=0; path=/';
        d.cookie = n + '=; Max-Age=0; path=/; domain=' + host;
        d.cookie = n + '=; Max-Age=0; path=/; domain=.' + host.split('.').slice(-2).join('.');
      }
    });
  }
  function banner() {
    var old = d.getElementById('consent');
    if (old) old.remove();
    var t = TEXT[lang] || (lang.indexOf('pt') === 0 ? TEXT.pt : TEXT.en);
    var up = /\/(pt-br|pt-pt|oauth)\/[^/]*$/.test(location.pathname) ? '../' : '';
    var b = d.createElement('div');
    b.id = 'consent';
    b.setAttribute('role', 'dialog');
    b.setAttribute('aria-live', 'polite');
    b.setAttribute('aria-label', t[3]);
    b.style.cssText = 'position:fixed;z-index:50;left:1rem;right:1rem;bottom:1rem;max-width:34rem;margin:0 auto;' +
      'background:#0f1020;color:#fff7f0;border-radius:16px;padding:1rem 1.1rem;box-shadow:0 10px 30px rgba(15,16,32,.3);' +
      'font:15px/1.45 Inter,system-ui,sans-serif';
    var p = d.createElement('p');
    p.style.margin = '0 0 .8rem';
    p.appendChild(d.createTextNode(t[0] + ' '));
    var a = d.createElement('a');
    a.href = up + t[4]; a.textContent = t[3]; a.style.color = '#ffb39c';
    p.appendChild(a);
    b.appendChild(p);
    if (optOut) {
      var g = d.createElement('p');
      g.style.cssText = 'margin:0 0 .8rem;font-size:13px;opacity:.85';
      g.textContent = t[5];
      b.appendChild(g);
    }
    [['granted', t[1], '#2b3bff', '#fff'], ['denied', t[2], 'transparent', '#fff7f0']].forEach(function (x) {
      var btn = d.createElement('button');
      btn.type = 'button'; btn.textContent = x[1];
      btn.setAttribute('data-choice', x[0]);
      btn.style.cssText = 'font:600 15px Inter,system-ui,sans-serif;padding:.55rem 1.1rem;margin-right:.5rem;border-radius:10px;' +
        'cursor:pointer;border:1.5px solid ' + (x[0] === 'granted' ? '#2b3bff' : '#545772') + ';background:' + x[2] + ';color:' + x[3];
      btn.addEventListener('click', function () { save(x[0]); b.remove(); });
      b.appendChild(btn);
    });
    d.body.appendChild(b);
  }

  // ---- events ----
  function onReady() {
    if (!choice) banner();
    d.addEventListener('click', function (ev) {
      var el = ev.target.closest && ev.target.closest('a,button,summary,[data-consent-open]');
      if (!el) return;
      if (el.hasAttribute('data-consent-open')) { ev.preventDefault(); banner(); return; }
      if (el.hasAttribute('data-copy')) { track('select_content', { content_type: 'donation', content_id: 'pix' }); return; }
      if (el.tagName === 'SUMMARY') {
        var det = el.parentNode;
        if (!det.open) track('select_content', { content_type: 'faq', content_id: el.textContent.trim().slice(0, 100) });
        return;
      }
      if (el.tagName !== 'A' || !el.href) return;
      var url;
      try { url = new URL(el.href, location.href); } catch (e) { return; }
      var text = (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 100);
      if (el.classList.contains('shot')) { track('select_content', { content_type: 'screenshot', content_id: url.pathname.split('/').pop() }); return; }
      var file = /\/releases\/download\/[^?#]*\/([^/?#]+\.(dmg|exe|zip))$/i.exec(url.pathname);
      if (file) {
        track('file_download', { file_name: file[1], file_extension: file[2].toLowerCase(), link_url: url.href, link_text: text, link_id: el.id || undefined });
      } else if (el.hasAttribute('hreflang') && url.host === location.host) {
        track('select_content', { content_type: 'language', content_id: el.getAttribute('hreflang') });
      } else if (url.host !== location.host) {
        track('click', { link_url: url.href, link_domain: url.hostname, link_text: text, link_id: el.id || undefined, outbound: true });
      } else if (url.hash && url.pathname === location.pathname) {
        track('select_content', { content_type: 'navigation', content_id: url.hash.slice(1) });
      }
    }, true);

    var marks = [25, 50, 75, 90], sent = {};
    w.addEventListener('scroll', function () {
      var h = d.documentElement, max = h.scrollHeight - h.clientHeight;
      if (max <= 0) return;
      var pct = (w.scrollY / max) * 100;
      marks.forEach(function (m) {
        if (pct >= m && !sent[m]) { sent[m] = 1; track('scroll', { percent_scrolled: m }); }
      });
    }, { passive: true });
  }
  if (d.readyState === 'loading') d.addEventListener('DOMContentLoaded', onReady); else onReady();
})();
