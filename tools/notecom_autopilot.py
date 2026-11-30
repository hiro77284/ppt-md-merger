#!/usr/bin/env python
"""note.com 半自動投稿ツール（Playwright）。

`pptmdmerge notecomexport` / `ppt_to_notecom` が生成した note 用 YAML（`{base}_notecom.yaml`）を
読み、note.com の新規記事エディタへカバー画像・タイトル・本文ブロックを順に入力する。
`--edit` で既存記事を指定すると、その記事のエディタを開いてタイトルを差し替え、本文を
全部消してから入力し直す（差分更新はしない）。
入力完了後は Playwright Inspector で一時停止するので、目視確認のうえ再開すると
「公開に進む」を押してハッシュタグを埋め、公開直前の画面で待機する。
**最終的な公開ボタンは押さない**（人間が押す）。

依存（pptmdmerge 本体には含めない。`pip install "pptmdmerge[notecom]"` または個別に）:
    playwright  pyperclip  Pillow
    python -m playwright install chromium

使い方:
    python tools/notecom_autopilot.py build/article_notecom.yaml --auth-state auth.json
    python tools/notecom_autopilot.py build/article_notecom.yaml --imagedir build --hashtags "#図解,#読解力"
    python tools/notecom_autopilot.py build/article_notecom.yaml --close-wait 300   # 公開画面で 5 分待つ
    python tools/notecom_autopilot.py build/article_notecom.yaml --record-video videos  # 操作を録画（webm）
    python tools/notecom_autopilot.py build/article_notecom.yaml --record-video videos --viewport 1024x768  # 小さめの画面で録画
    python tools/notecom_autopilot.py build/article_notecom.yaml --edit https://note.com/USER/n/n1234abcd5678  # 既存記事を更新

auth.json は Playwright の storage_state（note.com にログイン済みの Cookie 等）。
一度だけ `python -m playwright codegen --save-storage=auth.json https://note.com/login`
でログインして作る。`--auth-state` 省略時は環境変数 NOTE_AUTH_STATE を使う。

YAML の形式（notecomexport の出力）:
    meta:
      title: 記事タイトル
      cover: images/cover.png        # 任意。1280×670 にリサイズしてアップロード
      hashtags: ['#タグ1', '#タグ2']  # 任意
    blocks:
      - {type: paragraph, text: ...}
      - {type: paragraph, text: ..., runs: [{text: ..}, {text: .., url: ..}]}  # リンク入り
      - {type: heading1|heading2, text: ...}   # 大見出し
      - {type: heading3, text: ...}            # 小見出し
      - {type: unordered_list|ordered_list, items: [...]}   # 項目は str か {text, runs}
      - {type: quote, lines: [...]}                          # 行も同様
      - {type: code, code: ..., lang: ...}
      - {type: image, path: ..., caption: ..., link: ...}   # link は任意（画像にリンク設定）
      - {type: horizontal_rule}
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

try:
    from PIL import Image
    import pyperclip
    from playwright.sync_api import sync_playwright
except ImportError as e:  # pragma: no cover
    sys.stderr.write(
        f"依存パッケージが不足しています: {e}\n"
        "  pip install playwright pyperclip Pillow && python -m playwright install chromium\n"
    )
    raise SystemExit(2)

# note カバー画像の推奨サイズ（リサイズとアップロードボタン名の両方に使う）
NOTE_COVER_IMAGE_WIDTH = 1280
NOTE_COVER_IMAGE_HEIGHT = 670

NOTE_NEW_URL = "https://note.com/notes/new"
# 既存記事のエディタ（{key} は記事キー n1234abcd5678 の形）
NOTE_EDIT_URL = "https://editor.note.com/notes/{key}/edit/"

# ブラウザのビューポート（ページ描画領域）の既定値。--viewport で上書きできる。
# --record-video の録画もこのサイズで行う
VIEWPORT = {"width": 1280, "height": 1400}

# ── タイムアウト設定（ミリ秒。要素の出現待ちなどの打ち切り時間） ──────────────
# 回線や PC が遅くてタイムアウトする場合はここを調整する。
# 操作の合間の固定待ち（page.wait_for_timeout(…)）は note エディタの挙動に合わせた調整値なので対象外。
TIMEOUT_DEFAULT_MS = 30000          # 下記以外の click / fill / wait_for_function 等の既定値（Playwright の既定と同じ）
TIMEOUT_COVER_UPLOAD_MS = 30000     # カバー画像の「保存」ボタン出現待ち・アップロード完了（eyecatch 表示）待ち
TIMEOUT_URL_BOX_MS = 3000           # リンク設定の URL 入力欄の出現待ち
TIMEOUT_APPLY_BUTTON_MS = 1500      # リンク設定の「適用」ボタン出現待ち（出なければ Enter で確定）
TIMEOUT_IMAGE_LINK_BUTTON_MS = 3000 # 画像ツールバーの「リンク」ボタン出現待ち
TIMEOUT_POPOVER_CLOSE_MS = 1000     # 起動直後の案内ポップオーバーを閉じるクリック
TIMEOUT_EDITOR_READY_MS = 30000     # --edit 時に既存記事のエディタ（タイトル欄・本文）が表示されるまでの待ち

# --edit 時に本文の全削除（Ctrl+A → Delete）を試す最大回数。
# コードブロック内などでは 1 回の Ctrl+A でブロック内しか選択されないことがあるため繰り返す
CLEAR_BODY_MAX_ATTEMPTS = 5

# 公開直前の画面でブラウザを閉じるまでの待ち時間（秒）。--close-wait で上書きできる
CLOSE_WAIT_SEC = 60

# リンク設定の URL 入力欄（テキストの Ctrl+K と画像ツールバーの「リンク」で共通）。
# note の実装では <textarea name="alt" placeholder="https://"> なので input だけを探すと見つからない。
# 非表示の同種要素を掴まないよう :visible を付ける（.last で DOM 末尾の隠れた要素を取ると待ちがタイムアウトする）
URL_BOX_SELECTOR = 'textarea[placeholder="https://"]:visible, input[type="url"]:visible, input[placeholder*="http"]:visible'


def close_popovers(page) -> None:
    """起動直後に出る案内ポップオーバー（AI アシスタントの紹介など）を閉じる。放置すると操作を妨げることがある。"""
    for b in page.locator('[role="dialog"] button[aria-label="閉じる"]').all():
        try:
            b.click(timeout=TIMEOUT_POPOVER_CLOSE_MS)
        except Exception:  # noqa: BLE001
            pass


def _fill_url_and_apply(page, url: str) -> None:
    """表示中の URL 入力欄に url を入れて「適用」で確定する（無ければ Enter）。"""
    box = page.locator(URL_BOX_SELECTOR).first
    try:
        box.wait_for(state="visible", timeout=TIMEOUT_URL_BOX_MS)
    except Exception:
        n_all = page.locator('textarea[placeholder="https://"], input[type="url"], input[placeholder*="http"]').count()
        print(f"DEBUG: URL 入力欄が見つかりません（候補 {n_all} 件、可視 0 件）", file=sys.stderr)
        raise
    box.fill(url)
    apply_btn = page.get_by_role("button", name="適用")
    try:
        apply_btn.wait_for(state="visible", timeout=TIMEOUT_APPLY_BUTTON_MS)
        apply_btn.click()
    except Exception:  # noqa: BLE001
        page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")   # リンク設定モードを抜ける
    page.wait_for_timeout(200)


# ── ユーティリティ ───────────────────────────────────────────────────────────

_NOTE_KEY_RE = re.compile(r"n[0-9a-z]{6,}")


def parse_note_key(text: str) -> str:
    """--edit の値（記事 URL・エディタ URL・記事キー）から記事キー（n1234abcd5678）を取り出す。

    受け付ける形:
        n1234abcd5678
        https://note.com/USER/n/n1234abcd5678          （記事ページ。独自ドメインの /n/KEY も可）
        https://editor.note.com/notes/n1234abcd5678/edit/
        https://note.com/notes/n1234abcd5678/edit
    取り出せないときは ValueError。
    """
    s = text.strip()
    if _NOTE_KEY_RE.fullmatch(s):
        return s
    path = re.sub(r"^[a-z]+://[^/]+", "", s, flags=re.IGNORECASE)
    path = re.split(r"[?#]", path, maxsplit=1)[0]
    parts = [x for x in path.split("/") if x]
    # ユーザー名が n で始まる場合（/nakamura/n/KEY）に取り違えないよう、/n/ と /notes/ の直後だけを見る
    for i in range(len(parts) - 1):
        if parts[i] in ("n", "notes") and _NOTE_KEY_RE.fullmatch(parts[i + 1]):
            return parts[i + 1]
    raise ValueError(
        f"記事 URL か記事キー（n で始まる英数字）を指定してください: {text}\n"
        "  例: https://note.com/USER/n/n1234abcd5678  /  n1234abcd5678"
    )


def note_edit_url(key: str) -> str:
    return NOTE_EDIT_URL.format(key=key)


def load_note_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8-sig"))


def resize_for_note_cover(input_path: Path, output_path: Path) -> None:
    """カバー画像を 1280×670 を覆う最小倍率で拡縮し、中央でクロップして保存する。"""
    target_w, target_h = NOTE_COVER_IMAGE_WIDTH, NOTE_COVER_IMAGE_HEIGHT
    with Image.open(input_path) as img:
        orig_w, orig_h = img.size
        ratio = max(target_w / orig_w, target_h / orig_h)
        img = img.resize((int(orig_w * ratio), int(orig_h * ratio)), Image.Resampling.LANCZOS)
        left = (img.width - target_w) / 2
        top = (img.height - target_h) / 2
        img = img.crop((left, top, left + target_w, top + target_h))
        img.save(output_path, quality=95)
        print(f"Cover image resized: {output_path}")


def paragraph_to_body_paragraphs(text: str) -> list[str]:
    if not text:
        return [""]
    chunks = [c.strip() for c in text.split("\n\n")]
    chunks = [c for c in chunks if c]
    return chunks if chunks else [text]


def resolve_image_path(rel_path: str, asset_root: Path, image_dir: Path | None) -> Path:
    """--imagedir 配下を優先し、無ければ YAML のディレクトリ基準で解決する。"""
    rel = Path(rel_path)
    if rel.is_absolute():
        return rel
    if image_dir is not None:
        candidate = (image_dir / rel).resolve()
        if candidate.is_file():
            return candidate
    return (asset_root / rel).resolve()


# ── エディタ操作 ─────────────────────────────────────────────────────────────

def input_cover_image(page, image_path: str | Path, asset_root: Path, image_dir: Path | None = None) -> None:
    abs_path = resolve_image_path(str(image_path), asset_root, image_dir)
    if not abs_path.is_file():
        print(f"WARN: カバー画像が見つかりません。スキップします: {abs_path}", file=sys.stderr)
        return
    resized_path = abs_path.parent / f"{abs_path.stem}_resized{abs_path.suffix}"
    resize_for_note_cover(abs_path, resized_path)
    print(f"カバー画像をアップロード中: {abs_path}")

    page.get_by_role("button", name="画像を追加").click()
    with page.expect_file_chooser() as fc_info:
        page.get_by_role(
            "button",
            name=f"画像をアップロード 推奨サイズ：{NOTE_COVER_IMAGE_WIDTH}×{NOTE_COVER_IMAGE_HEIGHT}px",
        ).click()
    fc_info.value.set_files(str(resized_path))

    save_button = page.get_by_role("button", name="保存")
    save_button.wait_for(state="visible", timeout=TIMEOUT_COVER_UPLOAD_MS)
    page.wait_for_timeout(500)
    save_button.click(force=True)
    page.wait_for_timeout(1000)

    # 「eyecatch」画像が現れればアップロード完了
    page.get_by_role("img", name="eyecatch").wait_for(state="visible", timeout=TIMEOUT_COVER_UPLOAD_MS)
    page.wait_for_timeout(500)
    print("カバー画像の設定が完了しました。")


def input_title(page, title: str) -> None:
    page.fill('textarea[placeholder="記事タイトル"]', title)
    page.keyboard.press("Enter")


def _runs_of(item) -> list[dict]:
    """str / {text, runs} のどちらでも run 列にそろえる。"""
    if isinstance(item, dict):
        return list(item.get("runs") or [{"text": item.get("text") or ""}])
    return [{"text": str(item)}]


def _type_link(page, text: str, url: str) -> None:
    """text を打ってから選択し、Ctrl+K でリンクを設定する（note の標準ショートカット）。

    失敗したときはリンクを諦め、選択を解除して ``（url）`` を後ろに補う。
    """
    page.keyboard.type(text)
    n = len(text)
    if n == 0:
        page.keyboard.type(url)
        return
    for _ in range(n):
        page.keyboard.press("Shift+ArrowLeft")
    page.wait_for_timeout(600)   # 選択直後は Ctrl+K が効かない（バブルメニューが出るまで待つ）
    page.keyboard.press("Control+k")
    try:
        _fill_url_and_apply(page, url)
        page.keyboard.press("End")   # 行末に戻って続きを打つ
        page.wait_for_timeout(200)
    except Exception as e:  # noqa: BLE001
        print(f"WARN: リンク設定に失敗しました（{e.__class__.__name__}）。テキストに URL を補います: {url}", file=sys.stderr)
        page.keyboard.press("Escape")
        page.keyboard.press("End")
        page.keyboard.type(f"（{url}）")


def type_runs(page, runs: list[dict]) -> None:
    for run in runs:
        text = str(run.get("text") or "")
        if run.get("url"):
            _type_link(page, text, str(run["url"]))
        else:
            page.keyboard.type(text)


def input_body(page, paragraphs: list[str]) -> None:
    page.keyboard.press("Control+End")
    page.wait_for_timeout(200)
    for i, paragraph in enumerate(paragraphs):
        page.keyboard.type(paragraph)
        if i < len(paragraphs) - 1:
            page.keyboard.press("Enter")


def input_body_runs(page, runs: list[dict]) -> None:
    page.keyboard.press("Control+End")
    page.wait_for_timeout(200)
    type_runs(page, runs)


def _set_image_link(page, url: str) -> bool:
    """直前にアップロードした画像にリンクを設定する（画像クリック → Ctrl+K → URL → 適用 → Esc）。

    Ctrl+K で URL 欄が開かなければ画像ツールバーの「リンク」ボタンを試す。
    成功したら True。入力欄が見つからなければ False を返す（呼び出し側がリンク段落で代替する）。
    """
    stage = "click"
    try:
        page.wait_for_timeout(1500)   # アップロード直後は選択してもツールバーが出ないことがある
        fig = page.locator(".ProseMirror figure").last
        fig.locator("img").click()
        page.wait_for_timeout(600)
        stage = "ctrl+k"
        page.keyboard.press("Control+k")
        page.wait_for_timeout(500)
        if page.locator(URL_BOX_SELECTOR).count() == 0:
            stage = "toolbar"
            btn = page.locator('button[aria-label="リンク"]:visible').last   # 画像ツールバー（リンク / 代替テキスト / 縮小 / 画像の配置 / 削除）
            btn.wait_for(state="visible", timeout=TIMEOUT_IMAGE_LINK_BUTTON_MS)
            btn.click()
        stage = "fill"
        _fill_url_and_apply(page, url)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"WARN: 画像へのリンク設定に失敗しました（{stage}: {e.__class__.__name__}）。リンク段落で代替します: {url}", file=sys.stderr)
        page.keyboard.press("Escape")
        return False


def input_image(page, image_path: str, caption: str, link: str | None = None) -> bool:
    """画像を挿入する。link があれば画像にリンクを設定し、その成否を返す（link 無しは True）。"""
    page.get_by_role("button", name="メニューを開く").click()
    current_count = page.locator("figure.image").count()
    with page.expect_file_chooser() as fc_info:
        page.get_by_role("button", name="画像", exact=True).click()
    fc_info.value.set_files(image_path)
    page.wait_for_function(
        "current_count => document.querySelectorAll('figure.image').length > current_count",
        arg=current_count,
    )
    linked = _set_image_link(page, link) if link else True
    page.locator(".ProseMirror figure").last.locator("figcaption").click()
    page.keyboard.type(caption)
    page.wait_for_timeout(500)
    # キャプション欄で Enter を押しても外に出られないことがあるため Enter×2＋↓で脱出
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(500)
    return linked


def input_heading_large(page, text: str) -> None:
    page.keyboard.press("Control+Alt+2")
    page.keyboard.type(text)


def input_heading_small(page, text: str) -> None:
    page.keyboard.press("Control+Alt+3")
    page.keyboard.type(text)


def input_quote(page, quote_lines: list) -> None:
    page.keyboard.press("Control+Shift+>")
    for line in quote_lines:
        type_runs(page, _runs_of(line))
        page.keyboard.press("Enter")
    page.keyboard.press("Enter")


def input_code_block_by_paste(page, code_text: str) -> None:
    pyperclip.copy(code_text)
    page.keyboard.press("Control+Alt+\\")
    page.wait_for_timeout(500)
    page.keyboard.press("Control+v")
    page.wait_for_timeout(500)
    page.keyboard.press("Enter")


def input_horizontal_rule(page) -> None:
    page.get_by_role("button", name="メニューを開く").click()
    page.wait_for_timeout(500)
    page.get_by_role("button", name="区切り線").click()
    page.wait_for_timeout(500)


def input_list(page, items: list, ordered: bool) -> None:
    page.keyboard.press("Control+Shift+7" if ordered else "Control+Shift+8")
    for i, item in enumerate(items):
        type_runs(page, _runs_of(item))
        if i < len(items) - 1:
            page.keyboard.press("Enter")


def input_toc(page) -> None:
    first_p = page.locator(".ProseMirror p").first
    first_p.click()
    page.keyboard.press("Control+Home")
    page.wait_for_timeout(300)
    page.keyboard.press("Enter")
    page.keyboard.press("ArrowUp")
    page.get_by_role("button", name="メニューを開く").click()
    page.locator("#toc-setting").click()


def _body_is_empty(page) -> bool:
    """本文（.ProseMirror）に文字も画像・区切り線・埋め込み等も残っていなければ True。"""
    return bool(page.evaluate(
        """() => {
            const e = document.querySelector('.ProseMirror');
            if (!e) return false;
            if (e.innerText.trim() !== '') return false;
            return !e.querySelector('figure, img, hr, table, iframe, pre');
        }"""
    ))


def _focus_body_start(page) -> None:
    """本文の先頭にカーソルを置く（フォーカスが本文内に入ったことまで確かめる）。"""
    editor = page.locator(".ProseMirror").first
    first = page.locator(".ProseMirror > *").first
    (first if first.count() > 0 else editor).click()
    page.wait_for_timeout(200)
    in_body = page.evaluate(
        "() => { const e = document.querySelector('.ProseMirror');"
        " return !!e && e.contains(document.activeElement); }"
    )
    if not in_body:
        editor.focus()
        page.wait_for_timeout(200)
    page.keyboard.press("Control+Home")
    page.wait_for_timeout(200)


def clear_body(page) -> None:
    """既存記事の本文を全部消す（Ctrl+A → Delete を空になるまで繰り返す）。消し切れなければ RuntimeError。

    終了時はカーソルを本文の先頭に置く。空の本文で Backspace を押すと note はタイトル欄へ
    フォーカスを移すので、Backspace は使わない（タイトルの続きに入力されてしまう）。
    """
    editor = page.locator(".ProseMirror").first
    for attempt in range(1, CLEAR_BODY_MAX_ATTEMPTS + 1):
        if _body_is_empty(page):
            break
        editor.focus()
        page.keyboard.press("Control+End")
        page.keyboard.press("Control+a")
        page.wait_for_timeout(300)
        page.keyboard.press("Delete")
        page.wait_for_timeout(500)
    if not _body_is_empty(page):
        raise RuntimeError(
            f"既存の本文を {CLEAR_BODY_MAX_ATTEMPTS} 回試しても消し切れませんでした。"
            "公開済みの記事は「更新する」を押すまで変わりません。エディタで状態を確認してください。"
        )
    print("既存の本文を削除しました。")
    _focus_body_start(page)
    first_tag = page.evaluate(
        "() => { const c = document.querySelector('.ProseMirror > *'); return c ? c.tagName : ''; }"
    )
    if first_tag and first_tag != "P":
        print(f"WARN: 削除後の先頭ブロックが段落ではありません（{first_tag}）。最初のブロックの書式を確認してください。",
              file=sys.stderr)


def wait_editor_ready(page) -> None:
    """既存記事のエディタでタイトル欄と本文が表示されるまで待つ。"""
    page.locator('textarea[placeholder="記事タイトル"]').wait_for(state="visible", timeout=TIMEOUT_EDITOR_READY_MS)
    page.locator(".ProseMirror").first.wait_for(state="visible", timeout=TIMEOUT_EDITOR_READY_MS)


def has_cover_image(page) -> bool:
    return page.get_by_role("img", name="eyecatch").count() > 0


# ── ブロック列の投入 ─────────────────────────────────────────────────────────

def apply_meta(page, meta: dict, asset_root: Path, image_dir: Path | None = None, edit: bool = False) -> None:
    if meta.get("cover"):
        if edit and has_cover_image(page):
            # 既存カバーの差し替え UI は未対応。残したままにする
            print("既存のカバー画像を残します（差し替える場合はエディタで手動で変更してください）。")
        else:
            input_cover_image(page, meta["cover"], asset_root, image_dir)
    input_title(page, meta.get("title") or "無題")
    if edit:
        clear_body(page)


def apply_note_blocks(page, blocks: list[dict], asset_root: Path, image_dir: Path | None = None) -> None:
    """blocks を順にエディタへ入力する。

    ブロック間の Enter 押下は note エディタの挙動（直前ブロックの種類でカーソル位置が
    変わる）に合わせて経験的に調整したもの。変更する場合は実機で確認すること。
    """
    time.sleep(1)
    last = ""
    for idx, block in enumerate(blocks):
        btype = block.get("type")
        print(f"[{idx + 1}/{len(blocks)}] {btype}: {str(block.get('text') or block.get('path') or block.get('items') or block.get('lines') or '')[:60]}")

        if btype == "paragraph":
            if last != "" and last != "image":
                page.keyboard.press("Enter")
            if last in ("unordered_list", "ordered_list"):
                page.keyboard.press("Enter")
            if block.get("runs"):
                input_body_runs(page, block["runs"])
            else:
                input_body(page, paragraph_to_body_paragraphs(block["text"]))
        elif btype in ("heading1", "heading2", "heading3"):
            if last != "" and last != "image":
                page.keyboard.press("Enter")
            if last in ("paragraph", "unordered_list", "ordered_list"):
                page.keyboard.press("Enter")
            page.wait_for_timeout(1000)
            (input_heading_small if btype == "heading3" else input_heading_large)(page, block["text"])
        elif btype in ("unordered_list", "ordered_list"):
            if last != "":
                page.keyboard.press("Enter")
            if last in ("paragraph", "unordered_list", "ordered_list") or (btype == "unordered_list" and last == "horizontal_rule"):
                page.keyboard.press("Enter")
            page.wait_for_timeout(1000)
            input_list(page, block["items"], ordered=(btype == "ordered_list"))
        elif btype == "quote":
            if last != "":
                page.keyboard.press("Enter")
            if last in ("paragraph", "unordered_list", "ordered_list"):
                page.keyboard.press("Enter")
            page.wait_for_timeout(1000)
            input_quote(page, block["lines"])
        elif btype == "code":
            if last != "":
                page.keyboard.press("Enter")
            if last in ("paragraph", "unordered_list", "ordered_list"):
                page.keyboard.press("Enter")
            page.wait_for_timeout(1000)
            input_code_block_by_paste(page, block["code"])
        elif btype == "horizontal_rule":
            input_horizontal_rule(page)
        elif btype == "image":
            abs_path = resolve_image_path(block["path"], asset_root, image_dir)
            if not abs_path.is_file():
                print(f"WARN: 画像が見つかりません。スキップします: {abs_path}", file=sys.stderr)
                continue
            link = block.get("link")
            ok = input_image(page, str(abs_path), block.get("caption") or "", link)
            if link and not ok:
                # 画像へのリンク設定に失敗 → 直後にリンク段落を置いて URL を落とさない
                label = block.get("caption") or link
                input_body_runs(page, [{"text": label, "url": link}])
                last = "paragraph"
                time.sleep(1)
                continue
        else:
            print(f"WARN: 未対応のブロック型をスキップしました: {btype}", file=sys.stderr)
            continue

        last = btype
        time.sleep(1)


def _save_video(video, out_dir: Path, base: str) -> None:
    """録画を {base}_{日時}.webm として保存し、Playwright が付けたランダム名の元ファイルを消す。"""
    dest = out_dir / f"{base}_{datetime.now():%Y%m%d_%H%M%S}.webm"
    try:
        video.save_as(str(dest))   # 書き出し完了まで待つ
        video.delete()
    except Exception as e:  # noqa: BLE001
        print(f"WARN: 録画の保存に失敗しました（{e.__class__.__name__}: {e}）", file=sys.stderr)
        return
    print(f"録画を保存しました: {dest}")


def run_note_automation(
    note_yaml: Path,
    auth_state: Path,
    image_dir: Path | None = None,
    hashtags: list[str] | None = None,
    no_pause: bool = False,
    close_wait_sec: float = CLOSE_WAIT_SEC,
    record_video_dir: Path | None = None,
    viewport: dict | None = None,
    edit_key: str | None = None,
) -> None:
    """edit_key（記事キー）を渡すと既存記事を更新する。省略時は新規記事。"""
    if not note_yaml.is_file():
        raise FileNotFoundError(f"YAML が見つかりません: {note_yaml}")
    if not auth_state.is_file():
        raise FileNotFoundError(f"storage_state (auth.json) が見つかりません: {auth_state}")

    data = load_note_yaml(note_yaml)
    blocks = data.get("blocks") or []
    meta = data.get("meta") or {}
    tags = hashtags if hashtags is not None else list(meta.get("hashtags") or [])

    asset_root = note_yaml.parent.resolve()
    resolved_image_dir = image_dir.resolve() if image_dir is not None else None
    print(f"note_yaml : {note_yaml}\nblocks    : {len(blocks)}\nimage_dir : {resolved_image_dir}\nhashtags  : {tags}")
    if edit_key:
        print(f"edit      : {edit_key}（既存記事の本文を全部消して入力し直します）")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        viewport = viewport or VIEWPORT
        context_opts: dict = {"storage_state": str(auth_state), "viewport": viewport}
        if record_video_dir is not None:
            # Playwright の動画録画はページの描画領域だけを撮る（アドレスバーやタブは含まない）
            record_video_dir.mkdir(parents=True, exist_ok=True)
            context_opts.update(record_video_dir=str(record_video_dir), record_video_size=viewport)
        context = browser.new_context(**context_opts)
        page = context.new_page()
        try:
            page.set_default_timeout(TIMEOUT_DEFAULT_MS)
            if edit_key:
                page.goto(note_edit_url(edit_key))
                wait_editor_ready(page)
            else:
                page.goto(NOTE_NEW_URL)
            page.wait_for_timeout(2000)
            close_popovers(page)

            print("apply_meta 開始")
            apply_meta(page, meta, asset_root, resolved_image_dir, edit=edit_key is not None)
            print("apply_note_blocks 開始")
            apply_note_blocks(page, blocks, asset_root, resolved_image_dir)
            input_toc(page)
            print("本文入力完了")

            if not no_pause:
                print("Playwright Inspector で一時停止します。内容を確認して Resume してください。")
                page.pause()

            page.wait_for_timeout(500)
            if edit_key:
                # 公開済み記事では文言が変わる可能性があるため「公開に進む」「更新に進む」のどちらも受ける
                page.get_by_role("button", name=re.compile(r"^(公開|更新)に進む$")).first.click()
            else:
                page.get_by_role("button", name="公開に進む").click()
            if tags:
                page.get_by_role("combobox", name="ハッシュタグを追加する").fill(",".join(tags))

            final = "更新（公開）" if edit_key else "公開"
            print(f"投稿準備が完了しました。{final}ボタンは手動で押してください（{close_wait_sec:g} 秒後にブラウザを閉じます）。")
            page.wait_for_timeout(close_wait_sec * 1000)
        finally:
            # 動画は context を閉じた時点で書き出される。途中で失敗してもそこまでの録画を残す
            context.close()
            if record_video_dir is not None and page.video is not None:
                _save_video(page.video, record_video_dir, note_yaml.stem)
            browser.close()


def _parse_viewport(text: str) -> dict:
    """'1024x768' 形式を {"width": 1024, "height": 768} にする。"""
    try:
        w, h = (int(v) for v in text.lower().replace("×", "x").split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"幅x高さ の形式で指定してください（例: 1024x768）: {text}") from None
    if w <= 0 or h <= 0:
        raise argparse.ArgumentTypeError(f"幅・高さは正の整数で指定してください: {text}")
    return {"width": w, "height": h}


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="note 用 YAML を読み、note.com エディタに順に入力する（Playwright）")
    p.add_argument("note_yaml", type=Path, help="notecomexport が生成した note 用 YAML")
    p.add_argument("--imagedir", type=Path, default=None,
                   help="画像探索の基点ディレクトリ（優先）。見つからない場合は YAML のディレクトリ基準で解決する")
    p.add_argument("--auth-state", type=Path, default=None,
                   help="Playwright の storage_state (JSON)。省略時は環境変数 NOTE_AUTH_STATE")
    p.add_argument("--hashtags", type=str, default=None,
                   help="カンマ区切りのハッシュタグ。指定時は YAML の meta.hashtags を上書きする")
    p.add_argument("--no-pause", action="store_true", help="本文入力後の Inspector 一時停止を行わない")
    p.add_argument("--close-wait", type=float, default=CLOSE_WAIT_SEC, metavar="SEC",
                   help=f"公開直前の画面でブラウザを閉じるまでの秒数（既定: {CLOSE_WAIT_SEC}）")
    p.add_argument("--viewport", type=_parse_viewport, default=None, metavar="WxH",
                   help=f"ページ描画領域のサイズ（例: 1024x768）。録画サイズも同じになる（既定: {VIEWPORT['width']}x{VIEWPORT['height']}）")
    p.add_argument("--edit", type=str, default=None, metavar="URL|KEY",
                   help="既存記事を更新する。記事 URL（https://note.com/USER/n/KEY）、エディタ URL、記事キー（n で始まる英数字）のいずれか。"
                        "タイトルを差し替え、本文を全部消してから入力し直す。既存のカバー画像は残す")
    p.add_argument("--record-video", type=Path, default=None, metavar="DIR",
                   help="自動操作を録画して DIR に {YAML名}_{日時}.webm で保存する。録画範囲はページの描画領域（ビューポート）のみ")
    return p


def main() -> int:
    args = build_arg_parser().parse_args()
    auth = args.auth_state or (Path(os.environ["NOTE_AUTH_STATE"]) if os.environ.get("NOTE_AUTH_STATE") else None)
    if auth is None:
        print("--auth-state か環境変数 NOTE_AUTH_STATE で storage_state を指定してください", file=sys.stderr)
        return 2
    if args.close_wait < 0:
        print("--close-wait には 0 以上の秒数を指定してください", file=sys.stderr)
        return 2
    edit_key = None
    if args.edit is not None:
        try:
            edit_key = parse_note_key(args.edit)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 2
    tags = None
    if args.hashtags is not None:
        tags = [t.strip() for t in args.hashtags.split(",") if t.strip()]
        tags = [t if t.startswith("#") else f"#{t}" for t in tags]
    try:
        run_note_automation(args.note_yaml.resolve(), auth.resolve(), args.imagedir, tags, args.no_pause, args.close_wait,
                            args.record_video.resolve() if args.record_video else None, args.viewport, edit_key)
    except FileNotFoundError as e:
        print(e, file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
