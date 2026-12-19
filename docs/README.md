# docs 一覧

`docs/` 以下の文書の索引。はじめて使う場合は [getting_started.md](getting_started.md) から読む。

## はじめに・ガイド

| 文書 | 内容 |
|---|---|
| [getting_started.md](getting_started.md) | 1 つの pptx から番号付きの PDF と Markdown を出すまでの一本道（所要 15 分程度） |
| [recipe_design_guide.md](recipe_design_guide.md) | レシピ・原稿の設計ガイド。切り替えを増やしてもスパゲッティ化させないための書き方の約束 |

## リファレンス

| 文書 | 内容 |
|---|---|
| [md_merge_spec.md](md_merge_spec.md) | 仕様書トップ。概要・サブコマンド一覧・共通オプション・入出力指定・`_include`・特殊定数・`version`・ログ・JSON・dry-run・ディレクトリ構成 |
| [notation_reference.md](notation_reference.md) | 原稿・PPTX ノート・テンプレートに書ける記法の一覧（記法の索引） |
| [recipe_key_reference.md](recipe_key_reference.md) | レシピ YAML の全キーと、各サブコマンドが読む/書くキーのマトリクス（キーの正典） |
| [pandoc_filters.md](pandoc_filters.md) | ビルトイン Lua filter と、それぞれが処理する fenced div クラス・属性 |
| [conditional_block_process.md](conditional_block_process.md) | テンプレート変数置換と条件ブロック（`{{#if:...}}`）の処理仕様 |
| [note_content_format.md](note_content_format.md) | PPTX ノート（NOTE_CONTENT_FORMAT）のブロック構造の文法 |

## サブコマンド仕様（spec/）

各文書の冒頭から仕様書トップ（[md_merge_spec.md](md_merge_spec.md)）に戻れる。

| 文書 | 内容 |
|---|---|
| [spec/md_pipeline.md](spec/md_pipeline.md) | MD 結合パイプライン: merge / idcollect / bookindexcollect / idresolve / render |
| [spec/pptx.md](spec/pptx.md) | PPTX 系: pptmerge / pptimgexport / pptmdexport / pptyamlexport / pptpdfexport |
| [spec/output_formats.md](spec/output_formats.md) | 出力変換: pandoc / puremd / githubmd / 表紙 / transfer |
| [spec/pipelines.md](spec/pipelines.md) | パイプライン: crop / crop_to_pdf / ppt_to_pdf / ppt_to_transfer / ppt_to_puremd / ppt_to_githubmd / ppt_to_notecom / ppt_build |
| [spec/validation.md](spec/validation.md) | 検証系: checkgen / checkverify / validate / explain |

## データ形式（YAML スキーマ）

| 文書 | 内容 |
|---|---|
| [md_pptx_merge_spec.yaml](md_pptx_merge_spec.yaml) | レシピ YAML（MD・PowerPoint 結合指示書）のスキーマ。キーの最新の正典は [recipe_key_reference.md](recipe_key_reference.md) |
| [md_inventory_spec.yaml](md_inventory_spec.yaml) | ID インベントリ YAML（`kind: id_inventory`、idcollect の出力）のスキーマ |
| [md_resolved_spec.yaml](md_resolved_spec.yaml) | ID 解決結果 YAML（`kind: id_map`、idresolve の出力）のスキーマ |
| [md_bookindex_spec.yaml](md_bookindex_spec.yaml) | 巻末索引データ YAML（`kind: bookindex`、bookindexcollect の出力）とよみの辞書のスキーマ |

## 設計メモ

設計時の検討と決定の記録。冒頭の「ステータス」に現在の状態がある。

| 文書 | 内容 |
|---|---|
| [design_semantic_lowering.md](design_semantic_lowering.md) | セマンティック記述と、出力形式ごとに変換する lowering 層の設計 |
| [design_image_refs.md](design_image_refs.md) | 画像参照とディレクトリ規約（`src/` `images/` `mds/` `build/`）の統一 |
| [design_typst_migration.md](design_typst_migration.md) | PDF 化を lualatex から Typst へ移行する計画（Phase 7 で LaTeX 撤去済み） |
| [design_pptx_animation_capture.md](design_pptx_animation_capture.md) | pptx アニメーションの段階キャプチャ（`export-image-step:` として実装済み） |
| [design_book_index.md](design_book_index.md) | 巻末索引（`[語]{.index}` / `{{idx:}}` / `{{printindex}}`、サブコマンド `bookindexcollect`、レシピ `bookindex:`）の設計。実装済み |

## 作業メモ

| 文書 | 内容 |
|---|---|
| [topic_cases.md](topic_cases.md) | samples リポジトリの小テーマ別ケース案（100 刻みの番号体系） |

## docs 外の関連ファイル

| ファイル | 内容 |
|---|---|
| [../src/md_merge/semantics.yaml](../src/md_merge/semantics.yaml) | クラス × 出力形式の lowering 規則（セマンティック記法の正典） |
| [../examples/](../examples/) | 機能別の使用例 |
