# workflow/steps/request_step.py

import json
import re
from typing import Any

import httpx

from workflow.base_step import BaseStep
from workflow.settings import load_settings
from workflow.utils.egress import assert_url_allowed


class RequestStep(BaseStep):
    BLOCKED_HEADERS = {
        "host",
        "content-length",
        "transfer-encoding",
        "connection",
        "proxy-authorization",
        "proxy-authenticate",
        "upgrade",
    }

    TEMPLATE_PATTERN = re.compile(
        r"\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}\}"
    )

    def execute(
        self,
        variables: dict[str, Any],
    ) -> str:
        method = self.config["method"]
        url = self._render_string(
            self.config["url"],
            variables,
        )

        headers = self._build_headers(variables)

        query_params = self._render_value(
            self.config.get("query_params", {}),
            variables,
        )

        json_body = self._render_value(
            self.config.get("body"),
            variables,
        )

        timeout = self.config.get(
            "timeout_seconds",
            30,
        )

        fixtures = variables.get("_fixtures", {})
        save_as = self.config.get("save_as")
        matched_fixture = None
        if save_as and save_as in fixtures:
            matched_fixture = fixtures[save_as]
        elif url in fixtures:
            matched_fixture = fixtures[url]

        if matched_fixture is not None:
            if isinstance(matched_fixture, dict):
                result = {
                    "success": True,
                    "status_code": 200,
                    "fixture": True,
                    "body": matched_fixture,
                    **matched_fixture,
                }
            else:
                result = {
                    "success": True,
                    "status_code": 200,
                    "fixture": True,
                    "body": matched_fixture,
                }
            if save_as:
                variables[save_as] = result
            return self.config["next_step"]

        if variables.get("_dry_run") or variables.get("_mode") == "simulation":
            result = {
                "success": True,
                "status_code": 200,
                "simulated": True,
                "body": {
                    "message": f"Simulated {method} to {url} (simulation mode)",
                    "simulated": True,
                    "method": method,
                    "url": url,
                },
            }
            if save_as:
                variables[save_as] = result
            return self.config["next_step"]

        assert_url_allowed(url)

        limit = load_settings().max_response_bytes

        try:
            with httpx.stream(
                method=method,
                url=url,
                headers=headers,
                params=query_params,
                json=json_body,
                timeout=timeout,
                follow_redirects=False,
                trust_env=False,
            ) as response:
                status_code = response.status_code
                content_type = response.headers.get(
                    "content-type",
                    "",
                ).lower()
                content = self._read_limited(
                    response,
                    limit,
                )
                is_success = response.is_success

        except httpx.TimeoutException as error:
            raise RuntimeError(
                f"Request timed out after {timeout} seconds"
            ) from error

        except httpx.RequestError as error:
            raise RuntimeError(
                f"HTTP request failed: {error}"
            ) from error

        result = {
            "success": is_success,
            "status_code": status_code,
            "body": self._parse_bytes(
                content,
                content_type,
            ),
        }

        save_as = self.config.get("save_as")
        if save_as:
            variables[save_as] = result

        if not is_success:
            raise RuntimeError(
                f"Request returned HTTP "
                f"{status_code}"
            )

        return self.config["next_step"]

    def _build_headers(
        self,
        variables: dict[str, Any],
    ) -> dict[str, str]:
        headers: dict[str, str] = {}

        default_headers = self.config.get(
            "default_headers",
            {},
        )

        configured_headers = self.config.get(
            "headers",
            {},
        )

        headers.update(
            self._render_headers(
                default_headers,
                variables,
            )
        )

        headers.update(
            self._render_headers(
                configured_headers,
                variables,
            )
        )

        if self.config.get(
            "allow_user_headers",
            False,
        ):
            variable_name = self.config.get(
                "user_headers_variable",
                "request_headers",
            )

            user_headers = variables.get(
                variable_name,
                {},
            )

            if not isinstance(user_headers, dict):
                raise TypeError(
                    f"'{variable_name}' must be "
                    "a dictionary"
                )

            validated_user_headers = (
                self._validate_runtime_headers(
                    user_headers
                )
            )

            headers.update(
                validated_user_headers
            )

        return headers

    def _render_headers(
        self,
        headers: dict[str, Any],
        variables: dict[str, Any],
    ) -> dict[str, str]:
        return {
            str(name): self._render_string(
                str(value),
                variables,
            )
            for name, value in headers.items()
        }

    def _validate_runtime_headers(
        self,
        headers: dict[str, Any],
    ) -> dict[str, str]:
        validated: dict[str, str] = {}

        for name, value in headers.items():
            name = str(name).strip()
            value = str(value)

            if not name:
                raise ValueError(
                    "Header name cannot be empty"
                )

            if name.lower() in self.BLOCKED_HEADERS:
                raise ValueError(
                    f"User header is not allowed: {name}"
                )

            if (
                "\r" in name
                or "\n" in name
                or "\r" in value
                or "\n" in value
            ):
                raise ValueError(
                    f"Invalid header: {name}"
                )

            validated[name] = value

        return validated

    def _render_value(
        self,
        value: Any,
        variables: dict[str, Any],
    ) -> Any:
        if isinstance(value, str):
            full_match = self.TEMPLATE_PATTERN.fullmatch(
                value
            )

            if full_match:
                return self._resolve_path(
                    variables,
                    full_match.group(1),
                )

            return self._render_string(
                value,
                variables,
            )

        if isinstance(value, dict):
            return {
                key: self._render_value(
                    item,
                    variables,
                )
                for key, item in value.items()
            }

        if isinstance(value, list):
            return [
                self._render_value(
                    item,
                    variables,
                )
                for item in value
            ]

        return value

    def _render_string(
        self,
        value: str,
        variables: dict[str, Any],
    ) -> str:
        def replace(
            match: re.Match[str],
        ) -> str:
            resolved = self._resolve_path(
                variables,
                match.group(1),
            )

            return str(resolved)

        return self.TEMPLATE_PATTERN.sub(
            replace,
            value,
        )

    @staticmethod
    def _resolve_path(
        variables: dict[str, Any],
        path: str,
    ) -> Any:
        current: Any = variables

        for part in path.split("."):
            if isinstance(current, dict):
                if part not in current:
                    raise KeyError(
                        f"Variable not found: {path}"
                    )

                current = current[part]
                continue

            if isinstance(current, list):
                try:
                    current = current[int(part)]
                except (ValueError, IndexError) as error:
                    raise KeyError(
                        f"Variable not found: {path}"
                    ) from error

                continue

            raise KeyError(
                f"Variable not found: {path}"
            )

        return current

    @staticmethod
    def _read_limited(
        response: httpx.Response,
        limit: int,
    ) -> bytes:
        chunks: list[bytes] = []
        total = 0

        for chunk in response.iter_bytes():
            total += len(chunk)

            if total > limit:
                raise RuntimeError(
                    f"Response exceeded the {limit} byte limit"
                )

            chunks.append(chunk)

        return b"".join(chunks)

    @staticmethod
    def _parse_bytes(
        content: bytes,
        content_type: str,
    ) -> Any:
        if not content:
            return None

        if "application/json" in content_type:
            try:
                return json.loads(content)
            except (UnicodeDecodeError, ValueError):
                pass

        return content.decode(
            "utf-8",
            errors="replace",
        )