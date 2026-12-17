"""The owner's own material as the source of an episode (#5 of the 16/12 plan): PDF, Word, text, Markdown, HTML,
subtitles or a web page become sources with their text, so an episode can come from a course handout, a report,
meeting notes or an article instead of the day's news.

A topic lists its material in `files` (paths) and `links` (pages); `sources_for()` reads them all, keeps a copy of
each text in the edition's research/ folder and returns the sources and their excerpts.
"""
from __future__ import annotations

import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path

TEXT = ('.txt', '.md', '.markdown', '.csv', '.json', '.srt', '.vtt')
KINDS = TEXT + ('.pdf', '.docx', '.html', '.htm')


def read_file(path: Path) -> str:
    """Plain text of a document; a clear error for a format it cannot read."""
    path = Path(path); ext = path.suffix.lower()
    if ext in TEXT:
        text = path.read_text(encoding='utf-8', errors='replace')
        if ext in ('.srt', '.vtt'):  # subtitles: keep the words, drop numbers and timings
            text = '\n'.join(x for x in text.splitlines() if x.strip() and '-->' not in x and not x.strip().isdigit() and x.strip() != 'WEBVTT')
        return text
    if ext == '.pdf':
        try:
            from pypdf import PdfReader
        except ImportError:
            raise SystemExit('Reading PDF needs pypdf (it comes with the research extra).') from None
        return '\n'.join((p.extract_text() or '') for p in PdfReader(str(path)).pages)
    if ext == '.docx':
        with zipfile.ZipFile(path) as z:
            xml = z.read('word/document.xml').decode('utf-8', 'replace')
        xml = re.sub(r'</w:p>', '\n', xml)
        return re.sub(r'<[^>]+>', '', xml)
    if ext in ('.html', '.htm'):
        raw = path.read_text(encoding='utf-8', errors='replace')
        try:
            import trafilatura
            return trafilatura.extract(raw) or ''
        except ImportError:
            return re.sub(r'<[^>]+>', ' ', raw)
    raise SystemExit(f'{path.name}: this kind of file cannot be read (use {", ".join(KINDS)}).')


def sources_for(topic: dict, folder: Path, read_page=None) -> tuple[list[dict], dict[str, str]]:
    """Sources from the topic's files and links: ([source], {id: text})."""
    sources, texts = [], {}
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    folder.mkdir(parents=True, exist_ok=True)
    for f in topic.get('files') or []:
        p = Path(f)
        text = read_file(p).strip()
        if not text:
            continue
        sid = f'm{len(sources) + 1}'
        sources.append({'id': sid, 'url': p.resolve().as_uri(), 'publisher': 'Own material', 'title': p.stem, 'published_at': None,
                        'accessed_at': now, 'kind': 'own', 'type': 'document', 'screen_label': p.stem[:28], 'excerpt': text[:2500]})
        texts[sid] = text
        (folder / f'{sid}.txt').write_text(f'{p}\n\n{text}', encoding='utf-8')
    for url in topic.get('links') or []:
        if not read_page:
            break
        try:
            page = read_page(url)
        except Exception:  # noqa: BLE001
            continue
        if not page.get('text'):
            continue
        sid = f'm{len(sources) + 1}'
        sources.append({'id': sid, 'url': url, 'publisher': page.get('sitename') or url.split('/')[2], 'title': page.get('title') or url,
                        'published_at': page.get('date'), 'accessed_at': now, 'kind': 'own', 'type': 'article',
                        'screen_label': (page.get('sitename') or url.split('/')[2])[:28], 'excerpt': page['text'][:2500]})
        texts[sid] = page['text']
        (folder / f'{sid}.txt').write_text(f"{url}\n\n{page['text']}", encoding='utf-8')
    return sources, texts
