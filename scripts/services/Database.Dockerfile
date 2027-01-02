FROM postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325 AS pg
RUN apk add --no-cache --upgrade su-exec openssl "busybox>=1.38.0-r12" "busybox-binsh>=1.38.0-r12" "ssl_client>=1.38.0-r12" && rm /usr/local/bin/gosu && sed -i 's/exec gosu postgres /exec su-exec postgres /' /usr/local/bin/docker-entrypoint.sh && su-exec postgres true

FROM mariadb:10.11@sha256:c337adf7a93246ddfda55015e45c8c7a0c7cb04674e4fcde7f8c471dd4f1cf71 AS maria
RUN rm /usr/local/bin/gosu && sed -i 's/exec gosu mysql /exec setpriv --reuid=mysql --regid=mysql --init-groups /' /usr/local/bin/docker-entrypoint.sh && setpriv --reuid=mysql --regid=mysql --init-groups true

FROM mysql:8.4@sha256:40cbe63f35f4ebcf8261d4bf3eceabce8a7d0043fef38b36315206a0c91a60ea AS mysql
RUN rpm -e mysql-shell && microdnf update -y sqlite-libs shadow-utils && microdnf clean all && rm /usr/local/bin/gosu && mkdir /trust && chown mysql:mysql /trust
USER mysql
