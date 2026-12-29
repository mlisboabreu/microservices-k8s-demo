#!/usr/bin/env bash
# Unit tests of both services + the orders repository tests against a real PostgreSQL. Docker only.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
NAME=k8sdemo-test-pg
docker rm -f $NAME >/dev/null 2>&1 || true
docker network create k8sdemo-test >/dev/null 2>&1 || true
docker run -d --rm --name $NAME --network k8sdemo-test -e POSTGRES_USER=orders -e POSTGRES_PASSWORD=dev_only_password -e POSTGRES_DB=orders postgres:16-alpine >/dev/null
trap 'docker rm -f $NAME >/dev/null 2>&1 || true; docker network rm k8sdemo-test >/dev/null 2>&1 || true' EXIT

for svc in catalog orders; do
  echo "== $svc =="
  docker run --rm --network k8sdemo-test -e TEST_DATABASE_URL="postgresql://orders:dev_only_password@$NAME:5432/orders" \
    -v "$PWD/services/$svc:/w" -w /w python:3.12-slim \
    sh -c "pip install -q --no-cache-dir -r requirements-dev.txt 2>&1 | grep -v WARNING || true; python -m pytest -q -p no:cacheprovider"
done
echo "UNIT TESTS PASSED"
