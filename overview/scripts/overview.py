#!/usr/bin/env python3
"""Write, check, or update a repository overview."""

import argparse
import fnmatch
import hashlib
import html
import json
import os
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol
from urllib.parse import quote, unquote


TYPES = {"text", "binary", "symlink", "directory", "submodule", "missing", "unreadable"}
SCOPES = {"tracked", "untracked", "ignored"}

LANGUAGES = {
    ".astro": "astro",
    ".bash": "bash",
    ".bat": "batch",
    ".c": "c",
    ".cc": "cpp",
    ".cfg": "ini",
    ".clj": "clojure",
    ".cljs": "clojure",
    ".cmake": "cmake",
    ".conf": "ini",
    ".cpp": "cpp",
    ".cs": "csharp",
    ".css": "css",
    ".csv": "csv",
    ".cxx": "cpp",
    ".dart": "dart",
    ".diff": "diff",
    ".elm": "elm",
    ".erl": "erlang",
    ".ex": "elixir",
    ".exs": "elixir",
    ".fish": "fish",
    ".fs": "fsharp",
    ".go": "go",
    ".gql": "graphql",
    ".gradle": "groovy",
    ".graphql": "graphql",
    ".groovy": "groovy",
    ".h": "c",
    ".hcl": "hcl",
    ".hh": "cpp",
    ".hpp": "cpp",
    ".hs": "haskell",
    ".htm": "html",
    ".html": "html",
    ".ini": "ini",
    ".ipynb": "json",
    ".java": "java",
    ".jl": "julia",
    ".js": "javascript",
    ".json": "json",
    ".json5": "json",
    ".jsonc": "json",
    ".jsx": "jsx",
    ".kt": "kotlin",
    ".kts": "kotlin",
    ".less": "less",
    ".lua": "lua",
    ".m": "objective-c",
    ".map": "json",
    ".md": "markdown",
    ".mdx": "mdx",
    ".mjs": "javascript",
    ".mk": "make",
    ".ml": "ocaml",
    ".mts": "typescript",
    ".nim": "nim",
    ".nix": "nix",
    ".php": "php",
    ".pl": "perl",
    ".pm": "perl",
    ".proto": "protobuf",
    ".ps1": "powershell",
    ".py": "python",
    ".pyi": "python",
    ".r": "r",
    ".rb": "ruby",
    ".rs": "rust",
    ".rst": "rst",
    ".sass": "sass",
    ".scala": "scala",
    ".scss": "scss",
    ".sh": "bash",
    ".sql": "sql",
    ".svelte": "svelte",
    ".svg": "xml",
    ".swift": "swift",
    ".tex": "latex",
    ".tf": "hcl",
    ".tfvars": "hcl",
    ".toml": "toml",
    ".ts": "typescript",
    ".tsv": "tsv",
    ".tsx": "tsx",
    ".txt": "text",
    ".v": "verilog",
    ".vue": "vue",
    ".xml": "xml",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".zig": "zig",
    ".zsh": "bash",
}

NAME_LANGUAGES = {
    "CMakeLists.txt": "cmake",
    "Cargo.lock": "toml",
    "Dockerfile": "dockerfile",
    "Gemfile": "ruby",
    "GNUmakefile": "make",
    "Makefile": "make",
    "Rakefile": "ruby",
    ".dockerignore": "gitignore",
    ".editorconfig": "ini",
    ".env": "dotenv",
    ".gitattributes": "gitattributes",
    ".gitignore": "gitignore",
    ".gitmodules": "ini",
    ".npmrc": "ini",
    ".prettierignore": "gitignore",
    ".yarnrc": "ini",
}


class Options(object):
    root = None
    output = None
    mode = "md"
    operation = "write"
    only = None
    pick = None
    include_untracked = None
    include_ignored = None
    excludes = None
    exclude_paths = None

    def __init__(
        self,
        root,
        output,
        mode,
        operation,
        only,
        pick,
        include_untracked,
        include_ignored,
        excludes,
        exclude_paths,
    ):
        self.root = root
        self.output = output
        self.mode = mode
        self.operation = operation
        self.only = only
        self.pick = pick
        self.include_untracked = include_untracked
        self.include_ignored = include_ignored
        self.excludes = excludes
        self.exclude_paths = exclude_paths


class CommandLine(object):
    _argv = None
    _parser = None

    def _build_parser(self):
        parser = argparse.ArgumentParser(
            description="Write, check, or update a repository overview."
        )
        parser.add_argument(
            "--root",
            metavar="PATH",
            help="repository root (default: the current repository)",
        )
        parser.add_argument(
            "--output",
            metavar="PATH",
            help="overview file (required unless --list-untracked)",
        )
        parser.add_argument(
            "--mode",
            default="md",
            metavar="MODE",
            help="output mode (default: md)",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="rewrite an existing overview from scratch",
        )
        parser.add_argument(
            "--check",
            action="store_true",
            help="report stale, added, and removed sections without writing",
        )
        parser.add_argument(
            "--update",
            action="store_true",
            help="update only stale, added, and removed sections",
        )
        parser.add_argument(
            "--only",
            action="append",
            default=[],
            metavar="PATH",
            help="limit --check or --update to one section (repeatable)",
        )
        parser.add_argument(
            "--list-untracked",
            action="store_true",
            help="print index<TAB>path for untracked, non-ignored files and exit",
        )
        parser.add_argument(
            "--pick",
            metavar="LIST",
            help='untracked indices from --list-untracked, for example "1,3-5,9"',
        )
        parser.add_argument(
            "--include-untracked",
            action="append",
            default=[],
            metavar="PATH",
            help="add an untracked file by path (repeatable)",
        )
        parser.add_argument(
            "--include-ignored",
            action="append",
            default=[],
            metavar="PATHSPEC",
            help="add ignored files matching a pathspec (repeatable)",
        )
        parser.add_argument(
            "--exclude",
            action="append",
            default=[],
            metavar="GLOB",
            help="skip scope paths matching a glob (repeatable)",
        )
        parser.add_argument(
            "--exclude-path",
            action="append",
            default=[],
            metavar="PATH",
            help="skip one exact repository-relative path (repeatable)",
        )
        return parser

    def _validate(self, parser, args):
        if args.check and args.update:
            parser.error("use either --check or --update")
        if args.only and not (args.check or args.update):
            parser.error("--only requires --check or --update")
        if args.list_untracked and (args.check or args.update):
            parser.error("--list-untracked cannot be combined with --check or --update")
        if args.list_untracked and args.force:
            parser.error("--list-untracked cannot be combined with --force")
        if args.force and (args.check or args.update):
            parser.error("--force cannot be combined with --check or --update")
        if args.only and (
            args.pick
            or args.include_untracked
            or args.include_ignored
            or args.exclude
            or args.exclude_path
        ):
            parser.error("--only cannot change scope; run a full update")
        if not args.output and not args.list_untracked:
            parser.error("--output is required for write, check, or update")

    def __init__(self, argv):
        self._argv = list(argv)
        self._parser = self._build_parser()

    def parse(self):
        args = self._parser.parse_args(self._argv)
        self._validate(self._parser, args)

        if args.list_untracked:
            operation = "list"
        elif args.check:
            operation = "check"
        elif args.update:
            operation = "update"
        elif args.force:
            operation = "force"
        else:
            operation = "write"

        return Options(
            args.root,
            args.output,
            args.mode,
            operation,
            list(args.only),
            args.pick,
            list(args.include_untracked),
            list(args.include_ignored),
            list(args.exclude),
            list(args.exclude_path),
        )


