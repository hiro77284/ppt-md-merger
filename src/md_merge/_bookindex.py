"""巻末索引（bookindex）の収集・並べ替え・展開。

設計は docs/design_book_index.md。

原稿に書く印は 2 種類:

- A: インライン span ``[語]{.index}`` / ``[語]{.index yomi=よみ key=見出し語}``
- B: 不可視リーフ ``{{idx:見出し語}}`` / ``{{idx:見出し語:よみ}}``

``bookindexcollect`` は結合済み MD からこれらを集め、語ごとに「どの #id ブロック
（chapter / section / subsection の ``{{#id:}}`` から次の同種マーカーの手前まで）に
出たか」を ``kind: bookindex`` の YAML に書く。並べ替え・グループ見出しも
ここで決める。ページ番号は PDF（Typst）の組版時に filters/bookindex.lua と
semantic_macros.typ の ``sem-bookindex`` が解決する。

見出し語の同一性は、Lua 側（pandoc.utils.stringify）と一致するよう :func:`span_key`
で正規化した文字列の完全一致で判定する（英字の大小は区別する）。
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime
from pathlib import Path

import yaml

from md_merge._idmarker import ID_MARKER_RE

KIND = "bookindex"
TERMS_KIND = "bookindex_terms"
SCHEMA_VERSION = 1

# レシピの bookindex: セクションのキーと既定値
BOOKINDEX_KEYS = frozenset({"terms", "missing-yomi", "group-heads", "page-range", "columns", "html"})
MISSING_YOMI_VALUES = ("warn", "error")
HTML_VALUES = ("drop", "sections")
DEFAULTS = {
    "missing-yomi": "warn",
    "group-heads": True,
    "page-range": True,
    "columns": 2,
    "html": "drop",
}

# #id ブロックの区切りにする TYPE（image / var は区切らない）
BLOCK_TYPES = frozenset({"chapter", "section", "subsection"})

# グループ見出し
GROUP_SYMBOL = "記号・数字"
GROUP_OTHER = "その他"   # よみが無く並べられない語（漢字などを含む）
KANA_ROWS = (
    ("あ", "あいうえお"),
    ("か", "かきくけこ"),
    ("さ", "さしすせそ"),
    ("た", "たちつてと"),
    ("な", "なにぬねの"),
    ("は", "はひふへほ"),
    ("ま", "まみむめも"),
    ("や", "やゆよ"),
    ("ら", "らりるれろ"),
    ("わ", "わゐゑをん"),
)
_ROW_OF = {ch: head for head, chars in KANA_ROWS for ch in chars}

# ── 記法の正規表現 ─────────────────────────────────────────────────────────

# [text]{attrs}（puremd と同じ形。``](`` のリンクとは ``]{`` で区別する）
_SPAN_RE = re.compile(r"\[([^\[\]]*)\]\{([^}]*)\}")
# {{idx:...}}
IDX_LEAF_RE = re.compile(r"\{\{idx:([^}]*)\}\}")
# 単独行の {{printindex}}
PRINTINDEX_RE = re.compile(r"^[ \t]*\{\{printindex\}\}[ \t]*$")
_ATTR_KV_RE = re.compile(r"""([A-Za-z_][\w-]*)=(?:"([^"]*)"|'([^']*)'|(\S+))""")
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_INLINE_CODE_RE = re.compile(r"(`+)(?:(?!\1).)+?\1")
_SOURCE_COMMENT_RE = re.compile(r"^<!-- source: (.+) -->$")
_ANY_MARKER_RE = re.compile(r"\{\{[^}]*\}\}")


# ── 印の解析 ───────────────────────────────────────────────────────────────


def parse_span_attrs(attr: str) -> tuple[list[str], dict[str, str]]:
    """span の属性文字列を (classes, key=value) に分ける。"""
    classes = [tok[1:] for tok in attr.split() if tok.startswith(".") and len(tok) > 1]
    kv: dict[str, str] = {}
    for m in _ATTR_KV_RE.finditer(attr):
        val = next(g for g in (m.group(2), m.group(3), m.group(4)) if g is not None)
        kv[m.group(1)] = val
    return classes, kv


