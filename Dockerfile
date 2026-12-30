# One image, used twice: for the web page (no access to Docker) and for the helper (starts your apps)
FROM docker:29-cli AS docker
FROM python:3.13-alpine
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
WORKDIR /app
# Lists the shared folders of a NAS (oneclickarr/nas.py). They come along, so building needs no other website
COPY vendor /tmp/vendor
RUN pip install --no-cache-dir --no-index --no-deps --root-user-action ignore /tmp/vendor/*.whl && rm -r /tmp/vendor
COPY oneclickarr oneclickarr
COPY catalog catalog
COPY static static
COPY docker-compose.yml remove.sh LICENSE ./
COPY licenses licenses
RUN python3 -m oneclickarr.serve && python3 -m compileall -q oneclickarr && find . -type f -exec chmod 644 {} + && find . -type d -exec chmod 755 {} +
LABEL org.opencontainers.image.source="https://github.com/ii-apache/oneclickarr" org.opencontainers.image.licenses="AGPL-3.0-only" org.opencontainers.image.title="OneClickarr" org.opencontainers.image.description="Set up your own media server by clicking"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
CMD ["python3", "-m", "oneclickarr.page"]
