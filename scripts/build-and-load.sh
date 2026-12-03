#!/usr/bin/env bash
# Builds all images as aiops-<name>:dev, loads them into kind, and restarts the deployments whose
# image changed (with a fixed tag, Kubernetes cannot notice a new image on its own).
source "$(dirname "$0")/lib.sh"
need docker; need kind; need kubectl
cd "$ROOT"
build() { # name namespace context [dockerfile]
  local img="aiops-$1:dev" old new
  old=$(docker image inspect -f '{{.Id}}' "$img" 2>/dev/null || true)
  docker build --provenance=false -t "$img" ${4:+-f "$4"} "$3"
  new=$(docker image inspect -f '{{.Id}}' "$img")
  kind load docker-image "$img" --name "$KIND_CLUSTER"
  if [ "$old" != "$new" ] && kubectl -n "$2" get deploy "$1" >/dev/null 2>&1; then
    kubectl -n "$2" rollout restart deploy "$1"
  fi
}
build checkout         aiops-demo     app/checkout
build inventory        aiops-demo     app/inventory
build incident-service aiops-platform .           incident-service/Dockerfile
build assistant        aiops-platform assistant
echo "Built and loaded aiops-*:dev images"
