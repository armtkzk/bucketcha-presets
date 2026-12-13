# Bucketcha Preset Shelves

Add or edit **one JSON file per preset**. There is no catalog to maintain.

## Location

All preset JSON files live directly in `presets/`, without country or genre subfolders.

```
presets/
  Edgar Awards Best Novel 2000-2020.json
```

For example, a future Japanese-market Nobel collection would be `presets/ノーベル文学賞（日本市場）.json`, with `region: "JP"` inside that JSON. A US-market collection can be a separate file with `region: "US"`. These Nobel files are examples, not supplied collections.

Use a readable filename: the app displays it without `.json`. Spaces and Unicode are supported. Do not use `%`, `\`, `?`, `#`, `:`, control characters, leading dots, or surrounding whitespace.

The app shows a flat list of filenames. It fetches GitHub directory metadata through the public Git Trees API without authentication using URLSession. No book JSON or images are downloaded for the list. Selecting a preset loads just that file and displays its books as a grid. The region field identifies the target sales market, independently of the book language and app display language. There is no country or genre navigation or setting.

The directory and selected files are cached for 24 hours, with pull-to-refresh and offline fallback. GitHub applies an unauthenticated API request limit; cached browsing makes no additional API calls.

## One shelf file

Each shelf has `id`, `title`, `description`, `region`, and ordered `books`. Keep `id` stable even when renaming or moving a file. The app uses the filename for the list; the JSON title for the opened shelf and imported Shelf. Edit the description here, alongside the books. Use null if no description is established.

Every book has the same flat fields:

| Field | Value |
| --- | --- |
| `id`, `title` | Stable ID and title, required nonempty strings |
| `author`, `subtitle`, `authorBiography` | Text or null |
| `publisher`, `isbn13`, `isbn10`, `publishedDate` | Text or null |
| `pageCount` | Positive integer or null |
| `edition`, `format`, `bookDescription` | Text or null |
| `genres` | Array of strings or null; optional book metadata, not browsing folders |
| `coverImageURL`, `sourceURL` | HTTPS URL or null |

Keep all fields present. Missing values use JSON `null`, never invented data or empty strings. ISBNs must pass check-digit validation; ISBN-10 and ISBN-13 must describe the same edition. Publisher, publication date, source URL and image must match that edition. Date precision may be YYYY, YYYY-MM, or YYYY-MM-DD. Region is specified once per shelf using ISO 3166-1 alpha-2 uppercase country or territory codes. Select editions intended for that market.

Copy the Edgar sample directly into `presets/` under a new filename, then edit the shelf and book IDs, region, description, and metadata. Commit the file to main. No catalog edit, generated list, app update, or extra folder levels are needed. Pull to refresh in the app after publishing; GitHub caches may take several minutes to propagate.

## Import behavior

Tapping a book opens read-only details without saving it. Add to My Shelves creates a normal Shelf and preserves book order. Repeated additions reuse unambiguous existing ISBN matches (or the same preset book ID when ISBN is absent), and recreate missing books. There is no Already Added flag or restriction. Existing user edits and shelves are preserved, and imported shelves do not synchronize with GitHub.

## Validation

Install `jsonschema`, then run `python scripts/validate.py`. This checks flat placement, IDs, explicit nulls, fields, URLs and ISBNs. Edition research remains in `sources/edition-verification.json`, outside app payloads.
