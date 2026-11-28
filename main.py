from __future__ import annotations

import asyncio
import hmac
import logging
from collections.abc import AsyncGenerator
from typing import Any, Literal

import orjson
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from workflow.graph_models import (
    WorkflowEdge,
    WorkflowNode,
)
from workflow.settings import load_settings
from workflow.workflow import WorkflowOrchestrator


logger = logging.getLogger("soar_core")

app = FastAPI(
    title="SOAR Core",
    version="0.2.1",
)


_initial_settings = load_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_initial_settings.allowed_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_internal_token(
    x_internal_token: str | None = Header(
        default=None,
        alias="X-Internal-Token",
    ),
) -> None:
    settings = load_settings()

    if not settings.internal_token:
        raise HTTPException(
            status_code=503,
            detail="Core internal token is not configured",
        )

    if x_internal_token is None or not hmac.compare_digest(
        x_internal_token,
        settings.internal_token,
    ):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized",
        )


class WorkflowRunRequest(BaseModel):
    nodes: list[WorkflowNode] = Field(
        min_length=1,
    )
    edges: list[WorkflowEdge] = Field(
        default_factory=list,
    )
    input: dict[str, Any] = Field(
        default_factory=dict,
    )
    dry_run: bool = Field(
        default=False,
    )
    mode: Literal["simulation", "debug", "live"] = Field(
        default="live",
    )
    fixtures: dict[str, Any] = Field(
        default_factory=dict,
    )


class InternalExecuteRequest(BaseModel):
    nodes: list[WorkflowNode] = Field(
        min_length=1,
    )
    edges: list[WorkflowEdge] = Field(
        default_factory=list,
    )
    variables: dict[str, Any] = Field(
        default_factory=dict,
    )
    mode: Literal["simulation", "debug", "live"] = Field(
        default="live",
    )
    fixtures: dict[str, Any] = Field(
        default_factory=dict,
    )
    dry_run: bool = Field(
        default=False,
    )
    trace: bool = Field(
        default=True,
    )


class InternalValidateRequest(BaseModel):
    nodes: list[WorkflowNode] = Field(
        min_length=1,
    )
    edges: list[WorkflowEdge] = Field(
        default_factory=list,
    )
    mode: Literal["simulation", "debug", "live"] = Field(
        default="simulation",
    )


async def _execute_stream(
    nodes: list[WorkflowNode],
    edges: list[WorkflowEdge],
    initial_variables: dict[str, Any],
    dry_run: bool,
    mode: str,
    fixtures: dict[str, Any],
) -> StreamingResponse:
    async def event_stream() -> AsyncGenerator[str, None]:
        event_queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        event_loop = asyncio.get_running_loop()

        def send_event(event: dict[str, Any]) -> None:
            event_loop.call_soon_threadsafe(
                event_queue.put_nowait,
                event,
            )

        def execute_workflow() -> None:
            try:
                orchestrator = WorkflowOrchestrator(
                    nodes=nodes,
                    edges=edges,
                    event_handler=send_event,
                    dry_run=dry_run,
                    mode=mode,
                    fixtures=fixtures,
                )

                orchestrator.run(
                    initial_variables=initial_variables,
                )

            except Exception as error:
                logger.exception("Workflow failed")
                send_event(
                    {
                        "type": "workflow_failed",
                        "error": str(error),
                    }
                )

            finally:
                event_loop.call_soon_threadsafe(
                    event_queue.put_nowait,
                    None,
                )

        workflow_task = asyncio.create_task(
            asyncio.to_thread(execute_workflow)
        )

        try:
            while True:
                event = await event_queue.get()
                if event is None:
                    break

                yield (
                    orjson.dumps(
                        event,
                        default=str,
                    ).decode("utf-8")
                    + "\n"
                )

        finally:
            await workflow_task

    return StreamingResponse(
        content=event_stream(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/workflow/run", dependencies=[Depends(verify_internal_token)])
async def run_workflow(
    request: WorkflowRunRequest,
) -> StreamingResponse:
    effective_dry_run = request.dry_run or (request.mode == "simulation")
    return await _execute_stream(
        nodes=request.nodes,
        edges=request.edges,
        initial_variables=request.input,
        dry_run=effective_dry_run,
        mode=request.mode,
        fixtures=request.fixtures,
    )


@app.post("/internal/execute", dependencies=[Depends(verify_internal_token)])
async def internal_execute(
    request: InternalExecuteRequest,
) -> StreamingResponse:
    effective_dry_run = request.dry_run or (request.mode == "simulation")
    return await _execute_stream(
        nodes=request.nodes,
        edges=request.edges,
        initial_variables=request.variables,
        dry_run=effective_dry_run,
        mode=request.mode,
        fixtures=request.fixtures,
    )


@app.post(
    "/internal/validate",
    dependencies=[Depends(verify_internal_token)],
)
async def internal_validate(
    request: InternalValidateRequest,
) -> JSONResponse:
    try:
        orchestrator = WorkflowOrchestrator(
            nodes=request.nodes,
            edges=request.edges,
            mode=request.mode,
        )
        orchestrator.validate_steps()
    except Exception as error:
        return JSONResponse(
            status_code=422,
            content={
                "valid": False,
                "errors": [str(error)],
            },
        )

    return JSONResponse(
        status_code=200,
        content={
            "valid": True,
            "errors": [],
        },
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "healthy",
    }


if __name__ == "__main__":
    settings = load_settings()

    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
    )