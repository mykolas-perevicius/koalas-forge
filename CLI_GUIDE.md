# Koala's Forge CLI guide

Run commands from the repository root. Use Python 3.12. On Windows, replace `./koala` with `py koala`. For classic Homebrew commands, first complete the [Python setup](README.md#browser-and-classic-cli-setup).

## Review a portable profile

```sh
./koala --help
./koala plan --help
./koala plan web-developer
./koala doctor web-developer
./koala plan web-developer --json > plan.json
```

The last example writes a local plan. Review the commands before running `./koala apply plan.json`. If interrupted, use `./koala apply plan.json --resume` on the same computer. Run `./koala undo` to review removals from the last confirmed apply.

Use the [profile guide](docs/profiles.md) for package-manager support, held packages and ownership checks. Doctor only reports findings. For a Homebrew Bundle file you supply, `./koala brewfile Brewfile` previews mapped entries without running Ruby.

## Move a setup

```sh
./koala capture my-apps.json
./koala plan my-apps.json
```

Capture requires a new filename. Move that file yourself and repeat the plan command on the destination. To compare two captures you already have, run `./koala diff laptop.json desktop.json`. The result lists the additions needed on the first computer. See [the transfer guide](SYNC_GUIDE.md).

## Classic Homebrew commands

```sh
./koala categories
./koala list --category development_core
./koala search python
./koala info python@3.11
./koala install git python@3.11 node --dry-run
./koala preset list
./koala preset ai-developer --dry-run
```

Use the IDs from [apps.yaml](apps.yaml). Homebrew casks such as Docker Desktop require macOS. Removing `--dry-run` starts an install. For multiple packages, `--sequential` runs one at a time. On macOS and Linux with Homebrew, the following commands change your system.

```sh
./koala install jq
./koala update jq
./koala install jq --force
./koala uninstall jq
```

Use [classic package lists](examples/README.md) for batch installs. A classic export is a different format from a portable capture.

## History and snapshots

```sh
./koala history --limit 20
./koala privacy status
./koala rollback list
./koala cleanup --keep 20 --dry-run
```

Create an inventory with `./koala rollback create "Before major changes"`. It cannot restore software. Removing `--dry-run` from cleanup deletes older inventories.

## Plugins, configuration and diagnostics

```sh
./koala version
./koala health
./koala config show
./koala config get check_dependencies
./koala events -n 50
./koala self-test --quick
```

Events are in memory for one process. `./koala status` and `./koala plugin list` can load Python code from `~/.koalas-forge/plugins/`. Only use trusted plugins. To try the [example logger](plugins/example_logger.py), run `./koala plugin load plugins/example_logger.py`. Loading it once does not keep it running across commands.

See [shell completions](completions/README.md), [web troubleshooting](GUI_AND_ERROR_HANDLING.md) and [the test guide](TEST_COMMANDS.md).