def normalize_key(text: str) -> str:
    """見出し語の同一性判定用の正規化（空白の連続を 1 つにし、前後を詰める）。"""
    return " ".join(text.split())


def span_key(content: str) -> str:
    """span の中身（Markdown）から、Lua 側の stringify と同じ見出し語を作る。

    強調の ``*`` / ``_``（語の両端を囲むもの）、インラインコードの `` ` ``、
    バックスラッシュエスケープを外す。
    """
    s = content
    s = re.sub(r"\\(.)", r"\1", s)
    s = s.replace("`", "")
    s = re.sub(r"(\*{1,3}|_{1,3})(\S(?:.*?\S)?)\1", r"\2", s)
    return normalize_key(s)


def parse_idx_leaf(body: str) -> tuple[str, str | None]:
    """``{{idx:BODY}}`` の BODY を (見出し語, よみ) に分ける。よみは省略可。"""
    if ":" in body:
        key, yomi = body.split(":", 1)
        yomi = yomi.strip() or None
    else:
        key, yomi = body, None
    return normalize_key(key), yomi


def iter_marks(line: str):
    """1 行から (見出し語, よみ) を出現順に返す。インラインコード内は無視する。"""
    scan = _INLINE_CODE_RE.sub(lambda m: " " * len(m.group(0)), line)
    found: list[tuple[int, str, str | None]] = []
    for m in _SPAN_RE.finditer(scan):
        classes, kv = parse_span_attrs(m.group(2))
        if "index" not in classes:
            continue
        key = normalize_key(kv["key"]) if kv.get("key") else span_key(line[m.start(1):m.end(1)])
        found.append((m.start(), key, kv.get("yomi") or None))
    for m in IDX_LEAF_RE.finditer(scan):
        key, yomi = parse_idx_leaf(line[m.start(1):m.end(1)])
        found.append((m.start(), key, yomi))
    found.sort(key=lambda t: t[0])
    for _, key, yomi in found:
        yield key, yomi


def strip_marks(text: str) -> str:
    """索引の印を外した文字列を返す（A は中身を残す、B は消す）。

    {{title:}} などの参照で見出しの文字列を別の場所に写すとき、写した先が
    索引に載らないようにするために使う。
    """
    def span_repl(m: re.Match) -> str:
        classes, kv = parse_span_attrs(m.group(2))
        if "index" not in classes:
            return m.group(0)
        rest_classes = [c for c in classes if c != "index"]
        if not rest_classes:
            return m.group(1)
        return f"[{m.group(1)}]{{{' '.join('.' + c for c in rest_classes)}}}"

    text = _SPAN_RE.sub(span_repl, text)
    return IDX_LEAF_RE.sub("", text)


# ── よみと並べ替え ─────────────────────────────────────────────────────────

_SMALL_TO_LARGE = str.maketrans("ぁぃぅぇぉっゃゅょゎゕゖ", "あいうえおつやゆよわかけ")


