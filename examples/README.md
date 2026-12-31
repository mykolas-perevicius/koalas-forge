# Classic package lists

Run commands from the repository root after the [classic CLI setup](../README.md#browser-and-classic-cli-setup). These text files use names from [apps.yaml](../apps.yaml).

| Example | Current limits |
| --- | --- |
| [Development](dev-setup.txt) | Includes the Docker Desktop cask, which requires macOS. |
| [AI researcher](ai-researcher.txt) | The catalog has no `jupyter` entry. The list also includes Docker Desktop. |
| [Full stack](full-stack.txt) | The catalog has no `mongodb` entry. Docker Desktop and Postman require macOS. |

The last two lists fail validation as supplied. Copy the list and remove unsupported names before using it. For a portable alternative, preview `./koala plan python-and-data` or `./koala plan web-developer`.

## Create a small list

Use a new filename. Blank lines and lines starting with `#` are ignored.

```sh
printf 'git\njq\n' > mysetup.txt
./koala batch mysetup.txt --dry-run
./koala compare mysetup.txt
```

To install the reviewed list with Homebrew, run `./koala batch mysetup.txt`. To write the detected classic packages to a new list, run `./koala export my-setup.txt`. An empty inventory produces no export.
