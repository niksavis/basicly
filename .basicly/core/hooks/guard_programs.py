from __future__ import annotations

import ast
import warnings

from guard_memory import Loop, Memory, visible
from guard_words import Reader

STARTS = frozenset({
    *("run", "Popen", "call", "check_call", "check_output", "system", "popen", "getoutput"),
    *("getstatusoutput", "create_subprocess_exec", "create_subprocess_shell"),
})
POOLS = frozenset({
    *("ThreadPoolExecutor", "ProcessPoolExecutor", "Pool", "ThreadPool", "Thread", "Process"),
})
HIDDEN = "$()"


def called(node: ast.expr) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def is_idle(loop: ast.While) -> bool:
    constant = isinstance(loop.test, ast.Constant) and bool(loop.test.value)
    return constant and all(isinstance(line, (ast.Pass, ast.Continue)) for line in loop.body)


class Program(ast.NodeVisitor):
    def __init__(self, tree: ast.Module, memory: Memory) -> None:
        self.memory = memory
        self.values: dict[str, ast.expr] = {}
        self.repeated: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                self.values |= {called(target): node.value for target in node.targets}
            elif isinstance(
                node, (ast.For, ast.AsyncFor, ast.While, ast.ListComp, ast.GeneratorExp)
            ):
                inner = [call for call in ast.walk(node) if isinstance(call, ast.Call)]
                self.repeated |= {call.func.id for call in inner if isinstance(call.func, ast.Name)}

    def known(self, node: ast.expr) -> ast.expr | None:
        value = self.values.get(node.id) if isinstance(node, ast.Name) else None
        return value if isinstance(value, (ast.List, ast.Tuple, ast.Constant, ast.BinOp)) else None

    def text(self, node: ast.expr) -> str:
        if isinstance(node, ast.Constant):
            return str(node.value)
        if isinstance(node, ast.Name):
            return "$" + node.id
        if isinstance(node, ast.JoinedStr):
            return "".join(self.text(part) for part in node.values)
        if isinstance(node, ast.FormattedValue):
            return self.text(self.known(node.value) or node.value)
        return "python" if called(node) == "executable" else HIDDEN

    def converted(self, node: ast.Call, depth: int) -> list[str]:
        if called(node.func) == "split" and isinstance(node.func, ast.Attribute):
            return " ".join(self.words(node.func.value, depth)).split()
        if called(node.func) in {"str", "fspath", "split"} and node.args:
            found = self.words(node.args[0], depth)
            return " ".join(found).split() if called(node.func) == "split" else found
        return [HIDDEN]

    def words(self, node: ast.expr, depth: int = 5) -> list[str]:
        if isinstance(node, ast.Starred):
            return self.words(node.value, depth)
        if isinstance(node, (ast.List, ast.Tuple)):
            return [word for item in node.elts for word in self.words(item, depth)]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return [*self.words(node.left, depth), *self.words(node.right, depth)]
        if isinstance(node, ast.Call):
            return self.converted(node, depth)
        value = self.known(node) if depth else None
        return self.words(value, depth - 1) if value else [self.text(node)]

    def visit_Call(self, node: ast.Call) -> None:
        name = called(node.func)
        owner = called(node.func.value) if isinstance(node.func, ast.Attribute) else ""
        reader = Reader("", self.memory)
        if name == "main" and owner == "pytest":
            reader.command(["pytest", *(self.words(node.args[0]) if node.args else [])])
        elif name in STARTS and node.args:
            words = self.words(node.args[0])
            if name == "create_subprocess_exec":
                words = [word for argument in node.args for word in self.words(argument)]
            if len(words) == 1:
                reader.child(words[0]).read()
            elif words:
                reader.command(words)
        self.generic_visit(node)

    def inside(self, loops: list[Loop], node: ast.AST) -> None:
        for loop in loops:
            self.memory.open_loop(loop)
        self.generic_visit(node)
        for _ in loops:
            self.memory.close_loop()

    def loop_of(self, target: ast.expr, source: ast.expr) -> Loop:
        known = self.values.get(source.id) if isinstance(source, ast.Name) else source
        listed = isinstance(known, (ast.List, ast.Tuple))
        return Loop(called(target), visible(self.words(known)) if known and listed else None)

    def visit_For(self, node: ast.For) -> None:
        self.inside([self.loop_of(node.target, node.iter)], node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        self.inside([self.loop_of(node.target, node.iter)], node)

    def visit_While(self, node: ast.While) -> None:
        self.inside([Loop(spins=is_idle(node), inner=[] if is_idle(node) else [["="]])], node)

    def visit_ListComp(self, node: ast.ListComp) -> None:
        self.inside([self.loop_of(part.target, part.iter) for part in node.generators], node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        self.inside([self.loop_of(part.target, part.iter) for part in node.generators], node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.inside([Loop()] if node.name in self.repeated else [], node)


def read_program(text: str, memory: Memory) -> None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except SyntaxError, ValueError, RecursionError:
        return
    pooled = any(
        isinstance(node, (ast.Name, ast.Attribute)) and called(node) in POOLS
        for node in ast.walk(tree)
    )
    if pooled:
        memory.open_loop(Loop(inner=[["="]]))
    Program(tree, memory).visit(tree)
    if pooled:
        memory.close_loop()
