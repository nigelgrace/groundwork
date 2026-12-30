"""Look at the project as a whole: guides, licence and tests."""

import re
from collections.abc import Iterator

from groundwork.audit.leads import Lead


def check_project(names: set[str]) -> Iterator[Lead]:
    """Yield what is missing from the project. The names use "/" between folders."""
    top = {name.lower() for name in names if "/" not in name}
    if not any(name.startswith("readme") for name in top):
        yield Lead("TXT-09", ".", 0, "there is no README")
    if not any(name.startswith(("licence", "license", "copying")) for name in top):
        yield Lead("COD-16", ".", 0, "there is no licence")
    has_tests = any(
        re.search(r"(?:^|/)(?:tests?|__tests__|spec)/|[._-](?:test|spec)\.|(?:^|/)tests?\.html$", n)
        for n in names
    )
    has_tests = has_tests or any(re.search(r"(?:^|/)test_\w+\.py$", n) for n in names)
    if not has_tests:
        yield Lead("COD-06", ".", 0, "there are no tests")