class GitRepository(object):
    root = None

    def _run(self, *arguments):
        result = subprocess.run(
            ["git", "-C", str(self.root), *arguments],
            capture_output=True,
        )
        if result.returncode != 0:
            message = result.stderr.decode("utf-8", "replace").strip()
            raise SystemExit(message or "git failed")
        return result.stdout

    def _optional_bytes(self, *arguments):
        result = subprocess.run(
            ["git", "-C", str(self.root), *arguments],
            capture_output=True,
        )
        if result.returncode != 0:
            return None
        return result.stdout

    def _optional(self, *arguments):
        data = self._optional_bytes(*arguments)
        if data is None:
            return None
        return data.decode("utf-8", "surrogateescape").rstrip("\n")

    def _paths(self, *arguments):
        return [
            chunk.decode("utf-8", "surrogateescape")
            for chunk in self._run(*arguments).split(b"\0")
            if chunk
        ]

    def _resolve_root(self, explicit):
        start = Path(explicit).expanduser().resolve() if explicit else Path.cwd()
        if not start.is_dir():
            raise SystemExit(f"not a directory: {start}")

        top = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
            capture_output=True,
        )
        if top.returncode == 0:
            return Path(
                top.stdout.decode("utf-8", "surrogateescape").rstrip("\n")
            ).resolve()

        git_dir = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "--absolute-git-dir"],
            capture_output=True,
        )
        if git_dir.returncode != 0:
            git_dir = subprocess.run(
                ["git", "-C", str(start), "rev-parse", "--git-dir"],
                capture_output=True,
            )
            if git_dir.returncode == 0:
                path = Path(
                    git_dir.stdout.decode(
                        "utf-8", "surrogateescape"
                    ).rstrip("\n")
                )
                if not path.is_absolute():
                    path = start / path
                git_dir_value = str(path.resolve())
            else:
                git_dir_value = None
        else:
            git_dir_value = git_dir.stdout.decode(
                "utf-8", "surrogateescape"
            ).rstrip("\n")

        bare = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "--is-bare-repository"],
            capture_output=True,
        )
        if (
            git_dir_value is not None
            and bare.returncode == 0
            and bare.stdout.decode("utf-8", "replace").rstrip("\n") == "true"
        ):
            return Path(git_dir_value).resolve()

        raise SystemExit(f"not a git repository: {start}")

    def __init__(self, explicit_root):
        self.root = self._resolve_root(explicit_root)

    def head(self):
        return self._optional("rev-parse", "HEAD")

    def is_bare(self):
        return self._optional("rev-parse", "--is-bare-repository") == "true"

    def index_entries(self):
        entries = {}
        for chunk in self._run("ls-files", "-s", "-z").split(b"\0"):
            if not chunk:
                continue
            meta, separator, path = chunk.partition(b"\t")
            if not separator:
                continue
            fields = meta.split(b" ")
            if len(fields) < 2:
                continue
            mode = fields[0].decode("ascii", "replace")
            oid = fields[1].decode("ascii", "replace")
            rel = path.decode("utf-8", "surrogateescape")
            entries.setdefault(rel, (mode, oid))
        return entries

    def tree_entries(self):
        data = self._optional_bytes("ls-tree", "-r", "-z", "HEAD")
        if data is None:
            return {}
        entries = {}
        for chunk in data.split(b"\0"):
            if not chunk:
                continue
            meta, separator, path = chunk.partition(b"\t")
            if not separator:
                continue
            fields = meta.split(b" ")
            if len(fields) < 3:
                continue
            mode = fields[0].decode("ascii", "replace")
            oid = fields[2].decode("ascii", "replace")
            rel = path.decode("utf-8", "surrogateescape")
            entries[rel] = (mode, oid)
        return entries

    def untracked_paths(self):
        return self._paths(
            "ls-files", "-z", "--others", "--exclude-standard"
        )

    def ignored_paths(self, pathspec):
        return self._paths(
            "ls-files",
            "-z",
            "--others",
            "--ignored",
            "--exclude-standard",
            "--",
            pathspec,
        )

    def is_ignored(self, rel):
        result = subprocess.run(
            ["git", "-C", str(self.root), "check-ignore", "-q", "--", rel],
            capture_output=True,
        )
        return result.returncode == 0

    def blob(self, rel):
        for spec in (f":{rel}", f"HEAD:{rel}"):
            result = subprocess.run(
                ["git", "-C", str(self.root), "cat-file", "blob", spec],
                capture_output=True,
            )
            if result.returncode == 0:
                return result.stdout
        return None


class PathCode(object):
    def display(self, rel):
        return (
            rel.replace("\\", "\\\\")
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
        )

    def unescape(self, rel):
        result = []
        index = 0
        while index < len(rel):
            char = rel[index]
            if char == "\\" and index + 1 < len(rel):
                following = rel[index + 1]
                if following == "\\":
                    result.append("\\")
                elif following == "n":
                    result.append("\n")
                elif following == "r":
                    result.append("\r")
                elif following == "t":
                    result.append("\t")
                else:
                    result.append("\\")
                    result.append(following)
                index += 2
            else:
                result.append(char)
                index += 1
        return "".join(result)

    def normalize(self, rel):
        if os.name == "nt":
            rel = rel.replace("\\", "/")
        while rel.startswith("./"):
            rel = rel[2:]
        if not rel or rel.startswith("/"):
            return ""
        if ".." in Path(rel).parts:
            return ""
        cleaned = posixpath.normpath(rel)
        if cleaned == ".":
            return ""
        return cleaned.rstrip("/")


