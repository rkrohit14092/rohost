FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      nodejs npm git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN npm install -g @github/copilot
WORKDIR /app
COPY . /app
RUN pip install --no-cache-dir -e .
# Rohost's home is a persistent volume: memory survives VM/container replacement.
ENV ROHOST_HOME=/home/rohost/.rohost
VOLUME ["/home/rohost/.rohost"]
# Auth: pass COPILOT_GITHUB_TOKEN (fine-grained PAT, Copilot Requests) at run time.
CMD ["rohost", "daemon"]
