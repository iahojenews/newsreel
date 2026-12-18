// newsreel home pages: download buttons for this visitor's system, the newest installer from GitHub, and the
// Pix "copy" button. Analytics and consent live in analytics.js.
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
  fetch('https://api.github.com/repos/iahojenews/newsreel/releases?per_page=20', { headers: { Accept: 'application/vnd.github+json' } })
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
