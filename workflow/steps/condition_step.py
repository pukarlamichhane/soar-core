# workflow/steps/condition_step.py

import re
from typing import Any

from pydantic import BaseModel

from workflow.base_step import BaseStep


class ConditionStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        config = self._config_as_dict()

        condition = config["condition"]

        result = self._evaluate(
            condition=condition,
            variables=variables,
        )

        variables["_last_condition_result"] = result

        next_step = config.get("true_step") if result else config.get("false_step")
        route_name = "true_step" if result else "false_step"
        kind = condition.get("kind", "comparison")
        variables["_explainability"] = (
            f"Condition evaluated to {result} (kind: {kind}); taking {route_name} -> '{next_step}'"
        )

        if result:
            return config.get("true_step")

        return config.get("false_step")

    def _config_as_dict(
        self,
    ) -> dict[str, Any]:
        if isinstance(self.config, BaseModel):
            return self.config.model_dump(
                mode="python",
            )

        if isinstance(self.config, dict):
            return self.config

        raise TypeError(
            "ConditionStep configuration must be a "
            "dictionary or Pydantic model"
        )

    def _evaluate(
        self,
        condition: dict[str, Any],
        variables: dict[str, Any],
    ) -> bool:
        kind = condition.get(
            "kind",
            "comparison",
        )

        if kind == "logical":
            return self._evaluate_logical(
                condition=condition,
                variables=variables,
            )

        if kind == "comparison":
            return self._evaluate_comparison(
                condition=condition,
                variables=variables,
            )

        raise ValueError(
            f"Unsupported condition kind: {kind}"
        )

    def _evaluate_logical(
        self,
        condition: dict[str, Any],
        variables: dict[str, Any],
    ) -> bool:
        logic = condition["logic"]
        conditions = condition["conditions"]

        if logic == "and":
            return all(
                self._evaluate(
                    condition=item,
                    variables=variables,
                )
                for item in conditions
            )

        if logic == "or":
            return any(
                self._evaluate(
                    condition=item,
                    variables=variables,
                )
                for item in conditions
            )

        if logic == "not":
            if len(conditions) != 1:
                raise ValueError(
                    "NOT requires exactly one condition"
                )

            return not self._evaluate(
                condition=conditions[0],
                variables=variables,
            )

        raise ValueError(
            f"Unsupported logical operator: {logic}"
        )

    def _evaluate_comparison(
        self,
        condition: dict[str, Any],
        variables: dict[str, Any],
    ) -> bool:
        variable_path = condition["variable"]
        operator = condition["operator"]

        exists, actual_value = self._resolve_path(
            variables=variables,
            path=variable_path,
        )

        expected_value = self._resolve_value(
            value=condition.get("value"),
            variables=variables,
        )

        return self._compare(
            actual=actual_value,
            expected=expected_value,
            operator=operator,
            exists=exists,
        )

    def _compare(
        self,
        actual: Any,
        expected: Any,
        operator: str,
        exists: bool,
    ) -> bool:
        if operator == "exists":
            return exists

        if operator == "not_exists":
            return not exists

        if operator == "is_null":
            return exists and actual is None

        if operator == "is_not_null":
            return (
                exists
                and actual is not None
            )

        if operator == "is_true":
            return (
                exists
                and actual is True
            )

        if operator == "is_false":
            return (
                exists
                and actual is False
            )

        if operator == "is_empty":
            return (
                not exists
                or actual is None
                or self._is_empty(actual)
            )

        if operator == "is_not_empty":
            return (
                exists
                and actual is not None
                and not self._is_empty(actual)
            )

        if not exists:
            return False

        try:
            if operator in {"==", "eq"}:
                return actual == expected

            if operator in {"!=", "ne"}:
                return actual != expected

            if operator in {">", "gt"}:
                return actual > expected

            if operator in {">=", "gte"}:
                return actual >= expected

            if operator in {"<", "lt"}:
                return actual < expected

            if operator in {"<=", "lte"}:
                return actual <= expected

            if operator == "contains":
                return expected in actual

            if operator == "not_contains":
                return expected not in actual

            if operator == "starts_with":
                return str(actual).startswith(
                    str(expected)
                )

            if operator == "ends_with":
                return str(actual).endswith(
                    str(expected)
                )

            if operator == "in":
                return actual in expected

            if operator == "not_in":
                return actual not in expected

            if operator == "between":
                minimum, maximum = expected

                return (
                    minimum
                    <= actual
                    <= maximum
                )

            if operator == "regex":
                return (
                    re.search(
                        str(expected),
                        str(actual),
                    )
                    is not None
                )

            if operator == "like":
                return self._like(
                    actual=actual,
                    expected=expected,
                )

        except (
            TypeError,
            ValueError,
            IndexError,
            re.error,
        ) as error:
            raise ValueError(
                "Cannot evaluate condition: "
                f"{actual!r} "
                f"{operator} "
                f"{expected!r}"
            ) from error

        raise ValueError(
            f"Unsupported condition operator: {operator}"
        )

    @staticmethod
    def _resolve_path(
        variables: dict[str, Any],
        path: str,
    ) -> tuple[bool, Any]:
        current: Any = variables

        for part in path.split("."):
            if isinstance(current, dict):
                if part not in current:
                    return False, None

                current = current[part]
                continue

            if isinstance(current, list):
                try:
                    index = int(part)
                    current = current[index]

                except (
                    ValueError,
                    IndexError,
                ):
                    return False, None

                continue

            return False, None

        return True, current

    def _resolve_value(
        self,
        value: Any,
        variables: dict[str, Any],
    ) -> Any:
        if (
            isinstance(value, dict)
            and set(value.keys()) == {"variable"}
        ):
            variable_path = value["variable"]

            exists, resolved_value = self._resolve_path(
                variables=variables,
                path=variable_path,
            )

            if not exists:
                raise KeyError(
                    "Expected-value variable not found: "
                    f"{variable_path}"
                )

            return resolved_value

        return value

    @staticmethod
    def _is_empty(
        value: Any,
    ) -> bool:
        if isinstance(
            value,
            (
                str,
                list,
                tuple,
                dict,
                set,
                bytes,
            ),
        ):
            return len(value) == 0

        return False

    @staticmethod
    def _like(
        actual: Any,
        expected: Any,
    ) -> bool:
        pattern_parts: list[str] = []

        for character in str(expected):
            if character == "%":
                pattern_parts.append(".*")

            elif character == "_":
                pattern_parts.append(".")

            else:
                pattern_parts.append(
                    re.escape(character)
                )

        pattern = "".join(
            pattern_parts
        )

        return (
            re.fullmatch(
                pattern,
                str(actual),
                flags=re.IGNORECASE,
            )
            is not None
        )