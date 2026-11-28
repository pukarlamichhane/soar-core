from __future__ import annotations

from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class VariableStepSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
    )

    type: Literal["variable"]

    action: Literal[
        "set",
        "copy",
        "delete",
        "increment",
        "append",
    ]

    variable: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Dot-separated path of the variable to modify"
        ),
    )

    value: Any = Field(
        default=None,
        description=(
            "Value used by set, increment, and append"
        ),
    )

    source: str | None = Field(
        default=None,
        min_length=1,
        max_length=500,
        description=(
            "Source variable path used by copy"
        ),
    )

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    @field_validator(
        "variable",
        "source",
        mode="before",
    )
    @classmethod
    def normalize_variable_path(
        cls,
        value: Any,
    ) -> Any:
        if not isinstance(value, str):
            return value

        normalized = value.strip()

        if (
            normalized.startswith("{{")
            and normalized.endswith("}}")
        ):
            normalized = normalized[2:-2].strip()

        return normalized

    @model_validator(mode="after")
    def validate_action_fields(
        self,
    ) -> VariableStepSchema:
        if (
            self.action == "copy"
            and self.source is None
        ):
            raise ValueError(
                "source is required for the copy action"
            )

        if self.action == "increment":
            if (
                not isinstance(
                    self.value,
                    (int, float),
                )
                or isinstance(self.value, bool)
            ):
                raise ValueError(
                    "increment value must be a number"
                )

        return self