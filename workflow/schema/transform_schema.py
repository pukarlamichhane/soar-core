from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class TransformOperationSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation: Literal[
        "extract",
        "filter",
        "map",
        "deduplicate",
        "flatten",
        "sort",
        "split",
        "join",
        "regex_extract",
        "regex_replace",
    ]

    # Used by extract, filter, deduplicate, and sort.
    # For filtering primitive lists, field can be omitted.
    field: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description="Dot-separated field path",
    )

    # Used by filter.
    operator: Literal[
        "equals",
        "not_equals",
        "contains",
        "not_contains",
        "starts_with",
        "ends_with",
        "greater_than",
        "greater_than_or_equal",
        "less_than",
        "less_than_or_equal",
        "in",
        "not_in",
        "exists",
        "not_exists",
        "regex",
    ] | None = None

    value: Any = Field(
        default=None,
        description=(
            "Comparison value used by filter operations"
        ),
    )

    case_sensitive: bool = Field(
        default=True,
        description=(
            "Whether filter string comparisons "
            "are case-sensitive"
        ),
    )

    # Used by map.
    mapping: dict[str, str] | None = Field(
        default=None,
        description=(
            "Output field names mapped to input field paths"
        ),
    )

    # Used by sort.
    direction: Literal[
        "ascending",
        "descending",
    ] = "ascending"

    # Used by split and join.
    separator: str | None = Field(
        default=None,
        max_length=100,
    )

    # Used by flatten.
    depth: int = Field(
        default=1,
        ge=1,
        le=20,
    )

    # Used by regex_extract and regex_replace.
    pattern: str | None = Field(
        default=None,
        min_length=1,
        max_length=2_000,
    )

    replacement: str = Field(
        default="",
        max_length=2_000,
    )

    regex_group: int | str = Field(
        default=0,
        description=(
            "Regex capture group returned by regex_extract"
        ),
    )

    ignore_case: bool = Field(
        default=False,
        description=(
            "Whether regex_extract and regex_replace "
            "ignore letter casing"
        ),
    )

    @model_validator(mode="after")
    def validate_operation_options(
        self,
    ) -> "TransformOperationSchema":
        if (
            self.operation == "extract"
            and self.field is None
        ):
            raise ValueError(
                "field is required for extract"
            )

        if self.operation == "filter":
            self._validate_filter()

        if (
            self.operation == "map"
            and not self.mapping
        ):
            raise ValueError(
                "mapping is required for map"
            )

        if self.operation in {"split", "join"}:
            if self.separator is None:
                raise ValueError(
                    f"separator is required for "
                    f"{self.operation}"
                )

        if self.operation in {
            "regex_extract",
            "regex_replace",
        }:
            if self.pattern is None:
                raise ValueError(
                    f"pattern is required for "
                    f"{self.operation}"
                )

        return self

    def _validate_filter(self) -> None:
        if self.operator is None:
            raise ValueError(
                "operator is required for filter"
            )

        operators_without_value = {
            "exists",
            "not_exists",
        }

        if (
            self.operator not in operators_without_value
            and "value" not in self.model_fields_set
        ):
            raise ValueError(
                f"value is required for filter "
                f"operator '{self.operator}'"
            )

        if (
            self.operator in {"in", "not_in"}
            and not isinstance(
                self.value,
                (list, tuple, set),
            )
        ):
            raise ValueError(
                f"Filter operator '{self.operator}' "
                "requires a list value"
            )

        if (
            self.operator == "regex"
            and not isinstance(self.value, str)
        ):
            raise ValueError(
                "Regex filter value must be a string"
            )


class TransformStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["transform"]

    source: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Dot-separated path to the input value "
            "in workflow variables"
        ),
    )

    target: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Dot-separated path where the transformed "
            "result is stored"
        ),
    )

    transform: TransformOperationSchema

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )