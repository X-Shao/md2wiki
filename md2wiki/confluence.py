"""Confluence wiki uploader."""

from __future__ import annotations

import html as html_mod
import json
import re
from pathlib import Path

import markdown
import requests

# Confluence 代码宏支持的语言列表
CONFLUENCE_LANGS = {
    "actionscript", "applescript", "bash", "c#", "c++", "css", "coldfusion",
    "delphi", "diff", "erlang", "groovy", "html", "xml", "java", "javafx",
    "javascript", "js", "php", "perl", "text", "powershell", "python", "py",
    "ruby", "sql", "sass", "scala", "visualbasic", "vb", "yaml", "yml",
}

# 常见语言别名映射到 Confluence 支持的值
LANG_MAP = {
    "json": "text",
    "toml": "text",
    "ini": "text",
    "cfg": "text",
    "conf": "text",
    "env": "text",
    "hcl": "text",
    "tf": "text",
    "dockerfile": "text",
    "makefile": "text",
    "sh": "bash",
    "zsh": "bash",
    "py": "python",
    "rb": "ruby",
    "yaml": "yml",
    "js": "javascript",
    "ts": "javascript",
    "tsx": "javascript",
    "jsx": "javascript",
    "htm": "html",
    "xml": "html",
    "cs": "c#",
    "cpp": "c++",
    "cxx": "c++",
    "cc": "c++",
    "vb": "visualbasic",
}


def _normalize_lang(lang: str) -> str:
    """Map a language identifier to one supported by the wiki's code macro."""
    lower = lang.lower()
    if lower in CONFLUENCE_LANGS:
        return lower
    return LANG_MAP.get(lower, "text")


MD_EXTENSIONS = ["tables", "fenced_code", "codehilite", "toc", "md_in_html"]


def md_to_confluence_storage(md_path: str | Path) -> str:
    """Convert a markdown file to Confluence storage format."""
    text = Path(md_path).read_text(encoding="utf-8")
    html = markdown.markdown(text, extensions=MD_EXTENSIONS)
    # Confluence storage format wraps content in <ac:structured-macro> for code blocks
    html = _convert_code_blocks(html)
    return html


def _convert_code_blocks(html: str) -> str:
    """Convert standard <pre><code> blocks to Confluence <ac:structured-macro>."""
    pattern = re.compile(
        r'<pre(?:\s+class="codehilite")?>\s*<code[^>]*>(.*?)</code>\s*</pre>',
        re.DOTALL,
    )

    def _replace(m: re.Match) -> str:
        code = html_mod.unescape(m.group(1))
        lang = ""
        lang_match = re.search(r'class="[^"]*language-(\w+)', m.group(0))
        if lang_match:
            lang = _normalize_lang(lang_match.group(1))
        params = f'<ac:parameter ac:name="language">{lang}</ac:parameter>' if lang else ""
        return (
            f'<ac:structured-macro ac:name="code">{params}'
            f'<ac:plain-text-body><![CDATA[{code}]]></ac:plain-text-body>'
            f'</ac:structured-macro>'
        )

    return pattern.sub(_replace, html)


class PageRegistry:
    """Persist a mapping of md file paths to Confluence page IDs."""

    def __init__(self, registry_path: str | Path | None = None):
        self._path = Path(registry_path or Path(__file__).parent / ".page_registry.json")
        self._data: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                self._data = json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._data = {}

    def _save(self) -> None:
        self._path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")

    def get(self, md_path: str | Path) -> dict | None:
        """Return the stored page info for an md file, or None."""
        key = str(Path(md_path).resolve())
        return self._data.get(key)

    def set(self, md_path: str | Path, page_id: str, title: str) -> None:
        """Store the page info for an md file and persist."""
        key = str(Path(md_path).resolve())
        self._data[key] = {"page_id": page_id, "title": title}
        self._save()

    def remove(self, md_path: str | Path) -> None:
        """Remove a page entry."""
        key = str(Path(md_path).resolve())
        self._data.pop(key, None)
        self._save()


