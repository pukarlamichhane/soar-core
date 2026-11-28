# workflow/schema/wait_schema.py

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DelayOrWaitStepSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    type: Literal["wait"]

    milliseconds: int = Field(
        alias="duration",
        gt=0,
        le=86_400_000,
        description="Wait duration in milliseconds",
    )

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )