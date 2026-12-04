# Overview content model

This file defines shared content. The selected presentation reference defines serialization.

## Tree

The overview represents every in-scope path as a tree. The tree preserves the repository hierarchy.

## Sections

The overview contains one section per in-scope file. Sections follow tree order.

Each section carries the relative path, metadata, and source or placeholder.

## Metadata

| Field | Rule |
| --- | --- |
| `sha256` | SHA-256 of the source bytes, or `-` when no bytes exist. |
| `bytes` | Source byte count, or `-` when no bytes exist. |
| `type` | One of `text`, `binary`, `symlink`, `directory`, `submodule`, `missing`, or `unreadable`. |
| `gitlink` | Optional. Present only when `type=submodule`. Holds the submodule object ID. |
| `scope` | One of `tracked`, `untracked`, or `ignored`. |

## Section content

| Type | Content |
| --- | --- |
| `text` | Source. |
| `symlink` | Link target as source. The engine renders this like `text`, not as a placeholder. |
| `binary` | Placeholder. |
| `directory` | Placeholder. |
| `submodule` | Placeholder. |
| `missing` | Placeholder. |
| `unreadable` | Placeholder. |

The presentation reference defines the wrapper for placeholder text.

## Placeholders

Classification precedence is:

```text
filesystem symlink → submodule (160000) → working-tree file, else repository blob
(mode 120000 → NUL → UTF-8 failure → text) → unreadable → directory → missing
```

The NUL check runs before UTF-8 decoding.

| Type | Trigger | Canonical text |
| --- | --- | --- |
| `binary` | Raw bytes contain a NUL byte. | `binary, not shown: <human size>` |
| `binary` | Raw bytes contain no NUL byte, and UTF-8 decoding fails. | `binary, not UTF-8, not shown: <human size>` |
| `submodule` | The index mode is `160000`. | `directory or submodule, not shown` |
| `unreadable` | Reading the file raises an OS error, and no repository blob exists. | `unreadable: <error>` |
| `directory` | The path is a directory, and no repository blob exists. | `directory or submodule, not shown` |
| `missing` | No file, directory, symlink, or repository blob exists. | `missing or not a regular file, not shown` |

The presentation reference adds only its wrapper. HTML escaping is format-specific.

## Generation metadata

The overview records the head revision, generation time, file count, glob exclusions, and exact exclusions.

The file count equals the section count.

Empty `excludes` and `exclude_paths` values are omitted from generation metadata.

## Exclusions

Exclusions remove paths and never add them.

## Fixtures

Files under `examples/` are fixtures. They are not normative.
