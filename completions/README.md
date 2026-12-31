# Shell completions

Run these examples from the repository root. The completion files cover part of the classic CLI. They can suggest obsolete options, unavailable commands and outdated presets. Check `./koala --help`, `./koala install --help` and `./koala preset list` for current syntax and names.

## Bash

Load the [Bash completion](koala.bash) in the current shell.

```bash
source completions/koala.bash
complete -p ./koala
```

For future sessions, add a source line with the absolute path to the file in your Bash startup configuration. Remove that line to disable it.

## Zsh

Put the directory containing [the Zsh completion](_koala) on the function search path before initializing completion.

```zsh
fpath=("$PWD/completions" $fpath)
autoload -Uz compinit
compinit
compdef _koala ./koala
```

For persistent use, put the absolute directory path in your Zsh configuration. Avoid repeating initialization if your shell framework already runs it.

## Try it

In `./koala list --category ai_local`, type up to the first two letters of the category and press Tab to complete the rest. For portable profiles, use `./koala plan --help`.
