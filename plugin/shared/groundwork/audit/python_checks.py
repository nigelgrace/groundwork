"""Look for likely faults in Python code. The code is never run."""

import ast
from collections.abc import Iterator

from groundwork.audit.leads import Lead

WEB_CALLS = {"get", "post", "put", "patch", "delete", "head", "request", "urlopen"}
WEB_MODULES = {"requests", "httpx", "urllib.request", "request"}


def check_call(node: ast.Call) -> Iterator[tuple[str, str]]:
    """Yield the rule and note for each likely fault in one call."""
    name = ast.unparse(node.func)
    last = name.rpartition(".")[2]
    options = {k.arg for k in node.keywords}

    module = name.rpartition(".")[0]
    if last in WEB_CALLS and module in WEB_MODULES and "timeout" not in options:
        yield "SPD-04", "this request has no time limit"
    writes_text = last == "open" and not any(
        "b" in str(getattr(a, "value", "")) for a in node.args[1:2]
    )
    if name in {"open", "io.open"} and writes_text and "encoding" not in options:
        yield "COD-12", "without an encoding, accents can break on some computers"


def find_python_faults(path: str, text: str) -> Iterator[Lead]:
    """Yield each likely fault in one file."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for rule, note in check_call(node):
                yield Lead(rule, path, node.lineno, note)
        elif isinstance(node, ast.ExceptHandler):
            only_passes = all(isinstance(n, ast.Pass | ast.Continue) for n in node.body)
            if only_passes:
                yield Lead("COD-05", path, node.lineno, "this failure is hidden")
            elif node.type is None or ast.unparse(node.type) in {"Exception", "BaseException"}:
                yield Lead("COD-05", path, node.lineno, "this catches every kind of failure")