def _kata_to_hira(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def _is_kana(c: str) -> bool:
    return "ぁ" <= c <= "ゟ" or "゠" <= c <= "ヿ" or c in "ー・"


def needs_yomi(key: str) -> bool:
    """かな・英数字・記号だけでできていない語（漢字などを含む）なら True。"""
    for c in unicodedata.normalize("NFKC", key):
        if c.isascii() or _is_kana(c):
            continue
        cat = unicodedata.category(c)
        if cat.startswith(("L", "N")):
            return True
    return False


def yomi_keys(yomi: str) -> tuple[str, str]:
    """よみから (第 1 キー, 第 2 キー) を作る。

    第 1 キー: ひらがな化・小書きを並字・濁点半濁点を外す・長音「ー」を無視。
    第 2 キー: 濁点半濁点を残したひらがな（「はし」→「ばし」→「ぱし」）。
    """
    s = _kata_to_hira(unicodedata.normalize("NFKC", yomi))
    s = s.replace("ー", "").replace("・", "")
    secondary = s.translate(_SMALL_TO_LARGE)
    decomposed = unicodedata.normalize("NFD", secondary)
    primary = unicodedata.normalize("NFC", decomposed.replace("゙", "").replace("゚", ""))
    return primary, secondary


def group_of(key: str, yomi: str | None) -> str:
    if yomi:
        primary, _ = yomi_keys(yomi)
        head = _ROW_OF.get(primary[:1])
        if head:
            return head
    first = unicodedata.normalize("NFKC", key)[:1]
    if first.isascii() and first.isalpha():
        return first.upper()
    if needs_yomi(key) and not yomi:
        return GROUP_OTHER
    if first and _is_kana(first):
        head = _ROW_OF.get(yomi_keys(first)[0][:1])
        if head:
            return head
    return GROUP_SYMBOL


def _group_rank(group: str) -> int:
    if group == GROUP_SYMBOL:
        return 0
    if len(group) == 1 and "A" <= group <= "Z":
        return 1 + ord(group) - ord("A")
    for i, (head, _) in enumerate(KANA_ROWS):
        if group == head:
            return 100 + i
    return 1000


def sort_key(key: str, yomi: str | None, group: str) -> tuple:
    nk = unicodedata.normalize("NFKC", key)
    if yomi:
        primary, secondary = yomi_keys(yomi)
        return (_group_rank(group), primary, secondary, nk)
    if group == GROUP_OTHER or group == GROUP_SYMBOL:
        return (_group_rank(group), nk, "", nk)
    if _is_kana(nk[:1]):
        primary, secondary = yomi_keys(nk)
        return (_group_rank(group), primary, secondary, nk)
    return (_group_rank(group), nk.casefold(), nk, nk)


# ── 辞書 ───────────────────────────────────────────────────────────────────


def load_terms(paths: list[Path]) -> dict[str, str]:
    """よみの辞書（``kind: bookindex_terms``）を読む。後に書いたファイルが優先。"""
    result: dict[str, str] = {}
    for p in paths:
        if not p.exists():
            logging.warning("bookindex.terms のファイルが見つかりません: %s", p)
            continue
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8-sig")) or {}
        except yaml.YAMLError as e:
            logging.warning("bookindex.terms を読めません: %s: %s", p, e)
            continue
        if not isinstance(data, dict):
            logging.warning("bookindex.terms の形式が違います（マッピングが必要）: %s", p)
            continue
        if data.get("kind") not in (None, TERMS_KIND):
            logging.warning("bookindex.terms の kind が %s ではありません: %s", TERMS_KIND, p)
        terms = data.get("terms") or {}
        if not isinstance(terms, dict):
            logging.warning("bookindex.terms の terms: はマッピング（見出し語: よみ）で書いてください: %s", p)
            continue
        for k, v in terms.items():
            if v is None:
                continue
            result[normalize_key(str(k))] = str(v).strip()
    return result


def bookindex_settings(recipe: dict) -> dict:
    """レシピの bookindex: を既定値で補って返す（不正値は警告して既定値）。"""
    sect = recipe.get("bookindex") or {}
    if not isinstance(sect, dict):
        logging.warning("bookindex: はマッピングで書いてください（無視します）")
        sect = {}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in sect.items() if k in BOOKINDEX_KEYS})
    if out["missing-yomi"] not in MISSING_YOMI_VALUES:
        logging.warning("bookindex.missing-yomi は warn / error です: %r（warn にします）", out["missing-yomi"])
        out["missing-yomi"] = "warn"
    if out["html"] not in HTML_VALUES:
        logging.warning("bookindex.html は drop / sections です: %r（drop にします）", out["html"])
        out["html"] = "drop"
    cols = out["columns"]
    if isinstance(cols, bool) or not isinstance(cols, int) or cols < 1:
        logging.warning("bookindex.columns は 1 以上の整数です: %r（2 にします）", cols)
        out["columns"] = 2
    terms = out.get("terms")
    out["terms"] = [] if not terms else ([terms] if isinstance(terms, str) else list(terms))
    return out


