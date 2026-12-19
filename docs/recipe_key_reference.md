# レシピ YAML キー参照マトリクス

各サブコマンドがレシピ YAML のどのキーを参照するかを示す。

## 凡例

| 記号 | 意味 |
| ---- | ---- |
| R | 読む（入力として参照する） |
| W | 書く（このコマンドが出力先として使う） |
| （空欄） | 使用しない |

## コマンド略称

| 略称 | サブコマンド |
| ---- | ------------ |
| mg | `merge` |
| ic | `idcollect` |
| bi | `bookindexcollect`（表には列を設けず、備考に記載） |
| ir | `idresolve` |
| rd | `render` |
| pd | `pandoc` |
| ur | `puremd` |
| gh | `githubmd`（表には列を設けず、備考に記載） |
| pm | `pptmerge` |
| ie | `pptimgexport` |
| me | `pptmdexport` |
| pe | `pptpdfexport` |
| cr | `crop` |
| tr | `transfer` |
| nc | `notecomexport` |

パイプライン系（`ppt_to_pdf`・`crop_to_pdf`）は構成するサブコマンドのキーをすべて継承するため、個別には記載しない。

---

## トップレベルキー

| キー | 全コマンド | 備考 |
| ---- |:----------:| ---- |
| `version` | R | レシピ仕様の版。`1`（省略時）は procedure の operation 記法（非推奨）、`2` は操作キー記法（`- insertpptx: a.pptx`）、`3` は記法は 2 と同じで、PDF の表紙を `pandoc.typst-cover-md` を書いたときだけ付ける。`4`（最新）は記法は 2 と同じで、LaTeX 撤去に合わせて pandoc のキーを整理した（PDF の表紙 `cover-md`・defaults `defaults`）。記法の混在はエラー。詳細は `docs/md_merge_spec.md` の 5.3 |
| `_constants` | R | TOML の定数ファイル（パスまたはリスト）。`__NAME__` 置換に使う。読み込み後キーは消える。旧書式 `!constants` は非推奨。詳細は `docs/md_merge_spec.md` の 5.2 |
| `_include` | R | 任意の階層のマッピングに書ける。YAML ファイル（パスまたはリスト）を読み込んでそのマッピングに合成し、兄弟キーが優先される。旧書式 `!include` は非推奨。詳細は `docs/md_merge_spec.md` の 5.1 |
| `workdir` | R | 入出力パスの基準ディレクトリ。省略時は YAML と同じディレクトリ。`--workdir` CLI 引数で上書き可能 |

---

## output セクション