class PathFilter(object):
    _repository = None
    _path_code = None
    _cli_globs = None
    _cli_paths = None
    _stored_globs = None
    _stored_paths = None
    _exact_set = None
    globs = None
    header_exact_paths = None
    exact_paths = None
    output_path = None
    output_relative = None

    def _canonical_globs(self, items):
        return sorted({item for item in items if item})

    def _canonical_paths(self, items):
        result = set()
        for item in items:
            rel = self.clean_argument(item)
            if not rel:
                raise SystemExit(
                    f"expected a repository-relative exact exclusion path: {item}"
                )
            result.add(rel)
        return sorted(result)

    def _resolve_output(self, value):
        if not value:
            return
        output = Path(value).expanduser().resolve()
        try:
            relative = output.relative_to(self._repository.root).as_posix()
        except ValueError:
            relative = None
        if any(part.lower() == ".git" for part in output.parts):
            raise SystemExit(f"refusing to write inside a .git directory: {output}")
        if output.exists() and not output.is_file():
            raise SystemExit(f"output is not a regular file: {output}")
        self.output_path = output
        self.output_relative = relative

    def _recompute(self):
        self.globs = self._canonical_globs(
            self._stored_globs + self._cli_globs
        )
        header_paths = self._canonical_paths(
            self._stored_paths + self._cli_paths
        )
        exact_paths = list(header_paths)
        if self.output_relative:
            exact_paths = self._canonical_paths(
                exact_paths + [self.output_relative]
            )
        self.header_exact_paths = header_paths
        self.exact_paths = exact_paths
        self._exact_set = set(exact_paths)

    def __init__(self, repository, options, path_code):
        self._repository = repository
        self._path_code = path_code
        self._cli_globs = self._canonical_globs(options.excludes)
        self._cli_paths = self._canonical_paths(options.exclude_paths)
        self._stored_globs = []
        self._stored_paths = []
        self.globs = []
        self.header_exact_paths = []
        self.exact_paths = []
        self._exact_set = set()
        self.output_path = None
        self.output_relative = None
        self._resolve_output(options.output)
        self._recompute()

    def set_stored(self, globs, paths):
        self._stored_globs = self._canonical_globs(globs)
        self._stored_paths = self._canonical_paths(paths)
        self._recompute()

    def exclusions_changed(self):
        return (
            self._canonical_globs(self._stored_globs + self._cli_globs)
            != self._canonical_globs(self._stored_globs)
            or self._canonical_paths(self._stored_paths + self._cli_paths)
            != self._canonical_paths(self._stored_paths)
        )

    def allows(self, rel):
        return rel not in self._exact_set and not any(
            fnmatch.fnmatch(rel, pattern) for pattern in self.globs
        )

    def clean_argument(self, item):
        if Path(item).is_absolute():
            return ""
        return self._path_code.normalize(item)


class ScopeResolver(object):
    _repository = None
    _path_filter = None
    _path_code = None

    def _clean_file(self, item):
        rel = self._path_filter.clean_argument(item)
        if not rel:
            raise SystemExit(f"expected a repository-relative path: {item}")
        path = self._repository.root / rel
        if not path.exists() and not path.is_symlink():
            raise SystemExit(f"no such file: {item}")
        if path.is_dir() and not path.is_symlink():
            raise SystemExit(f"expected a file: {item}")
        return rel

    def __init__(self, repository, path_filter, path_code):
        self._repository = repository
        self._path_filter = path_filter
        self._path_code = path_code

    def tracked_paths(self, entries):
        return [
            rel for rel in entries if self._path_filter.allows(rel)
        ]

    def untracked_paths(self):
        if self._repository.is_bare():
            return []
        return sorted(
            {
                rel
                for rel in self._repository.untracked_paths()
                if self._path_filter.allows(rel)
            }
        )

    def include_untracked(self, item):
        return self._clean_file(item)

    def include_ignored(self, pathspec):
        matches = self._repository.ignored_paths(pathspec)
        if not matches:
            raise SystemExit(f"no ignored files match: {pathspec}")
        return matches

    def scope_for(self, rel, tracked):
        if rel in tracked:
            return "tracked"
        if self._repository.is_ignored(rel):
            return "ignored"
        return "untracked"


class FileMetadata(object):
    sha256 = None
    size = None
    kind = None
    scope = None
    gitlink = None

    def __init__(self, sha256, size, kind, scope, gitlink=None):
        self.sha256 = sha256
        self.size = size
        self.kind = kind
        self.scope = scope
        self.gitlink = gitlink


class SourceFile(object):
    path = None
    scope = None
    raw = None
    text = None
    note = None
    placeholder = False
    kind = None
    gitlink = None
    metadata = None

    def __init__(
        self,
        path,
        scope,
        raw,
        text,
        note,
        placeholder,
        kind,
        gitlink,
        metadata,
    ):
        self.path = path
        self.scope = scope
        self.raw = raw
        self.text = text
        self.note = note
        self.placeholder = placeholder
        self.kind = kind
        self.gitlink = gitlink
        self.metadata = metadata