def bookindex_errors(recipe: dict) -> list[str]:
    """validate 用: bookindex: セクションの値の誤り（警告として出す）。"""
    sect = recipe.get("bookindex")
    if sect is None:
        return []
    if not isinstance(sect, dict):
        return ["bookindex: はマッピングで書いてください"]
    msgs: list[str] = []
    if "missing-yomi" in sect and sect["missing-yomi"] not in MISSING_YOMI_VALUES:
        msgs.append(f"bookindex.missing-yomi は warn / error です: {sect['missing-yomi']!r}")
    if "html" in sect and sect["html"] not in HTML_VALUES:
        msgs.append(f"bookindex.html は drop / sections です: {sect['html']!r}")
    if "columns" in sect:
        c = sect["columns"]
        if isinstance(c, bool) or not isinstance(c, int) or c < 1:
            msgs.append(f"bookindex.columns は 1 以上の整数です: {c!r}")
    for k in ("group-heads", "page-range"):
        if k in sect and not isinstance(sect[k], bool):
            msgs.append(f"bookindex.{k} は true / false です: {sect[k]!r}")
    t = sect.get("terms")
    if t is not None and not isinstance(t, (str, list)):
        msgs.append("bookindex.terms はファイル名か、その一覧で書いてください")
    return msgs


# ── 収集 ───────────────────────────────────────────────────────────────────


class BookIndexError(ValueError):
    """missing-yomi: error のときの、よみの無い語。"""


def collect(content: str, terms_dict: dict[str, str] | None = None, *, missing_yomi: str = "warn") -> dict:
    """結合済み MD から索引データ（YAML の terms: 部分などを含む dict）を作る。

    戻り値: ``{"terms": [...], "printindex": bool, "mark_count": int}``
    """
    terms_dict = terms_dict or {}
    entries: dict[str, dict] = {}
    current_id: str | None = None
    current_source: str | None = None
    printindex = False
    mark_count = 0
    fence: str | None = None

    for line_no, line in enumerate(content.splitlines(), start=1):
        mf = _FENCE_RE.match(line)
        if fence is not None:
            if mf and mf.group(1)[0] == fence[0] and len(mf.group(1)) >= len(fence) \
                    and not line.strip()[len(mf.group(1)):].strip():
                fence = None
            continue
        if mf:
            fence = mf.group(1)
            continue

        m_src = _SOURCE_COMMENT_RE.match(line.rstrip())
        if m_src:
            current_source = m_src.group(1)
            continue
        if PRINTINDEX_RE.match(line):
            printindex = True
            continue
        for m in ID_MARKER_RE.finditer(line):
            if m.group(1) in BLOCK_TYPES:
                current_id = f"{m.group(1)}:{m.group(2)}:{m.group(3)}"

        for key, yomi in iter_marks(line):
            mark_count += 1
            if not key:
                logging.warning("[bookindex] 見出し語が空の印を無視します（%d 行目, %s）", line_no, current_source)
                continue
            if _ANY_MARKER_RE.search(key):
                logging.warning(
                    "[bookindex] 見出し語にマーカーが入っています（render 前に集めるので展開されません）: %r（%d 行目, %s）",
                    key, line_no, current_source,
                )
            e = entries.get(key)
            if e is None:
                e = entries[key] = {"key": key, "yomi": None, "_yomis": [], "occurrences": []}
            if yomi:
                e["_yomis"].append((yomi, line_no, current_source))
            occ = e["occurrences"]
            if occ and occ[-1]["id"] == current_id and occ[-1]["source"] == current_source:
                occ[-1]["count"] += 1
            else:
                occ.append({"id": current_id, "source": current_source, "count": 1})

    missing: list[str] = []
    for key, e in entries.items():
        yomis = e.pop("_yomis")
        distinct = []
        for y, _, _ in yomis:
            if y not in distinct:
                distinct.append(y)
        if len(distinct) > 1:
            where = ", ".join(f"{y}（{ln} 行目）" for y, ln, _ in yomis)
            logging.warning("[bookindex] 見出し語 %r に食い違うよみがあります: %s — 最初の %r を使います", key, where, distinct[0])
        if distinct:
            e["yomi"] = distinct[0]
        elif key in terms_dict:
            e["yomi"] = terms_dict[key]
        elif not needs_yomi(key):
            e["yomi"] = None
        else:
            missing.append(key)
        e["group"] = group_of(key, e["yomi"])

    if missing:
        msg = "[bookindex] よみが無い見出し語（bookindex.terms の辞書か yomi= で指定してください）: " + ", ".join(missing)
        if missing_yomi == "error":
            raise BookIndexError(msg)
        logging.warning("%s — 「%s」に入れます", msg, GROUP_OTHER)

    ordered = sorted(entries.values(), key=lambda e: sort_key(e["key"], e["yomi"], e["group"]))
    terms = [{"key": e["key"], "yomi": e["yomi"], "group": e["group"], "occurrences": e["occurrences"]} for e in ordered]
    return {"terms": terms, "printindex": printindex, "mark_count": mark_count}


