from copy import deepcopy
from typing import Any

from workflow.base_step import BaseStep


class MergeStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        parallel_id = self.config["parallel_id"]

        parallel_storage = variables.get(
            "_parallel_results",
            {},
        )

        if parallel_id not in parallel_storage:
            raise KeyError(
                f"Parallel results not found: {parallel_id}"
            )

        branch_results = parallel_storage[parallel_id]

        result = self._merge(
            branch_results,
            self.config.get("strategy", "object"),
        )

        self._set_path(
            variables,
            self.config["target"],
            result,
        )

        if self.config.get("cleanup", True):
            parallel_storage.pop(parallel_id, None)

            if not parallel_storage:
                variables.pop(
                    "_parallel_results",
                    None,
                )

        return self.config.get("next_step")

    def _merge(
        self,
        results: dict[str, Any],
        strategy: str,
    ) -> Any:
        values = list(results.values())

        if strategy == "object":
            return deepcopy(results)

        if strategy == "list":
            return deepcopy(values)

        if strategy == "first":
            return (
                deepcopy(values[0])
                if values
                else None
            )

        if strategy == "flatten":
            merged_list: list[Any] = []

            for value in values:
                if not isinstance(value, list):
                    raise TypeError(
                        "flatten requires every branch "
                        "result to be a list"
                    )

                merged_list.extend(
                    deepcopy(value)
                )

            return merged_list

        if strategy == "merge":
            merged_object: dict[str, Any] = {}

            for value in values:
                if not isinstance(value, dict):
                    raise TypeError(
                        "merge requires every branch "
                        "result to be an object"
                    )

                merged_object.update(
                    deepcopy(value)
                )

            return merged_object

        raise ValueError(
            f"Unsupported merge strategy: {strategy}"
        )

    def _set_path(
        self,
        variables: dict[str, Any],
        path: str,
        value: Any,
    ) -> None:
        parts = path.split(".")
        current = variables

        for part in parts[:-1]:
            child = current.get(part)

            if child is None:
                current[part] = {}
            elif not isinstance(child, dict):
                raise TypeError(
                    f"Cannot create target path: {path}"
                )

            current = current[part]

        current[parts[-1]] = value