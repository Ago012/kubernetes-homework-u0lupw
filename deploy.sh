#!/usr/bin/env bash
set -euo pipefail

RELEASE_NAME="webapp"
NAMESPACE="u0lupw"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHART_DIR="${SCRIPT_DIR}/helm/u0lupwhw"

# Include common user-local bin path (e.g. ~/.local/bin)
export PATH="${HOME}/.local/bin:${PATH}"

if ! command -v helm >/dev/null 2>&1; then
    echo "Error: helm is not installed or not in PATH." >&2
    exit 1
fi

echo "Using Helm: $(helm version --short)"
echo "Deploying release '${RELEASE_NAME}' from '${CHART_DIR}' into namespace '${NAMESPACE}'..."

helm upgrade --install "${RELEASE_NAME}" "${CHART_DIR}" \
    --namespace "${NAMESPACE}" \
    --create-namespace \
    "$@"

echo ""
echo "=== Helm Release Status ==="
helm status "${RELEASE_NAME}" --namespace "${NAMESPACE}"

if command -v kubectl >/dev/null 2>&1; then
    echo ""
    echo "=== Pods in namespace ${NAMESPACE} ==="
    kubectl get pods -n "${NAMESPACE}"
fi
