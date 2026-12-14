# HTML output

This file implements [content-model.md](content-model.md). It owns `html` serialization only.

## Output path

The default output path is defined by the `html` row in [../SKILL.md](../SKILL.md).

## Template

The renderer uses [../templates/overview.html](../templates/overview.html).

The template owns the page shell, theme CSS variables, sidebar, viewer script, and search dialog.

`html_render.py` composes HTML fragments from `../templates/partials/` with `string.Template` from the Python standard library. Substitution is single-pass. The renderer escapes text and attributes before substitution. Highlighted code and composed child fragments stay raw. The renderer uses no third-party template engine.

## Viewer features

The template must preserve these viewer features:

- Scrollable and collapsible sidebar.
- Sidebar file-path filter.
- Persistent directory tree with scroll synchronization and active-section indicator.
- Collapsible directories with a folder collapse-all toggle.
- Collapsible file sections with a section collapse/expand-all control.
- Sticky file headers.
- Per-file line numbers and code word-wrap toggle.
- Copy controls for SHA-256, file code, the per-file Markdown block (heading, metadata comment, fenced code), and derived Markdown.
- Light/dark theme toggle.
- `Cmd/Ctrl+K` search dialog with path and source matching, arrow-key navigation, `Enter` to jump, and hit-line highlighting.

## Active file

The viewer uses one activation line, set to 18% of the scroll viewport and clamped between 72 and 180 pixels. The sidebar and current-section marker follow the section containing that line.

A file selected by clicking a sidebar link, a search result, or a fragment link stays active while the scroll settles and until the user scrolls or selects another file. At the end of the document, the selected file wins. Without a selection, the section with the greatest visible height is active, with ties resolved by distance from the activation line and then document order.

## Document

The first line is the HTML doctype.

The generation metadata comment appears immediately after `<body>`:

```text
<!-- overview format=2 head=<head> generated=<time> files=<count> [excludes=<list>] [exclude_paths=<list>] -->
```

Exclusion lists are percent-encoded and comma-separated.

The template also contains `%%OVERVIEW_*%%` tokens. Rendering uses single-pass substitution, so literal token text inside substituted values (such as source sections) is never processed again.

## Tree

The sidebar tree is `<nav class="tree">` with nested `<ul>` elements. Each directory is a `<details open>` element with a `<summary>`. Each file is `<a class="file-link" href="#<section id>">`, where the fragment matches its section `id`.

Each directory name is preceded by a small clipboard icon button inside the same `<summary>` hover target, after the disclosure marker. Activating the button does not toggle the directory. It copies descendant file sections in sidebar order using the per-file Markdown format, including collapsed files and files hidden by the sidebar filter. Shift-activation copies only files directly in that directory, excluding nested directories. It omits the project heading and project structure.

The tree header provides the same clipboard action for the implicit repository root. The root is not rendered as a folder node. By default, it copies every file section recursively; Shift-activation copies only files directly in the repository root. It omits the project heading and project structure.

## Sections

Each section is a `<section class="section">` element with these attributes:

```text
id="<section id>" data-path="<relative path>" data-sha256="<hash>" data-bytes="<bytes>" data-type="<type>" data-scope="<scope>" [data-gitlink="<oid>"]
```

The section contains a sticky file header, metadata badges, a collapse control, and a source or placeholder body.

The rendered metadata badges are:

- `sha256`: first 12 characters of the SHA-256 hash, or `-` when no bytes exist, with a copy control.
- `bytes`: byte length, or `-` when no bytes exist.
- `type`: source type.
- `scope`: tracked, untracked, or ignored.
- `lang`: detected language.

## Placeholder

A placeholder section contains:

```html
<div class="placeholder">TEXT</div>
```

`TEXT` is the canonical placeholder text from [content-model.md](content-model.md#placeholders). The HTML serializer escapes it inside the element.

## Parse contract

`overview.py` parses this serialization during `--check` and `--update`. Preserve these structures:

- A single `<title>Project - <folder name></title>`: `HtmlFormat.parse()` reads the project name from it. If absent, it falls back to `repository`.
- Exactly one `<!-- overview ... -->` metadata comment: parsing fails without it, and its `files=<count>` must equal the number of sections.
- Every `<section ...>` element in the document is parsed as a file section, regardless of `class`. Never use `<section>` for non-file template chrome. Never nest `<section>` tags. The parser matches the first closing `</section>`.
- One `<div class="placeholder">TEXT</div>` per placeholder section. Do not nest elements inside it. Placeholder extraction stops at the first `</div>`.
- All section attributes must be double-quoted. Every section has `data-path`, `data-sha256`, `data-bytes`, `data-type`, and `data-scope`. `data-gitlink` is optional. Parsing fails if `data-path`, `data-type`, or `data-scope` is missing or invalid. False staleness results from missing or unquoted `data-sha256` or `data-bytes`. False staleness also results from missing or unquoted `data-gitlink` on a submodule.

## Derived Markdown

The template provides a second, viewer-only Markdown export. It is derived from the rendered DOM, not from [presentation-md.md](presentation-md.md) (`md` mode).

- The sidebar `Markdown` link opens the derived text as a raw `text/plain` document in a new tab (`target="_blank"`).
- The `Copy Markdown` button in the hero actions copies the same derived text to the clipboard.
- Both use one template-local function.

This export is intended for quick copy and paste. It is best effort and is not a canonical serialization, does not guarantee byte-for-byte equality with [presentation-md.md](presentation-md.md), and must not import or depend on the Markdown format.

## Syntax highlighting

HTML output starts with plain-text `<span class="line">...</span>` markup so the page renders immediately and works offline. A non-blocking initializer in the template lazily imports Shiki from the ESM CDN (`https://esm.sh/shiki@3`), creates one shared highlighter with the `github-light` and `github-dark` themes, and loads grammars only when code blocks approach the viewport.

The initializer resolves each section's `.code-label` against `bundledLanguages` and `bundledLanguagesInfo` aliases, falling back to `text` and skipping highlighting for unknown languages or blocks without `.line` spans. It observes `.code-wrap` blocks with `IntersectionObserver` using `rootMargin: "600px 0px"`, loads each needed language once on demand, and removes inter-line newline nodes so lines do not double-space.

HTML generation has no Node.js or npm requirement. If the page is offline or the CDN import fails, the initializer silently leaves the built-in plain-text fallback intact.

Each line is a block `.line` element. Search and derived Markdown reconstruct line text by joining `.line` text with newlines. The code copy buttons copy the raw lines and the section Markdown block.
