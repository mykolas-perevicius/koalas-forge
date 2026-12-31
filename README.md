# 🐨 Koala's Forge

Set up a computer from a short list of apps. Koala compares your profile with the machine, shows the package-manager commands and asks before making changes. The profile commands need only Python 3.12 and the system's package manager. On Windows use `py koala` in place of `./koala`.

## Pick and share apps

Open [the picker](gui/koalas_forge.html) in a browser from a downloaded copy of the repository. The HTML file works offline, with no setup or server. Start with Study, Code, Make videos or Family laptop. Tick individual apps and choose the destination system.

**Share setup** puts the app IDs and system in the URL fragment. A link works for people who can open the same page address. If you're using a local file or localhost, choose **Save shareable HTML** instead. The saved copy opens with your selection on another computer and excludes the machine inventory. Check the selection for anything you prefer to keep private.

**Inspect script** explains each line when you tap it or press Enter. The script and short command both require a trusted copy of this repository on the destination computer. Save the script in that folder. For example, on Linux you can compare these two read-only previews.

```sh
python3 koala plan apt:git,jq --json
python3 koala-apt.py --json
```

Use a script saved for just Git and jq for that example. Run it without `--json` to review and confirm changes. Only run downloaded code after inspecting it. The package manager may require administrator approval. See [how download estimates and the weekly report work](docs/profiles.md).

## Try a profile

Run the examples from the repository root. Choose a [starter profile](profiles/) or use a capture from another machine.

| Profile | Includes |
| --- | --- |
| `web-developer` | Git, Node.js, Neovim, Firefox, jq and ripgrep |
| `python-and-data` | Python, SQLite, R, Git and jq |
| `video-and-streaming` | OBS Studio, FFmpeg, Audacity, HandBrake and VLC |
| `family-laptop` | Firefox, LibreOffice, VLC, Thunderbird and KeePassXC |

```sh
./koala plan web-developer
./koala plan web-developer --json > plan.json
./koala apply plan.json
```

Only the last command can install anything. Review the displayed commands and type `yes` once. To plan and confirm in one invocation, use `./koala apply web-developer`. System authentication or vendor prompts may still appear.

- **install** adds an absent package. **upgrade** updates an installed package when the manager reports an available update.
- **skip** leaves the package alone. **cannot-do** explains a missing mapping, unavailable manager or other limitation. These rows have no command. Apply can run the other rows and exits nonzero if any were blocked.
- Apply checks a saved plan against the current machine before running it. A changed plan needs a fresh review. Execution stops at the first failure or interruption. Run `./koala apply plan.json --resume` with the same input to review and retry the remaining commands. Keep the original file until the run finishes.
- Koala never issues an uninstall, cleanup or rollback during apply. APT runs with `--no-remove`. The manager may resolve dependencies and replace older versions of requested apps. A failed run leaves completed work in place.

## Preview a Brewfile

Supply your own file named `Brewfile` in the repository root.

```sh
./koala import Brewfile
./koala brewfile Brewfile --json > plan.json
```

Both commands only plan. They match literal `brew "git"` and `cask "firefox"` entries against the portable catalog, then query the destination's package manager. They never evaluate Ruby or invoke Homebrew Bundle. Koala reports unmapped packages, taps, options and unsupported statements by line number on stderr. The parser reads one declaration per line and cannot interpret Ruby conditions. Check the list before applying.

`./koala plan Brewfile` works too. For a differently named file, use `./koala brewfile FILE` or `./koala import --brewfile FILE`. Only a separate `./koala apply plan.json` can install the reviewed selection.

## Move your setup

```sh
./koala capture my-apps.json
./koala plan my-apps.json
```

Copy the profile to the new machine and plan there. Capture writes only a format version and recognized IDs from the [29-app portable catalog](profiles/catalog.json). Unrecognized apps, raw package output, versions, paths, account information and settings are excluded. Check the app list before sharing it. Omit the filename to print JSON. Capture refuses to overwrite a file.

A minimal custom profile is `{"version":1,"packages":["git","jq"]}`. Profiles express intent across operating systems. A saved **plan** includes machine-specific commands. Keep it local. See [catalog sources, check dates and platform limits](docs/profiles.md).

