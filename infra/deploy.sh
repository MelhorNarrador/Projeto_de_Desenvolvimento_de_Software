#!/bin/sh
set -e
kubectl create configmap kairos-db-init \
  --from-file=api/db/schema.sql --from-file=api/db/seed.sql --from-file=infra/grants.sql \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl get secret kairos-jwt >/dev/null 2>&1 || \
  kubectl create secret generic kairos-jwt --from-literal=secret="$(openssl rand -hex 32)"
kubectl get secret kairos-encryption >/dev/null 2>&1 || \
  kubectl create secret generic kairos-encryption --from-literal=key="$(openssl rand -base64 32 | tr '+/' '-_')"
kubectl -n cnpg-system scale deployment cnpg-controller-manager --replicas=3
kubectl -n cnpg-system patch deployment cnpg-controller-manager --type=json -p '[
  {"op": "replace", "path": "/spec/template/spec/containers/0/args", "value": ["controller", "--leader-elect",
    "--leader-lease-duration=5", "--leader-renew-deadline=4", "--max-concurrent-reconciles=10",
    "--config-map-name=cnpg-controller-manager-config", "--secret-name=cnpg-controller-manager-config", "--webhook-port=9443"]},
  {"op": "add", "path": "/spec/template/spec/affinity", "value": {"podAntiAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": [
    {"weight": 100, "podAffinityTerm": {"topologyKey": "kubernetes.io/hostname",
      "labelSelector": {"matchLabels": {"app.kubernetes.io/name": "cloudnative-pg"}}}}]}}}
]'
kubectl -n kube-system scale deployment coredns --replicas=3
kubectl apply -f infra/
