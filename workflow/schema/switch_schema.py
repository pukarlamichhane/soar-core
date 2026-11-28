from typing import Literal, TypeAlias

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


SwitchValue: TypeAlias = (
    str | int | float | bool | None
)


class SwitchCaseSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: SwitchValue = Field(
        description="Value matched by this case",
    )

    next_step: str = Field(
        min_length=1,
        max_length=200,
    )


class SwitchStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["switch"]

    variable: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Dot-separated workflow variable path"
        ),
    )

    cases: list[SwitchCaseSchema] = Field(
        min_length=1,
        max_length=100,
    )

    default_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description=(
            "Step used when no case matches"
        ),
    )

    case_sensitive: bool = Field(
        default=True,
        description=(
            "Whether string comparisons are case-sensitive"
        ),
    )

    @model_validator(mode="after")
    def validate_unique_cases(
        self,
    ) -> "SwitchStepSchema":
        seen: set[tuple[type, object]] = set()

        for case in self.cases:
            value = case.value

            normalized_value: object = value

            if (
                isinstance(value, str)
                and not self.case_sensitive
            ):
                normalized_value = value.casefold()

            marker = (
                type(value),
                normalized_value,
            )

            if marker in seen:
                raise ValueError(
                    f"Duplicate switch case value: {value!r}"
                )

            seen.add(marker)

        return self