"""CLI entry point for md2wiki."""

from __future__ import annotations

import os
from pathlib import Path

import click

from .confluence import ConfluenceUploader, PageRegistry


def _load_env() -> dict:
    """Load config from .env file or environment variables."""
    env_file = Path(".env")
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if key and value and key not in os.environ:
                os.environ[key] = value

    required = ["CONFLUENCE_URL", "CONFLUENCE_API_TOKEN", "SPACE_KEY"]
    missing = [k for k in required if not os.environ.get(k)]
    if missing:
        raise click.ClickException(f"Missing required config: {', '.join(missing)}\nCopy .env.example to .env and fill in values.")

    return {
        "url": os.environ["CONFLUENCE_URL"],
        "api_token": os.environ["CONFLUENCE_API_TOKEN"],
        "space_key": os.environ["SPACE_KEY"],
        "parent_page_id": os.environ.get("PARENT_PAGE_ID") or None,
    }


def _make_client(cfg: dict) -> ConfluenceUploader:
    registry = PageRegistry()
    return ConfluenceUploader(
        url=cfg["url"],
        api_token=cfg["api_token"],
        space_key=cfg["space_key"],
        parent_page_id=cfg["parent_page_id"],
        registry=registry,
    )


@click.group()
def main() -> None:
    """md2wiki — upload markdown files to Confluence wiki."""
    pass


@main.command()
@click.argument("path", type=click.Path(exists=True))
@click.option("--title", "-t", default=None, help="Page title (defaults to filename)")
@click.option("--parent", "-p", default=None, help="Parent page title or ID (overrides .env PARENT_PAGE_ID)")
def upload(path: str, title: str | None, parent: str | None) -> None:
    """Upload a single markdown file or directory to wiki."""
    cfg = _load_env()
    if parent is not None:
        cfg["parent_page_id"] = parent
    client = _make_client(cfg)
    p = Path(path)
    if p.is_dir():
        click.echo(f"Uploading all .md files from: {p}")
        results = client.upload_dir(p)
        click.echo(f"Done — {len(results)} pages uploaded/updated.")
    else:
        click.echo(f"Uploading: {p}")
        result = client.upload(p, title=title)
        click.echo(f"Done — page: {result.get('_links', {}).get('webui', 'N/A')}")


@main.command("dry-run")
@click.argument("path", type=click.Path(exists=True))
def dry_run(path: str) -> None:
    """Show what would be uploaded without making API calls."""
    from .confluence import md_to_confluence_storage

    p = Path(path)
    if p.is_dir():
        for md_file in sorted(p.rglob("*.md")):
            click.echo(f"  {md_file}")
    else:
        click.echo(f"  {p}")
        storage = md_to_confluence_storage(p)
        click.echo(f"  -> storage length: {len(storage)} chars")


if __name__ == "__main__":
    main()
