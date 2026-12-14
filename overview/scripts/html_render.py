"""Compose the HTML overview document.

The module contains the HTML fragments. It does not read repository data, run
git, parse overview files, or invoke the syntax highlighter.
"""

import hashlib
import html
import re
from functools import lru_cache
from pathlib import Path
from string import Template
from urllib.parse import quote


# User-facing copy for the sidebar and file controls.
# Change these values. Templates supply only markup.
COPY_MARKDOWN_IDLE = "Copy Markdown"
COPY_MARKDOWN_TEXT = "Copy Markdown"
ROOT_COPY_ARIA_LABEL = "Copy recursively all files"
ROOT_COPY_TOOLTIP = (
    "Copy recursively • Shift to copy only files in the root"
)
FOLDER_COPY_ARIA_LABEL = "Copy recursively for {path}/"
FOLDER_COPY_TOOLTIP = (
    "Copy recursively • Shift to copy only files in this folder"
)
TREE_COLLAPSE_TEXT = "Collapse"
TREE_EXPAND_TEXT = "Expand"
TREE_COLLAPSE_TOOLTIP = "Collapse all folders"
TREE_EXPAND_TOOLTIP = "Expand all folders"
SHA_LABEL = "sha256"
BYTES_LABEL = "bytes"
TYPE_LABEL = "type"
SCOPE_LABEL = "scope"
LANG_LABEL = "lang"
SHA_COPY_IDLE = "copy"
SHA_COPY_TEXT = "copy"
COLLAPSE_FILE_TOOLTIP = "Collapse file"
COLLAPSE_FILE_SYMBOL = "−"
WRAP_TEXT = "wrap"
CODE_COPY_IDLE = "copy code"
CODE_COPY_TEXT = "copy code"
MARKDOWN_COPY_IDLE = "copy markdown"
MARKDOWN_COPY_TEXT = "copy markdown"
PLACEHOLDER_NOTE = "not shown"
NO_HEAD_TEXT = "none"


_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


@lru_cache(maxsize=None)
def _read(relative):
    return (_TEMPLATES / relative).read_text(encoding="utf-8")


def _partial(template_name, **values):
    # Callers pass escaped text or raw HTML. Template substitutes once, so a
    # dollar sign in a value is not read again.
    text = _read(f"partials/{template_name}.html").rstrip("\n")
    return Template(text).substitute(values)


