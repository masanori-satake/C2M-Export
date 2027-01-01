"""OKF v0.3 対応 (予約名回避・束ルート index.md・同期時の残骸掃除) のテスト."""

import os
from unittest.mock import MagicMock
from urllib.parse import unquote

import yaml

from c2m_export.fs_export.diff import compute_diff
from c2m_export.fs_export.manifest import Manifest, ManifestRoots, PageManifestEntry
from c2m_export.fs_export.models import PageNode
from c2m_export.fs_export.okf import body_file_name_for_stem, write_bundle_index
from c2m_export.fs_export.sync import Inventory, PageInventoryEntry, compute_paths_for_inventory, execute_sync
from c2m_export.fs_export.writer import export_tree_fs


def test_body_file_name_avoids_okf_reserved_names():
    """index / log というタイトルは OKF 予約名と衝突しない名前にする."""
    assert body_file_name_for_stem("index") == "index-page.md"
    assert body_file_name_for_stem("log") == "log-page.md"
    assert body_file_name_for_stem("Index") == "Index-page.md"
    assert body_file_name_for_stem("設計書") == "設計書.md"


def test_compute_paths_avoids_reserved_names_in_title_mode():
    """差分同期のパス計算でも予約名回避が効く."""
    inventory = Inventory(
        pages={
            "1": PageInventoryEntry("1", 1, "index", None, "DEV"),
            "2": PageInventoryEntry("2", 1, "log", "1", "DEV"),
        }
    )
    paths = compute_paths_for_inventory(inventory, page_filename_mode="title")
    assert paths["1"][1] == "index-page.md"
    assert paths["2"][1] == "log-page.md"
    # index モードは従来どおり固定名 (OKF コンセプトにはならない旨は docs/okf-mapping.md)
    paths_index = compute_paths_for_inventory(inventory, page_filename_mode="index")
    assert paths_index["1"][1] == "index.md"


def test_write_bundle_index_declares_okf_version_and_links(tmp_path):
    """束ルート index.md は okf_version を宣言し、リンクはパーセントエンコードされる."""
    path = write_bundle_index(str(tmp_path), [("テスト ページ", "【DOC】 テスト ページ/テスト ページ.md")])
    content = open(path, encoding="utf-8").read()
    frontmatter = yaml.safe_load(content.split("---")[1])
    assert frontmatter["okf_version"] == "0.3"
    link = content.split("](")[1].split(")")[0]
    assert " " not in link
    assert unquote(link) == "【DOC】 テスト ページ/テスト ページ.md"


def test_write_bundle_index_preserves_existing_frontmatter(tmp_path):
    """再生成時は既存フロントマターを保持し、okf_version だけ更新する."""
    index = tmp_path / "index.md"
    index.write_text(
        '---\nokf_version: "0.2"\ntitle: "自前の束"\nlicense: "CC-BY-4.0"\n---\n\n# 旧目次\n',
        encoding="utf-8",
    )
    write_bundle_index(str(tmp_path), [("ページ", "【DOC】 ページ/ページ.md")])
    content = index.read_text(encoding="utf-8")
    frontmatter = yaml.safe_load(content.split("---")[1])
    assert frontmatter["okf_version"] == "0.3"
    assert frontmatter["title"] == "自前の束"
    assert frontmatter["license"] == "CC-BY-4.0"
    assert "旧目次" not in content


def test_export_tree_fs_writes_bundle_index(tmp_path):
    """フル出力では出力ルートに束ルート index.md が生成される."""
    client = MagicMock()
    client.get_page.return_value = {
        "id": "100",
        "title": "テストページ",
        "body": {"storage": {"value": "<p>本文</p>"}},
        "space": {"key": "DOC"},
        "version": {"number": 1},
        "history": {"lastUpdated": {"when": "2026-01-01T00:00:00+09:00"}},
    }
    client.get_attachments.return_value = []
    root = PageNode("100", "テストページ", 1, "【DOC】 テストページ", "テストページ.md")

    export_tree_fs(
        client=client,
        converter=MagicMock(convert=lambda *a, **kw: "本文"),
        output_dir=str(tmp_path),
        root_nodes=[root],
        base_url="https://confluence.example.com",
    )

    index = tmp_path / "index.md"
    assert index.exists()
    content = index.read_text(encoding="utf-8")
    assert 'okf_version: "0.3"' in content
    assert unquote(content.split("](")[1].split(")")[0]) == "【DOC】 テストページ/テストページ.md"
    body = (tmp_path / "【DOC】 テストページ" / "テストページ.md").read_text(encoding="utf-8")
    assert 'type: "Confluence Page"' in body


