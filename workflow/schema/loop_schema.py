# workflow/schema/loop_schema.py

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LoopStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["loop"]
    mode: Literal["count"] = "count"

    loop_id: str = Field(
        min_length=1,
        max_length=200,
    )

    count: int = Field(
        gt=0,
        le=10_000,
    )

    index_variable: str = Field(
        default="loop_index",
        min_length=1,
        max_length=200,
    )

    body_step: str = Field(
        min_length=1,
        max_length=200,
    )

    next_step: str = Field(
        min_length=1,
        max_length=200,
    )