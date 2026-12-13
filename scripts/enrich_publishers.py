#!/usr/bin/env python3
"""Extract publisher metadata from Codex-reviewed edition URLs, without an LLM.

Requires beautifulsoup4==4.14.3. No GitHub writes are performed by this script.
HTML, image bytes and response metadata are cached for reproducible offline runs.
"""

import argparse
import copy
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup


# Cover/title/ISBN selectors follow the app's DomainExtractionRules.json.
# Synopsis selectors cover current publisher markup, including sites not in that file.
PROFILES = {
    '早川書房': {
        'host': 'www.hayakawa-online.co.jp',
        'path': r'/shop/g/g[0-9]+/',
        'encoding': 'utf-8',
        'title': 'h1.block-goods-name--text',
        'description': '.block-goods-summary > .block-goods-comment2',
    },
    '講談社': {
        'host': 'www.kodansha.co.jp',
        'path': r'/book/products/[0-9]+',
        'encoding': 'utf-8',
        'title': 'h1.text-kds-20',
        'description': 'meta[name="description"]',
    },
    '東京創元社': {
        'host': 'www.tsogen.co.jp',
        'path': r'/np/isbn/[0-9]{13}/',
        'encoding': 'cp932',
        'title': 'meta[property="og:title"]',
        'description': '.detailBox > p.textM',
        'cover': 'p.coverL > img',
    },
    '文藝春秋': {
        'host': 'books.bunshun.jp',
        'path': r'/ud/book/num/[0-9]{13}',
        'encoding': 'utf-8',
        'title': '.book-detail__title',
        'description': '.book-introduction__section > p.book-introduction__note',
    },
    '集英社': {
        'host': 'www.shueisha.co.jp',
        'path': r'/books/items/contents\.html',
        'encoding': 'utf-8',
        'title': 'meta[property="og:title"]',
        'description': 'meta[name="description"]',
    },
}


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def https_url(url):
    parts = urlsplit(url)
    require(parts.scheme == 'https' and parts.hostname and not parts.username
            and not parts.password, 'Expected an HTTPS URL without credentials')
    return parts


def fetch(url, cache, offline=False):
    https_url(url)
    key = hashlib.sha256(url.encode('utf-8')).hexdigest()
    body_path = cache / (key + '.bin')
    meta_path = cache / (key + '.json')
    if meta_path.exists():
        metadata = read_json(meta_path)
        require(metadata['url'] == url, 'Cache URL mismatch')
        if metadata['status'] != 200:
            raise ValueError('HTTP ' + str(metadata['status']) + ': ' + url)
        data = body_path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == metadata['sha256'], 'Cache hash mismatch')
        return data, metadata
    require(not offline, 'Missing offline cache: ' + url)
    cache.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(Request(url, headers={'User-Agent': 'BucketchaPresetMaintenance/1.0'}), timeout=30) as response:
            data = response.read()
            metadata = {
                'url': url, 'finalURL': response.url, 'status': response.status,
                'contentType': response.headers.get('Content-Type', ''),
                'fetchedAt': datetime.now(timezone.utc).isoformat(),
                'sha256': hashlib.sha256(data).hexdigest(),
            }
        require(metadata['status'] == 200, 'Unexpected HTTP status: ' + str(metadata['status']))
        https_url(metadata['finalURL'])
        body_path.write_bytes(data)
        write_json(meta_path, metadata)
        return data, metadata
    except HTTPError as error:
        write_json(meta_path, {'url': url, 'status': error.code})
        raise ValueError('HTTP ' + str(error.code) + ': ' + url) from error


def text(node):
    if node.name == 'meta':
        return node.get('content', '').strip()
    # Retain explicit publisher line breaks; ignore source-code indentation.
    fragment = BeautifulSoup(str(node), 'html.parser')
    for tag in fragment.select('script, style'):
        tag.decompose()
    for br in fragment.select('br'):
        br.replace_with('\n')
    value = fragment.get_text()
    lines = [re.sub(r'[\t\r\f\v ]+', ' ', line).strip() for line in value.split('\n')]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()


