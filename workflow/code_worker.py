import ast
import contextlib
import json
import sys
from typing import Any


BLOCKED_NAMES = {
    "__import__",
    "breakpoint",
    "compile",
    "eval",
    "exec",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "vars",
}

BLOCKED_NODE_TYPES = (
    ast.AsyncFunctionDef,
    ast.Attribute,
    ast.ClassDef,
    ast.Delete,
    ast.FunctionDef,
    ast.Global,
    ast.Import,
    ast.ImportFrom,
    ast.Lambda,
    ast.Nonlocal,
    ast.Raise,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Yield,
    ast.YieldFrom,
)


SAFE_BUILTINS: dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "int": int,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
}


def validate_code(code: str) -> ast.Module:
    try:
        tree = ast.parse(
            code,
            mode="exec",
        )
    except SyntaxError as error:
        raise ValueError(
            f"Invalid Python syntax: {error}"
        ) from error

    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_NODE_TYPES):
            raise ValueError(
                f"Code construct is not allowed: "
                f"{type(node).__name__}"
            )

        if isinstance(node, ast.Name):
            if (
                node.id in BLOCKED_NAMES
                or node.id.startswith("__")
            ):
                raise ValueError(
                    f"Name is not allowed: {node.id}"
                )

        if isinstance(node, ast.Call):
            if (
                isinstance(node.func, ast.Name)
                and node.func.id in BLOCKED_NAMES
            ):
                raise ValueError(
                    f"Function is not allowed: "
                    f"{node.func.id}"
                )

    return tree


def run_code(
    code: str,
    inputs: dict[str, Any],
) -> Any:
    tree = validate_code(code)

    global_scope: dict[str, Any] = {
        "__builtins__": SAFE_BUILTINS,
    }

    local_scope: dict[str, Any] = {
        "inputs": inputs,
    }

    compiled_code = compile(
        tree,
        filename="<workflow-code>",
        mode="exec",
    )

    # Any print output is redirected away from the
    # JSON result written to stdout.
    with contextlib.redirect_stdout(sys.stderr):
        exec(
            compiled_code,
            global_scope,
            local_scope,
        )

    if "result" not in local_scope:
        raise ValueError(
            "Code must assign its output to 'result'"
        )

    result = local_scope["result"]

    try:
        json.dumps(result)
    except (TypeError, ValueError) as error:
        raise TypeError(
            "Code result must be JSON serializable"
        ) from error

    return result


def main() -> None:
    try:
        payload = json.load(sys.stdin)

        code = payload["code"]
        inputs = payload.get("inputs", {})

        result = run_code(
            code=code,
            inputs=inputs,
        )

        json.dump(
            {
                "success": True,
                "result": result,
            },
            sys.stdout,
        )

    except Exception as error:
        json.dump(
            {
                "success": False,
                "error": str(error),
                "error_type": type(error).__name__,
            },
            sys.stdout,
        )


if __name__ == "__main__":
    main()