# Only Linux binaries go into the scheduler, on both macOS and Linux hosts.
FROM python:3.12-slim-trixie AS base
RUN apt-get update && apt-get install -y --no-install-recommends \
        bash bubblewrap ca-certificates curl gh tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -m 1777 /var/lib/praxis \
    && useradd --create-home --uid 1000 --shell /bin/bash praxis
ENV HOME=/home/praxis
USER praxis

FROM base AS dagu-download
ARG TARGETARCH
WORKDIR /home/praxis
RUN set -eu; \
    case "$TARGETARCH" in \
      arm64) sha=16b9eaa00aff4c31d6e61552495bdbfdaf3145a558310fe5cc9f613a1bcc7c50 ;; \
      amd64) sha=bff5455c52a6dec827ebc24b00ce748285efdcce88523d14b716650633fff50f ;; \
      *) exit 1 ;; \
    esac; \
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
        "https://github.com/dagucloud/dagu/releases/download/v2.32.2/dagu_2.32.2_linux_$TARGETARCH.tar.gz" -o package.tgz; \
    echo "$sha  package.tgz" | sha256sum -c -; \
    tar -xzOf package.tgz dagu > dagu

FROM base AS scheduler
COPY --chmod=0644 praxis_credentials.py /usr/local/bin/
COPY --from=dagu-download --chmod=0755 /home/praxis/dagu /usr/local/bin/
WORKDIR /work
RUN dagu version && gh --version
CMD ["dagu", "version"]

FROM base AS codex-download
ARG TARGETARCH
WORKDIR /home/praxis
RUN set -eu; \
    case "$TARGETARCH" in \
      arm64) cpu=aarch64; sha=4ed8e88d543f90fb5d695303f739f3ec50a515cf1d8cf04f6c24e3d5c9b7409c ;; \
      amd64) cpu=x86_64; sha=5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008 ;; \
      *) exit 1 ;; \
    esac; \
    name=codex-$cpu-unknown-linux-musl; \
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
        "https://github.com/openai/codex/releases/download/rust-v0.180.0/$name.tar.gz" -o package.tgz; \
    echo "$sha  package.tgz" | sha256sum -c -; \
    tar -xzOf package.tgz "$name" > codex

# Use the standalone CLI so the final image needs neither Node.js nor npm.
# Digests from https://downloads.claude.ai/claude-code-releases/2.1.358/manifest.json
FROM base AS claude-download
ARG TARGETARCH
WORKDIR /home/praxis
RUN set -eu; \
    case "$TARGETARCH" in \
      arm64) cpu=arm64; sha=8e28298e689f84b8fbe66f09ecf9acade601a50383a2bf4631bb33dd1c21c401 ;; \
      amd64) cpu=x64; sha=b4867406bbf4053e627d466a46dde08b509962e4f0cd240deefc08ed440617d5 ;; \
      *) exit 1 ;; \
    esac; \
    curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
        "https://downloads.claude.ai/claude-code-releases/2.1.358/linux-$cpu/claude" -o claude; \
    echo "$sha  claude" | sha256sum -c -

FROM scheduler AS agent
COPY --chmod=0755 agent_plugins.py /usr/local/bin/praxis-agent

FROM agent AS claude
COPY --from=claude-download --chmod=0755 /home/praxis/claude /usr/local/bin/
RUN claude --version

# Keep the default build compatible with the original Codex scheduler.
FROM agent AS codex
COPY --from=codex-download --chmod=0755 /home/praxis/codex /usr/local/bin/
RUN codex --version
