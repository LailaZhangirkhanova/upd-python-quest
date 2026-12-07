"""Static checks for exercise rules, done with Python's ast module.

Many textbook exercises add a restriction ("without loops", "using only
addition and subtraction", "do not use min()"). Output tests cannot see these,
so we inspect the code's syntax tree instead. Each rule returns a short,
learner-friendly message; the tutor and the classifier use them too.
"""

import ast

OPERATOR_NAMES = {
    ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%",
    ast.Pow: "**", ast.Add: "+", ast.Sub: "-",
}


def _recursive_functions(tree):
    """Names of functions that call themselves directly."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for inner in ast.walk(node):
                if isinstance(inner, ast.Call):
                    func = inner.func
                    if isinstance(func, ast.Name) and func.id == node.name:
                        found.add(node.name)
                    elif isinstance(func, ast.Attribute) and func.attr == node.name:
                        found.add(node.name)   # self.method(...) recursion
    return found


def check_rules(code, exercise):
    rules = exercise.get("rules") or {}
    if not rules:
        return []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []          # the evaluator reports the syntax error itself

    violations = []

    def add(rule, message, node=None):
        violations.append({"rule": rule, "message": message,
                           "line": getattr(node, "lineno", None)})

    forbidden_calls = set(rules.get("forbid_calls", []))
    forbidden_methods = set(rules.get("forbid_methods", []))
    forbidden_ops = set(rules.get("forbid_operators", []))
    seen = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in forbidden_calls:
                key = ("call", node.func.id)
                if key not in seen:
                    seen.add(key)
                    add("forbid_calls", f"Do not use the built-in {node.func.id}().", node)
            if isinstance(node.func, ast.Attribute) and node.func.attr in forbidden_methods:
                key = ("method", node.func.attr)
                if key not in seen:
                    seen.add(key)
                    add("forbid_methods", f"Do not use the .{node.func.attr}() method.", node)
        if isinstance(node, (ast.BinOp, ast.AugAssign)):
            symbol = OPERATOR_NAMES.get(type(node.op))
            if symbol in forbidden_ops and ("op", symbol) not in seen:
                seen.add(("op", symbol))
                add("forbid_operators", f"Do not use the {symbol} operator.", node)
        if rules.get("forbid_loops") and isinstance(node, (ast.For, ast.While, ast.comprehension)):
            if "loop" not in seen:
                seen.add("loop")
                add("forbid_loops", "Solve this without loops or comprehensions; use recursion.", node)
        if rules.get("forbid_imports") and isinstance(node, (ast.Import, ast.ImportFrom)):
            if "import" not in seen:
                seen.add("import")
                add("forbid_imports", "Do not import modules for this exercise.", node)
        if rules.get("forbid_reverse_slice") and isinstance(node, ast.Slice) and node.step is not None:
            step = node.step
            negative = (isinstance(step, ast.UnaryOp) and isinstance(step.op, ast.USub)) or \
                (isinstance(step, ast.Constant) and isinstance(step.value, (int, float)) and step.value < 0)
            if negative and "rslice" not in seen:
                seen.add("rslice")
                add("forbid_reverse_slice", "Do not reverse with a negative-step slice such as s[::-1].", node)
        if rules.get("forbid_slicing") and isinstance(node, ast.Subscript) \
                and isinstance(node.slice, ast.Slice):
            if "slice" not in seen:
                seen.add("slice")
                add("forbid_slicing", "Do not use slicing (such as s[::-1]) for this exercise.", node)

    recursive = _recursive_functions(tree)
    if rules.get("require_recursion") and not recursive:
        add("require_recursion", "Your solution must be recursive: a function should call itself.")
    if rules.get("forbid_recursion") and recursive:
        add("forbid_recursion",
            f"This version must be nonrecursive, but {', '.join(sorted(recursive))} calls itself.")
    if rules.get("require_comprehension"):
        if not any(isinstance(n, ast.ListComp) for n in ast.walk(tree)):
            add("require_comprehension", "Use list-comprehension syntax for this exercise.")
    for name in rules.get("require_names", []):
        if name not in code:
            add("require_names", f"Your solution should use {name}.")

    return violations


def find_mutable_defaults(code):
    """Line numbers of functions that use a list/dict/set as a default argument."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults + node.args.kw_defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    lines.append(node.lineno)
    return lines


def uses_print_without_return(code, function_name):
    """True if the target function prints but never returns a value."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            has_print = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                            and n.func.id == "print" for n in ast.walk(node))
            has_return_value = any(isinstance(n, ast.Return) and n.value is not None
                                   for n in ast.walk(node))
            return has_print and not has_return_value
    return False


def has_base_case(code, function_name):
    """Rough check: a recursive function should return somewhere without recursing."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == function_name:
            return any(isinstance(n, ast.If) for n in ast.walk(node))
    return True
