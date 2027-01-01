# Plasma container image — build from source with zero local setup,
# or trial Plasma without installing anything on the host.
# NOTE: :ro on the socket mount does NOT make the Docker API
# read-only — socket access is root-equivalent (see SECURITY.md,
# including the socket-proxy compose example for real read-only).
#
#   docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock:ro \
#       ghcr.io/omnilertlab/plasma doctor
#   docker run --rm -it -v /var/run/docker.sock:/var/run/docker.sock:ro \
#       ghcr.io/omnilertlab/plasma          # the TUI
#
# The builder pins Blood 0.0.29 by SHA-256 (the same hashes the Blood
# installer verifies against its SHA256SUMS.txt) and produces a static
# musl binary, so the final image is FROM scratch: one file, nothing
# else. Mounting the Docker socket is root-equivalent on the host —
# read SECURITY.md before you do it with anyone's image, including ours.

FROM debian:trixie-slim AS builder
ARG TARGETARCH
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends \
      curl ca-certificates clang lld libc6-dev musl-tools musl-dev git \
 && rm -rf /var/lib/apt/lists/*

# Blood 0.0.29, pinned by SHA-256 per architecture.
RUN set -eu; \
    case "$TARGETARCH" in \
      amd64) blood_arch=linux-x86_64; sha=9b79537d6096747979ea1d63d92a14aacd4a041ab8e1b4c6e8e74329ab421083; musl_target=x86_64-unknown-linux-musl ;; \
      arm64) blood_arch=linux-arm64;  sha=7d89c373b932ae318c022644e7101fa9a2cd792ff293e76012c19abcc5b51025; musl_target=aarch64-unknown-linux-musl ;; \
      *) echo "unsupported TARGETARCH: $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    curl -fsSL "https://github.com/anomalyco/blood/releases/download/v0.0.29/blood-0.0.29-${blood_arch}.tar.gz" -o /tmp/blood.tar.gz; \
    echo "${sha}  /tmp/blood.tar.gz" | sha256sum -c -; \
    mkdir -p /opt/blood; \
    tar -xzf /tmp/blood.tar.gz -C /opt/blood; \
    ls /opt/blood; \
    echo "$musl_target" > /tmp/musl-target
ENV PATH="/opt/blood:$PATH"
RUN blood --version

WORKDIR /src
COPY package.blood package.lock ./
COPY *.blood ./
RUN set -eu; \
    BLOOD_CPU=generic blood build --release --opt=z --lto=full \
      --target "$(cat /tmp/musl-target)" -o /plasma; \
    ls -lh /plasma; \
    /plasma version

FROM scratch
LABEL io.modelcontextprotocol.server.name="io.github.omnilertlab/plasma"
COPY --from=builder /plasma /plasma
ENTRYPOINT ["/plasma"]
