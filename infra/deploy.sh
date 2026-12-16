#!/bin/sh
set -e

kubectl create configmap kairos-db-init \
  --from-file=api/db/schema.sql --from-file=api/db/seed.sql --from-file=infra/grants.sql \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl get secret kairos-jwt >/dev/null 2>&1 || \
  kubectl create secret generic kairos-jwt --from-literal=secret="$(openssl rand -hex 32)"
kubectl get secret kairos-encryption >/dev/null 2>&1 || \
  kubectl create secret generic kairos-encryption --from-literal=key="$(openssl rand -base64 32 | tr '+/' '-_')"
kubectl -n cnpg-system patch deployment cnpg-controller-manager --patch-file infra/cnpg/operator-patch.yaml
kubectl -n kube-system scale deployment coredns --replicas=3
kubectl apply -f infra/
