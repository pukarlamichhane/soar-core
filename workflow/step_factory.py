from typing import Any, Type

from pydantic import BaseModel, ValidationError

# Base step
from workflow.base_step import BaseStep

# Schema imports
from workflow.schema.code_schema import CodeStepSchema
from workflow.schema.condition_schema import ConditionStepSchema
from workflow.schema.end_schema import EndStepSchema
from workflow.schema.filter_schema import FilterStepSchema
from workflow.schema.loop_schema import LoopStepSchema
from workflow.schema.merge_schema import MergeStepSchema
from workflow.schema.parallel_schema import ParallelStepSchema
from workflow.schema.request_schema import RequestStepSchema
from workflow.schema.start_schema import StartNodeSchema
from workflow.schema.switch_schema import SwitchStepSchema
from workflow.schema.transform_schema import TransformStepSchema
from workflow.schema.variable_schema import VariableStepSchema
from workflow.schema.wait_schema import DelayOrWaitStepSchema

# Workflow step imports
from workflow.steps.code_step import CodeStep
from workflow.steps.condition_step import ConditionStep
from workflow.steps.end_step import EndStep
from workflow.steps.filter_step import FilterStep
from workflow.steps.loop_step import LoopStep
from workflow.steps.merge_step import MergeStep
from workflow.steps.parallel_step import ParallelStep
from workflow.steps.request_step import RequestStep
from workflow.steps.start_step import StartStep
from workflow.steps.switch_step import SwitchStep
from workflow.steps.transform_step import TransformStep
from workflow.steps.variable_step import VariableStep
from workflow.steps.wait_step import DelayOrWaitStep


class StepFactory:
    _step_classes: dict[str, Type[BaseStep]] = {
        "start": StartStep,
        "condition": ConditionStep,
        "end": EndStep,
        "wait": DelayOrWaitStep,
        "loop": LoopStep,
        "request": RequestStep,
        "transform": TransformStep,
        "variable": VariableStep,
        "switch": SwitchStep,
        "code": CodeStep,
        "filter": FilterStep,
        "parallel": ParallelStep,
        "merge": MergeStep,
    }

    _step_schemas: dict[str, Type[BaseModel]] = {
        "start": StartNodeSchema,
        "condition": ConditionStepSchema,
        "end": EndStepSchema,
        "wait": DelayOrWaitStepSchema,
        "loop": LoopStepSchema,
        "request": RequestStepSchema,
        "transform": TransformStepSchema,
        "variable": VariableStepSchema,
        "switch": SwitchStepSchema,
        "code": CodeStepSchema,
        "filter": FilterStepSchema,
        "parallel": ParallelStepSchema,
        "merge": MergeStepSchema,
    }

    @classmethod
    def validate_registry(cls) -> None:
        class_types = set(cls._step_classes)
        schema_types = set(cls._step_schemas)

        missing_classes = schema_types - class_types
        missing_schemas = class_types - schema_types

        if missing_classes:
            raise RuntimeError(
                "Schemas exist without step classes: "
                f"{sorted(missing_classes)}"
            )

        if missing_schemas:
            raise RuntimeError(
                "Step classes exist without schemas: "
                f"{sorted(missing_schemas)}"
            )

    @classmethod
    def get_supported_step_types(cls) -> list[str]:
        cls.validate_registry()
        return sorted(cls._step_classes)

    @classmethod
    def create(
        cls,
        step_name: str | dict[str, Any],
        config: dict[str, Any] | None = None,
    ) -> BaseStep:
        cls.validate_registry()

        if config is None and isinstance(step_name, dict):
            config = step_name

            step_name = config.get(
                "name",
                config.get("id", config.get("type", "unnamed_step")),
            )

        if not isinstance(step_name, str):
            raise TypeError(
                "Step name must be a string or a step configuration dictionary"
            )

        if not isinstance(config, dict):
            raise TypeError("Step configuration must be a dictionary")

        step_type = config.get("type")

        if not isinstance(step_type, str) or not step_type:
            raise ValueError(
                f"Step '{step_name}' must have a valid type"
            )

        schema_class = cls._step_schemas.get(step_type)
        step_class = cls._step_classes.get(step_type)

        if schema_class is None or step_class is None:
            supported = ", ".join(cls.get_supported_step_types())

            raise ValueError(
                f"Unsupported step type '{step_type}' "
                f"for step '{step_name}'. "
                f"Supported types: {supported}"
            )

        try:
            validated_schema = (
                schema_class.model_validate(
                    config
                )
            )
        except ValidationError as error:
            raise ValueError(
                f"Invalid {step_type} "
                f"configuration for step "
                f"'{step_name}': {error}"
            ) from error

        return step_class(
            config=validated_schema.model_dump(mode="python")
        )