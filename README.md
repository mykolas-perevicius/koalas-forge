# 🐨 Koala's Forge

Koala's Forge is a free command-line front end to Homebrew. Browse the [app catalog](apps.yaml), preview commands and install selected packages. Individual apps may require payment. The [Linux audit](docs/reliability.md) records what was tested and what remains incomplete.

## Set up

Use Python 3.12 with virtual environment support. From the repository root, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
./koala --help
```

Browsing and dry runs work without Homebrew. For real installs, set up [Homebrew](https://brew.sh/) first. Run as your regular user. Check the environment with `./koala health`.

| System | Package operations |
| --- | --- |
| Linux | Install Homebrew formulas marked for Linux. Native apt, dnf and snap packages are outside this catalog. |
| macOS | Homebrew formulas and casks. Update and uninstall individual packages. |
| Windows | No supported installation catalog. |

## Find and preview apps

```sh
./koala categories
./koala list --category development_core
./koala search python
./koala info python@3.11
./koala install git python@3.11 jq --dry-run
./koala preset list
./koala preset ai-developer --dry-run
```

Use a catalog package ID or a quoted display name such as `"Python 3.11"`. Dry runs validate names and platform rules and print planned commands. They do not check remote availability, check existing versions or run package managers. Some presets include macOS casks.

## Install and manage packages

`./koala install jq` makes a real change. Multiple packages run concurrently by default. Use `--sequential` to run one at a time. A failed package gives the command a nonzero exit status. Other packages in the same request may have succeeded. Check the summary before retrying.

```sh
./koala list --installed
./koala verify jq
./koala history
./koala export setup.json
./koala import setup.json --dry-run
printf 'git\njq\n' > packages.txt
./koala batch packages.txt --dry-run
./koala compare packages.txt
```

Export covers detected catalog packages only. Import accepts CLI exports in JSON, YAML or text. Batch and compare read one package per line. Omitting `--dry-run` from batch, import or preset starts an install. On macOS, `./koala update jq` and `./koala uninstall jq` also change the system.

CLI state lives under `~/.koalas-forge`. Use `./koala privacy disable` to stop new install history and system-state tracking. Snapshots are separate package inventories and can include unrelated software. Inspect them with `./koala rollback list` and preview pruning with `./koala cleanup --dry-run`. Keep inventories, logs and exports private.

## Local web interfaces

- Run `./launch.sh` and open [localhost:8080](http://localhost:8080). Use `--port 3000 --ws-port 8766` to change the ports. The wizard and expert view preview a sample selection. Sizes, platform labels and suggestions are illustrative. Browser profiles are separate from CLI exports.
- Stop that server with Ctrl+C before running `./koala dashboard` on port 8080. This separate experimental page lists the catalog. Its install and uninstall buttons invoke real CLI operations. Quick command examples must be run in a terminal.

Keep both servers local. The preview server also exposes package-changing API routes. Close it when finished.

## Limits

Snapshot restore, update-all and cloud profile transfer are unavailable. Events and loaded plugins last for one process. Only load trusted Python plugins. Dependency hints, recovery suggestions and breakage reports are experimental. There is no guarantee of rollback, compatibility or app health. Older guides and shell scripts describe earlier prototypes. Use the commands above for this version.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

After Python dependencies are present the suite works offline on Linux. It uses temporary home directories, fake package managers and local HTTP requests. It installs no apps and needs no sudo. GitHub Actions runs the same suite on Ubuntu. For local diagnostics, `./koala self-test --quick` runs a smaller set of built-in checks.
