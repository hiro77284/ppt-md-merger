# MD 結合パイプライン仕様（merge / idcollect / idresolve / render）

> [仕様書トップ](../md_merge_spec.md) — 共通オプション・入力/出力指定・ログ・JSON・dry-run の各仕様はトップを参照。

---

## merge

### 概要

yamlファイルからマージ対象のmdファイルリストとマージ設定情報を取得し、マージ処理を行う

### 使用例

```bash
pptmdmerge merge sample.yaml
```

### 固有オプション

| オプション      | 説明   | 必須   |
| ---------- | ---- | ---- |
| `--workdir` / `-w` DIR | input / output の相対パスをこのディレクトリ基準で解釈する | 任意 |
| `--strict` | 警告をエラーとして扱う | 任意 |
| `--no-copy-images` | 画像ファイルのコピーおよびパス書き換えを行わない | 任意 |
| `--image-dir` NAME | 画像コピー先サブディレクトリ名（既定: 空 = 出力 MD と同じディレクトリ） | 任意 |
| `--flatten-images` | すべての画像を `<outdir>/<image-dir>/` にフラット集約する。同名ファイルはサフィックスで衝突回避する | 任意 |
| `--no-copy-yamls` | YAML ファイルへのリンク `[text](x.yaml)` のコピーおよびパス書き換えを行わない（後述「YAML ファイルへのリンクのコピー」） | 任意 |
| `--yaml-dir` NAME | YAML ファイルのコピー先サブディレクトリ名（既定: `image-dir` と同じ） | 任意 |
| `--flatten-yamls` | YAML ファイルを `<outdir>/<yaml-dir>/` にフラット集約する | 任意 |
| `--overwrite-yamls` | 別の YAML ファイルが同じコピー先になったとき、警告して上書きする（既定は `_1` 連番で回避） | 任意 |
| `--clear-dir-before-merge` | image-dir 指定時、merge 前に image-dir 内を全削除する（**既定 on**。削除前に確認、後述） | 任意 |
| `--yes-clear-dir` | clear-dir-before-merge の削除確認を省略して削除する（承認とみなす）。`--force` とは別のオプション | 任意 |
| `--no-check` | チェックデータ（`output.checkfilename`）が存在しても insertmd 整合性チェックをスキップする | 任意 |
| `--force` | 既存の出力ファイルを上書きする | 任意 |

### 入力

* input.yaml 結合条件および結合対象mdファイルを指示する 

### 出力

* 結合後のmdファイル

### エラー条件

* 入力ファイルが存在しない
* 出力先に既存ファイルがあり、上書き不可

### 処理ステップ

| ステップ | 内容 |
| ------ | ---- |
| 入力解決 | 位置引数 `INPUT` で指定された YAML ファイルを読み込む |
| `fragment.dirs` 解決 | insertmd の MD を探すディレクトリ一覧。相対パスはレシピ YAML のあるディレクトリ基準で解決する。省略時は `workdir`（省略時は YAML ファイルの親ディレクトリ）を使う。警告は `workdir` が YAML のディレクトリと異なるときだけ出す（YAML の親なら `["."]` と同じ結果のため）。旧 `fragment.dirs` は非推奨（読み替えて警告）、`input.mddir` はエラー（[recipe_key_reference.md](../recipe_key_reference.md) の「旧 input セクション」） |
| ファイル収集 | `procedure` を走査し、`insertmd` はファイルパスを収集（ファイル名のレンジ展開を含む。後述）、`insertvar` は変数の値を引く（後述）、`chapter`/`section`/`subsection` はマーカーコメント行を、`insertvspace`/`insertpagebreak`/`insertvfill` は semantic リーフ記法（`{{vspace:N}}` 等）を生成する |
| 出力先解決 | `output.mdfilename` > `output.targetbasefilename`（`<base>_merged.md`）> 自動生成（`<yaml_stem>_merge.md`）の優先順で決定する。`output.outputdir` が指定されている場合はその下に配置する |
| 上書きガード | `--force` なしで出力先に既存ファイルがある場合はエラー（終了コード 1）とする |
| `--dry-run` | 上書きガードをスキップし、ファイルへの書き込みを行わず実行内容のみ表示する |
| `--strict` | MD ファイルが見つからない場合を warning ではなく error として扱い、処理を中断する（終了コード 3）|
| `--json` | 成功・エラーともに JSON 形式で標準出力へ出力する |

### insertmd ファイル名のレンジ展開（`[from-to]`）

`procedure` の `insertmd` に指定するファイル名には `[from-to]` 形式のレンジを 1 つ書ける。merge はこれを展開して複数ファイルの挿入に変換する（同じレシピ位置に、レンジ順で連続挿入される）。

```yaml
- insertmd: deck_slide[2-4]_md.md   # → deck_slide2_md.md, deck_slide3_md.md, deck_slide4_md.md
```

| 種別 | 例 | 展開 |
| ---- | -- | ---- |
| 数値 | `[2-4]` | `2`, `3`, `4` |
| 数値（降順） | `[4-2]` | `4`, `3`, `2` |
| 数値（ゼロ埋め） | `[01-03]` | `01`, `02`, `03`（桁幅を維持） |
| 単一英字 | `[a-c]` / `[A-C]` | `a,b,c` / `A,B,C`（降順も可） |
| 数値（残り全部） | `[1-END]` | `1` から数え、**存在するファイルだけ**（後述） |
| カンマ区切り | `[1,2,4-END]` | `1`, `2`, `4` 以降の存在するもの（後述） |

仕様・制約:

* **1 ファイル名につきレンジは 1 つだけ**展開する。2 つ目以降の `[...]` はリテラルとして残る（例: `z[1-3]_[4-6].md` は `[1-3]` のみ展開）。
* 英字レンジは from/to とも**単一文字**で、**大文字小文字が一致**している必要がある（`[a-C]` は不可）。
* 全角文字を含むレンジ、`[1-2-3]` のような不正書式は **ValueError** となり、merge ではその insertmd エントリを警告してスキップする。
* レンジを含まない通常のファイル名はそのまま 1 件として扱う。
* この展開は `checkgen` / `checkverify` / `validate` の insertmd 判定でも同様に行われる。

#### カンマ区切り（`[1,2,4-END]`）

`[...]` の中に番号・レンジをカンマで区切って並べられる。要素は「番号または単一英字」（`3` / `a`）、「`from-to`」、「`from-END`」のいずれか。

```yaml
procedure:
  - insertmd: sourcemd[1,2,4-END].md      # sourcemd1.md, sourcemd2.md, sourcemd4.md 以降の存在するもの
  - insertmd: chap[5,1-3].md              # chap5.md, chap1.md, chap2.md, chap3.md（書いた順）
```

* **書いた順**に要素を展開して連結する（並べ替えない）。
* 同じファイル名が 2 回以上出てきても（例: `[1,2,1-END]`）**除かず、出てきた回数だけ挿入する**（insertpptx の `slides` と同じ）。意図しない重複に気づけるよう、重複したファイル名を warning に出す。
* ファイルの有無の扱いは要素ごとに従来どおり: 明示した番号と `from-to` はファイルが無くても候補に残る（merge が「見つからない」警告、`--strict` ならエラー）。`from-END` の要素だけが**存在するファイルだけ**を採る。
* `from-END` の要素で 1 つも見つからなかった場合は、ほかの要素があるので warning ではなく info ログ（`[4-END] に該当するファイルが 1 つもありません`）。飛ばした番号・見つかった最大番号のログも `[4-END]` のように要素名付きで出る。
* `range-max` は `from-END` の要素に掛かる（`from-END` を含むリストなら書ける）。
* ゼロ埋めは要素ごとの桁幅（`[01,03-04]` → `01`, `03`, `04`）。カンマ前後の空白は無視する（`[1, 2, 4-END]` も可）。
* 空の要素（`[1,,2]` / `[1,]`）や不正な要素は ValueError（insertmd エントリを警告してスキップ、`validate` はレンジ不正を警告）。カンマなしの `[3]` は従来どおり書式エラー。全角のカンマ（`，`）も不可。
* `insertmdpages` でも同じ記法が使える。`from-END` を含まないリストは読み込み時に展開され、含むリストは merge 時に見つかったファイルの間に区切りが入る。
* 追加的な変更（従来カンマ入りは書式エラー）なので、レシピの `version` は上げない。insertpptx の `slides: 1, 4-END` と同じ並べ方。

#### 残り全部（`[from-END]`）

to に `END` を書くと「残り全部」になる。from から 1 ずつ数え、ファイルが見つかれば挿入し、見つからなければその番号を飛ばして次へ進む。数える上限は同じ項目の `range-max` で指定する（省略時 **99**）。

```yaml
procedure:
  - insertmd: sourcemd[1-END].md          # sourcemd1.md 〜 sourcemd99.md のうち存在するもの
  - insertmd: chap[01-END].md             # ゼロ埋めは from の桁幅（chap01.md, chap02.md, …）
    range-max: 30                         # 30 まで探す
```