def unique_value(soup, selector):
    values = list(dict.fromkeys(text(node) for node in soup.select(selector) if text(node)))
    require(len(values) == 1, 'Missing or ambiguous field: ' + selector)
    return values[0]


def normalized_title(value):
    value = unicodedata.normalize('NFKC', value)
    return ''.join(c for c in value if c.isalnum())


def checked_isbn(value):
    value = re.sub(r'[-\s]', '', value)
    require(re.fullmatch(r'97[89][0-9]{10}', value), 'Invalid ISBN-13')
    require(sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(value)) % 10 == 0,
            'ISBN check digit mismatch')
    return value


def page_isbn(soup, publisher):
    if publisher == '早川書房':
        return checked_isbn(unique_value(soup, '#spec_isbn'))
    if publisher == '講談社':
        values = [text(n.select_one('p')) for n in soup.select('section.grid-cols-3')
                  if n.select_one('h5') and text(n.select_one('h5')) == 'ISBN'
                  and n.select_one('p')]
    elif publisher == '文藝春秋':
        values = [text(n.select_one('td')) for n in soup.select('tr')
                  if n.select_one('th') and text(n.select_one('th')) == 'ISBN'
                  and n.select_one('td')]
    elif publisher == '東京創元社':
        values = []
        for node in soup.select('.bookdetail p.spec'):
            match = re.search(r'ISBN[：:]\s*([0-9-]+)', text(node))
            if match:
                values.append(match.group(1))
    else:
        # Only labeled ISBN text is evidence, never related-book links or the URL itself.
        values = re.findall(r'ISBN[：:]\s*([0-9-]+)', soup.get_text(' ', strip=True))
    values = list(dict.fromkeys(checked_isbn(value) for value in values))
    require(len(values) == 1, 'Missing or ambiguous product ISBN')
    return values[0]


