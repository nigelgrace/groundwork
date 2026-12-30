"""Read Python code with Python's own parser. The code is never run."""

import ast
from collections.abc import Iterable
from dataclasses import dataclass, field

from groundwork.states.facts import BOTH_FLAGS, FileFacts, Value, Write


@dataclass
class Frame:
    """The function, class or file being read."""

    kind: str
    name: str
    own_names: set[str] = field(default_factory=set)
    self_name: str | None = None
    waits: int = 0
    late: bool = False


def names_set_in(function: ast.AST) -> set[str]:
    """Return the names that belong to a function, using Python's own rules."""
    owned: set[str] = set()
    shared: set[str] = set()
    todo = list(ast.iter_child_nodes(function))
    while todo:
        node = todo.pop()
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            owned.add(node.id)
        elif isinstance(node, ast.arg):
            owned.add(node.arg)
        elif isinstance(node, ast.Global | ast.Nonlocal):
            shared.update(node.names)
        # Names inside a nested function or class belong to that one instead.
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            continue
        todo.extend(ast.iter_child_nodes(node))
    return owned - shared


def constant_name(node: ast.expr) -> str | None:
    """Return names written as constants, such as Status.READY."""
    text = ast.unparse(node) if isinstance(node, ast.Attribute | ast.Name) else ""
    last = text.rpartition(".")[2]
    return text if len(last) > 1 and last.isupper() else None


def possible_values(node: ast.expr | None) -> tuple[Value, ...] | None:
    """Return every value an expression can have, or None if we cannot tell."""
    match node:
        case ast.Constant(value=None | bool() | str() as value):
            return (value,)
        case ast.Compare() | ast.UnaryOp(op=ast.Not()):
            return BOTH_FLAGS
        case ast.IfExp():
            first, second = possible_values(node.body), possible_values(node.orelse)
            return first + second if first and second else None
        case ast.Attribute() | ast.Name():
            name = constant_name(node)
            return (name,) if name else None
    return None


