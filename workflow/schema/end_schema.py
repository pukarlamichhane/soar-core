# workflow/schema/end_schema.py

from typing import Literal

from pydantic import BaseModel, ConfigDict


class EndStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["end"]