from __future__ import annotations

import logging
import re
import os
from pathlib import Path
from typing import Any, TextIO

import pptx.presentation as pptx_presentation
import yaml
from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn

from md_merge._idmarker import malformed_reason

from ._com import dispatch_powerpoint
from ._xmltext import single_line_text
from ._csl import (
    CSL_MARKER,
    delete_slides as _csl_delete_slides,
    find_marked_slides as _csl_find_marked_slides,
    resolve_csl_mode,
    strip_marker_in_run,
)
from ._slide_operation import (
    SlideOperation,
    _iter_shape_text_fragments,
    format_slide_operations_block,
)


chapter_title_format = r'#CHAPTNUM##SEPA##CONTENT#'
section_title_format = r'#CHAPTNUM##DELM##SECTNUM##SEPA##CONTENT#'
subsection_title_format = r'#CHAPTNUM##DELM##SECTNUM##DELM##SUBSECTNUM##SEPA##CONTENT#'

NOREPLACE_MARKER = "#NOREPLACE#"
NONUMBERING_MARKER = "#NONUMBERING#"

# 見出し内強制改行マーカー {{br}}。HTML では <br>、GFM では除去されるが、pptx の
# スライドタイトルは1行に収めるため置換時に除去する（空白入り・大文字小文字の揺れも許容）。
_BR_MARKER_RE = re.compile(r"\{\{\s*br\s*\}\}", re.IGNORECASE)


def _apply_index_counter(current: int, value: Any) -> int:
    if value is None:
        return current + 1
    if isinstance(value, int) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)

    s = str(value).strip()
    if not s:
        return current + 1
    if s.isdigit():
        return int(s)
    if s.startswith("+"):
        rest = s[1:]
        if rest.isdigit():
            return current + int(rest)
        return current + 1 if rest == "" else current
    if s.startswith("-"):
        rest = s[1:]
        if rest.isdigit():
            return current - int(rest)
        return current - 1 if rest == "" else current
    return current


_INDEXER_DEFAULTS: dict[str, Any] = {
    "chapter_marker": "#CHAPTER#",
    "section_marker": "#SECTION#",
    "subsection_marker": "#SUBSECTION#",
    "stay_marker": "#STAY#",
    "delimiter": ".",
    "separator": ") ",
    "deletecsl": False,
    "deletecsp": False,
}


# 章マーカーの標準記法と省略記法。chapter_marker がどちらか（既定値含む）なら両方を章マーカー
# として扱う。"#CHAPT#" は "#CHAPTER#" の部分文字列ではないため二重検出は起きない。
CHAPTER_MARKER_SPELLINGS = ("#CHAPTER#", "#CHAPT#")


def chapter_markers(config: dict[str, Any] | None) -> tuple[str, ...]:
    """chapt_section で章マーカーとして扱う文字列（空文字は含めない）を返す。

    ``indexer.chapter_marker`` が ``#CHAPTER#`` / ``#CHAPT#``（未指定・既定値を含む）の
    ときは両方を、独自の文字列のときはその文字列だけを返す。
    """
    marker = str(_get_indexer_value(config, "chapter_marker"))
    if marker in CHAPTER_MARKER_SPELLINGS:
        return CHAPTER_MARKER_SPELLINGS
    return (marker,) if marker else ()


def _get_indexer_value(config: dict[str, Any] | None, key: str) -> Any:
    default = _INDEXER_DEFAULTS[key]
    if config is None:
        return default
    raw = config.get("indexer")
    if not isinstance(raw, dict):
        return default
    if key not in raw:
        return default
    val = raw[key]
    if val == "":
        return default
    return val


def format_indexer_config_block(config: dict[str, Any]) -> str:
    lines: list[str] = ["indexer 設定:"]
    raw = config.get("indexer")
    if not isinstance(raw, dict):
        lines.append("  （indexer セクションなし。参照用の既定値）")
        for key, default in _INDEXER_DEFAULTS.items():
            lines.append(f"  {key}: {default!r}")
        return "\n".join(lines) + "\n"
    for key, default in _INDEXER_DEFAULTS.items():
        if key in raw:
            lines.append(f"  {key}: {raw[key]!r}")
        else:
            lines.append(f"  {key}: {default!r} （既定）")
    return "\n".join(lines) + "\n"


def load_slide_titles(prs: pptx_presentation.Presentation) -> list[tuple[int, str]]:
    result: list[tuple[int, str]] = []
    for index, slide in enumerate(prs.slides, start=1):
        title_text = ""
        if slide.shapes.title is not None:
            title_text = single_line_text(slide.shapes.title.text or "")
        result.append((index, title_text))
    return result


