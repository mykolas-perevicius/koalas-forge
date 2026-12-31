# Automated test commands

Run these from the repository root. For checks with only Python 3.12, run

```sh
python3 -S -m unittest discover -s tests -p test_profiles.py
```

## Complete Linux suite

Use Python 3.12 and Node.js 20 or newer. In an activated [virtual environment](README.md#browser-and-classic-cli-setup), install test dependencies once.

```sh
python -m pip install -r requirements-dev.txt
```

The suite itself runs offline with fake package managers and loopback HTTP requests.

```sh
python -m pytest -q tests
```

For focused checks, run

```sh
python -m pytest -q tests/test_profiles.py tests/test_brewfile.py
python -m pytest -q tests/test_picker.py tests/test_profile_web.py tests/test_review.py
python -m pytest -q tests/test_reliability.py tests/unit/test_platform_detection.py
```

## Shell syntax

These checks parse the scripts without launching the servers.

```sh
bash -n launch.sh
bash -n launch_gui.sh
bash -n start_sync.sh
bash -n scripts/install_apps.sh
bash -n scripts/error_handler.sh
```

## Hosted checks

The [Actions workflow](.github/workflows/tests.yml) runs the browser checks in a Playwright container. Live installs, upgrades, deliberate failures, resume and undo run on disposable hosted machines. The [profile guide](docs/profiles.md#validation) explains the checks.

For manual verification, see [MANUAL_TEST_COMMANDS.md](MANUAL_TEST_COMMANDS.md).
