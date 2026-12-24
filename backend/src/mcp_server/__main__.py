"""
Start the MCP server (from backend/):

    python -m src.mcp_server          # local: the AI app starts it and talks over stdin/stdout
    python -m src.mcp_server --http   # server: listens on port 9000, path /mcp
"""
import argparse
import logging
import os

from dotenv import load_dotenv

load_dotenv(dotenv_path=".env")  # must run before any module reads env vars

from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from src.mcp_server.server import mcp
from src.retrieval.reranker import rerank

HTTP_PORT = 9000


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


def main() -> None:
    parser = argparse.ArgumentParser(description="TrendLens MCP server")
    parser.add_argument("--http", action="store_true", help="serve over HTTP instead of stdin/stdout")
    args = parser.parse_args()

    # Logs go to stderr. In local mode stdout carries the protocol itself.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s — %(message)s")

    if not args.http:
        mcp.run()
        return

    # Load the model now, so the first visitor does not wait for it.
    rerank("warm up", [{"url": "", "text": "warm up"}], top_k=1)

    hosts = os.getenv("MCP_ALLOWED_HOSTS", f"localhost:{HTTP_PORT}").split(",")
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=HTTP_PORT,
        # Every request stands alone: no sessions to lose when the server restarts.
        stateless_http=True,
        json_response=True,
        max_request_body_size=16 * 1024,
        # Refuses requests addressed to another hostname, which is how a web page
        # would try to reach a server on a private network (DNS rebinding).
        transport_security=TransportSecuritySettings(
            allowed_hosts=hosts,
            allowed_origins=[f"https://{host}" for host in hosts],
        ),
    )


if __name__ == "__main__":
    main()
