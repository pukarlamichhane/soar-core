# workflow/steps/wait_step.py

import time
from typing import Any

from workflow.base_step import BaseStep
from workflow.schema.wait_schema import (
    DelayOrWaitStepSchema,
)


class DelayOrWaitStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        milliseconds = (
            self.config["milliseconds"]
        )

        time.sleep(
            milliseconds / 1_000
        )

        return self.config["next_step"]