"""ProofScope checks that every expected test ran once.

It reads an expected list and one or more JUnit XML files, then reports missing,
extra and duplicated tests. A line that starts with skip:, one space, then the
same pair, names a test that must be skipped once. A green total in the XML is
not evidence. Design: SPEC.md in this folder (g25, a126). This file imports no
game code and does not use the network.
"""
import argparse
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def local_name(tag):
    """Returns an XML tag without its namespace (proofscope)."""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def show_field(text):
    """Shows one field with controls and non-ASCII letters escaped (proofscope)."""
    shown = []
    for char in text:
        code = ord(char)
        if char == "\\":
            shown.append("\\\\")
        elif char == "\n":
            shown.append("\\n")
        elif char == "\r":
            shown.append("\\r")
        elif char == "\t":
            shown.append("\\t")
        elif code < 32 or code == 127:
            shown.append(f"\\x{code:02x}")
        elif code > 126:
            shown.append(f"\\u{code:04x}")
        else:
            shown.append(char)
    return "".join(shown)


def identity_text(identity):
    """Writes one identity so a name cannot forge a second report (proofscope)."""
    classname, name = identity
    return show_field(classname) + "\t" + show_field(name)


def load_expected(path):
    """Reads expected runs and expected skips. A bad or empty list is an input error (proofscope, a126)."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"expected list {path} is not UTF-8: {error}") from error
    except OSError as error:
        raise ValueError(f"cannot read expected list {path}: {error.strerror}") from error
    seen = []
    skips = []
    known = set()
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for line_number, raw in enumerate(text.split("\n"), start=1):
        if raw.strip() == "":
            continue
        if raw.startswith("#"):
            continue
        if raw.startswith("skip:"):
            if not raw.startswith("skip: ") or raw.startswith("skip:  "):
                raise ValueError(f"expected list {path}:{line_number} is not an expected skip")
            body = raw[len("skip: "):]
            parts = body.split("\t")
            if len(parts) != 2 or parts[0] == "" or parts[1] == "":
                raise ValueError(f"expected list {path}:{line_number} is not an expected skip")
            identity = (parts[0], parts[1])
            if identity in known:
                raise ValueError(f"expected list has a duplicate: {identity_text(identity)}")
            known.add(identity)
            skips.append(identity)
            continue
        parts = raw.split("\t")
        if len(parts) != 2 or parts[0] == "" or parts[1] == "":
            raise ValueError(f"expected list {path}:{line_number} is not classname, a tab, then name")
        identity = (parts[0], parts[1])
        if identity in known:
            raise ValueError(f"expected list has a duplicate: {identity_text(identity)}")
        known.add(identity)
        seen.append(identity)
    if not seen and not skips:
        raise ValueError(f"expected list {path} is empty")
    return seen, skips


def parents_of(root):
    """Maps each element to its parent so a marker can be tied to a testcase (proofscope)."""
    parents = {}
    for parent in root.iter():
        for child in list(parent):
            parents[child] = parent
    return parents


def inside_other_testcase(element, case, parents):
    """Says whether element belongs to a testcase nested inside case (proofscope)."""
    current = parents.get(element)
    while current is not None and current is not case:
        if local_name(current.tag) == "testcase":
            return True
        current = parents.get(current)
    return False


def case_unsupported(case, parents):
    """Says whether this testcase is not one clean run (proofscope)."""
    status = case.attrib.get("status")
    if status is not None and status != "run":
        return True
    result = case.attrib.get("result")
    if result is not None and result != "completed":
        return True
    allowed = {"skipped", "failure", "error", "system-out", "system-err", "properties"}
    for child in list(case):
        if local_name(child.tag) not in allowed:
            return True
    markers = {"skipped", "failure", "error"}
    for element in case.iter():
        if element is case:
            continue
        if inside_other_testcase(element, case, parents):
            continue
        marker = local_name(element.tag)
        if marker.lower() not in markers:
            continue
        parent = parents.get(element)
        if parent is case and marker in markers:
            continue
        return True
    return False


def outcome(case, parents):
    """Classifies one testcase as passed, skipped, failed or unsupported (proofscope, a126)."""
    if case_unsupported(case, parents):
        return "unsupported"
    children = [local_name(child.tag) for child in list(case)]
    skipped_count = children.count("skipped")
    failed_count = children.count("failure") + children.count("error")
    if skipped_count > 1 or (skipped_count == 1 and failed_count > 0):
        return "unsupported"
    if skipped_count == 1:
        return "skipped"
    if failed_count > 0:
        return "failed"
    return "passed"


def loose_marker(root, parents):
    """Says whether a failure, error or skipped marker sits outside a testcase (proofscope)."""
    for element in root.iter():
        if local_name(element.tag).lower() not in {"failure", "error", "skipped"}:
            continue
        parent = parents.get(element)
        if parent is None or local_name(parent.tag) != "testcase":
            return True
    return False


def suite_count_gaps(suite, subtests=0):
    """Explains counters that disagree with the suite records (issue #8)."""
    cases = [child for child in list(suite) if local_name(child.tag) == "testcase"]
    skipped = 0
    errors = 0
    failures = 0
    for case in cases:
        names = [local_name(child.tag) for child in list(case)]
        if "skipped" in names:
            skipped = skipped + 1
        elif "error" in names:
            errors = errors + 1
        elif "failure" in names:
            failures = failures + 1
    actual = {"tests": len(cases) + subtests, "failures": failures, "errors": errors, "skipped": skipped}
    gaps = []
    for key, count in actual.items():
        header = suite.get(key)
        if header is None or header == str(count):
            continue
        if key == "tests":
            detail = f"header tests={show_field(header)}, testcase records={len(cases)}"
            if subtests:
                detail += f", passing subtests={subtests}"
            try:
                difference = int(header) - count
            except ValueError:
                detail += ", invalid header count"
            else:
                detail += f", unresolved difference={difference}"
            gaps.append(detail)
        else:
            gaps.append(f"header {key}={show_field(header)}, observed {key}={count}")
    return gaps


def document_type(data):
    """Says whether the result bytes declare a document type in UTF-8 or UTF-16 (proofscope)."""
    if b"<!DOCTYPE" in data:
        return True
    if "<!DOCTYPE".encode("utf-16-le") in data:
        return True
    if "<!DOCTYPE".encode("utf-16-be") in data:
        return True
    return False


def unique_json_fields(pairs):
    """Reject ambiguous JSON object fields, including nested fields (issue #8)."""
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("duplicate JSON object field")
        fields[key] = value
    return fields


def evidence_properties(pairs):
    """Read the two unique ProofScope stamps from one case or event (issue #8)."""
    values = {}
    for pair in pairs:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("invalid evidence property")
        name, value = pair
        if name not in ("proofscope_run_id", "proofscope_nodeid"):
            continue
        if name in values or not isinstance(value, str) or not value:
            raise ValueError("invalid or repeated run marker or node ID")
        values[name] = value
    run_id = values.get("proofscope_run_id")
    node = values.get("proofscope_nodeid")
    if run_id is None or len(run_id) != 32 or any(char not in "0123456789abcdef" for char in run_id):
        raise ValueError("missing or invalid run marker")
    if node is None:
        raise ValueError("missing original pytest node ID")
    return run_id, node


def pytest_subtest_evidence(path, suite):
    """Checks a complete pytest 9 report log against one all-passing JUnit suite (issue #8)."""
    with Path(path).open(encoding="utf-8") as stream:
        events = [json.loads(line, object_pairs_hook=unique_json_fields) for line in stream]
    if not events or any(not isinstance(event, dict) for event in events):
        raise ValueError("expected a JSON-lines object for each event")
    kinds = [event.get("$report_type") for event in events]
    version = events[0].get("pytest_version")
    if (kinds[0] != "SessionStart" or kinds[-1] != "SessionFinish"
            or kinds.count("SessionStart") != 1 or kinds.count("SessionFinish") != 1
            or not isinstance(version, str) or not version.startswith("9.")
            or type(events[-1].get("exitstatus")) is not int or events[-1]["exitstatus"] != 0):
        raise ValueError("expected one completed, successful pytest 9 session")

    phases = Counter()
    subtests = set()
    cases = suite.findall("testcase")
    identities = Counter((case.get("classname"), case.get("name")) for case in cases)
    parents = parents_of(suite)
    if any(count != 1 for count in identities.values()) or any(outcome(case, parents) != "passed" for case in cases):
        raise ValueError("JUnit parent cases must each pass once")
    run_ids = set()
    nodes = set()
    for case in cases:
        run_id, node = evidence_properties(
            (prop.get("name"), prop.get("value")) for prop in case.findall("properties/property")
        )
        identity = identity_from_node(node)
        if identity != f'{case.get("classname")}\t{case.get("name")}' or node in nodes:
            raise ValueError("JUnit case disagrees with original pytest node ID")
        run_ids.add(run_id)
        nodes.add(node)
    if len(run_ids) != 1:
        raise ValueError("JUnit must contain one run marker")
    run_id = next(iter(run_ids))
    for event in events:
        kind = event.get("$report_type")
        if not isinstance(kind, str):
            raise ValueError("invalid report event type")
        if kind == "CollectReport":
            if event.get("outcome") != "passed":
                raise ValueError("nonpassing collection outcome")
            continue
        if kind not in ("TestReport", "SubTestReport"):
            if "outcome" in event:
                raise ValueError("unknown outcome-bearing report")
            continue
        node = event.get("nodeid")
        event_properties = event.get("user_properties")
        if not isinstance(event_properties, list):
            raise ValueError("missing pytest run marker and node ID properties")
        marker, source_node = evidence_properties(event_properties)
        if marker != run_id:
            raise ValueError("pytest report log run marker differs from JUnit")
        if source_node != node or source_node not in nodes or event.get("outcome") != "passed":
            raise ValueError("unmatched test identity or nonpassing outcome")
        phase = event.get("when")
        if kind == "TestReport":
            if phase not in ("setup", "call", "teardown"):
                raise ValueError("unrecognized parent phase")
            phases[source_node, phase] += 1
            continue
        context = event.get("_subtest.context")
        if phase != "call" or not isinstance(context, dict):
            raise ValueError("missing call-phase subtest identity")
        label = context.get("msg")
        params = context.get("kwargs")
        if (label is not None and not isinstance(label, str)) or not isinstance(params, dict):
            raise ValueError("invalid subtest context")
        if "msg" not in context or any(not isinstance(value, str) for value in params.values()):
            raise ValueError("invalid subtest context")
        subtest = (source_node, label, tuple(sorted(params.items())))
        if subtest in subtests:
            raise ValueError("duplicate subtest identity")
        subtests.add(subtest)

    expected_phases = Counter((node, phase) for node in nodes for phase in ("setup", "call", "teardown"))
    if phases != expected_phases:
        raise ValueError("parent phases disagree with JUnit")
    if not subtests or suite.get("tests") != str(len(cases) + len(subtests)):
        raise ValueError("subtest outcomes do not reconcile the suite total")
    return len(subtests)


def case_properties(case):
    """Property elements directly under one testcase. A namespace does not matter (proofscope)."""
    found = []
    for child in list(case):
        if local_name(child.tag) != "properties":
            continue
        for prop in list(child):
            if local_name(prop.tag) == "property":
                found.append(prop)
    return found


def case_stand_ins(case):
    """Reads proofscope_stand_in names on one testcase (proofscope)."""
    names = []
    for prop in case_properties(case):
        if prop.get("name") != "proofscope_stand_in":
            continue
        value = prop.get("value")
        if not isinstance(value, str):
            continue
        value = value.strip()
        if value == "":
            continue
        names.append(value)
    return names


def case_revisions(case):
    """Reads proofscope_revision values on one testcase (proofscope)."""
    values = []
    for prop in case.findall("properties/property"):
        if prop.get("name") != "proofscope_revision":
            continue
        value = prop.get("value")
        values.append(value if isinstance(value, str) else "")
    return values


def report_log_revisions(path):
    """Reads proofscope_revision from stamped report-log events (proofscope)."""
    with Path(path).open(encoding="utf-8") as stream:
        events = [json.loads(line, object_pairs_hook=unique_json_fields) for line in stream]
    found = []
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("expected a JSON-lines object for each event")
        if "user_properties" not in event:
            continue
        props = event["user_properties"]
        if not isinstance(props, list):
            raise ValueError("invalid evidence property")
        stamped = False
        values = []
        for pair in props:
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError("invalid evidence property")
            name, value = pair
            if name in ("proofscope_run_id", "proofscope_nodeid"):
                stamped = True
            if name == "proofscope_revision":
                values.append(value if isinstance(value, str) else "")
        if not stamped and not values:
            continue
        if not values:
            found.append(None)
        else:
            found.extend(values)
    return found


def revision_verdict(expect, observations):
    """Says whether the stamped revisions match, disagree, or are missing (proofscope)."""
    missing = any(item is None or item == "" for item in observations)
    found = sorted({item for item in observations if isinstance(item, str) and item != ""})
    if missing or not found:
        return "unknown", [f"revision missing: expected {expect}"]
    if found != [expect]:
        shown = " ".join(show_field(item) for item in found)
        return "mismatch", [f"revision mismatch: expected {expect}, found {shown}"]
    return "match", []


def load_results(paths, pytest_report_log=None, revisions=None, stand_ins=None):
    """Reads every testcase once from each result file (proofscope)."""
    records = []
    unsupported = []
    notes = []
    revision_read_error = None
    if pytest_report_log is not None and len(paths) != 1:
        raise ValueError("pytest report log requires exactly one JUnit result")
    if revisions is not None and pytest_report_log is not None:
        try:
            revisions.extend(report_log_revisions(pytest_report_log))
        except (OSError, ValueError) as error:
            revisions.append(None)
            revision_read_error = error
    for path in paths:
        file_path = Path(path)
        try:
            data = file_path.read_bytes()
        except OSError as error:
            raise ValueError(f"cannot read result {path}: {error.strerror}") from error
        if document_type(data):
            raise ValueError(f"result {path} contains a document type")
        try:
            root = ET.fromstring(data)
        except ET.ParseError as error:
            raise ValueError(f"result {path} is not XML: {error}") from error
        if local_name(root.tag) not in {"testsuite", "testsuites"}:
            raise ValueError(f"result {path} root is not a testsuite")
        parents = parents_of(root)
        suite_error = loose_marker(root, parents)
        if suite_error:
            unsupported.append(f"suite error in {path}")
        suites = [element for element in root.iter() if local_name(element.tag) == "testsuite"]
        cases = [element for element in root.iter() if local_name(element.tag) == "testcase"]
        subtests = 0
        if pytest_report_log is not None:
            try:
                if len(suites) != 1 or len(suites[0].findall("testcase")) != len(cases):
                    raise ValueError("expected one suite with direct testcase records")
                subtests = pytest_subtest_evidence(pytest_report_log, suites[0])
            except (OSError, ValueError) as error:
                unsupported.append("pytest report log: " + show_field(str(error)))
                revision_read_error = None
            else:
                notes.append(f"pytest report log: {len(cases)} parent cases, {subtests} passing subtests")
            if revision_read_error is not None:
                unsupported.append("pytest report log: " + show_field(str(revision_read_error)))
                revision_read_error = None
        gaps = [detail for suite in suites for detail in suite_count_gaps(suite, subtests)]
        if gaps:
            unsupported.append(f"counts disagree in {path} (" + "; ".join(gaps) + ")")
        if not cases and not suite_error and not gaps:
            raise ValueError(f"result {path} has no testcase")
        for case in cases:
            classname = case.attrib.get("classname", "")
            name = case.attrib.get("name", "")
            if classname == "" or name == "":
                raise ValueError(f"result {path} has a testcase without classname and name")
            kind = outcome(case, parents)
            identity = (classname, name)
            records.append((identity, kind))
            if revisions is not None:
                values = case_revisions(case)
                if values:
                    revisions.extend(values)
                else:
                    revisions.append(None)
            if stand_ins is not None:
                stand_ins.extend(case_stand_ins(case))
            if kind == "unsupported":
                unsupported.append("unsupported record " + identity_text(identity))
    return records, unsupported, notes


def is_test_file(path):
    """Says whether a path is a test file the change line should name (proofscope)."""
    name = Path(path).name
    return (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")


def paths_from_diff(payload):
    """Decodes NUL-delimited git name-status records into test paths (proofscope)."""
    if payload.endswith(b"\0"):
        payload = payload[:-1]
    if payload == b"":
        return []
    parts = payload.split(b"\0")
    if len(parts) % 2 != 0:
        raise UnicodeError("incomplete name-status record")
    names = []
    for index in range(0, len(parts), 2):
        status = parts[index].decode("ascii")
        path = parts[index + 1].decode("utf-8")
        if status not in ("D", "M"):
            continue
        if is_test_file(path):
            names.append(path)
    return names


def changed_tests_line(base):
    """Names test files edited or removed since base. A miss does not fail the check (proofscope)."""
    if not isinstance(base, str) or base.strip() == "":
        return "tests changed by this change: unknown"
    try:
        shown = subprocess.run(
            ["git", "rev-parse", "--verify", "--end-of-options", base + "^{commit}"],
            capture_output=True,
            text=True,
        )
        if shown.returncode != 0:
            return "tests changed by this change: unknown"
        diff = subprocess.run(
            [
                "git",
                "diff",
                "-z",
                "--no-renames",
                "--name-status",
                "--diff-filter=DM",
                shown.stdout.strip(),
                "HEAD",
            ],
            capture_output=True,
        )
        if diff.returncode != 0:
            return "tests changed by this change: unknown"
        names = paths_from_diff(diff.stdout)
    except (OSError, UnicodeError):
        return "tests changed by this change: unknown"
    names = sorted(set(names))
    if not names:
        return "tests changed by this change: none"
    return "tests changed by this change: " + ", ".join(names)


def check(expected_path, result_paths, *, pytest_report_log=None, expect_revision=None, base=None):
    """Compares expected runs and skips with the results and returns an exit code and a report (proofscope, a126)."""
    if expect_revision is not None and re.fullmatch(r"[0-9a-f]{40}", expect_revision) is None:
        return 2, "proofscope: input\nexpect-revision must be 40 lowercase hex characters\n"
    revisions = [] if expect_revision is not None else None
    stand_ins = []
    try:
        expected, expected_skips = load_expected(expected_path)
        records, unsupported, notes = load_results(
            result_paths, pytest_report_log, revisions, stand_ins
        )
    except ValueError as error:
        return 2, "proofscope: input\n" + str(error) + "\n"
    passed = Counter(identity for identity, kind in records if kind == "passed")
    skipped = sorted(
        identity
        for identity, kind in records
        if kind == "skipped" and identity not in set(expected_skips)
    )
    failed = sorted({identity for identity, kind in records if kind == "failed"})
    skipped_set = set(skipped)
    failed_set = set(failed)
    unsupported_ids = {identity for identity, kind in records if kind == "unsupported"}
    observed = Counter(identity for identity, _kind in records)
    expected_set = set(expected) | set(expected_skips)
    not_skipped = []
    for identity in expected_skips:
        kinds = [kind for ident, kind in records if ident == identity]
        if kinds != ["skipped"]:
            not_skipped.append(identity)
    not_skipped = sorted(not_skipped)
    missing = sorted(
        identity
        for identity in expected
        if passed[identity] == 0
        and identity not in skipped_set
        and identity not in failed_set
        and identity not in unsupported_ids
    )
    extra = sorted(identity for identity in observed if identity not in expected_set)
    duplicated = sorted(identity for identity, count in observed.items() if count > 1)
    sections = [
        ("missing", missing, None),
        ("extra", extra, None),
        ("duplicated", duplicated, observed),
        ("skipped", skipped, None),
        ("not-skipped", not_skipped, None),
        ("failed", failed, None),
    ]
    unsupported = sorted(unsupported)
    gap = any(items for _title, items, _counts in sections) or bool(unsupported)
    lines = ["proofscope: gap" if gap else "proofscope: ok", *notes]
    shown_names = sorted(set(stand_ins))
    shown = ", ".join(show_field(name) for name in shown_names)
    if shown and not gap:
        lines[0] = "proofscope: ok, with stand-ins: " + shown
    elif shown:
        lines.insert(1, "stand-ins: " + shown)
    if expect_revision is not None:
        status, extra = revision_verdict(expect_revision, revisions)
        if status != "match":
            if shown and lines[0].startswith("proofscope: ok"):
                lines[0] = "proofscope: unknown" if status == "unknown" else "proofscope: gap"
                lines.insert(1, "stand-ins: " + shown)
            else:
                lines[0] = "proofscope: unknown" if status == "unknown" else "proofscope: gap"
            gap = True
            insert_at = 2 if shown else 1
            for offset, line in enumerate(extra, start=insert_at):
                lines.insert(offset, line)
    if base is not None:
        lines.append(changed_tests_line(base))
    lines.append(f"unsupported: {len(unsupported)}")
    for item in unsupported:
        lines.append(item)
    for title, items, counts in sections:
        lines.append(f"{title}: {len(items)}")
        for identity in items:
            if counts is None:
                lines.append(identity_text(identity))
            else:
                lines.append(identity_text(identity) + f" count {counts[identity]}")
    return (1 if gap else 0), "\n".join(lines) + "\n"


def collected_footer(line):
    """Says whether a line is pytest's collected-tests summary (g35)."""
    parts = line.split(" ")
    if len(parts) < 3:
        return False
    if not parts[0].isdigit():
        return False
    if parts[1] not in ("test", "tests"):
        return False
    return parts[2] == "collected"


def identity_from_node(line):
    """Turns one pytest node id into classname, tab, name (g35)."""
    head, bracket, tail = line.partition("[")
    if "::" not in head:
        return None
    path, sep, rest = head.partition("::")
    if sep != "::":
        return None
    if not path.endswith(".py"):
        return None
    if path.startswith("/") or " " in path:
        return None
    module = path[:-3].replace("/", ".")
    if module == "" or module.startswith("."):
        return None
    if rest == "":
        return None
    pieces = rest.split("::")
    if any(piece == "" for piece in pieces):
        return None
    name = pieces[-1] + bracket + tail
    classes = pieces[:-1]
    classname = module
    if classes:
        classname = module + "." + ".".join(classes)
    return classname + "\t" + name


def list_collected(text):
    """Turns pytest --collect-only -q text into an expected list (g35)."""
    rows = []
    saw_footer = False
    for raw in text.splitlines():
        line = raw.strip()
        if line == "":
            continue
        if line.startswith("no tests collected"):
            continue
        if collected_footer(line):
            saw_footer = True
            continue
        identity = identity_from_node(line)
        if identity is None:
            return 2, "proofscope: input\nnot a collected test: " + line + "\n"
        rows.append(identity)
    if not saw_footer or not rows:
        return 2, "proofscope: input\nno tests collected\n"
    return 0, "\n".join(rows) + "\n"


def main(argv=None):
    """Runs one check, or writes an expected list, from the command line (proofscope, g35)."""
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except (AttributeError, OSError):
        pass
    incoming = sys.argv[1:] if argv is None else list(argv)
    if incoming[:1] == ["list"]:
        if len(incoming) != 1:
            sys.stdout.write("proofscope: input\nlist reads the collected tests on standard input\n")
            return 2
        code, report = list_collected(sys.stdin.read())
        sys.stdout.write(report)
        return code
    parser = argparse.ArgumentParser(prog="proofscope")
    parser.add_argument("--expected", required=True, action="append")
    parser.add_argument("--results", required=True, action="append")
    parser.add_argument("--pytest-report-log", help="pytest 9 report-log JSONL stamped by proofscope_pytest in the same invocation as JUnit")
    parser.add_argument("--expect-revision", help="40 lowercase hex characters the results must all carry")
    parser.add_argument("--base", help="commit the checked change started from; names test files it edited or removed")
    args = parser.parse_args(incoming)
    if args.expect_revision is not None and re.fullmatch(r"[0-9a-f]{40}", args.expect_revision) is None:
        sys.stdout.write("proofscope: input\nexpect-revision must be 40 lowercase hex characters\n")
        return 2
    if len(args.expected) != 1:
        sys.stdout.write("proofscope: input\none expected list only\n")
        return 2
    code, report = check(
        args.expected[0],
        args.results,
        pytest_report_log=args.pytest_report_log,
        expect_revision=args.expect_revision,
        base=args.base,
    )
    sys.stdout.write(report)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
