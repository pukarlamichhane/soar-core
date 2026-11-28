import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from workflow.base_step import BaseStep


class CodeStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        if (
            variables.get("_dry_run")
            or variables.get("_mode") == "simulation"
        ):
            self._set_path(
                variables,
                self.config["save_as"],
                {
                    "success": True,
                    "simulated": True,
                    "message": "Code step skipped in simulation mode",
                },
            )

            return self.config.get("next_step")

        input_mapping = self.config.get("inputs", {})

        inputs = {
            input_name: self._get_path(
                variables,
                variable_path,
            )
            for input_name, variable_path
            in input_mapping.items()
        }

        payload = {
            "code": self.config["code"],
            "inputs": inputs,
        }

        worker_path = (
            Path(__file__).resolve().parent.parent
            / "code_worker.py"
        )

        timeout_seconds = self.config.get(
            "timeout_seconds",
            5,
        )

        memory_limit_mb = self.config.get(
            "memory_limit_mb",
            128,
        )

        try:
            process = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    str(worker_path),
                ],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env={
                    "PATH": os.environ.get("PATH", ""),
                },
                preexec_fn=self._create_limits(
                    memory_limit_mb
                ),
                check=False,
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(
                f"Code execution exceeded "
                f"{timeout_seconds} seconds"
            ) from error

        if process.returncode != 0:
            error_message = (
                process.stderr.strip()
                or "Code worker terminated unexpectedly"
            )

            raise RuntimeError(error_message)

        try:
            response = json.loads(process.stdout)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                "Code worker returned invalid output"
            ) from error

        if not response.get("success"):
            error_type = response.get(
                "error_type",
                "CodeError",
            )
            error_message = response.get(
                "error",
                "Unknown code execution error",
            )

            raise RuntimeError(
                f"{error_type}: {error_message}"
            )

        self._set_path(
            variables,
            self.config["save_as"],
            response["result"],
        )

        return self.config.get("next_step")

    def _create_limits(
        self,
        memory_limit_mb: int,
    ) -> Any:
        def apply_limits() -> None:
            import resource

            memory_bytes = memory_limit_mb * 1024 * 1024

            resource.setrlimit(
                resource.RLIMIT_AS,
                (memory_bytes, memory_bytes),
            )

            resource.setrlimit(
                resource.RLIMIT_CPU,
                (10, 10),
            )

            resource.setrlimit(
                resource.RLIMIT_NOFILE,
                (16, 16),
            )

            resource.setrlimit(
                resource.RLIMIT_NPROC,
                (0, 0),
            )

            resource.setrlimit(
                resource.RLIMIT_FSIZE,
                (1_000_000, 1_000_000),
            )

        return apply_limits

    def _get_path(
        self,
        variables: dict[str, Any],
        path: str,
    ) -> Any:
        current: Any = variables

        for part in path.split("."):
            if isinstance(current, dict):
                if part not in current:
                    raise KeyError(
                        f"Code input variable not found: "
                        f"{path}"
                    )

                current = current[part]

            elif isinstance(current, list):
                try:
                    current = current[int(part)]
                except (
                    ValueError,
                    IndexError,
                ):
                    raise KeyError(
                        f"Code input variable not found: "
                        f"{path}"
                    ) from None

            else:
                raise KeyError(
                    f"Code input variable not found: "
                    f"{path}"
                )

        return current

    def _set_path(
        self,
        variables: dict[str, Any],
        path: str,
        value: Any,
    ) -> None:
        parts = path.split(".")
        current = variables

        for part in parts[:-1]:
            existing = current.get(part)

            if existing is None:
                current[part] = {}
            elif not isinstance(existing, dict):
                raise TypeError(
                    f"Cannot store '{path}' because "
                    f"'{part}' is not an object"
                )

            current = current[part]

        current[parts[-1]] = value