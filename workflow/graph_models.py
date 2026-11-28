from typing import Any

from pydantic import BaseModel, Field


class WorkflowNodeData(BaseModel):
    label: str
    stepType: str
    config: dict[str, Any] = Field(
        default_factory=dict,
    )


class WorkflowNode(BaseModel):
    id: str
    type: str
    data: WorkflowNodeData


class WorkflowEdge(BaseModel):
    id: str
    source: str
    target: str
    sourceHandle: str | None = None
    targetHandle: str | None = None