#!/usr/bin/env python3
"""Extract publisher metadata from Codex-reviewed edition URLs, without an LLM.

Requires beautifulsoup4==4.14.3. No GitHub writes are performed by this script.
HTML, image bytes and response metadata are cached for reproducible offline runs.
"""

import argparse
import io
import ssl
import subprocess
import tempfile
from urllib.error import URLError
from PIL import Image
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
        'path': r'/(?:book|comic)/products/[0-9]+',
        'encoding': 'utf-8',
        'title': 'h1.text-kds-20',
        'description': '[data-toggle="introduction"] > .space-y-5 > p.text-kds-16',
    },
    '東京創元社': {
        'host': 'www.tsogen.co.jp',
        'path': r'/np/isbn/[0-9]{13}/',
        'encoding': 'cp932',
        'title': 'meta[property="og:title"]',
        'description': '.detailBox:has(img[alt="内容紹介"]) > p.textM',
        'cover': 'p.coverL > img',
    },
    '文藝春秋': {
        'host': 'books.bunshun.jp',
        'path': r'/ud/book/num/[0-9]{13}',
        'encoding': 'utf-8',
        'title': '.book-detail__title',
        'description': '.book-introduction__section > p.book-introduction__note, .book-introduction__section > p.note',
    },
    '集英社': {
        'host': 'www.shueisha.co.jp',
        'path': r'/books/items/contents\.html',
        'encoding': 'utf-8',
        'title': 'meta[property="og:title"]',
        'description': 'meta[name="description"]',
    },
}

# Product selectors reviewed against cached publisher HTML in December 2026.
PROFILES.update({
    '新潮社': dict(host='www.shinchosha.co.jp', path=r'/book/[0-9]+/?', encoding='utf-8',
        title='h1.mod-r-detail__title', description='.mod-r-detail__description'),
    '河出書房新社': dict(host='www.kawade.co.jp', path=r'/np/isbn/[0-9]{13}/?', encoding='utf-8',
        title='.bookdata h2', description='#bookcnt', cover='p.bookcover > img'),
    '幻冬舎': dict(host='www.gentosha.co.jp', path=r'/book/detail/[0-9]{13}/', encoding='utf-8',
        title='h1.p-book-title', description='.p-book-introductionBody > .m-article', cover='.p-book-img__sliderMain-item:first-child img'),
    'KADOKAWA': dict(host='www.kadokawa.co.jp', path=r'/product/[0-9]+/', encoding='utf-8',
        title='h1.book-title', description='.book-text .hide-text'),
    '国書刊行会': dict(host='www.kokusho.co.jp', path=r'/np/isbn/[0-9]{13}/', encoding='utf-8',
        title='h1', description='.detail-title_bg:has(#memo4) + p.bookinfo'),
    '三修社': dict(host='www.sanshusha.co.jp', path=r'/np/isbn/[0-9]{13}/', encoding='utf-8',
        title='.bl_bookTitleBlock_title', description='.un_bookDetailText'),
    '朝日新聞出版': dict(host='publications.asahi.com', path=r'/product/[0-9]+\.html', encoding='utf-8',
        title='h1.ttl-page', description='#doc01', cover='.book-thumb-inner img'),
    '小学館': dict(host='shogakukan-comic.jp', path=r'/book', encoding='utf-8',
        title='.title h1', cover='.lb > img', coverAttribute='data-src', description='dl.description:has(> dt:-soup-contains("内容紹介")) > dd > div'),
    '白泉社': dict(host='www.hakusensha.co.jp', path=r'/comicslist/[0-9]+/', encoding='utf-8',
        title='h2.boxItem.boxItemHeading:not(.dn2)', description='.detailInnerTxt > p.txt5.mtC:not(.linkStyle3)'),
    'みすず書房': dict(host='www.msz.co.jp', path=r'/book/detail/[0-9]+/', encoding='utf-8',
        title='h1.heading-main', description='.section-article-lead .section-content-text', cover='.section-article-media img'),
    'ソフトバンククリエイティブ': dict(host='www.sbcr.jp', path=r'/product/[0-9X]+/', encoding='utf-8',
        title='h2.detail-box-main__title', description='.detail-box-main__text'),
    '小鳥遊書房': dict(host='www.tkns-shobou.co.jp', path=r'/books/view/[0-9]+', encoding='utf-8',
        title='.book-ti', description='#tab2_content .tab_content_description'),
})
PROFILES.update({
    '第三文明社': dict(host='daisanbunmei.co.jp', path=r'/books/book\.php', encoding='utf-8',
        title='h1.elementor-heading-title', description='.elementor-element-4d91a13 .elementor-widget-container', cover='img[src^="/book_img_l/"][alt="ギタンジャリ"]'),
    '光文社': dict(host='www.kotensinyaku.jp', path=r'/books/book[0-9]+/', encoding='utf-8',
        title='h2.book-title', description='.content02'),
    '書肆侃侃房': dict(host='www.kankanbou.com', path=r'/books/kaigai/[0-9]+', encoding='utf-8',
        title='.c-page-sub__article-title h1', description='.bge-ckeditor > p[align="left"]:-soup-contains("古代ギリシアの詩人ステシコロス")'),
    '新教出版社': dict(host='www.shinkyo-pb.com', path=r'/books/[^/]+/', encoding='utf-8',
        title='h2.section_title', description='.book_overview > div'),
})
PROFILES['中央公論新社'] = dict(host='www.chuko.co.jp', path=r'/product/[0-9]+/', encoding='utf-8',
    title='h2.book_title', description='.detailed__book-introduction', cover='.product_coverBox > img')
