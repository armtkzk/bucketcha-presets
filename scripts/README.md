# Publisher metadata maintenance

Codex researches the publisher product URL for each **existing ISBN/edition**, then records that decision in a shelf-specific `sources/*-publishers.json`. The Python extractor does not use an LLM, summarize text, search for replacement editions, or write to GitHub.

The batch updates only `sourceURL`, `coverImageURL`, and `bookDescription`. All other metadata, shelf IDs, book IDs and book order remain unchanged. Unsupported/missing/ambiguous pages are retained as explicit unresolved or failed entries. It never silently uses a retailer, a different edition, or an unrelated image.

## Run

Python 3.9 or later:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python enrich_publishers.py \
  --input /path/to/original-shelf.json \
  --manifest edgar-publishers.json \
  --output /path/to/updated-shelf.json \
  --report /path/to/report.json \
  --cache /path/to/publisher-cache
```

In the presets repository these maintenance files live in `scripts/` (extractor, requirements, this README) and `sources/` (manifest/report). Adjust the command accordingly.

Keep the original input as a baseline until the diff is reviewed. Each successful page and image fetch records its original URL, final URL, content type, timestamp and SHA-256 beside the original bytes. Repeat with `--offline` and the same cache to reproduce extraction without a changing website. To refresh a response, use a new cache directory; cached HTTP failures are also retained. Failed extractions cause exit status 1; known unresolved editions and a reviewed source-only update do not.

Run the validation tests with:

```sh
.venv/bin/python -m unittest discover -s . -p 'test_enrich_publishers.py'
```

## Extraction rules and verification

- Publisher host and product URL path must match an explicit profile.
- The product's labeled ISBN must pass its check digit and equal the existing ISBN. Related-book links are not ISBN evidence.
- The product title must match the existing title after punctuation normalization.
- Covers are taken from the product page's `og:image`, or Tokyo Sogensha's actual main cover image. No image URLs are invented. Images must return HTTP 200 with an image MIME type and recognizable image bytes.
- Descriptions are copied from a fixed HTML location. HTML is removed while explicit line breaks are retained. Tokyo Sogensha's separate staff recommendations are excluded.
- Title, ISBN and cover selectors follow the app's `DomainExtractionRules.json` where applicable. The standalone batch adds current synopsis selectors, Tokyo Sogensha support, and the current Bungeishunju `book-introduction__note` class. It does not depend on Foundation Models or modify the app.
- Only an explicitly Codex-verified Shueisha source URL may be saved when that publisher returns HTTP 503. Cover and description are preserved in that case. ISBN/title validation failures cannot trigger this exception.

## Edgar shelf result

16 books have extracted/verified covers and descriptions; one Shueisha book has only its source corrected because direct HTML retrieval returns HTTP 503. Nine earlier Hayakawa print editions could not be located on the current publisher site and retain their original values. See `edgar-enrichment-report.json` for per-book status and extraction evidence.

Validation: six rejection/integrity tests pass; repeated offline extraction produces byte-identical JSON and reports. The app's production `PresetValidation.shelf` decoder accepted the updated payload in Xcode (26 books, 16 covers, 16 descriptions). All 16 downloaded images were decoded and visually checked. Nine source URLs changed; all IDs, ISBNs, remaining metadata and book order were preserved.

The missing editions are: ボトムズ, サイレント・ジョー, 甦る男, カリフォルニア・ガール, 市民ヴィンス, イスタンブールの群狼, ブルー・ヘヴン, 地中の記憶, 晩夏の墜落. Publisher full-title/partial-title searches were checked; for some later titles only an ebook or a different paperback edition is available. No edition substitutions were made.

Commit only the reviewed payload, script, manifest and report. The cache contains downloaded publisher material and is intentionally excluded from Git. In the app, pull to refresh the shelf after publishing; existing imports do not synchronize automatically.


## Additional shelves (2026-12-14)

See `sources/2026-12-14-maintenance.md` for the 12-shelf run and unresolved work. Edgar remains excluded. The extractor now uses product-specific main-cover selectors where generic Open Graph cards contain publisher branding, decodes images with Pillow, rejects known placeholder filenames and landscape social cards, and keeps paragraph boundaries. `synopsis_boundaries.json` stores exact start/end markers to exclude reviews, biographies, tables of contents and duplicated introductions. It never supplies replacement prose. Include this file beside the extractor for reproducible runs; its hash and the requirements hash are recorded in new reports.

Some publisher pages contain subtitle, reading or volume-number differences. A Codex-reviewed `reviewedPageTitle` can record the exact primary heading while retaining the existing book title; the ISBN check remains mandatory. Mac system curl is used only as a TLS fallback, with certificate verification enabled. Historical Edgar reports describe the original extractor at commit 414032b.
