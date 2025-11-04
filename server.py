"""
FastAPI MCP Server with streamable-http transport for OpenAlex API.
Implements Model Context Protocol with HTTP/SSE support for Google Cloud Run.
"""

import asyncio
import json
import logging
from typing import Any, Dict, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

from mcp_handler import MCPHandler
from config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info(f"Starting OpenAlex MCP Server on port {settings.PORT}")
    logger.info(f"Polite pool enabled with mailto: {settings.MAILTO_EMAIL}")
    yield
    logger.info("Shutting down OpenAlex MCP Server")


# Initialize FastAPI app
app = FastAPI(
    title="OpenAlex MCP Server",
    description="Model Context Protocol server for OpenAlex academic research API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize MCP handler
mcp_handler = MCPHandler()


def validate_origin(request: Request) -> bool:
    """
    Validate Origin header for security.
    For production, implement strict origin checking.
    """
    origin = request.headers.get("origin")
    # In development, allow all origins
    # In production, check against allowlist
    if settings.ALLOWED_ORIGINS and origin:
        return origin in settings.ALLOWED_ORIGINS
    return True


async def sse_generator(message_id: str, result: Any):
    """
    Generate Server-Sent Events stream for MCP responses.

    Args:
        message_id: JSON-RPC message ID
        result: Result data to stream
    """
    try:
        # Send result as SSE event
        response_data = {
            "jsonrpc": "2.0",
            "id": message_id,
            "result": result
        }
        event_data = f"data: {json.dumps(response_data)}\n\n"
        yield event_data.encode('utf-8')

    except Exception as e:
        logger.error(f"SSE streaming error: {e}")
        error_data = {
            "jsonrpc": "2.0",
            "id": message_id,
            "error": {
                "code": -32603,
                "message": "Internal error during streaming"
            }
        }
        event_data = f"data: {json.dumps(error_data)}\n\n"
        yield event_data.encode('utf-8')


@app.post("/mcp")
async def handle_mcp_post(request: Request):
    """
    Handle MCP JSON-RPC messages via POST.

    Supports both JSON responses and SSE streaming based on Accept header.
    """
    # Validate origin
    if not validate_origin(request):
        raise HTTPException(status_code=403, detail="Origin not allowed")

    try:
        # Parse JSON-RPC message
        body = await request.body()
        if not body:
            raise HTTPException(status_code=400, detail="Empty request body")

        try:
            message = json.loads(body)
        except json.JSONDecodeError as e:
            return JSONResponse(
                status_code=400,
                content={
                    "jsonrpc": "2.0",
                    "error": {
                        "code": -32700,
                        "message": "Parse error",
                        "data": str(e)
                    },
                    "id": None
                }
            )

        # Validate JSON-RPC format
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return JSONResponse(
                status_code=400,
                content={
                    "jsonrpc": "2.0",
                    "error": {
                        "code": -32600,
                        "message": "Invalid Request"
                    },
                    "id": message.get("id")
                }
            )

        # Handle the message
        response = await mcp_handler.handle_message(message)

        # Check Accept header for content negotiation
        accept_header = request.headers.get("accept", "application/json")

        # If notification (no id), return 202 Accepted
        if "id" not in message:
            return Response(status_code=202)

        # Return SSE stream if requested
        if "text/event-stream" in accept_header:
            return StreamingResponse(
                sse_generator(message.get("id"), response.get("result")),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "X-Accel-Buffering": "no"
                }
            )

        # Return JSON response
        return JSONResponse(content=response)

    except Exception as e:
        logger.error(f"Error handling POST request: {e}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "jsonrpc": "2.0",
                "error": {
                    "code": -32603,
                    "message": "Internal error",
                    "data": str(e)
                },
                "id": message.get("id") if 'message' in locals() else None
            }
        )


@app.get("/mcp")
async def handle_mcp_get(request: Request):
    """
    Optional GET endpoint for SSE streaming of server-initiated messages.

    This can be used for progress updates or other server-initiated communication.
    """
    # Validate origin
    if not validate_origin(request):
        raise HTTPException(status_code=403, detail="Origin not allowed")

    accept_header = request.headers.get("accept", "")

    if "text/event-stream" not in accept_header:
        return JSONResponse(
            status_code=400,
            content={
                "error": "GET /mcp requires Accept: text/event-stream"
            }
        )

    async def event_stream():
        """Generate server-initiated events."""
        # Send initial connection message
        data = {
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {
                "serverInfo": {
                    "name": "openalex-mcp-server",
                    "version": "1.0.0"
                }
            }
        }
        yield f"data: {json.dumps(data)}\n\n".encode('utf-8')

        # Keep connection alive
        while True:
            await asyncio.sleep(30)
            yield f": keepalive\n\n".encode('utf-8')

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


@app.get("/health")
async def health_check():
    """Health check endpoint for Cloud Run."""
    return {
        "status": "healthy",
        "service": "openalex-mcp-server",
        "version": "1.0.0"
    }


@app.get("/")
async def root():
    """Root endpoint with service information."""
    return {
        "service": "OpenAlex MCP Server",
        "version": "1.0.0",
        "transport": "streamable-http",
        "endpoints": {
            "mcp": "/mcp (POST for JSON-RPC, GET for SSE)",
            "health": "/health"
        },
        "documentation": "https://docs.openalex.org/"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=settings.PORT,
        log_level="info"
    )
