# OKF v0.3 対応表（ファイルシステムモード）

ファイルシステムモード（`python -m c2m_export.fsexport`）の出力は、
[Open Knowledge Format (OKF) v0.3](https://raw.githubusercontent.com/open-knowledge-format/open-knowledge-format/main/SPEC.md)
のバンドルとして読める形式で出力します。出力先ディレクトリが束ルート（bundle root）、
Confluence ページ 1 件が 1 コンセプト（concept）に対応します。

## 対象範囲と前提

- **対象**: ファイルシステムモード（フル出力・差分同期 `--sync`・レジューム `--resume`）。
- **推奨設定**: `page_filename_mode: "title"`（既定）。理由は下記「予約ファイル名」を参照してください。
- **対象外**: 結合モード（`cli`）は複数ページを 1 ファイルへ統合し、ページ単位の
  フロントマターを持たないため OKF コンセプトにはなりません。1 ファイル = 1 コンセプトという
  OKF の単位と合わないため、結合モードは OKF 対応の対象外です。OKF として使いたい場合は
  ファイルシステムモードで出力してください。
- 権限エクスポート・アセスメント等のレポート出力も対象外です。

## コンセプト（ページ本文）のフロントマター対応表

各ページ本文ファイルの先頭フロントマターは次の項目を持ちます。
OKF 必須項目は `type` のみで、それ以外は任意項目です。

| OKF 項目 | 値 | 元情報 |
|---|---|---|
| `type`（必須） | `"Confluence Page"`（固定） | ― |
| `title` | ページタイトル | Confluence ページタイトル |
| `resource` | 元ページ URL（`.../pages/viewpage.action?pageId=<id>`） | ベース URL + ページ ID |
| `sources` | 1 件のリスト。`id: "confluence-page-<id>"`、`resource`（元ページ URL）、`title`、`last_modified`（取得でき、RFC 3339 として解釈できる場合のみ） | 元ページ自身が由来であることを表す |
| `generated` | `by: "process:c2m-export"`、`at`（エクスポート日時。RFC 3339 として解釈できる場合のみ） | このツールが生成したことと、その日時 |
| `description` | 出力しない | 要約に使える情報（ページ概要等）を取得していないため、捏造しない |
| `tags` | 出力しない | Confluence ラベルは現在取得していない。将来ラベル取得を追加した際に `tags` へ対応させる想定 |
| `verified` | 出力しない | 内容確認（検証）の記録が無いため。未検証として読まれる |
| `status` | 出力しない | 省略時は `stable` として読まれる。廃止・下書きの判定情報は取得していない |
| `stale_after` | 出力しない | 再確認期限の根拠が無いため、捏造しない |
| `superseded_by` | 出力しない | 置き換え先の情報が無いため |

### 拡張キーと従来キー

OKF 仕様に無い情報は `x-c2m-*` 拡張キー（仕様 §4.1）で保持し、
従来のキーも互換のため併記します。未知キーは OKF 消費者側で拒否されません。

| キー | 値 |
|---|---|
| `x-c2m-page-id` | Confluence ページ ID（文字列） |
| `x-c2m-space-key` | Space キー |
| `x-c2m-version` | ページバージョン番号（整数。取得できた場合のみ） |
| `confluence_url` / `confluence_page_id` / `confluence_space_key` | 従来キー（互換のため維持。`confluence_url` は `resource` と同じ URL） |
| `version` / `last_modified` / `exported_at` | 従来キー（文字列のまま維持。`last_modified` / `exported_at` は生の値） |

日時について: OKF の日時キー（`generated.at`、`sources[].last_modified`）は
RFC 3339 の date-time（オフセット付き）か full-date のみ有効なため、
オフセットの無い日時や解釈できない文字列はそのキーへ入れず省略します。
従来キー側には生の値を残します。

## 束ルート index.md

出力先ルートに `index.md` を生成し、フロントマターで `okf_version: "0.3"` を宣言します。
本文には起点（ルート）ページへのリンク一覧を載せます（リンク先はパーセントエンコード済み）。

- ルートページ本文は常に出力ルート直下のサブディレクトリ（`【<spaceKey>】 <タイトル>/`）内に
  置かれるため、`page_filename_mode` が `title` / `index` のどちらでも束ルート `index.md` と
  本文ファイルは衝突しません。
- 差分同期・レジュームでも毎回再生成します。既存 `index.md` のフロントマターは保持し
  （仕様 §8.1）、`okf_version` だけ現在の形式に合わせて更新します。本文（目次）は再生成されます。
  出力ルートの `index.md` は本ツールが管理するファイルとして扱ってください。
- マニフェスト（既定 `.c2m_manifest.json`）やサマリ（`fsexport_summary_*.txt`）とは名前が
  異なるため衝突しません。`manifest_name` に `index.md` / `log.md` を指定した場合は
  設定検証でエラーになります（束ルート `index.md` の上書き防止）。

## 予約ファイル名（index.md / log.md）

OKF では `index.md` と `log.md` は全階層で予約名であり、コンセプトとして扱われません（仕様 §3.1）。

- `page_filename_mode: "title"`（既定）: タイトルが `index` / `log`（大文字小文字を問わない）の
  ページは、本文ファイル名を `index-page.md` / `log-page.md` として回避します。
  ディレクトリ名は予約対象ではないため、タイトルどおりです。
- `page_filename_mode: "index"`: 全ページの本文が `index.md` になる従来形式を維持しますが、
  予約名のため OKF 消費者からはコンセプトとして認識されません。既存の配置を壊さないための
  割り切りであり、OKF として使う場合は `title` モードで出力し直してください。
- 添付ファイル名が `index.md` / `log.md` の場合はそのまま保存します（添付はコンセプトではなく、
  予約名として目次・履歴の扱いになる点に注意してください）。

## frontmatter_fields 設定との関係

設定 `frontmatter_fields` で出力項目を選択できます。選択できる名前は上表の全キーです。

- `type`（OKF 必須）と、従来から必須だった `confluence_url`、および同じ URL を指す
  `resource` は、指定にかかわらず常に出力します。
- それ以外の項目は指定したものだけを出力します。従来の設定（`confluence_*` 等のみ）のままでは
  `sources` / `generated` / `x-c2m-*` は出力されませんが、`type` があるため OKF コンセプトとしては
  有効です。OKF 項目も含めたい場合は `sources`、`generated` 等をフィールド名に追加してください。
- 設定自体が無い場合（既定）は全項目を出力します。

## 旧形式からの移行案内

- 差分同期（`--sync`）は、Confluence 側でバージョンが変わっていないページの本文を再利用するため、
  旧形式（`type` の無いフロントマター）のファイルが残ることがあります。束全体を OKF 形式に
  揃えたい場合は、`--full` で全件再出力するか、新しい出力先へフル出力してください。
- タイトルが `index` / `log` のページは、差分同期でも本文ファイル名が回避名へ変わり、
  そのページは再取得されて旧名の本文ファイルは削除されます（残骸の `index.md` が目次として
  誤読されるのを防ぐため）。
- 束ルート `index.md` は、差分同期の次回実行時から生成されます。

[READMEへ戻る](../README.md)
