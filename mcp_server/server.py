import asyncio
import json
import logging
import os
import re
from pathlib import Path
from time import perf_counter

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from .api_client import BoardError, make_client
from .posts import get_post

server = Server("jungle-board")


@server.list_tools()
async def list_tools():
    return [types.Tool(
        name="get_post",
        description="게시글 ID로 본문과 작성 정보 및 전체 댓글을 조회합니다. 댓글은 기본 포함입니다.",
        annotations=types.ToolAnnotations(readOnlyHint=True),
        inputSchema={
            "type": "object",
            "properties": {
                "post_id": {"type": "string", "description": "24자리 16진수 게시글 ID"},
                "include_comments": {"type": "boolean", "default": True},
            },
            "required": ["post_id"],
            "additionalProperties": False,
        },
    )]


def result(payload, error=False):
    return types.CallToolResult(
        isError=error,
        structuredContent=payload,
        content=[types.TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
    )


@server.call_tool()
async def call_tool(name, arguments):
    if name != "get_post":
        return result({"error": {"code": "UNKNOWN_TOOL", "message": "등록되지 않은 도구입니다."}}, True)
    try:
        async with make_client() as client:
            request_id = ascii(server.request_context.request_id)

            async def on_request(request):
                log.info("id=%s HTTP %s %s", request_id, request.method, request.url.path)

            async def on_response(response):
                log.info("id=%s HTTP status=%d", request_id, response.status_code)

            client.event_hooks["request"].append(on_request)
            client.event_hooks["response"].append(on_response)
            return result(await get_post(client, **arguments))
    except BoardError as exc:
        return result({"error": {"code": exc.code, "message": str(exc)}}, True)


log = logging.getLogger("jungle_board")


def configure_logging():
    directory = Path(os.getenv("BOARD_LOG_DIR") or Path(__file__).resolve().parents[1] / "logs")
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(directory / "mcp.log", encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()  # stdout belongs to MCP stdio.
        logging.warning("Cannot open mcp.log; using stderr")
    handler.setFormatter(logging.Formatter(
        "%(asctime)s pid=%(process)d %(message)s"
    ))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False


def trace_request(request_type):
    # Wrap SDK validation as well as the tool implementation.
    handle = server.request_handlers[request_type]

    async def traced(request):
        ctx = server.request_context
        client = ctx.session.client_params.clientInfo.name
        prefix = f"client={ascii(client[:80])} id={ascii(ctx.request_id)} {request.method}"
        if isinstance(request, types.CallToolRequest):
            args = request.params.arguments or {}
            post = args.get("post_id")
            if not isinstance(post, str) or not re.fullmatch(r"[0-9a-fA-F]{24}", post):
                post = "<invalid>"
            comments = args.get("include_comments", True)
            prefix += f" tool={ascii(request.params.name[:64])} post_id={post}"
            prefix += f" include_comments={comments if isinstance(comments, bool) else '<invalid>'}"
        start = perf_counter()
        log.info("%s started", prefix)
        status = "interrupted"
        try:
            response = await handle(request)
            status = "completed"
            if getattr(response.root, "isError", False):
                data = response.root.structuredContent or {}
                status = "failed code=" + data.get("error", {}).get("code", "SDK_ERROR")
            return response
        finally:
            log.info("%s %s elapsed_ms=%.1f", prefix, status, (perf_counter() - start) * 1000)

    server.request_handlers[request_type] = traced


async def main():
    configure_logging()
    trace_request(types.ListToolsRequest)
    trace_request(types.CallToolRequest)
    log.info("jungle-board stdio started")
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
