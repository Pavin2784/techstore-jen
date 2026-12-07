kubectl -euo pipefail

SECRET_NAME="techstore-secrets"
NAMESPACE="techstore"
FORCE="${1:-}"

command -v kubectl >/dev/null || {
    echo "kubectl not found"
    exit 1
}

if kubectl get secret "$SECRET_NAME" -n "$NAMESPACE" >/dev/null 2>&1 && [ "$FORCE" != "--force" ]; then
    echo "Secret already exists. Nothing changed."
    exit 0
fi

ADMIN_USER="${ADMIN_USERNAME:-admin}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@example.com}"
ADMIN_PASS="${ADMIN_PASSWORD:-}"

if [ -z "$ADMIN_PASS" ]; then
    read -r -s -p "Enter admin password (minimum 8 characters): " ADMIN_PASS
    echo
fi

[ "${#ADMIN_PASS}" -ge 8 ] || {
    echo "Password must be at least 8 characters."
    exit 1
}

rand() {
    openssl rand -hex "$1"
}

ENV_FILE="$(mktemp)"
trap 'rm -f "$ENV_FILE"' EXIT
chmod 600 "$ENV_FILE"

cat > "$ENV_FILE" <<EOT
MYSQL_ROOT_PASSWORD=$(rand 16)
MYSQL_DATABASE=techstore_db
MYSQL_USER=techstore_user
MYSQL_PASSWORD=$(rand 16)
DJANGO_SECRET_KEY=$(rand 32)
DJANGO_SUPERUSER_USERNAME=$ADMIN_USER
DJANGO_SUPERUSER_EMAIL=$ADMIN_EMAIL
DJANGO_SUPERUSER_PASSWORD=$ADMIN_PASS
EOT

kubectl create secret generic "$SECRET_NAME" \
    -n "$NAMESPACE" \
    --from-env-file="$ENV_FILE" \
    --dry-run=client -o yaml | kubectl apply -f -

echo "Secret '$SECRET_NAME' created successfully in namespace '$NAMESPACE'."