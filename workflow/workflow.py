from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from typing import Any

from workflow.graph_models import (
    WorkflowEdge,
    WorkflowNode,
)
from workflow.routes import ParallelBranchRoute, ParallelRoute
from workflow.step_factory import StepFactory


WorkflowEventHandler = Callable[
    [dict[str, Any]],
    None,
]


class WorkflowOrchestrator:
    def __init__(
        self,
        nodes: list[WorkflowNode] | None = None,
        edges: list[WorkflowEdge] | None = None,
        workflow: dict[str, Any] | None = None,
        event_handler: WorkflowEventHandler | None = None,
        maximum_steps: int = 1_000,
        dry_run: bool = False,
        mode: str = "live",
        fixtures: dict[str, Any] | None = None,
    ) -> None:
        explicit_start = None
        if workflow is not None:
            nodes, edges, explicit_start = self._compile_playbook_dict(workflow)

        if nodes is None:
            raise ValueError("Workflow requires either 'nodes' or 'workflow' dictionary")

        self.nodes = nodes
        self.edges = edges or []
        self.event_handler = event_handler
        self.maximum_steps = maximum_steps
        self.dry_run = dry_run or (mode == "simulation")
        self.mode = mode
        self.fixtures = fixtures or {}

        self.nodes_by_id = self._index_nodes(self.nodes)
        self.outgoing_edges = self._index_edges(self.edges)
        self.start_node_id = explicit_start or self._find_start_node()

        self._validate_graph()
        self._validate_config_references()

    @staticmethod
    def _compile_playbook_dict(
        playbook: dict[str, Any],
    ) -> tuple[list[WorkflowNode], list[WorkflowEdge], str | None]:
        from workflow.graph_models import WorkflowNodeData

        steps = playbook.get("steps", {})
        start_step = playbook.get("start_step")
        nodes: list[WorkflowNode] = []
        edges: list[WorkflowEdge] = []

        for step_id, step_cfg in steps.items():
            step_type = step_cfg.get("type", "step")
            cfg_copy = dict(step_cfg)
            cfg_copy.pop("next_step", None)
            cfg_copy.pop("true_step", None)
            cfg_copy.pop("false_step", None)
            cfg_copy.pop("routes", None)

            node = WorkflowNode(
                id=step_id,
                type=step_type,
                data=WorkflowNodeData(
                    label=step_id,
                    stepType=step_type,
                    config=cfg_copy,
                ),
            )
            nodes.append(node)

            if "next_step" in step_cfg and step_cfg["next_step"]:
                edges.append(
                    WorkflowEdge(
                        id=f"edge_{step_id}_{step_cfg['next_step']}",
                        source=step_id,
                        target=step_cfg["next_step"],
                    )
                )

            if "true_step" in step_cfg and step_cfg["true_step"]:
                edges.append(
                    WorkflowEdge(
                        id=f"edge_{step_id}_true",
                        source=step_id,
                        target=step_cfg["true_step"],
                        sourceHandle="true",
                    )
                )

            if "false_step" in step_cfg and step_cfg["false_step"]:
                edges.append(
                    WorkflowEdge(
                        id=f"edge_{step_id}_false",
                        source=step_id,
                        target=step_cfg["false_step"],
                        sourceHandle="false",
                    )
                )

            if "routes" in step_cfg and isinstance(step_cfg["routes"], dict):
                for route_handle, route_target in step_cfg["routes"].items():
                    edges.append(
                        WorkflowEdge(
                            id=f"edge_{step_id}_{route_handle}",
                            source=step_id,
                            target=route_target,
                            sourceHandle=route_handle,
                        )
                    )

        return nodes, edges, start_step

    def _emit(
        self,
        event_type: str,
        **data: Any,
    ) -> None:
        if self.event_handler is None:
            return

        self.event_handler(
            {
                "type": event_type,
                **data,
            }
        )

    def _index_nodes(
        self,
        nodes: list[WorkflowNode],
    ) -> dict[str, WorkflowNode]:
        nodes_by_id: dict[str, WorkflowNode] = {}

        for node in nodes:
            if node.id in nodes_by_id:
                raise ValueError(
                    f"Duplicate node ID: '{node.id}'"
                )

            nodes_by_id[node.id] = node

        if not nodes_by_id:
            raise ValueError(
                "Workflow requires at least one node"
            )

        return nodes_by_id

    def _index_edges(
        self,
        edges: list[WorkflowEdge],
    ) -> dict[str, list[WorkflowEdge]]:
        outgoing: dict[
            str,
            list[WorkflowEdge],
        ] = {}

        edge_ids: set[str] = set()

        for edge in edges:
            if edge.id in edge_ids:
                raise ValueError(
                    f"Duplicate edge ID: '{edge.id}'"
                )

            edge_ids.add(edge.id)

            outgoing.setdefault(
                edge.source,
                [],
            ).append(edge)

        return outgoing

    def _find_start_node(self) -> str:
        start_nodes = [
            node
            for node in self.nodes
            if (
                node.type == "start"
                or node.data.stepType == "start"
            )
        ]

        if len(start_nodes) != 1:
            raise ValueError(
                "Workflow requires exactly one start node, "
                f"found {len(start_nodes)}"
            )

        return start_nodes[0].id

    def _validate_graph(self) -> None:
        for edge in self.edges:
            if edge.source not in self.nodes_by_id:
                raise ValueError(
                    f"Edge '{edge.id}' has unknown source "
                    f"'{edge.source}'"
                )

            if edge.target not in self.nodes_by_id:
                raise ValueError(
                    f"Edge '{edge.id}' has unknown target "
                    f"'{edge.target}'"
                )

        for node in self.nodes:
            step_type = self._get_step_type(node)
            edges = self._get_outgoing_edges(node.id)

            if step_type == "end" and edges:
                raise ValueError(
                    f"End node '{node.id}' cannot have "
                    "outgoing edges"
                )

            if (
                step_type not in {
                    "condition",
                    "switch",
                    "parallel",
                    "end",
                }
                and len(edges) > 1
            ):
                raise ValueError(
                    f"Node '{node.id}' can only have one "
                    "outgoing edge"
                )

            if step_type == "condition":
                self._validate_condition_edges(
                    node.id,
                    edges,
                )

    def _validate_condition_edges(
        self,
        node_id: str,
        edges: list[WorkflowEdge],
    ) -> None:
        handles: set[str] = set()

        for edge in edges:
            handle = edge.sourceHandle

            if handle not in {"true", "false"}:
                raise ValueError(
                    f"Condition node '{node_id}' has invalid "
                    f"sourceHandle '{handle}'. Expected "
                    "'true' or 'false'."
                )

            if handle in handles:
                raise ValueError(
                    f"Condition node '{node_id}' has multiple "
                    f"'{handle}' edges"
                )

            handles.add(handle)

        if not handles:
            raise ValueError(
                f"Condition node '{node_id}' requires at "
                "least one output edge"
            )

    def _validate_config_references(self) -> None:
        for node in self.nodes:
            step_type = self._get_step_type(node)
            config = node.data.config

            self._validate_reference(
                node.id,
                config.get("next_step"),
                "next_step",
            )

            if step_type == "loop":
                self._validate_reference(
                    node.id,
                    config.get("body_step"),
                    "body_step",
                )

            if step_type == "switch":
                cases = config.get("cases")

                if isinstance(cases, list):
                    for case in cases:
                        if isinstance(case, dict):
                            self._validate_reference(
                                node.id,
                                case.get("next_step"),
                                "case next_step",
                            )

                self._validate_reference(
                    node.id,
                    config.get("default_step"),
                    "default_step",
                )

            if step_type == "parallel":
                branches = config.get("branches")

                if isinstance(branches, list):
                    for branch in branches:
                        if isinstance(branch, dict):
                            self._validate_reference(
                                node.id,
                                branch.get("start_step"),
                                "branch start_step",
                            )

                merge_step = config.get("merge_step")

                self._validate_reference(
                    node.id,
                    merge_step,
                    "merge_step",
                )

                if (
                    isinstance(merge_step, str)
                    and merge_step in self.nodes_by_id
                ):
                    merge_node = self._get_node(merge_step)

                    if self._get_step_type(merge_node) != "merge":
                        raise ValueError(
                            f"Parallel node '{node.id}' merge_step "
                            f"'{merge_step}' is not a merge node"
                        )

                    merge_parallel_id = merge_node.data.config.get(
                        "parallel_id"
                    )

                    if (
                        merge_parallel_id is not None
                        and merge_parallel_id != config.get("parallel_id")
                    ):
                        raise ValueError(
                            f"Merge node '{merge_step}' parallel_id "
                            f"does not match parallel node '{node.id}'"
                        )

    def _validate_reference(
        self,
        node_id: str,
        target: Any,
        label: str,
    ) -> None:
        if target is None:
            return

        if (
            not isinstance(target, str)
            or target not in self.nodes_by_id
        ):
            raise ValueError(
                f"Node '{node_id}' {label} references "
                f"unknown node '{target}'"
            )

    def validate_steps(self) -> None:
        for node in self.nodes:
            config = self._build_step_config(node)
            StepFactory.create(config)

            if self._get_step_type(node) not in {
                "condition",
                "switch",
                "parallel",
                "end",
            }:
                self._validate_target(
                    node.id,
                    config.get("next_step"),
                )

    def _get_step_type(
        self,
        node: WorkflowNode,
    ) -> str:
        return node.data.stepType or node.type

    def _get_node(
        self,
        node_id: str,
    ) -> WorkflowNode:
        node = self.nodes_by_id.get(node_id)

        if node is None:
            raise ValueError(
                f"Workflow node not found: '{node_id}'"
            )

        return node

    def _get_outgoing_edges(
        self,
        node_id: str,
    ) -> list[WorkflowEdge]:
        return self.outgoing_edges.get(
            node_id,
            [],
        )

    def _find_edge_by_handle(
        self,
        node_id: str,
        handle: str,
    ) -> WorkflowEdge | None:
        for edge in self._get_outgoing_edges(node_id):
            if edge.sourceHandle == handle:
                return edge

        return None

    def _get_linear_target(
        self,
        node_id: str,
    ) -> str | None:
        edges = self._get_outgoing_edges(node_id)

        if not edges:
            return None

        if len(edges) > 1:
            raise ValueError(
                f"Node '{node_id}' has multiple outgoing "
                "edges but is not a branching node"
            )

        return edges[0].target

    def _build_step_config(
        self,
        node: WorkflowNode,
    ) -> dict[str, Any]:
        """
        Builds the configuration for only the node currently
        being executed.

        This does not compile the whole graph. Connections are
        read directly from the outgoing edges of this node.
        """
        step_type = self._get_step_type(node)

        config = {
            "type": step_type,
            **deepcopy(node.data.config),
        }

        if step_type == "end":
            return config

        if step_type == "condition":
            true_edge = self._find_edge_by_handle(
                node.id,
                "true",
            )

            false_edge = self._find_edge_by_handle(
                node.id,
                "false",
            )

            config["true_step"] = (
                true_edge.target
                if true_edge
                else None
            )

            config["false_step"] = (
                false_edge.target
                if false_edge
                else None
            )

            return config

        if step_type in {"switch", "parallel"}:
            # Switch routing is declared by `cases`/`default_step`; parallel
            # routing is declared by `branches`/`merge_step`. Adding an
            # unrelated `routes` key here fails each schema's extra="forbid".
            return config

        config["next_step"] = self._get_linear_target(
            node.id
        )

        return config

    def _validate_target(
        self,
        current_node_id: str,
        target_node_id: str | None,
    ) -> None:
        if (
            target_node_id is not None
            and target_node_id not in self.nodes_by_id
        ):
            raise ValueError(
                f"Node '{current_node_id}' routed to "
                f"unknown node '{target_node_id}'"
            )

    def _execute_parallel_route(
        self,
        route: ParallelRoute,
        variables: dict[str, Any],
    ) -> str:
        if route.merge_step not in self.nodes_by_id:
            raise ValueError(
                f"Parallel '{route.parallel_id}' merge step "
                f"'{route.merge_step}' does not exist"
            )

        if route.max_workers < 1:
            raise ValueError(
                f"Parallel '{route.parallel_id}' max_workers must be positive"
            )

        results: dict[str, Any] = {}

        def run_branch(
            branch: ParallelBranchRoute,
        ) -> tuple[str, Any]:
            branch_variables = deepcopy(variables)

            return (
                branch.name,
                self._execute_branch(
                    branch=branch,
                    variables=branch_variables,
                    merge_step=route.merge_step,
                    parallel_id=route.parallel_id,
                ),
            )

        with ThreadPoolExecutor(
            max_workers=min(route.max_workers, len(route.branches)),
        ) as executor:
            futures = {
                executor.submit(run_branch, branch): branch
                for branch in route.branches
            }

            for future in as_completed(futures):
                branch = futures[future]

                try:
                    name, value = future.result()
                except Exception as error:
                    raise RuntimeError(
                        f"Parallel branch '{branch.name}' failed: {error}"
                    ) from error

                results[name] = value

        storage = variables.setdefault("_parallel_results", {})
        storage[route.parallel_id] = results

        return route.merge_step

    def _execute_branch(
        self,
        branch: ParallelBranchRoute,
        variables: dict[str, Any],
        merge_step: str,
        parallel_id: str,
    ) -> Any:
        current_node_id: str | None = branch.start_step
        executed_steps = 0

        if current_node_id == merge_step:
            raise ValueError(
                f"Parallel branch '{branch.name}' starts at its merge step"
            )

        while (
            current_node_id is not None
            and current_node_id != merge_step
        ):
            executed_steps += 1

            if executed_steps > self.maximum_steps:
                raise RuntimeError(
                    f"Parallel branch '{branch.name}' exceeded the "
                    f"maximum step limit of {self.maximum_steps}"
                )

            node = self._get_node(current_node_id)
            step_type = self._get_step_type(node)
            step_config = self._build_step_config(node)

            self._emit(
                "branch_step_started",
                branch=branch.name,
                parallel_id=parallel_id,
                step_id=current_node_id,
                step_type=step_type,
            )

            try:
                step = StepFactory.create(step_config)
                route = step.execute(variables)
            except Exception as error:
                self._emit(
                    "branch_step_failed",
                    branch=branch.name,
                    parallel_id=parallel_id,
                    step_id=current_node_id,
                    error=str(error),
                )

                raise RuntimeError(
                    f"Step '{current_node_id}' in branch "
                    f"'{branch.name}' failed: {error}"
                ) from error

            explainability = variables.pop("_explainability", None)
            payload: dict[str, Any] = {
                "branch": branch.name,
                "parallel_id": parallel_id,
                "step_id": current_node_id,
                "step_type": step_type,
                "next_step": (
                    None
                    if isinstance(route, ParallelRoute)
                    else route
                ),
            }

            if explainability:
                payload["explainability"] = explainability

            self._emit("branch_step_completed", **payload)

            if isinstance(route, ParallelRoute):
                current_node_id = self._execute_parallel_route(
                    route=route,
                    variables=variables,
                )
                continue

            self._validate_target(
                current_node_id=current_node_id,
                target_node_id=route,
            )

            current_node_id = route

        if current_node_id != merge_step:
            raise ValueError(
                f"Parallel branch '{branch.name}' never reached "
                f"merge step '{merge_step}'"
            )

        return self._resolve_path(
            variables,
            branch.result_path,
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
                        f"Parallel result path not found: {path}"
                    )

                current = current[part]
                continue

            if isinstance(current, list):
                try:
                    current = current[int(part)]
                except (ValueError, IndexError) as error:
                    raise KeyError(
                        f"Parallel result path not found: {path}"
                    ) from error

                continue

            raise KeyError(
                f"Parallel result path not found: {path}"
            )

        return current

    def run(
        self,
        initial_variables: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        variables = deepcopy(
            initial_variables or {},
        )
        variables["_mode"] = self.mode
        if self.dry_run:
            variables["_dry_run"] = True
        if self.fixtures:
            variables["_fixtures"] = deepcopy(self.fixtures)

        current_node_id: str | None = (
            self.start_node_id
        )

        execution_path: list[str] = []
        executed_steps = 0

        self._emit(
            "workflow_started",
            start_step=current_node_id,
        )

        while current_node_id is not None:
            executed_steps += 1

            if executed_steps > self.maximum_steps:
                raise RuntimeError(
                    "Workflow exceeded the maximum "
                    f"step limit of {self.maximum_steps}"
                )

            node = self._get_node(
                current_node_id
            )

            step_type = self._get_step_type(
                node
            )

            step_config = self._build_step_config(
                node
            )

            execution_path.append(
                current_node_id
            )

            self._emit(
                "step_started",
                step_id=current_node_id,
                step_type=step_type,
            )

            try:
                step = StepFactory.create(
                    step_config
                )

                route = step.execute(
                    variables
                )

            except Exception as error:
                self._emit(
                    "step_failed",
                    step_id=current_node_id,
                    error=str(error),
                )

                raise RuntimeError(
                    f"Step '{current_node_id}' failed: "
                    f"{error}"
                ) from error

            explainability = variables.pop("_explainability", None)
            emit_payload: dict[str, Any] = {
                "step_id": current_node_id,
                "step_type": step_type,
                "next_step": (
                    None
                    if isinstance(route, ParallelRoute)
                    else route
                ),
            }
            if explainability:
                emit_payload["explainability"] = explainability

            self._emit(
                "step_completed",
                **emit_payload,
            )

            if isinstance(route, ParallelRoute):
                current_node_id = self._execute_parallel_route(
                    route=route,
                    variables=variables,
                )
                continue

            self._validate_target(
                current_node_id=current_node_id,
                target_node_id=route,
            )

            current_node_id = route

        variables["_execution"] = {
            "status": "completed",
            "executed_steps": executed_steps,
            "execution_path": execution_path,
        }

        self._emit(
            "workflow_completed",
            result=variables,
        )

        return variables