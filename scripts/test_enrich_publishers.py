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


class ExpandedPublisherRulesTests(unittest.TestCase):
    def test_malformed_br_retains_all_synopsis_text(self):
        soup = maintenance.BeautifulSoup('<p>前半<br>後半<br/>結末</br></p>', 'html.parser')
        self.assertEqual(maintenance.text(soup.p), '前半\n後半\n結末')

    def test_tsogen_content_selector_excludes_table_of_contents(self):
        soup = maintenance.BeautifulSoup(
            '<div class="detailBox"><p><img alt="内容紹介"></p><p class="textM">内容紹介本文</p></div>'
            '<div class="detailBox"><p><img alt="目次"></p><p class="textM">第一章</p></div>',
            'html.parser')
        self.assertEqual(maintenance.unique_value(soup, maintenance.PROFILES['東京創元社']['description']),
                         '内容紹介本文')

    def test_shinchosha_isbn_ignores_related_books(self):
        soup = maintenance.BeautifulSoup(
            '<table><tr><th>ISBN</th><td>978-4-10-590019-9</td></tr></table>'
            '<a href="/book/590089/">9784105900892</a>', 'html.parser')
        self.assertEqual(maintenance.page_isbn(soup, '新潮社'), '9784105900199')

    def test_sanshusha_isbn_ignores_c_code(self):
        soup = maintenance.BeautifulSoup('<dl><dt>ISBN</dt><dd>978-4-384-04350-1 C0097</dd></dl>', 'html.parser')
        self.assertEqual(maintenance.page_isbn(soup, '三修社'), '9784384043501')

    def test_missing_reviewed_boundary_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'start missing'):
            maintenance.clean_synopsis('出版社が内容紹介を差し替えた', '講談社', '9784063192391')

    def test_reviewed_boundary_excludes_other_volume_description(self):
        result = maintenance.clean_synopsis(
            '全国大会決勝トーナメントの紹介。\nまだ“情熱”って言葉さえ知らない、小学校６年生の千早。',
            '講談社', '9784063192391')
        self.assertEqual(result, 'まだ“情熱”って言葉さえ知らない、小学校６年生の千早。')

    def test_tsogen_rankings_and_recommendations_are_excluded(self):
        self.assertEqual(maintenance.clean_synopsis('あらすじ全文。\n＊第１位ランキング',
            '東京創元社', '9784488013363'), 'あらすじ全文。')

    def test_explicit_title_alias_does_not_relax_isbn_check(self):
        book = {'id':'book', 'publisher':'新潮社', 'title':'大地 1', 'isbn13':'9784102099018'}
        entry = {'sourceURL':'https://www.shinchosha.co.jp/book/209901/', 'reviewedPageTitle':'大地〔一〕'}
        html = b'<table><tr><th>ISBN</th><td>9784105900199</td></tr></table>'
        response = dict(finalURL=entry['sourceURL'], contentType='text/html')
        with patch.object(maintenance, 'fetch', return_value=(html, response)):
            with self.assertRaisesRegex(ValueError, 'ISBN differs'):
                maintenance.extract(book, entry, Path('.'), True)


class CoverValidationTests(unittest.TestCase):
    setUp = PublisherExtractionTests.setUp
    response = PublisherExtractionTests.response

    def test_placeholder_is_rejected_even_if_a_valid_image_is_available(self):
        html, response = self.response()
        html += b'<meta property="og:image" content="https://example.org/noimage.jpg">'
        with patch.object(maintenance, 'fetch', return_value=(html, response)):
            with self.assertRaisesRegex(ValueError, 'no cover artwork'):
                maintenance.extract(self.book, self.entry, Path('.'), True)

    def test_landscape_social_card_is_rejected_after_decoding(self):
        import io
        buffer = io.BytesIO()
        maintenance.Image.new('RGB', (1200, 630), 'white').save(buffer, format='JPEG')
        html, response = self.response()
        response.update(sha256='html', fetchedAt='2026-12-14')
        html += b'<meta property="og:image" content="https://example.org/social.jpg">'
        image_response = dict(contentType='image/jpeg', sha256='image')
        with patch.object(maintenance, 'fetch', side_effect=[(html, response), (buffer.getvalue(), image_response)]):
            with self.assertRaisesRegex(ValueError, 'portrait book cover'):
                maintenance.extract(self.book, self.entry, Path('.'), True)

    def test_block_paragraphs_remain_separate(self):
        soup = maintenance.BeautifulSoup('<div><p>第一段落</p><p>第二段落</p></div>', 'html.parser')
        self.assertEqual(maintenance.text(soup.div), '第一段落\n\n第二段落')


class RetryPublisherRulesTests(unittest.TestCase):
    def test_inertia_uses_primary_product_and_full_synopsis(self):
        import html
        url = 'https://www.shogakukan.co.jp/books/09167041'
        book = dict(url='/books/09167041', title='バルバラ異界 1', isbn13_cd='9784091670410',
                    image_url='/primary.jpg', promo_kbns=[
                        dict(promo_kbn_name='内容紹介(500字)', pivot=dict(promo_contents='夢の島<バルバラ>の物語。')),
                        dict(promo_kbn_name='短縮紹介', pivot=dict(promo_contents='短縮版'))])
        data = dict(props=dict(book=book, zenkan_books=[dict(isbn13_cd='9784091670427', image_url='/other.jpg')]))
        soup = maintenance.BeautifulSoup('<div data-page="' + html.escape(json.dumps(data), quote=True) + '"></div>', 'html.parser')
        primary = maintenance.shogakukan_primary_product(soup, url)
        self.assertEqual(maintenance.page_isbn(primary, '小学館'), '9784091670410')
        self.assertEqual(maintenance.unique_value(primary, '#primary-synopsis'), '夢の島<バルバラ>の物語。')
        self.assertEqual(primary.img['src'], 'https://www.shogakukan.co.jp/primary.jpg')
        with self.assertRaisesRegex(ValueError, 'URL differs'):
            maintenance.shogakukan_primary_product(soup, url + '9')

    def test_isbn_search_input_is_not_primary_isbn(self):
        soup = maintenance.BeautifulSoup('<dl><dt>ISBN</dt><dd><input name="isbn"></dd></dl>'
            '<dl><dt>ISBN</dt><dd>9784003277010</dd></dl><a>9784003277027</a>', 'html.parser')
        self.assertEqual(maintenance.page_isbn(soup, '岩波書店'), '9784003277010')

    def test_hakusui_cover_excludes_zoom_icon(self):
        soup = maintenance.BeautifulSoup('<div class="detailWrap"><div class="image">'
            '<img src="cover.jpg"><a><img src="zoom.png"></a></div></div>', 'html.parser')
        nodes = soup.select(maintenance.PROFILES['白水社']['cover'])
        self.assertEqual([n['src'] for n in nodes], ['cover.jpg'])

    def test_reviewed_boundaries_exclude_biography_and_recommendations(self):
        for isbn, text, expected in [
            ('9784560072172', '物語の紹介。\n［目次］\n序文', '物語の紹介。'),
            ('9784560090329', '旅の紹介。\n［著者略歴］\n経歴', '旅の紹介。'),
            ('9784000014083', '愛の物語。\n■ 書店員さんからの反響\n推薦', '愛の物語。')]:
            self.assertEqual(maintenance.clean_synopsis(text, '', isbn), expected)


if __name__ == '__main__':
    unittest.main()
