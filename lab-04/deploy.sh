#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
profile="${MINIKUBE_PROFILE:-zpo-k8s}"
namespace=zpo-observe
minikube start -p "$profile" --driver=docker --cpus=2 --memory=4096
kubectl --context "$profile" create namespace "$namespace" --dry-run=client -o yaml |
  kubectl --context "$profile" apply -f -
k() { kubectl --context "$profile" -n "$namespace" "$@"; }
docker build -t fastapi-logging:lab04 .
minikube -p "$profile" image load fastapi-logging:lab04
if ! k get secret lab-grafana-auth >/dev/null 2>&1; then
  openssl rand -hex 24 | tr -d '\n' |
    k create secret generic lab-grafana-auth --from-file=password=/dev/stdin >/dev/null
fi
cm() {
  k create configmap "$1" --from-file="config/$2" --dry-run=client -o yaml | k apply -f -
}
cm lab-loki loki.yaml
cm lab-loki-rules fastapi-alerts.yaml
cm lab-prometheus prometheus.yaml
cm lab-alertmanager alertmanager.yaml
cm lab-grafana-datasources grafana-datasources.yaml
cm lab-grafana-provider grafana-provider.yaml
cm lab-grafana-dashboards dashboard.json
k apply -f k8s/stack.yaml
helm repo add grafana https://grafana.github.io/helm-charts --force-update
helm upgrade --install lab04-alloy grafana/alloy --version 1.16.0 --kube-context "$profile" -n "$namespace" \
  -f config/alloy-values.yaml --wait --timeout 5m
for service in fastapi-app loki prometheus grafana alertmanager mailpit; do
  k rollout status "deployment/$service" --timeout=240s
done
