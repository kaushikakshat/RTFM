"""
rtfm/cli.py
Click-based CLI entry point for RTFM-CLI.

Commands
--------
rtfm config show / set / reset
rtfm init [--pdf PATH] [--force] [--debug]
rtfm search [QUERY] [-c CATEGORY] [-t TECHNIQUE] [-g TAG] [-e] [-n LIMIT]
rtfm show ID
rtfm list categories
rtfm list techniques [-c CATEGORY]
rtfm bookmark add|remove|list
rtfm history [--clear] [-n LIMIT]
"""

import sys

import click
from rich.console import Console

from . import config, db
from . import search as search_mod
from .tui import (
    console,
    display_bookmarks,
    display_categories,
    display_command,
    display_config,
    display_history,
    display_results,
    display_techniques,
    error,
    info,
    print_banner,
    success,
    warn,
)

CONTEXT = dict(help_option_names=["-h", "--help"])


# ── Root ──────────────────────────────────────────────────────────────────────

@click.group(context_settings=CONTEXT, invoke_without_command=True)
@click.version_option("1.0.0", prog_name="rtfm")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """RTFM-CLI — Red Team Field Manual v2 Command Retrieval Tool."""
    if ctx.invoked_subcommand is None:
        print_banner()
        console.print(ctx.get_help())


# ── Config ────────────────────────────────────────────────────────────────────

@cli.group(name="config")
def config_group() -> None:
    """Manage configuration settings (~/.rtfm/config.json)."""


@config_group.command("show")
def config_show() -> None:
    """Display the current configuration."""
    display_config(config.load())


@config_group.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str) -> None:
    """Set a configuration value.

    \b
    Common keys:
      pdf_path              Path to the RTFM v2 PDF file
      fuzzy_threshold       Min score for fuzzy results (0-100, default 60)
      history_limit         Max history entries to keep (default 50)
      default_results_limit Default number of search results (default 20)

    Example:
      rtfm config set pdf_path /opt/rtfm/rtfm_v2.pdf
    """
    allowed = set(config.DEFAULTS.keys())
    if key not in allowed:
        error(f"Unknown config key: [bold]{key}[/bold]")
        info(f"Valid keys: {', '.join(sorted(allowed))}")
        sys.exit(1)
    config.set_value(key, value)
    success(f"Set [bold]{key}[/bold] → [cyan]{value}[/cyan]")


@config_group.command("reset")
def config_reset() -> None:
    """Reset all configuration values to defaults."""
    config.save(config.DEFAULTS.copy())
    success("Configuration reset to defaults.")


# ── Init ──────────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--pdf", "-p", default=None,
              help="Path to RTFM v2 PDF (overrides config pdf_path for this run).")
@click.option("--force", "-f", is_flag=True,
              help="Re-parse the PDF even if the database already contains data.")
@click.option("--debug", "-d", is_flag=True,
              help="Print parser decisions for each line (useful for tuning).")
def init(pdf: str | None, force: bool, debug: bool) -> None:
    """Parse the RTFM v2 PDF and build the local command database.

    \b
    Quick start:
      rtfm config set pdf_path /path/to/rtfm_v2.pdf
      rtfm init
    """
    from .parser import RTFMParser

    pdf_path = pdf or config.get("pdf_path")
    if not pdf_path:
        error("No PDF path configured.")
        info("Run: [bold]rtfm config set pdf_path /path/to/rtfm_v2.pdf[/bold]")
        sys.exit(1)

    if db.is_initialized() and not force:
        warn("Database already contains data.")
        info("Use [bold]--force[/bold] to re-parse and overwrite existing entries.")
        sys.exit(0)

    db.init_db()
    if force:
        db.clear_commands()

    try:
        parser = RTFMParser(debug=debug)
        entries = parser.parse(pdf_path)
    except FileNotFoundError as exc:
        error(str(exc))
        sys.exit(1)
    except ImportError as exc:
        error(str(exc))
        sys.exit(1)

    if not entries:
        warn("No commands could be extracted from the PDF.")
        warn(
            "The PDF structure may differ from expectations. "
            "Re-run with [bold]--debug[/bold] to inspect line classifications."
        )
        sys.exit(1)

    db.insert_commands(entries)
    success(
        f"Indexed [bold]{len(entries)}[/bold] commands "
        f"from [cyan]{pdf_path}[/cyan]"
    )
    info("Try: [bold]rtfm search <query>[/bold]  or  [bold]rtfm list categories[/bold]")


# ── Search ────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("query", required=False, default="")
@click.option("--category",  "-c", default="",
              help="Filter by category (e.g. Linux, Windows, Networking).")
