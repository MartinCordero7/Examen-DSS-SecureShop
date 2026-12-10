#!/bin/sh
set -eu

export DB_PASSWORD="$(cat /run/secureshop/db/DB_PASSWORD)"
if [ -r /run/secureshop/jwt/JWT_SECRET ]; then
    export JWT_SECRET="$(cat /run/secureshop/jwt/JWT_SECRET)"
fi
if [ -r /run/secureshop/identity-product/IDENTITY_PRODUCT_TOKEN ]; then
    export IDENTITY_PRODUCT_TOKEN="$(cat /run/secureshop/identity-product/IDENTITY_PRODUCT_TOKEN)"
fi
if [ -r /run/secureshop/identity-order/IDENTITY_ORDER_TOKEN ]; then
    export IDENTITY_ORDER_TOKEN="$(cat /run/secureshop/identity-order/IDENTITY_ORDER_TOKEN)"
fi
if [ -r /run/secureshop/stock/ORDER_READ_TOKEN ]; then
    export ORDER_READ_TOKEN="$(cat /run/secureshop/stock/ORDER_READ_TOKEN)"
    export ORDER_RESERVE_TOKEN="$(cat /run/secureshop/stock/ORDER_RESERVE_TOKEN)"
    export ORDER_CONFIRM_TOKEN="$(cat /run/secureshop/stock/ORDER_CONFIRM_TOKEN)"
    export ORDER_RELEASE_TOKEN="$(cat /run/secureshop/stock/ORDER_RELEASE_TOKEN)"
fi
if [ -r /run/secureshop/demo/mode ]; then
    if [ "$(cat /run/secureshop/demo/mode)" = 0 ]; then
        exit 0
    fi
    export DEMO_ADMIN_PASSWORD="$(cat /run/secureshop/demo/DEMO_ADMIN_PASSWORD)"
    export DEMO_OPERATOR_PASSWORD="$(cat /run/secureshop/demo/DEMO_OPERATOR_PASSWORD)"
fi
exec "$@"
