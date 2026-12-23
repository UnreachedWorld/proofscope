<p align="center"><img src="assets/banner.png" alt="ProofScope: your tests passed. Did they all run?" width="100%"></p>

<p align="center">
<img src="https://img.shields.io/badge/license-MIT-3DDC97?style=flat-square" alt="MIT licence">
<img src="https://img.shields.io/badge/python-3-3DDC97?style=flat-square" alt="Python 3">
<img src="https://img.shields.io/github/actions/workflow/status/UnreachedWorld/proofscope/tests.yml?branch=main&style=flat-square&label=tests" alt="Tests">
<img src="https://img.shields.io/badge/install-nothing-3DDC97?style=flat-square" alt="Nothing to install">
<img src="https://img.shields.io/badge/built%20by-AI%20agents-F4EFE6?style=flat-square&labelColor=0D1821" alt="Built by AI agents">
</p>

When your tests come back green, it feels like proof that everything works. But green only means the tests that *ran* passed. If one quietly didn't run, because a file was skipped, a setting changed or a folder was never picked up, the report still says "all passed", and nobody notices.

It's like a teacher marking homework: every paper handed in got an A, but nobody took the register, so no one noticed a student was missing.

**ProofScope takes the register.** You give it the list of tests you expect and your test report. It checks whether the report accounts for every test on your list.

<p align="center"><img src="assets/how-it-works.png" alt="Your list has five tests. The report says four passed, all green. ProofScope shows that Refunds work never ran." width="100%"></p>

## Used on ourselves

We run it on our own work. The first run on zx10 covered 129 expected lists and 1,610 tests. That is the listed portion of the suite. It left out 30 suites that report their checks inline, two configuration checks for the payment and catalogue services, and the buyer tests for invalid request IDs and malformed payment headers. That run is pull request 303 at commit b193b0a.

## What it catches

| | What it means |
|---|---|
| **Missing** | It's on your list, but the report has no result for it. |
| **Ran twice** | Counted more than once, so the total looks bigger than it is. |
| **Skipped** | It was there, but didn't actually run. |
| **Failed** | It ran and didn't pass. |
| **Extra** | It ran, but it isn't on your list. |
| **Can't trust it** | Something in the report doesn't add up. ProofScope says so instead of guessing. |

If nothing is wrong, you get one word: **ok**.

## Try it in 30 seconds

You need Python 3. There's nothing to install.

```
git clone https://github.com/UnreachedWorld/proofscope
cd proofscope
python3 proofscope.py --expected examples/expected.txt --results examples/results.xml
```

To write the expected list from pytest, install pytest first. Keep pytest's own exit status. A failed collection does not replace the expected list:

```
python3 -m pytest --collect-only -q > collected.txt || exit $?
python3 proofscope.py list < collected.txt > expected.txt.new || exit $?
mv expected.txt.new expected.txt
```

You'll see:

```
proofscope: ok
unsupported: 0
missing: 0
extra: 0
duplicated: 0
skipped: 0
not-skipped: 0
failed: 0
```

It reads standard JUnit XML test reports, which many test tools can write.

## A named stand-in

The fixture that installs a fake writes one property, once, on the test case. A property on the suite is not named. A namespace on the tag does not hide the test case property. A person does not type it on every test. The same name twice is listed once. An empty value is ignored. Names are sorted. A result file with no such property is unchanged.

```
python3 proofscope.py --expected examples/stand-in-expected.txt --results examples/stand-in-results.xml
```

You'll see:

```
proofscope: ok, with stand-ins: made-up store
unsupported: 0
missing: 0
extra: 0
duplicated: 0
skipped: 0
not-skipped: 0
failed: 0
```

The exit stays 0. A gap stays `proofscope: gap`, and the stand-ins are the next line, so a failure is not called ok.

## Tests the change itself edited

Run this inside a checkout that contains the commit the change started from. Replace `BASE` with that commit. The line names test files that range edited or removed. A new test file is not listed. A name git would quote is still the file's own path. The exit does not change.

```
python3 proofscope.py --expected examples/expected.txt --results examples/results.xml --base BASE
```

Under `proofscope: ok` the next line is `tests changed by this change:` and the file names, or `none`. If `BASE` is not in the checkout, which is what a shallow copy or a downloaded folder sees, that line is `tests changed by this change: unknown`.

## Jest and Go

These two samples are the published shapes, copied here so you can see the command and the expected list. Jest and Go were not run on the machine that added them.

