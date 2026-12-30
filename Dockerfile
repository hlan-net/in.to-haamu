# Separate component build targets and a combined local stdio reference image.
FROM python:3.12-slim AS base
LABEL org.opencontainers.image.source="https://github.com/hlan-net/in.to-haamu" \
      org.opencontainers.image.licenses="Apache-2.0"
WORKDIR /app
COPY requirements.txt LICENSE /app/
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system haamu \
    && useradd --system --gid haamu --home-dir /app haamu \
    && mkdir -p /app/.haamu && chown haamu:haamu /app/.haamu
USER haamu

FROM base AS in
COPY in.haamu /app/in.haamu/
ENTRYPOINT ["python3", "in.haamu/main.py"]

FROM base AS to-sens
COPY haamu-sandbox/state.py /app/haamu-sandbox/state.py
COPY to.haamu-sens /app/to.haamu-sens/
ENTRYPOINT ["python3", "to.haamu-sens/server.py"]

FROM base AS to-limb
COPY haamu-sandbox/state.py /app/haamu-sandbox/state.py
COPY to.haamu-limb /app/to.haamu-limb/
ENTRYPOINT ["python3", "to.haamu-limb/server.py"]

FROM base AS sandbox
COPY haamu-sandbox /app/haamu-sandbox/
ENTRYPOINT ["python3", "haamu-sandbox/main.py"]

FROM base AS demo
COPY in.haamu /app/in.haamu/
COPY to.haamu-sens /app/to.haamu-sens/
COPY to.haamu-limb /app/to.haamu-limb/
COPY haamu-sandbox /app/haamu-sandbox/
COPY examples /app/examples/
CMD ["sh", "examples/run-demo.sh"]