def test_execute_sync_removes_stale_reserved_body_and_writes_index(tmp_path):
    """予約名回避で本文名が変わった未変更ページは再取得され、旧 index.md 残骸が消える."""
    page_dir = tmp_path / "【DEV】 index"
    page_dir.mkdir(parents=True)
    (page_dir / "index.md").write_text(
        '---\nconfluence_url: "https://confluence.example.com/pages/viewpage.action?pageId=1"\n'
        'confluence_page_id: "1"\ntitle: "index"\n---\n\n旧形式の本文',
        encoding="utf-8",
    )

    manifest = Manifest(
        base_url="https://confluence.example.com",
        roots=ManifestRoots(root_page_ids=["1"]),
        pages={
            "1": PageManifestEntry(
                version=1,
                title="index",
                parent_id=None,
                rel_path="【DEV】 index",
                body_file="index.md",
                state="done",
            )
        },
    )
    inventory = Inventory(pages={"1": PageInventoryEntry("1", 1, "index", None, "DEV")})
    plan = compute_diff(manifest, inventory)

    client = MagicMock()
    client.get_page.return_value = {
        "version": {"number": 1},
        "body": {"storage": {"value": "<p>本文</p>"}},
        "space": {"key": "DEV"},
        "history": {"lastUpdated": {"when": "2026-01-01T00:00:00+09:00"}},
    }
    client.get_attachments.return_value = []

    execute_sync(
        client=client,
        converter=MagicMock(convert=lambda *a, **kw: "本文"),
        output_dir=str(tmp_path),
        manifest=manifest,
        inventory=inventory,
        plan=plan,
        base_url="https://confluence.example.com",
    )

    assert not (page_dir / "index.md").exists()
    new_body = page_dir / "index-page.md"
    assert new_body.exists()
    assert 'type: "Confluence Page"' in new_body.read_text(encoding="utf-8")
    # 束ルート index.md はページ本文とは別に生成される
    bundle_index = tmp_path / "index.md"
    assert bundle_index.exists()
    assert 'okf_version: "0.3"' in bundle_index.read_text(encoding="utf-8")
    assert os.path.exists(tmp_path / ".c2m_manifest.json")


def test_write_bundle_index_updates_quoted_okf_version_key(tmp_path):
    """引用符付き okf_version キーでも重複させずに更新する."""
    index = tmp_path / "index.md"
    index.write_text('---\n"okf_version": "0.2"\ntitle: "自前の束"\n---\n\n# 旧目次\n', encoding="utf-8")
    write_bundle_index(str(tmp_path), [])
    content = index.read_text(encoding="utf-8")
    assert content.count("okf_version") == 1
    frontmatter = yaml.safe_load(content.split("---")[1])
    assert frontmatter["okf_version"] == "0.3"
    assert frontmatter["title"] == "自前の束"


def _old_reserved_body(page_id):
    return (
        f'---\nconfluence_url: "https://confluence.example.com/pages/viewpage.action?pageId={page_id}"\n'
        f'confluence_page_id: "{page_id}"\n---\n\n旧形式の本文'
    )


def test_execute_sync_change_removes_stale_reserved_body(tmp_path):
    """ページ更新 (CHANGE) でも旧予約名の本文残骸が削除される."""
    page_dir = tmp_path / "【DEV】 log"
    page_dir.mkdir(parents=True)
    (page_dir / "log.md").write_text(_old_reserved_body("1"), encoding="utf-8")
    manifest = Manifest(
        base_url="https://confluence.example.com",
        roots=ManifestRoots(root_page_ids=["1"]),
        pages={"1": PageManifestEntry(1, "log", None, "【DEV】 log", "log.md", state="done")},
    )
    inventory = Inventory(pages={"1": PageInventoryEntry("1", 2, "log", None, "DEV")})
    client = MagicMock()
    client.get_page.return_value = {
        "version": {"number": 2},
        "body": {"storage": {"value": "<p>本文</p>"}},
        "space": {"key": "DEV"},
    }
    client.get_attachments.return_value = []
    execute_sync(
        client=client,
        converter=MagicMock(convert=lambda *a, **kw: "本文"),
        output_dir=str(tmp_path),
        manifest=manifest,
        inventory=inventory,
        plan=compute_diff(manifest, inventory),
        base_url="https://confluence.example.com",
    )
    assert not (page_dir / "log.md").exists()
    assert (page_dir / "log-page.md").exists()


def test_execute_sync_keeps_bundle_index_when_discovery_incomplete(tmp_path):
    """探索失敗時は既存の束ルート index.md を上書きしない."""
    index = tmp_path / "index.md"
    index.write_text('---\nokf_version: "0.3"\n---\n\n# Confluence ページ\n\n* [既存](x.md)\n', encoding="utf-8")
    manifest = Manifest(base_url="https://confluence.example.com", roots=ManifestRoots(root_page_ids=["1"]))
    inventory = Inventory(pages={}, discovery_incomplete=True)
    execute_sync(
        client=MagicMock(),
        converter=MagicMock(),
        output_dir=str(tmp_path),
        manifest=manifest,
        inventory=inventory,
        plan=compute_diff(manifest, inventory),
        base_url="https://confluence.example.com",
    )
    assert "既存" in index.read_text(encoding="utf-8")


def test_export_tree_fs_removes_stale_reserved_body_on_overwrite(tmp_path):
    """既存出力先へのフル出力でも旧予約名の本文残骸が削除される."""
    page_dir = tmp_path / "【DOC】 index"
    page_dir.mkdir(parents=True)
    (page_dir / "index.md").write_text(_old_reserved_body("100"), encoding="utf-8")
    client = MagicMock()
    client.get_page.return_value = {
        "id": "100",
        "title": "index",
        "body": {"storage": {"value": "<p>本文</p>"}},
        "space": {"key": "DOC"},
        "version": {"number": 1},
    }
    client.get_attachments.return_value = []
    root = PageNode("100", "index", 1, "【DOC】 index", "index-page.md")
    export_tree_fs(
        client=client,
        converter=MagicMock(convert=lambda *a, **kw: "本文"),
        output_dir=str(tmp_path),
        root_nodes=[root],
        base_url="https://confluence.example.com",
    )
    assert not (page_dir / "index.md").exists()
    assert (page_dir / "index-page.md").exists()
