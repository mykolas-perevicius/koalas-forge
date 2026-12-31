# Portable profiles

The [catalog](../profiles/catalog.json) maps each portable ID to a package on each system. Profiles request each app once, in list order. The following indexes were checked on **2026-12-29 UTC**. All 29 apps had a matching entry in each system's catalog, including all four starter profiles.

| Manager | Source | What was checked |
| --- | --- | --- |
| APT | [Debian 13 trixie, main, amd64](https://deb.debian.org/debian/dists/trixie/main/binary-amd64/Packages.xz) | Exact binary package name |
| Homebrew | [Formulae](https://formulae.brew.sh/api/formula.json) and [casks](https://formulae.brew.sh/api/cask.json) | Exact formula name or cask token, excluding disabled entries |
| WinGet | [Microsoft community source](https://cdn.winget.microsoft.com/cache/source.msix) | Exact ID in the bundled Public/index.db |

Download the four linked files into one folder using their original filenames. Run the examples from the repository root, replacing `DIRECTORY` with that folder. Run `python scripts/check_profile_catalog.py DIRECTORY` with Python 3.12 built with SQLite deserialization and LZMA. This optional check is separate from offline tests.

## How decisions are made

- Linux uses dpkg status and APT's local candidate versions. Held packages stay put. Version ordering uses dpkg. APT commands specify the candidate version and forbid removals. Non-root users need sudo. Refresh stale indexes separately. Ubuntu and other repositories can differ from Debian, particularly for Firefox ESR.
- macOS uses Homebrew's installed formula and cask lists and its outdated report. Pinned formulas are held. Homebrew's normal rules for auto-updating casks apply. A profile checks the mapped package, so an app installed by another method may be missed.
- Windows uses the WinGet community source and exact package IDs in the installed and upgrade-available listings. Source setup or agreements may require interactive attention outside Koala. Exact ID queries verify installs even if a bulk listing shortens the ID. When WinGet reports Unknown, undo can only compare the exact ID and the Unknown status.
- Package managers may need network access to inspect metadata. Availability in an index does not guarantee a successful download or compatibility. Profiles do not transfer licenses, project files, language environments or app settings.

## Review and recovery

Plan JSON includes the source profile, manager and ordered steps. Each step carries the portable ID, manager package, action, argument vector, display command and reason. A no-op has an empty argument vector and a null command. Unknown valid IDs appear as cannot-do. Invalid identifiers and extra fields are rejected. There is no shell expansion.

Apply compares the plan with a fresh inventory. Commands always come from the local planner. The saved file and resume journal cannot inject commands. The confirmation covers only listed install and upgrade rows. The manager controls their dependencies and any vendor installer behavior. Keep the user account and package sources consistent between planning and applying.

A per-user lock and atomic checkpoints under `~/.koalas-forge/apply/` keep concurrent runs apart. Resume uses the same ordered profile and retries uncompleted steps. Completed, skipped and blocked rows do not become new work. If pending commands change, make a fresh plan. Koala checks the package manager after each command. If interrupted inside a manager, check its health before resuming. Koala never tries to repair a failure by removing software.

On Debian 13 in a throwaway container, a two-app plan installed tree, stopped at an intentional APT failure before jq, then resumed with only jq. Both executables ran, capture returned only their IDs, and replanning skipped both.


## Ownership and removal

A confirmed apply records the portable IDs present before the run and the identity of each newly installed package after verification. The journal lives in the user's private Koala directory. A resumed run keeps that same baseline. If an earlier step brings in a later package as a dependency, Koala marks it done without claiming it for undo. If a process dies before verification, undo has no receipt for that package and will leave it alone.

Undo reconstructs removal commands from the catalog. It refuses pre-existing software, changed versions, held Debian packages and ambiguous identities. It checks before prompting and again immediately before each removal. APT uses dpkg to avoid automatically uninstalling dependents. Homebrew auto-removal is disabled. WinGet uses an exact ID and the version when available. Package managers control their own uninstallers. A same-version manual reinstall can be indistinguishable from the original on systems without a stable installation identifier. Keep the receipt private and do not edit it.

## Validation

The hosted jobs use a one-app profile followed by a separate two-app batch. The test harness adds an invalid option on the second install in that batch. The real package manager must reject it. The harness verifies the exact remaining command, captures the result before undo, and checks that undo leaves the earlier profile intact. Fresh jobs on each target OS plan both foreign captures and compare their differences. Captures and plans are retained as Actions artifacts for seven days.

To repeat the mobile preview check in a disposable environment, install the project dependencies, Playwright for Python and its three browsers, then run `python scripts/check_preview.py`. It serves the page over loopback with a fixed inventory, switches offline, checks 402 × 874 viewports, compares the saved plan against the CLI planner and counts requests. This tests browser engines, not physical phones.

## Download estimates and account labels

Sizes are decimal MB and GB checked on 2026-12-29. The estimates are bundled with the page. They assume a fresh system. Installed apps, caches, package updates, architecture and optional downloads can change actual totals. Disk space after installation can be much larger.

- Linux uses the download sizes from APT with `--no-install-recommends --print-uris` on the Debian 13 slim Python 3.12 image. Each shared archive counts once. Ubuntu may have different versions or unavailable apps.
- macOS uses the Apple Silicon Tahoe bottle or cask download size. Windows uses the installer selected from community WinGet manifests, generally x64. These totals exclude additional dependencies. Installer lengths came from download headers, the Blender mirror index, CRAN and GnuWin32's published size.
- Cost and sign-in labels refer to normal use of the app itself. Third-party services, streaming destinations, cloud storage and optional paid features may need accounts or subscriptions.

## Weekly report

[Weekly catalog report](../.github/workflows/catalog.yml) is opt-in. The scheduled job skips unless the repository variable `KOALA_WEEKLY_CATALOG` equals `true`. GitHub runs schedules from the default branch only. Once available there, the workflow also supports manual runs. It compares 87 IDs against [the reviewed baseline](../profiles/versions.json) and uploads only `changes.txt`. It cannot edit the repository and opens no issues or pull requests. The report flags missing and disabled IDs and version changes. WinGet version labels are sorted numerically, so check unusual release channels manually.

To reproduce locally, download the four indexes listed above and run `python scripts/check_profile_catalog.py DIRECTORY --report changes.txt`. No report is treated as valid if the download or parsing fails.

## Picker equivalence

The page accepts only a known system and a list of distinct catalog IDs. Captures and link fragments are data. Only validated IDs appear in the command or script. The Python script calls the planner on the destination machine, where installed versions and privileges are known. It hands that plan to the same confirmation and revalidation path as the CLI. The browser never executes an installer.

The offline tests run the actual picker JavaScript in Node. They execute each generated Python script with a test inventory and intercept its handoff before installation. Plan JSON is compared in full across three managers, all repository profiles, all four picker kits, the entire catalog and 500 seeded random selections. The browser check also opens a saved, inventory-free copy and exercises keyboard controls, dark mode and malformed fragments at 402 × 874.
