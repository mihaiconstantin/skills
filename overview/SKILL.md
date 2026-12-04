---
name: overview
description: Create, check, or update repository overview and source-dump files. Do not use for conceptual explanations, architecture summaries, or code reviews.
---

# Overview

Write, check, or update one repository overview.

## Output modes

| Mode | Default output path |
| --- | --- |
| `md` | `<repository>/overview-<folder name>.md` |
| `html` | `<repository>/overview-<folder name>.html` |

If the user requests multiple supported modes, run the workflow sequentially for each mode.

## References

Read these only when inspecting format rules, debugging output, or implementing or modifying an output mode. Standard runs need no reference read.

- [references/content-model.md](references/content-model.md) defines the shared tree, sections, metadata, scope, and exclusions.
- [references/presentation-md.md](references/presentation-md.md) defines `md` serialization.
- [references/presentation-html.md](references/presentation-html.md) defines `html` serialization and viewer features.
- [examples/overview.md](examples/overview.md) is a non-normative fixture.

## Steps

1. **Mode.** Select `md` unless the user specifies another supported mode. Proceed with the default without prompting. If the mode is unsupported, stop and list the supported modes.
2. **Root and path.** Resolve the repository root with `git rev-parse --show-toplevel`. Set `<folder name>` to the basename of that root. Resolve `<output-path>` from the user's explicit path or the mode table default.
3. **Operation.** Select exactly one operation from the operations table. Use the default row for write, update, or bare overview requests. Use the status row for status or diff checks. Use the rebuild row for rebuilds. If the user requests tracked files only, the selected operation is `--update`, and the existing overview contains untracked or ignored sections, explain that `--update` would retain them and ask before rebuilding with `--force`, which also discards persisted exclusions.
4. **Untracked listing.** Skip `--list-untracked` when running `--check`, when `--only` is present, or when the user explicitly requests tracked files only. For `--update`, run it only when `<output-path>` does not exist or when the user asks to add untracked files, and pass the same `--root`, `--output`, `--mode`, `--exclude`, and `--exclude-path` flags that Step 6 will use. For `--force`, run it without `--output`, pass the same `--root`, `--exclude`, and `--exclude-path` flags that Step 6 will use, and ignore `<output-path>` if it appears. For a multi-mode request, do not offer the resolved `<output-path>` for another requested mode as a candidate. The command prints `index<TAB>path`.
5. **Untracked selection.** If candidates exist, ask the user to select and wait for their reply before continuing. Preserve the exact 1-based indices printed by `--list-untracked` when showing candidates and when passing `--pick <list>`. Never renumber a filtered list. Do not use `--exclude-path` to hide another mode's `<output-path>`. If passed to Step 6, it persists in the overview header. Use native multi-select when available. Otherwise show a numbered list and accept numbers or ranges. For `--update`, pass prompt selections only with `--pick <list>`. For `--force`, pass each selected path with `--include-untracked <path>` and do not use `--pick`. If the user selects none, omit both flags. Use `--include-untracked <path>` also for an untracked path the user names directly.
6. **Execute.** Run `scripts/overview.py` with the selected operation flag, the selection flags from Step 5, and any user-requested `--only`, `--include-untracked`, `--include-ignored`, `--exclude`, or `--exclude-path` flags. On error, stop and report stderr.
7. **Report.** Output the exact output path and exact script status.

## Command and flags

```bash
python3 "<skill>/scripts/overview.py" \
    --root "<repository>" \
    --output "<output-path>" \
    --mode "<mode>" \
    <operation-flag>
```

### Operations

| Intent | Flag | Effect |
| --- | --- | --- |
| Write, update, or bare overview | `--update` | Default. Writes new and changed sections. Removes sections no longer in scope. |
| Status or diff check | `--check` | Writes nothing. |
| Rebuild | `--force` | Rewrites the file. Discards persisted exclusions and untracked or ignored selections. Command-line flags still apply. Cannot combine with `--check`, `--update`, or `--only`. |

### Flags

| Flag | Rule |
| --- | --- |
| `--root PATH` | Repository root. |
| `--output PATH` | Required unless `--list-untracked`. Use the mode table default unless the user gives a path. |
| `--mode NAME` | Selects a mode from the mode table. |
| `--only PATH` | Repeatable. Requires `--check` or `--update`. Limits work to the named existing sections and cannot add files. `--update` errors when the output is missing or a target is no longer in scope. `--check` with missing output prints `missing` and exits `0`. Cannot combine with `--pick`, `--include-untracked`, `--include-ignored`, `--exclude`, or `--exclude-path`. |
| `--list-untracked` | Prints `index<TAB>path` for untracked, non-ignored files and exits. Indices are 1-based. Cannot combine with `--check`, `--update`, or `--force`. |
| `--pick LIST` | One list of 1-based indices and inclusive ranges, for example `"1,3-5,9"`. Out-of-range indices are an error. |
| `--include-untracked PATH` | Repeatable. Adds an untracked path. |
| `--include-ignored PATHSPEC` | Repeatable. Adds ignored paths that match the pathspec. |
| `--exclude GLOB` | Repeatable. Matches Python `fnmatch` against repository-relative paths. `*` matches `/`, so `*.md` matches files in all subdirectories. `**/foo.py` does not match a root-level `foo.py`. |
| `--exclude-path PATH` | Repeatable. Skips one exact repository-relative path. |
| `--help` | Prints all flags. |

## Status and exit codes

| Status | Meaning |
| --- | --- |
| `clean` | No differences and no write. |
| `stale N` | `--check` found `N` differences. |
| `missing` | `--check` found no output file. |
| `updated N (<added> added, <changed> changed, <removed> removed)` | `--update` wrote changes. |
| `wrote <path> (<files> files: <text> text, <placeholders> placeholder)` | The script created the output file. |
| `exclusions changed` | Exclusion metadata changed. It can follow `stale` or `updated`. |
| `index<TAB>path` | `--list-untracked` output. |

`stale` and `updated` precede one line per change: `+ path`, `~ path`, or `- path`.

`clean`, `stale`, `missing`, `updated`, `wrote`, and `--list-untracked` output exit `0`. `--check` also exits `0` for `stale` and `missing`.

Invalid arguments and unsupported modes exit `2`. Runtime errors exit `1` and write to stderr.
