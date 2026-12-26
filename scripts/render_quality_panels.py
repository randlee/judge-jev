#!/usr/bin/env python3
"""Render judge-jev quality panels with sc-compose: one panel per quality tree, one per fixed record, and a page.

usage: render_quality_panels.py <out-dir> [--changes <file.json> ...]

With no --changes, the three examples in templates/quality-panels/examples/ are used; a bad --changes file
exits 2 with an INPUT.MISSING or INPUT.MALFORMED error before anything renders.
Tree panels need no input: they are drawn from the shipped tree files. A change panel is drawn from one JSON
file; templates/quality-panels/examples/ holds three, and README.md beside the templates gives the fields.
Nothing here calls a model.
"""

import argparse, json, re, shutil, subprocess, sys, tempfile
from importlib import metadata
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quality_tree_vars

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates/quality-panels"
QUESTIONS = (
    ROOT / "plugins/sc-judge-jev/install/templates/skills/judge-jev/assets/questions"
)
KINDS = ("req", "nfr", "adr")
EXAMPLES = tuple(
    TEMPLATES / "examples" / f"{name}.json"
    for name in ("REQ-SAG-0702", "NFR-SAG-0004", "ADR-SAG-0018")
)

RECORD_ID = re.compile(
    r"[A-Za-z0-9._-]+"
)  # names fix-<id>.panel.xhtml, so it cannot leave <out-dir>
RECORD_FIELDS = ("id", "kind", "kind_label", "title", "repo", "from", "to", "evidence")
RESULT_FIELDS = ("before", "after", "summary")
EDIT_FIELDS = (
    "where",
    "check_id",
    "check_label",
    "fault",
    "before",
    "after",
    "meaning",
)
EDIT_OPTIONAL = ("bar", "note", "named", "named_by", "named_share")


class InputError(Exception):
    """A --changes file the renderer refuses: INPUT.MISSING or INPUT.MALFORMED, naming the file and field."""

    def __init__(self, code: str, message: str, suggested_action: str):
        super().__init__(message)
        self.code, self.message, self.suggested_action = code, message, suggested_action

    def to_json(self) -> dict:
        return {
            "success": False,
            "error": {
                "code": self.code,
                "message": self.message,
                "suggested_action": self.suggested_action,
            },
        }


FIX = (
    "Correct the file to the change-file fields in templates/quality-panels/README.md."
)


class ComposeRenderError(Exception):
    """One rendering failure normalized for sc-compose 1.10.1 and later."""


class ComposeDependencyError(Exception):
    """sc-compose is missing or older than the supported rendering API."""


SC_COMPOSE_FLOOR = (1, 10, 1)