| キー                            | mg  | ic  | ir  | rd  | pd  | ur  | pm  | ie  | me  | pe  | cr  | tr  | 備考                                                                    |
| ----------------------------- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | --------------------------------------------------------------------- |
| `output.outputdir`            |  W  |  R  |  R  |  R  |  R  |  R  |  W  |     |     |     |     |  R  | 省略時は `workdir` と同じディレクトリ                                              |
| `output.preprocessdir`        |     |     |     |     |     |     |  W  |     |     |     |     |     | `pptmerge` / `ppt_build` / `ppt_to_*` の `--preprocess` の前処理済み pptx（`<stem>_preprocessed.pptx`）の出力先。省略時は `output.outputdir`。相対パスは `outputdir` と同じ基準。終了時に削除（`--keep-preprocessed` で残す） |
| `output.force`                |  R  |  R  |  R  |  R  |  R  |  R  |  R  |  R  |  R  |  R  |  R  |  R  | `true` で全コマンドに `--force` 相当（既存出力の上書き。clear-dir-before-merge の削除承認にはならない） |
| `output.targetbasefilename`   |  R  |  R  |  R  |  R  |  R  |  R  |  R  |     |     |     |     |     | 出力ファイル名のベース部分。指定すると他の出力キーを省略時に自動生成。拡張子を含む場合は警告して除去                    |
| `output.mdfilename`           |  W  |  R  |     |  R  |     |     |     |     |     |     |     |     | 省略時は `targetbasefilename` から自動生成                                      |
| `output.checkfilename`        |  R  |     |     |     |     |     |  R  |     |     |     |     |     | `checkgen` が生成（W）、`mg` が読んで insertmd を、`pm` が読んで insertpptx を整合性チェック。省略時は `targetbasefilename` から `{base}_check.yaml` を自動生成 |
| `output.insertsamplefilename` |     |     |     |     |     |     |     |     |  W  |     |     |     | `me`（pptmdexport）が procedure 貼り付け用サンプル（insertpptx／insertmd／ミックスの3ブロック）を生成。省略時は `targetbasefilename` から `{base}_insertsample.yaml` を自動生成 |
| `output.idcollectfilename`    |     |  W  |  R  |     |     |     |     |     |     |     |     |     | 省略時は `targetbasefilename` から自動生成                                      |
| `output.bookindexfilename`    |     |     |     |     |  R  |     |     |     |     |     |     |     | 巻末索引の索引データ YAML（`kind: bookindex`）。`bi`（bookindexcollect）が書き（W）、`pd` が `{{printindex}}` の展開に読む。省略時は `targetbasefilename` から `{base}_bookindex.yaml`、それも無ければ `mdfilename` と同じ場所の `<stem>_bookindex.yaml`。パイプラインでも削除しない（後工程に渡せる成果物） |
| `output.idresolvedfilename`   |     |     |  W  |  R  |     |     |  R  |     |     |     |     |     | pm は `{{num/title/label:}}` 参照置換にも使用。省略時は `targetbasefilename` から自動生成 |
| `output.renderedfilename`     |     |     |     |  W  |  R  |  R  |     |     |     |     |     |  R  | 省略時は `targetbasefilename` から自動生成。tr は `transfer.inputmd` 省略時のフォールバック  |
| `output.pdffilename`          |     |     |     |     |  W  |     |     |     |     |     |     |     | `--html`/`--reveal` 未指定時。省略時は `targetbasefilename` から自動生成     |
| `output.htmlfilename`         |     |     |     |     |  W  |     |     |     |     |     |     |     | `--html` 指定時。省略時は `targetbasefilename` から自動生成                         |
| `output.revealfilename`       |     |     |     |     |  W  |     |     |     |     |     |     |     | `--reveal` 指定時。省略時は `targetbasefilename` から自動生成                       |
| `output.puremdfilename`       |     |     |     |     |     |  W  |     |     |     |     |     |     | 省略時は `targetbasefilename` から自動生成。nc は既定の入力（`--source` / `notecomexport.inputmd` 未指定時）。gh の入力 |
| `output.githubmdfilename`     |     |     |     |     |     |     |     |     |     |     |     |     | gh（`githubmd`）が書く GitHub 表示用 MD。省略時は `targetbasefilename` から `{base}_github.md` を自動生成 |
| `output.notecomyamlfilename`     |     |     |     |     |     |     |     |     |     |     |     |     | nc が W。省略時は `targetbasefilename` から `<base>_notecom.yaml` を自動生成          |
| `output.pptxfilename`         |     |     |     |     |     |     |  W  |     |     |     |     |     | `targetbasefilename` 未指定時は必須。省略時は `targetbasefilename` から自動生成         |

---

## transfer セクション

| キー | tr | 備考 |
| ---- |:--:| ---- |
| `transfer.inputmd` | R | 入力 MD ファイル名。省略時は `output.renderedfilename` を使用。`output.outputdir` 基準で解決 |
| `transfer.outputmd` | R | 転送先の出力 MD ファイル名。省略時は `{slug}.md`。主に `README.md` へのリネーム用。絶対パス・`..` は不可 |
| `transfer.dataentry_input` | R | 出力先ディレクトリ（必須）。存在しない場合は自動作成。絶対パスまたは `workdir` 基準の相対パス |
| `transfer.slug` | R | 画像コピー先サブディレクトリ名 & 出力 MD の既定ベース名（必須）。パターン `^[a-z0-9][a-z0-9-]*[a-z0-9]$` |
| `transfer.image_naming` | R | コピー画像の命名。`preserve`（既定・元名のまま）/ `sanitize`（ASCII スラグ化）。Web URL エンコードや NFC/NFD 差異の回避に |
| `transfer.image_collision` | R | **同一実行内で別のソース画像が同じコピー先になったとき**の扱い。`rename`（既定・`_1`/`_2`）/ `overwrite`（警告して上書き）。`merge.image-collision` と同じ意味 |

---

## notecomexport セクション