class Reader(ast.NodeVisitor):
    """Walk through the code in order and record each change."""

    def __init__(self, facts: FileFacts) -> None:
        """Start at the top of the file."""
        self.facts = facts
        self.frames = [Frame("file", "file")]

    @property
    def here(self) -> Frame:
        """Return the innermost function, class or file."""
        return self.frames[-1]

    def class_name(self) -> str | None:
        """Return the class we are inside, if any."""
        return next((f.name for f in reversed(self.frames) if f.kind == "class"), None)

    def home_of(self, name: str) -> str:
        """Return the scope that a plain name belongs to."""
        for frame in reversed(self.frames):
            if frame.kind == "function" and name in frame.own_names:
                return frame.name
        return "file"

    def place(self, target: ast.expr) -> tuple[str, str | None, str] | None:
        """Return the name, owner and scope for something the code sets or compares."""
        if isinstance(target, ast.Name):
            if self.here.kind == "class":
                return target.id, "self", self.here.name
            return target.id, None, self.home_of(target.id)
        if isinstance(target, ast.Attribute):
            holder, name = target.value, target.attr
        elif (
            isinstance(target, ast.Subscript)
            and isinstance(target.slice, ast.Constant)
            and isinstance(target.slice.value, str)
        ):
            holder, name = target.value, target.slice.value
        else:
            return None
        own = next((f.self_name for f in reversed(self.frames) if f.self_name), None)
        if isinstance(holder, ast.Name) and own and holder.id == own:
            return name, "self", self.class_name() or "file"
        owner = ast.unparse(holder)[:60]
        return name, owner, owner

    def add(
        self,
        node: ast.AST,
        name: str,
        owner: str | None,
        scope: str,
        kind: str,
        values: tuple[Value, ...] | None,
    ) -> None:
        """Record one change."""
        self.facts.writes.append(
            Write(
                line=getattr(node, "lineno", 0),
                name=name,
                owner=owner,
                scope=scope,
                kind=kind,
                values=values,
                part=self.here.name,
                waits=self.here.waits,
                late=self.here.late or self.here.waits > 0,
            )
        )

    def set_target(self, target: ast.expr, value: ast.expr | None) -> None:
        """Record a change to a target, which may hold several names."""
        if isinstance(target, ast.Tuple | ast.List):
            pairs: Iterable[ast.expr | None] = [None] * len(target.elts)
            if isinstance(value, ast.Tuple | ast.List) and len(value.elts) == len(target.elts):
                pairs = value.elts
            for part, part_value in zip(target.elts, pairs, strict=True):
                self.set_target(part, part_value)
            return
        if isinstance(target, ast.Starred):
            self.set_target(target.value, None)
            return
        found = self.place(target)
        if found:
            name, owner, scope = found
            in_start = self.here.name.endswith("__init__") or self.here.kind != "function"
            kind = "start" if in_start else "set"
            self.add(target, name, owner, scope, kind, possible_values(value))
            if isinstance(value, ast.Dict):
                self.add_fields(value, name)
        elif isinstance(target, ast.Subscript):
            self.add(target, "", ast.unparse(target.value)[:60], "", "dynamic", None)

    def add_fields(self, node: ast.Dict, owner: str | None) -> None:
        """Record each text key in a dictionary as a named value."""
        for key, value in zip(node.keys, node.values, strict=True):
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                kind = "start" if owner else "field"
                values = possible_values(value)
                self.add(key, key.value, owner or "", owner or "", kind, values)

    def read_body(self, frame: Frame, body: Iterable[ast.AST]) -> None:
        """Read the inside of a function or class."""
        self.frames.append(frame)
        for node in body:
            self.visit(node)
        self.frames.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Read a class. The members of an Enum are names, not changing values."""
        for part in (*node.decorator_list, *node.bases):
            self.visit(part)
        is_enum = any(ast.unparse(base).endswith(("Enum", "Flag")) for base in node.bases)
        body = [n for n in node.body if not (is_enum and isinstance(n, ast.Assign))]
        self.read_body(Frame("class", node.name), body)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        """Read a function. Its default values belong to the code around it."""
        defaults = [d for d in (*node.args.defaults, *node.args.kw_defaults) if d]
        for part in (*node.decorator_list, *defaults):
            self.visit(part)
        self_name = None
        if self.here.kind == "class":
            arguments = [*node.args.posonlyargs, *node.args.args]
            is_static = any(ast.unparse(d) == "staticmethod" for d in node.decorator_list)
            self_name = arguments[0].arg if arguments and not is_static else None
        prefix = "" if self.here.kind == "file" else f"{self.here.name}."
        frame = Frame("function", prefix + node.name, names_set_in(node), self_name)
        self.read_body(frame, node.body)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """Read an async function in the same way."""
        self.visit_FunctionDef(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """Read a one-line function."""
        frame = Frame("function", f"{self.here.name}.lambda", names_set_in(node))
        self.read_body(frame, [node.body])

    def visit_Assign(self, node: ast.Assign) -> None:
        """Record "a = b". Read the right side first, because it runs first."""
        self.visit(node.value)
        for target in node.targets:
            self.set_target(target, node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        """Record "a: type = b". Without a value, nothing is set."""
        if node.value:
            self.visit(node.value)
            self.set_target(node.target, node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """Record "a += b"."""
        self.visit(node.value)
        self.set_target(node.target, None)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        """Record "(a := b)"."""
        self.visit(node.value)
        self.set_target(node.target, node.value)

    def visit_For(self, node: ast.For | ast.AsyncFor) -> None:
        """Record the loop's variable, then read the loop."""
        self.visit(node.iter)
        if isinstance(node, ast.AsyncFor):
            self.here.waits += 1
        self.set_target(node.target, None)
        for part in (*node.body, *node.orelse):
            self.visit(part)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        """Read an async loop in the same way."""
        self.visit_For(node)

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        """Record "with a as b", then read the block."""
        for item in node.items:
            self.visit(item.context_expr)
            if isinstance(node, ast.AsyncWith):
                self.here.waits += 1
            if item.optional_vars:
                self.set_target(item.optional_vars, None)
        for part in node.body:
            self.visit(part)

    def visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        """Read an async block in the same way."""
        self.visit_With(node)

    def visit_Delete(self, node: ast.Delete) -> None:
        """Record a deleted value as a change we cannot read."""
        for target in node.targets:
            self.set_target(target, None)

    def visit_Await(self, node: ast.Await) -> None:
        """Count a wait. Other code can run here."""
        self.visit(node.value)
        self.here.waits += 1

    def visit_Yield(self, node: ast.Yield) -> None:
        """Count a pause. The calling code runs here."""
        self.generic_visit(node)
        self.here.waits += 1

    def visit_Dict(self, node: ast.Dict) -> None:
        """Record the keys of a dictionary, as its owner is unknown."""
        self.add_fields(node, None)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        """Record calls that set values by name, such as setattr or replace."""
        called = ast.unparse(node.func).rpartition(".")[2]
        if called == "setattr" and len(node.args) == 3:
            holder, name, value = node.args
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                self.set_target(ast.Attribute(holder, name.value, lineno=node.lineno), value)
            else:
                self.add(node, "", ast.unparse(holder)[:60], "", "dynamic", None)
        elif (
            called == "update"
            and isinstance(node.func, ast.Attribute)
            and any(not isinstance(a, ast.Dict) for a in node.args)
        ):
            self.add(node, "", ast.unparse(node.func.value)[:60], "", "dynamic", None)
        for keyword in node.keywords:
            if keyword.arg:
                values = possible_values(keyword.value)
                self.add(keyword, keyword.arg, "", "", "field", values)
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        """Remember the text a value is compared with, as it may name a state."""
        found = self.place(node.left)
        if found:
            name, _, scope = found
            for other in node.comparators:
                group = other.elts if isinstance(other, ast.Tuple | ast.List | ast.Set) else None
                for option in group or [other]:
                    for value in possible_values(option) or ():
                        if isinstance(value, str):
                            self.facts.compare(scope, name, value)
        self.generic_visit(node)


def read_python(path: str, text: str) -> FileFacts:
    """Return the facts about one Python file."""
    facts = FileFacts(path, "python")
    try:
        tree = ast.parse(text)
        reader = Reader(facts)
        reader.visit(tree)
    except (SyntaxError, ValueError, RecursionError):
        facts.problem = "Python could not read it"
    return facts
