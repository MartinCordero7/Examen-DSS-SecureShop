#!/bin/sh
set -eu
if [ "${SECURESHOP_DEMO:-1}" = 0 ]; then
    exit 0
fi
exec /bin/sh /opt/secureshop/application.sh python -m app.db.demo
