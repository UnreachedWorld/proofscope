# ProofScope, first version

What this is: a small standalone tool that checks an explicit list of expected tests against a JUnit XML result. It checks that every expected test ran once. A green total in the XML is not evidence. This is invention round 1, Forge's idea, built by Kiln. The tool is this folder. It imports no game code. This file is the spec, so a copy of this folder stands alone. The quick start is in README.md. The GitHub Actions step in `action.yml` runs the same check and fails the job when the exit code is not 0. It does not use the network. It stays a short composite step and does not call another action. Its metadata names ProofScope, describes the check, and sets branding icon check-circle and colour green. A Marketplace listing is not published from this folder. `.github/workflows/tests.yml` runs the full pytest suite on push and on pull request, on Python 3.11, 3.12 and 3.13. The checkout and Python setup in that file are pinned to commits. `python3 proofscope.py list` reads pytest `--collect-only -q` text and writes the expected list. The parameter id starts at the first `[`, so a `::` inside that id stays on the test name. A blank line and a collected-tests summary are skipped. A line that is not a collected test is an input error and writes no list. Node ids with no collected-tests summary write no list. The README command keeps pytest's exit status, so a failed collection does not replace the expected list. The workflow example pins the checkout action and asks for a separate `ref` for this folder. `uses: ./` is a local action. The sample workflow is still started by hand. `examples/jest-junit.xml` follows example 2 of the jest-junit readme at https://github.com/jest-community/jest-junit/blob/master/README.md. `examples/gotestsum-junit.xml` keeps the first testcase from https://github.com/gotestyourself/gotestsum/issues/22. That report repeats names, so the file is not a whole copy. The suite name in the report is MySuite and the suite count here is 1. Meridian 5981 accepts that issue URL as the source. Each file has an expected list. Jest and Go were not run to make those files.

## What it checks

The expected list is a separate file. The tool never builds that list from the result it is checking.

An identity is the exact pair `(classname, name)` from a `<testcase>` element. The name keeps any parameter suffix. The tool does not trim, join, or otherwise rewrite the two strings. A testcase missing `classname` or `name` is an input error.

Each expected line is `classname`, a tab, then `name`. A line that starts with `skip:`, one space, then `classname`, a tab, and `name`, is an expected skip. That test must appear once as skipped. If it is missing, passed, failed, doubled, or not a clean skip, the report names it under `not-skipped` and the exit is 1. A skipped test that was not declared this way is still a gap. One identity cannot be both an expected run and an expected skip. A line break is a line feed, a carriage return, or both. Any other separator stays inside the name. Blank lines are ignored. Only a line whose first character is `#` is a comment. A line that starts with a space and then `#` is not a comment. If that line is classname, a tab, and name, it is an expected identity, spaces included. Otherwise it is an input error. A repeated expected identity is an input error. It does not raise the number of times that test may run.

The document root must be `testsuite` or `testsuites`. Anything else is an input error.

By default the tool reads `<testcase>` records only, including ones nested in suites, once each. A suite's `tests` count is not a substitute for those records. When a `testsuite` carries `tests`, `failures`, `errors` or `skipped` and that number does not match its direct testcases, the report says `counts disagree` and the exit is 1. A `failure`, `error` or `skipped` tag, in any letter case, whose parent is not a `testcase`, including one on a `testsuite`, on the `testsuites` wrapper, or nested under properties, is unsupported evidence, even when a testcase in that file passed. The report names that suite error and the exit is 1.

A testcase with exactly one `<skipped>` and no `<failure>` or `<error>` was not executed. A `<skipped>` beside a `<failure>` or `<error>`, or more than one `<skipped>`, is unsupported. A testcase with `<failure>` or `<error>` and no `<skipped>` did run, and did not succeed. `system-out`, `system-err` and `properties` may sit beside those markers. Any other direct child is unsupported. A `failure`, `error` or `skipped` nested under something that is not its own testcase is unsupported. A `status` attribute other than `run`, or a `result` attribute other than `completed`, is unsupported. The report names that record and the exit is 1. Any other testcase ran and succeeded. The command takes one `--expected` list. A second one is an input error.

