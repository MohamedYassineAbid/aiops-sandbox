#!/usr/bin/env bash
# Builds all images tagged with the current git SHA and loads them into kind.
source "$(dirname "$0")/lib.sh"
need docker; need kind
cd "$ROOT"
SHA=$(git rev-parse HEAD 2>/dev/null || echo "0000000000000000000000000000000000000000")
SHA7=${SHA:0:7}
build() { # name context [dockerfile]
  docker build -t "aiops-$1:$SHA7" -t "aiops-$1:dev" --build-arg APP_VERSION="$SHA7" --build-arg GIT_COMMIT="$SHA" \
    ${3:+-f "$3"} "$2"
  kind load docker-image "aiops-$1:$SHA7" "aiops-$1:dev" --name "$KIND_CLUSTER"
}
build checkout app/checkout
build inventory app/inventory
build incident-service . incident-service/Dockerfile
build assistant assistant
# Point the app kustomization at this SHA (this is the "deployed revision").
sed -i -E "/name: aiops-(checkout|inventory)/{n;s/newTag: .*/newTag: $SHA7/}" deploy/kubernetes/kustomization.yaml
echo "Built and loaded images for $SHA7"
