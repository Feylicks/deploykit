FROM python:3.12-alpine@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc AS runtime
RUN apk upgrade --no-cache && python -m pip uninstall -y setuptools wheel pip && rm -rf /usr/local/lib/python*/ensurepip
