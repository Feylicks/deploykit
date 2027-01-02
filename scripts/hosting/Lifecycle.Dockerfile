FROM deploykit-hosting-test:010 AS guest
RUN apt-get update && apt-get install -y --no-install-recommends linux-image-cloud-amd64 cpio && rm -rf /var/lib/apt/lists/*
COPY --from=node:24-bookworm-slim /usr/local/bin/node /usr/bin/node
COPY --from=node:24-bookworm-slim /usr/local/lib/node_modules/npm /usr/lib/node_modules/npm
RUN ln -s /usr/lib/node_modules/npm/bin/npm-cli.js /usr/bin/npm
FROM debian:trixie-slim AS runner
RUN apt-get update && apt-get install -y --no-install-recommends qemu-system-x86 && rm -rf /var/lib/apt/lists/*
FROM deploykit-hosting-test:010 AS renewal
RUN apt-get update && apt-get install -y --no-install-recommends certbot && rm -rf /var/lib/apt/lists/*