| キー | nc | 備考 |
| ---- |:--:| ---- |
| `notecomexport.inputmd` | R | 入力 MD ファイル名。省略時は `output.puremdfilename`。`output.outputdir` 基準で解決。`--source` 指定時は無視 |
| `notecomexport.hashtags` | R | note のハッシュタグのリスト。省略時は frontmatter の `tags` から生成（`#` を前置） |
| `notecomexport.cover` | R | カバー画像パス（入力 MD 基準）。省略時は frontmatter の `notecom_cover`、それも無ければ `hero` |
| `notecomexport.inline` | R | インライン記法の扱い。`plain`（既定・強調・コード・リンク記法等を素のテキストに落とす）/ `markdown`（そのまま） |
| `notecomexport.quote_labels` | R | 引用ブロック先頭のラベル行（`[!NOTE]` / `**QUOTE**` 等）の扱い。`drop`（既定）/ `keep` |
| `notecomexport.link_base` | R | サイト内相対リンク（`/blog/...` 等）を絶対 URL にする基準 URL（`http(s)://` 必須）。省略時は相対リンクをテキストに落とす |

---

## fragment セクション

結合する部品ファイル（insertmd の MD・insertpptx の pptx など）をどこから探すか。

| キー | mg | ic | ir | rd | pd | ur | pm | ie | me | pe | cr | 備考 |
| ---- |:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:| ---- |
| `fragment.dirs` | R |  |  |  |  |  | R |  |  |  |  | 部品ファイル（MD/PPTX）の検索パス一覧。リスト可で先頭から順に探索。各エントリは**レシピ YAML のあるディレクトリ基準**で解決（`workdir`・`data-dir` の影響を受けない）。慣例として先頭に `.`（YAML のあるディレクトリ）を置く（無い場合は警告）。省略時は `workdir`（または YAML の親）にフォールバック（YAML の親なら `["."]` と同じなので警告なし。`workdir` が YAML のディレクトリと異なるときだけ警告）。checkgen / checkverify / validate / explain も insertmd の解決に使う |

---

## source セクション

pptx から画像・MD・図版 YAML を取り出す元（cropsrc）と、crop が RANGE 付き画像を探す場所。

| キー | mg | ic | ir | rd | pd | ur | pm | ie | me | pe | cr | 備考 |
| ---- |:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:| ---- |
| `source.cropsrc.pptx` |  |  |  |  |  |  |  | R | R | R |  | 辞書またはリスト形式。pptyamlexport と `--preprocess` も読む |
| `source.cropsrc.pdf` |  |  |  |  |  |  |  | R |  | W |  | pe が生成、ie が読む。省略時は `source.croppdfdir` があれば `<croppdfdir>/<pptx の stem>_slides.pdf`、無ければ `<outputdir>/<pptx の stem>_slides.pdf` |
| `source.croppdfdir` |  |  |  |  |  |  |  | R |  | W |  | `cropsrc.pdf` 省略時にスライド PDF を置くディレクトリ。`<pptx の stem>_slides.pdf` をここに出す。相対パスは `workdir`（省略時は YAML の親）基準。`cropsrc.pdf` を書いたエントリには効かない |
| `source.cropsrc.dpi` |  |  |  |  |  |  |  | R |  |  |  | 省略時 150 |
| `source.cropimagedirs` |  |  |  |  |  |  |  |  |  |  | R | crop 専用。RANGE 付き画像を探すディレクトリ。リスト可。省略時は `workdir`（または YAML の親） |

---

## 旧 input セクション（廃止）

`input` セクションは廃止し、中身を `fragment` と `source` に分けた。recipe version によらず次のように扱う。`tools/convert_input_keys.py` でレシピを書き換えられる（コメントは残る）。

| 旧キー | 扱い | 移行先 |
| ---- | ---- | ---- |
| `input.dirs` | **非推奨**（読み替えて warning） | `fragment.dirs` |
| `input.imagesdir` | **非推奨**（読み替えて warning） | `source.cropimagedirs` |
| `input.cropsrc` | **非推奨**（読み替えて warning） | `source.cropsrc` |
| `input.mddir` | **エラー** | `fragment.dirs`（相対パスの基準がレシピ YAML のディレクトリになる点に注意） |
| `input.pptxdir` | **エラー** | `fragment.dirs`（同上） |

旧キーと移行先のキーを両方書くとエラー（例: `input.dirs` と `fragment.dirs`）。

---

## merge セクション

| キー | mg | 備考 |
| ---- |:--:| ---- |
| `merge.copy-images` | R | **既定 `true`**。`false` で画像ファイルのコピーおよびパス書き換えを行わない（`--no-copy-images` 相当）。**標準キー** |
| `merge.no-copy-images` | R | `copy-images` の否定形（旧キー。引き続き受け付ける）。`true` = `copy-images: false`。`copy-images` と併用して意味が食い違うとエラー（merge / validate とも） |
| `merge.image-dir` | R | `--image-dir` 相当。**省略時の既定は `images`**（結合済み MD と画像を 1 段構成に保つ規約）。空文字を明示すると `outputdir` 直下に置く |
| `merge.flatten-images` | R | `--flatten-images` 相当 |
| `merge.image-naming` | R | コピー画像の命名。`preserve`（既定・元名のまま）/ `sanitize`（ASCII スラグ化）。`transfer.image_naming` と同じ意味 |
| `merge.image-collision` | R | **同一実行内で別のソース画像が同じコピー先になったとき**の扱い。`rename`（既定・`_1`/`_2` を付けて回避）/ `overwrite`（警告して上書き）。前回実行の同名ファイルの上書きは衝突とみなさない（再実行は冪等） |
| `merge.overwrite-images` | R | **非推奨**: `image-collision: overwrite` のエイリアス |
| `merge.copy-yamls` | R | **既定 `true`**。`false` で本文の YAML ファイルへのリンク `[text](x.yaml)` をコピー・書き換えしない（`--no-copy-yamls` 相当。`docs/spec/md_pipeline.md` の「YAML ファイルへのリンクのコピー」）。**標準キー** |
| `merge.no-copy-yamls` | R | `copy-yamls` の否定形（旧キー。引き続き受け付ける）。`copy-yamls` と併用して意味が食い違うとエラー |
| `merge.yaml-dir` | R | `--yaml-dir` 相当。YAML ファイルのコピー先サブディレクトリ。**省略時は `image-dir` と同じ** |
| `merge.flatten-yamls` | R | `--flatten-yamls` 相当。YAML ファイルをフラット集約 |
| `merge.overwrite-yamls` | R | `--overwrite-yamls` 相当。別の YAML ファイルが同じコピー先になったとき警告して上書き（既定は `_1` 連番で回避） |
| `merge.clear-dir-before-merge` | R | **既定 `true`**。`image-dir` が空でないとき merge 前に image-dir 内を全削除（削除前にフルパスを提示して確認。確認を省くのは CLI の `--yes-clear-dir` のみで、`--force` / `output.force` では省略しない。`false` で無効化）。merge 入力が参照する画像が image-dir 内にあるときは削除をスキップして警告 |
| `merge.strict` | R | `--strict` 相当 |

---

## pandoc セクション

キーの読み方はレシピの `version` で変わる。下表は version 4 のキー（version 3 以前との対応は `docs/spec/output_formats.md` の「出力ファイルとフォーマットの決定」。書き換えは `tools/convert_recipe_v4.py`）。

| キー | pd | 備考 |
| ---- |:--:| ---- |
| `pandoc.defaults` | R | PDF（typst）用 pandoc defaults。**単一ファイルまたはリスト**。リスト指定時は各ファイルを順に `-d` として pandoc に渡し、後勝ちでマージする。省略時は同梱 `report_base_defaults.yaml`（toc-depth: 3）。書いたときは同梱は自動では付かないので、同梱を土台に一部だけ変えるときは `[report_base_defaults.yaml, 上書き用.yaml]` と土台も明示する。旧名 `typst_semantic_engine.yaml` はエラー（2026-11-16 改名）。version 3 以前は `typstdefaults` に書く（version 3 以前の `defaults` は LaTeX 用の意味で、PDF では読まない） |
| `pandoc.cover-md` | R | PDF の表紙（Markdown。レシピ dir 基準 → workdir → 同梱 templates に basename でフォールバック。`cover-md: cover_standard.md` で同梱の標準表紙を明示できる。旧名 `cover_standard_typst.md` はエラー）。`{{#if:NAME}}` と `{{v:NAME}}` を展開して typst 断片に変換。**省略時は表紙なし**。PDF 専用（HTML には変換しない）。version 3 以前は `typst-cover-md` に書く（version 3 以前の `cover-md` は LaTeX 用の意味。version 2 以前は、`typst-cover-md` が無くそれがあると同梱の標準表紙を暗黙に使う） |
| `pandoc.typst-root` | R | `typst compile --root`。省略時は `.typ`・render 済み MD・`resource-path` を含む共通の上位ディレクトリ |
| `pandoc.htmldefaults` | R | `--html` モード用。`defaults` 同様に単一/リスト可 |
| `pandoc.htmlcover` | R | `--html` / `--reveal` 用の HTML 表紙テンプレ。`{{v:COVER_*}}` をレシピ `vars` で置換して本文前に挿入（`data-dir`→workdir→同梱 `templates/` の basename フォールバック）。同梱の既定は `standard_cover.html`（シンプルなタイトルブロック） |
| `pandoc.revealdefaults` | R | `--reveal` モード用。`defaults` 同様に単一/リスト可 |
| `pandoc.filters` | R | Lua フィルターリスト |
| `pandoc.syntax-highlighting` | R | |
| `pandoc.data-dir` | R | pandoc 本体への --data-dir 受け渡し。レシピ内の相対パス解決の基点（対象: defaults, htmldefaults, revealdefaults, htmlcover） |
| `pandoc.resource-path` | R | `;` 区切り文字列またはリスト。レシピyamlのあるディレクトリ基準 (pandoc.data-dir,workdirではない) |

廃止したキー: `engine` / `format` / `template` / `include-in-header` / `include-before-body` / `conditional-process-input` / `conditional-process-output`（LaTeX 用。2026-11-15）と、version 3 までの名前 `typst-cover-md` / `typstdefaults`。version 4 で書くとエラー、version 3 以前は警告して使わない（`engine` に typst 以外はエラー）。`metadata-file` も version 4 で廃止した（エラー。version 3 以前は非推奨の警告を出して使う）。メタデータは defaults ファイルの `metadata:` に書く。typst のテンプレートや `include-in-header` は defaults ファイルに書く。

typst のコードを足す例（コードブロックの文字を 1.3 倍にする）。詳しくは `docs/spec/output_formats.md` の「typst のコードを足す（`include-in-header`）」。

```yaml
# レシピ
pandoc:
  defaults:
    - report_base_defaults.yaml     # 同梱の土台も明示する
    - pandoc/code_style.yaml
```

```yaml
# pandoc/code_style.yaml（差分の defaults）
include-in-header:
  - pandoc/code_style.typ           # レシピ dir（workdir）基準。土台の 2 ファイルは書かない（後ろに足される）
```

```typst
// pandoc/code_style.typ
#show raw.where(block: true): set text(size: 1.3em)
```

---

## pptmerge セクション

| キー | pm | 備考 |
| ---- |:--:| ---- |
| `pptmerge.stylebase` | R | 省略時は最初の `insertpptx` ファイルをスタイルベースとして使用 |

---

## indexer セクション

| キー | ir | rd | pm | 備考 |
| ---- |:--:|:--:|:--:| ---- |
| `indexer.pptxnumbering` |  | R | R | `no`（既定）/ `chapter_section` / `section` / `idresolve`。従来の `chapt_section` も `chapter_section` と同じ意味で受け付ける。`section` は章を使わず `#SECTION#` から `1)`、`2)`… と 1 階層で連番を付ける |
| `indexer.autoid` |  |  |  | **merge** が参照。`true` で、結合済み MD の `#`/`##`/`###` 見出しのうち `{{#id:}}` の無いものに `{{#id:chapter/section/subsection:AUTOHEAD:N}}` を自動で付ける（既定 `false`。原稿は書き換えない）。番号が付くのは `pptxnumbering` が `no` 以外のとき（`idresolve` 推奨）。スライドタイトルには効かない。詳細は `docs/spec/md_pipeline.md`「#id の自動付与」 |
| `indexer.delimiter` | R |  | R | 節番号の区切り文字。既定 `"."`（`section` モードでは使わない） |
| `indexer.separator` | R |  | R | 番号とタイトルの区切り文字。既定 `") "` |
| `indexer.chapter_marker` |  |  | R | 既定 `"#CHAPTER#"`。`chapter_section` モードのみ（`section` モードでは無視）。`"#CHAPTER#"`（既定）か `"#CHAPT#"` のときは両方の記法を章マーカーとして扱う。それ以外の文字列ではその文字列だけ |
| `indexer.section_marker` |  |  | R | 既定 `"#SECTION#"`。`chapter_section` / `section` モード |
| `indexer.subsection_marker` |  |  | R | 既定 `"#SUBSECTION#"`。`chapter_section` モードのみ |
| `indexer.stay_marker` |  |  | R | 既定 `"#STAY#"`。`chapter_section` / `section` モード |
| `indexer.deletecsl` |  |  | R | **結合済み pptx** に対する CSL 処理。true=CSL スライド削除処理 / false=CSL マーカー消去処理。個別 pptx の前処理と ppt_to_* パイプラインでは参照されない |
| `indexer.deletecsp` |  |  | R | `#CSP#` シェイプを削除するか |

---

## bookindex セクション（巻末索引）

`bi`（bookindexcollect）と `pd`（pandoc）が参照する。どのキーも省略でき、`bookindex:` が無くても印（`[語]{.index}` / `{{idx:}}`）と `{{printindex}}` があれば既定値で動く。設計は `docs/design_book_index.md`、動作は `docs/spec/md_pipeline.md`「bookindexcollect」。

| キー | bi | pd | 備考 |
| ---- |:--:|:--:| ---- |
| `bookindex.terms` | R |  | よみの辞書 YAML（`kind: bookindex_terms` / `terms: {見出し語: よみ}`）。レシピのディレクトリ基準。リスト可（後のファイルが優先）。よみの優先順は本文の `yomi=` ＞ 辞書 ＞ 自動（かな・英数字・記号だけの語） |
| `bookindex.missing-yomi` | R |  | `warn`（既定）/ `error`。漢字などを含むのによみが無い語の扱い。`warn` は警告して「その他」グループに入れる |
| `bookindex.group-heads` |  | R | `true`（既定）でグループ見出し（記号・数字 / A〜Z / あ か さ … わ / その他）を出す |
| `bookindex.page-range` |  | R | `true`（既定）で連続するページを `12–14` にまとめる（PDF） |
| `bookindex.columns` |  | R | PDF の索引ページの段数（既定 `2`） |
| `bookindex.html` |  | R | HTML での `{{printindex}}`。`drop`（既定。出さない）/ `sections`（語 → 出現した節の番号の一覧。`output.idresolvedfilename` を読む） |

---

## その他のトップレベルセクション

