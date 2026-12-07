#!/usr/bin/env bash
# Deploy TechStore to Kubernetes by hand (without Jenkins). Useful to verify the cluster
# BEFORE you run the full CI/CD pipeline.
#
#   ./scripts/deploy-manual.sh <dockerhub-username> <tag>      e.g.  ./scripts/deploy-manual.sh alice v1
#
# Prerequisite: the image <dockerhub-username>/techstore:<tag> exists on Docker Hub (public repo).
set -euo pipefail
USER_NAME="${1:?usage: deploy-manual.sh <dockerhub-username> <tag>}"
TAG="${2:?usage: deploy-manual.sh <dockerhub-username> <tag>}"
IMAGE="$USER_NAME/techstore:$TAG"

kubectl get secret techstore-secrets >/dev/null 2>&1 || { echo "Secret missing. Run ./scripts/create-secrets.sh first."; exit 1; }

# Apply a temporary copy with the real image name (the file in Git is not modified)
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
cp k8s/*.yaml "$TMP/"
sed -i "s|DOCKERHUB_USERNAME/techstore:v1|$IMAGE|g" "$TMP/django-deployment.yaml"

kubectl apply -f "$TMP/"
kubectl rollout status deployment/techstore-mysql --timeout=300s
kubectl rollout status deployment/techstore-django --timeout=300s
kubectl get pods,svc
echo "Open: http://<EC2-public-IP>:30080"
