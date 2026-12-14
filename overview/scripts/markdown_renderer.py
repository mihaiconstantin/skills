"""Compose the Markdown overview document.

The module contains headers, metadata comments, fenced sections, and tree text.
It does not read repository data, run git, parse overview files, or invoke the
syntax highlighter.
"""

import re
from urllib.parse import quote


class MarkdownRenderer(object):
    _path_code = None

    def _metadata_line(self, metadata):
        parts = [
            f"sha256={metadata.sha256}",
            f"bytes={metadata.size}",
            f"type={metadata.kind}",
        ]
        if metadata.gitlink:
            parts.append(f"gitlink={metadata.gitlink}")
        parts.append(f"scope={metadata.scope}")
        return "<!-- " + " ".join(parts) + " -->"

    def note_line(self, source):
        if source.placeholder:
            return f"<!-- {source.note} -->"
        return None

    def _code_span(self, text):
        longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
        ticks = "`" * (longest + 1)
        if (
            text.startswith("`")
            or text.endswith("`")
            or text.startswith(" ")
            or text.endswith(" ")
        ):
            return f"{ticks} {text} {ticks}"
        return f"{ticks}{text}{ticks}"

    def _tree_sort_key(self, node):
        return (node.is_file, node.name.casefold(), node.name)

    def _append_tree(self, lines, node, prefix):
        entries = sorted(node.children.values(), key=self._tree_sort_key)
        for index, child in enumerate(entries):
            last = index == len(entries) - 1
            lines.append(
                f"{prefix}{'└── ' if last else '├── '}"
                f"{self._path_code.display(child.name)}"
                f"{'' if child.is_file else '/'}"
            )
            if child.children:
                self._append_tree(
                    lines,
                    child,
                    prefix + ("    " if last else "│   "),
                )

    def _tree_text(self, tree):
        lines = ["."]
        self._append_tree(lines, tree.root, "")
        return "\n".join(lines)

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

    def section(self, source, language):
        display = self._path_code.display(source.path)
        heading = f"## {self._code_span(display)}"
        meta = self._metadata_line(source.metadata)
        note = self.note_line(source)
        if source.placeholder:
            return f"{heading}\n{meta}\n\n{note}"
        body = source.text or ""
        if body and not body.endswith("\n"):
            body += "\n"
        longest = max((len(run) for run in re.findall(r"`+", body)), default=0)
        ticks = "`" * max(3, longest + 1)
        return f"{heading}\n{meta}\n\n{ticks}{language}\n{body}{ticks}"

    def render(self, document):
        sections = [
            document.sections[rel].raw
            for rel in document.tree.ordered_paths()
        ]
        prefix = (
            f"# Project - {document.name}\n"
            f"{self._header_line(document.generation)}\n\n"
            f"## Project Structure\n\n"
            f"```text\n{self._tree_text(document.tree)}\n```"
        )
        return "\n\n\n".join([prefix] + sections) + "\n"

    def __init__(self, path_code):
        self._path_code = path_code
