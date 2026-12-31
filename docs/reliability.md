# Linux reliability audit

The baseline was main at `43b3a30` on Debian 13 with Python 3.12, isolated home directories and no Homebrew. The original CLI tried to run pip even for help and then failed importing aiofiles. After providing that dependency it failed importing requests. A disposable virtual environment with the missing modules allowed the rest of the baseline checks. The revised CLI uses explicit dependencies and skips the startup network check.

This report describes the first round of fixes. For the current commands, see the [CLI guide](../CLI_GUIDE.md).

## Command results

Each command below was exercised. Real package mutations were avoided with dry runs, absent packages, unsupported operations or fake executables. The original dashboard ran with npm and browser launch blocked. The revised pages were tested in headless Chromium.

| Commands | Finding and current behavior |
| --- | --- |
| help, version, status, health, doctor | Original version and health implied capabilities that were missing. Health now checks for Homebrew even on Linux. Doctor is now read-only. |
| list, search, categories, info | Display-name lookup missed IDs such as python@3.11. Executable lookup confused unrelated system binaries with Homebrew installs. Both identifiers resolve now. |
| install, preset, batch, import | An unknown app printed a failure and exited 0. Dry runs counted plans as installs, and collection previews skipped validation. All use the same installer now. A failed operation exits nonzero. Forced reinstalls reach Homebrew. No catalog shell hooks run. |
| update, uninstall | Missing event constants caused exceptions. Individual operations now support Homebrew formulas on Linux. The all-packages update was a placeholder. |
| export, compare, verify, history | An empty export produced no file but returned success. Explicit verification missed absent packages and undercounted checks. Tested a JSON round trip and mixed success and failure history with fake Homebrew. Compare reports differences as information. |
| rollback list/create/restore, cleanup | Counts used the wrong key and restore called a nonexistent method. The lower-level removal routine cannot reconstruct a snapshot and could remove unrelated packages. CLI restore now stops safely. Tested creation, listing, missing IDs and pruning previews. |
| plugin list/load/reload, events | Loaded the bundled example logger and tried a missing reload. Reload failure now exits nonzero. A new CLI process starts with fresh event and plugin state. |
| sync status/push/pull | The original push saved an empty profile locally and called it cloud sync. Pull printed a count without applying anything. Transfer commands now report the limitation. |
| config init/show/get/set, privacy status/set/disable/enable/clear/export | Privacy dispatch ignored the parsed action. Checked persisted settings and export, and declined the interactive clear prompt. Tracking controls cover CLI install history and diagnostic state. Snapshot inventories are independent. Older configuration switches may be unused. |
| self-test, breakages, deps, recover, recommend | Quick mode returned without testing. A search echo falsely triggered the injection check. Both self-test modes now execute checks and signal failure. The enhanced dependency data covers only a subset. Breakage probes run after installation, so they cannot establish causality. |
| dashboard | Tried to install Electron automatically, exposed the working directory and parsed formatted text for package names. It now serves locally, reads catalog IDs and propagates CLI errors. Command examples and the old advanced buttons had no working backend. |
| launch.sh | Upgraded pip, ignored port options and opened the browser before starting. The page used a timer to claim Git was installed. It now clearly previews selections. API dry runs count plans separately, validate names and report failures. |

Also exercised the aliases i, u, upgrade, r, rm, remove, ls, s, find, cat, show, log, st and v. The original README's install.sh flags for app lists, update, uninstall, export and import were absent. Its Windows support, automatic restore, large model downloads, custom install locations and full catalog web management were overstated. No license file was present to substantiate the MIT badge.

## Catalog review

Compared catalog identifiers and disabled flags against the [Homebrew formula index](https://formulae.brew.sh/api/formula.json) and [cask index](https://formulae.brew.sh/api/cask.json). Checked the [Heroku tap formula](https://github.com/heroku/homebrew-brew/blob/master/Formula/heroku.rb) separately. Of 253 entries, 208 remain. Casks are macOS only. Exclusions include unavailable or disabled identifiers, ambiguous replacements and unsupported Mac App Store or built-in apps. Some products are still distributed elsewhere. Presence in the index does not prove a working download or a compatible OS version.

Removed from the automatic catalog

`koboldcpp`, `cursor`, `xcode`, `regex101`, `mongodb-community`, `elasticsearch`, `kibana`, `rethinkdb`, `terraform`, `packer`, `vault`, `nomad`, `alacritty`, `ohmyzsh`, `tldr`, `ea-app`, `twitch`, `davinci-resolve`, `affinity-designer`, `affinity-photo`, `pixelmator-pro`, `procreate`, `aseprite`, `penpot`, `ardour`, `lmms`, `ableton-live`, `logic-pro`, `garageband`, `music`, `youtube-music`, `dashlane`, `authy`, `things3`, `trello`, `monday`, `magnet`, `skype`, `facetime`, `google-meet`, `canary-mail`, `arc`, `safari`, `min`, `chromium`

| Previous ID | Current ID | Method |
|---|---|---|
| `docker` | `docker-desktop` | cask |
| `intellij-idea-ce` | `intellij-idea-oss` | cask |
| `pycharm-ce` | `pycharm-oss` | cask |
| `httpie` | `httpie-desktop` | cask |
| `paw` | `rapidapi` | cask |
| `kubectl` | `kubernetes-cli` | brew |
| `google-cloud-sdk` | `gcloud-cli` | cask |
| `azure-cli` | `azure-cli` | cask |
| `consul` | `consul` | cask |
| `vercel-cli` | `vercel` | cask |
| `streamlabs-obs` | `streamlabs` | cask |
| `handbrake` | `handbrake-app` | cask |
| `wireshark` | `wireshark-app` | cask |
| `tailscale` | `tailscale-app` | cask |
| `todoist` | `todoist-app` | cask |
| `onenote` | `microsoft-onenote` | cask |
| `spark` | `readdle-spark` | cask |

## Untested

No live Homebrew transactions, destructive restores, external cloud providers, native macOS or Windows runs, Electron sessions or full desktop setup scripts. Package-manager success and failure were simulated. No claims about upstream downloads, hardware, performance or all third-party plugins were verified.