class HtmlRenderer(object):
    def _escape(self, value):
        return html.escape(str(value), quote=True)

    def _highlight_plain(self, text):
        if text.endswith("\r\n"):
            text = text[:-2]
        elif text.endswith("\n"):
            text = text[:-1]
        if not text:
            return ""
        return "".join(
            f'<span class="line">{html.escape(line)}</span>'
            for line in text.split("\n")
        )

    def _section_id(self, rel):
        digest = hashlib.sha256(
            rel.encode("utf-8", "surrogateescape")
        ).hexdigest()[:8]
        slug = re.sub(r"[^a-z0-9]+", "-", rel.lower()).strip("-") or "file"
        return f"file-{slug}-{digest}"

    def _header_line(self, generation):
        parts = [
            "format=2",
            f"head={generation.head}",
            f"generated={generation.generated}",
            f"files={generation.file_count}",
        ]
        if generation.excludes:
            parts.append(
                "excludes="
                + ",".join(quote(item, safe="") for item in generation.excludes)
            )
        if generation.exclude_paths:
            parts.append(
                "exclude_paths="
                + ",".join(
                    quote(item, safe="") for item in generation.exclude_paths
                )
            )
        return "<!-- overview " + " ".join(parts) + " -->"

    def _metadata_attrs(self, metadata):
        parts = [
            f'data-sha256="{self._escape(metadata.sha256)}"',
            f'data-bytes="{self._escape(metadata.size)}"',
            f'data-type="{self._escape(metadata.kind)}"',
            f'data-scope="{self._escape(metadata.scope)}"',
        ]
        if metadata.gitlink:
            parts.append(f'data-gitlink="{self._escape(metadata.gitlink)}"')
        return " ".join(parts)

    def _copy_button(self, label, title):
        return _partial(
            "copy-button",
            idle=self._escape(COPY_MARKDOWN_IDLE),
            label=self._escape(label),
            title=self._escape(title),
            text=self._escape(COPY_MARKDOWN_TEXT),
        )

    def root_copy(self):
        return self._copy_button(ROOT_COPY_ARIA_LABEL, ROOT_COPY_TOOLTIP)

    def section(self, source, highlighted, language):
        section_id = self._section_id(source.path)
        display = self._escape(source.path)
        metadata = self._metadata_attrs(source.metadata)
        badges = _partial(
            "badges",
            sha=self._escape(source.metadata.sha256),
            sha_short=self._escape(source.metadata.sha256[:12]),
            bytes=self._escape(source.metadata.size),
            type=self._escape(source.metadata.kind),
            scope=self._escape(source.metadata.scope),
            language=self._escape(language),
            sha_label=self._escape(SHA_LABEL),
            bytes_label=self._escape(BYTES_LABEL),
            type_label=self._escape(TYPE_LABEL),
            scope_label=self._escape(SCOPE_LABEL),
            language_label=self._escape(LANG_LABEL),
            sha_copy_idle=self._escape(SHA_COPY_IDLE),
            sha_copy_text=self._escape(SHA_COPY_TEXT),
        )
        head = _partial(
            "file-head",
            section_id=section_id,
            display=display,
            badges=badges,
            collapse_title=self._escape(COLLAPSE_FILE_TOOLTIP),
            collapse_symbol=self._escape(COLLAPSE_FILE_SYMBOL),
        )
        if source.placeholder:
            body = _partial(
                "placeholder",
                note=self._escape(source.note or PLACEHOLDER_NOTE),
            )
        else:
            code = (
                highlighted
                if highlighted is not None
                else self._highlight_plain(source.text or "")
            )
            body = _partial(
                "code-block",
                language=self._escape(language),
                code=code,
                wrap_text=self._escape(WRAP_TEXT),
                code_copy_idle=self._escape(CODE_COPY_IDLE),
                code_copy_text=self._escape(CODE_COPY_TEXT),
                markdown_copy_idle=self._escape(MARKDOWN_COPY_IDLE),
                markdown_copy_text=self._escape(MARKDOWN_COPY_TEXT),
            )
        return _partial(
            "section",
            section_id=section_id,
            display=display,
            metadata=metadata,
            head=head,
            body=body,
        )

    def tree(self, tree):
        def walk(node, prefix):
            entries = sorted(
                node.children.values(),
                key=lambda child: (
                    child.is_file,
                    child.name.casefold(),
                    child.name,
                ),
            )
            chunks = []
            for child in entries:
                rel = prefix + child.name
                if child.is_file:
                    chunks.append(
                        _partial(
                            "tree-file",
                            path=self._escape(rel),
                            section_id=self._section_id(rel),
                            name=self._escape(child.name),
                        )
                    )
                else:
                    chunks.append(
                        _partial(
                            "tree-directory",
                            path=self._escape(rel),
                            name=self._escape(child.name),
                            copy_button=self._copy_button(
                                FOLDER_COPY_ARIA_LABEL.format(path=rel),
                                FOLDER_COPY_TOOLTIP,
                            ),
                            children=walk(child, rel + "/"),
                        )
                    )
            return "".join(chunks)

        return f'<ul>{walk(tree.root, "")}</ul>'

    def render(self, document):
        sections = [
            document.sections[rel].raw
            for rel in document.tree.ordered_paths()
        ]
        placeholders = sum(
            1
            for section in document.sections.values()
            if section.metadata.kind
            not in ("text", "symlink")
        )
        text_count = len(document.sections) - placeholders
        head = document.generation.head
        head_short = head[:12] if head and head != "none" else NO_HEAD_TEXT
        replacements = {
            "%%OVERVIEW_TITLE%%": self._escape(document.name),
            "%%OVERVIEW_HEADER%%": self._header_line(document.generation),
            "%%OVERVIEW_ROOT_COPY%%": self.root_copy(),
            "%%OVERVIEW_TREE_COLLAPSE_TEXT%%": self._escape(TREE_COLLAPSE_TEXT),
            "%%OVERVIEW_TREE_EXPAND_TEXT%%": self._escape(TREE_EXPAND_TEXT),
            "%%OVERVIEW_TREE_COLLAPSE_TOOLTIP%%": self._escape(
                TREE_COLLAPSE_TOOLTIP
            ),
            "%%OVERVIEW_TREE_EXPAND_TOOLTIP%%": self._escape(
                TREE_EXPAND_TOOLTIP
            ),
            "%%OVERVIEW_TREE%%": self.tree(document.tree),
            "%%OVERVIEW_SECTIONS%%": "\n".join(sections),
            "%%OVERVIEW_FILES%%": str(document.generation.file_count),
            "%%OVERVIEW_TEXT%%": str(text_count),
            "%%OVERVIEW_PLACEHOLDERS%%": str(placeholders),
            "%%OVERVIEW_HEAD%%": self._escape(document.generation.head),
            "%%OVERVIEW_HEAD_SHORT%%": self._escape(head_short),
            "%%OVERVIEW_GENERATED%%": self._escape(
                document.generation.generated
            ),
        }
        return re.sub(
            r"%%OVERVIEW_[A-Z_]+%%",
            lambda match: replacements.get(match.group(0), match.group(0)),
            _read("overview.html"),
        )
