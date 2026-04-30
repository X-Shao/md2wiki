# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**md2wiki** — A CLI tool that converts Markdown documents to Confluence storage format and uploads them via the Confluence REST API.

## Commands

```bash
pip install -e .          # Install in dev mode
md2wiki upload file.md    # Upload a single markdown file
md2wiki upload docs/      # Upload all .md files in a directory
md2wiki dry-run docs/     # Preview what would be uploaded (no API calls)
md2wiki upload file.md --title "Custom Title"  # Custom page title
```

Configuration: copy `.env.example` to `.env` and fill in `CONFLUENCE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN`, `SPACE_KEY`, and optionally `PARENT_PAGE_ID`.

## Workflow: AI 写文档并上传到 Wiki

当用户要求你写一篇文档时，按以下流程操作：

1. **写文档** — 将生成的 Markdown 文件保存到 `output/` 目录，如 `output/my-topic.md`
2. **展示内容** — 把文档内容展示给用户，询问是否需要上传到 Wiki
3. **等待确认** — 用户回复 "OK" 或 "是" 后再继续
4. **上传** — 根据用户指令执行上传

上传行为分两种情况：

### 情况一：用户说"上传此文件"（默认父页面）

执行：

```bash
md2wiki upload output/file.md --title "页面标题"
```

- 如果 Wiki 中不存在同名页面 → 创建新页面（挂靠在默认父页面 `9666569` 下）
- 如果已存在同名页面 → 更新该页面内容，不会重复创建

### 情况二：用户说"上传此文件到XX"（指定父页面）

先通过 `--parent` 参数指定父页面标题或 ID：

```bash
md2wiki upload output/file.md --title "页面标题" --parent "XX"
```

- 如果 `--parent` 是页面标题 → 自动查找该页面的 ID
- 如果 `--parent` 是页面 ID → 直接使用
- 找不到父页面时报错提示

上传行为同上：不存在则创建（挂在指定父页面下），存在则更新。

## Architecture

```
md2wiki/
  __init__.py       # Package marker (empty)
  cli.py            # Click-based CLI: upload, dry-run commands
  confluence.py     # Core logic: markdown conversion + Confluence API uploader
```

- [cli.py](md2wiki/cli.py) — Click CLI with `upload` and `dry-run` subcommands. Loads config from `.env` file (custom parser, no `python-dotenv`). Auto-detects single file vs directory upload.
- [confluence.py](md2wiki/confluence.py) — Two main pieces:
  - `md_to_confluence_storage()` — Converts Markdown to Confluence storage format using the `markdown` library. Also converts `<pre><code>` blocks to `<ac:structured-macro ac:name="code">` for proper Confluence code blocks.
  - `ConfluenceUploader` — Uses `requests.Session` with basic auth (email + API token). Uploads via Confluence REST API v1 (`/rest/api/content`). Auto-detects existing pages by title and updates instead of creating duplicates.

## Key details

- Markdown extensions used: `tables`, `fenced_code`, `codehilite`, `toc`, `md_in_html`
- Directory upload maps relative paths to page title hierarchy: `a/b/c.md` → `A / B / C`
- Page title defaults to filename stem (with `-` and `_` replaced by spaces)
- Upload is idempotent — existing pages are updated, not duplicated
