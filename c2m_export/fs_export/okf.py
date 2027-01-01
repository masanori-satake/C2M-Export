"""Open Knowledge Format (OKF) v0.3 バンドル補助モジュール.

ファイルシステムモードの出力先ルートを OKF バンドルのルートとして扱い、
予約ファイル名 (index.md / log.md) との衝突回避と、束ルート index.md の
生成を行う。対応表は docs/okf-mapping.md を参照。
"""

import logging
import os
import re
from typing import List, Optional, Tuple
from urllib.parse import quote

import yaml

logger = logging.getLogger(__name__)

OKF_VERSION = "0.3"

# OKF 仕様 §3.1 の予約ファイル名 (拡張子を除いた茎)。コンセプトには使えない。
RESERVED_STEMS = {"index", "log"}

_BUNDLE_TITLE = "Confluence エクスポート"
_BUNDLE_DESCRIPTION = "C2M-Export が Confluence から出力した OKF v0.3 バンドルです。"


def body_file_name_for_stem(stem: str) -> str:
    """タイトル由来の茎から本文ファイル名を決める.

    OKF の予約名 (index.md / log.md) と衝突する場合は、コンセプトとして
    認識されるよう ``-page`` を付けて回避する。大文字小文字を区別しない
    ファイルシステムでも衝突しないよう、小文字化して判定する。
    """
    if stem.lower() in RESERVED_STEMS:
        return f"{stem}-page.md"
    return f"{stem}.md"


def _escape_link_text(text: str) -> str:
    """Markdown リンクテキストとして安全な形にエスケープする."""
    return text.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")


def _default_frontmatter_lines() -> List[str]:
    return [
        "---",
        f'okf_version: "{OKF_VERSION}"',
        f'title: "{_BUNDLE_TITLE}"',
        f'description: "{_BUNDLE_DESCRIPTION}"',
        "---",
    ]


def _preserved_frontmatter_lines(index_path: str) -> Optional[List[str]]:
    """既存 index.md のフロントマター行を保持用に取り出す.

    OKF 仕様 §8.1 は index.md 再生成時に既存フロントマターの保持を求める。
    ただし okf_version だけは現在の出力形式に合わせて更新する。
    フロントマターが無い・閉じていない場合は None を返す。
    """
    try:
        with open(index_path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    if not lines or lines[0] != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i] == "---":
            block = lines[: i + 1]
            version_line = f'okf_version: "{OKF_VERSION}"'
            # 引用符付きキー ("okf_version": / 'okf_version':) も同じキーとして扱い、
            # 重複キーを出さないよう既存行はすべて取り除いてから1行だけ入れる。
            kept = [block[0]]
            replaced = False
            for line in block[1:-1]:
                if re.match(r"^[\"\']?okf_version[\"\']?\s*:", line):
                    if not replaced:
                        kept.append(version_line)
                        replaced = True
                    continue
                kept.append(line)
            if not replaced:
                kept.insert(1, version_line)
            kept.append(block[-1])
            return kept
    return None


def generate_bundle_index(entries: List[Tuple[str, str]], frontmatter_lines: Optional[List[str]] = None) -> str:
    """束ルート index.md の内容を生成する.

    Args:
        entries: (ルートページのタイトル, 出力ルートからの相対パス) のリスト。
            相対パスは ``/`` 区切りで、リンク先としてパーセントエンコードする。
        frontmatter_lines: 保持する既存フロントマター行。None の場合は既定値を使う。

    Returns:
        index.md 全体の文字列 (末尾改行付き)
    """
    lines = list(frontmatter_lines) if frontmatter_lines else _default_frontmatter_lines()
    lines.extend(["", "# Confluence ページ", ""])
    for title, rel_path in entries:
        link = quote(rel_path, safe="/")
        lines.append(f"* [{_escape_link_text(title)}]({link}) - Confluence Page")
    return "\n".join(lines) + "\n"


def write_bundle_index(output_dir: str, entries: List[Tuple[str, str]]) -> str:
    """出力ルートへ束ルート index.md を書き出す.

    ルートページ本文は常に出力ルート直下のサブディレクトリ内に置かれるため、
    page_filename_mode が title / index のどちらでも本文ファイルとは衝突しない。
    既存 index.md のフロントマターは保持し、本文 (目次) のみ再生成する。

    Returns:
        書き出した index.md のパス
    """
    os.makedirs(output_dir, exist_ok=True)
    index_path = os.path.join(output_dir, "index.md")
    content = generate_bundle_index(entries, _preserved_frontmatter_lines(index_path))
    tmp_path = index_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    os.replace(tmp_path, index_path)
    return index_path


def _frontmatter_identifies_page(path: str, page_id: str) -> bool:
    """ファイルのフロントマターが指定ページの本文であることを示すか判定する."""
    try:
        with open(path, encoding="utf-8") as f:
            if f.readline().strip() != "---":
                return False
            lines = []
            for line in f:
                if line.strip() == "---":
                    break
                lines.append(line)
            else:
                return False
        metadata = yaml.safe_load("".join(lines))
    except (OSError, UnicodeError, yaml.YAMLError):
        return False
    if not isinstance(metadata, dict):
        return False
    if "confluence_page_id" in metadata and str(metadata["confluence_page_id"]) != str(page_id):
        return False
    url = str(metadata.get("confluence_url") or metadata.get("resource") or "")
    return url.endswith(f"/pages/viewpage.action?pageId={page_id}")


def remove_stale_reserved_body(page_dir: str, body_file_name: str, page_id: str) -> bool:
    """予約名回避で改名されたページの旧本文 (index.md / log.md) を取り除く.

    旧名は現在の本文名から決定的に導けるため、再取得に失敗してマニフェストが
    新名へ進んだ後でも、次回の同期・フル出力で掃除できる。誤削除を防ぐため、
    旧ファイルのフロントマターが同じページを指す場合にのみ削除する。

    Returns:
        削除したら True
    """
    if not body_file_name.endswith("-page.md"):
        return False
    stem = body_file_name[: -len("-page.md")]
    if stem.lower() not in RESERVED_STEMS:
        return False
    stale_path = os.path.join(page_dir, f"{stem}.md")
    if not os.path.lexists(stale_path) or not _frontmatter_identifies_page(stale_path, page_id):
        return False
    try:
        os.remove(stale_path)
    except OSError as e:
        logger.warning(
            f"現象: 旧本文ファイル ({stale_path}) の削除に失敗しました。 原因: {e} "
            "対処方法: 手動で削除してください (OKF 予約名の残骸は目次として誤読されます)。"
        )
        return False
    logger.info(f"旧本文ファイルを削除しました: {stale_path}")
    return True
