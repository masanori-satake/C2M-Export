"""Frontmatter (YAML フロントマター) 生成モジュール.

エクスポートされた Markdown ファイルの先頭に付与するメタデータブロックを生成する。
Open Knowledge Format (OKF) v0.3 のコンセプトとして読めるよう、必須の type と
任意の title / resource / sources / generated を出力し、従来の confluence_* 等の
キーも互換のため残す。対応表は docs/okf-mapping.md を参照。
"""

import json
import re
from datetime import datetime
from typing import Dict, List, Optional

# OKF コンセプト種別。Confluence ページ 1 件が 1 コンセプトに対応する。
OKF_TYPE = "Confluence Page"

# OKF の actor 表記 (§7)。生成主体はこのツール自身である。
GENERATED_BY = "process:c2m-export"

_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _quote(value: object) -> str:
    """YAML のダブルクォート文字列として安全な形に変換する.

    JSON 文字列は YAML のダブルクォートスカラーとしてそのまま読めるため、
    改行や制御文字を含むタイトルでもフロントマターが壊れない。
    """
    return json.dumps(str(value), ensure_ascii=False)


def _rfc3339(value: Optional[str]) -> Optional[str]:
    """RFC 3339 として解釈できる日時だけを正規化して返す.

    OKF の日時キー (generated.at / sources[].last_modified) は RFC 3339 の
    date-time か full-date のみ有効なため、オフセットの無い日時や解釈できない
    文字列は捏造せず None を返し、呼び出し側でそのキーを省略する。
    """
    if not value:
        return None
    text = str(value).strip()
    if _DATE_ONLY_RE.match(text):
        return text
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.isoformat()


def generate_frontmatter(
    page_id: str,
    space_key: str,
    base_url: str,
    title: str,
    version: Optional[int] = None,
    last_modified: Optional[str] = None,
    exported_at: Optional[str] = None,
    fields: Optional[List[str]] = None,
) -> str:
    """ページメタデータから YAML フロントマター文字列を生成する.

    OKF v0.3 項目 (type / title / resource / sources / generated)、
    x-c2m-* 拡張キー、従来キー (confluence_url 等) をこの順で出力する。
    verified / status / stale_after / superseded_by は、根拠となる情報を
    取得していないため出力しない (未検証・stable 既定として読まれる)。

    Args:
        page_id: Confluence ページ ID
        space_key: Space キー
        base_url: Confluence のベース URL
        title: ページタイトル
        version: ページのバージョン番号
        last_modified: 最終更新日時 (ISO 8601 形式文字列)
        exported_at: エクスポート日時 (ISO 8601 形式文字列、未指定時は現在時刻)
        fields: フロントマターに含めるフィールド名のリスト。None の場合はすべての項目を出力する。
            OKF 必須の type と、従来から必須だった confluence_url (および同じ URL を指す
            resource) は、指定にかかわらず常に出力する。それ以外の項目は指定された
            ものだけを出力するため、従来の設定のままでは sources / generated 等は
            出力されず、OKF 項目も含めたい場合はフィールド名を追加する必要がある。

    Returns:
        --- で囲まれた YAML フロントマターブロック文字列 (末尾改行付き)
    """
    clean_base = base_url.rstrip("/")
    confluence_url = f"{clean_base}/pages/viewpage.action?pageId={page_id}"

    if exported_at is None:
        exported_at = datetime.now().astimezone().isoformat()

    generated_at = _rfc3339(exported_at)
    source_last_modified = _rfc3339(last_modified)

    sources_lines = [
        "sources:",
        f"  - id: {_quote(f'confluence-page-{page_id}')}",
        f"    resource: {_quote(confluence_url)}",
        f"    title: {_quote(title)}",
    ]
    if source_last_modified:
        sources_lines.append(f"    last_modified: {_quote(source_last_modified)}")

    generated_lines = ["generated:", f"  by: {_quote(GENERATED_BY)}"]
    if generated_at:
        generated_lines.append(f"  at: {_quote(generated_at)}")

    # キー名 -> 出力行。並び順がそのままフロントマターの出力順になる。
    blocks: Dict[str, List[str]] = {
        "type": [f"type: {_quote(OKF_TYPE)}"],
        "title": [f"title: {_quote(title)}"],
        "resource": [f"resource: {_quote(confluence_url)}"],
        "sources": sources_lines,
        "generated": generated_lines,
        "x-c2m-page-id": [f"x-c2m-page-id: {_quote(page_id)}"],
        "x-c2m-space-key": [f"x-c2m-space-key: {_quote(space_key)}"],
    }
    if version is not None:
        blocks["x-c2m-version"] = [f"x-c2m-version: {int(version)}"]
    blocks["confluence_url"] = [f"confluence_url: {_quote(confluence_url)}"]
    blocks["confluence_page_id"] = [f"confluence_page_id: {_quote(page_id)}"]
    blocks["confluence_space_key"] = [f"confluence_space_key: {_quote(space_key)}"]
    if version is not None:
        blocks["version"] = [f"version: {_quote(version)}"]
    if last_modified:
        blocks["last_modified"] = [f"last_modified: {_quote(last_modified)}"]
    blocks["exported_at"] = [f"exported_at: {_quote(exported_at)}"]

    if fields is not None:
        # OKF 必須の type と、従来必須の confluence_url / 同じ URL の resource は常に出す。
        forced = {"type", "resource", "confluence_url"}
        selected_keys = [key for key in blocks if key in fields or key in forced]
    else:
        selected_keys = list(blocks.keys())

    lines = ["---"]
    for key in selected_keys:
        lines.extend(blocks[key])
    lines.append("---")
    lines.append("")

    return "\n".join(lines) + "\n"
