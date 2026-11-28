import re
from collections.abc import Iterable
from typing import Any


MISSING = object()


def get_filter_value(
    item: Any,
    field: str | None,
) -> Any:
    if field is None:
        return item

    current = item

    for part in field.split("."):
        if isinstance(current, dict):
            if part not in current:
                return MISSING

            current = current[part]

        elif isinstance(current, list):
            try:
                current = current[int(part)]
            except (
                ValueError,
                IndexError,
            ):
                return MISSING

        else:
            return MISSING

    return current


def compare_values(
    actual: Any,
    operator: str,
    expected: Any,
    case_sensitive: bool = True,
) -> bool:
    if operator == "exists":
        return actual is not MISSING

    if operator == "not_exists":
        return actual is MISSING

    if actual is MISSING:
        return False

    if (
        isinstance(actual, str)
        and isinstance(expected, str)
        and not case_sensitive
    ):
        actual = actual.casefold()
        expected = expected.casefold()

    if operator == "equals":
        return actual == expected

    if operator == "not_equals":
        return actual != expected

    if operator == "contains":
        try:
            return expected in actual
        except TypeError:
            return False

    if operator == "not_contains":
        try:
            return expected not in actual
        except TypeError:
            return False

    if operator == "starts_with":
        return (
            isinstance(actual, str)
            and isinstance(expected, str)
            and actual.startswith(expected)
        )

    if operator == "ends_with":
        return (
            isinstance(actual, str)
            and isinstance(expected, str)
            and actual.endswith(expected)
        )

    if operator == "greater_than":
        try:
            return actual > expected
        except TypeError:
            return False

    if operator == "greater_than_or_equal":
        try:
            return actual >= expected
        except TypeError:
            return False

    if operator == "less_than":
        try:
            return actual < expected
        except TypeError:
            return False

    if operator == "less_than_or_equal":
        try:
            return actual <= expected
        except TypeError:
            return False

    if operator == "in":
        try:
            return actual in expected
        except TypeError:
            return False

    if operator == "not_in":
        try:
            return actual not in expected
        except TypeError:
            return False

    if operator == "regex":
        if not isinstance(actual, str):
            return False

        flags = 0 if case_sensitive else re.IGNORECASE

        try:
            return (
                re.search(
                    str(expected),
                    actual,
                    flags,
                )
                is not None
            )
        except re.error as error:
            raise ValueError(
                f"Invalid filter regex: {error}"
            ) from error

    raise ValueError(
        f"Unsupported filter operator: {operator}"
    )


def item_matches_conditions(
    item: Any,
    conditions: list[dict[str, Any]],
    match: str,
) -> bool:
    results: list[bool] = []

    for condition in conditions:
        actual = get_filter_value(
            item,
            condition.get("field"),
        )

        matched = compare_values(
            actual=actual,
            operator=condition["operator"],
            expected=condition.get("value"),
            case_sensitive=condition.get(
                "case_sensitive",
                True,
            ),
        )

        results.append(matched)

    if match == "all":
        return all(results)

    if match == "any":
        return any(results)

    raise ValueError(
        f"Unsupported filter match mode: {match}"
    )


def filter_items(
    value: Any,
    conditions: list[dict[str, Any]],
    match: str = "all",
) -> list[Any]:
    if (
        not isinstance(value, Iterable)
        or isinstance(value, (str, bytes, dict))
    ):
        raise TypeError(
            "Filter input must be a list or iterable"
        )

    return [
        item
        for item in value
        if item_matches_conditions(
            item=item,
            conditions=conditions,
            match=match,
        )
    ]