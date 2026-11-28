from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CodeStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["code"]

    language: Literal["python"] = "python"

    code: str = Field(
        min_length=1,
        max_length=20_000,
        description=(
            "Python code that assigns its output to result"
        ),
    )

    inputs: dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Input names mapped to workflow variable paths"
        ),
    )

    save_as: str = Field(
        min_length=1,
        max_length=500,
        description=(
            "Workflow variable path where result is stored"
        ),
    )

    timeout_seconds: float = Field(
        default=5,
        gt=0,
        le=30,
    )

    memory_limit_mb: int = Field(
        default=128,
        ge=32,
        le=512,
    )

    next_step: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )