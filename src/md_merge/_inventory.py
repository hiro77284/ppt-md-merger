import logging
import re
from datetime import datetime
from pathlib import Path

import yaml

from md_merge._idmarker import ID_MARKER_RE as _ID_RE
from md_merge._idmarker import find_malformed_id_markers
from md_merge._idref import ALIAS_MARK_RE, alias_name_error

_SOURCE_COMMENT_RE = re.compile(r'^<!-- source: (.+) -->$')
# md_merge directive comment inserted before auto chapter/section/subsection markers,
# carrying the numbering value: '+' (increment) or an integer (reset to that value).
_MD_MERGE_DIRECTIVE_RE = re.compile(r'^<!--\s*md_merge\s+\{\{(chapter|section|subsection):([^}]*)\}\}')
# Raw slide title carried from pptmdexport (the slide's title placeholder text).
_RAWTITLE_DIRECTIVE_RE = re.compile(r'^<!--\s*md_merge_rawtitle:\s?(.*?)\s*-->\s*$')
_HEADING_RE = re.compile(r'^(#{1,3})\s+(.*)')
# {{nonum}} on the {{#id:}} line: the entry is registered (referable) but takes
# no number and does not advance any numbering counter.
_NONUM_RE = re.compile(r'\{\{nonum\}\}')
_KNOWN_TYPES = frozenset({"chapter", "section", "subsection", "image", "var"})

_EXPECTED_HEADING_LEVEL = {"chapter": 1, "section": 2, "subsection": 3}


def _extract_heading(line: str) -> tuple[str | None, int]:
    """Return (title_text, heading_level) for #/##/### lines, or (None, 0)."""
    m = _HEADING_RE.match(line.rstrip())
    if not m:
        return None, 0
    return m.group(2).strip(), len(m.group(1))


def extract_entries(
    merged_content: str,
    merged_path: Path,
    yaml_dir: Path,
) -> list[dict]:
    """Scan *merged_content* for {{#id:...}} markers and return inventory entries.

    *merged_path* and source file paths are recorded relative to *yaml_dir*.
    Current source file is tracked via <!-- source: ... --> comments that
    expand_md inserts at the top of each expanded file.

    The line immediately following each ID marker is inspected for a heading
    (#/##/###) to populate the title field.
    """
    entries: list[dict] = []
    current_source: str = "<DUMMY>"
    pending_numbering_op: tuple[str, str] | None = None
    pending_rawtitle: str | None = None

    try:
        merged_display = merged_path.relative_to(yaml_dir).as_posix()
    except ValueError:
        merged_display = merged_path.as_posix()

    lines = merged_content.splitlines()

    for i, line in enumerate(lines):
        line_no = i + 1

        m_src = _SOURCE_COMMENT_RE.match(line.rstrip())
        if m_src:
            current_source = m_src.group(1)
            # New source file boundary: drop any directive not yet consumed so it
            # cannot leak onto a marker in the next file.
            pending_numbering_op = None
            pending_rawtitle = None
            continue

        m_dir = _MD_MERGE_DIRECTIVE_RE.match(line.rstrip())
        if m_dir:
            pending_numbering_op = (m_dir.group(1), m_dir.group(2).strip())
            continue

        m_rt = _RAWTITLE_DIRECTIVE_RE.match(line.rstrip())
        if m_rt:
            pending_rawtitle = m_rt.group(1)
            continue

        for marker, reason in find_malformed_id_markers(line):
            logging.warning(
                "Malformed ID marker %s at line %d (%s): %s"
                " — not registered (expected {{#id:TYPE:PART:LOCAL}})",
                marker, line_no, current_source, reason,
            )

        matches = list(_ID_RE.finditer(line))
        if not matches:
            continue

        next_line = lines[i + 1] if i + 1 < len(lines) else ""
        heading_text, heading_level = _extract_heading(next_line)
        nonum = bool(_NONUM_RE.search(line))
        alias = _line_alias(line, line_no, current_source, len(matches))

        for idx, m in enumerate(matches):
            id_type, part_id, local_id = m.group(1), m.group(2), m.group(3)

            if id_type not in _KNOWN_TYPES:
                logging.warning(
                    "Unknown identifier_type %r in {{#id:%s:%s:%s}} — accepted",
                    id_type, id_type, part_id, local_id,
                )

            if heading_text is None:
                logging.warning(
                    "No heading found after {{#id:%s:%s:%s}} at line %d — using 'TITLE NOT FOUND'",
                    id_type, part_id, local_id, line_no,
                )
                title = "TITLE NOT FOUND"
            else:
                title = heading_text
                expected_level = _EXPECTED_HEADING_LEVEL.get(id_type)
                if expected_level is not None and heading_level != expected_level:
                    logging.warning(
                        "Heading level mismatch for %s {{#id:%s:%s:%s}} at line %d:"
                        " expected %s, got %s",
                        id_type, id_type, part_id, local_id, line_no,
                        "#" * expected_level, "#" * heading_level,
                    )

            entry = {
                "full_id": f"{id_type}:{part_id}:{local_id}",
                "identifier_type": id_type,
                "part_id": part_id,
                "local_id": local_id,
                "title": title,
                # Raw slide title from the pptx title placeholder when available
                # (carried via the md_merge_rawtitle directive); otherwise falls
                # back to the verbatim heading text. Never altered by reference
                # expansion, so {{rawtitle:FULL_ID}} always yields the original.
                "rawtitle": pending_rawtitle if pending_rawtitle is not None else title,
                "source": {
                    "pptx": "<DUMMY>",
                    "md": current_source,
                },
                "location": {
                    "file": merged_display,
                    "line": line_no,
                },
            }
            # Carry an explicit numbering reset value ('+' = increment is the
            # default and left implicit); only non-'+' values need recording.
            if (pending_numbering_op is not None
                    and pending_numbering_op[0] == id_type
                    and pending_numbering_op[1] not in ("", "+")):
                entry["numbering_op"] = pending_numbering_op[1]
            if nonum:
                entry["nonum"] = True
            if alias is not None and idx == 0:
                entry["alias"] = alias
            entries.append(entry)

        pending_numbering_op = None
        pending_rawtitle = None

    warn_duplicate_full_ids(entries)
    warn_duplicate_aliases(entries)
    return entries