* 存在判定は通常の insertmd と同じ解決規則（`fragment.dirs` を順に探す／絶対パス／レシピからの相対）。
* 飛ばした番号と、実際に見つかったファイルの最大番号を info ログに出す。飛ばした番号は「見つかった最大番号」より小さいものだけで、それより後ろは数えない（何も出さない）。
  例: 上限 99 で `sourcemd1.md` `2` `3` `5` が存在する → `→ 4 件（見つかった最大番号 5、探索上限 99）`、`スキップした番号: 4`。6〜99 は無視。
  連続した番号はまとめて表示する（`2-4, 6`）。
* 1 つも見つからなければ warning（`--strict` でも中断はしない）。
* from は数値のみ（`[a-END]` は不可）。`END` は大文字小文字を区別しない（`end` も可）。
* `range-max` は 1 以上の整数で、from 以上であること（不正なら ValueError としてその insertmd を警告してスキップ）。`[from-END]` 以外のファイル名に書いた `range-max` は無視され、`validate` が警告する。
* ファイルの有無で挿入内容が決まるため、`[from-END]` の展開は merge のファイル収集の時点（直前のステップで MD が書き出された後）に行う。
* `validate`（cropsrc の使用チェック）のように名前だけを見る処理では、from〜上限の全番号を候補として扱う。
* 追加的な変更（従来 `[1-END]` は書式エラー）なので、レシピの `version` は上げない。
* `END` は pptmerge の insertpptx `slides: 3-END`（スライド 3 から最後まで）と共通の語。`all`（単独で「全部」）とは使い分ける。

### レシピ YAML による merge オプションの指定

CLI オプションと同等の設定をレシピ YAML の `merge:` セクションに記述できる。CLI フラグが明示的に指定された場合はその値を優先し、省略された場合のみレシピの値を参照する。

```yaml
merge:
  copy-images: true            # 既定 true。false で --no-copy-images 相当
  image-dir: ""                # --image-dir 相当（既定: 空 = 出力 MD と同じディレクトリ）
  flatten-images: false        # --flatten-images 相当
  copy-yamls: true             # 既定 true。false で --no-copy-yamls 相当
  yaml-dir: images             # --yaml-dir 相当（省略時は image-dir と同じ）
  flatten-yamls: false         # --flatten-yamls 相当
  overwrite-yamls: false       # --overwrite-yamls 相当
  clear-dir-before-merge: true # 既定 true。image-dir が空でないとき merge 前に image-dir 内を全削除（削除前に確認）
  strict: false                # --strict 相当

output:
  force: false              # --force 相当（全サブコマンドに共通。merge セクションから移動）
```

#### copy-images / copy-yamls と旧キー no-copy-images / no-copy-yamls

コピー有無の標準キーは肯定形の `copy-images` / `copy-yamls`（既定 `true`）。旧来の否定形 `no-copy-images` / `no-copy-yamls` も引き続き受け付ける（`no-copy-images: true` は `copy-images: false` と同じ）。

- 肯定形と否定形を**両方**書いた場合、意味が一致していれば許容し、食い違っていれば**エラー**（merge は終了コード 2、`validate` もエラーとして報告）。例: `copy-images: true` と `no-copy-images: true` はエラー。
- CLI は従来どおり `--no-copy-images` / `--no-copy-yamls`。指定するとレシピの値に関係なくコピーしない。

#### clear-dir-before-merge

`merge.clear-dir-before-merge`（既定 **`true`**。`--clear-dir-before-merge` でも指定可）が有効、**かつ** `image-dir` が空でない場合、merge 処理（画像コピー）の前に画像ディレクトリ `<output.outputdir>/<image-dir>` の中身をすべて削除する。古い画像が残らないようにするための設定。

- **既定が `true`**。無効化するにはレシピで `clear-dir-before-merge: false` を指定する。
- **削除前の確認**: 削除対象があるとき、解決済みのフルパスと項目数を提示して確認を求める（`[y/N]`）。
  - `y` で削除して続行、それ以外（`n`・EOF 等）は **merge 全体を中止**（終了コード 1）。
  - 確認を省けるのは **`--yes-clear-dir`** だけ（承認とみなす）。`--force`（レシピの `output.force` も同じ）は既存出力ファイルの上書き用で、**削除の承認にはならない**。影響の性質（上書き＝同じ物の再生成 / 全削除＝既存物の消去）が違うため分けている。レシピ側に承認キーは設けない（毎回の実行時に明示する）。
  - 非対話環境（stdin が TTY でない）では、`--yes-clear-dir` がなければ確認できないため中止する。
  - パイプライン（`ppt_build` / `ppt_to_pdf` / `ppt_to_transfer` / `ppt_to_puremd` / `ppt_to_githubmd` / `ppt_to_notecom` / `crop_to_pdf`）では、**全処理を始める前**に一度だけ確認する（承認後は後段の merge ステップで再確認しない）。`--yes-clear-dir` もここで効く。
  - merge を含まないサブコマンドに `--yes-clear-dir` を付けた場合は警告して無視する。
  - 変更履歴: 2.0.5 までは単体 `merge` の `--force` で確認が省略されていた。`--force` だけで非対話実行していた場合は、`--yes-clear-dir` を追加する。
- 削除対象は image-dir の**中身**（ディレクトリ自体は残す）。
- `--dry-run` 時は削除しない。
- 安全のため、image-dir が出力ディレクトリ配下の真のサブディレクトリでない場合（`.` / `..` / 絶対パス等）は削除を中止しエラーを出す（merge は続行）。
- `image-dir` が空、または削除対象が無い場合は何もしない（確認も出さない）。
- merge 入力（include 先を含む）が参照する画像が image-dir 内にある場合は、merge 自身のコピー元を消してしまうため**削除をスキップして警告する**（確認も出さない）。`output.outputdir` を指定せず、ノートの `export-image: ../images/...` で書き出した画像を merge がそのまま参照する構成がこれに当たる。このとき image-dir 内の画像はコピーせずその場で参照する（`images/images/...` の入れ子は作らない）。抽出先と image-dir を分けたい場合は `output.outputdir`（例: `build`）を指定する。

---

### インクルード展開

MDファイル内に以下の構文が含まれる場合、対象ファイルを再帰的に展開して結合する。

```text
!include path/to/file.md
```

パスはインクルード元ファイルのディレクトリを基準とした相対パスまたは絶対パスで指定する。

> 注: インクルード展開は行単位で行い、コードフェンス（```）の内側も対象になる。コード例として `!include ...` を見せたい場合は表記を変える。書き方の詳細は [pandoc_filters.md の「コードブロックの書き方」](../pandoc_filters.md#コードブロックの書き方) を参照。

#### 循環検出

| 状態 | 動作 |
| ---- | ---- |
| 現在の呼び出しスタック上に同じファイルが存在する | 循環インクルードエラー（終了コード 1） |
| 別ブランチ（並列位置）で同じファイルを参照する | 許可 |

呼び出しスタックを `frozenset` で管理し、インクルード時に対象パスがスタック内に存在する場合のみ循環と判定する。これにより、同一ファイルを複数箇所から参照する並列インクルードは問題なく動作する。

#### インクルード先ファイルが存在しない場合

| モード | 動作 |
| ------ | ---- |
| 通常 | 警告を出力し、そのインクルード行をスキップして処理を継続する |
| `--strict` | エラーとして処理を中断する（終了コード 3） |

### 画像ファイルの処理

MDファイル内のローカル画像参照を検出し、画像を出力ディレクトリへコピーしたうえでパスを書き換える。URL・絶対パス・`#` アンカーで始まる参照は処理しない。

> 画像参照の書き換えは `merge` / `transfer` / `notecomexport` に別実装があり、対象記法と基準ディレクトリが揃っていない。現状の棚卸しと統一方針は [design_image_refs.md](../design_image_refs.md) を参照。

対象となる記法は次の 2 種。frontmatter の画像キーは [_imagerefs.py](../../src/md_merge/_imagerefs.py) の `FRONTMATTER_IMAGE_KEYS` が単一の真実源で、`transfer` / `notecomexport` も同じ一覧を使う。

| 記法 | 対象範囲 |
| ---- | -------- |
| `![alt](ref)` | 本文（frontmatter 以外） |
| `hero:` / `notecom_cover:`（値は `<path>` または `"<path>"`） | 先頭の `---` … `---` で囲まれた YAML frontmatter 内のみ。開始 `---` の前に空行と HTML コメント（`<!-- md_merge_rawtitle: ... -->` 等）があってもよい。キー名は大文字小文字を区別しない。引用符の有無は保持する |

#### 非対応の記法

次の形式はパス書き換え・コピーのいずれも行わず、原稿の記述がそのまま素通しする（警告も出ない）。画像は `![alt](パス)` 形式で、パスにスペースを含めずに書くこと。

| 非対応 | 例 |
| ---- | -- |
| title 付き | `![alt](a.png "キャプション")` |
| パスにスペースを含む | `![alt](my image.png)` |
| `<...>` 囲みのパス | `![alt](<my image.png>)` |
| 参照リンク形式 | `![alt][ref]` ＋ `[ref]: a.png` |
| HTML の `<img>` タグ（transfer は githubmd の出力に限り `src` を対象にする） | `<img src="a.png">` |

対応するのは `![alt](ref)` と、その直後に続く pandoc 属性（`{ width=100% }` 等）のみ。判断の経緯は [design_image_refs.md](../design_image_refs.md) の §6.5 を参照。