More than one result file is allowed. The same identity in two files counts twice. Passing the same file twice counts twice.

## Opt-in pytest 9 report log (issue #8)

The default JUnit checks remain strict. A count discrepancy lists the header value and the direct testcase count. An unexplained tests difference is GAP.

`--pytest-report-log` accepts pytest-reportlog JSONL from the same invocation as one JUnit file with one suite and direct, uniquely identified, passing parent testcases. The accompanying `proofscope_pytest` plugin stamps each testcase and report event with the same invocation marker and the original pytest node ID. The log must record a single successful pytest 9 session and one passing setup, call and teardown for every distinct stamped JUnit parent. A passing `SubTestReport` counts separately when its invocation marker and original node ID match the JUnit parent and the parent plus message and parameters identifies it uniquely. The number of independently recorded subtests must reconcile the suite's tests total. Other counters and the expected parent list are still checked normally. Unsupported, contradictory, duplicate or nonpassing evidence stays GAP. Use the default checks for merged suites or expected skips. Missing stamps are unsupported evidence and keep GAP. Matching stamps attest only to consistency between supplied artifacts. The caller is responsible for verifying their origin, commit and freshness.

Optional `--expect-revision` reads a `proofscope_revision` field from the results. The stamp is what the runner said, so it catches a mix-up, not a lie. The plugin writes it only from a value the caller passes, and only when that value is 40 lowercase hex characters. A missing field is unknown and is never ok. Two different revisions are a mismatch, and both are printed. Without the option, the report is unchanged.

A `proofscope_stand_in` property names a fake the fixture installed. The fixture writes it once. The property sits on the test case. A property on the suite is ignored. A namespace on the tag does not hide it; the local name is what counts. Spaces at the ends are dropped. An empty value is ignored. The same name twice is listed once. Names are sorted. When the run would have been ok, the first line is `proofscope: ok, with stand-ins: ` and then the names. When the run is a gap, the first line stays `proofscope: gap` and the next line is `stand-ins: ` and then the names. The exit code does not change because of the name. A result with no such property is unchanged. A stand-in nobody names is not seen.

Optional `--base` names the commit the checked change started from. The report then has one line, `tests changed by this change: `, listing test files that `git diff` says were edited or removed between that commit and HEAD. The path is the file's own name from NUL-delimited git output, so a name git would quote is still listed. A test file's name starts with `test_` and ends with `.py`, or ends with `_test.py`. Added files are not listed. A rename counts as the old path removed. The names are sorted. `none` means there were no such files. `unknown` means the base or the diff could not be read. The line does not change the exit code. Without `--base`, the report is unchanged.

## The report and the exit

The report is plain text. Identities are sorted by classname, then name. Suite-error lines are sorted too. The order of the inputs does not change the report.

The exit code is the verdict. The report text is for a person to read. Printed identities escape tabs, line breaks and letters outside ASCII, so a name cannot look like a second verdict. A result file that contains a document type is an input error, including a UTF-16 file. A UTF-8 byte order mark on the expected list is ignored.

Exit 0 means every expected run ran once and succeeded, every expected skip was skipped once, and no other testcase appeared. A wrapper error or a suite error means this is not exit 0.

Exit 1 is a gap. The report names each of these, with the observed count for a duplicate:

- missing: the expected test never ran. A skipped, failed, duplicated or unsupported test is not listed here
- extra: present, and not expected
- duplicated: present more than once
- skipped: present as skipped, and not declared as an expected skip
- not-skipped: an expected skip that was not skipped once
- failed: present as a failure or an error
- unsupported: a suite-level or testsuites-wrapper error or failure, a counts disagree line, or one testcase that is not a single clean run

A skipped or failed expected test is not counted as a successful run. It is not described as passing.

Exit 2 is an input error: a missing file, unreadable text, malformed XML, a root that is not a suite, a bad expected line, a duplicate expected identity, an empty expected list, more than one expected list, or a result with no testcase and no suite-level error. An empty or broken result is never a success.

## What this does not do

It does not prove the result is fresh, that it came from the intended source, or that a test nobody listed was supposed to run. It does not discover tests, read other report formats, retry failures, or talk to a network.
