# RTFM-CLI

A command-line utility for the **Red Team Field Manual v2** that automates command retrieval, reducing syntax lookup time during red team engagements.

---

## Features

- **PDF parsing** — extracts commands directly from the RTFM v2 PDF
- **Fuzzy + keyword search** — finds commands even with partial / misspelled queries (`rapidfuzz`)
- **Category & technique filtering** — narrow results to Linux, Windows, Networking, etc.
- **Rich TUI** — colour-coded tables and syntax-highlighted command panels
- **Bookmarks** — star commands for instant re-access
- **History** — automatically tracks every command you view
- **Config file** — PDF path and preferences stored in `~/.rtfm/config.json`

---

## Requirements

- Python ≥ 3.10
- The RTFM v2 PDF (purchase at [No Starch Press](https://nostarch.com/rtfm2))

---

## Installation

```bash
# Clone / download the project, then:
pip install -e .

# Or install dependencies manually:
pip install -r requirements.txt
python -m rtfm.cli --help
```

---

## Quick Start

```bash
# 1. Point rtfm at your PDF
rtfm config set pdf_path /path/to/rtfm_v2.pdf

# 2. Parse the PDF and build the local database (~30 s for a 300-page PDF)
rtfm init

# 3. Search
rtfm search "reverse shell"
```

---

## Command Reference

### Config

```bash
rtfm config show                        # Display current config
rtfm config set pdf_path /opt/rtfm.pdf  # Set PDF path
rtfm config set fuzzy_threshold 70      # Require higher match confidence
rtfm config set default_results_limit 30
rtfm config reset                       # Restore defaults
```

**Config keys**

| Key | Default | Description |
|---|---|---|
| `pdf_path` | _(empty)_ | Path to RTFM v2 PDF |
| `db_path` | `~/.rtfm/rtfm.db` | SQLite database location |
| `fuzzy_threshold` | `60` | Min fuzzy score 0–100 |
| `history_limit` | `50` | Max history entries |
| `default_results_limit` | `20` | Default search result count |

---

### Init

```bash
rtfm init                 # Parse configured PDF
rtfm init -p /other.pdf   # Use a different PDF for this run
rtfm init --force         # Re-parse and overwrite existing database
rtfm init --debug         # Print per-line parser decisions (tuning aid)
```

---

### Search

```bash
rtfm search "reverse shell"               # Fuzzy search (default)
rtfm search privesc -c Linux              # Filter by category
rtfm search -c Windows -t "Credential"   # Category + technique filter
rtfm search nmap --exact                  # Exact LIKE match, no fuzzy
rtfm search "lateral movement" -n 5      # Limit to 5 results
rtfm search -c Networking                 # Browse a whole category
```

---

### Show

```bash
rtfm show 42          # View full command detail for ID 42
                      # (auto-adds to history)
```

---

### List

```bash
rtfm list categories            # All categories in the database
rtfm list techniques            # All techniques
rtfm list techniques -c Linux   # Techniques within a category
```

---

### Bookmarks

```bash
rtfm bookmark add 42      # Bookmark command ID 42
rtfm bookmark list        # View all bookmarks
rtfm bookmark remove 42   # Remove bookmark
```

---

### History

```bash
rtfm history              # Last 20 viewed commands
rtfm history -n 50        # Last 50
rtfm history --clear      # Wipe history
```

---

## Parser Notes

The PDF parser uses font-size heuristics to detect structure:

- **Large / bold text** → category or technique header
- **Monospace text** or lines matching known tool patterns → command
- **Other text** → description

If extraction quality is low, run `rtfm init --debug` to see how each line is classified and adjust `FONT_SCALE_CATEGORY` / `FONT_SCALE_TECHNIQUE` constants in `rtfm/parser.py` to match your PDF's typography.

---

## Project Structure

```
rtfm-cli/
├── rtfm/
│   ├── __init__.py    # Version
│   ├── cli.py         # Click CLI entry point
│   ├── config.py      # ~/.rtfm/config.json management
│   ├── db.py          # SQLite storage layer
│   ├── parser.py      # pdfplumber PDF parser
│   ├── search.py      # Fuzzy + keyword search
│   └── tui.py         # Rich TUI components
├── requirements.txt
├── setup.py
└── README.md
```

---

## License

MIT