def extract(book, entry, cache, offline):
    profile = PROFILES[book['publisher']]
    parts = https_url(entry['sourceURL'])
    require(parts.hostname == profile['host'] and re.fullmatch(profile['path'], parts.path),
            'URL is not an approved publisher product page')
    data, response = fetch(entry['sourceURL'], cache, offline)
    require(urlsplit(response['finalURL']).hostname == profile['host'], 'Redirect left publisher site')
    require('text/html' in response['contentType'], 'Product response is not HTML')
    soup = BeautifulSoup(data.decode(profile['encoding']), 'html.parser')
    isbn = page_isbn(soup, book['publisher'])
    require(isbn == checked_isbn(book['isbn13']), 'Product ISBN differs from existing edition')
    title = unique_value(soup, profile['title'])
    require(normalized_title(title).startswith(normalized_title(book['title'])), 'Product title mismatch')
    description = unique_value(soup, profile['description'])
    # Tokyo Sogensha includes staff recommendations after the actual synopsis.
    if book['publisher'] == '東京創元社':
        description = description.split('◇編集部より', 1)[0].rstrip()
    require(len(description) >= 30 and not description.endswith(('…', '...')),
            'Synopsis is missing or appears truncated')
    if profile.get('cover'):
        covers = list(dict.fromkeys(node.get('src', '') for node in soup.select(profile['cover'])))
        require(len(covers) == 1 and covers[0], 'Missing or ambiguous main cover image')
        cover = urljoin(response['finalURL'], covers[0])
    else:
        cover = urljoin(response['finalURL'], unique_value(soup, 'meta[property="og:image"]'))
    https_url(cover)
    image, image_response = fetch(cover, cache, offline)
    require(image_response['contentType'].startswith('image/'), 'Cover response is not an image')
    require(len(image) >= 1000, 'Cover image is suspiciously small')
    require(image.startswith((b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n', b'GIF8'))
            or (image.startswith(b'RIFF') and image[8:12] == b'WEBP'), 'Unrecognized image bytes')
    return {
        'sourceURL': entry['sourceURL'], 'coverImageURL': cover, 'bookDescription': description,
    }, {
        'verifiedISBN': isbn, 'pageTitle': title,
        'htmlSHA256': response['sha256'], 'htmlFetchedAt': response['fetchedAt'],
        'coverSHA256': image_response['sha256'], 'coverContentType': image_response['contentType'],
        'coverBytes': len(image), 'descriptionCharacters': len(description),
        'descriptionSelector': profile['description'],
    }


def enrich(original, manifest, cache, offline=False):
    require(original['id'] == manifest['shelfID'], 'Manifest belongs to a different shelf')
    entries = manifest['books']
    require(len(entries) == len({e['id'] for e in entries}), 'Duplicate manifest book IDs')
    by_id = {entry['id']: entry for entry in entries}
    require(set(by_id) == {book['id'] for book in original['books']}, 'Manifest book set differs')
    result = copy.deepcopy(original)
    report = {'shelfID': original['id'], 'books': []}
    for book in result['books']:
        entry = by_id[book['id']]
        require(entry['isbn13'] == book['isbn13'], 'Manifest ISBN differs from existing edition')
        row = {'id': book['id'], 'title': book['title'], 'isbn13': book['isbn13'],
               'sourceURL': entry['sourceURL'], 'resolutionNote': entry['note']}
        if not entry['sourceURL']:
            row.update(status='unresolved', reason='No current publisher page for this edition')
        else:
            try:
                updates, evidence = extract(book, entry, cache, offline)
                row.update(status='updated', changedFields=[k for k, v in updates.items() if book.get(k) != v],
                           evidence=evidence)
                book.update(updates)
            except (ValueError, OSError, UnicodeError) as error:
                # Codex can establish a source URL even when a publisher blocks automated fetching.
                # It must provide an explicit matching ISBN and evidence URL in the manifest.
                if (book['publisher'] == '集英社' and entry.get('verifiedSourceOnly')
                        and str(error).startswith('HTTP 503:')):
                    require(entry.get('evidenceURL') == entry['sourceURL'], 'Missing source-only evidence')
                    parts = https_url(entry['sourceURL'])
                    profile = PROFILES[book['publisher']]
                    require(parts.hostname == profile['host'] and re.fullmatch(profile['path'], parts.path),
                            'Source-only URL is not a publisher product page')
                    changed = book['sourceURL'] != entry['sourceURL']
                    book['sourceURL'] = entry['sourceURL']
                    row.update(status='source-only', changedFields=['sourceURL'] if changed else [], reason=str(error))
                else:
                    row.update(status='failed', reason=str(error))
        report['books'].append(row)
        print(book['title'] + ': ' + row['status'], flush=True)
    report['counts'] = {status: sum(row['status'] == status for row in report['books'])
                        for status in ['updated', 'source-only', 'unresolved', 'failed']}
    # This maintenance task may only modify these three fields, preserving order and all IDs.
    check = copy.deepcopy(result)
    for old, new in zip(original['books'], check['books']):
        for field in ['sourceURL', 'coverImageURL', 'bookDescription']:
            new[field] = old[field]
    require(check == original, 'Unexpected metadata changes')
    return result, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['input', 'manifest', 'output', 'report', 'cache']:
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    require(args.input.resolve() != args.output.resolve(), 'Keep the input file as an unchanged baseline')
    original = read_json(args.input)
    result, report = enrich(original, read_json(args.manifest), args.cache, args.offline)
    report['inputSHA256'] = hashlib.sha256(args.input.read_bytes()).hexdigest()
    report['manifestSHA256'] = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    report['extractorSHA256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    write_json(args.output, result)
    write_json(args.report, report)
    print(json.dumps(report['counts'], ensure_ascii=False))
    # Unresolved editions are explicit, expected outcomes. Extraction failures require attention.
    return 1 if report['counts']['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
