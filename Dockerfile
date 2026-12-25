FROM docker.io/library/python:3.13-slim
RUN useradd --system --uid 10001 app && mkdir -p /data/config /data/content /data/data && chown -R app /data
WORKDIR /app
COPY mcp_pro ./mcp_pro
# The source files may be owner-only; the app user must be able to read them.
RUN chmod -R a+rX /app
ENV MCP_PRO_HOME=/data MCP_PRO_IN_CONTAINER=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER app
CMD ["python3", "-m", "mcp_pro.cli", "serve"]
