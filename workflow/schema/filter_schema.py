from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


FilterOperator = Literal[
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
]


class FilterConditionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description=(
            "Dot-separated field path. Leave empty "
            "to compare the entire list item."
        ),
    )

    operator: FilterOperator

    value: Any = Field(
        default=None,
        description="Value used for comparison",
    )

    case_sensitive: bool = True

    @model_validator(mode="after")
    def validate_condition(
        self,
    ) -> "FilterConditionSchema":
        operators_without_value = {
            "exists",
            "not_exists",
        }

        if (
            self.operator not in operators_without_value
            and "value" not in self.model_fields_set
        ):
            raise ValueError(
                f"value is required for operator "
                f"'{self.operator}'"
            )

        if (
            self.operator in {"in", "not_in"}
            and not isinstance(
                self.value,
                (list, tuple, set),
            )
        ):
            raise ValueError(
                f"Operator '{self.operator}' requires "
                "a list value"
            )

        if (
            self.operator == "regex"
            and not isinstance(self.value, str)
        ):
            raise ValueError(
                "Regex filter value must be a string"
            )

        return self


class FilterStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["filter"]

    source: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Workflow path containing the input list"
        ),
    )

    target: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Workflow path where filtered items are stored"
        ),
    )

    match: Literal["all", "any"] = Field(
        default="all",
        description=(
            "Whether all or any conditions must match"
        ),
    )

    conditions: list[FilterConditionSchema] = Field(
        min_length=1,
        max_length=50,
    )

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )