#!/bin/bash
set -Eeuo pipefail

install -d -m 0700 -o postgres -g postgres /var/run/postgresql/secureshop-tls
install -m 0600 -o postgres -g postgres /run/secureshop/tls/server.key /var/run/postgresql/secureshop-tls/server.key
install -m 0644 -o postgres -g postgres /run/secureshop/tls/server.crt /var/run/postgresql/secureshop-tls/server.crt
export POSTGRES_PASSWORD_FILE=/run/secureshop/admin/POSTGRES_PASSWORD
export MIGRATION_PASSWORD="$(cat /run/secureshop/migration/DB_PASSWORD)"
export RUNTIME_PASSWORD="$(cat /run/secureshop/app/DB_PASSWORD)"
exec /usr/local/bin/docker-entrypoint.sh "$@" \
    -c ssl=on -c ssl_min_protocol_version=TLSv1.2 \
    -c ssl_cert_file=/var/run/postgresql/secureshop-tls/server.crt \
    -c ssl_key_file=/var/run/postgresql/secureshop-tls/server.key \
    -c hba_file=/opt/secureshop/pg_hba.conf