## Compare computers and undo a run

Use two existing captures named `laptop.json` and `desktop.json` for the diff example. Undo requires an earlier confirmed apply.

```sh
./koala doctor web-developer
./koala diff laptop.json desktop.json --target linux -o missing.json
./koala plan missing.json
./koala undo
```

- **Doctor** checks the named profile, or all portable apps by default. It explains missing and outdated apps and shows when an earlier executable in PATH hides another copy. Suggested commands are for review only.
- **Diff** starts from the first capture and adds only IDs missing from it that have a match on the target. Extras stay installed. Use `--target linux`, `macos` or `windows` for the first computer. The default is the current OS. For a different OS, availability is based on the mapping table. Run plan on the destination for a live check. Unmatched IDs go to stderr. Omit `-o` to print the JSON.
- **Undo** shows removal commands and asks before running them. Only verified new installs from the last confirmed apply qualify. A no-change replay leaves that record intact. Use `./koala undo hexyl` for a subset. Earlier apps, upgrades and dependencies are excluded. Undo is separate from classic installs and snapshots.

## Browser and classic CLI setup

Use Python 3.12 with virtual environment support. From the repository root, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
./koala --help
```

The older `install`, `list` and `export` commands use [apps.yaml](apps.yaml), a separate Homebrew catalog. For those installs, set up [Homebrew](https://brew.sh/) first. Run as your regular user. Check the environment with `./koala health`.

| System | Package operations |
| --- | --- |
| Linux | Install, update and uninstall Homebrew formulas marked for Linux. Native apt, dnf and snap packages are outside this catalog. |
| macOS | Homebrew formulas and casks. Update and uninstall individual packages. |
| Windows | Use the portable profile commands with WinGet. |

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

Export creates `setup.json` in the example only if it detects installed catalog packages. Import accepts CLI exports in JSON, YAML or text. Batch and compare read one package per line. Omitting `--dry-run` from batch, classic export import or preset starts an install. On macOS and Linux with Homebrew, `./koala update jq` and `./koala uninstall jq` also change the system.

CLI state lives under `~/.koalas-forge`. Use `./koala privacy disable` to stop new install history and system-state tracking. Snapshots are separate package inventories and can include unrelated software. Inspect them with `./koala rollback list` and preview pruning with `./koala cleanup --dry-run`. Keep inventories, logs and exports private.

## Local web interfaces

- For a preview of the current computer, run `./launch.sh` and open [localhost:8080](http://localhost:8080). The page loads a plan snapshot for the local catalog. Choose the matching OS and select **Preview local plan**, or paste a capture. Matching stays in the browser. Refresh to check again. Static files do not probe your computer.
- Stop that server with Ctrl+C before running `./koala dashboard` on port 8080. This separate experimental page lists supported apps and asks before changes. Its install and uninstall buttons invoke real CLI operations. Quick command examples must be run in a terminal.

The compatibility commands `./launch_gui.sh` and `./start_sync.sh` both forward to `./launch.sh`. See the [picker and terminal guide](SYNC_GUIDE.md). Keep both servers local. The preview server also exposes package-changing API routes. Close it when finished.

## Limits

Snapshot restore, update-all and cloud profile transfer are unavailable. Events and loaded plugins last for one process. Only load trusted Python plugins. Dependency hints, recovery suggestions and breakage reports are experimental. There is no guarantee of rollback, compatibility or app health. Older guides and shell scripts describe earlier prototypes. Use the commands above for this version.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

Use Node.js 20+ for the JavaScript parity tests. With Node and the Python dependencies present the suite works offline on Linux. It uses temporary home directories, fake package managers and local HTTP requests. It installs no apps and needs no sudo. GitHub Actions runs this suite on Ubuntu. The separate hosted profile jobs on Ubuntu, macOS and Windows install small tools for real, check replay, failure, resume and undo, then exchange allowlisted captures for read-only comparisons. Run the portable suite with `python3 -S -m unittest discover -s tests -p test_profiles.py`. Separate upgrade jobs install older hexyl releases on Ubuntu, Apple Silicon macOS and Windows, verify the new executable and check for a no-change plan. For local diagnostics, `./koala self-test --quick` runs a smaller set of built-in checks.
