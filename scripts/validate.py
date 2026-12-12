from pathlib import Path
import json
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def require(condition, message):
    if not condition:
        raise ValueError(message)

def unique(values, message):
    require(len(values) == len(set(values)), message)

catalog = read(ROOT / "catalog.json")
Draft202012Validator(read(ROOT / "schemas/catalog.schema.json")).validate(catalog)
validator = Draft202012Validator(read(ROOT / "schemas/shelf.schema.json"))
entries = catalog["presets"]
unique([e["id"] for e in entries], "Duplicate preset IDs")
unique([e["path"] for e in entries], "Duplicate preset paths")
for entry in entries:
    path = (ROOT / entry["path"]).resolve()
    require(path.is_relative_to((ROOT / "presets").resolve()), "Invalid preset path")
    shelf = read(path)
    validator.validate(shelf)
    for key in ("id", "title", "version"):
        require(shelf[key] == entry[key], f"Catalog mismatch: {key}")
    books = shelf["books"]
    require(len(books) == entry["bookCount"], "Incorrect bookCount")
    unique([b["id"] for b in books], "Duplicate book IDs")
    if "award" in shelf:
        award = shelf["award"]
        require(award["startYear"] <= award["endYear"], "Invalid award year range")
        require(all(award["startYear"] <= b.get("awardYear", 0) <= award["endYear"] for b in books), "Award year outside range or missing")
    for book in books:
        if "isbn13" in book:
            isbn = book["isbn13"]
            require(sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(isbn)) % 10 == 0, "Invalid ISBN-13 check digit")
    if entry["id"] == "us.edgar.best-novel.2000-2020":
        require([b["awardYear"] for b in books] == list(range(2000, 2021)), "Missing or unordered Edgar winner year")
print(f"Validated {len(entries)} preset(s), {sum(e['bookCount'] for e in entries)} book(s).")
