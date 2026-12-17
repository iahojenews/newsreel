"""The project site on GitHub Pages (docs/): the pages the platforms ask for exist, the OAuth relay the app points at is
there, every permission the app requests is disclosed in the privacy policy, and local links resolve."""
import re
import unittest
from pathlib import Path

from newsreel import metrics, oauth, youtube_api

DOCS = Path(__file__).resolve().parents[1] / 'docs'
SITE = 'https://iahojenews.github.io/newsreel/'
PAGES = ['index.html', 'privacy.html', 'terms.html', 'oauth/callback.html', 'oauth/deauthorize.html', '404.html']


class Site(unittest.TestCase):

    def test_required_pages_exist_and_pages_skips_jekyll(self):
        for page in PAGES:
            assert (DOCS / page).is_file(), page
        assert (DOCS / '.nojekyll').is_file()


    def test_the_oauth_relay_is_served_from_docs(self):
        assert oauth.RELAY.startswith(SITE)
        assert (DOCS / oauth.RELAY[len(SITE):]).is_file()


    def test_privacy_policy_discloses_every_requested_permission(self):
        text = (DOCS / 'privacy.html').read_text(encoding='utf-8')
        scopes = {s for p in oauth.PROVIDERS.values() for s in p['scopes']} | set(youtube_api.SCOPES)
        scopes |= set(re.findall(r"googleapis\.com/auth/([\w.-]+)", Path(metrics.__file__).read_text(encoding='utf-8')))
        missing = sorted(s for s in scopes if f'<code>{s.rsplit("/", 1)[-1]}</code>' not in text)
        assert not missing, f'add these permissions to docs/privacy.html (section 4): {missing}'
        assert 'Limited Use' in text  # Google API Services User Data Policy statement


    def test_local_links_resolve(self):
        for page in PAGES:
            if page == '404.html':  # absolute /newsreel/ paths, served from any depth
                continue
            src = DOCS / page
            for ref in re.findall(r'(?:href|src)="([^"#]+)', src.read_text(encoding='utf-8')):
                if re.match(r'[a-z]+:', ref):
                    continue
                target = (src.parent / ref).resolve()
                assert target.is_file() or (target / 'index.html').is_file(), f'{page}: {ref}'


class Discoverability(unittest.TestCase):
    """Search engines and LLMs find the project: metadata, structured data, sitemap and llms.txt."""

    def test_index_has_search_and_social_metadata(self):
        import json
        text = (DOCS / 'index.html').read_text(encoding='utf-8')
        for tag in ('rel="canonical"', 'og:title', 'og:image', 'twitter:card', 'name="description"'):
            assert tag in text, tag
        ld = json.loads(re.search(r'application/ld\+json">(.*?)</script>', text, re.S).group(1))
        types = {g['@type'] for g in ld['@graph']}
        assert {'SoftwareApplication', 'FAQPage'} <= types
        assert 'id="faq"' in text  # FAQPage data must match a FAQ people can see

    def test_sitemap_robots_and_llms_txt(self):
        sitemap = (DOCS / 'sitemap.xml').read_text(encoding='utf-8')
        for loc in re.findall(r'<loc>(.*?)</loc>', sitemap):
            assert loc.startswith(SITE) and (DOCS / (loc[len(SITE):] or 'index.html')).is_file(), loc
        assert 'sitemap.xml' in (DOCS / 'robots.txt').read_text(encoding='utf-8')
        root = DOCS.parent
        assert (root / 'llms.txt').read_text(encoding='utf-8') == (DOCS / 'llms.txt').read_text(encoding='utf-8')
