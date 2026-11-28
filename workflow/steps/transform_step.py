import re
from collections.abc import Iterable
from typing import Any
from workflow.utils.filtering import filter_items

from workflow.base_step import BaseStep


class TransformStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        source = self.config["source"]
        target = self.config["target"]
        transform = self.config["transform"]

        value = self._get_path(variables, source)
        result = self._transform(value, transform)

        self._set_path(variables, target, result)

        return self.config.get("next_step")

    def _transform(
        self,
        value: Any,
        config: dict[str, Any],
    ) -> Any:
        operation = config["operation"]

        if operation == "extract":
            return self._get_path(value, config["field"])

        if operation == "filter":
            condition = {
                "field": config.get("field"),
                "operator": config["operator"],
                "value": config.get("value"),
                "case_sensitive": config.get(
                    "case_sensitive",
                    True,
                ),
            }

            return filter_items(
                value=value,
                conditions=[condition],
                match="all",
            )
            
        if operation == "map":
            return self._map(value, config["mapping"])

        if operation == "deduplicate":
            return self._deduplicate(value, config.get("field"))

        if operation == "flatten":
            return self._flatten(value, config.get("depth", 1))

        if operation == "sort":
            return self._sort(
                value,
                field=config.get("field"),
                descending=config.get("direction") == "descending",
            )

        if operation == "split":
            if not isinstance(value, str):
                raise TypeError("split requires a string input")

            return value.split(config["separator"])

        if operation == "join":
            if not self._is_list_like(value):
                raise TypeError("join requires a list input")

            return config["separator"].join(
                str(item) for item in value
            )

        if operation == "regex_extract":
            return self._regex_extract(value, config)

        if operation == "regex_replace":
            return self._regex_replace(value, config)

        raise ValueError(
            f"Unsupported transform operation: {operation}"
        )


    def _map(
        self,
        value: Any,
        mapping: dict[str, str],
    ) -> Any:
        def map_item(item: Any) -> dict[str, Any]:
            return {
                output_field: self._get_path(
                    item,
                    input_path,
                    default=None,
                )
                for output_field, input_path in mapping.items()
            }

        if self._is_list_like(value):
            return [map_item(item) for item in value]

        return map_item(value)

    def _deduplicate(
        self,
        value: Any,
        field: str | None,
    ) -> list[Any]:
        if not self._is_list_like(value):
            raise TypeError("deduplicate requires a list input")

        results: list[Any] = []
        seen: set[Any] = set()

        for item in value:
            candidate = (
                self._get_path(item, field, default=None)
                if field
                else item
            )

            marker = self._make_hashable(candidate)

            if marker not in seen:
                seen.add(marker)
                results.append(item)

        return results

    def _flatten(
        self,
        value: Any,
        depth: int,
    ) -> list[Any]:
        if not self._is_list_like(value):
            raise TypeError("flatten requires a list input")

        result = list(value)

        for _ in range(depth):
            flattened: list[Any] = []
            changed = False

            for item in result:
                if self._is_list_like(item):
                    flattened.extend(item)
                    changed = True
                else:
                    flattened.append(item)

            result = flattened

            if not changed:
                break

        return result

    def _sort(
        self,
        value: Any,
        field: str | None,
        descending: bool,
    ) -> list[Any]:
        if not self._is_list_like(value):
            raise TypeError("sort requires a list input")

        if field:
            return sorted(
                value,
                key=lambda item: self._sort_key(
                    self._get_path(
                        item,
                        field,
                        default=None,
                    )
                ),
                reverse=descending,
            )

        return sorted(
            value,
            key=self._sort_key,
            reverse=descending,
        )

    def _regex_extract(
        self,
        value: Any,
        config: dict[str, Any],
    ) -> list[Any]:
        if not isinstance(value, str):
            raise TypeError("regex_extract requires a string input")

        flags = re.IGNORECASE if config.get("ignore_case") else 0
        pattern = re.compile(config["pattern"], flags)
        group = config.get("regex_group", 0)

        results: list[Any] = []

        for match in pattern.finditer(value):
            try:
                results.append(match.group(group))
            except (IndexError, KeyError) as exc:
                raise ValueError(
                    f"Invalid regex group: {group}"
                ) from exc

        return results

    def _regex_replace(
        self,
        value: Any,
        config: dict[str, Any],
    ) -> str:
        if not isinstance(value, str):
            raise TypeError("regex_replace requires a string input")

        flags = re.IGNORECASE if config.get("ignore_case") else 0

        return re.sub(
            pattern=config["pattern"],
            repl=config.get("replacement", ""),
            string=value,
            flags=flags,
        )

    def _get_path(
        self,
        value: Any,
        path: str,
        default: Any = ...,
    ) -> Any:
        current = value

        for part in path.split("."):
            try:
                if isinstance(current, dict):
                    current = current[part]
                elif isinstance(current, list):
                    current = current[int(part)]
                else:
                    current = getattr(current, part)
            except (
                KeyError,
                IndexError,
                TypeError,
                ValueError,
                AttributeError,
            ):
                if default is not ...:
                    return default

                raise KeyError(
                    f"Unable to resolve path: {path}"
                ) from None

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
            child = current.get(part)

            if not isinstance(child, dict):
                child = {}
                current[part] = child

            current = child

        current[parts[-1]] = value

    def _sort_key(self, value: Any) -> tuple[bool, str, Any]:
        return (
            value is None,
            type(value).__name__,
            value,
        )

    def _make_hashable(self, value: Any) -> Any:
        if isinstance(value, dict):
            return tuple(
                sorted(
                    (
                        key,
                        self._make_hashable(item),
                    )
                    for key, item in value.items()
                )
            )

        if isinstance(value, list):
            return tuple(
                self._make_hashable(item)
                for item in value
            )

        if isinstance(value, set):
            return frozenset(
                self._make_hashable(item)
                for item in value
            )

        try:
            hash(value)
            return value
        except TypeError:
            return repr(value)

    def _is_list_like(self, value: Any) -> bool:
        return (
            isinstance(value, Iterable)
            and not isinstance(
                value,
                (str, bytes, dict),
            )
        )