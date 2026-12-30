# viva-mcp — hosted HTTP deployment (RFC-0009 P3).
#
# A small FastMCP server that proxies MCP tool calls to compose-api. Its rate limits
# and run budget live in the process: run one replica (DEPLOY.md).
# Intended to run co-located with compose-api behind a TLS-terminating reverse
# proxy, exposing a stable public URL that claude.ai Chat (and any remote MCP
# client) connects to.
#
#   build:  docker build -t viva-mcp .
#   run:    docker run -p 127.0.0.1:8000:8000 -e VIVA_MCP_AUTH=none viva-mcp   # http://127.0.0.1:8000/mcp
#
# It will not start until VIVA_MCP_AUTH says who may call: auth0 (callers sign in,
# deploy/OAUTH.md) or none (no sign-in, private deployments only; deploy/DEPLOY.md).

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Serve the remote (streamable-HTTP) transport on all interfaces.
    VIVA_MCP_TRANSPORT=http \
    VIVA_MCP_HOST=0.0.0.0 \
    VIVA_MCP_PATH=/mcp \
    # compose-api endpoint. When co-located, point this at the INTERNAL
    # compose-api address to avoid a public round-trip.
    COMPOSE_API_URL=https://compose.cam.uchc.edu

WORKDIR /app

# Install the package. Copying only what the build needs keeps the layer small;
# deps are pure-Python so no build toolchain is required.
COPY pyproject.toml README.md ./
COPY viva_mcp ./viva_mcp
RUN pip install ".[recorded]"

# Run as a non-root user.
RUN useradd --create-home --uid 10001 app
USER app

# The listen port. VIVA_MCP_PORT (or $PORT, honored by the entry point) overrides
# it; a PaaS that injects $PORT works without changes.
EXPOSE 8000

# Rely on the VIVA_MCP_* env above for transport/host/path/port so the same image
# works for a fixed-port reverse proxy (default 8000) and a $PORT-injecting PaaS.
CMD ["viva-mcp"]
