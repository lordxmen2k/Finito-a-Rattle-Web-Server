FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    RUSTUP_HOME=/usr/local/rustup \
    CARGO_HOME=/usr/local/cargo \
    PATH=/usr/local/cargo/bin:/usr/local/bin:$PATH

RUN apt-get update && apt-get install -y --no-install-recommends \
      bash build-essential ca-certificates coreutils curl file git patch pkg-config \
      python3 unzip xz-utils zip \
    && rm -rf /var/lib/apt/lists/*

# Bazelisk, installed as `bazel` as Rattle's build instructions require.
RUN curl -fsSL -o /usr/local/bin/bazel \
      https://github.com/bazelbuild/bazelisk/releases/latest/download/bazelisk-linux-amd64 \
    && chmod +x /usr/local/bin/bazel \
    && bazel version

# Rust toolchain pinned by antt/rust-toolchain.toml, with the musl target used by bootstrap.sh.
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh \
    && sh /tmp/rustup-init.sh -y --no-modify-path --profile minimal --default-toolchain nightly-2026-08-15 \
    && rustup component add --toolchain nightly-2026-08-15 clippy rustfmt \
    && rustup target add --toolchain nightly-2026-08-15 x86_64-unknown-linux-musl \
    && rm -f /tmp/rustup-init.sh

WORKDIR /work
CMD ["sleep", "infinity"]