class SourceCollector(object):
    _repository = None

    def _human_size(self, size):
        if size < 1024:
            return f"{size} B"
        for unit in ("KB", "MB", "GB", "TB"):
            size /= 1024
            if size < 1024 or unit == "TB":
                return f"{size:.1f} {unit}"

    def _metadata(self, raw, kind, scope, gitlink=None):
        sha256 = hashlib.sha256(raw).hexdigest() if raw is not None else "-"
        size = str(len(raw)) if raw is not None else "-"
        return FileMetadata(sha256, size, kind, scope, gitlink)

    def _from_raw(self, path, scope, raw, mode):
        if mode == "120000":
            text = raw.decode("utf-8", "surrogateescape")
            return SourceFile(
                path,
                scope,
                raw,
                text,
                None,
                False,
                "symlink",
                None,
                self._metadata(raw, "symlink", scope),
            )
        if b"\0" in raw:
            note = f"binary, not shown: {self._human_size(len(raw))}"
            return SourceFile(
                path,
                scope,
                raw,
                None,
                note,
                True,
                "binary",
                None,
                self._metadata(raw, "binary", scope),
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            note = f"binary, not UTF-8, not shown: {self._human_size(len(raw))}"
            return SourceFile(
                path,
                scope,
                raw,
                None,
                note,
                True,
                "binary",
                None,
                self._metadata(raw, "binary", scope),
            )
        return SourceFile(
            path,
            scope,
            raw,
            text,
            None,
            False,
            "text",
            None,
            self._metadata(raw, "text", scope),
        )

    def __init__(self, repository):
        self._repository = repository

    def read(self, rel, scope, entries):
        path = self._repository.root / rel
        mode, oid = entries.get(rel, (None, None))

        if path.is_symlink():
            target = os.readlink(path)
            return SourceFile(
                rel,
                scope,
                os.fsencode(target),
                target,
                None,
                False,
                "symlink",
                None,
                self._metadata(os.fsencode(target), "symlink", scope),
            )

        if mode == "160000":
            note = "directory or submodule, not shown"
            return SourceFile(
                rel,
                scope,
                None,
                None,
                note,
                True,
                "submodule",
                oid,
                self._metadata(None, "submodule", scope, oid),
            )

        error = None
        if path.is_file():
            try:
                raw = path.read_bytes()
            except OSError as exc:
                error = exc
            else:
                return self._from_raw(rel, scope, raw, mode)

        data = self._repository.blob(rel)
        if data is not None:
            return self._from_raw(rel, scope, data, mode)

        if error is not None:
            note = f"unreadable: {error.strerror or error}"
            return SourceFile(
                rel,
                scope,
                None,
                None,
                note,
                True,
                "unreadable",
                None,
                self._metadata(None, "unreadable", scope),
            )

        if path.is_dir():
            note = "directory or submodule, not shown"
            return SourceFile(
                rel,
                scope,
                None,
                None,
                note,
                True,
                "directory",
                None,
                self._metadata(None, "directory", scope),
            )

        note = "missing or not a regular file, not shown"
        return SourceFile(
            rel,
            scope,
            None,
            None,
            note,
            True,
            "missing",
            None,
            self._metadata(None, "missing", scope),
        )


class TreeNode(object):
    name = None
    children = None
    is_file = False

    def __init__(self, name, children, is_file):
        self.name = name
        self.children = children
        self.is_file = is_file


class DirectoryTree(object):
    _paths = None
    root = None

    def _build(self):
        root = TreeNode(".", {}, False)
        for rel in self._paths:
            node = root
            for part in rel.split("/"):
                child = node.children.get(part)
                if child is None:
                    child = TreeNode(part, {}, False)
                    node.children[part] = child
                node = child
            node.is_file = True
        return root

    def _sort_key(self, node):
        return (node.is_file, node.name.casefold(), node.name)

    def _walk(self, node, prefix, ordered):
        for child in sorted(node.children.values(), key=self._sort_key):
            full = prefix + child.name
            if child.is_file:
                ordered.append(full)
            if child.children:
                self._walk(child, full + "/", ordered)

    def __init__(self, paths):
        self._paths = list(paths)
        self.root = self._build()

    def ordered_paths(self):
        ordered = []
        self._walk(self.root, "", ordered)
        return ordered


class Section(object):
    path = None
    metadata = None
    raw = None
    display = None
    note = None

    def __init__(self, path, metadata, raw, display, note):
        self.path = path
        self.metadata = metadata
        self.raw = raw
        self.display = display
        self.note = note


class Generation(object):
    head = None
    generated = None
    file_count = 0
    excludes = None
    exclude_paths = None

    def __init__(self, head, generated, file_count, excludes, exclude_paths):
        self.head = head
        self.generated = generated
        self.file_count = file_count
        self.excludes = excludes
        self.exclude_paths = exclude_paths


class OverviewDocument(object):
    name = None
    generation = None
    tree = None
    sections = None

    def __init__(self, name, generation, tree, sections):
        self.name = name
        self.generation = generation
        self.tree = tree
        self.sections = sections


class OverviewFormat(Protocol):
    def parse(self, text: str) -> OverviewDocument:
        ...

    def read_generation(self, text: str) -> Generation:
        ...

    def make_section(self, source: SourceFile) -> Section:
        ...

    def make_sections(self, sources: list[SourceFile]) -> dict[str, Section]:
        ...

    def matches(self, section: Section, source: SourceFile) -> bool:
        ...

    def render(self, document: OverviewDocument) -> str:
        ...

    def decode_path(self, display: str) -> str:
        ...


class MarkdownFormat(object):
    _path_code = None

    def _language_for(self, path, body):
        if path.name in NAME_LANGUAGES:
            return NAME_LANGUAGES[path.name]
        if path.suffix.lower() in LANGUAGES:
            return LANGUAGES[path.suffix.lower()]
        line = body.split("\n", 1)[0].lower()
        if line.startswith("#!"):
            for token, language in (
                ("python", "python"),
                ("node", "javascript"),
                ("deno", "typescript"),
                ("bun", "typescript"),
                ("bash", "bash"),
                ("zsh", "bash"),
                ("sh", "bash"),
                ("perl", "perl"),
                ("ruby", "ruby"),
                ("pwsh", "powershell"),
            ):
                if token in line:
                    return language
        return "text"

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

    def _note_line(self, source):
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

    def _decode_code_span(self, text):
        ticks = len(text) - len(text.lstrip("`"))
        if ticks == 0 or not text.endswith("`" * ticks):
            return text
        content = text[ticks:-ticks]
        if content.startswith(" ") and content.endswith(" ") and content.strip():
            content = content[1:-1]
        return content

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

    def _parse_header(self, line):
        prefix = "<!-- overview "
        suffix = " -->"
        if not line.startswith(prefix) or not line.endswith(suffix):
            raise ValueError("missing overview header")
        body = line[len(prefix):-len(suffix)]
        fields = {}
        for token in body.split(" "):
            key, separator, value = token.partition("=")
            if not separator or not key or key in fields:
                raise ValueError("bad overview header")
            fields[key] = value
        if fields.get("format") != "2":
            raise ValueError("unsupported overview format")
        if (
            "files" not in fields
            or "head" not in fields
            or "generated" not in fields
        ):
            raise ValueError("incomplete overview header")
        return fields

    def _decode_excludes(self, value):
        if not value:
            return []
        return [unquote(item) for item in value.split(",")]

    def _generation_from_header(self, line):
        fields = self._parse_header(line)
        return Generation(
            fields["head"],
            fields["generated"],
            int(fields["files"]),
            self._decode_excludes(fields.get("excludes", "")),
            self._decode_excludes(fields.get("exclude_paths", "")),
        )

    def _parse_metadata(self, line):
        prefix = "<!-- "
        suffix = " -->"
        if not line.startswith(prefix) or not line.endswith(suffix):
            raise ValueError("missing section metadata")
        body = line[len(prefix):-len(suffix)]
        fields = {}
        for token in body.split(" "):
            key, separator, value = token.partition("=")
            if not separator or not key or key in fields:
                raise ValueError("bad section metadata")
            fields[key] = value
        for key in ("sha256", "bytes", "type", "scope"):
            if key not in fields:
                raise ValueError("incomplete section metadata")
        if fields["type"] not in TYPES:
            raise ValueError("unknown section type")
        if fields["scope"] not in SCOPES:
            raise ValueError("unknown section scope")
        if fields["sha256"] != "-" and not re.fullmatch(
            r"[0-9a-f]{64}", fields["sha256"]
        ):
            raise ValueError("bad section hash")
        if fields["bytes"] != "-" and not fields["bytes"].isdigit():
            raise ValueError("bad section size")
        return FileMetadata(
            fields["sha256"],
            fields["bytes"],
            fields["type"],
            fields["scope"],
            fields.get("gitlink"),
        )

    def _parse_overview(self, text):
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        if len(lines) < 8:
            raise ValueError("overview is too short")
        if not lines[0].startswith("# Project - "):
            raise ValueError("missing project title")
        name = lines[0][len("# Project - "):]
        generation = self._generation_from_header(lines[1])
        if (
            lines[2] != ""
            or lines[3] != "## Project Structure"
            or lines[4] != ""
        ):
            raise ValueError("bad project structure heading")
        if lines[5] != "```text":
            raise ValueError("bad tree fence")
        try:
            tree_end = lines.index("```", 6)
        except ValueError:
            raise ValueError("unclosed tree fence")
        sections = {}
        index = tree_end + 1
        while index < len(lines):
            if lines[index] == "":
                index += 1
                continue
            if not lines[index].startswith("## "):
                raise ValueError("unexpected line after a section")
            display = self._decode_code_span(lines[index][3:])
            rel = self._path_code.unescape(display)
            if index + 2 >= len(lines):
                raise ValueError("incomplete section")
            metadata = self._parse_metadata(lines[index + 1])
            if lines[index + 2] != "":
                raise ValueError("missing blank line in section")
            raw_lines = [lines[index], lines[index + 1], lines[index + 2]]
            cursor = index + 3
            if cursor >= len(lines):
                raise ValueError("missing section body")
            note = None
            if lines[cursor].startswith("<!-- "):
                note = lines[cursor]
                raw_lines.append(lines[cursor])
                cursor += 1
            else:
                opening = re.fullmatch(r"(`+)(.*)", lines[cursor])
                if not opening:
                    raise ValueError("missing section fence")
                ticks = opening.group(1)
                raw_lines.append(lines[cursor])
                cursor += 1
                while cursor < len(lines) and lines[cursor] != ticks:
                    raw_lines.append(lines[cursor])
                    cursor += 1
                if cursor >= len(lines):
                    raise ValueError("unclosed section fence")
                raw_lines.append(lines[cursor])
                cursor += 1
            sections[rel] = Section(
                rel, metadata, "\n".join(raw_lines), display, note
            )
            index = cursor
        if generation.file_count != len(sections):
            raise ValueError("header file count does not match sections")
        return OverviewDocument(
            name, generation, DirectoryTree(sections.keys()), sections
        )

    def _section_for(self, source):
        heading = f"## {self._code_span(self._path_code.display(source.path))}"
        meta = self._metadata_line(source.metadata)
        if source.placeholder:
            return Section(
                source.path,
                source.metadata,
                f"{heading}\n{meta}\n\n<!-- {source.note} -->",
                self._path_code.display(source.path),
                self._note_line(source),
            )
        body = source.text or ""
        if body and not body.endswith("\n"):
            body += "\n"
        language = (
            "text"
            if source.kind == "symlink"
            else self._language_for(Path(source.path), body)
        )
        longest = max((len(run) for run in re.findall(r"`+", body)), default=0)
        ticks = "`" * max(3, longest + 1)
        return Section(
            source.path,
            source.metadata,
            f"{heading}\n{meta}\n\n{ticks}{language}\n{body}{ticks}",
            self._path_code.display(source.path),
            None,
        )

    def _section_matches(self, section, source):
        return (
            section.metadata.sha256 == source.metadata.sha256
            and section.metadata.size == source.metadata.size
            and section.metadata.kind == source.metadata.kind
            and section.metadata.scope == source.metadata.scope
            and section.metadata.gitlink == source.metadata.gitlink
            and section.display == self._path_code.display(source.path)
            and section.note == self._note_line(source)
        )

    def __init__(self, path_code):
        self._path_code = path_code

    def parse(self, text):
        return self._parse_overview(text)

    def read_generation(self, text):
        lines = text.split("\n", 2)
        if len(lines) < 2:
            raise ValueError("missing overview header")
        return self._generation_from_header(lines[1])

    def make_section(self, source):
        return self._section_for(source)

    def make_sections(self, sources):
        return {source.path: self.make_section(source) for source in sources}

    def matches(self, section, source):
        return self._section_matches(section, source)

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

    def decode_path(self, display):
        return self._path_code.unescape(display)


class HtmlFormat(object):
    _path_code = None
    _template_text_cache = None

    def _language_for(self, path, body):
        if path.name in NAME_LANGUAGES:
            return NAME_LANGUAGES[path.name]
        if path.suffix.lower() in LANGUAGES:
            return LANGUAGES[path.suffix.lower()]
        line = body.split("\n", 1)[0].lower()
        if line.startswith("#!"):
            for token, language in (
                ("python", "python"),
                ("node", "javascript"),
                ("deno", "typescript"),
                ("bun", "typescript"),
                ("bash", "bash"),
                ("zsh", "bash"),
                ("sh", "bash"),
                ("perl", "perl"),
                ("ruby", "ruby"),
                ("pwsh", "powershell"),
            ):
                if token in line:
                    return language
        return "text"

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

    def _shiki_results(self, sources):
        if not sources:
            return {}
        helper = Path(__file__).resolve().parent / "highlight_shiki.mjs"
        node = shutil.which("node")
        npm = shutil.which("npm")
        if not node:
            raise SystemExit(
                "html output requires Node.js 20 or newer: "
                "node not found on PATH"
            )
        if not npm:
            raise SystemExit(
                "html output requires npm to install the Shiki highlighter"
            )
        items = [
            {
                "id": source.path,
                "lang": (
                    "text"
                    if source.kind == "symlink"
                    else self._language_for(Path(source.path), source.text or "")
                ),
                "code": source.text or "",
            }
            for source in sources
        ]
        with tempfile.TemporaryDirectory(
            prefix="overview-shiki-"
        ) as modules:
            try:
                install = subprocess.run(
                    [
                        npm,
                        "install",
                        "--prefix",
                        modules,
                        "--no-save",
                        "--no-package-lock",
                        "--no-audit",
                        "--no-fund",
                        "--ignore-scripts",
                        "--loglevel=error",
                        "shiki",
                    ],
                    cwd=modules,
                    text=True,
                    capture_output=True,
                    timeout=300,
                    check=False,
                )
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                raise SystemExit(
                    "html output could not install the Shiki highlighter: "
                    f"{error}"
                )
            if install.returncode != 0:
                detail = (install.stderr or install.stdout).strip()
                if not detail:
                    detail = f"npm exited {install.returncode}"
                raise SystemExit(
                    "html output could not install the Shiki highlighter: "
                    + detail[:1000]
                )
            try:
                completed = subprocess.run(
                    [node, str(helper), "--root", modules],
                    input=json.dumps({"items": items}, ensure_ascii=False),
                    text=True,
                    capture_output=True,
                    timeout=120,
                    check=False,
                )
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                raise SystemExit(f"html output highlighting failed: {error}")
            if completed.returncode != 0:
                lines = (completed.stderr or "").strip().splitlines()
                reason = (
                    lines[0] if lines else f"helper exited {completed.returncode}"
                )
                raise SystemExit(f"html output highlighting failed: {reason}")
            try:
                payload = json.loads(completed.stdout)
            except (TypeError, ValueError):
                raise SystemExit(
                    "html output highlighting failed: invalid helper output"
                )
            results = (
                payload.get("results") if isinstance(payload, dict) else None
            )
            if not isinstance(results, dict):
                raise SystemExit(
                    "html output highlighting failed: invalid helper output"
                )
            return {
                key: value
                for key, value in results.items()
                if isinstance(key, str) and isinstance(value, str)
            }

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

    def _parse_header(self, text):
        match = re.search(r"<!-- overview (.*?) -->", text, re.S)
        if not match:
            raise ValueError("missing overview header")
        fields = {}
        for token in match.group(1).split(" "):
            key, separator, value = token.partition("=")
            if not separator or not key or key in fields:
                raise ValueError("bad overview header")
            fields[key] = value
        if fields.get("format") != "2":
            raise ValueError("unsupported overview format")
        for key in ("head", "generated", "files"):
            if key not in fields:
                raise ValueError("incomplete overview header")
        return fields

    def _decode_excludes(self, value):
        if not value:
            return []
        return [unquote(item) for item in value.split(",")]

    def _generation_from_header(self, text):
        fields = self._parse_header(text)
        try:
            count = int(fields["files"])
        except ValueError:
            raise ValueError("bad overview file count")
        return Generation(
            fields["head"],
            fields["generated"],
            count,
            self._decode_excludes(fields.get("excludes", "")),
            self._decode_excludes(fields.get("exclude_paths", "")),
        )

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

    def _section_html(self, source, highlighted=None):
        section_id = self._section_id(source.path)
        display = self._escape(source.path)
        metadata = self._metadata_attrs(source.metadata)
        language = (
            "text"
            if source.kind == "symlink"
            else self._language_for(Path(source.path), source.text or "")
        )
        badges = (
            f'<span class="badge sha"><span class="badge-label">sha256</span>'
            f'<code title="{self._escape(source.metadata.sha256)}">'
            f'{self._escape(source.metadata.sha256[:12])}</code>'
            f'<button class="copy" type="button" '
            f'data-sha="{self._escape(source.metadata.sha256)}" '
            f'data-idle="copy">copy</button></span>'
            f'<span class="badge"><span class="badge-label">bytes</span> '
            f'{self._escape(source.metadata.size)}</span>'
            f'<span class="badge"><span class="badge-label">type</span> '
            f'{self._escape(source.metadata.kind)}</span>'
            f'<span class="badge"><span class="badge-label">scope</span> '
            f'{self._escape(source.metadata.scope)}</span>'
            f'<span class="badge"><span class="badge-label">lang</span> '
            f'{self._escape(language)}</span>'
        )
        head = (
            f'<div class="file-head">'
            f'<div class="file-head-row">'
            f'<button class="file-toggle" type="button" '
            f'aria-expanded="true" aria-controls="{section_id}-body" '
            f'title="Collapse file">−</button>'
            f'<h2>{display}</h2></div>'
            f'<div class="badges">{badges}</div></div>'
        )
        if source.placeholder:
            body = (
                f'<div class="placeholder">'
                f'{self._escape(source.note or "not shown")}</div>'
            )
        else:
            code = (
                highlighted
                if highlighted is not None
                else self._highlight_plain(source.text or "")
            )
            body = (
                f'<div class="code-wrap">'
                f'<div class="code-bar"><span class="code-label">'
                f'{self._escape(language)}</span>'
                f'<span class="code-actions">'
                f'<button class="code-wrap-toggle" type="button" '
                f'aria-pressed="false">wrap</button>'
                f'<button class="code-copy" type="button" '
                f'data-copy="code" data-idle="copy code">copy code</button>'
                f'<button class="code-copy" type="button" '
                f'data-copy="markdown" data-idle="copy markdown">copy markdown</button>'
                f'</span></div>'
                f'<pre class="shiki highlight"><code>{code}</code></pre>'
                f'</div>'
            )
        return (
            f'<section class="section" id="{section_id}" '
            f'data-path="{display}" {metadata}>'
            f'{head}<div class="file-body" id="{section_id}-body">'
            f'{body}</div></section>'
        )

    def make_sections(self, sources):
        sources = list(sources)
        highlighted = self._shiki_results(
            [source for source in sources if not source.placeholder]
        )
        return {
            source.path: Section(
                source.path,
                source.metadata,
                self._section_html(source, highlighted.get(source.path)),
                source.path,
                source.note if source.placeholder else None,
            )
            for source in sources
        }

    def make_section(self, source):
        return self.make_sections([source])[source.path]

    def _tree_html(self, tree):
        def walk(node, prefix):
            entries = sorted(
                node.children.values(),
                key=lambda child: (child.is_file, child.name.casefold(), child.name),
            )
            chunks = []
            for child in entries:
                rel = prefix + child.name
                if child.is_file:
                    section_id = self._section_id(rel)
                    chunks.append(
                        f'<li class="file-item" data-path="{self._escape(rel)}">'
                        f'<a class="file-link" href="#{section_id}" '
                        f'title="{self._escape(rel)}">'
                        f'{self._escape(child.name)}</a></li>'
                    )
                else:
                    chunks.append(
                        f'<li class="dir-item"><details open>'
                        f'<summary>{self._escape(child.name)}/</summary>'
                        f'<ul>{walk(child, rel + "/")}</ul></details></li>'
                    )
            return "".join(chunks)

        return f'<ul>{walk(tree.root, "")}</ul>'

    def _template_text(self):
        if self._template_text_cache is None:
            path = (
                Path(__file__).resolve().parent.parent
                / "templates"
                / "overview.html"
            )
            self._template_text_cache = path.read_text(encoding="utf-8")
        return self._template_text_cache

    def __init__(self, path_code):
        self._path_code = path_code

    def parse(self, text):
        generation = self._generation_from_header(text)
        sections = {}
        pattern = re.compile(
            r"<section\b(?P<attrs>[^>]*)>(?P<body>.*?)</section>",
            re.S,
        )
        attr_pattern = re.compile(r'([a-zA-Z0-9_-]+)="([^"]*)"')
        for match in pattern.finditer(text):
            attrs = {
                key: html.unescape(value)
                for key, value in attr_pattern.findall(match.group("attrs"))
            }
            path = attrs.get("data-path")
            if not path:
                raise ValueError("missing section path")
            if attrs.get("data-type") not in TYPES:
                raise ValueError("unknown section type")
            if attrs.get("data-scope") not in SCOPES:
                raise ValueError("unknown section scope")
            metadata = FileMetadata(
                attrs.get("data-sha256", "-"),
                attrs.get("data-bytes", "-"),
                attrs["data-type"],
                attrs["data-scope"],
                attrs.get("data-gitlink"),
            )
            note = None
            placeholder = re.search(
                r'<div class="placeholder">(.*?)</div>',
                match.group("body"),
                re.S,
            )
            if placeholder:
                note = html.unescape(placeholder.group(1))
            sections[path] = Section(
                path,
                metadata,
                match.group(0),
                path,
                note,
            )
        if generation.file_count != len(sections):
            raise ValueError("header file count does not match sections")
        title = re.search(r"<title>Project - (.*?)</title>", text, re.S)
        name = html.unescape(title.group(1)) if title else "repository"
        return OverviewDocument(
            name,
            generation,
            DirectoryTree(sections.keys()),
            sections,
        )

    def read_generation(self, text):
        return self._generation_from_header(text)

    def matches(self, section, source):
        return (
            section.path == source.path
            and section.metadata.sha256 == source.metadata.sha256
            and section.metadata.size == source.metadata.size
            and section.metadata.kind == source.metadata.kind
            and section.metadata.scope == source.metadata.scope
            and section.metadata.gitlink == source.metadata.gitlink
            and section.note == (source.note if source.placeholder else None)
        )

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
        head_short = head[:12] if head and head != "none" else "none"
        replacements = {
            "%%OVERVIEW_TITLE%%": self._escape(document.name),
            "%%OVERVIEW_HEADER%%": self._header_line(document.generation),
            "%%OVERVIEW_TREE%%": self._tree_html(document.tree),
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
            lambda match: replacements.get(
                match.group(0), match.group(0)
            ),
            self._template_text(),
        )

    def decode_path(self, display):
        return self._path_code.unescape(html.unescape(display))


class Change(object):
    kind = None
    path = None

    def __init__(self, kind, path):
        self.kind = kind
        self.path = path


class AtomicWriter(object):
    def write(self, path, text):
        parent = path.parent
        try:
            descriptor, temporary = tempfile.mkstemp(
                prefix=f".{path.name}.", suffix=".tmp", dir=str(parent)
            )
        except OSError as error:
            raise SystemExit(f"cannot write {path}: {error.strerror or error}")
        try:
            with os.fdopen(
                descriptor,
                "w",
                encoding="utf-8",
                errors="surrogateescape",
                newline="",
            ) as handle:
                handle.write(text)
            if path.exists():
                os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
            else:
                os.chmod(temporary, 0o644)
            os.replace(temporary, path)
        except OSError as error:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise SystemExit(f"cannot write {path}: {error.strerror or error}")


class ConsoleStatus(object):
    _stream = None
    _path_code = None

    def _change_path(self, change):
        return change.path

    def _print_changes(self, changes):
        for change in sorted(changes, key=self._change_path):
            print(
                f"{change.kind} {self._path_code.display(change.path)}",
                file=self._stream,
            )

    def __init__(self, stream, path_code):
        self._stream = stream
        self._path_code = path_code

    def check(self, changes, exclusions_changed):
        if not changes and not exclusions_changed:
            print("clean", file=self._stream)
            return
        print(f"stale {len(changes)}", file=self._stream)
        self._print_changes(changes)
        if exclusions_changed:
            print("exclusions changed", file=self._stream)

    def update(self, changes, exclusions_changed):
        if not changes and not exclusions_changed:
            print("clean", file=self._stream)
            return
        added = sum(1 for change in changes if change.kind == "+")
        changed = sum(1 for change in changes if change.kind == "~")
        removed = sum(1 for change in changes if change.kind == "-")
        print(
            f"updated {len(changes)} "
            f"({added} added, {changed} changed, {removed} removed)",
            file=self._stream,
        )
        self._print_changes(changes)
        if exclusions_changed:
            print("exclusions changed", file=self._stream)

    def created(self, output, files, placeholders):
        print(
            f"wrote {output} ({files} files: "
            f"{files - placeholders} text, {placeholders} placeholder)",
            file=self._stream,
        )

    def missing(self):
        print("missing", file=self._stream)

    def untracked(self, index, rel):
        print(
            f"{index}\t{self._path_code.display(rel)}",
            file=self._stream,
        )


class OverviewService(object):
    _options = None
    _repository = None
    _path_filter = None
    _scope = None
    _collector = None
    _format = None
    _writer = None
    _status = None

    def _path_exists(self, rel):
        path = self._repository.root / rel
        return path.exists() or path.is_symlink()

    def _load_existing(self):
        output = self._path_filter.output_path
        if (
            output is None
            or not output.exists()
            or self._options.operation not in ("list", "check", "update")
        ):
            return None
        text = output.read_bytes().decode("utf-8", "surrogateescape")
        if self._options.operation == "list":
            try:
                generation = self._format.read_generation(text)
            except ValueError:
                return None
            self._path_filter.set_stored(
                generation.excludes, generation.exclude_paths
            )
            return None
        try:
            document = self._format.parse(text)
        except ValueError as error:
            raise SystemExit(
                f"cannot use {output}: {error}. Regenerate with --force."
            )
        self._path_filter.set_stored(
            document.generation.excludes,
            document.generation.exclude_paths,
        )
        return document

    def _entries(self):
        if self._repository.is_bare():
            return self._repository.tree_entries()
        return self._repository.index_entries()

    def _pick_indices(self, spec, total):
        wanted = set()
        for chunk in spec.split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if "-" in chunk:
                start, end = (int(part) for part in chunk.split("-", 1))
            else:
                start = end = int(chunk)
            if start > end:
                start, end = end, start
            for index in range(start, end + 1):
                if not 1 <= index <= total:
                    raise SystemExit(
                        f"pick {index} is outside 1..{total}"
                    )
                wanted.add(index)
        return sorted(wanted)

    def _add_path(self, scope_map, rel, tracked, forced=None):
        if not self._path_filter.allows(rel):
            return
        scope = forced or self._scope.scope_for(rel, tracked)
        if scope_map.get(rel) == "tracked":
            return
        scope_map[rel] = scope

    def _scope_map(self, existing, entries):
        tracked = self._scope.tracked_paths(entries)
        tracked_set = set(tracked)
        scope_map = {rel: "tracked" for rel in tracked}

        if existing is not None:
            for rel, section in existing.sections.items():
                if rel in tracked_set:
                    continue
                if section.metadata.scope == "tracked":
                    continue
                if (
                    self._path_exists(rel)
                    and self._path_filter.allows(rel)
                ):
                    self._add_path(scope_map, rel, tracked_set)

        if self._options.pick:
            untracked = self._scope.untracked_paths()
            for index in self._pick_indices(
                self._options.pick, len(untracked)
            ):
                self._add_path(
                    scope_map,
                    untracked[index - 1],
                    tracked_set,
                    "untracked",
                )

        for item in self._options.include_untracked:
            rel = self._scope.include_untracked(item)
            self._add_path(scope_map, rel, tracked_set)

        for pathspec in self._options.include_ignored:
            for rel in self._scope.include_ignored(pathspec):
                self._add_path(scope_map, rel, tracked_set, "ignored")

        return scope_map

    def _files(self, scope_map):
        return DirectoryTree(scope_map.keys()).ordered_paths()

    def _sources(self, files, scope_map, entries):
        return {
            rel: self._collector.read(rel, scope_map[rel], entries)
            for rel in files
        }

    def _changes(self, existing, files, sources, scope_map):
        changes = []
        for rel in files:
            if (
                existing is None
                or rel not in existing.sections
            ):
                changes.append(Change("+", rel))
            elif not self._format.matches(
                existing.sections[rel], sources[rel]
            ):
                changes.append(Change("~", rel))
        if existing is not None:
            for rel in existing.sections:
                if rel not in scope_map:
                    changes.append(Change("-", rel))
        return changes

    def _generation(self, files):
        return Generation(
            self._repository.head() or "none",
            datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            len(files),
            self._path_filter.globs,
            self._path_filter.header_exact_paths,
        )

    def _render(self, files, sections):
        generation = self._generation(files)
        document = OverviewDocument(
            self._repository.root.name or "repository",
            generation,
            DirectoryTree(files),
            sections,
        )
        return self._format.render(document)

    def _write(self, text):
        self._writer.write(self._path_filter.output_path, text)

    def _created(self, files, sources):
        placeholders = sum(1 for source in sources.values() if source.placeholder)
        self._status.created(
            self._path_filter.output_path,
            len(files),
            placeholders,
        )

    def _run_check(self, existing):
        entries = self._entries()
        scope_map = self._scope_map(existing, entries)
        files = self._files(scope_map)
        sources = self._sources(files, scope_map, entries)
        changes = self._changes(existing, files, sources, scope_map)
        self._status.check(
            changes, self._path_filter.exclusions_changed()
        )

    def _run_full_update(self, existing, force):
        entries = self._entries()
        scope_map = self._scope_map(existing, entries)
        files = self._files(scope_map)
        sources = self._sources(files, scope_map, entries)

        if force:
            sections = self._format.make_sections(
                [sources[rel] for rel in files]
            )
            self._write(self._render(files, sections))
            self._created(files, sources)
            return

        changes = self._changes(existing, files, sources, scope_map)
        exclusions_changed = self._path_filter.exclusions_changed()
        if existing is None:
            sections = self._format.make_sections(
                [sources[rel] for rel in files]
            )
            self._write(self._render(files, sections))
            self._created(files, sources)
            return
        if not changes and not exclusions_changed:
            self._status.update([], False)
            return

        sections = {}
        changed = {change.path for change in changes if change.kind == "~"}
        pending = []
        for rel in files:
            if rel in existing.sections and rel not in changed:
                sections[rel] = existing.sections[rel]
            else:
                pending.append(sources[rel])
        sections.update(self._format.make_sections(pending))
        self._write(self._render(files, sections))
        self._status.update(changes, exclusions_changed)

    def _run_only(self, existing):
        entries = self._entries()
        tracked = self._scope.tracked_paths(entries)
        tracked_set = set(tracked)
        targets = []

        for item in self._options.only:
            rel = self._path_filter.clean_argument(item)
            if not rel:
                raise SystemExit(
                    f"expected a repository-relative path: {item}"
                )
            if rel not in existing.sections:
                decoded = self._format.decode_path(rel)
                if decoded in existing.sections:
                    rel = decoded
                else:
                    raise SystemExit(f"not in the overview: {item}")
            targets.append(rel)

        changes = []
        changed_sources = []
        for rel in targets:
            old = existing.sections[rel]
            if rel in tracked_set:
                scope = "tracked"
            elif old.metadata.scope == "tracked":
                changes.append(Change("-", rel))
                continue
            elif (
                self._path_exists(rel)
                and self._path_filter.allows(rel)
            ):
                scope = self._scope.scope_for(rel, tracked_set)
            else:
                changes.append(Change("-", rel))
                continue

            source = self._collector.read(rel, scope, entries)
            if self._format.matches(old, source):
                continue
            changes.append(Change("~", rel))
            changed_sources.append(source)

        if self._options.operation == "check":
            self._status.check(
                changes, self._path_filter.exclusions_changed()
            )
            return

        if any(change.kind == "-" for change in changes):
            raise SystemExit(
                "a target is no longer in scope; run a full update"
            )

        exclusions_changed = self._path_filter.exclusions_changed()
        if not changes and not exclusions_changed:
            self._status.update([], False)
            return

        sections = dict(existing.sections)
        sections.update(self._format.make_sections(changed_sources))
        files = DirectoryTree(sections.keys()).ordered_paths()
        self._write(self._render(files, sections))
        self._status.update(changes, exclusions_changed)

    def _list_untracked(self):
        untracked = self._scope.untracked_paths()
        for index, rel in enumerate(untracked, 1):
            self._status.untracked(index, rel)

    def __init__(
        self,
        options,
        repository,
        path_filter,
        scope,
        collector,
        format,
        writer,
        status,
    ):
        self._options = options
        self._repository = repository
        self._path_filter = path_filter
        self._scope = scope
        self._collector = collector
        self._format = format
        self._writer = writer
        self._status = status

    def run(self):
        operation = self._options.operation
        output = self._path_filter.output_path

        if operation == "list":
            self._load_existing()
            self._list_untracked()
            return 0

        if (
            operation == "check"
            and (output is None or not output.exists())
        ):
            self._status.missing()
            return 0

        existing = self._load_existing()

        if operation == "check":
            if self._options.only:
                self._run_only(existing)
            else:
                self._run_check(existing)
            return 0

        if operation == "update":
            if (
                self._options.only
                and (output is None or not output.exists())
            ):
                raise SystemExit("--only requires an existing overview")
            if self._options.only:
                self._run_only(existing)
            else:
                self._run_full_update(existing, False)
            return 0

        if operation == "force":
            self._run_full_update(None, True)
            return 0

        if output is not None and output.exists():
            raise SystemExit(
                f"output exists, pass --update or --force: {output}"
            )
        self._run_full_update(None, True)
        return 0


if __name__ == "__main__":
    options = CommandLine(sys.argv[1:]).parse()
    path_code = PathCode()
    repository = GitRepository(options.root)
    formats = {
        "md": MarkdownFormat(path_code),
        "html": HtmlFormat(path_code),
    }
    if options.mode not in formats:
        print("unsupported mode: " + options.mode, file=sys.stderr)
        raise SystemExit(2)

    path_filter = PathFilter(repository, options, path_code)
    scope = ScopeResolver(repository, path_filter, path_code)
    collector = SourceCollector(repository)
    service = OverviewService(
        options,
        repository,
        path_filter,
        scope,
        collector,
        formats[options.mode],
        AtomicWriter(),
        ConsoleStatus(sys.stdout, path_code),
    )
    raise SystemExit(service.run())