def replace_slide_title(
    prs: pptx_presentation.Presentation,
    slide_number: int,
    title: str,
) -> None:
    # スライドタイトルは1行に収めるため {{br}}（見出し内強制改行）は除去する。
    title = _BR_MARKER_RE.sub("", title)
    # ソフト改行（Shift+Enter → \x0b）や制御文字は lxml が拒否するので 1 行化・除去する。
    title = single_line_text(title)
    n = len(prs.slides)
    if slide_number < 1 or slide_number > n:
        raise ValueError(f"スライド番号が範囲外です: {slide_number} （プレゼンは {n} 枚）")
    slide = prs.slides[slide_number - 1]
    if slide.shapes.title is None:
        raise ValueError(f"スライド {slide_number} にタイトルプレースホルダがありません。")

    tf = slide.shapes.title.text_frame
    txBody = tf._txBody
    paras = txBody.findall(qn("a:p"))

    if not paras:
        slide.shapes.title.text = title
        return

    # Keep only the first paragraph (preserves <a:pPr>: alignment, spacing, etc.)
    for p in paras[1:]:
        txBody.remove(p)

    para = paras[0]
    # Remove line breaks and field elements in this paragraph
    for br in para.findall(qn("a:br")):
        para.remove(br)
    for fld in para.findall(qn("a:fld")):
        para.remove(fld)

    runs = para.findall(qn("a:r"))
    if runs:
        # Set text on the first run (preserves <a:rPr>: font, size, bold, color)
        t_elem = runs[0].find(qn("a:t"))
        if t_elem is None:
            t_elem = etree.SubElement(runs[0], qn("a:t"))
        t_elem.text = title
        for r in runs[1:]:
            para.remove(r)
    else:
        r_elem = etree.SubElement(para, qn("a:r"))
        t_elem = etree.SubElement(r_elem, qn("a:t"))
        t_elem.text = title


def load_slide_all_shape_texts(prs: pptx_presentation.Presentation) -> list[str]:
    combined: list[str] = []
    for slide in prs.slides:
        parts: list[str] = []
        for shape in slide.shapes:
            parts.extend(_iter_shape_text_fragments(shape))
        combined.append("".join(parts))
    return combined


def compute_chapt_section_titles(
    operations: list[SlideOperation],
    slide_texts: list[str],
    config: dict[str, Any] | None,
) -> list[tuple[int, str]]:
    """chapt_section モードの章・節・小節カウンタを進め、書き換え後のタイトルを返す。

    戻り値は ``(結合後スライド番号, 新タイトル)`` のリスト。``#NONUMBERING#`` を含む
    スライドは（カウンタは進めたうえで）結果に含めない。
    """
    chapter_count = 0
    section_count = 0
    subsection_count = 0
    result: list[tuple[int, str]] = []

    chapter_marker_list = chapter_markers(config)
    section_marker = str(_get_indexer_value(config, "section_marker"))
    subsection_marker = str(_get_indexer_value(config, "subsection_marker"))
    stay_marker = str(_get_indexer_value(config, "stay_marker"))
    delimiter = str(_get_indexer_value(config, "delimiter"))
    separator = str(_get_indexer_value(config, "separator"))

    chapsectfreeze_flag = False
    # 直近のスライドの階層（#STAY# 等でカウンタが進まないスライドはこの階層の書式を引き継ぐ）
    chapt_or_section_flag = "chapter"

    for operation in operations:
        if operation.action == "insertslide":
            slide_body = slide_texts[operation.composedslidenum - 1]
            # insertpptx 項目の chapter / section / subsection / nonumbering / stay
            item_keys = operation.numbering or {}
            has_nonumbering = NONUMBERING_MARKER in slide_body or item_keys.get("nonumbering") is True
            has_chapt = any(m in slide_body for m in chapter_marker_list)
            has_sect = bool(section_marker) and section_marker in slide_body
            has_subsect = bool(subsection_marker) and subsection_marker in slide_body
            has_stay = (bool(stay_marker) and stay_marker in slide_body) or item_keys.get("stay") is True
            counting = not chapsectfreeze_flag and not has_stay

            item_levels = [k for k in ("chapter", "section", "subsection") if k in item_keys]
            if item_levels:
                # 項目のキーはスライド上の #CHAPTER# / #SECTION# / #SUBSECTION# より優先する。
                # 階層（タイトル書式）は書いたうちの最上位、カウンタは各キーの値に従う。
                has_chapt = item_levels[0] == "chapter"
                has_sect = item_levels[0] == "section"
                has_subsect = item_levels[0] == "subsection"
                if counting:
                    chapt_or_section_flag = item_levels[0]
                    if "chapter" in item_keys:
                        chapter_count = _apply_index_counter(chapter_count, item_keys["chapter"])
                        section_count = 0
                        subsection_count = 0
                    if "section" in item_keys:
                        section_count = _apply_index_counter(section_count, item_keys["section"])
                        subsection_count = 0
                    if "subsection" in item_keys:
                        subsection_count = _apply_index_counter(subsection_count, item_keys["subsection"])
            else:
                if has_chapt and counting:
                    chapt_or_section_flag = "chapter"
                    chapter_count = _apply_index_counter(chapter_count, "+")
                    section_count = 0
                    subsection_count = 0
                if has_sect and counting:
                    chapt_or_section_flag = "section"
                    section_count = _apply_index_counter(section_count, "1")
                    subsection_count = 0
                if has_subsect and not has_chapt and not has_sect and counting:
                    chapt_or_section_flag = "subsection"
                    subsection_count = _apply_index_counter(subsection_count, "+")

                if not has_chapt and not has_sect and not has_subsect and counting:
                    chapt_or_section_flag = "section"
                    section_count = _apply_index_counter(section_count, "+")
                    subsection_count = 0

            title_disp = operation.slidetitle if operation.slidetitle else "(タイトルなし)"
            if has_chapt or chapt_or_section_flag == "chapter":
                newtitle = (
                    chapter_title_format
                    .replace("#CHAPTNUM#", str(chapter_count))
                    .replace("#SEPA#", separator)
                    .replace("#CONTENT#", title_disp)
                )
            elif has_sect or chapt_or_section_flag == "section":
                newtitle = (
                    section_title_format
                    .replace("#CHAPTNUM#", str(chapter_count))
                    .replace("#DELM#", delimiter)
                    .replace("#SECTNUM#", str(section_count))
                    .replace("#SEPA#", separator)
                    .replace("#CONTENT#", title_disp)
                )
            else:
                newtitle = (
                    subsection_title_format
                    .replace("#CHAPTNUM#", str(chapter_count))
                    .replace("#DELM#", delimiter)
                    .replace("#SECTNUM#", str(section_count))
                    .replace("#SUBSECTNUM#", str(subsection_count))
                    .replace("#SEPA#", separator)
                    .replace("#CONTENT#", title_disp)
                )

            if not has_nonumbering:
                result.append((operation.composedslidenum, newtitle))

        elif operation.action == "chapter":
            chapter_count = _apply_index_counter(chapter_count, operation.value)
            section_count = _apply_index_counter(section_count, "0")
            subsection_count = 0
        elif operation.action == "section":
            section_count = _apply_index_counter(section_count, operation.value)
            subsection_count = 0
        elif operation.action == "subsection":
            subsection_count = _apply_index_counter(subsection_count, operation.value)
        elif operation.action == "beginstay":
            chapsectfreeze_flag = True
        elif operation.action == "endstay":
            chapsectfreeze_flag = False

    return result


