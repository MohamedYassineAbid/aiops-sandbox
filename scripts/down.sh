#!/usr/bin/env bash
# Deletes ONLY the disposable kind cluster. VMs are untouched.
source "$(dirname "$0")/lib.sh"
kind delete cluster --name "$KIND_CLUSTER"
