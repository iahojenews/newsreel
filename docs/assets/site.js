// newsreel project site: language switch (English / Português) and the download buttons.
// Stores only the chosen language, in this browser (localStorage). Analytics and consent live in analytics.js.
(function () {
  var root = document.documentElement;

  function pick() {
    var q = new URLSearchParams(window.location.search).get('lang');
    if (q === 'en' || q === 'pt') return q;
    try { var s = localStorage.getItem('newsreel-lang'); if (s === 'en' || s === 'pt') return s; } catch (e) {}
    return /^pt/i.test(navigator.language || '') ? 'pt' : 'en';
  }
  function apply(l) {
    root.setAttribute('data-lang', l);
    root.setAttribute('lang', l === 'pt' ? 'pt-BR' : 'en');
    var t = root.getAttribute('data-title-' + l);
    if (t) document.title = t;
  }
  apply(pick());

  document.addEventListener('DOMContentLoaded', function () {
    var b = document.getElementById('lang');
    if (b) b.addEventListener('click', function () {
      var l = root.getAttribute('data-lang') === 'pt' ? 'en' : 'pt';
      try { localStorage.setItem('newsreel-lang', l); } catch (e) {}
      apply(l);
    });
    downloads();
  });

  // Point the download buttons at the newest stable release with installers (a pre-release only when there is none). The static links already go to the
  // releases page, so the buttons still work if GitHub's API is unreachable or rate-limited.
  function downloads() {
    var mac = document.getElementById('dl-mac'), win = document.getElementById('dl-win');
    if (!mac && !win) return;
    var os = /Mac/i.test(navigator.platform || navigator.userAgent) ? 'mac' : /Win/i.test(navigator.platform || navigator.userAgent) ? 'win' : '';
    var mine = document.getElementById('card-' + os);
    if (mine) mine.classList.add('mine');
    fetch('https://api.github.com/repos/iahojenews/newsreel/releases?per_page=20', { headers: { Accept: 'application/vnd.github+json' } })
      .then(function (r) { return r.ok ? r.json() : []; })
      .then(function (list) {
        var all = (list || []).filter(function (r) {
          return !r.draft && (r.assets || []).some(function (a) { return /\.(dmg|exe)$/i.test(a.name); });
        });
        var rel = all.filter(function (r) { return !r.prerelease; })[0] || all[0];
        if (!rel) return;
        rel.assets.forEach(function (a) {
          if (mac && /\.dmg$/i.test(a.name)) { mac.href = a.browser_download_url; mac.dataset.ok = '1'; }
          if (win && /setup\.exe$/i.test(a.name)) { win.href = a.browser_download_url; win.dataset.ok = '1'; }
        });
        var v = document.querySelectorAll('[data-release]');
        for (var i = 0; i < v.length; i++) {
          v[i].textContent = rel.tag_name + ' · ' + new Date(rel.published_at || rel.created_at).toLocaleDateString(root.getAttribute('lang'));
          v[i].href = rel.html_url;
        }
      })
      .catch(function () {});
  }
})();
