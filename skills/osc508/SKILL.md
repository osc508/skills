---
name: osc508
description: Use to operate an interactive terminal program that supports OSC 508, such as the osc508 builds of fzf, lazygit, OpenCode and Posting.
---

`ui` is `scripts/ui` in this skill's folder.

`ui start COMMAND` runs a terminal program and prints its interface as a tree of elements with ids. The program gets each argument unchanged.
For pipes and other shell syntax, pass the whole command line as one quoted argument: `ui start 'seq 5 | fzf'`.
`ui act ID` clicks an element. `ui act ID set_value TEXT` fills in a field. `ui act ID NUMBER` runs a numbered action.
`ui key Down Enter C-s` presses keys. `ui type TEXT` types.
Each command prints the elements that changed. `ui` prints the whole tree.
If `ui` prints `no tree`, the program doesn't support OSC 508 or its version is too old, so drive it another way.