PROFILES['中央公論社'] = PROFILES['中央公論新社']
PROFILES['角川書店'] = PROFILES['KADOKAWA']
PROFILES['朝日新聞社'] = PROFILES['朝日新聞出版']



PROFILES.update({
    '岩波書店': dict(host='www.iwanami.co.jp', path=r'/book/b[0-9]+\.html', encoding='utf-8',
        title='.pagetitle h1', description='#bookcontent > .wrap.cms', cover='#main > .image img, #main > .images .main .swiper-slide:first-child img'),
    '白水社': dict(host='www.hakusuisha.co.jp', path=r'/book/b[0-9]+\.html', encoding='utf-8',
        title='.titleWrap .left > h2', description='#content > .entry.cms', cover='.detailWrap .image > img'),
    '徳間書店': dict(host='www.tokuma.jp', path=r'/book/b[0-9]+\.html', encoding='utf-8',
        title='h1.titleType1', description='#bookSample'),
})
PROFILES['勁草書房'] = dict(host='www.keisoshobo.co.jp', path=r'/book/b[0-9]+\.html', encoding='utf-8',
    title='h1.titleType1', description='#bookSample', cover='.cover > a > img')
PROFILES['人文書院'] = dict(host='www.jimbunshoin.co.jp', path=r'/book/b[0-9]+\.html', encoding='utf-8',
    title='.pagetitle h1', description='#bookcontent > .wrap.cms', cover='.cover .images .main .swiper-slide:first-child img')

PROFILES.update({
    '草思社': dict(host='www.soshisha.com', path=r'/book_search/detail/[0-9_]+\.html', encoding='utf-8',
        title='.book-data .ttl', description='.book-data .sum', cover='#bookimg > img'),
    '未知谷': dict(host='michitani.com', path=r'/books/[^/]+/', encoding='utf-8',
        title='h1.book-title', description='.book-description > .entry-content', cover='.book-cover img'),
    'クオン': dict(host='cuon.jp', path=r'/book/new-korea/[0-9]+', encoding='utf-8',
        title='h2.entry-title', description='.entry-content-book-text > p:not([class])', cover='.entry-content-book-photo .photo img'),
    '藤原書店': dict(host='www.fujiwara-shoten-store.jp', path=r'/SHOP/[0-9]{13}\.html', encoding='utf-8',
        title='.itemOutline h1', description='p.bookExcerpt', cover='.itemThumb-main img.mainImg'),
})

PROFILES['福音館書店'] = dict(host='www.fukuinkan.co.jp', path=r'/book', encoding='utf-8',
    title='h1[class*="main-detail__title"]', description='p[class*="main-detail__desc"]')

