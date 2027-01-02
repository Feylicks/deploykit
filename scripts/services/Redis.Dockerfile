FROM redis:7-alpine@sha256:7f7d30b7fdd09467bac58198a1f166dd69789d348d4fe859cccb20e0cf287fbe
RUN apk upgrade --no-cache && apk add --no-cache "libcrypto3>=3.5.10-r0" "libssl3>=3.5.10-r0" "busybox>=1.37.0-r24" "zlib>=1.4-r0"
USER redis
