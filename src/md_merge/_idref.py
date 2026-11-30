"""``{{num|title|label|rawtitle:...}}`` 参照の共通処理と ``{{alias:名前}}`` 別名。

参照先は FULL_ID（``TYPE:PART:LOCAL``）か、``@名前`` の別名で書ける。

- 別名は ``{{#id:...}}`` と同じ行に ``{{alias:名前}}`` と書いて付ける
  （例 ``{{#id:section:guide:install}} {{alias:install}}``）。
- 参照は ``{{label:@install}}`` のように ``@`` を付ける。TYPE・PART・LOCAL を後で
  変えても、別名を変えなければ参照は壊れない。
- 名前には空白・``:``・``@``・``{``・``}`` を使えない。文書全体で一意（重複は idcollect が警告）。
"""

from __future__ import annotations

import re

# 参照: {{num:TYPE:PART:LOCAL}} / {{num:@名前}}（num/title/label/rawtitle）
REF_RE = re.compile(
    r'\{\{(num|title|label|rawtitle):(@[^{}:@\s]+|[^:}]+:[^:}]+:[^}]+)\}\}'
)
# 別名の宣言（#id 行に書く）。除去用に前の空白も含める。
ALIAS_MARK_RE = re.compile(r'\s*\{\{alias:([^}]*)\}\}')
_ALIAS_NAME_RE = re.compile(r'[^{}:@\s]+')


def alias_name_error(name: str) -> str | None:
    """別名として使えない名前なら理由を返す。使えるなら None。"""
    if not name:
        return "名前が空です"
    if not _ALIAS_NAME_RE.fullmatch(name):
        return "空白・':'・'@'・'{'・'}' は使えません"
    return None


def lookup_ref(resolved_map: dict[str, dict], key: str) -> dict | None:
    """参照キー（FULL_ID か ``@名前``）に対応するエントリを返す。無ければ None。

    *resolved_map* は full_id → エントリ。別名は各エントリの ``alias`` から引く
    （同じ別名が複数あれば後のものが勝つ。FULL_ID の重複と同じ扱い）。
    """
    if key.startswith("@"):
        name = key[1:]
        found = None
        for entry in resolved_map.values():
            if entry.get("alias") == name:
                found = entry
        return found
    return resolved_map.get(key)
