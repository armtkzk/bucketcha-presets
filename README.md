# Bucketcha Preset Shelves

Public HTTPS JSON for the Bucketcha app. The app reads the catalog with URLSession and retrieves an individual shelf only when selected. No API token is part of the app.

## Catalog

`catalog.json` contains only a `presets` array. Each item has `id`, `title`, `description`, `countries`, `url`, and `previewBooks`.

`previewBooks` is the first up to nine books, with only `id`, `title`, and optional `coverImageURL`. It lets the app render the same tiled thumbnail as a normal Shelf without downloading every shelf's full JSON. There is no single-cover thumbnail field.

Countries are uppercase ISO 3166-1 alpha-2 codes or `global`. The app shows all entries and prioritizes the person's selected region.

## Shelf

A shelf has only `id`, `title`, `language`, and `books`. `language` applies to every book in this shelf. Keep a preset in one book language; make a separate shelf for another language. Browsing country and app UI language are independent.

The `books` array defines the initial order. Each book requires `id`, `title`, `contributors`, and an HTTPS `sourceURL` pointing to an individual publisher, bookstore, or library book record. Search results, homepages, award pages, and human-verification pages are not individual book URLs.

Bibliographic field names match the app's Book model:

| JSON field | App Book field |
| --- | --- |
| `title` | `title` |
| `subtitle` | `subtitle` |
| `contributors` | `contributors` (name and role) |
| `authorBiography` | `authorBiography` |
| `publisher` | `publisher` |
| `isbn13`, `isbn10` | `isbn13`, `isbn10` |
| `publishedDate`, `pageCount` | `publishedDate`, `pageCount` |
| `edition`, `format` | `edition`, `format` |
| `bookDescription` | `bookDescription` |
| `genres` | `genres` |
| `coverImageURL` | `coverImageURL` |
| `sourceURL` | a BookSource entry |
| shelf `language` | `language` on each newly imported Book |

Contributor roles are `author`, `translator`, `editor`, `supervisor`, `illustrator`, and `other`. Omit unknown optional values. Do not copy information from a different edition or invent a publisher, subtitle, description, date, ISBN, or image. ISBNs must pass check-digit validation and must agree when both forms are provided. Missing images use the app's placeholder.

There are no `schemaVersion`, `version`, shelf-level `sources`, `categoryPath`, catalog `genres`, `bookCount`, `path`, award-specific fields, or per-book language fields. The schemas define the allowed shape directly. HTTP caching and the app's local cache timestamp handle freshness; stable IDs handle identity. Existing IDs remain unchanged even if their spelling contains a year.

## Publishing and validation

Edit the catalog and shelf in the same change. Keep id/title and previewBooks consistent. `url` is the complete HTTPS URL of the shelf JSON in this repository's `presets/` directory; it is distinct from a book's sourceURL. Counts are computed from books after loading, never maintained in the catalog. The app does not fetch every shelf merely to show a count on the initial list.

Install `jsonschema`, then run `python scripts/validate.py`. Unknown properties, invalid paths and URLs, duplicate IDs, inconsistent previews, and invalid ISBNs are rejected. Review the underlying book records before adding bibliographic information or images.

Existing imported shelves belong to the user and are not automatically updated. The app can still read previous remote/cache formats through a read-only adapter. New JSON uses only the shape described here.

The example has 21 matching Open Library book-record URLs and 18 inspected cover images. Three covers were omitted because they represented audio or other-language editions. The authoring evidence lives in `sources/verification.json`, outside the app's catalog and shelf payloads. Some Open Library pages may ask for human verification when visited; the book URLs remain the canonical individual record URLs.
