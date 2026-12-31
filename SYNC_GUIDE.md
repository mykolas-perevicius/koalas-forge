# Using the picker and terminal together

`./start_sync.sh` is a compatibility name for `./launch.sh`. It opens the same local service. The picker takes an inventory when the page loads. It does not follow terminal progress, upload profiles or transfer files between machines.

## Review a local plan

1. Complete the [Python setup](README.md#browser-and-classic-cli-setup).
2. From the repository root, run `./launch.sh`. Leave that terminal open.
3. Open [localhost:8080](http://localhost:8080) and select the system running the server.
4. Choose apps and click **Preview local plan**, then **Save plan**. Save the downloaded file as `plan.json` in the repository root.
5. In another terminal, review the saved commands. If you want to proceed, run `./koala apply plan.json`. Koala checks the plan against the machine and asks before running commands.

Watch the terminal for results. Reload the page to refresh the inventory. Stop the server with Ctrl+C. For port conflicts, see [web troubleshooting](GUI_AND_ERROR_HANDLING.md#start-the-picker).

## Resume an interrupted apply

Keep the original plan and use the same account on the same computer.

```sh
./koala apply plan.json --resume
```

Review the remaining steps before confirming. If the plan has changed, generate a new one. The [profile guide](docs/profiles.md) explains checkpoints and undo.

## Move a selection between computers

On the source computer, run `./koala capture my-apps.json` using a new filename. Review the app IDs and copy the file yourself. From the destination repository root, with the file there, run `./koala plan my-apps.json` or use **Paste capture** in the picker. The destination needs its own plan.

## Check the local service

With the picker running on its default port, use a second terminal.

```sh
curl -fsS http://localhost:8080/api/status | python3 -m json.tool
```

This reports the picker's server status. It cannot tell you whether a separate CLI command has completed. The routes are defined in [gui/koalas_forge_server.py](gui/koalas_forge_server.py).
