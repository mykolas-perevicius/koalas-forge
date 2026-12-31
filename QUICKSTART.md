# 🚀 Koala's Forge - Quick Start

Use Python 3.12. These examples assume a Unix shell. On Windows, use `py koala` for the portable commands.

## Installation

```bash
# Clone the repository
git clone --branch codex/reliable-cli https://github.com/mykolas-perevicius/koalas-forge.git
cd koalas-forge

# Preview without installing apps
./koala plan web-developer

# Prepare the classic CLI and local web server
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

## 🎯 Most Common Commands

```bash
# Browse what's available
./koala categories                    # List all 14 categories
./koala search python                 # Search for packages
./koala list --category ai_local      # Browse category

# Preview Homebrew formulas on Linux or macOS
./koala install git node python@3.11 --dry-run

# Inventory snapshots
./koala rollback create "My snapshot" # Record an inventory
./koala rollback list                 # List all snapshots

# System info
./koala status                        # Check system status
./koala version                       # Show version
```

## 📖 Full Documentation

- **Complete CLI Guide:** [CLI_GUIDE.md](CLI_GUIDE.md)
- **Main README:** [README.md](README.md)
- **Web picker:** See [startup and troubleshooting](GUI_AND_ERROR_HANDLING.md)

---

**Start exploring:** `./koala categories` 🐨
