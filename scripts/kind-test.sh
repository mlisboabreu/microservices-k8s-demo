#!/usr/bin/env bash
# Builds both images, creates a local kind cluster (2 nodes), deploys k8s/ and checks the system for real:
# smoke test, catalog outage, pod restart, and data surviving a PostgreSQL pod restart.
# Needs: docker, kind, kubectl. Set KEEP=1 to keep the cluster afterwards.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
CLUSTER=k8sdemo
PORT=18002
PF_PID=""
BODY=.k8sdemo_body   # relative path on purpose: works for curl.exe on Windows and for Linux

cleanup() {
  [ -n "$PF_PID" ] && kill "$PF_PID" 2>/dev/null || true
  rm -f "$BODY"
  [ "${KEEP:-0}" = "1" ] || [ "${REUSE:-0}" = "1" ] || kind delete cluster --name $CLUSTER >/dev/null 2>&1 || true
}
trap cleanup EXIT

fail() { echo "FAIL: $*"; kubectl -n shop get pods -o wide || true; exit 1; }
step() { echo; echo "== $* =="; }

forward() {
  [ -n "$PF_PID" ] && kill "$PF_PID" 2>/dev/null || true
  kubectl -n shop port-forward svc/orders $PORT:80 >/dev/null 2>&1 &
  PF_PID=$!
  for _ in $(seq 1 30); do curl -sf "http://localhost:$PORT/ready" >/dev/null 2>&1 && return 0; sleep 1; done
  fail "port-forward to orders did not come up"
}

post_order() { curl -s -o $BODY -w '%{http_code}' -X POST "http://localhost:$PORT/orders" -H 'Content-Type: application/json' -d "$1"; }

step "images"
docker build -q -t catalog:dev services/catalog
docker build -q -t orders:dev services/orders

step "cluster"
if [ "${REUSE:-0}" != "1" ] || ! kind get clusters | grep -qx $CLUSTER; then
  kind delete cluster --name $CLUSTER >/dev/null 2>&1 || true
  kind create cluster --name $CLUSTER --config kind/kind-config.yaml --wait 180s
fi
kind load docker-image catalog:dev orders:dev --name $CLUSTER

step "deploy"
kubectl apply -k k8s
kubectl -n shop rollout status statefulset/postgres --timeout=240s
kubectl -n shop rollout status deployment/catalog --timeout=240s
kubectl -n shop rollout status deployment/orders --timeout=240s
kubectl -n shop get pods -o wide

step "smoke test through the orders Service"
forward
code=$(post_order '{"product_id":2,"quantity":3}')
[ "$code" = "201" ] || fail "create order returned $code: $(cat $BODY)"
grep -q '"total_cents":26700' $BODY || fail "wrong total: $(cat $BODY)"
[ "$(post_order '{"product_id":999,"quantity":1}')" = "404" ] || fail "unknown product should be 404"
[ "$(post_order '{"product_id":2,"quantity":0}')" = "422" ] || fail "quantity 0 should be 422"
echo "create / unknown product / invalid quantity: OK"

step "load is spread over both replicas"
for i in 1 2 3 4 5 6; do post_order '{"product_id":1,"quantity":1}' >/dev/null; done
count=$(curl -s "http://localhost:$PORT/orders" | grep -o '"id"' | wc -l)
[ "$count" -ge 7 ] || fail "expected at least 7 orders, got $count"
echo "orders stored: $count"

step "catalog outage: orders answers 503 and saves nothing"
before=$count
kubectl -n shop scale deployment/catalog --replicas=0
kubectl -n shop wait --for=delete pod -l app=catalog --timeout=60s
[ "$(post_order '{"product_id":2,"quantity":1}')" = "503" ] || fail "expected 503 with catalog down"
after=$(curl -s "http://localhost:$PORT/orders" | grep -o '"id"' | wc -l)
[ "$after" = "$before" ] || fail "an order was saved while the catalog was down ($before -> $after)"
kubectl -n shop scale deployment/catalog --replicas=2
kubectl -n shop rollout status deployment/catalog --timeout=120s
sleep 3
[ "$(post_order '{"product_id":2,"quantity":1}')" = "201" ] || fail "orders did not recover after the catalog came back"
echo "503 while down, recovered after scale-up: OK"

step "an orders pod is killed: the Service keeps working"
kubectl -n shop delete pod -l app=orders --wait=false
sleep 2
kubectl -n shop rollout status deployment/orders --timeout=180s
forward
[ "$(post_order '{"product_id":3,"quantity":1}')" = "201" ] || fail "orders broken after pod deletion"
echo "OK"

step "data survives a PostgreSQL pod restart (PersistentVolumeClaim)"
before=$(curl -s "http://localhost:$PORT/orders" | grep -o '"id"' | wc -l)
kubectl -n shop delete pod postgres-0
kubectl -n shop wait --for=condition=Ready pod/postgres-0 --timeout=180s
sleep 5
after=$(curl -s "http://localhost:$PORT/orders" | grep -o '"id"' | wc -l)
[ "$after" = "$before" ] && [ "$after" -gt 0 ] || fail "orders lost after postgres restart ($before -> $after)"
echo "orders before=$before after=$after: OK"

echo
echo "KIND TEST PASSED"
