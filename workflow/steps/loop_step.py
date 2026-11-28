# workflow/steps/loop_step.py

from typing import Any

from workflow.base_step import BaseStep


class LoopStep(BaseStep):
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str:
        loop_id = self.config["loop_id"]
        count = self.config["count"]
        index_variable = self.config["index_variable"]

        loop_state = variables.setdefault(
            "_loops",
            {},
        )

        current_index = loop_state.get(
            loop_id,
            0,
        )

        if current_index < count:
            variables[index_variable] = current_index

            loop_state[loop_id] = (
                current_index + 1
            )

            return self.config["body_step"]

        loop_state.pop(loop_id, None)
        variables.pop(index_variable, None)

        return self.config["next_step"]