| キー | mg | rd | pm | 備考 |
| ---- |:--:|:--:|:--:| ---- |
| `vars.*` | R | R | R | 変数置換に使用。`mg` は chapter/section タイトルと `insertvar`、`rd` は `{{v:VAR}}`、`pm` はスライドテキスト。表紙（`cover-md` / `htmlcover`）でも `{{v:VAR}}` を置換し、`COVER_TITLE` / `COVER_AUTHOR` / `COVER_SUBTITLE` は PDF の文書プロパティにも使う（`docs/spec/output_formats.md`「PDF の文書プロパティ」）。条件ブロック `{{#if:NAME}}` は merge（insertmd）・pptmdexport・pptyamlexport でも使う。CLI の `--var NAME=VALUE` で上書きできる |
| `params.*` | R | R | R | 切り替え（`when.var` / `{{#if}}`）に使う変数の宣言。`type`（`bool`/`string`）・`values`・`default`・`description`。`--var` で渡さなければ `default`。宣言があるレシピでは未宣言の名前・取りうる値でない値を読み込み時にエラーにする。`va --list-params` で一覧。詳細は `docs/spec/md_pipeline.md` |
| `procedure` | R |  | R | `mg` は `insertmd`/`insertvar`/`chapter`/`section`/`subsection`/`insertvspace`/`insertpagebreak`/`insertvfill`/`insertindex`（version 2 以降は略記の `insertmdpages`/`insertvfillpagebreak` も）、`pm` は `insertpptx`/`chapter`/`section`/`subsection`/`beginstay`/`endstay`（insertpptx には chapter_section 用の付属キー `chapter`/`section`/`subsection`/`nonumbering`/`stay` も書ける。`docs/spec/pptx.md`）。`pm` は MD 専用の操作（`insertmd`/`insertvar`/`insertvspace`/`insertpagebreak`/`insertvfill`/`insertindex`）も**許可はするが無視**する（同一 procedure を mg と pm で共用できるようにするため） |
| `procedure[].when` | R |  | R | 項目の条件付き適用。`command` / `not_command`（起動サブコマンド名）、`var`（`vars:` ＋ `--var` に対する条件式 `NAME` / `!NAME` / `NAME=VALUE` / `NAME!=VALUE`）。値は文字列またはリスト。`ck`/`cv`/`va` は条件を無視して全項目を対象にする。詳細は `docs/spec/md_pipeline.md` |
| `procedure[].range-max` | R |  |  | `insertmd` / `insertmdpages` のファイル名が `[from-END]`（残り全部。`[1,2,4-END]` のようにカンマ区切りの一部でも可）のときに数える上限の番号（1 以上の整数、省略時 99）。それ以外のファイル名では無視（validate が警告）。詳細は `docs/spec/md_pipeline.md`「残り全部」 |
| `procedure[].insertmdpages` | R |  | R | （version 2 以降）`insertmd` と同じファイル名（`[from-to]` / `[1,2,4-END]` レンジ可）を展開し、各 MD の間に `insertvfill` + `insertpagebreak` を挟んだ insertmd の並びにする略記。1 ファイルなら insertmd と同じ。読み込み時に展開される（`pm` では insertmd と同じく無視）。詳細は `docs/spec/md_pipeline.md` |
| `procedure[].insertindex` | R |  | R | 値なし。巻末索引の位置 `{{printindex}}` を 1 行挿入する（見出し「索引」などは別に書く）。pandoc 段が索引ページに置き換える（`pm` では無視）。詳細は `docs/design_book_index.md` |
| `procedure[].insertvfillpagebreak` | R |  | R | （version 2 以降）値なし。`insertvfill` + `insertpagebreak` の 2 行の略記で、読み込み時に展開される（`pm` では無視）。詳細は `docs/spec/md_pipeline.md`「下を埋めて改ページ」 |
| `procedure[].group` | R |  | R | （version 2 以降）項目のリストを束ねる。同じ要素の `when:` が配下の全項目に掛かる（項目自身の `when:` とは AND、入れ子可）。書けるキーは `group` / `when` / `description`。読み込み時に展開される。詳細は `docs/spec/md_pipeline.md` |
| `separator.enabled` |  |  | R | `insertpptx` 間に空白スライドを挿入するか |
| `log.filename` |  |  | R | 省略時は `<pptxfilename_stem>_merge.log`。`log___TIMESTAMP__.txt` のように特殊定数 `__TIMESTAMP__`（処理開始日時 `YYYYMMDD_hhmmss`）を入れられる（`docs/md_merge_spec.md` 5.2） |
| `log.dir` |  |  | R | 省略時は `output.outputdir`。`workdir` 基準 |
| `log.level` |  |  | R | 既定 `info` |
| `log.duplicate` |  |  | R | `stdout` / `stderr` / 省略 |
| `puremd.strip_config` |  |  |  | `puremd` のみ参照。プロジェクト独自の追加 strip パターン（任意）。生 raw ブロック除去は組み込み |
| `puremd.fenced_div.enabled` |  |  |  | `puremd` のみ参照。fenced div 変換の有効/無効（省略時 `true`） |
| `puremd.fenced_div.alerts` |  |  |  | `puremd` のみ参照。クラス名→GitHub アラート種別の対応（ビルトインに追加・上書き） |
| `puremd.fenced_div.plain_blockquote` |  |  |  | `puremd` のみ参照。ラベルなし blockquote にするクラス名のリスト（ビルトインに追加） |
| `pptmdexport.latex_check` |  |  |  | `me`（pptmdexport）のみ参照。抽出 MD 内の生 raw コード（`{=latex}` 等）とフェンスなしの LaTeX コマンドの検出モード `off`/`warn`/`error`（省略時 `warn`）。`--latex-check` で上書き可 |

※ `puremd.*` は `ur`（puremd）が参照するが、他のコマンドとの比較列が不要なため単独記載。`pptmdexport.*` も同様に単独記載。

---

## パイプラインコマンドの構成

| コマンド | 構成ステップ |
| -------- | ------------ |
| `crop_to_pdf` | `crop` → `merge` → `idcollect` → `bookindexcollect` → `idresolve` → `render` → `pandoc` |
| `ppt_to_pdf` | `pptpdfexport` → `pptimgexport` → `pptmdexport` → `merge` → `idcollect` → `bookindexcollect` → `idresolve` → `render` → `pandoc` |
