"""
rtfm/tui.py
All Rich-based terminal UI helpers.
"""

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

console = Console()

# ── Colour palette ────────────────────────────────────────────────────────────
_C = {
    "accent":     "bold bright_red",
    "category":   "bold cyan",
    "technique":  "bold yellow",
    "command":    "bright_green",
    "id":         "dim white",
    "title":      "white",
    "desc":       "dim white",
    "page":       "dim blue",
    "border":     "red",
    "bookmark":   "gold1",
    "history":    "bright_blue",
    "success":    "bold green",
    "error":      "bold red",
    "warn":       "bold yellow",
    "info":       "bold blue",
}


# ── Banner ────────────────────────────────────────────────────────────────────

def print_banner() -> None:
    console.print(
        r"""[bold red]
 ██████╗ ████████╗███████╗███╗   ███╗      ██████╗██╗     ██╗
 ██╔══██╗╚══██╔══╝██╔════╝████╗ ████║     ██╔════╝██║     ██║
 ██████╔╝   ██║   █████╗  ██╔████╔██║     ██║     ██║     ██║
 ██╔══██╗   ██║   ██╔══╝  ██║╚██╔╝██║     ██║     ██║     ██║
 ██║  ██║   ██║   ██║     ██║ ╚═╝ ██║     ╚██████╗███████╗██║
 ╚═╝  ╚═╝   ╚═╝   ╚═╝     ╚═╝     ╚═╝      ╚═════╝╚══════╝╚═╝[/bold red]
[dim]  Red Team Field Manual v2 — Command Retrieval CLI[/dim]
"""
    )


# ── Utilities ─────────────────────────────────────────────────────────────────