@click.option("--technique", "-t", default="",
              help="Filter by technique (e.g. Privesc, Reverse Shell).")
@click.option("--tag",       "-g", default="",
              help="Filter by tag.")
@click.option("--exact",     "-e", is_flag=True,
              help="Exact keyword match only — disables fuzzy scoring.")
@click.option("--limit",     "-n", default=None, type=int,
              help="Maximum number of results (default from config).")
def search(
    query: str,
    category: str,
    technique: str,
    tag: str,
    exact: bool,
    limit: int | None,
) -> None:
    """Search commands with fuzzy matching.

    \b
    Examples:
      rtfm search "reverse shell"
      rtfm search privesc -c Linux
      rtfm search -c Windows -t "Password Dumping"
      rtfm search nmap -e
      rtfm search -c Networking -n 10
    """
    _require_db()

    lim = limit or int(config.get("default_results_limit") or 20)
    results = search_mod.search(
        query=query,
        category=category or None,
        technique=technique or None,
        tag=tag or None,
        exact=exact,
        limit=lim,
    )

    title = f'Results for "{query}"' if query else "All Commands"
    if category:
        title += f"  [dim]·  category: {category}[/dim]"
    if technique:
        title += f"  [dim]·  technique: {technique}[/dim]"

    display_results(results, title=title)


# ── Show ──────────────────────────────────────────────────────────────────────

@cli.command()
@click.argument("command_id", type=int)
def show(command_id: int) -> None:
    """Display full details of a command by its ID.

    \b
    Example:
      rtfm show 42
    """
    _require_db()

    cmd = db.get_command(command_id)
    if not cmd:
        error(f"No command found with ID [bold]{command_id}[/bold].")
        sys.exit(1)

    bookmarked = db.is_bookmarked(command_id)
    db.add_history(command_id)
    display_command(cmd, bookmarked=bookmarked)


# ── List ──────────────────────────────────────────────────────────────────────

@cli.group(name="list")
def list_group() -> None:
    """List categories or techniques available in the database."""


@list_group.command("categories")
def list_categories() -> None:
    """List all categories."""
    _require_db()
    display_categories(db.get_categories())


@list_group.command("techniques")
@click.option("--category", "-c", default=None,
              help="Limit to a specific category.")
def list_techniques(category: str | None) -> None:
    """List all techniques, optionally filtered by category."""
    _require_db()
    display_techniques(db.get_techniques(category))


# ── Bookmark ──────────────────────────────────────────────────────────────────

@cli.group()
def bookmark() -> None:
    """Manage bookmarked commands."""


@bookmark.command("add")
@click.argument("command_id", type=int)
def bookmark_add(command_id: int) -> None:
    """Bookmark a command by its ID."""
    _require_db()

    cmd = db.get_command(command_id)
    if not cmd:
        error(f"No command with ID [bold]{command_id}[/bold].")
        sys.exit(1)

    if db.add_bookmark(command_id):
        success(f"Bookmarked [bold]{cmd['title']}[/bold] (ID {command_id}).")
    else:
        warn(f"ID {command_id} is already bookmarked.")


@bookmark.command("remove")
@click.argument("command_id", type=int)
def bookmark_remove(command_id: int) -> None:
    """Remove a bookmark by command ID."""
    _require_db()

    if db.remove_bookmark(command_id):
        success(f"Removed bookmark for ID {command_id}.")
    else:
        warn(f"No bookmark found for ID {command_id}.")


@bookmark.command("list")
def bookmark_list() -> None:
    """List all bookmarked commands."""
    _require_db()
    display_bookmarks(db.get_bookmarks())


# ── History ───────────────────────────────────────────────────────────────────

@cli.command()
@click.option("--limit", "-n", default=20, show_default=True,
              help="Number of history entries to display.")
@click.option("--clear", is_flag=True,
              help="Clear all history entries.")
def history(limit: int, clear: bool) -> None:
    """View or manage command lookup history."""
    _require_db()

    if clear:
        db.clear_history()
        success("History cleared.")
        return

    display_history(db.get_history(limit))


# ── Guard helper ──────────────────────────────────────────────────────────────

def _require_db() -> None:
    """Exit with a helpful message if the database has not been initialised."""
    if not db.is_initialized():
        error("Database not initialised.")
        info(
            "Steps:\n"
            "  1. [bold]rtfm config set pdf_path /path/to/rtfm_v2.pdf[/bold]\n"
            "  2. [bold]rtfm init[/bold]"
        )
        sys.exit(1)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    cli()