ALTERNATE_PROFILES = {
    ('集英社', 'shinsho.shueisha.co.jp'): dict(host='shinsho.shueisha.co.jp', path=r'/kikan/[0-9]+-[a-z]/', encoding='utf-8',
        title='meta[property="og:title"]', description='.product_contents'),
    ('小学館', 'www.shogakukan.co.jp'): dict(host='www.shogakukan.co.jp', path=r'/books/[0-9]{8}', encoding='utf-8',
        title='#primary-title', description='#primary-synopsis', cover='#primary-cover', parser='shogakukan-inertia'),
    ('光文社', 'books.kobunsha.com'): dict(host='books.kobunsha.com', path=r'/book/b[0-9]+\.html', encoding='utf-8',
        title='.pagetitle h1', description='#bookcontent > .wrap.cms', cover='.cover .image img, .cover .images .main .swiper-slide:first-child img'),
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
        with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as response:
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
    except URLError as error:
        if isinstance(error, HTTPError):
            data = error.read()
            body_path.write_bytes(data)
            write_json(meta_path, dict(url=url, finalURL=error.url, status=error.code,
                contentType=error.headers.get('Content-Type', ''),
                fetchedAt=datetime.now(timezone.utc).isoformat(),
                sha256=hashlib.sha256(data).hexdigest()))
            raise ValueError('HTTP ' + str(error.code) + ': ' + url) from error
        if not isinstance(error.reason, ssl.SSLError):
            raise
        # System curl uses the OS TLS stack for hosts incompatible with Python's TLS.
        with tempfile.TemporaryDirectory() as directory:
            body = Path(directory) / 'body'
            completed = subprocess.run(['curl', '--silent', '--show-error', '--location',
                '--proto', '=https', '--proto-redir', '=https', '--max-time', '30',
                '--output', str(body), '--write-out', '%{json}', url],
                check=True, capture_output=True, text=True)
            info = json.loads(completed.stdout)
            require(info['http_code'] == 200, 'HTTP ' + str(info['http_code']) + ': ' + url)
            data = body.read_bytes()
        metadata = dict(url=url, finalURL=info['url_effective'], status=200,
            contentType=info['content_type'], fetchedAt=datetime.now(timezone.utc).isoformat(),
            sha256=hashlib.sha256(data).hexdigest(), transport='system-curl')
        body_path.write_bytes(data)
        write_json(meta_path, metadata)
        return data, metadata


def text(node):
    if node.name == 'meta':
        return node.get('content', '').strip()
    # Retain explicit publisher line breaks; ignore source-code indentation.
    fragment = BeautifulSoup(str(node), 'html.parser')
    for tag in fragment.select('script, style'):
        tag.decompose()
    for link in fragment.select('a'):
        if link.get_text(strip=True) in ('作品公式サイト', 'もっと見る'):
            link.decompose()
    for br in fragment.select('br'):
        br.insert_before('\n')
        br.unwrap()
    for block in fragment.select('p, div, section, li'):
        block.insert_before('\n\n')
        block.insert_after('\n\n')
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
    if publisher == 'クオン':
        values = [text(n) for n in soup.select('.entry-content-book-text > div') if re.fullmatch(r'[0-9-]{13,17}', text(n))]
        require(len(set(values)) == 1, 'Missing or ambiguous main product ISBN')
        return checked_isbn(values[0])
    if publisher == '藤原書店':
        values = re.findall(r'ISBN-13[：:]\s*([0-9-]+)', unique_value(soup, '.bookDetails'))
        require(len(values) == 1, 'Missing or ambiguous main product ISBN')
        return checked_isbn(values[0])
    if publisher in ('KADOKAWA', '角川書店'):
        return checked_isbn(unique_value(soup, 'dd.detail-isbn-text'))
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
            match = re.search(r'ISBN(?:コード)?[：:\s]*([0-9-]+)', text(node))
            if match:
                values.append(match.group(1))
    elif publisher in ('新潮社', 'みすず書房', '小学館', '三修社', '小鳥遊書房', '岩波書店', '白水社', '徳間書店', '光文社', '未知谷', '福音館書店', '勁草書房', '人文書院', '静山社'):
        values = []
        for label in soup.select('th,dt'):
            if text(label) == 'ISBN':
                value = label.find_next_sibling(['td','dd'])
                if value:
                    match = re.match(r'[0-9-]+', text(value))
                    if match:
                        values.append(match.group(0))
    else:
        # Only labeled ISBN text is evidence, never related-book links or the URL itself.
        values = re.findall(r'ISBN(?:コード)?[：:\s]*([0-9-]+)', soup.get_text(' ', strip=True))
    values = list(dict.fromkeys(checked_isbn(value) for value in values))
    require(len(values) == 1, 'Missing or ambiguous product ISBN')
    return values[0]


def shogakukan_primary_product(soup, product_url):
    nodes = soup.select('[data-page]')
    require(len(nodes) == 1, 'Missing or ambiguous publisher page data')
    page = json.loads(nodes[0]['data-page'])
    book = page.get('props', {}).get('book')
    require(isinstance(book, dict), 'Missing primary product data')
    require(urljoin(product_url, book.get('url', '')) == product_url, 'Primary product URL differs')
    values = [item['pivot']['promo_contents'] for item in book.get('promo_kbns', [])
              if item.get('promo_kbn_name') == '内容紹介(500字)' and item.get('pivot', {}).get('promo_contents')]
    require(len(set(values)) == 1, 'Missing or ambiguous full primary synopsis')
    # Protect literal Japanese angle-bracketed names before removing actual HTML tags.
    import html
    synopsis = re.sub(r'<([^A-Za-z/!][^>]*)>', lambda match: html.escape(match.group(0)), values[0])
    primary = BeautifulSoup('<div></div>', 'html.parser')
    for name, identifier, value in [('h1', 'primary-title', book.get('title')),
                                    ('dd', 'primary-isbn', book.get('isbn13_cd'))]:
        require(isinstance(value, str) and value, 'Missing primary product field')
        node = primary.new_tag(name, id=identifier)
        node.string = value
        primary.div.append(node)
    title = primary.find(id='primary-title')
    label = primary.new_tag('dt')
    label.string = 'ISBN'
    title.insert_after(label)
    description = primary.new_tag('div', id='primary-synopsis')
    description.append(BeautifulSoup(synopsis, 'html.parser'))
    primary.div.append(description)
    require(isinstance(book.get('image_url'), str) and book['image_url'], 'Missing main product cover URL')
    cover = primary.new_tag('img', id='primary-cover', src=urljoin(product_url, book['image_url']))
    primary.div.append(cover)
    return primary


def clean_synopsis(value, publisher, isbn):
    rules = read_json(Path(__file__).with_name('synopsis_boundaries.json'))
    rule = rules.get(isbn, {})
    if rule.get('start'):
        marker = rule['start']
        require(marker in value, 'Reviewed synopsis start missing')
        position = value.rfind(marker) if rule.get('startOccurrence') == 'last' else value.index(marker)
        value = value[position:]
    if rule.get('end'):
        require(rule['end'] in value, 'Reviewed synopsis end missing')
        value = value.split(rule['end'], 1)[0]
    if publisher == '東京創元社':
        value = value.split('◇編集部より', 1)[0]
        value = re.split(r'\n[＊*]第|\n[＊*]〈', value, maxsplit=1)[0]
    return value.strip()


def extract(book, entry, cache, offline):
    parts = https_url(entry['sourceURL'])
    profile = ALTERNATE_PROFILES.get((book['publisher'], parts.hostname), PROFILES.get(book['publisher']))
    require(profile is not None, 'Publisher profile is not implemented')
    require(parts.hostname == profile['host'] and re.fullmatch(profile['path'], parts.path),
            'URL is not an approved publisher product page')
    data, response = fetch(entry['sourceURL'], cache, offline)
    require(urlsplit(response['finalURL']).hostname == profile['host'], 'Redirect left publisher site')
    require(re.fullmatch(profile['path'], urlsplit(response['finalURL']).path), 'Redirect left product path')
    require('text/html' in response['contentType'], 'Product response is not HTML')
    soup = BeautifulSoup(data.decode(profile['encoding']), 'html.parser')
    if profile.get('parser') == 'shogakukan-inertia':
        soup = shogakukan_primary_product(soup, response['finalURL'])
    isbn = page_isbn(soup, book['publisher'])
    require(isbn == checked_isbn(book['isbn13']), 'Product ISBN differs from existing edition')
    title = unique_value(soup, profile['title'])
    require(normalized_title(title).startswith(normalized_title(entry.get('reviewedPageTitle', book['title']))), 'Product title mismatch')
    description = unique_value(soup, profile['description'])
    if book['publisher'] == '講談社' and 'あらすじ\n' in description:
        description = description.split('あらすじ\n', 1)[1].strip()
    # Tokyo Sogensha includes staff recommendations after the actual synopsis.
    if book['publisher'] == '東京創元社':
        description = description.split('◇編集部より', 1)[0].rstrip()
    description = clean_synopsis(description, book['publisher'], isbn)
    require(len(description) >= 20 and not (profile['description'].startswith('meta') and description.endswith(('…', '...'))),
            'Synopsis is missing or appears truncated')
    if profile.get('cover'):
        covers = list(dict.fromkeys(node.get(profile.get('coverAttribute', 'src'), '') for node in soup.select(profile['cover'])))
        require(len(covers) == 1 and covers[0], 'Missing or ambiguous main cover image')
        cover = urljoin(response['finalURL'], covers[0])
    else:
        cover = urljoin(response['finalURL'], unique_value(soup, 'meta[property="og:image"]'))
    # Some publishers emit same-host HTTP image URLs on their HTTPS pages.
    if cover.startswith('http://') and urlsplit(cover).hostname == parts.hostname:
        cover = 'https://' + cover[7:]
    https_url(cover)
    require(not re.search(r'no[_-]?image|no[_-]?img|now[_-]?printing|/00000\.', cover, re.I), 'Publisher has no cover artwork')
    image, image_response = fetch(cover, cache, offline)
    require(image_response['contentType'].startswith('image/'), 'Cover response is not an image')
    require(len(image) >= 1000, 'Cover image is suspiciously small')
    require(image.startswith((b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n', b'GIF8'))
            or (image.startswith(b'RIFF') and image[8:12] == b'WEBP'), 'Unrecognized image bytes')
    with Image.open(io.BytesIO(image)) as decoded:
        decoded.verify()
    with Image.open(io.BytesIO(image)) as decoded:
        require(decoded.width >= 100 and decoded.height >= 100, 'Cover dimensions too small')
        require(0.35 <= decoded.width / decoded.height <= 1.1, 'Image is not a portrait book cover')
        dimensions = [decoded.width, decoded.height]
    return {
        'sourceURL': entry['sourceURL'], 'coverImageURL': cover, 'bookDescription': description,
    }, {
        'verifiedISBN': isbn, 'pageTitle': title,
        'htmlFinalURL': response['finalURL'], 'htmlSHA256': response['sha256'], 'htmlFetchedAt': response['fetchedAt'],
        'coverFinalURL': image_response['finalURL'], 'coverFetchedAt': image_response['fetchedAt'], 'coverSHA256': image_response['sha256'], 'coverContentType': image_response['contentType'],
        'coverDimensions': dimensions, 'coverBytes': len(image), 'descriptionCharacters': len(description),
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
            except (ValueError, OSError, UnicodeError, subprocess.SubprocessError) as error:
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
        row.setdefault('changedFields', [])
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
    report['dependenciesSHA256'] = hashlib.sha256(Path(__file__).with_name('requirements.txt').read_bytes()).hexdigest()
    report['inputSHA256'] = hashlib.sha256(args.input.read_bytes()).hexdigest()
    report['manifestSHA256'] = hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    report['synopsisRulesSHA256'] = hashlib.sha256(Path(__file__).with_name('synopsis_boundaries.json').read_bytes()).hexdigest()
    report['extractorSHA256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    write_json(args.output, result)
    write_json(args.report, report)
    print(json.dumps(report['counts'], ensure_ascii=False))
    # Unresolved editions are explicit, expected outcomes. Extraction failures require attention.
    return 1 if report['counts']['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
