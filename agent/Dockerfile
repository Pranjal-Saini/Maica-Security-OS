# Scanner agent image. Run read-only, as non-root, with outbound network only:
#   docker run -d --read-only -e SOS_TOKEN=<one-time token> -e CRM_DSN=... \
#     -v ./agent.toml:/config/agent.toml:ro -v sos-agent-state:/state securityos/agent
# agent.toml should set state_dir = "/state". Release images are signed with Cosign (CI, planned).
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY sos_agent ./sos_agent
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin agent && mkdir /state && chown agent /state
USER 10001
ENV PATH=/app/.venv/bin:$PATH
ENTRYPOINT ["python", "-m", "sos_agent"]
CMD ["scan", "--config", "/config/agent.toml", "--every", "86400"]
