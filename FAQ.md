# Koala's Forge FAQ

## Getting started

### Which systems and package managers work?

[Portable profiles](docs/profiles.md) use Homebrew on macOS, APT on Linux and WinGet on Windows. The separate classic commands use Homebrew on macOS and Linux. The [picker](gui/koalas_forge.html) works offline from a downloaded copy.

### Is it free?

Koala's Forge is free. The picker describes costs and account requirements for each app. Classic catalog entries can include paid software.

### How do I save or share my choices?

Choose **Save profile** to download a JSON file. **Share setup** offers a selection link or a self-contained HTML copy. Review the app list before sharing. The [transfer guide](SYNC_GUIDE.md) explains how to move a capture and plan on the destination computer.

## Installation

### How can I preview changes?

Run `./koala plan web-developer` to check local inventory against a starter profile. For classic packages, use `./koala install git --dry-run`. A classic dry run does not verify remote downloads, disk space or installed versions.

### Can I resume or undo an installation?

Use `./koala apply plan.json --resume` only for an interrupted apply started from the same saved plan. Use `./koala undo` to review eligible new installs. See [review and recovery](docs/profiles.md#review-and-recovery). Snapshot restore and automatic cloud transfer are unavailable.

### How do I update or remove an app?

Profile plans include upgrades reported by the manager. For a single classic Homebrew package, `./koala update jq` upgrades it and `./koala uninstall jq` removes it. These commands change your computer.

### Do I need administrator privileges?

Run Koala and its local servers as your regular user. Package managers may ask for administrator approval during installation. Review the planned commands first.

## Troubleshooting

### The web interface won't load

After the [Python setup](README.md#browser-and-classic-cli-setup), run `./launch.sh` and open [localhost:8080](http://localhost:8080). If a port is busy, try `./launch.sh --port 3000 --ws-port 8766` and open [localhost:3000](http://localhost:3000).

### What if installation fails?

Read the terminal output and run `./koala doctor` for diagnostic suggestions. Check your package manager, network and available space. See [web troubleshooting](GUI_AND_ERROR_HANDLING.md) for dashboard errors.

## Contributing Questions

### Can I add my favorite app?
Yes! Open an "App Request" issue on GitHub or submit a pull request. See [CONTRIBUTING.md](CONTRIBUTING.md).

### How can I contribute?
Many ways:
- Add new applications
- Improve documentation
- Report bugs
- Suggest features
- Help other users
- Share Koala's Forge with others

### I found a bug, what do I do?
Open a bug report on GitHub with:
- Steps to reproduce
- Expected vs actual behavior
- Your system info
- Relevant log excerpts with personal details and secrets removed

## Getting Help

### Where can I get support?
- 📖 Read the [QUICKSTART.md](QUICKSTART.md) guide
- 🐛 Open an issue on [GitHub](https://github.com/mykolas-perevicius/koalas-forge/issues)
- 💬 Check existing issues for solutions
- ⌨️ See [KEYBOARD_SHORTCUTS.md](KEYBOARD_SHORTCUTS.md) for tips

### Is there a community?
We're building one! Join the discussion on GitHub.

### How often is Koala's Forge updated?
Check the [CHANGELOG.md](CHANGELOG.md) for version history. New apps and features are added regularly.

---

**Still have questions?** [Open an issue](https://github.com/mykolas-perevicius/koalas-forge/issues) and we'll help you out! 🐨
