from copy import deepcopy
from typing import Any

from pydantic import BaseModel

from workflow.base_step import BaseStep


class VariableStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        config = self._config_as_dict()

        action = config["action"]
        variable = config["variable"]

        if action == "set":
            self._set_path(
                variables=variables,
                path=variable,
                value=deepcopy(config.get("value")),
            )

        elif action == "copy":
            source = config["source"]

            value = self._get_path(
                variables=variables,
                path=source,
            )

            self._set_path(
                variables=variables,
                path=variable,
                value=deepcopy(value),
            )

        elif action == "delete":
            self._delete_path(
                variables=variables,
                path=variable,
            )

        elif action == "increment":
            current_value = self._get_path(
                variables=variables,
                path=variable,
                default=0,
            )

            increment_value = config["value"]

            if (
                not isinstance(
                    current_value,
                    (int, float),
                )
                or isinstance(current_value, bool)
            ):
                raise TypeError(
                    f"Variable '{variable}' must be "
                    "numeric to increment it"
                )

            self._set_path(
                variables=variables,
                path=variable,
                value=(
                    current_value
                    + increment_value
                ),
            )

        elif action == "append":
            current_value = self._get_path(
                variables=variables,
                path=variable,
                default=None,
            )

            if current_value is None:
                current_value = []

                self._set_path(
                    variables=variables,
                    path=variable,
                    value=current_value,
                )

            if not isinstance(current_value, list):
                raise TypeError(
                    f"Variable '{variable}' must be "
                    "a list to append to it"
                )

            current_value.append(
                deepcopy(config.get("value"))
            )

        else:
            raise ValueError(
                f"Unsupported variable action: {action}"
            )

        return config.get("next_step")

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
            "VariableStep configuration must be a "
            "dictionary or Pydantic model"
        )

    def _get_path(
        self,
        variables: dict[str, Any],
        path: str,
        default: Any = ...,
    ) -> Any:
        current: Any = variables

        for part in path.split("."):
            if isinstance(current, dict):
                if part not in current:
                    if default is not ...:
                        return default

                    raise KeyError(
                        f"Variable not found: {path}"
                    )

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
                    if default is not ...:
                        return default

                    raise KeyError(
                        f"Unable to resolve variable: {path}"
                    ) from None

                continue

            if default is not ...:
                return default

            raise KeyError(
                f"Unable to resolve variable: {path}"
            )

        return current

    def _set_path(
        self,
        variables: dict[str, Any],
        path: str,
        value: Any,
    ) -> None:
        parts = path.split(".")

        if not parts or any(
            not part
            for part in parts
        ):
            raise ValueError(
                f"Invalid variable path: {path!r}"
            )

        current = variables

        for part in parts[:-1]:
            existing = current.get(part)

            if existing is None:
                current[part] = {}

            elif not isinstance(existing, dict):
                raise TypeError(
                    f"Cannot create '{path}' because "
                    f"'{part}' is not an object"
                )

            current = current[part]

        current[parts[-1]] = value

    def _delete_path(
        self,
        variables: dict[str, Any],
        path: str,
    ) -> None:
        parts = path.split(".")
        current = variables

        for part in parts[:-1]:
            existing = current.get(part)

            if not isinstance(existing, dict):
                return

            current = existing

        current.pop(
            parts[-1],
            None,
        )