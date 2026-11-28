from typing import Any

from workflow.base_step import BaseStep
from workflow.routes import (
    ParallelBranchRoute,
    ParallelRoute,
)


class ParallelStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> ParallelRoute:
        branches = [
            ParallelBranchRoute(
                name=branch["name"],
                start_step=branch["start_step"],
                result_path=branch["result_path"],
            )
            for branch in self.config["branches"]
        ]

        return ParallelRoute(
            parallel_id=self.config["parallel_id"],
            branches=branches,
            merge_step=self.config["merge_step"],
            max_workers=self.config.get(
                "max_workers",
                5,
            ),
        )