import json
import sys
from typing import Callable, Dict, List, NamedTuple, Optional, TextIO, Tuple

from .checks import check_report, f6
from .load import parse_reports
from .model import MAX_FILE_BYTES, Finding, InputError

USAGE = "expected [--json] FILE..."
Reader = Callable[[str], bytes]
NL = chr(10)


class Options(NamedTuple):
    as_json: bool
    files: List[str]


def read_file(path: str) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise InputError("cannot read the file")


def parse_args(argv: List[str]) -> Options:
    as_json = False
    files: List[str] = []
    for arg in argv:
        if arg == "--json" and not as_json:
            as_json = True
        elif arg.startswith("--"):
            raise InputError(USAGE)
        else:
            files.append(arg)
    if not files:
        raise InputError(USAGE)
    return Options(as_json, files)


def main(argv: List[str], out: Optional[TextIO] = None, err: Optional[TextIO] = None, reader: Reader = read_file) -> int:
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    current = ""
    found: List[Finding] = []
    summaries: List[Tuple[str, str, Dict[str, str]]] = []
    try:
        options = parse_args(argv)
        for path in options.files:
            current = path
            for report in parse_reports(reader(path)):
                result = check_report(path, report)
                found.extend(result.findings)
                summaries.append((path, report.id, {k: f6(v) for k, v in result.summary.items()}))
    except InputError as problem:
        err.write("error: %s%s%s" % (current + ": " if current else "", problem, NL))
        return 2
    errors = sum(1 for f in found if f.severity == "error")
    warnings = sum(1 for f in found if f.severity == "warning")
    line = "files: %d, reports: %d, errors: %d, warnings: %d" % (len(options.files), len(summaries), errors, warnings)
    if options.as_json:
        rows = [{"file": f.file, "report": f.report, "check": f.check, "severity": f.severity, "message": f.message} for f in found]
        reports = [{"file": path, "id": rid, "figures": figures} for path, rid, figures in summaries]
        out.write(json.dumps({"summary": line, "findings": rows, "reports": reports}, indent=2) + NL)
    else:
        text = "".join("%s:%s %s %s: %s" % (f.file, f.report, f.check, f.severity, f.message) + NL for f in found)
        for path, rid, figures in summaries:
            text += "%s:%s summary: %s" % (path, rid, " ".join("%s=%s" % (k, v) for k, v in figures.items())) + NL
        out.write(text + line + NL)
    return 1 if errors else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
