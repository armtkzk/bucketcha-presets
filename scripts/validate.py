from pathlib import Path
import json
import re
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
    return prefix + str((-sum(int(c) * (1 if i % 2 == 0 else 3) for i,c in enumerate(prefix))) % 10)

validator = Draft202012Validator(read(ROOT / 'schemas/shelf.schema.json'), format_checker=FormatChecker())
files = sorted((ROOT / 'presets').rglob('*.json'))
ids = []
book_total = 0
for path in files:
    require(not path.is_symlink(), 'Symlink presets are not supported')
    parts = path.relative_to(ROOT / 'presets').parts
    require(len(parts) == 3, 'Use presets/COUNTRY/Genre/Preset Name.json')
    require(re.fullmatch(r'[A-Z]{2}|global', parts[0]), 'Use ISO alpha-2 or global')
    for part in parts[1:]:
        require(part and not part.startswith('.') and part == part.strip() and not any(c in part for c in '%\\?#:') and not any(ord(c) < 32 for c in part), 'Invalid folder or filename')
    shelf = read(path)
    validator.validate(shelf)
    ids.append(shelf['id'])
    books = shelf['books']
    book_total += len(books)
    unique([b['id'] for b in books], 'Duplicate book IDs')
    for book in books:
        for key in ('sourceURL', 'coverImageURL'):
            if book[key] is not None: https(book[key])
        values = [isbn13(book[key]) for key in ('isbn10', 'isbn13') if book[key] is not None]
        require(len(set(values)) <= 1, 'Conflicting ISBNs')
unique(ids, 'Duplicate preset IDs')
print(f'Validated {len(files)} preset(s), {book_total} book(s).')