def require_sc_compose() -> None:
    cli = shutil.which("sc-compose")
    if cli:
        try:
            done = subprocess.run(
                [cli, "--version"],
                capture_output=True,
                text=True,
                check=True,
                stdin=subprocess.DEVNULL,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ComposeDependencyError(
                f"could not check sc-compose CLI version: {exc}"
            ) from exc
        reported = (done.stdout + done.stderr).strip()
        match = re.search(r"([0-9]+)\.([0-9]+)\.([0-9]+)", reported)
        source = "CLI"
    else:
        try:
            reported = metadata.version("sc-compose")
        except metadata.PackageNotFoundError as exc:
            raise ComposeDependencyError(
                "sc-compose >=1.10.1 is required; install the CLI or Python wheel"
            ) from exc
        match = re.match(r"([0-9]+)\.([0-9]+)\.([0-9]+)", reported)
        source = "Python wheel"

    version = tuple(int(part) for part in match.groups()) if match else None
    if version is None or version < SC_COMPOSE_FLOOR:
        found = reported or "unknown version"
        raise ComposeDependencyError(
            f"sc-compose >=1.10.1 is required; found {found} ({source})"
        )


def _compose_call(sc_compose, call, *args, **kwargs):
    """Call one sc-compose operation and normalize its returned ScError value."""
    result = call(*args, **kwargs)
    if isinstance(result, sc_compose.ScError):
        raise ComposeRenderError(result.message, result.code)
    return result


def _malformed(source: Path, where: str, why: str) -> InputError:
    return InputError("INPUT.MALFORMED", f"{source}: {where}: {why}", FIX)


def _object(source, value, where):
    if not isinstance(value, dict):
        raise _malformed(source, where, "must be an object")
    return value


def _strings(source, obj, where, required, optional=()):
    for name in required:
        if name not in obj:
            raise _malformed(source, f"{where}.{name}", "required field is missing")
    for name in (*required, *optional):
        if name in obj and not isinstance(obj[name], str):
            raise _malformed(source, f"{where}.{name}", "must be a string")


def _array(source, obj, name, where, required=False):
    if name not in obj:
        if required:
            raise _malformed(source, f"{where}.{name}", "required field is missing")
        return []
    if not isinstance(obj[name], list):
        raise _malformed(source, f"{where}.{name}", "must be an array")
    return obj[name]


def load_changes(source: Path) -> dict:
    """Read and check one --changes file; returns its variables with optional fields defaulted. Raises InputError."""
    try:
        raw = source.read_bytes()
    except OSError as e:
        raise InputError(
            "INPUT.MISSING",
            f"{source}: cannot be read ({e.strerror})",
            "Pass an existing --changes JSON file.",
        )
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as e:
        raise _malformed(source, f"byte {e.start}", "not valid UTF-8")
    except json.JSONDecodeError as e:
        raise _malformed(
            source, f"line {e.lineno} column {e.colno}", f"not valid JSON ({e.msg})"
        )
    _object(source, data, "(top level)")
    for name in ("record", "result"):
        if name not in data:
            raise _malformed(source, name, "required field is missing")
    record = _object(source, data["record"], "record")
    _strings(source, record, "record", RECORD_FIELDS)
    if not RECORD_ID.fullmatch(record["id"]):
        raise _malformed(
            source, "record.id", f"must match {RECORD_ID.pattern}, not {record['id']!r}"
        )
    if record["kind"] not in KINDS:
        raise _malformed(
            source,
            "record.kind",
            f"must be one of {', '.join(KINDS)}, not {record['kind']!r}",
        )
    _strings(source, _object(source, data["result"], "result"), "result", RESULT_FIELDS)
    for i, edit in enumerate(
        _array(source, data, "edits", "(top level)", required=True)
    ):
        where = f"edits[{i}]"
        _object(source, edit, where)
        _strings(source, edit, where, EDIT_FIELDS, EDIT_OPTIONAL)
        for name in EDIT_OPTIONAL:
            edit.setdefault(name, "")
        for j, seg in enumerate(_array(source, edit, "segments", where)):
            _object(source, seg, f"{where}.segments[{j}]")
            _strings(source, seg, f"{where}.segments[{j}]", ("t", "text"))
            if seg["t"] not in ("same", "ins", "del"):
                raise _malformed(
                    source,
                    f"{where}.segments[{j}].t",
                    f"must be same, ins or del, not {seg['t']!r}",
                )
        for j, add in enumerate(_array(source, edit, "added", where)):
            _object(source, add, f"{where}.added[{j}]")
            _strings(source, add, f"{where}.added[{j}]", ("to", "text"))
        edit.setdefault("segments", [])
        edit.setdefault("added", [])
    return data


def sc_compose_available() -> bool:
    if shutil.which("sc-compose"):
        return True
    try:
        import sc_compose  # noqa: F401
    except ImportError:
        return False
    return True


def render(template: str, variables: dict, output: Path) -> str:
    """One sc-compose render: the CLI when it is on PATH (as the other report scripts use), else the wheel."""
    source = TEMPLATES / template
    if shutil.which("sc-compose"):
        with (
            tempfile.TemporaryDirectory() as scratch
        ):  # the variables file stays out of <out-dir>
            var_file = Path(scratch) / "vars.json"
            var_file.write_text(
                json.dumps(variables, ensure_ascii=False, indent=1) + "\n",
                encoding="utf-8",
            )
            done = subprocess.run(
                [
                    "sc-compose",
                    "render",
                    "--file",
                    str(source),
                    "--var-file",
                    str(var_file),
                    "--output",
                    str(output),
                ],
                capture_output=True,
                text=True,
                cwd=ROOT,
                stdin=subprocess.DEVNULL,
                timeout=120,
            )
        if done.returncode:
            raise ValueError("sc-compose render failed: " + done.stdout + done.stderr)
    else:
        import sc_compose

        try:
            mode = _compose_call(sc_compose, sc_compose.ComposeMode.file, str(source))
            request_type = sc_compose.ComposeRequest
            request = _compose_call(
                sc_compose,
                getattr(request_type, "create", request_type),
                str(TEMPLATES),
                mode,
                vars_input=variables,
            )
            composed = _compose_call(sc_compose, sc_compose.compose_file, request)
        except ComposeRenderError as exc:
            detail = str(exc.args[0]) if exc.args else str(exc)
            raise ValueError("sc-compose render failed: " + detail) from exc
        output.write_text(composed.rendered_text, encoding="utf-8")
    ET.parse(output)  # every panel and the page must be well-formed XHTML
    return output.read_text(encoding="utf-8")


def tree_panel(kind: str, out: Path, questions: Path = QUESTIONS) -> Path:
    variables = quality_tree_vars.load(
        questions / f"quality-{kind}.json",
        TEMPLATES / "labels.json",
        f"assets/questions/quality-{kind}.json",
    )
    target = out / f"tree-{kind}.panel.xhtml"
    render("quality-tree-panel.xhtml.j2", variables, target)
    return target


def change_panel(variables: dict, out: Path) -> Path:
    target = out / f"fix-{variables['record']['id']}.panel.xhtml"
    render("record-change-panel.xhtml.j2", variables, target)
    return target


def page(out: Path, changes: list) -> Path:
    loaded = [
        load_changes(Path(source)) for source in changes
    ]  # every file is checked before anything renders
    first = {}
    for source, variables in zip(changes, loaded):
        rid = variables["record"]["id"]
        if rid in first:
            raise _malformed(
                Path(source),
                "record.id",
                f"{rid!r} is also the record in {first[rid]}; each record needs its own file",
            )
        first[rid] = source
    out.mkdir(parents=True, exist_ok=True)
    trees, fixes = [], []
    for kind in KINDS:
        made = tree_panel(kind, out)
        trees.append(
            {
                "anchor": f"tree-{kind}",
                "nav": f"{kind.upper()} tree",
                "html": made.read_text(encoding="utf-8"),
            }
        )
    for variables in loaded:
        made = change_panel(variables, out)
        record = variables["record"]
        fixes.append(
            {
                "anchor": f"fix-{record['id']}",
                "nav": f"{record['id']} fixed",
                "html": made.read_text(encoding="utf-8"),
            }
        )
    groups = [{"title": "What is asked", "panels": trees}]
    if fixes:
        groups.append({"title": "Records that were fixed", "panels": fixes})
    target = out / "index.html"
    render(
        "report-page.xhtml.j2",
        {
            "page": {
                "title": "judge-jev quality: the trees"
                + (" and the fixes" if fixes else ""),
                "eyebrow": "judge-jev · quality mode",
                "lede": "What judge-jev asks about a REQ, an NFR and an ADR, drawn from the tree files it runs"
                + (", and real records that failed and were fixed." if fixes else "."),
                "foot": "Rendered by sc-compose from templates/quality-panels. Tree panels read the tree files; fix panels read one JSON file each.",
            },
            "groups": groups,
        },
        target,
    )
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--changes", type=Path, nargs="*", default=list(EXAMPLES))
    args = parser.parse_args(argv)
    try:
        require_sc_compose()
        print(page(args.out, args.changes))
    except InputError as e:
        print(json.dumps(e.to_json()))
        return 2
    except ComposeDependencyError as e:
        print(f"render_quality_panels: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
