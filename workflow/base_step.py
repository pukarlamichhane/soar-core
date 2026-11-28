from abc import ABC, abstractmethod
from typing import Any

from workflow.routes import ParallelRoute


class BaseStep(ABC):
    def __init__(
        self,
        config: dict[str, Any],
    ) -> None:
        self.config = config

    @abstractmethod
    def execute(
        self,
        variables: dict[str, Any],
    ) -> str | ParallelRoute | None:
        pass