class ConfluenceUploader:
    """Upload pages to Confluence via REST API."""

    def __init__(
        self,
        url: str,
        api_token: str,
        space_key: str,
        parent_page_id: str | None = None,
        registry: PageRegistry | None = None,
    ):
        self.base_url = url.rstrip("/")
        self.space_key = space_key
        self.parent_page_id = parent_page_id
        self.registry = registry or PageRegistry()
        self.session = requests.Session()
        self.session.headers.update({
            "Accept": "application/json",
            "Authorization": f"Bearer {api_token}",
        })

    # -- public API -----------------------------------------------------------

    def upload(self, md_path: str | Path, title: str | None = None) -> dict:
        """Upload a single markdown file. Returns the created/updated page."""
        md_path = Path(md_path)
        if title is None:
            title = md_path.stem.replace("-", " ").replace("_", " ").title()

        body = md_to_confluence_storage(md_path)

        # resolve parent title to ID if needed
        self._resolve_parent()

        # First check registry: if this md file was uploaded before, update by page_id
        stored = self.registry.get(md_path)
        if stored:
            page_id = stored["page_id"]
            existing = self._get_page_by_id(page_id)
            if existing:
                # If title changed, update with new title too
                old_title = existing.get("title", title)
                if old_title != title:
                    print(f"    title changed: '{old_title}' -> '{title}'")
                return self._update_page(page_id, existing["version"]["number"] + 1, title, body)

        # Fallback: check if a page with this title already exists (first-time upload with existing title)
        existing = self._find_page(title)
        if existing:
            self.registry.set(md_path, existing["id"], title)
            return self._update_page(existing["id"], existing["version"]["number"] + 1, title, body)
        else:
            result = self._create_page(title, body)
            self.registry.set(md_path, result["id"], title)
            return result

    def _resolve_parent(self) -> None:
        """If parent_page_id is a title (not numeric), look up its ID."""
        pid = self.parent_page_id
        if pid and not pid.isdigit():
            page = self._find_page(pid)
            if page:
                self.parent_page_id = page["id"]
            else:
                from click import ClickException
                raise ClickException(f"Parent page '{pid}' not found in space '{self.space_key}'")

    def upload_dir(self, dir_path: str | Path) -> list[dict]:
        """Recursively upload all .md files under a directory."""
        dir_path = Path(dir_path)
        results = []
        for md_file in sorted(dir_path.rglob("*.md")):
            # Use relative path as title hierarchy
            rel = md_file.relative_to(dir_path)
            parts = list(rel.parts)
            parts[-1] = Path(parts[-1]).stem
            title = " / ".join(p.replace("-", " ").replace("_", " ").title() for p in parts)
            print(f"  uploading: {md_file}  ->  {title}")
            result = self.upload(md_file, title=title)
            results.append(result)
        return results

    # -- internal helpers -----------------------------------------------------

    def _get_page_by_id(self, page_id: str) -> dict | None:
        """Fetch a page by its ID, including version info."""
        resp = self.session.get(
            f"{self.base_url}/rest/api/content/{page_id}",
            params={"expand": "version"},
        )
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    def _find_page(self, title: str) -> dict | None:
        """Find an existing page by title in the configured space."""
        resp = self.session.get(
            f"{self.base_url}/rest/api/content",
            params={
                "title": title,
                "spaceKey": self.space_key,
                "expand": "version",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("results", [])
        return results[0] if results else None

    def _create_page(self, title: str, body: str) -> dict:
        """Create a new Confluence page."""
        payload: dict = {
            "type": "page",
            "title": title,
            "space": {"key": self.space_key},
            "body": {
                "storage": {"value": body, "representation": "storage"}
            },
        }
        if self.parent_page_id:
            payload["ancestors"] = [{"id": self.parent_page_id}]

        resp = self.session.post(
            f"{self.base_url}/rest/api/content",
            json=payload,
        )
        resp.raise_for_status()
        print(f"    created: {title}")
        return resp.json()

    def _update_page(self, page_id: str, version: int, title: str, body: str) -> dict:
        """Update an existing Confluence page."""
        payload = {
            "id": page_id,
            "title": title,
            "type": "page",
            "version": {"number": version, "minorEdit": True},
            "body": {
                "storage": {"value": body, "representation": "storage"}
            },
        }
        resp = self.session.put(
            f"{self.base_url}/rest/api/content/{page_id}",
            json=payload,
        )
        resp.raise_for_status()
        print(f"    updated: {title}")
        return resp.json()
