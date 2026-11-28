from typing import Any

from workflow.base_step import BaseStep


class SwitchStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        variable_path = self.config["variable"]

        actual_value = self._get_path(
            variables,
            variable_path,
        )

        case_sensitive = self.config.get(
            "case_sensitive",
            True,
        )

        for case in self.config["cases"]:
            expected_value = case["value"]

            if self._matches(
                actual_value,
                expected_value,
                case_sensitive,
            ):
                target = case["next_step"]
                variables["_explainability"] = (
                    f"Switch variable '{variable_path}' ({actual_value!r}) matched case {expected_value!r}; "
                    f"taking branch -> '{target}'"
                )
                return target

        default_target = self.config.get("default_step")
        variables["_explainability"] = (
            f"Switch variable '{variable_path}' ({actual_value!r}) matched no cases; "
            f"taking default_step -> '{default_target}'"
        )
        return default_target

    def _matches(
        self,
        actual: Any,
        expected: Any,
        case_sensitive: bool,
    ) -> bool:
        # Prevent Python from treating True as 1
        # and False as 0.
        if type(actual) is not type(expected):
            return False

        if (
            isinstance(actual, str)
            and not case_sensitive
        ):
            return (
                actual.casefold()
                == expected.casefold()
            )

        return actual == expected

    def _get_path(
        self,
        variables: dict[str, Any],
        path: str,
    ) -> Any:
        current: Any = variables

        for part in path.split("."):
            if isinstance(current, dict):
                if part not in current:
                    raise KeyError(
                        f"Switch variable not found: {path}"
                    )

                current = current[part]

            elif isinstance(current, list):
                try:
                    index = int(part)
                    current = current[index]
                except (
                    ValueError,
                    IndexError,
                ):
                    raise KeyError(
                        f"Switch variable not found: {path}"
                    ) from None

            else:
                raise KeyError(
                    f"Switch variable not found: {path}"
                )

        return current