#### 画像ファイル不存在警告

相対パスまたは絶対パスで参照している画像ファイルが、実際には存在していない場合は警告を出す。

#### コピー先の決定

| オプション | 動作 |
| ---------- | ---- |
| なし（既定） | `<outdir>/images/` に `fragment.dirs` の先頭からの相対構造を保持してコピーする（`image-dir` の既定値は `images`） |
| `--image-dir NAME` | コピー先として `<outdir>/NAME/` サブディレクトリを使用する。レシピで `image-dir: ""` と空文字を明示すると `<outdir>/` 直下に置く |
| `--flatten-images` | すべての画像を `<outdir>/<image-dir>/` にフラット集約する（相対構造を保持しない） |
| `--image-naming MODE` | コピー名の変換。`preserve`（既定・元名のまま）/ `sanitize`（NFKC 正規化・小文字化して非 ASCII 連続を `-` に畳む。空になれば `img`） |
| `--image-collision MODE` | 衝突時の扱い。`rename`（既定・`_1`, `_2` … を付けて回避）/ `overwrite`（警告して上書き）。`--overwrite-images` は後者の非推奨エイリアス |
| `--no-copy-images` / `merge.copy-images: false` | 画像のコピーおよびパス書き換えを行わない（旧キー `no-copy-images: true` も可） |

#### 「衝突」の定義

衝突とは **同一実行内で別のソース画像が同じコピー先になること**（例: 別ディレクトリにある同名ファイルをフラット集約した場合）。前回実行で置かれた同名ファイルの上書きは衝突ではない（同じ原稿から同じ画像を出すのだから上書きして再現するのが正しい）。この区別により、`rename` / `overwrite` のどちらでも**再実行は冪等**になり、連番が実行ごとに増えていくことはない。命名変換（`image-naming`）と衝突回避（`image-collision`）は直交した設定で、`transfer` 側も同じ 2 軸（`transfer.image_naming` / `transfer.image_collision`）を持つ。

#### パス書き換え

コピー後、MD内の参照パスを出力 MD ファイルからの相対パス（`/` 区切り）に書き換える。

#### 重複コピーの防止

同一ソースファイルが複数箇所から参照された場合、コピーは1回のみ行い、すべての参照を同じコピー先パスに書き換える。

#### YAML ファイルへのリンクのコピー

本文に書いた YAML ファイルへの通常リンク `[text](path.yaml)`（拡張子 `.yaml` / `.yml`、画像の `![...]` は除く）も、画像と同じ規則でコピーしてパスを書き換える。入力欄定義のように、MD と組で使うデータファイルを結合済み MD と同階層に揃えるため。

```markdown
<!-- #inputs -->
![入力欄背景](../images/レシプロ入力欄機能_slide2.png)
[入力欄定義](../mds/レシプロ入力欄機能_slide2.yaml)
<!-- /inputs -->
```

設定は画像と独立した 4 キーで行う（CLI 同名フラグが優先）。

| レシピキー / CLI | 動作 |
| ---------- | ---- |
| `merge.yaml-dir` / `--yaml-dir NAME` | コピー先 `<outdir>/NAME/`。**省略時は `image-dir` と同じ**（画像と同じディレクトリに入る） |
| `merge.flatten-yamls` / `--flatten-yamls` | フラット集約（相対構造を保持しない）。省略時は `fragment.dirs` 先頭からの相対構造を保持 |
| `merge.overwrite-yamls` / `--overwrite-yamls` | 衝突時に警告して上書き（既定は `_1`, `_2` … で回避）。衝突の定義は画像と同じ |
| `merge.copy-yamls: false` / `--no-copy-yamls` | YAML のコピーおよびパス書き換えを行わない（旧キー `no-copy-yamls: true` も可） |

URL・絶対パス・アンカーは画像と同じく対象外。命名変換は `image-naming` に従う。frontmatter 内は対象外。`clear-dir-before-merge` が削除するのは `image-dir` だけなので、`yaml-dir` を別にした場合そのディレクトリは削除されない（`yaml-dir` 内にある参照元 YAML は、画像と同じくコピーせずその場で参照する）。

### 章見出しマーカーの挿入

`procedure` に `chapter` / `section` / `subsection` を記述すると、結合済み MD にマーカーコメント行を挿入する。

#### レシピ YAML の記述形式

```yaml
procedure:
  - chapter: "1"        # マーカーに埋め込む値（引用符は除去される）
    title: 序論         # title 項目（省略可）
  - insertmd: intro.md
  - section: "1.1"
    title: 背景
  - subsection: "1.1.1"
    # title 省略 → 空値
  - chapter: "+"
    id: "doc:solve"    # 任意 ID（PART:LOCAL）。省略時は自動採番
    title: 解決すべき問題とは？
```

#### 挿入される行のフォーマット

```text
<!-- md_merge {{chapter:VALUE}} {{title:TITLE}} -->
{{#id:chapter:AUTOCHAPTER:AUTOID_N}}
# TITLE
```

3行セットで挿入される。`chapter` の部分と見出し `#` の数は操作の種別に対応する。

#### `id` キー（任意 ID の指定）

`id: PART:LOCAL` を指定すると、`{{#id:TYPE:PART:LOCAL}}` を生成する（自動採番の代わり）。`{{num:TYPE:PART:LOCAL}}` / `{{label:...}}` で安定的に参照でき、章の追加・削除で番号がズレても参照が壊れない。

- 書式は `PART:LOCAL`（各部は空・`:`・`{`・`}`・空白を含まない）。例 `id: "doc:solve"` → `{{#id:chapter:doc:solve}}`。
- 省略時、または書式が不正なときは警告を出して従来どおり `AUTOCHAPTER:AUTOID_N` に自動採番する（後方互換）。
- FULL_ID（`TYPE:PART:LOCAL`）は idcollect の一意制約に従う（重複はエラーで検出）。

| 操作 | `#id:` の種別 | 見出しレベル |
| --------- | ------------- | ----------- |
| `chapter` | `chapter` | `#` |
| `section` | `section` | `##` |
| `subsection` | `subsection` | `###` |

| フィールド | 内容 |
| ---------- | ---- |
| `VALUE` | レシピの同名フィールドの値。引用符（`"` / `'`）は除去する |
| `TITLE` | `title` フィールドの値。未定義の場合は空値 |
| `AUTOCHAPTER` | リテラル文字列 `AUTOCHAPTER`（固定） |
| `AUTOID_N` | `N` は `chapter`/`section`/`subsection` 共通の登場順連番（1 始まり） |

### #id の自動付与（`indexer.autoid`）

`indexer.autoid: true` のとき、merge は結合済み MD の見出しのうち `{{#id:}}` の無いものに ID マーカーを自動で付ける。以後は通常どおり idcollect → idresolve → render が番号を振るので、**#id を書いていないプレーンな MD にも章・節番号が付く**。原稿 MD は書き換えない（結合済み MD にだけ入る）。

```yaml
indexer:
  pptxnumbering: idresolve   # no（既定）のままだと見出しが置き換わらない（validate / merge が警告）
  autoid: true               # 既定 false
```

| 見出し | 付ける ID |
| ------ | --------- |
| `# ...` | `{{#id:chapter:AUTOHEAD:N}}` |
| `## ...` | `{{#id:section:AUTOHEAD:N}}` |
| `### ...` | `{{#id:subsection:AUTOHEAD:N}}` |

- `N` は付けた順の連番（1 始まり、種別共通）。ID 行は見出しの直前の行に入る。
- **直前の行に `{{#id:...}}` がある見出しは飛ばす**（手書きの ID、procedure の `chapter`/`section`/`subsection` が入れる見出し、`{{#id:...}} {{nonum}}` で番号を付けない見出し）。render が ID と見出しを結び付ける規則と同じ。
- 対象外: `####` 以下、`` ``` `` / `~~~` フェンスの中、複数行の HTML コメントの中、YAML frontmatter の中。`#` の後に空白が無い行（`#tag` 等）は見出しではない。
- 自動の ID は章の追加・削除で番号がずれるので、`{{num:}}` / `{{label:}}` で参照する見出しには手で ID を書く。
- PART 名 `AUTOHEAD` は予約語。原稿に `{{#id:TYPE:AUTOHEAD:...}}` があると merge はエラーで止まる。
- 章（`#`）より前に節（`##`/`###`）があると、番号は `0.1` のように 0 章から始まる（merge が警告する）。
- pptx のスライドタイトルには効かない（pptmerge は結合済み MD を読まない）。ノートから来た見出しを自動で採番すると、PDF などには番号が付くが結合 pptx のタイトルには付かない。

### procedure の条件付き適用（`when:`）

`procedure` の各項目（操作の種類を問わない）に `when:` を書くと、条件を満たすときだけその項目を適用する。`when:` が無い項目は従来どおり常に適用する。

```yaml
procedure:
  - insertpptx: blog_only.pptx
    when:
      command: [ppt_to_puremd, ppt_to_transfer]   # このサブコマンドで起動したときだけ
  - insertmd: print_note.md
    when:
      not_command: ppt_to_pdf                     # このサブコマンドで起動したときは除外
  - chapter:
    title: おまけ
    when:
      var: extra                                  # 変数 extra が真のときだけ（--var extra など）
  - insertmd: print_only.md
    when:
      var: EDITION=print                          # vars: の EDITION が print のときだけ
```

