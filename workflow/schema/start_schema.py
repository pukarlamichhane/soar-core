from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

class StartNodeSchema(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    type: Literal["start"]

    trigger_type: Literal["manual"] = Field(
        default="manual",
        alias="triggerType",
    )

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )