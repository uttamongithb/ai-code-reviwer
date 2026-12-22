"""Command-line interface."""

from __future__ import annotations

import argparse
import os
import re
import sys
import traceback
from pathlib import Path

from patchproof import __version__, report as output
from patchproof.container import Engine, Limits, clean_text
from patchproof.models import EXIT_CODES, EXIT_ERROR, UserError
from patchproof.runner import review


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):
        # argparse uses exit code 2, which here means a Failed verdict.
        self.print_usage(sys.stderr)
        self.exit(EXIT_ERROR, f"Error: {message}\n")


def _positive(kind):
    def convert(text: str):
        value = kind(text)
        if not 0 < value < float("inf"):
            raise ValueError
        return value
    convert.__name__ = "positive number"
    return convert


def _share(text: str) -> float:
    value = float(text)
    if not 0 < value <= 1:
        raise argparse.ArgumentTypeError("use a number above 0 and up to 1")
    return value


def _python_version(text: str) -> str:
    if not re.fullmatch(r"3\.\d+(\.\d+)?", text):
        raise argparse.ArgumentTypeError("use a version such as 3.12")
    return text


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="patchproof", description="Shows how much a passing test run proves about a patch.")
    parser.add_argument("--version", action="version", version=f"patchproof {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check", help="review a diff",
        description="Run the tests before and after a diff, inside isolated containers.",
        epilog="Exit codes: 0 strong, 1 weak, 2 failed, 3 inconclusive, 4 invalid input or internal error.",
    )
    check.add_argument("--repo", type=Path, default=Path("."), help="local Git repository (default: current folder)")
    check.add_argument("--base", default="HEAD", help="commit the diff was made from (default: HEAD)")
    check.add_argument("--diff", required=True, help='diff file, or "-" to read standard input')
    check.add_argument("--test-command", default="pytest", help="pytest command (default: pytest)")
    check.add_argument("--target", action="append", default=[], metavar="TEST",
                       help="test that shows the bug; can be repeated")
    check.add_argument("--install", metavar="COMMAND",
                       help='install command, or "" for none (default: detected from the repository)')
    check.add_argument("--python", type=_python_version, default="3.12", help="Python version (default: 3.12)")
    check.add_argument("--repeat", type=_positive(int), default=2, metavar="N",
                       help="runs of each version, to find flaky tests (default: 2)")
    check.add_argument("--timeout", type=_positive(float), default=300, metavar="SECONDS",
                       help="limit for each test run (default: 300)")
    check.add_argument("--budget", type=_positive(float), default=600, metavar="SECONDS",
                       help="total time for deliberate breaks (default: 600)")
    check.add_argument("--max-breaks", type=_positive(int), default=50, metavar="N",
                       help="most deliberate breaks to try (default: 50)")
    check.add_argument("--threshold", type=_share, default=0.8, metavar="SHARE",
                       help="share of breaks the tests must catch, 0 to 1 (default: 0.8, not calibrated)")
    check.add_argument("--memory", default="1g", help="container memory limit (default: 1g)")
    check.add_argument("--cpus", default="2", help="container CPU limit (default: 2)")
    check.add_argument("--output", type=Path, default=Path("patchproof-report.md"), metavar="PATH",
                       help="Markdown report location (default: patchproof-report.md)")
    check.add_argument("--json", action="store_true", help="print the result as JSON")
    check.add_argument("--no-color", action="store_true", help="turn off terminal color")
    check.add_argument("--verbose", action="store_true", help="show test logs")
    return parser


def _read_diff(name: str) -> bytes:
    if name == "-":
        return sys.stdin.buffer.read()
    try:
        return Path(name).read_bytes()
    except OSError as error:
        raise UserError(f"The diff '{name}' could not be read: {error.strerror}.") from None


def _check(args: argparse.Namespace) -> int:
    if not args.repo.is_dir():
        raise UserError(f"The folder '{args.repo}' does not exist.")
    engine = Engine(os.environ.get("PATCHPROOF_DOCKER", "docker"), Limits(
        timeout=args.timeout, memory=args.memory, cpus=args.cpus))
    result = review(
        repo=args.repo.resolve(), base=args.base, diff_data=_read_diff(args.diff),
        diff_name="standard input" if args.diff == "-" else Path(args.diff).name,
        test_command=args.test_command, targets=args.target, engine=engine, repeat=args.repeat,
        python=args.python, install=args.install,
        threshold=args.threshold, budget=args.budget, max_breaks=args.max_breaks,
        progress=lambda message: print(f"{message}...", file=sys.stderr, flush=True),
    )
    try:
        args.output.write_text(output.markdown(result), encoding="utf-8", errors="replace")
    except OSError as error:
        raise UserError(f"The report could not be written to '{args.output}': {error.strerror}.") from None
    if args.json:
        sys.stdout.write(output.to_json(result))
    else:
        color = sys.stdout.isatty() and not args.no_color and not os.environ.get("NO_COLOR")
        sys.stdout.write(output.terminal(
            result, color=color, report_path=str(args.output), verbose=args.verbose))
    return EXIT_CODES[result.verdict.value]


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return _check(args)
    except UserError as error:
        print(f"Error: {clean_text(str(error))}", file=sys.stderr)
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
    except Exception as error:  # An unexpected crash must not look like a verdict.
        if args.verbose:
            print(clean_text(traceback.format_exc()), file=sys.stderr)
        print(f"Internal error: {type(error).__name__}: {clean_text(str(error))}\n"
              "Run again with --verbose for details.", file=sys.stderr)
    return EXIT_ERROR
