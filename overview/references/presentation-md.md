# Markdown output

This file implements [content-model.md](content-model.md). It owns `md` serialization only.

## Output path

The default output path is defined by the `md` row in [../SKILL.md](../SKILL.md).

## Document

The first line is:

```text
# Project - <folder name>
```

The second line is:

```text
<!-- overview format=2 head=<head> generated=<time> files=<count> [excludes=<list>] [exclude_paths=<list>] -->
```

Exclusion lists are percent-encoded and comma-separated.

## Project Structure

The tree follows a `## Project Structure` heading and one blank line. It is a fenced `text` block.

## Sections

Each section starts with:

```text
## `<relative path>`
<!-- sha256=<hash> bytes=<bytes> type=<type> [gitlink=<oid>] scope=<scope> -->
```

A blank line follows the metadata comment.

A non-placeholder section then holds the source in a fenced code block. A placeholder section holds one HTML comment instead.

## Placeholder comments

A placeholder section holds one HTML comment containing the canonical text from [content-model.md](content-model.md#placeholders):

```html
<!-- TEXT -->
```