def _line_alias(line: str, line_no: int, source: str, n_ids: int) -> str | None:
    """#id 行の {{alias:名前}} を返す（無い・不正なら None）。"""
    names = ALIAS_MARK_RE.findall(line)
    if not names:
        return None
    if len(names) > 1:
        logging.warning(
            "Multiple {{alias:}} at line %d (%s) — only the first (%s) is used",
            line_no, source, names[0],
        )
    name = names[0].strip()
    reason = alias_name_error(name)
    if reason is not None:
        logging.warning(
            "Invalid {{alias:%s}} at line %d (%s): %s — ignored", name, line_no, source, reason,
        )
        return None
    if n_ids > 1:
        logging.warning(
            "{{alias:%s}} at line %d (%s) is on a line with %d {{#id:}} markers"
            " — attached to the first one only",
            name, line_no, source, n_ids,
        )
    return name


def warn_duplicate_aliases(entries: list[dict]) -> None:
    """同じ別名が複数の ID に付いていたら警告する（参照は後のものに結び付く）。"""
    by_alias: dict[str, list[dict]] = {}
    for e in entries:
        if e.get("alias"):
            by_alias.setdefault(e["alias"], []).append(e)
    for name, es in by_alias.items():
        if len(es) > 1:
            places = ", ".join(
                f"{e['full_id']} line {e['location']['line']} ({e['source']['md']})" for e in es
            )
            logging.warning(
                "Duplicate alias {{alias:%s}} appears %d times: %s"
                " — references {{...:@%s}} use only the last one",
                name, len(es), places, name,
            )


def find_duplicate_full_ids(entries: list[dict]) -> dict[str, list[dict]]:
    """同じ full_id を持つエントリを full_id ごとにまとめて返す（2 件以上のものだけ、出現順）。"""
    by_id: dict[str, list[dict]] = {}
    for e in entries:
        fid = e.get("full_id")
        if fid:
            by_id.setdefault(fid, []).append(e)
    return {fid: es for fid, es in by_id.items() if len(es) > 1}


def warn_duplicate_full_ids(entries: list[dict]) -> None:
    """FULL_ID の重複を警告する。

    重複していると採番は 2 回進むが、render と参照（{{num:}} 等）は 1 件にしか
    結び付かない（後に出たほうが勝つ）ため、番号や参照が黙ってずれる。
    """
    for fid, es in find_duplicate_full_ids(entries).items():
        places = ", ".join(
            f"line {e['location']['line']} ({e['source']['md']})" for e in es
        )
        logging.warning(
            "Duplicate ID {{#id:%s}} appears %d times: %s"
            " — numbering advances for each, but render/references use only the last one",
            fid, len(es), places,
        )


def write_inventory(
    inventory_path: Path,
    entries: list[dict],
    yaml_path: Path,
    yaml_dir: Path,
) -> None:
    try:
        config_yaml_display = yaml_path.relative_to(yaml_dir).as_posix()
    except ValueError:
        config_yaml_display = yaml_path.as_posix()

    data = {
        "schema_version": 1,
        "kind": "id_inventory",
        "document": {
            "document_id": "<DUMMY>",
            "title": "<DUMMY>",
        },
        "generated": {
            "by": "md-merge",
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
        },
        "source": {
            "config_yaml": config_yaml_display,
        },
        "entries": entries,
    }
    inventory_path.parent.mkdir(parents=True, exist_ok=True)
    with inventory_path.open("w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