def _trunc(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _first_line(text: str) -> str:
    return text.split("\n")[0] if text else ""


# ── Results table ─────────────────────────────────────────────────────────────

def display_results(commands: list[dict], title: str = "Search Results") -> None:
    if not commands:
        console.print("[yellow]No results found.[/yellow]")
        return

    tbl = Table(
        title=f"[bold red]{title}[/bold red]  [dim]({len(commands)} result{'s' if len(commands) != 1 else ''})[/dim]",
        box=box.ROUNDED,
        border_style=_C["border"],
        header_style="bold white on dark_red",
        expand=True,
        show_lines=False,
    )
    tbl.add_column("ID",       style=_C["id"],        width=5,  justify="right")
    tbl.add_column("Category", style=_C["category"],  width=15)
    tbl.add_column("Technique",style=_C["technique"], width=20)
    tbl.add_column("Title",    style=_C["title"],     width=28)
    tbl.add_column("Command Preview", style=_C["command"])
    tbl.add_column("Pg",       style=_C["page"],      width=4,  justify="right")

    for cmd in commands:
        preview = _first_line(cmd.get("command", ""))
        tbl.add_row(
            str(cmd["id"]),
            _trunc(cmd.get("category",  ""), 14),
            _trunc(cmd.get("technique", ""), 19),
            _trunc(cmd.get("title",     ""), 27),
            _trunc(preview,                  52),
            str(cmd.get("page", "")),
        )

    console.print(tbl)
    console.print(
        "[dim]→ [/dim][bold]rtfm show <ID>[/bold][dim] for full details[/dim]"
    )


# ── Command detail panel ──────────────────────────────────────────────────────

def display_command(cmd: dict, bookmarked: bool = False) -> None:
    star = "  [gold1]★ BOOKMARKED[/gold1]" if bookmarked else ""

    subtitle = (
        f"[{_C['category']}]{cmd.get('category', '?')}[/{_C['category']}]"
        f"  ›  [{_C['technique']}]{cmd.get('technique', '')}[/{_C['technique']}]"
        f"  ·  [dim]ID {cmd['id']}  ·  Page {cmd.get('page', '?')}[/dim]"
        f"{star}"
    )

    if cmd.get("description"):
        console.print(
            Panel(
                cmd["description"],
                title="[dim]Description[/dim]",
                border_style="dim",
                padding=(0, 1),
            )
        )

    syntax = Syntax(
        cmd.get("command", ""),
        "bash",
        theme="monokai",
        line_numbers=False,
        word_wrap=True,
    )
    console.print(
        Panel(
            syntax,
            title=f"[bold white]{_trunc(cmd.get('title', 'Command'), 70)}[/bold white]",
            subtitle=subtitle,
            border_style=_C["border"],
            padding=(1, 2),
        )
    )

    if cmd.get("tags"):
        console.print(f"[dim]Tags:[/dim] [cyan]{cmd['tags']}[/cyan]")

    console.print()
    bm_hint = (
        f"[bold]rtfm bookmark remove {cmd['id']}[/bold][dim] — Unbookmark[/dim]"
        if bookmarked
        else f"[bold]rtfm bookmark add {cmd['id']}[/bold][dim] — Bookmark[/dim]"
    )
    console.print(f"[dim]Quick actions:[/dim]  {bm_hint}")


# ── Bookmarks ─────────────────────────────────────────────────────────────────

def display_bookmarks(commands: list[dict]) -> None:
    if not commands:
        console.print(
            "[yellow]No bookmarks yet.[/yellow]  "
            "Use [bold]rtfm bookmark add <ID>[/bold] to save commands."
        )
        return
    display_results(commands, title="★  Bookmarked Commands")


# ── History ───────────────────────────────────────────────────────────────────

def display_history(entries: list[dict]) -> None:
    if not entries:
        console.print("[yellow]No history yet.[/yellow]")
        return

    tbl = Table(
        title="[bold bright_blue]Recent Lookups[/bold bright_blue]",
        box=box.ROUNDED,
        border_style=_C["history"],
        header_style="bold white on navy_blue",
        expand=True,
    )
    tbl.add_column("ID",       style=_C["id"],       width=5,  justify="right")
    tbl.add_column("When",     style="dim cyan",     width=18)
    tbl.add_column("Category", style=_C["category"], width=15)
    tbl.add_column("Title",    style=_C["title"],    width=28)
    tbl.add_column("Command Preview", style=_C["command"])

    for entry in entries:
        viewed  = entry.get("viewed_at", "")[:16].replace("T", " ")
        preview = _first_line(entry.get("command", ""))
        tbl.add_row(
            str(entry["id"]),
            viewed,
            _trunc(entry.get("category", ""), 14),
            _trunc(entry.get("title",    ""), 27),
            _trunc(preview,                   45),
        )

    console.print(tbl)


# ── Categories / Techniques ───────────────────────────────────────────────────

def display_categories(categories: list[str]) -> None:
    if not categories:
        console.print("[yellow]No categories found. Run [bold]rtfm init[/bold] first.[/yellow]")
        return

    tbl = Table(
        title="[bold red]Categories[/bold red]",
        box=box.MINIMAL_DOUBLE_HEAD,
        border_style=_C["border"],
        header_style="bold white",
    )
    tbl.add_column("#", style="dim", width=4)
    tbl.add_column("Category", style=_C["category"])

    for i, cat in enumerate(categories, 1):
        tbl.add_row(str(i), cat)

    console.print(tbl)
    console.print("[dim]Filter: [/dim][bold]rtfm search -c <category>[/bold]")


def display_techniques(techniques: list[tuple[str, str]]) -> None:
    if not techniques:
        console.print("[yellow]No techniques found.[/yellow]")
        return

    tbl = Table(
        title="[bold red]Techniques[/bold red]",
        box=box.MINIMAL_DOUBLE_HEAD,
        border_style=_C["border"],
        header_style="bold white",
    )
    tbl.add_column("Category",  style=_C["category"],  width=20)
    tbl.add_column("Technique", style=_C["technique"])

    for cat, tech in techniques:
        tbl.add_row(cat, tech)

    console.print(tbl)
    console.print("[dim]Filter: [/dim][bold]rtfm search -t <technique>[/bold]")


# ── Config ────────────────────────────────────────────────────────────────────

def display_config(cfg: dict) -> None:
    tbl = Table(
        title="[bold red]Configuration[/bold red]",
        box=box.ROUNDED,
        border_style=_C["border"],
        header_style="bold white",
    )
    tbl.add_column("Key",   style="bold cyan", width=28)
    tbl.add_column("Value", style="white")

    for k, v in cfg.items():
        tbl.add_row(k, str(v))

    console.print(tbl)
    console.print("[dim]Edit: [/dim][bold]rtfm config set <key> <value>[/bold]")


# ── Feedback helpers ──────────────────────────────────────────────────────────

def success(msg: str) -> None:
    console.print(f"[{_C['success']}]✓[/{_C['success']}] {msg}")


def error(msg: str) -> None:
    console.print(f"[{_C['error']}]✗[/{_C['error']}] {msg}")


def warn(msg: str) -> None:
    console.print(f"[{_C['warn']}]⚠[/{_C['warn']}] {msg}")


def info(msg: str) -> None:
    console.print(f"[{_C['info']}]ℹ[/{_C['info']}] {msg}")
