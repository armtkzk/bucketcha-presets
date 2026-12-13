# Bucketcha Preset Shelves

The app reads `catalog.json` with URLSession. It loads a shelf's full JSON only when selected. No API token is used.

## Catalog

Each entry has `id`, `title`, `description`, `countries`, `url`, and `previewBooks`. Countries are ISO alpha-2 codes or `global`. The selected country affects ordering; all presets remain visible.

`url` points directly to the shelf JSON in this repository. `previewBooks` contains the first up to nine books with only `id`, `title`, and nullable `coverImageURL`, for the tiled shelf thumbnail. Counts come from the loaded books array.

## Shelf and books

A shelf has `id`, `title`, `language`, and ordered `books`. Language is specified once for the shelf.

Every book uses the same flat fields:

| Field | Value |
| --- | --- |
| `id`, `title` | Stable ID and title, required nonempty strings |
| `author`, `subtitle`, `authorBiography` | Text or null |
| `publisher`, `isbn13`, `isbn10`, `publishedDate` | Text or null |
| `pageCount` | Positive integer or null |
| `edition`, `format`, `bookDescription` | Text or null |
| `genres` | Array of strings or null |
| `coverImageURL`, `sourceURL` | HTTPS URL or null |

Keep all fields present. Use JSON `null` for values not established; do not use empty strings, invented values, or placeholder URLs. `author` is direct text, with no contributor/role objects. The app maps this text to its existing library author field when displaying or importing a book.

ISBNs must pass check-digit validation; ISBN-10 and ISBN-13 must refer to the same edition. Publisher, date, image, and source URL must match that edition. `publishedDate` preserves source precision: YYYY, YYYY-MM, or YYYY-MM-DD. Award years are not publication dates. Missing images use the app's placeholder.

The sample contains 21 English editions with author, publisher, ISBN, and publication date. Four subtitles are established; 17 are null. Edition evidence is in `sources/edition-verification.json`, outside the app payloads.

There are no version fields, contributor objects, category paths, catalog genres, handwritten counts, relative paths, award metadata, shelf source lists, or per-book language fields. The app reads one format defined by the schemas.

## Import behavior

Tapping a book opens its read-only details before import, without modifying the library. Adding creates an ordinary Shelf. There is no stored added flag or Already Added restriction. Repeated additions reuse unambiguous existing ISBN matches, or the same preset book ID when there is no ISBN; missing books are created again. User edits and existing shelf order are preserved. Imported shelves do not synchronize with GitHub.

## Validation

Install `jsonschema`, then run `python scripts/validate.py`. Publish catalog, shelf JSON, and schemas together. Review source records before adding metadata. The earlier work-level investigation remains in `sources/verification.json`; current edition evidence is in `sources/edition-verification.json`.
