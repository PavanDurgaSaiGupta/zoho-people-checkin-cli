FROM mcr.microsoft.com/playwright/python:v1.50.0-noble

WORKDIR /app
COPY agent-harness /app/agent-harness
RUN pip install --no-cache-dir -e /app/agent-harness

ENV PORT=8765
EXPOSE 8765

CMD ["python", "-m", "cli_anything.zoho_checkin.mcp_server", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8765"]
