from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class ParallelBranchSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=100,
    )

    start_step: str = Field(
        min_length=1,
        max_length=200,
    )

    result_path: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Variable path returned by this branch"
        ),
    )


class ParallelStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["parallel"]

    parallel_id: str = Field(
        min_length=1,
        max_length=200,
    )

    branches: list[ParallelBranchSchema] = Field(
        min_length=2,
        max_length=20,
    )

    merge_step: str = Field(
        min_length=1,
        max_length=200,
    )

    max_workers: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    @model_validator(mode="after")
    def validate_branches(
        self,
    ) -> "ParallelStepSchema":
        names = [
            branch.name
            for branch in self.branches
        ]

        if len(names) != len(set(names)):
            raise ValueError(
                "Parallel branch names must be unique"
            )

        return self