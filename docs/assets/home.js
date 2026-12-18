// newsreel website: the menu button on narrow screens, download buttons for this visitor's system, the newest
// installer from GitHub, the Pix "copy" button and the screenshot gallery. Analytics and consent live in analytics.js.
(function () {
  // The menu closes after a link is chosen, on Esc and on a click outside it.
  var menu = document.querySelector('details.menu');
  if (!menu) return;
  menu.addEventListener('click', function (ev) { if (ev.target.closest('a')) menu.open = false; });
  document.addEventListener('keydown', function (ev) { if (ev.key === 'Escape' && menu.open) { menu.open = false; menu.querySelector('summary').focus(); } });
  document.addEventListener('click', function (ev) { if (menu.open && !menu.contains(ev.target)) menu.open = false; });
})();

(function () {
  var ua = navigator.userAgent || '', plat = navigator.platform || '';
  var os = /Mac|iPhone|iPad/i.test(plat + ua) ? 'mac' : /Win/i.test(plat + ua) ? 'win' : '';

  // Hero and final buttons say "Download for Mac/Windows" when the system is known.
  document.querySelectorAll('[data-dl]').forEach(function (a) {
    var label = os && a.getAttribute('data-' + os);
    if (label) a.querySelector('span').textContent = label;
  });
  var mine = document.getElementById('card-' + os);
  if (mine) mine.classList.add('mine');

  // The newest stable release with installers (a pre-release only when there is none). Static links already
  // point at releases/latest, so every button still works if the API is unreachable or rate-limited.
  if (document.querySelector('[data-dl], [data-release]')) fetch('https://api.github.com/repos/iahojenews/newsreel/releases?per_page=20', { headers: { Accept: 'application/vnd.github+json' } })
    .then(function (r) { return r.ok ? r.json() : []; })
    .then(function (list) {
      var all = (list || []).filter(function (r) {
        return !r.draft && (r.assets || []).some(function (a) { return /\.(dmg|exe)$/i.test(a.name); });
      });
      var rel = all.filter(function (r) { return !r.prerelease; })[0] || all[0];
      if (!rel) return;
      var urls = {};
      rel.assets.forEach(function (a) {
        if (/\.dmg$/i.test(a.name)) urls.mac = a.browser_download_url;
        if (/setup\.exe$/i.test(a.name)) urls.win = a.browser_download_url;
      });
      if (urls.mac) document.getElementById('dl-mac').href = urls.mac;
      if (urls.win) document.getElementById('dl-win').href = urls.win;
      if (urls[os]) document.querySelectorAll('[data-dl]').forEach(function (a) { a.href = urls[os]; });
      document.querySelectorAll('[data-release]').forEach(function (a) {
        a.textContent = rel.tag_name + ' · ' + new Date(rel.published_at || rel.created_at).toLocaleDateString(document.documentElement.lang);
        a.href = rel.html_url;
      });
    })
    .catch(function () {});

  document.querySelectorAll('[data-copy]').forEach(function (b) {
    b.addEventListener('click', function () {
      var text = b.getAttribute('data-copy'), was = b.textContent;
      var done = function () { b.textContent = '✓ ' + b.getAttribute('data-done'); setTimeout(function () { b.textContent = was; }, 2000); };
      if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, function () {});
      else { var r = document.createRange(); r.selectNodeContents(document.getElementById('pix')); getSelection().removeAllRanges(); getSelection().addRange(r); }
    });
  });
})();

// Screenshot gallery: each screenshot opens larger in a dialog; arrows, swipe and Esc move between them or close.
(function () {
  var box = document.querySelector('.shots');
  if (!box || typeof HTMLDialogElement !== 'function') return;  // without <dialog>, the links open the image itself
  var links = Array.prototype.slice.call(box.querySelectorAll('a.shot'));
  var dlg = document.createElement('dialog');
  dlg.className = 'lightbox';
  dlg.setAttribute('aria-label', box.parentNode.querySelector('h2.mt') ? box.parentNode.querySelector('h2.mt').textContent : '');
  dlg.innerHTML = '<div class="lb"><img alt=""><p></p></div>' +
    '<button type="button" class="lb-close">×</button><button type="button" class="lb-prev">‹</button><button type="button" class="lb-next">›</button>';
  document.body.appendChild(dlg);
  var img = dlg.querySelector('img'), cap = dlg.querySelector('p'), at = 0, x0 = null;
  [['.lb-close', 'close'], ['.lb-prev', 'prev'], ['.lb-next', 'next']].forEach(function (b) {
    var el = dlg.querySelector(b[0]); el.setAttribute('aria-label', box.getAttribute('data-' + b[1]) || b[1]);
  });
  function show(i) {
    at = (i + links.length) % links.length;
    var a = links[at], small = a.querySelector('img');
    img.src = a.getAttribute('href'); img.alt = small.alt; cap.textContent = small.alt + ' (' + (at + 1) + '/' + links.length + ')';
  }
  links.forEach(function (a, i) {
    a.addEventListener('click', function (ev) { ev.preventDefault(); show(i); dlg.showModal(); dlg.querySelector('.lb-next').focus(); });
  });
  dlg.querySelector('.lb-close').addEventListener('click', function () { dlg.close(); });
  dlg.querySelector('.lb-prev').addEventListener('click', function () { show(at - 1); });
  dlg.querySelector('.lb-next').addEventListener('click', function () { show(at + 1); });
  dlg.addEventListener('click', function (ev) { if (ev.target === dlg || ev.target.className === 'lb') dlg.close(); });
  dlg.addEventListener('keydown', function (ev) {
    if (ev.key === 'ArrowRight') { ev.preventDefault(); show(at + 1); }
    if (ev.key === 'ArrowLeft') { ev.preventDefault(); show(at - 1); }
  });
  dlg.addEventListener('close', function () { links[at].focus(); });
  dlg.addEventListener('touchstart', function (ev) { x0 = ev.touches[0].clientX; }, { passive: true });
  dlg.addEventListener('touchend', function (ev) {
    if (x0 === null) return;
    var dx = ev.changedTouches[0].clientX - x0; x0 = null;
    if (Math.abs(dx) > 40) show(at + (dx < 0 ? 1 : -1));
  });
})();
