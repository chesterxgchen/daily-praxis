# Only Linux binaries go into the scheduler, on both macOS and Linux hosts.
FROM python:3.12-slim-trixie AS base
RUN apt-get update && apt-get install -y --no-install-recommends \
        bash bubblewrap ca-certificates curl gh tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && install -d -m 1777 /var/lib/praxis \
    && useradd --create-home --uid 1000 --shell /bin/bash praxis
ENV HOME=/home/praxis
USER praxis

FROM base AS tools
ARG TARGETARCH
WORKDIR /home/praxis
RUN set -eu; \
    case "$TARGETARCH" in \
      arm64) cpu=aarch64; \
        dagu_sha=16b9eaa00aff4c31d6e61552495bdbfdaf3145a558310fe5cc9f613a1bcc7c50; \
        codex_sha=4ed8e88d543f90fb5d695303f739f3ec50a515cf1d8cf04f6c24e3d5c9b7409c ;; \
      amd64) cpu=x86_64; \
        dagu_sha=bff5455c52a6dec827ebc24b00ce748285efdcce88523d14b716650633fff50f; \
        codex_sha=5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008 ;; \
      *) exit 1 ;; \
    esac; \
    fetch() { \
        curl -q -fsSL --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
            "https://github.com/$1" -o package.tgz; \
        echo "$2  package.tgz" | sha256sum -c -; \
        tar -xzOf package.tgz "$3" > "$4"; \
    }; \
    name=codex-$cpu-unknown-linux-musl; \
    fetch "dagucloud/dagu/releases/download/v2.32.2/dagu_2.32.2_linux_$TARGETARCH.tar.gz" "$dagu_sha" dagu dagu; \
    fetch "openai/codex/releases/download/rust-v0.180.0/$name.tar.gz" "$codex_sha" "$name" codex

FROM base
COPY --from=tools --chmod=0755 /home/praxis/dagu /home/praxis/codex /usr/local/bin/
WORKDIR /work
RUN dagu version && gh --version && codex --version
CMD ["dagu", "version"]
