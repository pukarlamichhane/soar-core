from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class ConditionOperator(str, Enum):
    EQUAL = "=="
    EQUAL_ALIAS = "eq"

    NOT_EQUAL = "!="
    NOT_EQUAL_ALIAS = "ne"

    GREATER_THAN = ">"
    GREATER_THAN_ALIAS = "gt"

    GREATER_THAN_OR_EQUAL = ">="
    GREATER_THAN_OR_EQUAL_ALIAS = "gte"

    LESS_THAN = "<"
    LESS_THAN_ALIAS = "lt"

    LESS_THAN_OR_EQUAL = "<="
    LESS_THAN_OR_EQUAL_ALIAS = "lte"

    CONTAINS = "contains"
    NOT_CONTAINS = "not_contains"

    STARTS_WITH = "starts_with"
    ENDS_WITH = "ends_with"

    REGEX = "regex"
    LIKE = "like"

    IN = "in"
    NOT_IN = "not_in"
    BETWEEN = "between"

    EXISTS = "exists"
    NOT_EXISTS = "not_exists"

    IS_NULL = "is_null"
    IS_NOT_NULL = "is_not_null"

    IS_TRUE = "is_true"
    IS_FALSE = "is_false"

    IS_EMPTY = "is_empty"
    IS_NOT_EMPTY = "is_not_empty"


class LogicalOperator(str, Enum):
    AND = "and"
    OR = "or"
    NOT = "not"


class LeafCondition(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        use_enum_values=True,
    )

    kind: Literal["comparison"] = "comparison"

    variable: str = Field(
        min_length=1,
        max_length=500,
        pattern=r"^[A-Za-z_][A-Za-z0-9_.]*$",
    )

    operator: ConditionOperator = (
        ConditionOperator.EQUAL_ALIAS
    )

    value: Any = None

    @field_validator(
        "variable",
        mode="before",
    )
    @classmethod
    def normalize_variable(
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
    def validate_operator_value(
        self,
    ) -> LeafCondition:
        unary_operators = {
            ConditionOperator.EXISTS.value,
            ConditionOperator.NOT_EXISTS.value,
            ConditionOperator.IS_NULL.value,
            ConditionOperator.IS_NOT_NULL.value,
            ConditionOperator.IS_TRUE.value,
            ConditionOperator.IS_FALSE.value,
            ConditionOperator.IS_EMPTY.value,
            ConditionOperator.IS_NOT_EMPTY.value,
        }

        collection_operators = {
            ConditionOperator.IN.value,
            ConditionOperator.NOT_IN.value,
        }

        operator = self.operator

        if operator in unary_operators:
            if self.value is not None:
                raise ValueError(
                    f"Operator '{operator}' must not "
                    "contain a value"
                )

            return self

        if self.value is None:
            raise ValueError(
                f"Operator '{operator}' requires a value"
            )

        if operator in collection_operators:
            if not isinstance(
                self.value,
                (list, tuple, set),
            ):
                raise ValueError(
                    f"Operator '{operator}' requires a "
                    "list, tuple, or set"
                )

            if not self.value:
                raise ValueError(
                    f"Operator '{operator}' requires at "
                    "least one value"
                )

        if operator == ConditionOperator.BETWEEN.value:
            if not isinstance(
                self.value,
                (list, tuple),
            ):
                raise ValueError(
                    "Operator 'between' requires a list "
                    "or tuple containing two values"
                )

            if len(self.value) != 2:
                raise ValueError(
                    "Operator 'between' requires exactly "
                    "two values"
                )

        return self


class LogicalCondition(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        use_enum_values=True,
    )

    kind: Literal["logical"] = "logical"

    logic: LogicalOperator

    conditions: list["ConditionNode"] = Field(
        min_length=1,
        max_length=100,
    )

    @model_validator(mode="after")
    def validate_condition_count(
        self,
    ) -> LogicalCondition:
        logic = self.logic

        if (
            logic == LogicalOperator.NOT.value
            and len(self.conditions) != 1
        ):
            raise ValueError(
                "Logical operator 'not' requires exactly "
                "one condition"
            )

        if (
            logic
            in {
                LogicalOperator.AND.value,
                LogicalOperator.OR.value,
            }
            and len(self.conditions) < 2
        ):
            raise ValueError(
                f"Logical operator '{logic}' requires at "
                "least two conditions"
            )

        return self


ConditionNode = Annotated[
    LeafCondition | LogicalCondition,
    Field(discriminator="kind"),
]


class ConditionStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["condition"]

    condition: ConditionNode

    true_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    false_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    @model_validator(mode="before")
    @classmethod
    def convert_flat_condition(
        cls,
        value: Any,
    ) -> Any:
        if not isinstance(value, dict):
            return value

        data = dict(value)

        # If condition is already nested, keep it.
        if "condition" in data:
            return data

        # Convert the frontend's flat format:
        #
        # variable + operator + value
        #
        # into:
        #
        # condition: {
        #   kind,
        #   variable,
        #   operator,
        #   value
        # }
        if "variable" in data:
            condition: dict[str, Any] = {
                "kind": data.pop(
                    "kind",
                    "comparison",
                ),
                "variable": data.pop(
                    "variable"
                ),
                "operator": data.pop(
                    "operator",
                    ConditionOperator.EQUAL_ALIAS.value,
                ),
            }

            if "value" in data:
                condition["value"] = data.pop(
                    "value"
                )

            data["condition"] = condition

        return data

    @model_validator(mode="after")
    def validate_routes(
        self,
    ) -> ConditionStepSchema:
        if (
            self.true_step is None
            and self.false_step is None
        ):
            raise ValueError(
                "Condition block requires at least "
                "one output route"
            )

        if (
            self.true_step is not None
            and self.true_step == self.false_step
        ):
            raise ValueError(
                "true_step and false_step must be different"
            )

        return self


LogicalCondition.model_rebuild()
ConditionStepSchema.model_rebuild()