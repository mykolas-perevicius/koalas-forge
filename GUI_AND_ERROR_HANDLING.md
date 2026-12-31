# Web interfaces and troubleshooting

## Choose an interface

| Goal | How to start |
| --- | --- |
| Choose apps and share a setup offline | Open the downloaded [HTML picker](gui/koalas_forge.html) directly in a browser. |
| Preview a plan for this computer | Run `./launch.sh` and open [localhost:8080](http://localhost:8080). |
| Manage the classic Homebrew catalog | Run `./koala dashboard`. Confirming an install or uninstall changes the computer. |

For the local servers, follow the [Python setup instructions](README.md#browser-and-classic-cli-setup) and run commands from the repository root. Keep the servers local. They both default to HTTP port 8080. Stop one with Ctrl+C before starting the other.

## Start the picker

```sh
./launch.sh --help
./launch.sh --port 3000 --ws-port 8766
```

With these options, open [localhost:3000](http://localhost:3000). Default ports are 8080 for HTTP and 8765 for WebSocket. The compatibility launchers `./launch_gui.sh` and `./start_sync.sh` forward the same options. They take no mode argument.

[launch.sh](launch.sh) starts [gui/koalas_forge_server.py](gui/koalas_forge_server.py). The server supplies a package inventory at page load. Choose the matching system to see **Preview local plan**. The picker does not run the installation. See [using a plan in the terminal](SYNC_GUIDE.md).

## Troubleshooting

- **Address already in use.** Choose a different pair of ports as shown above. Leave unrelated processes running.
- **Missing Python module.** Activate the environment where you installed [requirements.txt](requirements.txt). Check the terminal that started the server for the error.
- **Outdated preview.** Reload the page after changing packages. The offline file has no local inventory.
- **Dashboard shows no apps.** The dashboard filters the classic catalog by OS. Windows users can use [portable profiles](docs/profiles.md) with WinGet.
- **Dashboard timeout.** The server stops the package process group. Check `./koala list --installed` before retrying. If the package requires interaction, review the command and use the terminal as your regular user.

## Diagnosing a failed command

```sh
./koala doctor
./koala history
./koala rollback list
./koala cleanup --dry-run
```

Doctor prints suggestions without changing the system. Classic history and snapshots are local records. Snapshots cannot restore software. For a failed profile apply, use the [resume instructions](SYNC_GUIDE.md#resume-an-interrupted-apply).

## Legacy Bash helpers

[scripts/error_handler.sh](scripts/error_handler.sh) belongs to the older shell tooling. Its `safe_execute` helper takes a description followed by an executable and separate arguments. A simple example from the repository root is

```bash
source scripts/error_handler.sh
safe_execute "Check Python" python3 --version
```

Sourcing the file enables strict shell options and creates a log directory. Run the example in a disposable Bash session. The helper writes to `logs/error_*.log`. Review logs for private information before sharing.

See the [manual checks](MANUAL_TEST_COMMANDS.md) and [automated tests](TEST_COMMANDS.md).
