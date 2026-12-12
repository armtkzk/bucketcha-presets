# Bucketcha! Preset Shelves

Public, read-only preset data for the Bucketcha! app. This is a starter repository, not an app implementation.

## Contract (v1)

- Fetch `catalog.json` first. It is the only discovery entry point. Resolve `path` relative to the catalog URL; never infer categories from the directory tree. Only allow paths inside this repository's `presets/` directory.
- `countries` lists browsing regions (uppercase ISO 3166-1 alpha-2 codes, or `global` for worldwide). The sample uses the award's home country, not author nationality, book language, or edition availability. Show entries matching the selected region or `global`. `categoryPath` is an ordered display hierarchy of arbitrary depth; `genres` are independent, multi-valued tags. Labels are English.
- `id` is immutable even when a file moves or its title changes. Book IDs are stable within a preset; they are not global work or edition identifiers. `version` increments for data changes; `schemaVersion` changes only for incompatible format changes. Keep the catalog and shelf version in sync. `books` array order is the intended initial shelf order.
- Do not add an API token to the iOS app. Read public HTTPS JSON, cache the last validated copy, and keep previously imported shelves independent of remote changes. Reject unsupported schema versions, path traversal, unexpected hosts, and invalid data before importing.
- When importing, create a normal editable Shelf and merge only confidently matching books. Keep existing user notes, tags, cover and ordering intact. Do not use a preset-local book ID as an app UUID. Store the imported preset ID/version locally if duplicate-import prevention is needed.
- Optional edition data (`isbn13`, `publisher`, `subtitle`, `coverURL`, `sourceURL`) must be verified before adding. Omit unknown fields. No cover images, descriptions, or ISBNs are bundled in this example. `awardYear` is not publication year.

## Sample

Edgar Awards, Best Novel winners only, inclusive 2000–2020 (21 books), English work titles. Source: [Mystery Writers of America, All Winners](https://edgarawards.com/all-winners/) (pages 2–5). Other award categories, nominees and translated editions are excluded. Titles, author names and award years are factual bibliographic data; review source/edition rights before adding copyrighted cover images or descriptions. No license for third-party content is asserted.

## Validate

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install jsonschema
python scripts/validate.py
```

Add or move a preset by updating `catalog.json` and its JSON file in the same commit, then run validation. Publish only files intended to be public.
