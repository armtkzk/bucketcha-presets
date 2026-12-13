from pathlib import Path
import json
from urllib.parse import urlsplit
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def require(condition, message):
    if not condition: raise ValueError(message)
def unique(values, message): require(len(values) == len(set(values)), message)
def https(value):
    url = urlsplit(value)
    require(url.scheme == 'https' and bool(url.hostname) and not url.username and not url.password, 'Invalid HTTPS URL')
def isbn13(value):
    if len(value) == 13:
        require(value.startswith(('978', '979')) and value.isascii() and value.isdigit(), 'Invalid ISBN-13')
        require(sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(value)) % 10 == 0, 'Invalid ISBN-13 check digit')
        return value
    require(len(value) == 10 and value[:9].isascii() and value[:9].isdigit() and (value[-1].isdigit() or value[-1] == 'X'), 'Invalid ISBN-10')
    require(sum((10-i) * (10 if c == 'X' else int(c)) for i,c in enumerate(value)) % 11 == 0, 'Invalid ISBN-10 check digit')
    prefix = '978' + value[:9]
    digit = (10 - sum(int(c) * (1 if i % 2 == 0 else 3) for i,c in enumerate(prefix)) % 10) % 10
    return prefix + str(digit)

catalog = read(ROOT / 'catalog.json')
Draft202012Validator(read(ROOT / 'schemas/catalog.schema.json'), format_checker=FormatChecker()).validate(catalog)
validator = Draft202012Validator(read(ROOT / 'schemas/shelf.schema.json'), format_checker=FormatChecker())
entries = catalog['presets']
unique([e['id'] for e in entries], 'Duplicate preset IDs')
unique([e['url'] for e in entries], 'Duplicate preset URLs')
book_total = 0
for entry in entries:
    address = urlsplit(entry['url'])
    require(address.scheme == 'https' and address.hostname == 'raw.githubusercontent.com' and address.path.startswith('/armtkzk/bucketcha-presets/main/presets/'), 'Unexpected preset URL')
    path = (ROOT / address.path.removeprefix('/armtkzk/bucketcha-presets/main/')).resolve()
    require(path.is_relative_to((ROOT / 'presets').resolve()), 'Invalid preset path')
    shelf = read(path)
    validator.validate(shelf)
    for key in ('id', 'title'): require(shelf[key] == entry[key], 'Catalog mismatch: ' + key)
    books = shelf['books']
    book_total += len(books)
    unique([b['id'] for b in books], 'Duplicate book IDs')
    previews = [{key: book[key] for key in ('id', 'title', 'coverImageURL') if key in book} for book in books[:9]]
    require(entry['previewBooks'] == previews, 'Preview books do not match the first books')
    for book in books:
        if book['sourceURL'] is not None: https(book['sourceURL'])
        if book['coverImageURL'] is not None: https(book['coverImageURL'])
        values = [isbn13(book[key]) for key in ('isbn10', 'isbn13') if book[key] is not None]
        require(len(set(values)) <= 1, 'Conflicting ISBNs')
print(f"Validated {len(entries)} preset(s), {book_total} book(s).")
