# 設計草案: 巻末索引（bookindex）

> **ステータス:** 草案（2026-11-27、11-28 更新）。記法（A: span ＋ B: リーフ）、レシピセクション名 `bookindex:`、親子項目と「→を見よ」参照を作らないこと、収集を独立サブコマンドにすることは hiro が決定済み（§2・§9）。**2026-11-28 実装済み**。動作の正典は [spec/md_pipeline.md「bookindexcollect」](spec/md_pipeline.md#bookindexcollect)、キーは [recipe_key_reference.md](recipe_key_reference.md#bookindex-セクション巻末索引)。実装で草案から変えた点は §10。

## 1. 目的

原稿 MD の中で索引に載せる語に印を付け、PDF の巻末に「語 …… ページ番号」の一覧（索引ページ）を出す。

- 主な対象は PDF（Typst）。ページ番号が決まるのは組版のときなので、番号は Typst に解決させる。
- 同じ原稿から HTML / puremd / githubmd も出すため、これらの出力では印を外して壊れないようにする（§6）。
- 既存の記法体系（セマンティック span、`{{...}}` リーフ）に揃え、新しい書き方の作法を増やさない。

## 2. 決定事項

| 項目 | 決定 |
|---|---|
| 記法 | A（インライン span `{.index}`）を基本とし、B（不可視リーフ `{{idx:}}`）を補助に置く |
| `{{#id:index:...}}` の流用 | しない。`#id` は 1 定義 = 1 か所だが、索引語は何度も出てくる |
| レシピセクション名 | `bookindex:`（既存の `indexer:` は採番用で、意味が違うため別名にする） |
| 親子項目（`key=親!子`） | 作らない |
| 「→を見よ」参照（`see=`） | 作らない |
| レシピ `version` | 4 のまま。追加だけで後方互換を壊さないため |
| 収集 | 独立サブコマンド `bookindexcollect`（結合済み MD → 語ごとの出現 #id ブロック）。§4.1 |

## 3. 記法

### 3.A インライン span（基本）

```markdown
[構文木]{.index}を作ってから走査する。
[構文木]{.index yomi=こうぶんぎ}を作ってから走査する。
[ASTの]{.index key=構文木}要素を数える。
[構文木]{.term .index}は ……   ← 既存の .term と併用
```

| 属性 | 意味 | 省略時 |
|---|---|---|
| `key=` | 索引に載せる見出し語。表示する語と違うときに書く | span の中身（文字列化したもの） |
| `yomi=` | よみ（ひらがな／カタカナ）。並べ替えに使う | 辞書（§5）→ 見出し語がかな・英数字だけなら自動 |

- span の中身は本文にそのまま出る（PDF では `.term` などほかのクラスの装飾もそのまま効く）。
- 属性を持つので `semantics.yaml` の inlines 生成（`tools/gen_lua_semantics.py`）には乗せず、専用の Lua フィルタ `bookindex.lua` で扱う。`semantics.yaml` には記録用の行を足す（`gfm: { unwrap: true }`）。

### 3.B 不可視リーフ（補助）

本文にその語が出てこない箇所を索引に載せたいときに使う。本文には何も出ない。

```markdown
{{idx:構文木}}
{{idx:構文木:こうぶんぎ}}
```

- 書式は `{{idx:見出し語}}` または `{{idx:見出し語:よみ}}`。区切りは既存マーカー（`{{#id:A:B:C}}` など）に合わせて `:` にする。`|` は pipe table のセルを壊すので使わない。
- 見出し語に `:` を含めたいときは A を使う（`[a:b]{.index}`）。
- 段落の途中に埋め込める（`{{br}}` と同じく Str の内部に入るので、`semantic-break.lua` と同じやり方で Str を分割して拾う）。
- 名前は大文字小文字を区別する（`{{IDX:}}` は記法として扱わない）。例外を `{{br}}` だけにしている現行ルールを維持する。

### 3.C 索引ページの位置

```yaml
procedure:
  - insertmd: chapters[1-END].md
  - insertpagebreak
  - insertmd: index_page.md        # 中身: 「# 索引」見出し ＋ {{printindex}}
  # もしくは
  - insertindex                    # {{printindex}} の 1 行を挿入する
```

- 索引ページはリーフ `{{printindex}}`（単独行）を置いた場所に展開する。置き場所を原稿側で決められるので、あとがきの前などにも置ける。
- `- insertindex`（引数なし）は `{{printindex}}` の 1 行を挿入するだけの procedure 操作にする。見出し（「索引」）は利用者が書く。
- `indexer.autoid: true` のときは、利用者が書いた「# 索引」も章番号の対象になる。番号を付けたくないときは `{{#id:chapter:BACK:index}}{{nonum}}` を書く（既存の仕組みで済むので専用の処理は作らない）。
- `{{printindex}}` が無ければ索引ページは出ない。印（A・B）だけがある原稿は、従来どおりの出力になる。

### 3.D 置換抑制との関係

- 印を解釈するのは pandoc 段の Lua フィルタで、render の置換とは別の段になる。そのため `{{noref}}` / `{{noref:begin}}`…`{{noref:end}}` の中でも印は有効にする。
- コードフェンスの中の `[語]{.index}` は pandoc が span として解釈しないので印にならない。`{{idx:}}` は Lua の Str 処理なので、コードの中では拾わない（CodeBlock / Code は走査しない）。記法の説明を書くときに困らない。

## 4. データの流れ

```
merge → idcollect → bookindexcollect → idresolve → render → pandoc(Typst) → typst compile
                         │                                    │
                         │ 語・よみ・出現 #id ブロック           │ 印 → #metadata(...)<sem-index>
                         │ 並べ替え・グループ化                  │ {{printindex}} → YAML の順の
                         ▼                                    ▼   エントリ列（raw typst）
                 *_bookindex.yaml ──（pandoc 段が読む）──▶  ページ番号は Typst の query で解決
                         │
                         └──▶ 別の後工程（pandoc を通さない利用）
```

### 4.1 収集サブコマンド `bookindexcollect`

idcollect と同じく、**結合済み MD**（`output.mdfilename`）を読む独立サブコマンドにする。pandoc を通さずに、索引データだけを別の後工程に渡せるようにするため。

- 入力: 結合済み MD。render 前に読むのは、render が `{{#id:}}` マーカーを消して、どの #id ブロックかが分からなくなるため。
- 出力: `output.bookindexfilename`（既定 `<mdfilename の stem>_bookindex.yaml`）。印が 1 つも無いときは書き出さない。
- パイプライン（`ppt_to_pdf` / `crop_to_pdf` / `ppt_build --pdf`）では idcollect の直後に自動で走る。`when.command` に書ける名前は `bookindexcollect`。
- CLI は idcollect に揃える（`-i RECIPE` / `--force` / `--dry-run` / `--json`）。

**#id ブロック**とは、`chapter` / `section` / `subsection` の `{{#id:}}` から次の同種マーカーの直前までの範囲のこと（`indexer.autoid` が付けた `AUTOHEAD` の id も含む）。`image` / `var` の id は区切りにしない。最初の見出し id より前に出た印は `id: null` にする。

- 集める内容: 見出し語（`key`）、よみ、出現した #id ブロック（FULL_ID）、そのブロックのソースファイル（`<!-- source: -->`）、ブロック内での出現回数。
- 同じ見出し語は 1 項目にまとめる。同一性は空白の連続を 1 つにした文字列の完全一致で判定する（英字の大小は区別する。並べ替えでは区別しない）。
- 出現は文書順に並べる。同じブロックに何度出ても 1 件にまとめ、`count` で回数を持つ。
- 検査（警告。`bookindex.missing-yomi: error` のときだけエラー）:
  - 漢字などを含むのに、よみが辞書にも `yomi=` にも無い。
  - 同じ見出し語に、食い違うよみが付いている。
  - 見出し語に `{{v:}}` などのマーカーが入っている（render 前なので展開されない）。
  - `{{printindex}}` があるのに印が 1 つも無い／印があるのに `{{printindex}}` が無い（後者は情報のみ）。

出力の形（`kind: bookindex`）:

```yaml
kind: bookindex
schema_version: 1
source:
  config_yaml: book_recipe.yaml
terms:                         # 4.2 の順に並べ済み
  - key: 構文木
    yomi: こうぶんぎ
    group: か                  # グループ見出し
    occurrences:
      - id: chapter:parser:intro
        source: src/ch02.md
        count: 1
      - id: section:parser:tree
        source: src/ch02.md
        count: 3
  - key: AST
    yomi: null
    group: A
    occurrences:
      - id: null               # 最初の見出し id より前
        source: src/preface.md
        count: 1
```

- 番号やタイトルは持たない。必要な後工程は、同じ FULL_ID をキーにして idresolve の `id_map` と突き合わせる。
- スキーマは `docs/md_bookindex_spec.yaml` として、`md_inventory_spec.yaml` と並べて置く。

### 4.2 並べ替えとグループ（Python）

| 段 | 内容 |
|---|---|
| 第 1 キー | よみを正規化したもの: カタカナ → ひらがな、小書き → 並字、濁点・半濁点を外す、長音「ー」は無視する（決定） |
| 第 2 キー | 濁点・半濁点を残したよみ（「はし」→「ばし」→「ぱし」の順） |
| 第 3 キー | 見出し語の表記（コードポイント順） |
| 英字の語 | よみが無いときは英字グループで大文字小文字を区別せずに並べる |

グループ見出しは「記号・数字」「A」〜「Z」「あ」「か」「さ」「た」「な」「は」「ま」「や」「ら」「わ」「その他」の順に出す（英数字が先。この並びで固定し、設定キーは作らない）。「その他」はよみが無く並べられない語（漢字などを含む）。

### 4.3 ページ番号（Typst）

- 印は Lua フィルタが `#metadata("見出し語")<sem-index>` を前に付けた形に変換する（A は中身をそのまま後ろに出す。B は metadata だけ）。
- `{{printindex}}` は、pandoc 段が `*_bookindex.yaml` を読み、その順のエントリ列を raw typst に展開したものに置き換える。各エントリは `#sem-index-entry("見出し語")` を呼ぶ。
- `sem-index-entry`（`semantic_macros.typ` に追加）は `context` 内で `query(<sem-index>)` からその語の位置を集め、表示用のページ番号（`counter(page).at(loc)` と、そのページの番号形式）を重複なしで並べ、各番号を `link(loc)` で本文へのリンクにする。物理ページ番号（`loc.page()`）は使わない。
- 連続するページは `12–14` のように範囲にまとめる（`bookindex.page-range`）。
- 見出しの中に印があると、目次・柱で見出しが再描画されるたびに metadata も増え、目次のページが索引に載ってしまう。Lua フィルタは見出し内の印を見出しの直後へ移す（ページは見出しと同じになる）。

## 5. よみの辞書

毎回 `yomi=` を書かずに済むよう、レシピから辞書ファイルを指す。

```yaml
# index_terms.yaml
kind: bookindex_terms
terms:
  構文木: こうぶんぎ
  字句解析: じくかいせき
  AST: えーえすてぃー     # 英字の語にもよみを付けると、かなのグループに入る
```

- 優先順位は、本文の `yomi=` ＞ 辞書 ＞ 自動（見出し語がかな・英数字・記号だけのとき）。
- 自動読み（pykakasi / Sudachi など）は依存が増えるので入れない。
- 辞書にあって本文に無い語は無視する（索引に載せない）。

## 6. 出力ごとの扱い

| 出力 | 印（A / B） | `{{printindex}}` |
|---|---|---|
| PDF（Typst） | A: 中身を出す＋metadata ／ B: metadata のみ | 索引ページを組む（段組みは `bookindex.columns`） |
| HTML | A: 中身だけ残す ／ B: 破棄 | 既定は破棄。`bookindex.html: sections` なら「語 → 節番号」の一覧（リンクなし）を出す（`*_bookindex.yaml` の出現 #id ブロックと `id_map` を使う） |
| puremd / githubmd | A: 中身だけ残す（unwrap）／ B: 破棄 | 破棄 |
| pptx（pptmerge） | 対象外。ノートの MD ブロックに書いた印は pptmdexport で MD にそのまま出る | 対象外 |

## 7. レシピキー

```yaml
bookindex:
  terms: index_terms.yaml      # よみの辞書。レシピのディレクトリ基準。リスト可
  missing-yomi: warn           # warn（既定）/ error
  group-heads: true            # グループ見出し（A / あ / か …）を出す
  page-range: true             # 連続ページを 12–14 にまとめる
  columns: 2                   # PDF の索引ページの段数
  html: drop                   # drop（既定）/ sections
```

- 出力ファイル名は `output.bookindexfilename`（既定 `<mdfilename の stem>_bookindex.yaml`）。
- どのキーも省略できる。`bookindex:` セクションが無くても、印と `{{printindex}}` があれば既定値で動く。
- validate の既知キーと `recipe_key_reference.md` に追加する。`explain` にも出す。

## 8. 実装の部品

| 部品 | 内容 |
|---|---|
| `src/md_merge/bookindexcollect/` ＋ `_bookindex.py` | サブコマンド。収集・検査・並べ替え・グループ化・YAML 出力 |
| pandoc 段 | `*_bookindex.yaml` を読んで `{{printindex}}` を展開 |
| `filters/bookindex.lua` | span `{.index}`・`{{idx:}}` → metadata、見出し内の印の移動、非 Typst 出力での除去 |
| `semantic_macros.typ` | `sem-index-entry` と索引ページのレイアウト（グループ見出し・段組み・点線リーダー） |
| `_procedure.py` | `insertindex` 操作 |
| パイプライン / validate / explain | `bookindexcollect` の組み込みとキー追加 |
| ドキュメント | `md_bookindex_spec.yaml`（新規）、`spec/md_pipeline.md`、`notation_reference.md`、`recipe_key_reference.md`、`spec/output_formats.md`、`semantics.yaml` |
| テスト | 並べ替え（かな正規化）、検査、Lua 変換、Typst でのページ解決（PDF のテキスト抽出で確認） |

## 9. 決定の記録

| 項目 | 決定（2026-11-28 hiro） |
|---|---|
| 収集をどこで行うか | 独立サブコマンド `bookindexcollect`。pandoc を通さずに「索引語がどの #id ブロックに出ているか」を別の後工程に渡せるようにする |
| 長音「ー」 | 並べ替えの第 1 キーでは無視する |
| グループの並び | 英数字が先で固定（設定キーは作らない） |

未決事項は現時点でない。

## 10. 実装で草案から変えた点（2026-11-28）

| 項目 | 草案 | 実装 |
|---|---|---|
| 見出し語の同一性 | NFKC 正規化後の一致 | 空白の連続を 1 つにした文字列の完全一致。Lua 側（stringify）と揃えるため。span の中の強調記号・インラインコードの `` ` ``・エスケープは外し、スマート引用符・ダッシュは ASCII に戻す |
| YAML のヘッダ | `version: 1` / `recipe:` | ID インベントリに揃えて `schema_version: 1` / `source.config_yaml` |
| グループ | 記号・数字 / A〜Z / かな | 末尾に「その他」（よみの無い漢字の語）を追加 |
| `ppt_build` | 常に走る | `--pdf` のときだけ（`ppt_to_puremd` などと手順をそろえるため） |
| 印が無いとき | 書き出さない | 書き出さず、前回の索引データが残っていれば消す |
| 見出しの印と参照 | — | `{{title:}}` などの参照先・`{{sectionlist}}` には印を写さない（参照した場所まで索引に載るため） |

