from typing import Any

from workflow.base_step import BaseStep
from workflow.utils.filtering import filter_items


class FilterStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        source = self.config["source"]
        target = self.config["target"]

        source_value = self._get_path(
            variables,
            source,
        )

        result = filter_items(
            value=source_value,
            conditions=self.config["conditions"],
            match=self.config.get("match", "all"),
        )

        self._set_path(
            variables,
            target,
            result,
        )

        return self.config.get("next_step")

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
                        f"Filter source not found: {path}"
                    )

                current = current[part]

            elif isinstance(current, list):
                try:
                    current = current[int(part)]
                except (
                    ValueError,
                    IndexError,
                ):
                    raise KeyError(
                        f"Filter source not found: {path}"
                    ) from None

            else:
                raise KeyError(
                    f"Filter source not found: {path}"
                )

        return current

    def _set_path(
        self,
        variables: dict[str, Any],
        path: str,
        value: Any,
    ) -> None:
        parts = path.split(".")
        current = variables

        for part in parts[:-1]:
            existing = current.get(part)

            if existing is None:
                current[part] = {}
            elif not isinstance(existing, dict):
                raise TypeError(
                    f"Cannot store '{path}' because "
                    f"'{part}' is not an object"
                )

            current = current[part]

        current[parts[-1]] = value