"""
Runners execute loaded tests.
"""

from collections.abc import Iterable
from typing import Any, overload
import unittest
import warnings

import attrs

from virtue.locators import ObjectLocator
from virtue.reporters import Counter


@overload
def run(
    tests: Iterable[str] = (),
    reporter: None = None,
    stop_after: int | None = None,
) -> Counter: ...


@overload
def run[R](
    tests: Iterable[str] = (),
    reporter: R = ...,
    stop_after: int | None = None,
) -> R: ...


def run(
    tests: Iterable[str] = (),
    reporter: Any = None,
    stop_after: int | None = None,
) -> Any:
    """
    Run the tests that are loaded by each of the strings provided.

    Arguments:

        tests (collections.abc.Iterable):

            the collection of tests (specified as `str` s) to run

        reporter (unittest.TestResult):

            a reporter to use for the run. If unprovided, the default is
            to return a `virtue.reporters.Counter` (which produces no
            output).

        stop_after (int):

            a number of non-successful tests to allow before stopping the run.

    """
    if reporter is None:
        reporter = Counter()
    if stop_after is not None:
        reporter = _StopAfterWrapper(reporter=reporter, limit=stop_after)

    locator = ObjectLocator()
    cases = (
        case
        for test in tests
        for loader in locator.locate_by_name(name=test)
        for case in loader.load()
    )
    suite = unittest.TestSuite(cases)
    getattr(reporter, "startTestRun", lambda: None)()
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        suite.run(reporter)  # ty: ignore[invalid-argument-type]
    getattr(reporter, "stopTestRun", lambda: None)()
    return reporter


@attrs.define(eq=False, slots=False)
class _StopAfterWrapper:  # noqa: PLW1641
    """
    Wrap a reporter to stop after a specified number of non-successes.

    """

    _limit: int
    _reporter: Any

    _seen: int = 0

    def __eq__(self, other: object) -> bool:
        return self._reporter == other

    def __ne__(self, other: object) -> bool:
        return not self == other

    def __getattr__(self, attr: str) -> Any:
        return getattr(self._reporter, attr)

    def addError(self, *args: Any, **kwargs: Any) -> None:
        self._see_nonsuccess()
        self._reporter.addError(*args, **kwargs)

    def addFailure(self, *args: Any, **kwargs: Any) -> None:
        self._see_nonsuccess()
        self._reporter.addFailure(*args, **kwargs)

    def addUnexpectedSuccess(self, *args: Any, **kwargs: Any) -> None:
        self._see_nonsuccess()
        self._reporter.addUnexpectedSuccess(*args, **kwargs)

    def _see_nonsuccess(self) -> None:
        self._seen += 1
        if self._seen == self._limit:
            self.shouldStop = True
