# Bucketcha Preset Shelves

Add or edit **one JSON file per preset**. There is no catalog to maintain.

## Location

```
presets/
  US/
    Mystery/
      Edgar Awards Best Novel 2000-2020.json
  global/
    Literature/
      Nobel Prize in Literature.json  (example location; not yet supplied)
```

The layout is exactly `presets/COUNTRY/Genre/Preset Name.json`.

- Country: ISO 3166-1 alpha-2 (for example US, JP), or `global` for Worldwide.
- Genre: a readable English folder name, for example Mystery or Literature.
- Filename: the readable name shown in the list, ending in `.json`. Spaces and Unicode are supported. Do not use `%`, `\`, `?`, `#`, `:`, control characters, leading dots, or surrounding whitespace.

The app shows Country → Genre → filenames as standard lists. Until a preset is selected, it downloads only directory metadata, with no book JSON or images. It uses GitHub's public Git Trees API without authentication through URLSession. The directory and selected shelf JSON are cached for 24 hours and support pull-to-refresh and offline fallback. GitHub applies an unauthenticated request limit; cached browsing needs no further API calls.

Selecting a file downloads that one JSON and displays its book covers as a grid. Country and genre come from folders, so do not duplicate them inside JSON. Display language, browsing country, and the shelf's book language are independent.

## One shelf file

Each shelf has `id`, `title`, `description`, `language`, and ordered `books`. Keep `id` stable even when renaming or moving a file. The app uses the filename for the list; the JSON title for the opened shelf and imported Shelf. Edit the description here, alongside the books. Use null if no description is established.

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

Keep all fields present. Missing values use JSON `null`, never invented data or empty strings. ISBNs must pass check-digit validation; ISBN-10 and ISBN-13 must describe the same edition. Publisher, publication date, source URL and image must match that edition. Date precision may be YYYY, YYYY-MM, or YYYY-MM-DD. Language is specified once per shelf.

Copy the Edgar sample to the desired country and genre folder, then edit the shelf and book IDs and metadata. Commit the file to main. No catalog edit, generated list, app update, or extra folder levels are needed. Pull to refresh in the app after publishing; GitHub caches may take several minutes to propagate.

## Import behavior

Tapping a book opens read-only details without saving it. Add to My Shelves creates a normal Shelf and preserves book order. Repeated additions reuse unambiguous existing ISBN matches (or the same preset book ID when ISBN is absent), and recreate missing books. There is no Already Added flag or restriction. Existing user edits and shelves are preserved, and imported shelves do not synchronize with GitHub.

## Validation

Install `jsonschema`, then run `python scripts/validate.py`. This checks folder depth, IDs, explicit nulls, fields, URLs and ISBNs. Edition research remains in `sources/edition-verification.json`, outside app payloads.
