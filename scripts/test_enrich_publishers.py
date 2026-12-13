import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import enrich_publishers as maintenance


class PublisherExtractionTests(unittest.TestCase):
    def setUp(self):
        self.book = {'id': 'book', 'title': '解錠師', 'publisher': '早川書房',
                     'isbn13': '9784150018542', 'sourceURL': 'https://example.org/original',
                     'coverImageURL': None, 'bookDescription': None}
        self.entry = {'id': 'book', 'isbn13': self.book['isbn13'],
                      'sourceURL': 'https://www.hayakawa-online.co.jp/shop/g/g0000211854/',
                      'note': 'Reviewed publisher page'}

    def response(self, isbn='9784150018542', title='解錠師', duplicate=False):
        html = ('<h1 class="block-goods-name--text">' + title + '</h1>'
                '<dd id="spec_isbn">' + isbn + '</dd>'
                '<div class="block-goods-summary"><div class="block-goods-comment2">'
                + 'これは出版社の商品ページに記載された内容紹介です。' * 3 + '</div>'
                + ('<div class="block-goods-comment2">別の内容紹介です。</div>' if duplicate else '')
                + '</div>')
        return html.encode(), {'finalURL': self.entry['sourceURL'], 'contentType': 'text/html'}

    def test_rejects_a_different_edition_even_with_the_same_title(self):
        with patch.object(maintenance, 'fetch', return_value=self.response(isbn='9784151718540')):
            with self.assertRaisesRegex(ValueError, 'ISBN differs'):
                maintenance.extract(self.book, self.entry, Path('.'), True)

    def test_rejects_wrong_title(self):
        with patch.object(maintenance, 'fetch', return_value=self.response(title='別の本')):
            with self.assertRaisesRegex(ValueError, 'title mismatch'):
                maintenance.extract(self.book, self.entry, Path('.'), True)

    def test_rejects_ambiguous_synopsis_instead_of_choosing_one(self):
        with patch.object(maintenance, 'fetch', return_value=self.response(duplicate=True)):
            with self.assertRaisesRegex(ValueError, 'ambiguous field'):
                maintenance.extract(self.book, self.entry, Path('.'), True)

    def test_failed_extraction_preserves_original_fields(self):
        original = {'id': 'shelf', 'books': [copy.deepcopy(self.book)]}
        manifest = {'shelfID': 'shelf', 'books': [self.entry]}
        with patch.object(maintenance, 'fetch', return_value=self.response(isbn='9784151718540')):
            result, report = maintenance.enrich(original, manifest, Path('.'), True)
        self.assertEqual(result, original)
        self.assertEqual(report['counts']['failed'], 1)

    def test_source_only_exception_cannot_hide_wrong_edition(self):
        original = {'id': 'shelf', 'books': [copy.deepcopy(self.book)]}
        entry = dict(self.entry, verifiedSourceOnly=True, evidenceURL=self.entry['sourceURL'])
        with patch.object(maintenance, 'extract', side_effect=ValueError('Product ISBN differs from existing edition')):
            result, report = maintenance.enrich(original, {'shelfID': 'shelf', 'books': [entry]}, Path('.'), True)
        self.assertEqual(result, original)
        self.assertEqual(report['counts']['failed'], 1)

    def test_rejects_modified_cache_bytes(self):
        url = self.entry['sourceURL']
        key = hashlib.sha256(url.encode()).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            (cache / (key + '.bin')).write_bytes(b'changed')
            (cache / (key + '.json')).write_text(json.dumps({
                'url': url, 'status': 200, 'sha256': hashlib.sha256(b'original').hexdigest()}))
            with self.assertRaisesRegex(ValueError, 'Cache hash mismatch'):
                maintenance.fetch(url, cache, True)


if __name__ == '__main__':
    unittest.main()
