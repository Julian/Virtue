"""
Outputting and reporting for virtuous test runs.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from traceback import format_exception
from types import TracebackType
from typing import IO, Any, ClassVar
import json
import sys
import time
import unittest

from rpds import HashTrieMap, Queue
import attrs


@attrs.frozen
class _DelayedMessage:
    """
    A test status message that will be shown at the end of a run.
    """

    width: int
    status: str
    subject: unittest.TestCase
    body: str = ""

    def lines(self) -> Iterator[str]:
        yield "=" * self.width
        yield "\n"
        yield self.status
        yield "\n"
        if self.body:
            yield self.body


class Outputter:
    """
    An outputter converts test results to renderable strings.
    """

    FAILED, PASSED = "FAILED", "PASSED"
    ERROR, FAIL, OK, SKIPPED = "[ERROR]", "[FAIL]", "[OK]", "[SKIPPED]"
    EXPECTED_FAILURE, UNEXPECTED_SUCCESS = "[XFAIL]", "[UNEXPECTED SUCCESS]"

    _error: str
    _fail: str
    _failed: str
    _ok: str
    _passed: str
    _skipped: str
    _unexpected_success: str
    _expected_failure: str

    _COLORS: ClassVar[list[tuple[str, str, str]]] = [
        ("_error", "RED", "E"),
        ("_fail", "RED", "F"),
        ("_failed", "RED", FAILED),
        ("_ok", "GREEN", "."),
        ("_passed", "GREEN", PASSED),
        ("_skipped", "BLUE", "s"),
        ("_unexpected_success", "YELLOW", "u"),
        ("_expected_failure", "BLUE", "x"),
    ]

    def __init__(self, colored: bool = True, line_width: int = 120) -> None:
        self.line_width = line_width
        self._column = 0

        if colored:
            from colorama import Fore, Style  # noqa: PLC0415

            for attribute, color, text in self._COLORS:
                color = getattr(Fore, color)
                message = f"{Style.BRIGHT}{color}{text}{Style.RESET_ALL}"
                setattr(self, attribute, message)
        else:
            for attribute, _, text in self._COLORS:
                setattr(self, attribute, text)

        self._later: dict[str, defaultdict[str, list[_DelayedMessage]]] = {
            status: defaultdict(list)
            for status in [
                self.SKIPPED,
                self.EXPECTED_FAILURE,
                self.FAIL,
                self.UNEXPECTED_SUCCESS,
                self.ERROR,
            ]
        }

    def _show_later(
        self,
        status: str,
        subject: unittest.TestCase,
        body: str = "",
    ) -> None:
        message = _DelayedMessage(
            width=self.line_width,
            status=status,
            subject=subject,
            body=body,
        )
        self._later[message.status][message.body].append(message)

    def _dot(self, symbol: str) -> Iterator[str]:
        if self._column and self._column % self.line_width == 0:
            yield "\n"
        self._column += 1
        yield symbol

    def run_started(self) -> Iterable[str] | None:
        """
        Output nothing.
        """

    def run_stopped(
        self,
        recorder: "Recorder",
        runtime: float,
    ) -> Iterator[str]:
        """
        Output all the messages stored for later, as well as a final summary.
        """
        if self._column:
            yield "\n"
        yield from self._summarize(recorder, runtime)

    def _summarize(
        self,
        recorder: "Recorder",
        runtime: float,
    ) -> Iterator[str]:
        for status in self._later.values():
            for messages in status.values():
                if not messages:
                    continue
                yield "\n"
                yield from messages[0].lines()
                for message in messages:
                    yield "\n"
                    yield message.subject.id()

        yield "\n"
        yield "-" * self.line_width

        count = recorder.testsRun
        tests = "tests" if count != 1 else "test"

        subcount = recorder.subtests
        if subcount:
            pluralized = "subtests" if subcount != 1 else "subtest"
            subtests = f" with {subcount} {pluralized}"
        else:
            subtests = ""

        yield f"\nRan {count} {tests}{subtests} in {runtime:.3f}s\n\n"
        if recorder.wasSuccessful():
            yield self._passed
        else:
            yield self._failed

        if recorder.testsRun:
            yield " ("
            summary = []
            for attribute in (
                "successes",
                "skips",
                "failures",
                "errors",
                "expected_failures",
                "unexpected_successes",
                "subtest_failures",
                "subtest_errors",
            ):
                subcount = len(getattr(recorder, attribute))
                if subcount:
                    summary.append(f"{attribute}={subcount}")
            yield ", ".join(summary)
            yield ")"

        yield "\n"

    def test_started(self, test: unittest.TestCase) -> Iterable[str] | None:
        """
        Output nothing.
        """

    def test_stopped(self, test: unittest.TestCase) -> Iterable[str] | None:
        """
        Output nothing.
        """

    def test_errored(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> Iterable[str]:
        """
        Output an error.
        """
        self._show_later(
            status=self.ERROR,
            body="".join(format_exception(*exc_info)),
            subject=test,
        )
        return self._dot(self._error)

    def test_failed(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> Iterable[str]:
        """
        Output a failure.
        """
        self._show_later(
            status=self.FAIL,
            body="".join(format_exception(*exc_info)),
            subject=test,
        )
        return self._dot(self._fail)

    def test_skipped(
        self,
        test: unittest.TestCase,
        reason: str,
    ) -> Iterable[str]:
        """
        Output a skip.
        """
        self._show_later(status=self.SKIPPED, body=reason, subject=test)
        return self._dot(self._skipped)

    def test_expectedly_failed(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> Iterable[str]:
        """
        Output an expected failure.
        """
        self._show_later(status=self.EXPECTED_FAILURE, subject=test)
        return self._dot(self._expected_failure)

    def test_unexpectedly_succeeded(
        self,
        test: unittest.TestCase,
    ) -> Iterable[str]:
        """
        Output an unexpected success.
        """
        self._show_later(status=self.UNEXPECTED_SUCCESS, subject=test)
        return self._dot(self._unexpected_success)

    def test_succeeded(self, test: unittest.TestCase) -> Iterable[str]:
        """
        Output a success.
        """
        return self._dot(self._ok)

    def subtest_succeeded(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
    ) -> Iterable[str] | None:
        """
        Output nothing.
        """

    def subtest_failed(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> Iterable[str]:
        """
        Output a failed subtest.
        """
        self._show_later(
            status=self.FAIL,
            body="".join(format_exception(*exc_info)),
            subject=subtest,
        )
        return self._dot(self._fail)

    def subtest_errored(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> Iterable[str]:
        """
        Output an errored subtest.
        """
        self._show_later(
            status=self.ERROR,
            body="".join(format_exception(*exc_info)),
            subject=subtest,
        )
        return self._dot(self._error)


class TreeOutputter(Outputter):
    """
    An outputter that renders a tree of modules, classes and test methods.
    """

    _last_test_class: type[unittest.TestCase] | None = None
    _last_test_module: str | None = None
    _current_subtests_test: str | None = None

    _COLORS: ClassVar[list[tuple[str, str, str]]] = [
        ("_error", "RED", Outputter.ERROR),
        ("_fail", "RED", Outputter.FAIL),
        ("_failed", "RED", Outputter.FAILED),
        ("_ok", "GREEN", Outputter.OK),
        ("_passed", "GREEN", Outputter.PASSED),
        ("_skipped", "BLUE", Outputter.SKIPPED),
        ("_unexpected_success", "YELLOW", Outputter.UNEXPECTED_SUCCESS),
        ("_expected_failure", "BLUE", Outputter.EXPECTED_FAILURE),
    ]

    def __init__(
        self,
        colored: bool = True,
        line_width: int = 120,
        indent: str = " " * 2,
    ) -> None:
        super().__init__(colored=colored, line_width=line_width)
        self.indent = indent

    def run_stopped(
        self,
        recorder: "Recorder",
        runtime: float,
    ) -> Iterator[str]:
        """
        Output all the messages stored for later, as well as a final summary.
        """
        yield from self._summarize(recorder, runtime)

    def test_started(self, test: unittest.TestCase) -> Iterator[str]:
        """
        Output the test name.
        """
        cls = test.__class__
        module = cls.__module__

        if self._last_test_module != module:
            self._last_test_module = module
            yield module
            yield "\n"

        if self._last_test_class != cls:
            self._last_test_class = cls
            yield self.indent
            yield cls.__name__
            yield "\n"

    def test_errored(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> str:
        """
        Output an error.
        """
        self._show_later(
            status=self.ERROR,
            body="".join(format_exception(*exc_info)),
            subject=test,
        )
        return self._format_line(test, self._error)

    def test_failed(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> str:
        """
        Output a failure.
        """
        self._show_later(
            status=self.FAIL,
            body="".join(format_exception(*exc_info)),
            subject=test,
        )
        return self._format_line(test, self._fail)

    def test_skipped(self, test: unittest.TestCase, reason: str) -> str:
        """
        Output a skip.
        """
        self._show_later(status=self.SKIPPED, body=reason, subject=test)
        return self._format_line(test, self._skipped)

    def test_expectedly_failed(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> str:
        """
        Output an expected failure.
        """
        self._show_later(status=self.EXPECTED_FAILURE, subject=test)
        return self._format_line(test, self._expected_failure)

    def test_unexpectedly_succeeded(self, test: unittest.TestCase) -> str:
        """
        Output an unexpected success.
        """
        self._show_later(status=self.UNEXPECTED_SUCCESS, subject=test)
        return self._format_line(test, self._unexpected_success)

    def test_succeeded(self, test: unittest.TestCase) -> str:
        """
        Output a success.
        """
        return self._format_line(test, self._ok)

    def subtest_failed(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> str:
        """
        Output a failed subtest.
        """
        self._show_later(
            status=self.FAIL,
            body="".join(format_exception(*exc_info)),
            subject=subtest,
        )
        return self._format_subtest_result(test, subtest, self._fail)

    def subtest_errored(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> str:
        """
        Output an errored subtest.
        """
        self._show_later(
            status=self.ERROR,
            body="".join(format_exception(*exc_info)),
            subject=subtest,
        )
        return self._format_subtest_result(test, subtest, self._error)

    def _format_line(self, test: unittest.TestCase, result: str) -> str:
        before = f"{self.indent}{self.indent}{test._testMethodName} ..."
        return self._pad_center(left=before, right=result) + "\n"

    def _format_subtest_result(
        self,
        test: unittest.TestCase,
        subtest: Any,
        result: str,
    ) -> str:
        if self._current_subtests_test != test.id():
            before = f"{self.indent}{self.indent}{test._testMethodName}\n"
        else:
            before = ""
        self._current_subtests_test = test.id()
        line = f"{self.indent * 3}{subtest._subDescription()[1:-1]} ..."
        return f"{before}{self._pad_center(left=line, right=result)}\n"

    def _pad_center(self, left: str, right: str) -> str:
        space = self.line_width - len(left) - len(right)
        return left + " " * space + right


@attrs.define
class JSONOutputter:
    """
    An outputter that renders test results as machine-parseable JSON.
    """

    _tests: dict[str, dict[str, str]] = attrs.field(
        factory=dict,
        init=False,
        repr=False,
    )

    def run_started(self) -> None:
        """
        Output nothing.
        """

    def run_stopped(
        self,
        recorder: "Recorder",
        runtime: float,
    ) -> Iterator[str]:
        """
        Output the complete test run report as JSON.
        """
        payload = {
            "successful": recorder.wasSuccessful(),
            "tests_run": recorder.testsRun,
            "subtests": recorder.subtests,
            "runtime": runtime,
            "tests": self._tests,
        }
        yield json.dumps(payload)
        yield "\n"

    def test_started(self, test: unittest.TestCase) -> None:
        """
        Output nothing.
        """

    def test_stopped(self, test: unittest.TestCase) -> None:
        """
        Output nothing.
        """

    def test_errored(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        """
        Record an error.
        """
        self._tests[test.id()] = {
            "status": "errored",
            "traceback": "".join(format_exception(*exc_info)),
        }

    def test_failed(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        """
        Record a failure.
        """
        self._tests[test.id()] = {
            "status": "failed",
            "traceback": "".join(format_exception(*exc_info)),
        }

    def test_skipped(self, test: unittest.TestCase, reason: str) -> None:
        """
        Record a skip.
        """
        self._tests[test.id()] = {
            "status": "skipped",
            "reason": reason,
        }

    def test_expectedly_failed(
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        """
        Record an expected failure.
        """
        self._tests[test.id()] = {
            "status": "expected_failure",
            "traceback": "".join(format_exception(*exc_info)),
        }

    def test_unexpectedly_succeeded(self, test: unittest.TestCase) -> None:
        """
        Record an unexpected success.
        """
        self._tests[test.id()] = {"status": "unexpected_success"}

    def test_succeeded(self, test: unittest.TestCase) -> None:
        """
        Record a success.
        """
        self._tests[test.id()] = {"status": "succeeded"}

    def subtest_succeeded(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
    ) -> None:
        """
        Record a passing subtest.
        """
        self._tests[subtest.id()] = {"status": "succeeded"}

    def subtest_failed(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        """
        Record a failed subtest.
        """
        self._tests[subtest.id()] = {
            "status": "failed",
            "traceback": "".join(format_exception(*exc_info)),
        }

    def subtest_errored(
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        """
        Record an errored subtest.
        """
        self._tests[subtest.id()] = {
            "status": "errored",
            "traceback": "".join(format_exception(*exc_info)),
        }


@attrs.define(slots=False)
class Counter:
    """
    A counter is a recorder that does not hold references to tests it sees.
    """

    errors: int = 0
    failures: int = 0
    skips: int = 0
    expected_failures: int = 0
    unexpected_successes: int = 0
    successes: int = 0

    subtest_successes: int = 0
    subtest_failures: int = 0
    subtest_errors: int = 0

    shouldStop: bool = attrs.field(
        default=False,
        init=False,
        repr=False,
        eq=False,
    )

    @property
    def count(self) -> int:
        """
        Return a total count of all tests.
        """
        return sum(attrs.astuple(self, filter=lambda f, _: f.init))

    testsRun = count

    def startTest(self, test: Any) -> None:  # noqa: D102
        pass

    def stopTest(self, test: Any) -> None:  # noqa: D102
        pass

    def addError(self, test: Any, exc_info: Any) -> None:  # noqa: D102
        self.errors += 1

    def addFailure(self, test: Any, exc_info: Any) -> None:  # noqa: D102
        self.failures += 1

    def addSkip(self, test: Any, reason: str) -> None:  # noqa: D102
        self.skips += 1

    def addExpectedFailure(self, *args: Any, **kwargs: Any) -> None:  # noqa: D102
        self.expected_failures += 1

    def addUnexpectedSuccess(self, test: Any) -> None:  # noqa: D102
        self.unexpected_successes += 1

    def addSuccess(self, test: Any) -> None:  # noqa: D102
        self.successes += 1

    def addDuration(self, test: Any, elapsed: float) -> None:  # noqa: D102
        pass

    def addSubTest(  # noqa: D102
        self,
        test: Any,
        subtest: Any,
        outcome: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ]
        | None,
    ) -> None:
        if outcome is None:
            self.subtest_successes += 1
        elif outcome[0] is not None and issubclass(
            outcome[0],
            test.failureException,
        ):
            self.subtest_failures += 1
        else:
            self.subtest_errors += 1

    def wasSuccessful(self) -> bool:  # noqa: D102
        return not (
            self.errors
            or self.failures
            or self.unexpected_successes
            or self.subtest_failures
            or self.subtest_errors
        )


@attrs.define(slots=False)
class Recorder:
    """
    Record test results for later inspection.
    """

    errors: "Queue[tuple[Any, Any]]" = Queue()
    failures: "Queue[tuple[Any, Any]]" = Queue()
    skips: "Queue[Any]" = Queue()
    successes: "Queue[Any]" = Queue()
    expected_failures: "Queue[tuple[Any, Any]]" = Queue()
    unexpected_successes: "Queue[Any]" = Queue()

    subtest_successes: "HashTrieMap[Any, Queue[Any]]" = HashTrieMap()
    subtest_failures: "HashTrieMap[Any, Queue[Any]]" = HashTrieMap()
    subtest_errors: "HashTrieMap[Any, Queue[Any]]" = HashTrieMap()

    shouldStop: bool = attrs.field(
        default=False,
        init=False,
        repr=False,
        eq=False,
    )

    @property
    def testsRun(self) -> int:  # noqa: D102
        fields = attrs.astuple(
            self,
            recurse=False,
            filter=lambda f, _: f.init and not f.name.startswith("subtest_"),
        )
        # It seems addSuccess is called for tests with all passing subtests
        # but the reverse isn't true if a subtest fails...
        tests_with_subtests = len(
            self.subtest_failures.keys() | self.subtest_errors.keys(),
        )
        return sum(len(each) for each in fields) + tests_with_subtests

    @property
    def subtests(self) -> int:  # noqa: D102
        return sum(
            1
            for each in (
                self.subtest_successes,
                self.subtest_failures,
                self.subtest_errors,
            )
            for value in each.values()
            for _ in value
        )

    def startTestRun(self) -> None:  # noqa: D102
        pass

    def stopTestRun(self) -> None:  # noqa: D102
        pass

    def startTest(self, test: Any) -> None:  # noqa: D102
        pass

    def stopTest(self, test: Any) -> None:  # noqa: D102
        pass

    def addError(self, test: Any, exc_info: Any) -> None:  # noqa: D102
        self.errors = self.errors.enqueue((test, exc_info))

    def addFailure(self, test: Any, exc_info: Any) -> None:  # noqa: D102
        self.failures = self.failures.enqueue((test, exc_info))

    def addExpectedFailure(  # noqa: D102
        self,
        test: Any,
        exc_info: Any,
    ) -> None:
        self.expected_failures = self.expected_failures.enqueue(
            (test, exc_info),
        )

    def addSkip(self, test: Any, reason: str) -> None:  # noqa: D102
        self.skips = self.skips.enqueue(test)

    def addUnexpectedSuccess(self, test: Any) -> None:  # noqa: D102
        self.unexpected_successes = self.unexpected_successes.enqueue(test)

    def addSuccess(self, test: Any) -> None:  # noqa: D102
        self.successes = self.successes.enqueue(test)

    def addDuration(self, test: Any, elapsed: float) -> None:  # noqa: D102
        pass

    def addSubTest(  # noqa: D102
        self,
        test: Any,
        subtest: Any,
        outcome: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ]
        | None,
    ) -> None:
        if outcome is None:
            self.subtest_successes = self.subtest_successes.insert(
                test,
                self.subtest_successes.get(test, Queue()).enqueue(subtest),
            )
        elif outcome[0] is not None and issubclass(
            outcome[0],
            test.failureException,
        ):
            self.subtest_failures = self.subtest_failures.insert(
                test,
                self.subtest_failures.get(test, Queue()).enqueue(subtest),
            )
        else:
            self.subtest_errors = self.subtest_errors.insert(
                test,
                self.subtest_errors.get(test, Queue()).enqueue(subtest),
            )

    def wasSuccessful(self) -> bool:  # noqa: D102
        return not (
            self.errors
            or self.failures
            or self.unexpected_successes
            or self.subtest_failures
            or self.subtest_errors
        )


@attrs.define(slots=False)
class ComponentizedReporter:
    """
    Combine together outputting and recording capabilities.
    """

    outputter: Any = attrs.field(factory=Outputter)
    recorder: Recorder = attrs.field(factory=Recorder, repr=False)
    stream: IO[str] = attrs.field(default=sys.stdout)
    _time: Callable[..., float] = attrs.field(default=time.time, repr=False)

    failfast: bool = attrs.field(  # FIXME: needed for subtests?
        default=False,
        init=False,
        repr=False,
        eq=False,
    )
    shouldStop: bool = attrs.field(
        default=False,
        init=False,
        repr=False,
        eq=False,
    )

    _start_time: float = attrs.field(init=False, repr=False, eq=False)

    @property
    def testsRun(self) -> int:  # noqa: D102
        return self.recorder.testsRun

    def startTestRun(self) -> None:  # noqa: D102
        self._start_time = self._time()
        self.recorder.startTestRun()
        self.stream.writelines(self.outputter.run_started() or "")

    def stopTestRun(self) -> None:  # noqa: D102
        self.recorder.stopTestRun()
        runtime = self._time() - self._start_time
        self.stream.writelines(
            self.outputter.run_stopped(self.recorder, runtime) or "",
        )

    def startTest(self, test: unittest.TestCase) -> None:  # noqa: D102
        self.recorder.startTest(test)
        self.stream.writelines(self.outputter.test_started(test) or "")

    def stopTest(self, test: unittest.TestCase) -> None:  # noqa: D102
        self.recorder.stopTest(test)
        self.stream.writelines(self.outputter.test_stopped(test) or "")

    def addError(  # noqa: D102
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        self.recorder.addError(test, exc_info)
        self.stream.writelines(
            self.outputter.test_errored(test, exc_info) or "",
        )

    def addFailure(  # noqa: D102
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        self.recorder.addFailure(test, exc_info)
        self.stream.writelines(
            self.outputter.test_failed(test, exc_info) or "",
        )

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:  # noqa: D102
        self.recorder.addSkip(test, reason)
        self.stream.writelines(self.outputter.test_skipped(test, reason) or "")

    def addExpectedFailure(  # noqa: D102
        self,
        test: unittest.TestCase,
        exc_info: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ],
    ) -> None:
        self.recorder.addExpectedFailure(test, exc_info)
        self.stream.writelines(
            self.outputter.test_expectedly_failed(test, exc_info) or "",
        )

    def addUnexpectedSuccess(self, test: unittest.TestCase) -> None:  # noqa: D102
        self.recorder.addUnexpectedSuccess(test)
        self.stream.writelines(
            self.outputter.test_unexpectedly_succeeded(test) or "",
        )

    def addSuccess(self, test: unittest.TestCase) -> None:  # noqa: D102
        self.recorder.addSuccess(test)
        self.stream.writelines(self.outputter.test_succeeded(test) or "")

    def addDuration(  # noqa: D102
        self,
        test: unittest.TestCase,
        elapsed: float,
    ) -> None:
        self.recorder.addDuration(test, elapsed)

    def addSubTest(  # noqa: D102
        self,
        test: unittest.TestCase,
        subtest: unittest.TestCase,
        outcome: tuple[
            type[BaseException] | None,
            BaseException | None,
            TracebackType | None,
        ]
        | None,
    ) -> None:
        self.recorder.addSubTest(test, subtest, outcome)
        if outcome is None:
            output = self.outputter.subtest_succeeded(test, subtest)
        elif outcome[0] is not None and issubclass(
            outcome[0],
            test.failureException,
        ):
            output = self.outputter.subtest_failed(test, subtest, outcome)
        else:
            output = self.outputter.subtest_errored(test, subtest, outcome)
        self.stream.writelines(output or "")

    def wasSuccessful(self) -> bool:  # noqa: D102
        return self.recorder.wasSuccessful()
