"""Command line interface for pasteplain."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import BinaryIO, Iterator, List, Optional, Sequence, TextIO, Tuple

from . import __version__
from .cleaner import CleanResult, clean_text

EXIT_OK = 0
EXIT_NEEDS_CLEANING = 1
EXIT_ERROR = 2

_PROG = "pasteplain"


class UsageError(Exception):
    """Invalid argument combination or unreadable input."""


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise UsageError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog=_PROG,
        description=(
            "Clean text pasted from AI chats, docs and websites: smart quotes, "
            "dashes, invisible characters and bidi controls become plain ASCII. "
            "Reads standard input when no FILE is given, or when FILE is -."
        ),
        epilog=(
            "examples:\n"
            "  pbpaste | pasteplain | pbcopy\n"
            "  Get-Clipboard -Raw | pasteplain | Set-Clipboard\n"
            "  pasteplain --check README.md notes.md\n"
            "  pasteplain --in-place notes.md\n"
            "  pasteplain --json < reply.txt\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "files",
        nargs="*",
        metavar="FILE",
        help="files to clean (directories with --check or --in-place); use - for standard input",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="report each input and exit 1 if any would change; print no cleaned text",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="print a summary to standard error",
    )
    parser.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="print a JSON object instead of cleaned text",
    )
    parser.add_argument(
        "-i",
        "--in-place",
        dest="in_place",
        action="store_true",
        help="rewrite the given files in place when they change",
    )
    parser.add_argument(
        "--keep-joiners",
        action="store_true",
        help="keep ZWNJ and ZWJ joiners (used by some writing systems and emoji)",
    )
    parser.add_argument(
        "--em-dash",
        choices=("double", "single"),
        default="double",
        help="replace em dash and horizontal bar with -- (default) or -",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _decode(data: bytes, label: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UsageError(
            f"{label}: not valid UTF-8 ({exc.reason} at byte {exc.start})"
        ) from None


def _walk_error(error: OSError) -> None:
    raise UsageError(str(error)) from None


def _inputs(paths: Sequence[str], stdin: BinaryIO) -> Iterator[Tuple[str, str]]:
    for path in paths:
        if path == "-" or not Path(path).is_dir():
            yield path, _read_input(path, stdin)
            continue

        files = []
        for root, dirs, names in os.walk(path, onerror=_walk_error):
            dirs[:] = [
                name for name in dirs
                if not name.startswith(".") and name not in {"node_modules", "__pycache__"}
            ]
            files.extend(Path(root) / name for name in names)

        for file in sorted(files, key=str):
            if file.is_symlink() or not file.is_file():
                continue
            try:
                data = file.read_bytes()
                if b"\0" not in data:
                    yield str(file), data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise UsageError(f"{file}: {exc.strerror or exc}") from None


def _read_input(path: str, stdin: BinaryIO) -> str:
    if path == "-":
        return _decode(stdin.read(), "standard input")
    target = Path(path)
    if target.is_dir():
        raise UsageError(f"{path}: is a directory")
    try:
        data = target.read_bytes()
    except FileNotFoundError:
        raise UsageError(f"{path}: no such file") from None
    except IsADirectoryError:
        raise UsageError(f"{path}: is a directory") from None
    except OSError as exc:
        raise UsageError(f"{path}: {exc.strerror or exc}") from None
    return _decode(data, path)


def _label(path: str) -> str:
    return "standard input" if path == "-" else path


def _write_out(out: BinaryIO, text: str) -> None:
    out.write(text.encode("utf-8"))


def _write_report(err: TextIO, result: CleanResult, prefix: str) -> None:
    err.write(f"{prefix}: {result.summary()}\n")
    if result.dangerous:
        err.write(
            f"{prefix}: warning: removed {result.hidden} hidden or bidirectional "
            "control character(s); they can hide or reorder code\n"
        )


def _payload(result: CleanResult) -> dict:
    return {
        "changed": result.changed,
        "total": result.total,
        "counts": dict(result.counts),
        "dangerous": result.dangerous,
        "text": result.text,
    }


def _run(
    args: argparse.Namespace,
    stdin: BinaryIO,
    out: BinaryIO,
    err: TextIO,
) -> int:
    files: List[str] = list(args.files)
    paths: List[str] = files or ["-"]

    if args.check and args.in_place:
        raise UsageError("--check and --in-place cannot be combined")
    if args.in_place and not files:
        raise UsageError("--in-place needs at least one file")
    if args.in_place and "-" in paths:
        raise UsageError("--in-place cannot be used with standard input")
    if args.in_place and args.json_output:
        raise UsageError("--in-place and --json cannot be combined")

    options = {"keep_joiners": args.keep_joiners, "em_dash": args.em_dash}

    if args.in_place:
        for path, text in _inputs(paths, stdin):
            result = clean_text(text, **options)
            if result.changed:
                try:
                    Path(path).write_bytes(result.text.encode("utf-8"))
                except OSError as exc:
                    raise UsageError(f"{path}: {exc.strerror or exc}") from None
            if args.report:
                _write_report(err, result, path)
        return EXIT_OK

    if args.check:
        entries: List[Tuple[str, CleanResult]] = []
        for path, text in _inputs(paths, stdin):
            label = _label(path)
            result = clean_text(text, **options)
            entries.append((label, result))
        any_changed = any(result.changed for _, result in entries)
        if args.json_output:
            data = {
                "changed": any_changed,
                "files": [
                    {
                        "path": label,
                        "changed": result.changed,
                        "total": result.total,
                        "counts": dict(result.counts),
                        "dangerous": result.dangerous,
                    }
                    for label, result in entries
                ],
            }
            _write_out(out, json.dumps(data, ensure_ascii=False) + "\n")
        else:
            for label, result in entries:
                _write_out(out, f"{label}: {result.summary()}\n")
        if any(result.dangerous for _, result in entries):
            err.write(
                f"{_PROG}: warning: hidden or bidirectional control characters found\n"
            )
        return EXIT_NEEDS_CLEANING if any_changed else EXIT_OK

    text = "".join(_read_input(path, stdin) for path in paths)
    result = clean_text(text, **options)
    if args.json_output:
        _write_out(out, json.dumps(_payload(result), ensure_ascii=False) + "\n")
    else:
        out.write(result.text.encode("utf-8"))
    if args.report:
        _write_report(err, result, _PROG)
    return EXIT_OK


def run(
    argv: Optional[Sequence[str]],
    stdin: BinaryIO,
    out: BinaryIO,
    err: TextIO,
) -> int:
    """Run the CLI with explicit streams and return the exit code."""
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else 0
    except UsageError as exc:
        err.write(f"{_PROG}: error: {exc}\n")
        return EXIT_ERROR
    try:
        return _run(args, stdin, out, err)
    except UsageError as exc:
        err.write(f"{_PROG}: error: {exc}\n")
        return EXIT_ERROR
    except BrokenPipeError:
        return EXIT_OK


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Entry point for the ``pasteplain`` console script."""
    try:
        code = run(argv, sys.stdin.buffer, sys.stdout.buffer, sys.stderr)
        sys.stdout.buffer.flush()
        return code
    except BrokenPipeError:
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except OSError:
            pass
        return EXIT_OK
    except KeyboardInterrupt:
        return 130