| キー | 適用条件 |
| ---- | -------- |
| `command` | 起動したサブコマンドが列挙したいずれかである |
| `not_command` | 起動したサブコマンドが列挙したいずれでもない |
| `var` | 列挙した条件式のいずれかが真である。条件式は `{{#if:…}}` と同じ `NAME` / `!NAME` / `NAME=VALUE` / `NAME!=VALUE` |

- 値は文字列 1 つ、または文字列のリスト。リスト内は OR、キー同士は AND。
- **サブコマンドはトップレベルで起動したコマンド名で照合する。** パイプラインは各段に同じ引数を渡すため、`ppt_to_pdf` の中の merge 段では command は `ppt_to_pdf` になる。逆に `merge` を単独実行すると command は `merge` なので、`command: [ppt_to_puremd]` の項目は除外される。`githubmd` は puremd の別名ではなく独立したサブコマンドなので、`command: [puremd]` は `githubmd` 単独実行には一致しない。
- **`ppt_build` は選んだ出力に対応する `ppt_to_*` の名前で照合する**（`--pdf` → `ppt_to_pdf`、`--githubmd` → `ppt_to_githubmd` 等）。出力ごとに残る項目が異なるとエラーになる（[ppt_build](pipelines.md#ppt_build) を参照）。`--pptx` の `pptmerge` 段だけは別の結合なので `pptmerge` の名前で照合する。
- `var` の変数はレシピの `vars:` に、全サブコマンド共通の `--var NAME=VALUE`（`--var NAME` だけなら true）を上書きしたもの。真偽判定は行単位の IF ブロックと同じ（偽 = 未定義 / null / 空文字 / false / 文字列 `false`・`0`・`no`・`off`・`none`・`null`）。
- 旧 `tag` / `not_tag`（`--tag`）は廃止した。`when:` に書かれていると読み込み時・validate ともにエラーになる。`tag: X` は `var: X`、`not_tag: X` は `var: '!X'` に、`--tag X` は `--var X` に置き換える（`!` で始まる値は YAML のタグ記法と衝突するので引用符で囲む）。
- 条件判定はレシピ読み込み直後に 1 回だけ行い、除外した項目は procedure から取り除いてから後段に渡す（除外した項目は info ログに `procedure[N] (...) をスキップ` と出る）。章・節を除外すると、以降の番号はそのぶん詰まる。
- 対象: `merge`、`pptmerge`（`--preprocess` の前処理対象も含む）、パイプラインの insertmd ドリフトゲート。`checkgen` / `checkverify` / `validate` は条件を無視して**全項目**を対象にする（チェックデータはどの組み合わせで実行しても照合できるよう全項目分を作る）。
- `pptpdfexport` / `pptimgexport` / `pptmdexport` は procedure を参照しない（`source.cropsrc` が対象）ので、除外した pptx の書き出しはそのまま行われる。
- 実装は `src/md_merge/_conditions.py`。

#### 複数項目にまとめて掛ける（`group:`）

version 2 では `- group:` の下に procedure の項目をリストで書いて束ね、`when:` を 1 回だけ書ける。条件を満たさなければグループ内の項目がすべて除外される。

```yaml
procedure:
  - insertmd: q1.md
  - group:                                    # レシプロマーカー向けでないときだけ、解答をまとめて末尾に置く
      - insertpagebreak
      - insertmd: answer_slide2_md.md
      - insertvspace: 2
      - insertmd: answer_slide3_md.md
        when:
          command: ppt_to_pdf                 # 項目自身の when: はグループの条件と AND
      - insertvfill
    when:
      var: TARGET!=RECIPRO
    description: 解答（非レシプロ向け）
```

- group 要素に書けるキーは `group`（値は項目のリスト。空は不可）・`when`・`description` だけ。操作キーや `slides` などを同じ要素に書くとエラー。
- 入れ子にできる。内側の項目は、外側から自分までの全グループの `when:` と自分の `when:` をすべて満たすときだけ適用される。
- `when:` の無い group も書ける（`description:` を付けて見出し代わりに束ねるだけ）。
- group は読み込み時に展開され、元の位置に子の項目がそのまま並んだのと同じになる。`checkgen` / `checkverify` / `validate` は他の `when:` と同じく条件を無視して全項目を対象にする。
- エラー・警告の位置は `procedure[3].group[1]` のように示す。スキップ時の info ログの `procedure[N]` は展開後の位置。
- version 1 のレシピでは使えない（エラー）。
- 入れ子は 1 段までを推奨する（2 段以上は `validate` が警告する）。

### 切り替え用の変数の宣言（`params:`）

`when.var` や `{{#if}}` で切り替えに使う変数は、トップレベルの `params:` で型・取りうる値・既定値つきで宣言できる。`vars:`（文字を埋める置換用）とは分けて書く。

```yaml
params:
  TARGET:
    values: [PDF, RECIPRO]   # 取りうる値（文字列）
    default: PDF
    description: 最終出力。RECIPRO はレシプロマーカー向け
  MULTISTEP:
    type: bool               # true / false
    default: false
  AUDIENCE:
    type: string             # 任意の文字列（値は検査しない）
```

- 宣言のキーは `type`（`bool` / `string`）・`values`（文字列のリスト）・`default`・`description`。`type` と `values` は同時に書けない。どちらも無ければ `string`。
- `values` の値は文字列で書く。`ON` / `OFF` / `yes` / `no` を引用符なしで書くと YAML の真偽値になるのでエラーにする（`'ON'` と書く）。
- `--var` で渡さなかった param は `default` を値とする（`default` が無ければ未定義＝偽）。bool の値は `true` / `false` に正規化される（`--var MULTISTEP` / `--var MULTISTEP=yes` は `true`）。
- **`params:` があるレシピでは、宣言に反する使い方を読み込み時にエラーにする**（どのサブコマンドでも）。
  - `params:` の書式の誤り、同じ名前を `vars:` と `params:` の両方に書くこと。
  - `--var` の名前が `params:` にも `vars:` にも無い、値が取りうる値でない（`--var TARGET=RECIPLO` など）。
  - `when.var` や MD / ノートの `{{#if}}` が、宣言の無い名前（`TAGRET` など）や取りうる値でない比較値を使っている。
- `params:` の無いレシピの動作は従来どおり（未定義の変数は偽）。`validate` は宣言の無い変数を警告する。
- 宣言の一覧は `pptmdmerge validate recipe.yaml --list-params` で表示できる。
- 追加的な変更なので、レシピの `version` は 2 のまま。

### 条件ブロック（行単位の切り替え）

insertmd ファイルの中では、単独行のタグ `{{#if:NAME}}` … `{{#else:NAME}}` … `{{#endif:NAME}}` で囲んだ行を、レシピ `vars:`（`--var NAME=VALUE` で上書き可）の値によって残す／削る。項目単位の `when:` に対し、こちらはファイル内の行単位の切り替え。

```markdown
{{#if:EDITION=student}}
> 演習問題の解答は巻末にあります。
{{#else:EDITION}}
> 解答例は講師用資料を参照。
{{#endif:EDITION}}
```

```text
pptmdmerge merge recipe.yaml --var EDITION=student
```

- 各ファイル（`!include` 先も）を読んだ直後、`!include` の展開・画像コピーより先に処理する。偽のブロック内の `!include` や画像は読み込まない。
- フェンスコード（` ``` ` / `~~~`）の中のタグは解釈しない。
- タグの文法エラー（対応しない endif など）は、ファイル名と行番号を出して merge を失敗（終了コード 1）にする。
- 記法・真偽の判定・ネストの規則は [conditional_block_process.md](../conditional_block_process.md#32-条件ブロック)。

### 変数の値の挿入（insertvar）

`- insertvar: NAME` と書くと、変数 `NAME` の値（文字列）を結合済み MD の**その位置にそのまま挿入**する。insertmd がファイルの中身を挿入するのに対し、こちらはレシピ側に書いた文字列を挿入する。主な用途は frontmatter の挿入（transfer / notecomexport 向けの title・tags・hero などをレシピで与える）。

```yaml
vars:
  TITLE: 情報整理の基本
  FRONTMATTER: |
    ---
    title: "{{v:TITLE}}"
    tags: [情報整理, 図解]
    hero: images/hero.png
    ---
params:
  WEB:
    type: bool
    default: false
procedure:
  - insertvar: FRONTMATTER
    when:
      var: WEB                   # Web 向けのときだけ frontmatter を付ける
  - insertmd: deck_slide[1-5]_md.md
```

- 値は `vars:` に、`--var` と `params:` の既定値を反映したもの（`when.var` と同じ）。複数行は YAML のブロック文字列 `|` で書く。値が文字列でない（マッピング・リスト）場合と、変数が未定義の場合は警告してスキップする（数値などのスカラーは文字列にする）。
- insertmd のファイルと同じく、値の前に出所コメント `<!-- source: var:NAME -->` を付け、値の末尾に改行が無ければ補う。
- 値の中の `{{#if}}` 条件ブロックは insertmd と同様に評価する。`{{v:NAME}}` は後段の `render` が置換する（上の例の `title`）。`!include` は展開しない。
- 値の中の画像参照（本文の `![](...)` と frontmatter の `hero` / `notecom_cover`）は**レシピのディレクトリ基準**で解決し、insertmd と同じく画像ディレクトリへコピー・書き換える。
- `when:` / `group:` はほかの項目と同じく使える。`pptmerge` では無視する（MD 専用の操作）。checkgen / checkverify の対象外（ファイルではないため）。
- PDF / HTML などの pandoc 出力では、frontmatter は insertmd のものと同じく `pandoc` 段で取り除かれる（`<!-- source: -->` 直後の `---` ブロック）。`puremd` → `transfer` / `notecomexport` には残る。
- `validate` は、`vars:` / `params:` に無い変数名の insertvar を警告し、値の中の `{{#if}}` / `{{v:}}` / 番号マーカーも MD と同じく検査する。insertvar で使う param は「未使用」とみなさない。
- 追加的な変更なので、レシピの `version` は 2 のまま（version 1 では `operation: insertvar` ＋ `varname:`）。

### 行空け・改ページの挿入（insertvspace / insertpagebreak / insertvfill）

`procedure` に以下の操作を書くと、結合済み MD の**その位置に semantic リーフ記法を独立段落として挿入**する。MD ファイル間の行空け・改ページ調整を、原稿 MD 本文とは別に、正規の YAML として記述できる。挿入されたマーカーは後段で出力形式ごとに lower される（`puremd` で MD、`semantic-leaf.lua` で PDF/HTML。[fenced div／リーフ記法の仕様](../design_semantic_lowering.md)参照）。

| 操作 | 値 | 挿入されるマーカー | 意味 |
|---|---|---|---|
| `insertvspace` | 数値=baselineskip 単位の倍（整数/小数、省略時 1）、または単位付き長さ `5mm` / `1.5cm` 等 | `{{vspace:N}}` | 垂直スペース |
| `insertpagebreak` | なし | `{{pagebreak}}` | 改ページ |
| `insertvfill` | なし | `{{vfill}}` | 残り高を埋める |
| `insertvfillpagebreak` | なし | `{{vfill}}` + `{{pagebreak}}` | 残り高を埋めて改ページ（insertvfill + insertpagebreak の略記。version 2 以降） |
| `insertindex` | なし | `{{printindex}}` | 巻末索引の位置。pandoc 段が索引ページに置き換える（[bookindexcollect](#bookindexcollect)） |

```yaml
procedure:
  - insertmd: a.md
  - insertvspace: 0.5              # {{vspace:0.5}} を挿入
  - insertpagebreak
  - insertmd: b.md
  - insertvfill
```

#### 下を埋めて改ページ（insertvfillpagebreak）

`- insertvfillpagebreak` は `- insertvfill` と `- insertpagebreak` の 2 行を 1 行で書く略記（version 2 以降）。ページの残りを空白で埋めてから改ページする（`insertmdpages` がファイルの間に挟む区切りと同じ）。

```yaml
procedure:
  - insertmd: a.md
  - insertvfillpagebreak       # = - insertvfill と - insertpagebreak
  - insertmd: b.md
```

- 値は取らない（`- insertvfillpagebreak` または `- insertvfillpagebreak:`）。値を書くとエラー。
- 読み込み時に `insertvfill` + `insertpagebreak` の 2 項目へ展開されるので、`merge` 以降・`explain`・`validate` からは 2 行で書いた場合と区別できない。`pptmerge` では insertvfill / insertpagebreak と同じく無視される。
- `when:` は展開した 2 項目の両方に掛かる。`group:` の中にも書ける。`description` などその他の兄弟キーは先頭の insertvfill にだけ残る。
- 追加的な変更なので、レシピの `version` は上げない。version 1 のレシピでは使えない（エラー）。

`insertvspace` の値が数値でも単位付き長さでもない・負値の場合は警告して `1` を使用する。各出力形式での挙動: PDF は `\par\vspace{N\baselineskip}`（単位付きは `\par\vspace{5mm}` のようにそのまま）/ `\newpage` / `\vspace*{\fill}`、HTML は対応する `<div class>`（vspace は `height`。数値=`em`、単位付き=その単位）、MD（puremd）は vspace/pagebreak/vfill をいずれも破棄する（v1.0.3 までは pagebreak を `---` に変換していた）。

#### MD ごとに改ページして並べる（insertmdpages）

`- insertmdpages: <ファイル名>` は、`insertmd` と同じファイル名（`[from-to]` レンジ可）を展開し、**各 MD の間に `insertvfill` と `insertpagebreak` を挟んだ** insertmd の並びの略記（version 2 以降）。MD ファイルごとに改ページしたいときに使う。

```yaml
procedure:
  - insertmdpages: sourcemd[1-3].md
```

は次と同じ:

```yaml
procedure:
  - insertmd: sourcemd1.md
  - insertvfill
  - insertpagebreak
  - insertmd: sourcemd2.md
  - insertvfill
  - insertpagebreak
  - insertmd: sourcemd3.md
```

- 区切りはファイルの**間**にだけ入る（先頭・末尾には入らない）。ファイルが 1 つ（レンジなし、または `[1-1]`）なら `insertmd` 1 つと同じ。
- 読み込み時に展開されるので、`merge` 以降・`explain`・`validate` からは上の並びと区別できない（スキップ時の info ログや explain の番号は展開後の位置）。
- `[from-END]`（「残り全部」、前述）の場合は存在するファイルが merge 時まで決まらないので、読み込み時には insertmd 1 つのまま残し、merge のファイル収集で**見つかったファイルの間**に `insertvfill` + `insertpagebreak` を挟む（飛ばした番号の位置には入らない）。`range-max` も書ける。`explain` では `insertmdpages <ファイル名>` の 1 項目として表示される。`pptmerge` では insertmd と同じく無視される。
- `when:` は展開したすべての項目（区切りを含む）に掛かる。`group:` の中にも書ける。`description` などその他の兄弟キーは先頭の insertmd にだけ残る。
- 値が文字列でない・値を省略した・`mdfilename` キーを併記した場合はエラー。レンジの書式が不正な場合は insertmd と同じ扱い（その値の insertmd 1 つとして merge が警告してスキップする）。
- 追加的な変更なので、レシピの `version` は上げない。version 1 のレシピでは使えない（エラー）。

#### 見出し内の強制改行（`{{br}}`）

章・節タイトルの途中に `{{br}}` を書くと、その位置で**強制改行**する。長いタイトルが単語の途中で折り返して見栄えが悪くなるのを、著者が改行位置を指定して防ぐためのマーカー。タイトルのテキストにインラインで埋め込む（`chapter` 操作の見出し文字列や、pptx ノートの見出しに直接記述）。大文字小文字は区別しない（`{{BR}}` / `{{Br}}` も同じ）。表紙（`cover-md`）の `{{v:COVER_SUBTITLE}}` などに差し込む変数の値に書いてもよい（PDF の文書プロパティでは空白になる。`docs/spec/output_formats.md`「PDF の文書プロパティ」）。

各出力形式での挙動:

| 形式 | 変換 | 備考 |
|---|---|---|
| PDF (Typst) | `#linebreak();` | 見出しの中だけ改行になる。目次・柱（running head）・PDF しおりでは `semantic_macros.typ` の show ルールで消える |
| HTML | `<br>` | 見出し `<h1>`〜内で改行 |
| MD (puremd/GFM) | （除去） | 改行位置の指定は PDF の固定幅組版向けで、表示幅が可変な Web（transfer / notecomexport の入力）では不要なため破棄する。空白も入れない（`問題解決に役立つ{{br}}情報整理` → `問題解決に役立つ情報整理`） |
| pptx スライドタイトル | （除去） | `pptmerge` がスライドタイトルを置換する際、タイトル文字列中の `{{br}}` は除去する（タイトルは1行に収めるため。`{{ br }}` のような空白入りも許容） |

変換は pandoc の場合 `filters/semantic-break.lua`（インライン。`semantics.yaml` の他リーフと異なり Str を分割）、GFM は `semantics.yaml` の `leaves.br`（`gfm.drop: true`）を puremd が処理する。あわせて章タイトルは `\hyphenpenalty=10000` 等で単語途中のハイフン改行を抑止している。

注: 見出し以外の本文中（表紙の変数の値を含む）に `{{br}}` を書いた場合も、PDF（Typst）では `#linebreak();` で改行する。HTML では常に `<br>`、GFM では常に除去。

#### `VALUE` による番号の加算・リセット

`chapter` / `section` / `subsection` の `VALUE` は、`idresolve` での番号付けを制御する（カウンタは 0 始まり）。

| `VALUE` の指定 | 挙動 |
| -------------- | ---- |
| `"+"`（または省略・空） | そのレベルのカウンタを **+1**（既定） |
| 整数（例 `"0"`, `"5"`, `"-1"`） | そのレベルのカウンタを **その値にリセット**。当該見出しの番号もその値になる |
| 上記以外（例 `"1.1"` のような値） | 後方互換のため **+1** として扱う（リセットしない） |

例：`chapter: "0"` を挟むと以降の章番号が 0 に戻り、次の `chapter: "+"` で 1 から再開する。section/subsection のカウンタは上位の章が変わると 0 に戻る点は従来どおり。

リセット値は `idcollect` が生成する inventory YAML のエントリに `numbering_op` フィールドとして記録され（`"+"` の場合は省略）、`idresolve` がこれを参照する。

上記レシピの出力例：

```text
<!-- md_merge {{chapter:1}} {{title:序論}} -->
{{#id:chapter:AUTOCHAPTER:AUTOID_1}}
# 序論

<!-- source: intro.md -->
…intro.md の内容…

<!-- md_merge {{section:1.1}} {{title:背景}} -->
{{#id:section:AUTOCHAPTER:AUTOID_2}}
## 背景

<!-- md_merge {{subsection:1.1.1}} {{title:}} -->
{{#id:subsection:AUTOCHAPTER:AUTOID_3}}
###
```

---

## idcollect

### 概要

`merge` で生成した結合済み MD ファイルを読み込み、`{{#id:...}}` マーカーを抽出して ID インベントリ YAML を生成する。入出力パスは入力 YAML の `output` セクションから取得する。

### 使用例

```bash
pptmdmerge idcollect recipe.yaml
```

### 固有オプション

| オプション | 説明 | 必須 |
| ---------- | ---- | ---- |
| `--workdir` / `-w` DIR | input / output の相対パスをこのディレクトリ基準で解釈する | 任意 |
| `--force` | 既存のインベントリファイルを上書きする | 任意 |

### 入力

| 項目 | 説明 |
| ---- | ---- |
| 入力 YAML | `output.mdfilename` で結合済み MD のファイル名を、`output.idcollectfilename` でインベントリ出力先ファイル名を指定する。どちらも省略した場合は `output.targetbasefilename` から自動生成する |
| 結合済み MD | `output.outputdir / output.mdfilename` で解決されるファイル。事前に `merge` で生成しておく必要がある |

### 出力

* `output.outputdir / output.idcollectfilename` にスキーマ `md_inventory_spec.yaml` 準拠の YAML ファイルを出力する

### エラー条件

* 入力 YAML に `output.mdfilename` も `output.targetbasefilename` も未定義
* 入力 YAML に `output.idcollectfilename` も `output.targetbasefilename` も未定義
* 結合済み MD ファイルが存在しない
* 出力先に既存ファイルがあり、`--force` 未指定

### マーカーフォーマット

```text
{{#id:<IDENTIFIER_TYPE>:<PART_ID>:<LOCAL_ID>}}
```

| フィールド | 説明 |
| ---------- | ---- |
| `IDENTIFIER_TYPE` | `chapter` / `section` / `subsection` / `image` / `var`。採番の種類を決める（番号が付くのは `chapter` / `section` / `subsection` / `image` だけ。[採番ロジック](#numberinglabel-付与ロジック)）。未知の値は警告を出したうえで受け入れ、処理を続行する（番号・label は空） |
| `PART_ID` | パート識別子（FULL_ID の一部として使うだけで、意味は持たない。`AUTOHEAD` は予約語） |
| `LOCAL_ID` | ローカル識別子 |

3 つの部は最初の 2 つの `:` で区切る。`IDENTIFIER_TYPE` と `PART_ID` には `:` を含められないが、`LOCAL_ID` は `:` を含んでよい（例: `{{#id:section:p:a:b}}` は `LOCAL_ID` = `a:b`）。どの部も空にはできない。

#### FULL_ID の重複

同じ FULL_ID の `{{#id:}}` が結合済み MD に 2 回以上あると、`idcollect` が出現位置（行番号と `source`）を並べて警告する（エラーにはしない）。重複したままだと採番は出現ごとに進むが、render の見出し置換と参照（`{{num:}}` 等）はどちらも**後に出たほうの 1 件**に結び付くため、番号や参照が黙ってずれる。pptmerge（idresolve）はノートのマーカーごとに「resolved に N 件あります」と警告し、そのスライドのタイトルは置換しない。

#### 別名（`{{alias:名前}}`）

`{{#id:}}` と同じ行に `{{alias:名前}}` を書くと、その ID に別名が付き、参照を `@名前` で書ける。

```markdown
{{#id:section:guide:install}} {{alias:install}}
## 導入

詳しくは {{label:@install}} を参照。
```

- TYPE・PART・LOCAL を後で変えても（ファイル名・スライド番号由来の ID を付け直しても）、別名を変えなければ参照は壊れない。
- 使える参照: `{{num:@名前}}` / `{{title:@名前}}` / `{{label:@名前}}` / `{{rawtitle:@名前}}`（MD 本文・見出し）、`{{num:}}` / `{{title:}}` / `{{label:}}`（pptx ノート）、`{{enclosenum:@名前}}` / `{{titlelabel:@名前}}`（pptmerge idresolve）。FULL_ID での参照もそのまま使える。
- 名前には空白・`:`・`@`・`{`・`}` を使えない（日本語は可）。使えない名前は警告して無視する。
- 別名は文書全体で一意にする。同じ別名が複数の ID にあると `idcollect` が警告し、参照は後に出たほうに結び付く。
- 1 行に `{{#id:}}` が複数あるときは、先頭の ID に付く（警告）。`{{#id:}}` の無い行の `{{alias:}}` は効かない（`validate` が警告）。
- render はマーカーを出力から除去する。inventory / resolved のエントリには `alias` フィールドとして入る。

#### 形式が不正なマーカー

`{{#id:` で始まり `}}` で閉じているが上の形式になっていないもの（`{{#id:section:PARTonly}}` のように部が 2 つ以下、`{{#id:section::s}}` のように空の部がある等）は **ID として登録されない**（inventory に載らず採番もされない。本文には `{{#id:...}}` の文字列のまま残る）。打ち間違いに気づけるよう、次の各段で警告を出す（いずれもエラーにはしない）。

| 段 | 警告 |
| -- | ---- |
| `validate` | MD / ノートの該当行（`line N`）と理由を warning として表示（コードブロック内は対象外） |
| `idcollect` | 結合済み MD 上の行番号・`source` と理由をログに警告 |
| `pptmerge`（idresolve） | ノートの該当スライド番号と理由を警告し、そのマーカーによるタイトル置換はしない |

### 抽出ロジック

結合済み MD を行スキャンし、`<!-- source: ... -->` コメントを追跡することで各エントリの `source.md`（検出元ソースファイル）を特定する。1行に複数のマーカーがある場合はすべて記録する。

`<!-- source: ... -->` のパスはレシピ YAML のディレクトリからの相対パス（`/` 区切り）で、レシピの外のファイルは `../mds/a.md` のように `..` を使う。相対化できないとき（Windows でドライブが違う等）だけ絶対パスになる。

| エントリフィールド | 内容 |
| ------------------ | ---- |
| `full_id` | `<IDENTIFIER_TYPE>:<PART_ID>:<LOCAL_ID>` |
| `alias` | `{{alias:名前}}` で付けた別名（あるときだけ） |
| `location.file` | 結合済み MD の YAML 基準相対パス |
| `location.line` | 結合済み MD 上の行番号 |
| `source.md` | 検出元ソース MD の YAML 基準相対パス |
| `source.pptx`, `document.*` | 後日実装。現時点では `<DUMMY>` を出力する |

#### title 検出

ID マーカー行の**直後の行**を検査し、`#` / `##` / `###` で始まる見出し行からタイトルを取得する。

| 条件 | 動作 |
| ---- | ---- |
| 直後の行が `#`/`##`/`###` で始まる | `#` プレフィックスと空白を除いた文字列を `title` に設定する |
| `identifier_type` が `chapter`/`section`/`subsection` で見出しレベルが期待値と異なる | 警告を出力するが `title` は受け入れる（`chapter`→`#`, `section`→`##`, `subsection`→`###`） |
| 直後の行が見出しで始まらない | 警告を出力し、`title` を `TITLE NOT FOUND` とする |

---

## bookindexcollect

### 概要

`merge` で生成した結合済み MD から**巻末索引の印**を集め、語ごとに「どの #id ブロックに出たか」を記した索引データ YAML（`kind: bookindex`）を生成する。PDF（Typst）の索引ページは、pandoc 段がこの YAML を読んで `{{printindex}}` の位置に組む。pandoc を通さずに、索引データだけを別の後工程に渡すこともできる。設計は [design_book_index.md](../design_book_index.md)。

`ppt_to_pdf` / `crop_to_pdf` / `ppt_build --pdf` では `idcollect` の直後に自動で走る。

### 使用例

```bash
pptmdmerge bookindexcollect recipe.yaml
```

### 固有オプション

| オプション | 説明 | 必須 |
| ---------- | ---- | ---- |
| `--workdir` / `-w` DIR | input / output の相対パスをこのディレクトリ基準で解釈する | 任意 |
| `--force` | 既存の索引データを上書きする | 任意 |

### 記法

| 記法 | 意味 |
|---|---|
| `[語]{.index}` | 本文の語に印を付ける（語は本文にそのまま出る）。`.term` などと併用できる（`[語]{.term .index}`） |
| `[語]{.index yomi=よみ}` | よみを指定する（並べ替えに使う） |
| `[ASTの]{.index key=構文木}` | 索引に載せる見出し語を、表示と別にする |
| `{{idx:見出し語}}` / `{{idx:見出し語:よみ}}` | 本文に何も出さない印。区切りは `:`（見出し語に `:` を含めたいときは span を使う）。段落の途中にも書ける |
| `{{printindex}}`（単独行） | 索引ページの位置。procedure の `- insertindex` でも挿入できる |

- 名前は大文字小文字を区別する（`{{IDX:}}` は印にならない）。
- コードフェンスとインラインコードの中は印にならない。
- `{{noref}}` / `{{noref:begin}}`…`{{noref:end}}` の中でも印は有効（印を解釈するのは render ではなく pandoc 段のため）。
- 見出し語の同一性は、空白の連続を 1 つにした文字列の完全一致で判定する（英字の大小は区別する）。span の中の強調記号（`*` / `_`）・インラインコードの `` ` ``・バックスラッシュエスケープは外す。
- 見出しに書いた印は、`{{title:}}` / `{{label:}}` / `{{rawtitle:}}` の参照先と `{{sectionlist}}` には写さない（写すと参照した場所も索引に載るため）。

### 入力

| 項目 | 説明 |
| ---- | ---- |
| 入力 YAML | `output.mdfilename` と `bookindex:` セクション（[recipe_key_reference](../recipe_key_reference.md#bookindex-セクション巻末索引)） |
| 結合済み MD | `output.outputdir / output.mdfilename`。render 前に読むのは、render が `{{#id:}}` マーカーを消すため |
| よみの辞書 | `bookindex.terms`（`kind: bookindex_terms`、`terms: {見出し語: よみ}`）。任意 |

### 出力

`output.bookindexfilename`（省略時は `targetbasefilename` から `<base>_bookindex.yaml`、それも無ければ `mdfilename` と同じ場所の `<stem>_bookindex.yaml`）に、スキーマ [md_bookindex_spec.yaml](../md_bookindex_spec.yaml) 準拠の YAML を出力する。パイプラインでも作業ファイルとして削除しない。

- 印が 1 つも無いときは書き出さない。前回の索引データが残っていれば削除する（pandoc 段が古い索引を出さないように）。
- **#id ブロック**は `chapter` / `section` / `subsection` の `{{#id:}}`（`indexer.autoid` が付けた `AUTOHEAD` も含む）から次の同種マーカーの手前まで。`image` / `var` の id は区切りにしない。最初の見出し id より前の印は `id: null`。
- 出現は文書順。同じブロック・同じソースファイルで続けて出た印は 1 件にまとめ、`count` に回数を持つ。
- 番号やタイトルは持たない。必要なら `idresolve` の `id_map` と FULL_ID で突き合わせる。

### 並べ替え

| 段 | 内容 |
|---|---|
| グループ | 「記号・数字」→「A」〜「Z」→「あ」「か」「さ」「た」「な」「は」「ま」「や」「ら」「わ」→「その他」（よみの無い漢字の語） |
| 第 1 キー | よみ（無ければ見出し語）を正規化: カタカナ → ひらがな、小書き → 並字、濁点・半濁点を外す、長音「ー」は無視 |
| 第 2 キー | 濁点・半濁点を残したひらがな（「はし」→「ばし」→「ぱし」） |
| 第 3 キー | 見出し語の表記 |
| 英字の語 | よみが無いときは英字グループで大文字小文字を区別せずに並べる |

よみの優先順は、本文の `yomi=` ＞ 辞書 ＞ 自動（かな・英数字・記号だけの語）。漢字などを含むのによみが無い語は警告し（`bookindex.missing-yomi: error` ならエラー）、「その他」に入れる。同じ見出し語に食い違うよみがあれば警告し、最初のよみを使う。

### 索引ページ（pandoc 段）

| 出力 | 印 | `{{printindex}}` |
|---|---|---|
| PDF（Typst） | `filters/bookindex.lua` が `#metadata("見出し語")<sem-index>` を置く（span の中身は本文に残す）。見出しの中の印は見出しの直後へ移す | 索引データの順に `#sem-bookindex(...)`（`semantic_macros.typ`）を出す。ページ番号は Typst の `query` で集め、重複を除き、本文へのリンクにする。表示はそのページの番号形式（`counter(page)`）に従う |
| HTML | 外す（span は中身だけ、`{{idx:}}` は消す） | `bookindex.html: sections` なら「語 — 節番号, …」の一覧（リンクなし）。既定は出さない |
| puremd / githubmd ほか | 外す | 消す |

索引データが無いのに `{{printindex}}` があるときは警告して空にする。

### エラー条件

* 入力 YAML に `output.mdfilename` も `output.targetbasefilename` も未定義
* 結合済み MD ファイルが存在しない
* `bookindex.missing-yomi: error` で、よみの無い語がある
* 出力先に既存ファイルがあり、`--force` 未指定

---

## idresolve

### 概要

`idcollect` で生成した ID インベントリ YAML を読み込み、各エントリに `number` と `label` を付与した ID解決済み YAML（IDresolved）を生成する。入出力パスは入力 YAML の `output` セクションから取得する。

### 使用例

```bash
pptmdmerge idresolve recipe.yaml
```

### 固有オプション

| オプション | 説明 | 必須 |
| ---------- | ---- | ---- |
| `--workdir` / `-w` DIR | input / output の相対パスをこのディレクトリ基準で解釈する | 任意 |
| `--force` | 既存の ID解決済みファイルを上書きする | 任意 |

### 入力

| 項目 | 説明 |
| ---- | ---- |
| 入力 YAML | `output.idcollectfilename` でインベントリ YAML のファイル名を、`output.idresolvedfilename` で出力先ファイル名を指定する。どちらも省略した場合は `output.targetbasefilename` から自動生成する |
| インベントリ YAML | `output.outputdir / output.idcollectfilename` で解決されるファイル。事前に `idcollect` で生成しておく必要がある |

### 出力

* `output.outputdir / output.idresolvedfilename` にスキーマ `md_resolved_spec.yaml` 準拠の YAML ファイルを出力する

### エラー条件

* 入力 YAML に `output.idcollectfilename` も `output.targetbasefilename` も未定義
* 入力 YAML に `output.idresolvedfilename` も `output.targetbasefilename` も未定義
* インベントリ YAML ファイルが存在しない
* 出力先に既存ファイルがあり、`--force` 未指定

### numbering・label 付与ロジック

カウンタ変数 `cnum`, `snum`, `ssnum`, `fnum` を持つ（初期値はすべて 0）。エントリを出現順に走査し、`identifier_type` に応じて以下の処理を行う。

| identifier_type | カウンタ操作 | number の値 |
| --------------- | ------------ | ----------- |
| `chapter`    | `cnum += 1`、`snum = 0`、`ssnum = 0` | `{cnum}` |
| `section`    | `snum += 1`、`ssnum = 0` | `{cnum}{delimiter}{snum}` |
| `subsection` | `ssnum += 1` | `{cnum}{delimiter}{snum}{delimiter}{ssnum}` |
| `image`      | `fnum += 1` | `{fnum}` |
| その他 | なし | `""` |

`label` は `{number}{separator}{title}` で生成する（`number` が空の場合は `label` も `""`）。

`delimiter` と `separator` はレシピ YAML の `indexer` セクションから取得する。

| キー | 既定値 |
| ---- | ------ |
| `indexer.delimiter` | `"."` |
| `indexer.separator` | `") "` |

---

## render

### 概要

`merge` で生成した結合済み MD と `idresolve` で生成した ID解決済み YAML を読み込み、タイトル置換・参照置換を行ってrender済み MD を出力する。

### 使用例

```bash
pptmdmerge render recipe.yaml
```

### 固有オプション

| オプション | 説明 | 必須 |
| ---------- | ---- | ---- |
| `--workdir` / `-w` DIR | input / output の相対パスをこのディレクトリ基準で解釈する | 任意 |
| `--force` | 既存のrender済みファイルを上書きする | 任意 |

### 入力

| 項目 | 説明 |
| ---- | ---- |
| 入力 YAML | `output.mdfilename`・`output.idresolvedfilename`・`output.renderedfilename` を参照する。いずれも省略した場合は `output.targetbasefilename` から自動生成する |
| 結合済み MD | `output.outputdir / output.mdfilename` で解決。事前に `merge` で生成しておく必要がある |
| ID解決済み YAML | `output.outputdir / output.idresolvedfilename` で解決。事前に `idresolve` で生成しておく必要がある |

### 出力

* `output.outputdir / output.renderedfilename` にrender済み MD を出力する

### エラー条件

* 入力 YAML に `output.mdfilename` / `output.idresolvedfilename` / `output.renderedfilename` のいずれかも `output.targetbasefilename` も未定義
* 結合済み MD または ID解決済み YAML が存在しない
* 出力先に既存ファイルがあり、`--force` 未指定

### 1) タイトル変換

結合済み MD から `{{#id:TYPE:PART:LOCAL}}` を検出し、直後の見出し行（`#`/`##`/`###`）のタイトル部分を、`full_id` が一致する `label` の値で置き換える。ID マーカー行自体は `<!-- #id:TYPE:PART:LOCAL -->` に変換する。label 置換後の見出し行には、さらに参照変換・変数置換（後述の「2) 参照変換」「3) 変数置換」）を適用する。

#### `indexer.pptxnumbering` による制御

レシピ YAML の `indexer.pptxnumbering` の値によって見出しへの `label` 置換を制御する。

| `indexer.pptxnumbering` | 見出しへの label 置換 |
| ------------------------ | --------------------- |
| `no`（省略時の既定）     | スキップ（見出しタイトルを変更しない） |
| `chapter_section`（従来の `chapt_section` も同じ） | 実行する |
| `section`                | 実行する |
| `idresolve`              | 実行する |

ID マーカー行のコメント変換・参照変換・変数置換は `pptxnumbering` の値に関わらず常に行う。

#### インライン制御マーカー

`{{#id:...}}` と同じ行に以下のマーカーを記述することで、行単位で置換動作を制御できる。マーカー自体は出力から除去される。複数のマーカーを同時に指定できる。

| マーカー | 効果 |
| -------- | ---- |
| `{{nolabel}}` | label による見出しタイトル置換をスキップする。参照変換・変数置換は通常通り適用される |
| `{{noref}}` | `{{#id:...}}` 行と直後の見出し行の参照変換・変数置換をスキップする |
| `{{nonum}}` | ID は登録する（`{{title:}}` などで参照できる）が**採番しない**。カウンタを進めない・リセットしないので、前後の見出しは連番のまま。見出しは書いたまま出力される（label 置換をしない） |

```markdown
{{#id:chapter:foo:bar}} {{nolabel}}
# タイトル（label 置換なし、参照変換あり）

{{#id:section:foo:baz}} {{noref}}
## タイトル（参照変換なし、label 置換あり）

{{#id:subsection:foo:qux}} {{nolabel}} {{noref}}
### タイトル（label 置換なし、参照変換なし）
```

#### 置換抑制範囲（`{{noref:begin}}` … `{{noref:end}}`）

`{{noref}}` を本文に広げたもの。単独行の `{{noref:begin}}` と `{{noref:end}}` で囲んだ行は、スライドの `#NOREPLACE#` と同様に文字列置換の対象外になる。記法の説明など、`{{v:NAME}}` や `<__TITLE__>` をそのまま載せたい本文に使う。

| 段 | 範囲内でスキップする処理 |
| -- | ------------------------ |
| pptmerge | 結合後 pptx のノートの `<__TITLE__>` 等・`{{v:}}`・`{{num/title/label:}}` 置換 |
| pptmdexport | ノートの `<__TITLE__>` / `<__FILENAME__>` / `<__BASEFILENAME__>` / `<__SLIDENUM__>` 置換 |
| render | 参照変換・変数置換・`{{sectionlist}}` 展開。`{{#id:}}` 行は `{{noref}}` 付きと同じ扱い（HTML コメント化と見出しの label 置換は行う） |

```markdown
{{noref:begin}}
変数は {{v:NAME}} と書くと、レシピ vars: の値に置き換わる。
{{noref:end}}
```

- マーカーは行単独で書く（前後の空白は可）。pptmerge・pptmdexport は残し、render が除去する。
- コードフェンス（バッククォート 3 つ以上 / `~~~`）内のマーカーは記法の例示とみなして無視する。フェンス自体は範囲内に置ける。
- 範囲は入れ子にできない。閉じ忘れの `{{noref:begin}}` は末尾まで範囲とみなし、対応の無い `{{noref:end}}` は無視する（いずれも警告。validate も warning を出す）。
- 置換以外の処理（`{{#if}}` 条件ブロック、`!include`、画像パスの書き換え、`{{#id:}}` の採番）は範囲内でも通常どおり行う。
- MD ブロック全体を対象にするときは、`export-note:` 行の次からブロック末尾までを囲む。

`{{nolabel}}` と `{{nonum}}` の違い:

| マーカー | 見出しの表示 | 番号の消費 |
| -------- | ------------ | ---------- |
| `{{nolabel}}` | 番号なし（原文のまま） | **消費する**（後続の番号が 1 つ飛ぶ） |
| `{{nonum}}` | 番号なし（原文のまま） | **消費しない**（後続は連番のまま） |

```markdown
{{#id:subsection:foo:a}}
### 手順A          → 1.1.1) 手順A

{{#id:subsection:foo:note}} {{nonum}}
### 補足           → 補足（番号なし）

{{#id:subsection:foo:b}}
### 手順B          → 1.1.2) 手順B
```

`{{nonum}}` のエントリは resolved で `number` が空、`label` がタイトルと同じになる。したがって参照は `{{title:}}` / `{{label:}}` がタイトル、`{{num:}}` が空文字に展開される。`{{sectionlist}}` にはタイトルで載る。pptx のノートに書いた場合（pptmerge idresolve モード）は、そのスライドのタイトルを置換しない。`{{enclosenum:}}` でこの ID を参照しても何も前置しない。

#### 見出し行の検索ルール

| 条件 | 動作 |
| ---- | ---- |
| ID行の直後に見出し行がある（間に 0〜2 行の空白行） | 見出し行を処理する |
| 空白行が 3 行以上続く | 見出し行を処理しない |
| 非空白・非見出し行が 1 行以上続く | 見出し行を処理しない |
| 見出し行が連続する場合 | 1 行目のみ処理する |

見出しレベルと `identifier_type` が対応しない場合（`chapter`→`#`, `section`→`##`, `subsection`→`###`）は警告を出力するが置換は行う。

`full_id` が ID解決済みマップに存在しない場合は警告を出力し、見出しを変更しない。

### 2) 参照変換

結合済み MD から `{{TYPE:FULL_ID}}` 形式の参照を検出し、ID解決済みマップの対応エントリの値に置き換える。

| 参照フォーマット            | 置換内容             |
| ------------------- | ---------------- |
| `{{num:FULL_ID}}`   | `number` フィールドの値 |
| `{{title:FULL_ID}}` | `title` フィールドの値  |
| `{{rawtitle:FULL_ID}}` | `rawtitle` フィールドの値（pptx スライドのタイトル枠から取得した生のタイトル。参照展開・エスケープ・番号付けで加工されない原文。pptx 由来でない場合は見出しテキストにフォールバック） |
| `{{label:FULL_ID}}` | `label` フィールドの値  |

`FULL_ID` とは `<IDENTIFIER_TYPE>:<PART_ID>:<LOCAL_ID>` の形式。`FULL_ID` の代わりに `@名前` で[別名](#別名alias名前)を指定してもよい（`{{label:@install}}`）。`full_id`（別名）がマップに存在しない場合は警告を出力し、元のテキストのままにする。

### 3) 変数置換

レシピ YAML の `vars:` セクションで定義した変数を、本文中の `{{v:VARIABLE}}` プレースホルダーに展開する。

#### レシピ YAML の記述形式

```yaml
vars:
  CUSTOMER_NAME: A社
  TARGET_SYSTEM: 画像検査システム
  DEPARTMENT: 品質保証部
  PRODUCT_NAME: AI検査支援ツール
```

#### プレースホルダー書式

```
{{v:VARIABLE_NAME}}
```

`VARIABLE_NAME` は英数字とアンダースコア（`[A-Za-z0-9_]+`）で構成する。

#### 置換ルール

| 条件 | 動作 |
| ---- | ---- |
| `vars:` に対応する変数が定義されている | 変数の値に置き換える |
| 対応する変数が未定義 | 警告を出力し、`{{v:VARIABLE_NAME}}` のまま残す |
| `vars:` セクション自体が未定義 | 変数置換をスキップする（エラーにしない） |

変数値はすべて文字列として展開される。置換は参照変換（`{{num:...}}` 等）の後に適用される。

> 注: 参照変換・変数置換ともコードフェンス（```）の内側にも及ぶ。コード例中に `{{v:...}}` 等をリテラルで残すことはできない。詳細は [pandoc_filters.md の「コードブロックの書き方」](../pandoc_filters.md#コードブロックの書き方) を参照。

### 4) セクション一覧展開（`{{sectionlist}}`）

chapter とびらページ等で、その章に属するセクションの一覧を差し込むためのマーカー。ID解決済みマップの**文書順エントリ**から、対象 chapter の直後～次の chapter の手前にある `section`（`identifier_type: section`）を抜き出し、Markdown 箇条書きに展開する。`subsection` は含めない。

| 記法 | 対象 chapter |
| ---- | ---- |
| `{{sectionlist}}` | **現在の章**（マーカーより前で直近に出現した `{{#id:chapter:...}}`） |
| `{{sectionlist:chapter:PART:LOCAL}}` | `full_id` で明示指定した章 |

- 各項目は resolved の `label`（例 `2.1) 障害とは何か`）を用いた `- label` 形式。番号が無効な場合は `title` にフォールバックする。
- 章の判定は番号の前置（`2.` 等）ではなく**文書順のグルーピング**で行うため、番号方式に依存しない。
- 生成物は `label` 済みの文字列なので、一覧に対する追加の参照変換・変数置換は行わない。
- `{{sectionlist}}`（引数なし）でマーカーより前に chapter が無い場合は警告を出し、空に置換する。
- pandoc に箇条書きとして認識させるため、マーカーは前後を空行で挟んだ独立行に置くこと。

とびらページは MD ファイルとして用意し（`insertmd` 等で結合）、その MD 内に chapter の `{{#id:chapter:...}}` を書いた後で `{{sectionlist}}` を置くのが基本の使い方。
