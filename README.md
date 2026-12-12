# Bucketcha Preset Shelves — contract v2

Public HTTPS JSON read with URLSession. No API token is part of the app.

## Catalog

`catalog.json` is the only discovery endpoint. `schemaVersion` is 2. Each entry contains stable `id`, `title`, `description`, `countries`, `categoryPath`, `genres`, positive `version`, `bookCount`, and a repository-relative `path`. Optional `thumbnailURL` supplies the grid image without fetching book JSON. Images must be verified HTTPS URLs; omit unknown images rather than fabricating a URL.

Countries are uppercase ISO 3166-1 alpha-2 or `global`. Category paths are arbitrary-depth display metadata, independent of genres and physical file locations. The current app shows all entries and prioritizes the selected region. The app does not require people to drill through these classifications.

## Shelf

A shelf contains `schemaVersion: 2`, stable `id`, positive `version`, `title`, generic attribution `sources`, and an ordered `books` array. Catalog id/version/bookCount must match. Array order is the initial shelf order; no category-specific sorting is performed.

Each book requires:

- `id`: immutable within this preset, never an app UUID.
- `title`: actual book title.
- `contributors`: names and roles (`author`, `translator`, `editor`, `supervisor`, `illustrator`, `other`).
- `language`: language of the represented book; independent of browsing country.
- `sourceURL`: HTTPS link to an individual publisher/bookshop/library book record. Award result pages, search results, homepages and challenge/redirect URLs are not individual book URLs.

Optional bibliographic fields map directly to the app's Book model: `subtitle`, `publisher`, `isbn13`, `isbn10`, `publishedDate`, `pageCount`, `edition`, `format`, `description`, `genres`, and `coverURL`. Omit unknown values. ISBNs must pass check-digit validation and must agree if both forms are supplied. Cover URLs must resolve to a real image; missing-image placeholders are not covers.

`award` and `awardYear` are not supported. Curatorial context belongs in the catalog description, and order belongs in the array. Do not create an award year, ranking, event, or other collection-specific field in book records. Opaque existing IDs remain stable even if their original spelling contains a year.

The schemas reject unknown properties. Before publishing, verify bibliographic identity and URLs against the source, then run `python scripts/validate.py` after installing `jsonschema`. Both JSON endpoints and schemas must change together. Increment `version` when content changes; increment `schemaVersion` only for incompatible format changes.

## Migration

The current app accepts v2 and can still read old v1 remote/cache snapshots. Legacy event metadata is discarded by the adapter and never becomes part of the new model or UI. New authoring and the schemas use v2 only. Existing imported shelves remain independent and are not rewritten, enriched or synchronized by this migration. Delete/re-add only when the user explicitly wants a new copy.

The sample's source URLs come from Open Library records with matching title and author and an English-language representation; its image URLs use cover IDs supplied by those records. These are bibliographic records, not a claim that a particular edition won an award. No ISBN, edition or publication date is inferred from an award year. See `sources/verification.json` for the source records used during migration. Open Library may require human verification when opening some pages.