def compute_section_only_titles(
    operations: list[SlideOperation],
    slide_texts: list[str],
    config: dict[str, Any] | None,
) -> list[tuple[int, str]]:
    """section モード（節だけの 1 階層の連番）のカウンタを進め、書き換え後のタイトルを返す。

    - 章（``#CHAPTER#`` / ``#CHAPT#``、``- chapter:``）と小節（``#SUBSECTION#``、
      ``- subsection:``）は無視する（マーカー付きスライドも普通のスライドとして数える）。
    - ``#SECTION#`` のスライドで番号を 1 にして付番を開始する。以降のスライドは 1 ずつ進む。
      再び ``#SECTION#`` があればそこで 1 に戻る（chapter_section の節マーカーと同じ）。
    - 付番開始前（最初の ``#SECTION#`` / ``- section:`` / insertpptx の ``section`` より前）の
      スライドは番号を付けない（表紙など）。
    - ``#STAY#`` / ``stay: true`` / ``- beginstay`` 〜 ``- endstay`` はカウンタを進めず直前の番号、
      ``#NONUMBERING#`` / ``nonumbering: true`` はカウンタを進めたうえでタイトルを書き換えない
      （chapter_section と同じ）。
    - insertpptx の ``section`` キーはスライド上の ``#SECTION#`` より優先し、値どおりカウンタを
      動かす（省略・"+" = +1、"+N"、"-"、"-N"、N = その番号）。``chapter`` / ``subsection`` キーは無視。

    書式は ``N<separator>タイトル``（既定 ``1) タイトル``）。
    """
    section_count = 0
    started = False
    freeze = False
    result: list[tuple[int, str]] = []

    section_marker = str(_get_indexer_value(config, "section_marker"))
    stay_marker = str(_get_indexer_value(config, "stay_marker"))
    separator = str(_get_indexer_value(config, "separator"))

    for operation in operations:
        if operation.action == "insertslide":
            slide_body = slide_texts[operation.composedslidenum - 1]
            item_keys = operation.numbering or {}
            has_nonumbering = NONUMBERING_MARKER in slide_body or item_keys.get("nonumbering") is True
            has_sect = bool(section_marker) and section_marker in slide_body
            has_stay = (bool(stay_marker) and stay_marker in slide_body) or item_keys.get("stay") is True
            counting = not freeze and not has_stay

            if counting:
                if "section" in item_keys:
                    section_count = _apply_index_counter(section_count, item_keys["section"])
                    started = True
                elif has_sect:
                    section_count = 1
                    started = True
                elif started:
                    section_count += 1

            if started and not has_nonumbering:
                title_disp = operation.slidetitle if operation.slidetitle else "(タイトルなし)"
                result.append((operation.composedslidenum, f"{section_count}{separator}{title_disp}"))

        elif operation.action == "section":
            section_count = _apply_index_counter(section_count, operation.value)
            started = True
        elif operation.action == "beginstay":
            freeze = True
        elif operation.action == "endstay":
            freeze = False
        # chapter / subsection 操作は section モードでは無視する

    return result


def compute_numbered_titles(
    operations: list[SlideOperation],
    slide_texts: list[str],
    config: dict[str, Any] | None,
) -> list[tuple[int, str]]:
    """indexer.pptxnumbering に応じて chapter_section か section の付番を行う。"""
    if pptxnumbering_mode(config) == "section":
        return compute_section_only_titles(operations, slide_texts, config)
    return compute_chapt_section_titles(operations, slide_texts, config)


def pptxnumbering_mode(config: dict[str, Any] | None) -> str:
    """indexer.pptxnumbering を正規化して返す（未指定・False は "no"、chapt_section は chapter_section）。"""
    raw = (config or {}).get("indexer")
    value = raw.get("pptxnumbering", "no") if isinstance(raw, dict) else "no"
    if value is False or value is None:
        return "no"
    value = str(value)
    return "chapter_section" if value == "chapt_section" else value


def postprocess_after_merge(
    pptx_path: Path,
    log_file: Path,
    duplicate_to: TextIO | None = None,
    config: dict[str, Any] | None = None,
    operations: list[SlideOperation] = [],
    csl_mode: str | None = None,
) -> None:
    slides_modified = False

    merged_prs = Presentation(str(pptx_path))
    rows = load_slide_titles(merged_prs)
    lines: list[str] = []
    slide_texts = load_slide_all_shape_texts(merged_prs)

    for composedslidenum, newtitle in compute_numbered_titles(operations, slide_texts, config):
        try:
            replace_slide_title(merged_prs, composedslidenum, newtitle)
            slides_modified = True
        except ValueError:
            pass

    ppt_saved_by_com_shape_delete, deleted_csl_slides = _run_modify_slide_shapes(
        pptx_path, merged_prs, config, csl_mode,
    )

    # CSL スライド削除後は出力スライド一覧から削除分を除き、連番を振り直す
    if deleted_csl_slides:
        dropped = set(deleted_csl_slides)
        kept = [title for i, title in rows if i not in dropped]
        rows = list(enumerate(kept, start=1))

    for i, title in rows:
        lines.append(f"[{i}] {title}" if title else f"[{i}] (タイトルなし)")

    block = "出力スライド一覧:\n" + "\n".join(lines) + "\n"
    if duplicate_to is not None:
        print(block, end="", file=duplicate_to)

    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as f:
        f.write(block)

    if slides_modified:
        if not ppt_saved_by_com_shape_delete:
            merged_prs.save(str(pptx_path))


_CHAPT_SECTION_STAY_MARKERS = (
    re.compile(r"#CHAPTER#\s?.*"),
    re.compile(r"#CHAPT#\s?.*"),
    re.compile(r"#SECTION#\s?.*"),
    re.compile(r"#SUBSECTION#\s?.*"),
    re.compile(r"#STAY#\s?.*"),
)


def _strip_chapter_section_stay_markers_from_text_frame(tf: Any) -> None:
    for paragraph in tf.paragraphs:
        full = paragraph.text
        if not any(m in full for m in ("#CHAPTER#", "#CHAPT#", "#SECTION#", "#SUBSECTION#", "#STAY#")):
            continue
        new_full = full
        for pat in _CHAPT_SECTION_STAY_MARKERS:
            new_full = pat.sub("", new_full)
        if new_full != full:
            paragraph.text = new_full


def _strip_chapter_section_stay_markers_from_shape(shape: Any) -> None:
    if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            _strip_chapter_section_stay_markers_from_shape(child)
        return
    if getattr(shape, "has_text_frame", False) and shape.text_frame is not None:
        _strip_chapter_section_stay_markers_from_text_frame(shape.text_frame)


