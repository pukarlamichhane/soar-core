# workflow/schema/request_schema.py

from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class RequestStepSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["request"]

    method: Literal[
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "HEAD",
    ] = "GET"

    url: str = Field(
        min_length=1,
        max_length=2_048,
    )

    default_headers: dict[str, str] = Field(
        default_factory=lambda: {
            "Accept": "application/json",
            "User-Agent": "SOAR-Core/0.1",
        }
    )

    headers: dict[str, str] = Field(
        default_factory=dict
    )

    allow_user_headers: bool = False

    user_headers_variable: str = Field(
        default="request_headers",
        min_length=1,
        max_length=200,
    )

    query_params: dict[str, Any] = Field(
        default_factory=dict
    )

    body: Any | None = None

    timeout_seconds: float = Field(
        default=30,
        gt=0,
        le=120,
    )

    save_as: str = Field(
        default="request_result",
        min_length=1,
        max_length=200,
    )

    next_step: str = Field(
        min_length=1,
        max_length=200,
    )

    @field_validator(
        "default_headers",
        "headers",
    )
    @classmethod
    def validate_headers(
        cls,
        headers: dict[str, str],
    ) -> dict[str, str]:
        blocked_headers = {
            "host",
            "content-length",
            "transfer-encoding",
            "connection",
            "proxy-authorization",
            "proxy-authenticate",
            "upgrade",
        }

        for name, value in headers.items():
            normalized_name = name.strip().lower()

            if not normalized_name:
                raise ValueError(
                    "Header name cannot be empty"
                )

            if normalized_name in blocked_headers:
                raise ValueError(
                    f"Header is not allowed: {name}"
                )

            if "\r" in name or "\n" in name:
                raise ValueError(
                    "Header name contains invalid characters"
                )

            if "\r" in value or "\n" in value:
                raise ValueError(
                    f"Header '{name}' contains invalid characters"
                )

        return headers