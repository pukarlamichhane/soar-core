from dataclasses import dataclass


@dataclass(frozen=True)
class ParallelBranchRoute:
    name: str
    start_step: str
    result_path: str


@dataclass(frozen=True)
class ParallelRoute:
    parallel_id: str
    branches: list[ParallelBranchRoute]
    merge_step: str
    max_workers: int