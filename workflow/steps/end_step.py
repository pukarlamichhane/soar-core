# workflow/steps/end_step.py

from typing import Any

from workflow.base_step import BaseStep


class EndStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> None:
        return None