# 判定専用マーカー（#NOREPLACE# / #NONUMBERING#）。判定はシェイプテキストを読み終えた
# 後（タイトル書き換え・置換スキップの判定後）に行い、ここではマーカー文字列と直後の
# 空白 1 文字だけを消す（#CHAPTER# 等と違い行の残りは消さない）。
_FLAG_MARKER_RE = re.compile(
    "(?:" + re.escape(NOREPLACE_MARKER) + "|" + re.escape(NONUMBERING_MARKER) + r")[ \t\u3000]?"
)


def _strip_flag_markers_from_text_frame(tf: Any) -> None:
    for paragraph in tf.paragraphs:
        full = paragraph.text
        if NOREPLACE_MARKER not in full and NONUMBERING_MARKER not in full:
            continue
        # まずラン単位で消す（書式を保つ）。ランをまたいでマーカーが残る場合のみ
        # 段落テキストごと置き換える（#CHAPTER# 等の除去と同じ扱い）。
        for run in paragraph.runs:
            if NOREPLACE_MARKER in run.text or NONUMBERING_MARKER in run.text:
                run.text = _FLAG_MARKER_RE.sub("", run.text)
        rest = paragraph.text
        if NOREPLACE_MARKER in rest or NONUMBERING_MARKER in rest:
            paragraph.text = _FLAG_MARKER_RE.sub("", rest)


def _strip_flag_markers_from_shape(shape: Any) -> None:
    """``#NOREPLACE#`` / ``#NONUMBERING#`` をシェイプ（グループ・表セル含む）から除去する。"""
    if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
        for child in shape.shapes:
            _strip_flag_markers_from_shape(child)
        return
    if getattr(shape, "has_table", False) and shape.table is not None:
        for row in shape.table.rows:
            for cell in row.cells:
                if cell.text_frame is not None:
                    _strip_flag_markers_from_text_frame(cell.text_frame)
        return
    if getattr(shape, "has_text_frame", False) and shape.text_frame is not None:
        _strip_flag_markers_from_text_frame(shape.text_frame)


def replace_markers(run: Any, csl_mode: str, deletecsp: bool) -> tuple[bool, bool]:
    """一般マーカー（#CSP#/#TEMP#/#MEMO#）と CSL マーカーをラン単位で処理する。

    CSL マーカーの扱いは *csl_mode* に従う:
      ``strip``  — ``#CSL#`` 以降を除去する（CSL マーカー消去処理）
      ``delete`` — テキストは触らない。スライドごと後段で削除される
      ``keep``   — 一切触らない（個別 pptx の前処理／ppt_to_* パイプライン）
    """
    tobreak = False
    needshapedeletion = False
    if re.search(r'#CSP#', run.text):
        if deletecsp:
            needshapedeletion = True
            tobreak = True
        else:
            run.text = re.sub(r'#CSP#\s?', '', run.text)
    if re.search(r'#TEMP#', run.text) or re.search(r'#MEMO#', run.text):
        needshapedeletion = True
        tobreak = True
    if CSL_MARKER in run.text:
        if csl_mode == "strip":
            strip_marker_in_run(run)
        elif csl_mode == "delete":
            tobreak = True
    return tobreak, needshapedeletion


def _run_modify_slide_shapes(
    pptx_path: Path,
    prs: Any,
    config: dict[str, Any] | None,
    csl_mode: str | None = None,
) -> tuple[bool, list[int]]:
    """Run marker cleanup (``modify_slide_shapes``) using *config* indexer flags.

    *csl_mode* を明示すると ``indexer.deletecsl`` より優先される。個別 pptx の前処理は
    ``"keep"`` を渡して CSL マーカーを残す。
    """
    if csl_mode is None:
        csl_mode = resolve_csl_mode(_get_indexer_value(config, "deletecsl"))
    deletecsp = _get_indexer_value(config, "deletecsp")
    return modify_slide_shapes(pptx_path, prs, csl_mode, deletecsp)


def _collect_com_shape_text_for_markers(shape: Any) -> str:
    """Return concatenated text from a leaf COM shape (text frame + table cells)."""
    parts: list[str] = []
    try:
        if bool(shape.HasTextFrame) or shape.HasTextFrame == -1:
            if shape.TextFrame.HasText:
                parts.append(shape.TextFrame.TextRange.Text or "")
    except Exception:
        pass
    try:
        if shape.HasTable:
            table = shape.Table
            for r in range(1, table.Rows.Count + 1):
                for c in range(1, table.Columns.Count + 1):
                    try:
                        parts.append(table.Cell(r, c).Shape.TextFrame.TextRange.Text or "")
                    except Exception:
                        pass
    except Exception:
        pass
    return "".join(parts)


def _delete_com_shapes_with_markers(shapes: Any, deletecsp: bool) -> int:
    """Recursively delete shapes that contain markers. Returns count deleted.

    Groups: if the group name contains #CSP# (and deletecsp), the entire group
    is deleted without recursing into children. Otherwise children are checked.
    Leaves: text content is checked for #CSP#/#TEMP#/#MEMO#.
    """
    deleted = 0
    for shape in reversed(list(shapes)):
        try:
            if shape.Type == 6:  # msoGroup
                if deletecsp and "#CSP#" in (shape.Name or ""):
                    logging.debug(
                        "win32com: #CSP# 検出 → グループ削除 (name=%r)", shape.Name
                    )
                    shape.Delete()
                    deleted += 1
                else:
                    deleted += _delete_com_shapes_with_markers(shape.GroupItems, deletecsp)
            else:
                text = _collect_com_shape_text_for_markers(shape)
                if not text:
                    continue
                if "#CSP#" in text and deletecsp:
                    logging.debug("win32com: #CSP# 検出 → 削除 (shape): %r", text)
                if (
                    ("#CSP#" in text and deletecsp)
                    or "#TEMP#" in text
                    or "#MEMO#" in text
                ):
                    shape.Delete()
                    deleted += 1
        except Exception:
            pass
    return deleted


def _delete_csl_slides(pptx_path: Path, prs: Any) -> list[int]:
    """CSL スライド削除処理。削除したスライド番号（削除前の 1 始まり）を返す。"""
    targets = _csl_find_marked_slides(prs)
    if not targets:
        return []
    total = len(prs.slides._sldIdLst)
    if len(targets) == total:
        logging.warning(
            "全 %d スライドが %s を含むため、CSL スライド削除をスキップしました: %s",
            total, CSL_MARKER, pptx_path,
        )
        return []
    _csl_delete_slides(prs, targets)
    logging.info(
        "CSL スライド削除: %d/%d 枚を削除 (%s)",
        len(targets), total, ", ".join(map(str, targets)),
    )
    return targets


def modify_slide_shapes(pptx_path: Path, prs: Any, csl_mode: str, deletecsp: bool) -> tuple[bool, list[int]]:
    """マーカー処理を行い ``(win32com で保存したか, 削除した CSL スライド番号)`` を返す。"""
    # python-pptx pass: strip chapter/section/stay markers and do text cleanup,
    # then strip the flag markers (#NOREPLACE# / #NONUMBERING#).
    # Do NOT rely on python-pptx to decide whether win32com needs to run —
    # run-splitting and cross-paragraph text mean python-pptx may miss markers.
    has_temp_memo = False
    for slide in prs.slides:
        slide_full_text = "".join(
            frag for shape in slide.shapes for frag in _iter_shape_text_fragments(shape)
        )
        has_noreplace = NOREPLACE_MARKER in slide_full_text

        # Detect #TEMP#/#MEMO# via full slide text — covers text frames, tables, groups
        if "#TEMP#" in slide_full_text or "#MEMO#" in slide_full_text:
            has_temp_memo = True

        for shape in slide.shapes:
            if not has_noreplace:
                _strip_chapter_section_stay_markers_from_shape(shape)

            # --- table shapes ---
            if getattr(shape, "has_table", False) and shape.table is not None:
                if has_noreplace:
                    continue
                for row in shape.table.rows:
                    for cell in row.cells:
                        if cell.text_frame is None:
                            continue
                        cell_text = cell.text_frame.text or ""
                        if "#TEMP#" in cell_text or "#MEMO#" in cell_text:
                            continue  # win32com will delete whole shape
                        if "#CSP#" in cell_text and deletecsp:
                            logging.debug("python-pptx: #CSP# 検出 (table cell): %r", cell_text)
                            continue  # win32com will delete whole shape
                        for paragraph in cell.text_frame.paragraphs:
                            for run in paragraph.runs:
                                tobreak, _ = replace_markers(run, csl_mode, deletecsp)
                                if tobreak:
                                    break
                continue

            # --- text frame shapes ---
            if not shape.has_text_frame:
                continue

            full_text = shape.text_frame.text or ""

            if "#TEMP#" in full_text or "#MEMO#" in full_text:
                continue  # skip text cleanup; win32com will delete this shape

            # deletecsp shape deletion is not skipped by NOREPLACE
            if "#CSP#" in full_text and deletecsp:
                logging.debug("python-pptx: #CSP# 検出 (shape): %r", full_text)
                continue  # will be deleted by win32com; skip text cleanup

            if has_noreplace:
                continue  # text cleanup skipped for NOREPLACE slides

            # Text cleanup (remove markers from shapes that are kept)
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    tobreak, _ = replace_markers(run, csl_mode, deletecsp)
                    if tobreak:
                        break

        # 判定専用マーカーはこのスライドの判定（has_noreplace・付番・idresolve の
        # スキップ判定）がすべて済んだ後に消す。#NOREPLACE# スライドでも消す。
        for shape in slide.shapes:
            _strip_flag_markers_from_shape(shape)

    # CSL スライド削除処理は python-pptx パスの最後に行う（保存前）。付番はこれより
    # 前に済んでいるため、削除されたスライドの分だけ章・節番号は飛ぶ。
    deleted_csl_slides = _delete_csl_slides(pptx_path, prs) if csl_mode == "delete" else []

    prs.save(str(pptx_path))

    # win32com pass: authoritative deletion using TextRange.Text (full concatenated text).
    # Run when any deletion flag is active or #TEMP#/#MEMO# shapes were found.
    # win32com itself decides which shapes to actually delete.
    needs_com = deletecsp or has_temp_memo
    if not needs_com:
        return False, deleted_csl_slides

    newpptx_path_abs = os.path.abspath(pptx_path)
    win32pptapp = dispatch_powerpoint()
    try:
        win32prs = win32pptapp.Presentations.Open(str(newpptx_path_abs), WithWindow=False)
    except Exception as e:  # noqa: BLE001  原因を分かりやすく伝えて再送出
        logging.error(
            "#CSP#/#TEMP#/#MEMO# 削除のためマージ後ファイルを開き直せませんでした: %s: %s\n"
            "  スライド内の数式・OLE・埋め込みオブジェクトが PowerPoint 自動化で開けない状態に"
            "なっている可能性が高いです。該当オブジェクト（特に数式）を画像として貼り替えると回避できます。",
            newpptx_path_abs, e,
        )
        raise
    deleted = 0
    for slide in win32prs.Slides:
        deleted += _delete_com_shapes_with_markers(slide.Shapes, deletecsp)
    win32prs.Save()
    win32prs.Close()
    logging.info("modify_slide_shapes: %d shape(s) deleted via win32com", deleted)
    return True, deleted_csl_slides


