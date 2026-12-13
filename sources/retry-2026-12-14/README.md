# 2026-12-14 未更新189冊の再整備

前回の原本はcommit `eae84e371ed97738d5006bff3a4f4952343bff23`。対象はエドガー賞を除く12棚の前回未更新189冊だけ。43冊の表紙・内容紹介と出版社URLを追加取得し、残り146冊と前回成功289冊は全項目を保持した。新書大賞は残件5冊をすべて解決。

出版社自身の現行カタログ、ISBN検索、シリーズサイトを調査した。岩波書店・白水社ほかのISBN検索パラメーター、光文社の現行カタログ、小学館の主商品Inertiaデータ、集英社新書の商品ページに対応。ISBN・巻・紙版は変更しない。内容紹介は固定コードによる抽出であり、手入力・生成・要約していない。

各 `*-publishers.json` は今回の189冊のマニフェストで、前回の調査情報も内包する。`*-enrichment-report.json` の件数は今回対象分だけ。全棚の原本SHA・棚別件数はbaseline-indexとsummaryに記録。未解決は同ISBNの公式商品ページ欠落、HTTP403/404/429/503、証明書制限、主書影/内容紹介欠落、ISBN-13未設定13冊など。別版・外部書誌サービスに置き換えない。光文社『けんぐゎい』は画像Content-Typeがbinary/octet-streamのため採用しない。

## 検証

21単体テスト合格。12棚の今回対象入力を同一キャッシュから2回抽出し、結果とレポートのバイト一致を確認。全478冊について許可された3項目以外のデータ、順序、前回成功分、未解決分を保持。43版の画像をHTTP/MIME/Pillowで検証し、2枚の一覧画像で書名・巻を目視確認。本文から目次・著者略歴・推薦コメントを固定境界で除外。Xcodeの実際の `PresetValidation.shelf` で12棚478冊の読み込みに成功。

## 再現

元HTML/画像、URL、取得時刻、SHA-256、調査中間記録、今回対象入力、結果、目視画像、Swift検証コードはアプリ作業ディレクトリの `PresetData/maintenance/cache/maintenance-retry-20261214/` に保存。公開ルールはscripts配下、今回のマニフェストはこのディレクトリ。元commitの棚を取得し、前回レポートのunresolved/failed本IDだけに絞って対象入力を作成する（2スペースインデント・UTF-8・末尾改行）。フル原本/対象入力のSHA-256はbaseline-index/棚別レポートで照合する。

```
python scripts/enrich_publishers.py --input <今回対象入力.json> --manifest sources/retry-2026-12-14/<棚ID>-publishers.json --output <結果.json> --report <レポート.json> --cache <保存キャッシュ> --offline
```

公開レポートには全棚原本SHAと原本commitを追加記録している。抽出後に同じ2項目を加えて比較する。対象本をIDでフル原本に戻し、3項目以外に差分がないことを確認する。公開commitとGitHub読み戻し結果はpublication.jsonに記録。