def write_bookindex(path: Path, terms: list[dict], yaml_path: Path, yaml_dir: Path) -> None:
    try:
        config_yaml_display = yaml_path.relative_to(yaml_dir).as_posix()
    except ValueError:
        config_yaml_display = yaml_path.as_posix()
    data = {
        "schema_version": SCHEMA_VERSION,
        "kind": KIND,
        "generated": {
            "by": "md-merge",
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
        "source": {"config_yaml": config_yaml_display},
        "terms": terms,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def load_bookindex(path: Path) -> list[dict] | None:
    """``kind: bookindex`` の YAML から terms を読む（無ければ None）。"""
    if not path.exists():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if data.get("kind") != KIND:
        logging.warning("索引データの kind が %s ではありません: %s", KIND, path)
        return None
    return list(data.get("terms") or [])


# ── {{printindex}} の展開（pandoc 段）────────────────────────────────────


def _typst_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def grouped(terms: list[dict]) -> list[tuple[str, list[dict]]]:
    groups: list[tuple[str, list[dict]]] = []
    for t in terms:
        g = t.get("group") or GROUP_SYMBOL
        if not groups or groups[-1][0] != g:
            groups.append((g, []))
        groups[-1][1].append(t)
    return groups


def typst_index_block(terms: list[dict], settings: dict) -> str:
    """索引ページの raw typst ブロック（``sem-bookindex`` の呼び出し）を作る。"""
    lines = ["```{=typst}", "#sem-bookindex("]
    lines.append(f"  columns: {int(settings['columns'])},")
    lines.append(f"  page-range: {'true' if settings['page-range'] else 'false'},")
    lines.append("  groups: (")
    for head, items in grouped(terms):
        h = _typst_str(head) if settings["group-heads"] else "none"
        keys = "".join(_typst_str(t["key"]) + ", " for t in items)
        lines.append(f"    (head: {h}, keys: ({keys})),")
    lines.append("  ),")
    lines.append(")")
    lines.append("```")
    return "\n".join(lines)


def _html_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def html_index_block(terms: list[dict], settings: dict, id_map: dict[str, dict]) -> str:
    """HTML の索引（語 → 出現した節の番号）の raw html ブロックを作る。"""
    out = ["```{=html}", '<div class="bookindex">']
    for head, items in grouped(terms):
        if settings["group-heads"]:
            out.append(f'<p class="bookindex-head">{_html_escape(head)}</p>')
        out.append("<ul>")
        for t in items:
            refs: list[str] = []
            for occ in t.get("occurrences") or []:
                fid = occ.get("id")
                if not fid:
                    continue
                ent = id_map.get(fid) or {}
                text = ent.get("number") or ent.get("title") or fid
                text = strip_marks(str(text))
                if text not in refs:
                    refs.append(text)
            ref_html = ", ".join(_html_escape(r) for r in refs)
            sep = " — " if ref_html else ""
            out.append(f"<li>{_html_escape(t['key'])}{sep}{ref_html}</li>")
        out.append("</ul>")
    out.append("</div>")
    out.append("```")
    return "\n".join(out)


def expand_printindex(text: str, replacement: str) -> tuple[str, int]:
    """単独行の ``{{printindex}}``（コードフェンスの外）を *replacement* に置き換える。"""
    out: list[str] = []
    fence: str | None = None
    count = 0
    for line in text.split("\n"):
        mf = _FENCE_RE.match(line)
        if fence is not None:
            if mf and mf.group(1)[0] == fence[0] and len(mf.group(1)) >= len(fence):
                fence = None
            out.append(line)
            continue
        if mf:
            fence = mf.group(1)
            out.append(line)
            continue
        if PRINTINDEX_RE.match(line.rstrip("\r")):
            count += 1
            out.append(replacement)
            continue
        out.append(line)
    return "\n".join(out), count