# ── idresolve モード ───────────────────────────────────────────────────────

# Definition marker (declares an ID; collected by idcollect, must be unique per
# FULL_ID). In notes it also drives label-based title replacement for the slide
# that owns the definition.
_ID_MARKER_RE = re.compile(r'\{\{#id:([^}]*)\}\}')
# Reference markers (NOT definitions, NOT collected; the same FULL_ID may appear
# on many slides). They look up an already-resolved entry by FULL_ID and stamp it
# onto the slide title.
_ENCLOSENUM_RE = re.compile(r'\{\{enclosenum:([^}]+)\}\}')   # prepend "(number) "
_TITLELABEL_RE = re.compile(r'\{\{titlelabel:([^}]+)\}\}')   # replace with label


def _parse_title_markers(notes_text: str) -> list[tuple[str, str, bool]]:
    """Parse title-directive markers from notes text line by line.

    Returns a list of (kind, full_id, nolabel) in note order, where kind is:
      "iddef" — {{#id:FULL_ID}} definition (title := label; nolabel may skip it)
      "num"   — {{enclosenum:FULL_ID}} reference (title := "(number) " + title)
      "label" — {{titlelabel:FULL_ID}} reference (title := label)
      "bad"   — malformed {{#id:...}} (not TYPE:PART:LOCAL); warned, never applied
    ``nolabel`` is only meaningful for "iddef" (True when {{nolabel}} is on the
    same line).
    """
    result: list[tuple[str, str, bool]] = []
    for line in notes_text.splitlines():
        # {{nonum}} (unnumbered ID) leaves the slide title as is, like {{nolabel}}.
        nolabel = "{{nolabel}}" in line or "{{nonum}}" in line
        for m in _ID_MARKER_RE.finditer(line):
            if malformed_reason(m.group(1)) is not None:
                # 形式不正の {{#id:}} は ID として登録されないので "bad" として返し、
                # 呼び出し側で形式不正の警告を出す（タイトルは置換しない）。
                result.append(("bad", m.group(1), nolabel))
            else:
                result.append(("iddef", m.group(1), nolabel))
        for m in _ENCLOSENUM_RE.finditer(line):
            result.append(("num", m.group(1), False))
        for m in _TITLELABEL_RE.finditer(line):
            result.append(("label", m.group(1), False))
    return result


def _load_resolved_map(resolved_path: Path) -> dict[str, list[dict]]:
    with resolved_path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    result: dict[str, list[dict]] = {}
    for entry in (data.get("entries") or []):
        fid = entry.get("full_id", "")
        if fid:
            result.setdefault(fid, []).append(entry)
        # {{alias:名前}} の別名は "@名前" でも引ける（{{enclosenum:@名前}} 等）
        alias = entry.get("alias")
        if alias:
            result.setdefault(f"@{alias}", []).append(entry)
    return result


def _get_slide_notes_text(slide: Any) -> str:
    try:
        if not slide.has_notes_slide:
            return ""
        return slide.notes_slide.notes_text_frame.text or ""
    except Exception:
        return ""


