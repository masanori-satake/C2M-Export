"""Frontmatter 生成機能のテスト."""

from c2m_export.fs_export.frontmatter import generate_frontmatter


def test_generate_frontmatter_default():
    fm = generate_frontmatter(
        page_id="12345",
        space_key="TEST",
        base_url="https://confluence.example.com/",
        title="テスト ページ",
        version=3,
        last_modified="2026-01-01T00:00:00+09:00",
        exported_at="2026-02-01T00:00:00+09:00",
    )

    assert fm.startswith("---\n")
    assert 'confluence_url: "https://confluence.example.com/pages/viewpage.action?pageId=12345"' in fm
    assert 'confluence_page_id: "12345"' in fm
    assert 'confluence_space_key: "TEST"' in fm
    assert 'title: "テスト ページ"' in fm
    assert 'version: "3"' in fm
    assert 'last_modified: "2026-01-01T00:00:00+09:00"' in fm
    assert 'exported_at: "2026-02-01T00:00:00+09:00"' in fm
    assert fm.endswith("---\n\n")


def test_generate_frontmatter_selected_fields():
    fm = generate_frontmatter(
        page_id="12345",
        space_key="TEST",
        base_url="https://confluence.example.com",
        title="テスト ページ",
        fields=["title", "confluence_page_id"],
    )

    # confluence_url は強制的に挿入される
    assert 'confluence_url: "' in fm
    assert 'title: "テスト ページ"' in fm
    assert 'confluence_page_id: "12345"' in fm
    assert "confluence_space_key" not in fm


def _parse_frontmatter(fm):
    """生成されたフロントマターを YAML として読み戻す."""
    import yaml

    assert fm.startswith("---\n")
    return yaml.safe_load(fm.split("---\n")[1])


def test_generate_frontmatter_okf_fields():
    """OKF v0.3 項目と従来キーが併記され、根拠の無い項目は出力されない."""
    fm = generate_frontmatter(
        page_id="12345",
        space_key="TEST",
        base_url="https://confluence.example.com/",
        title="テスト ページ",
        version=3,
        last_modified="2026-01-01T00:00:00+09:00",
        exported_at="2026-02-01T00:00:00+09:00",
    )
    data = _parse_frontmatter(fm)
    assert data["type"] == "Confluence Page"
    assert data["title"] == "テスト ページ"
    assert data["resource"] == "https://confluence.example.com/pages/viewpage.action?pageId=12345"
    assert data["sources"] == [
        {
            "id": "confluence-page-12345",
            "resource": "https://confluence.example.com/pages/viewpage.action?pageId=12345",
            "title": "テスト ページ",
            "last_modified": "2026-01-01T00:00:00+09:00",
        }
    ]
    assert data["generated"] == {"by": "process:c2m-export", "at": "2026-02-01T00:00:00+09:00"}
    assert data["x-c2m-page-id"] == "12345"
    assert data["x-c2m-space-key"] == "TEST"
    assert data["x-c2m-version"] == 3
    # 従来キーは互換のため残る
    assert data["confluence_page_id"] == "12345"
    assert data["version"] == "3"
    # 根拠を取得していない項目は捏造しない
    for key in ("description", "tags", "verified", "status", "stale_after", "superseded_by"):
        assert key not in data


def test_generate_frontmatter_selected_fields_forces_okf_type():
    """fields 指定時も type / resource / confluence_url は常に出力される."""
    fm = generate_frontmatter(
        page_id="12345",
        space_key="TEST",
        base_url="https://confluence.example.com",
        title="テスト ページ",
        fields=["title", "confluence_page_id"],
    )
    data = _parse_frontmatter(fm)
    assert data["type"] == "Confluence Page"
    assert data["resource"].endswith("pageId=12345")
    assert data["confluence_url"].endswith("pageId=12345")
    assert data["title"] == "テスト ページ"
    # 指定していない OKF 項目は出力されない (従来設定の意味を変えない)
    assert "sources" not in data
    assert "generated" not in data


def test_generate_frontmatter_omits_non_rfc3339_datetimes_from_okf_fields():
    """オフセットの無い日時や解釈できない日時は OKF 日時キーへ入れない."""
    fm = generate_frontmatter(
        page_id="1",
        space_key="TEST",
        base_url="https://confluence.example.com",
        title="ページ",
        last_modified="2026-01-01 00:00:00",
        exported_at="not-a-date",
    )
    data = _parse_frontmatter(fm)
    assert "last_modified" not in data["sources"][0]
    assert data["generated"] == {"by": "process:c2m-export"}
    # 従来キーは生の値を残す
    assert data["last_modified"] == "2026-01-01 00:00:00"
    assert data["exported_at"] == "not-a-date"


def test_generate_frontmatter_escapes_title_newlines_and_quotes():
    """改行や引用符を含むタイトルでも YAML として読み戻せる."""
    title = '引用符"と\\と\n改行'
    fm = generate_frontmatter(
        page_id="1",
        space_key="TEST",
        base_url="https://confluence.example.com",
        title=title,
    )
    data = _parse_frontmatter(fm)
    assert data["title"] == title
