from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class MergeStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["merge"]

    parallel_id: str = Field(
        min_length=1,
        max_length=200,
    )

    target: str = Field(
        min_length=1,
        max_length=500,
    )

    strategy: Literal[
        "object",
        "list",
        "flatten",
        "merge",
        "first",
    ] = "object"

    cleanup: bool = True

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )