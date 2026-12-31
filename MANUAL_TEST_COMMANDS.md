# Manual checks without installing apps

Start in the repository root. Use the [documented environment](README.md#browser-and-classic-cli-setup) for the local servers and classic commands.

## Check the portable CLI

```sh
./koala --help
./koala plan web-developer
./koala plan web-developer --json
./koala doctor web-developer
```

Check that the text and JSON have the same app order and actions. Skipped and unavailable apps have no executable command. Results depend on the OS and local package inventory.

## Check classic commands

```sh
./koala version
./koala categories
./koala search python
./koala list --category development_core
./koala info git
./koala install git jq --dry-run
./koala cleanup --dry-run
```

On Linux or macOS the install preview should show Homebrew commands. A classic install preview on Windows should explain why it cannot run. Neither preview should install packages or delete snapshots.

## Check the picker

In one terminal, start `./launch.sh`. Open [localhost:8080](http://localhost:8080). In another terminal, check the read-only endpoints.

```sh
curl -fsS http://localhost:8080/api/status | python3 -m json.tool
curl -fsS http://localhost:8080/api/apps | python3 -m json.tool
```

1. Toggle dark mode, choose **Code** and untick one app. Check that the count changes.
2. Select the host OS and open **Preview local plan**. Check the displayed commands.
3. Open **Inspect script** and expand a line with Enter. Close the dialog with Escape.
4. Select **Share setup**, save a shareable HTML copy and open it offline. The selection should remain and the local inventory should be absent.

Stop the server with Ctrl+C before testing another launcher. See the [picker and terminal guide](SYNC_GUIDE.md) for the file handoff.

## Check the dashboard

Run `./koala dashboard` and open [localhost:8080](http://localhost:8080). On a supported Homebrew system, search for an uninstalled package, click **Install** and **cancel** the confirmation. Check that the installed count stays unchanged. Stop with Ctrl+C.

For failures, see [troubleshooting](GUI_AND_ERROR_HANDLING.md#troubleshooting) and the [automated suite](TEST_COMMANDS.md).