def postprocess_idresolve(
    pptx_path: Path,
    resolved_path: Path,
    log_file: Path,
    duplicate_to: TextIO | None = None,
    config: dict[str, Any] | None = None,
    csl_mode: str | None = None,
) -> None:
    """Resolve slide titles from {{#id:...}} markers in notes using resolved ID map."""
    id_map = _load_resolved_map(resolved_path)
    prs = Presentation(str(pptx_path))

    lines: list[str] = []
    modified = False

    for slide_num, slide in enumerate(prs.slides, start=1):
        notes_text = _get_slide_notes_text(slide)
        markers = _parse_title_markers(notes_text)
        # Deterministic precedence regardless of note placement: apply label-setting
        # markers ("iddef"/"label") first, then number-prepend ("num") last, so a
        # slide carrying both ends up as "(number) label" rather than depending on
        # which marker appears first. sort() is stable, preserving order within each
        # group.
        markers.sort(key=lambda m: 1 if m[0] == "num" else 0)

        slide_full_text = "".join(
            frag for shape in slide.shapes for frag in _iter_shape_text_fragments(shape)
        )
        has_noreplace = NOREPLACE_MARKER in slide_full_text
        if has_noreplace and markers:
            logging.debug(
                "idresolve: スライド %d: %s があるため置換をスキップ",
                slide_num, NOREPLACE_MARKER,
            )

        # {{enclosenum:}} is applied at most once per slide: the first marker whose
        # FULL_ID resolves to exactly one entry wins; later ones are ignored so the
        # number is never prepended twice (e.g. "(1) (1) Title").
        enclosenum_applied = False

        for kind, full_id, nolabel in markers:
            if kind == "bad":
                reason = malformed_reason(full_id)
                msg = (
                    f"[警告] スライド {slide_num}: {{{{#id:{full_id}}}}} の形式が不正です"
                    f"（{reason}）。{{{{#id:TYPE:PART:LOCAL}}}} の形で書いてください"
                )
                logging.warning("idresolve: slide %d: malformed {{#id:%s}}: %s", slide_num, full_id, reason)
                lines.append(msg)
                continue
            if has_noreplace:
                continue
            if kind == "num" and enclosenum_applied:
                logging.debug(
                    "idresolve: スライド %d: {{enclosenum:}} は適用済みのためスキップ (%s)",
                    slide_num, full_id,
                )
                continue
            if kind == "iddef" and nolabel:
                logging.debug(
                    "idresolve: スライド %d: {{nolabel}} があるためタイトル置換をスキップ (%s)",
                    slide_num, full_id,
                )
                continue
            matches = id_map.get(full_id, [])
            if len(matches) == 0:
                msg = f"[警告] スライド {slide_num}: full_id '{full_id}' が resolved に見つかりません"
                logging.warning("idresolve: slide %d: full_id '%s' not found in resolved", slide_num, full_id)
                lines.append(msg)
            elif len(matches) > 1:
                msg = f"[警告] スライド {slide_num}: full_id '{full_id}' が resolved に {len(matches)} 件あります"
                logging.warning("idresolve: slide %d: full_id '%s' has %d entries", slide_num, full_id, len(matches))
                lines.append(msg)
            else:
                if kind == "num":
                    # {{enclosenum:FULL_ID}} reference: keep the slide title and
                    # prepend "(number) ".
                    enclosenum_applied = True
                    number = str(matches[0].get("number", ""))
                    cur_title = ""
                    if slide.shapes.title is not None:
                        cur_title = single_line_text(slide.shapes.title.text or "")
                    if number:
                        newtitle = f"({number}) {cur_title}".rstrip()
                    else:
                        # {{nonum}} entry: nothing to prepend; keep the title.
                        newtitle = cur_title
                else:
                    # iddef / {{titlelabel:FULL_ID}}: replace the title with label.
                    newtitle = matches[0].get("label", "")
                try:
                    replace_slide_title(prs, slide_num, newtitle)
                    modified = True
                    lines.append(f"[{slide_num}] {newtitle}")
                except Exception as exc:
                    msg = f"[警告] スライド {slide_num}: タイトル置換失敗 ({full_id}) - {exc}"
                    logging.warning("idresolve: slide %d: title replace failed: %s", slide_num, exc)
                    lines.append(msg)

    ppt_saved_by_com_shape_delete, _deleted_csl_slides = _run_modify_slide_shapes(
        pptx_path, prs, config, csl_mode,
    )

    if modified:
        if not ppt_saved_by_com_shape_delete:
            prs.save(str(pptx_path))

    block = "出力スライド一覧 (idresolve モード):\n" + "\n".join(lines) + "\n"
    if duplicate_to is not None:
        print(block, end="", file=duplicate_to)

    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as f:
        f.write(block)