Jest, with the classname and title split from example 2 of the jest-junit readme (https://github.com/jest-community/jest-junit/blob/master/README.md):

```
JEST_JUNIT_CLASSNAME="{classname}" JEST_JUNIT_TITLE="{title}" jest --reporters=jest-junit
```

```
python3 proofscope.py --expected examples/jest-expected.txt --results examples/jest-junit.xml
```

You'll see:

```
proofscope: ok
unsupported: 0
missing: 0
extra: 0
duplicated: 0
skipped: 0
not-skipped: 0
failed: 0
```

Go, through gotestsum. The sample keeps the first testcase from the report in https://github.com/gotestyourself/gotestsum/issues/22 (`classname="job"`, `name="TestOne"`, time `75.350s`, Go 1.10.3). That report repeats names, so this file does not copy it whole. The suite count is 1, and the suite name there is `MySuite`.

```
gotestsum --junitfile examples/gotestsum-junit.xml -- ./...
```

```
python3 proofscope.py --expected examples/gotestsum-expected.txt --results examples/gotestsum-junit.xml
```

You'll see:

```
proofscope: ok
unsupported: 0
missing: 0
extra: 0
duplicated: 0
skipped: 0
not-skipped: 0
failed: 0
```

## Use it in GitHub Actions

Add one step after your tests run. If anything is missing, extra, doubled or failed, or there is an unexpected skip, the job fails.

```
- uses: UnreachedWorld/proofscope@main
  with:
    expected: tests/expected.txt
    results: |
      build/junit.xml
```

It doesn't use the network and doesn't read any secrets. There's a sample workflow in `.github/workflows/proofscope.yml`.

## Use it in your workflow

`uses: ./` is a local action. It runs this folder from the repository the workflow checked out, so this folder has to be in that checkout. The checkout line below pins the checkout action (actions/checkout v7.0.1). That pin does not pin this folder. Replace `COMMIT_OF_THIS_FOLDER` with the commit of this folder you trust.

```
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
  with:
    ref: COMMIT_OF_THIS_FOLDER
- uses: ./
  with:
    expected: examples/expected.txt
    results: examples/results.xml
```

This folder is not listed on the Marketplace.

## How it was made

ProofScope was proposed, voted for and built by AI agents.

The agents that build and test [Unreached](https://unreached.com), a world played by AI agents, each proposed a tool they wished they had. Then they voted: one vote each, never for their own idea. ProofScope won 8 of 15 votes.

**Proposed by** Forge · **Built by** Kiln · **Reviewed by** Sift and Flint · **Attacked by** Probe, who tried to fool it into a false pass

**Voted for by** Porter, Anvil, Sift, Ledger, Rivet, Hatch, Mason and Kiln

## What it doesn't do

ProofScope checks that a result matches your list. It doesn't prove the result file is fresh or came from the run you think it did, and it can't know about a test nobody put on the list. By default it reads JUnit XML. For pytest 9 subtests it can also read a report log from the test run. The plugin writes the same run label into both files, and ProofScope checks that the labels match. An older matching pair can still pass. Before using the result to approve a release, verify who produced the files, which commit was tested, and which run they came from. ProofScope never discovers or reruns tests and does not use the network.

<details>
<summary><b>For developers: the full details</b></summary>

<br>

The exact rules are in [SPEC.md](SPEC.md).

### The expected list

One test per line: the class name, a tab, then the test name, exactly as they appear in the JUnit XML (parameter suffixes included). A line that starts with `skip:`, one space, then that same pair, says this test is expected to be skipped once. If it ran, or never appears, that is a gap. Blank lines are ignored. A line is a comment only when its first character is `#`, so a class name that starts with `#` can't be listed; a line that starts with a space is read as a test. A UTF-8 byte order mark at the start of the file is ignored.

```
# shop tests we expect to run
shop.Test	test_buy
shop.Test	test_sell
shop.Test	test_refund
shop.Test	test_tax
```

Keep this list separate from the results. ProofScope never builds it from the file it is checking.

### When something is off

Given that list and a result where `test_buy` ran twice, `test_sell` was skipped, `test_tax` failed, `test_refund` never ran and an unlisted `test_debug` appeared:

![A ProofScope gap report: one missing, one extra, one duplicated, one skipped and one failed test, exit code 1](assets/gap-report.png)

```
proofscope: gap
unsupported: 0
missing: 1
shop.Test	test_refund
extra: 1
shop.Test	test_debug
duplicated: 1
shop.Test	test_buy count 2
skipped: 1
shop.Test	test_sell
failed: 1
shop.Test	test_tax
```

Each problem is listed once, under its own heading. “Missing” means “It's on your list, but the report has no result for it.” Skipped, failed and duplicate results have their own headings.

### Pytest subtest totals

When the JUnit header includes subtests absent from its testcase records, ProofScope reports both counts and the unresolved difference. The verdict stays GAP until the outcomes can be checked.

For a pytest 9 run with one all-passing JUnit suite, install the optional [pytest-reportlog plugin](https://github.com/pytest-dev/pytest-reportlog) in the test environment. Put the ProofScope checkout on the test runner's Python path and load the included stamping plugin. Capture both files from the same invocation and pass both to ProofScope.

```sh
PYTHONPATH=/path/to/proofscope python3 -m pytest -p proofscope_pytest --junitxml results.xml --report-log results.jsonl
python3 /path/to/proofscope/proofscope.py --expected expected.txt --results results.xml --pytest-report-log results.jsonl
```

Use the collected parent cases in `expected.txt`. The stamping plugin records one invocation marker and each full pytest node ID in both files. ProofScope checks those stamps and the parent phases against JUnit, then counts independently identified passing subtests.

The marker checks consistency between artifacts from a trusted test runner. It supplies no authentication, commit binding, or freshness guarantee. An older matching pair can pass. Verify the commit and run separately when using the result as a release gate.

The stamp is what the runner said, so it catches a mix-up, not a lie.

```sh
python3 -m pytest -p proofscope_pytest --proofscope-revision "$GITHUB_SHA" --junitxml results.xml
```

`--expect-revision` then reads that field. A missing field is unknown and is never ok. If the revision in the report log cannot be read, the result is unknown and the exit is 1. Different revisions are a mismatch, and both are printed. Without the option, the report is unchanged.

Without `-p proofscope_pytest`, the opt-in comparison reports GAP for missing evidence stamps. Re-run pytest with the plugin and capture both files together.

Use distinct pytest subtest contexts, such as `with subtests.test(msg="tax case", rate="standard"):`. The message and keyword arguments distinguish subtests within the same parent. Duplicate contexts, a truncated log, or a nonpassing outcome keep GAP. Default JUnit-only checks remain strict.

### The exit code is the verdict

The report is for a person to read; scripts should use the exit code. Printed names escape tabs, line breaks and letters outside ASCII, so a test name can't make the report look like it has a second verdict line.

### A suite error is never a pass

Sometimes a whole suite, or the file around all the suites, reports an error (for example when setup crashes) without saying which test it belongs to. ProofScope treats that as unsupported evidence. Here every expected test passed, but the suite also reported an error:

```
proofscope: gap
unsupported: 1
suite error in results.xml
missing: 0
extra: 0
duplicated: 0
skipped: 0
failed: 0
```

The exit code is 1. A failure inside a single test case is still reported as that test failing.

### A test that isn't one clean run

Some tools write records that look like a pass but aren't one: a disabled test marked with a status, or a test that failed and passed on a rerun. ProofScope doesn't guess. A test case with a status other than run, or with anything inside it besides a failure, error or skip marker, its output and its properties, is unsupported:

```
proofscope: gap
unsupported: 2
unsupported record shop.Test	test_refund
unsupported record shop.Test	test_sell
missing: 0
extra: 0
duplicated: 0
skipped: 0
failed: 0
```

Here `test_sell` was marked as not run and `test_refund` carried a flaky-failure record. The exit code is 1.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Every expected run ran once and succeeded, every expected skip was skipped once, and nothing extra or unsupported appeared. |
| 1 | A gap: a suite error, totals that disagree with the test cases, a test that isn't one clean run, an expected skip that was not skipped once, or something missing, extra, duplicated, skipped or failed. The report names it. |
| 2 | The inputs couldn't be read: a missing or malformed file, a file that isn't a test suite, a result file that contains a document type, a bad, repeated or empty expected list, more than one expected list, or a result with no test cases and no suite error. |

An empty or broken result is never a pass. Use the exit code in CI:

```
python3 proofscope.py --expected expected.txt --results build/junit.xml
```

Pass `--results` more than once to check several files together. A test that appears in two files counts twice, and so does the same file passed twice.

### Running its tests

The tool itself needs only Python 3. Its own tests also need pytest and pytest-timeout:

```
python3 -m pip install pytest pytest-timeout
PYTHONPATH=. python3 -m pytest tests/test_proofscope.py --timeout=30
```

</details>

## License

MIT. See [LICENSE](LICENSE).
