from __future__ import annotations

import os
import unittest

os.environ.setdefault("SOAR_CORE_TOKEN", "test-token")
os.environ.setdefault(
    "SOAR_CORE_ALLOWED_ORIGINS",
    "http://localhost:5173",
)
os.environ.setdefault("SOAR_EGRESS_ALLOW_PRIVATE", "false")

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402
from workflow.graph_models import (  # noqa: E402
    WorkflowEdge,
    WorkflowNode,
    WorkflowNodeData,
)
from workflow.steps.code_step import CodeStep  # noqa: E402
from workflow.utils.egress import (  # noqa: E402
    EgressBlockedError,
    assert_url_allowed,
)
from workflow.workflow import WorkflowOrchestrator  # noqa: E402


TOKEN = {"X-Internal-Token": "test-token"}


def node(
    node_id: str,
    step_type: str,
    config: dict | None = None,
) -> WorkflowNode:
    return WorkflowNode(
        id=node_id,
        type=step_type,
        data=WorkflowNodeData(
            label=node_id,
            stepType=step_type,
            config=config or {},
        ),
    )


def edge(
    edge_id: str,
    source: str,
    target: str,
    handle: str | None = None,
) -> WorkflowEdge:
    return WorkflowEdge(
        id=edge_id,
        source=source,
        target=target,
        sourceHandle=handle,
    )


def start_end_graph() -> dict:
    return {
        "nodes": [
            node("start", "start").model_dump(),
            node("end", "end").model_dump(),
        ],
        "edges": [edge("e1", "start", "end").model_dump()],
        "mode": "simulation",
    }


class CoreAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["SOAR_CORE_TOKEN"] = "test-token"
        self.client = TestClient(app)

    def test_health_is_public(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)

    def test_execute_requires_token(self) -> None:
        response = self.client.post(
            "/internal/execute",
            json=start_end_graph(),
        )
        self.assertEqual(response.status_code, 401)

    def test_execute_rejects_wrong_token(self) -> None:
        response = self.client.post(
            "/internal/execute",
            json=start_end_graph(),
            headers={"X-Internal-Token": "wrong"},
        )
        self.assertEqual(response.status_code, 401)

    def test_execute_accepts_valid_token(self) -> None:
        response = self.client.post(
            "/internal/execute",
            json=start_end_graph(),
            headers=TOKEN,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("workflow_completed", response.text)
        self.assertIn("workflow_started", response.text)

    def test_workflow_run_is_protected(self) -> None:
        payload = {
            "nodes": start_end_graph()["nodes"],
            "edges": start_end_graph()["edges"],
            "input": {},
        }
        response = self.client.post("/workflow/run", json=payload)
        self.assertEqual(response.status_code, 401)

    def test_missing_configured_token_fails_closed(self) -> None:
        os.environ["SOAR_CORE_TOKEN"] = ""

        try:
            response = self.client.post(
                "/internal/execute",
                json=start_end_graph(),
                headers=TOKEN,
            )
        finally:
            os.environ["SOAR_CORE_TOKEN"] = "test-token"

        self.assertEqual(response.status_code, 503)


class CoreValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        os.environ["SOAR_CORE_TOKEN"] = "test-token"
        self.client = TestClient(app)

    def test_valid_graph(self) -> None:
        response = self.client.post(
            "/internal/validate",
            json=start_end_graph(),
            headers=TOKEN,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["valid"])

    def test_missing_start_is_invalid(self) -> None:
        response = self.client.post(
            "/internal/validate",
            json={
                "nodes": [node("only", "end").model_dump()],
                "edges": [],
                "mode": "simulation",
            },
            headers=TOKEN,
        )
        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertFalse(body["valid"])
        self.assertTrue(body["errors"])


class CoreSimulationTests(unittest.TestCase):
    def test_code_step_is_not_executed_in_simulation(self) -> None:
        step = CodeStep(
            {
                "type": "code",
                "code": "raise SystemExit('must not run')",
                "save_as": "out",
            }
        )
        variables: dict = {"_mode": "simulation"}

        next_step = step.execute(variables)

        self.assertIsNone(next_step)
        self.assertTrue(variables["out"]["simulated"])

    def test_parallel_branches_merge(self) -> None:
        graph = [
            node("start", "start"),
            node(
                "fan",
                "parallel",
                {
                    "parallel_id": "p1",
                    "branches": [
                        {
                            "name": "a",
                            "start_step": "va",
                            "result_path": "a_out",
                        },
                        {
                            "name": "b",
                            "start_step": "vb",
                            "result_path": "b_out",
                        },
                    ],
                    "merge_step": "m",
                    "max_workers": 2,
                },
            ),
            node(
                "va",
                "variable",
                {"action": "set", "variable": "a_out", "value": 1},
            ),
            node(
                "vb",
                "variable",
                {"action": "set", "variable": "b_out", "value": 2},
            ),
            node(
                "m",
                "merge",
                {
                    "parallel_id": "p1",
                    "target": "merged",
                    "strategy": "object",
                },
            ),
            node("end", "end"),
        ]
        edges = [
            edge("e1", "start", "fan"),
            edge("e2", "va", "m"),
            edge("e3", "vb", "m"),
            edge("e4", "m", "end"),
        ]

        orchestrator = WorkflowOrchestrator(
            nodes=graph,
            edges=edges,
            mode="simulation",
        )
        orchestrator.validate_steps()
        result = orchestrator.run(initial_variables={})

        self.assertEqual(
            result["merged"],
            {"a": 1, "b": 2},
        )

    def test_switch_config_is_not_polluted_with_routes(self) -> None:
        graph = [
            node("start", "start"),
            node(
                "sw",
                "switch",
                {
                    "variable": "kind",
                    "cases": [{"value": "a", "next_step": "end"}],
                    "default_step": "end",
                },
            ),
            node("end", "end"),
        ]
        edges = [edge("e1", "start", "sw")]

        orchestrator = WorkflowOrchestrator(
            nodes=graph,
            edges=edges,
            mode="simulation",
        )
        result = orchestrator.run(initial_variables={"kind": "a"})

        self.assertEqual(
            result["_execution"]["status"],
            "completed",
        )


class EgressGuardTests(unittest.TestCase):
    def test_rejects_non_http_schemes(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("file:///etc/passwd")

    def test_rejects_loopback(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("http://127.0.0.1:8000")

    def test_rejects_ipv6_loopback(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("http://[::1]/")

    def test_rejects_metadata_address(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("http://169.254.169.254/latest/meta-data")

    def test_rejects_private_range(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("http://10.0.0.10")

    def test_rejects_localhost_name(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("http://localhost")

    def test_rejects_embedded_credentials(self) -> None:
        with self.assertRaises(EgressBlockedError):
            assert_url_allowed("http://user:pass@93.184.216.34")

    def test_allows_public_literal(self) -> None:
        assert_url_allowed("http://93.184.216.34")


if __name__ == "__main__":
    unittest.main()
