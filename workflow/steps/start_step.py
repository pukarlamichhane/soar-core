from typing import Any

from workflow.base_step import BaseStep


class StartStep(BaseStep):

    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | None:
        return self.config["next_step"]
