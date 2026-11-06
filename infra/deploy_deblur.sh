#!/usr/bin/env bash
set -euo pipefail

INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$INFRA_DIR/.." && pwd)"
REGION="$(terraform -chdir="$INFRA_DIR" output -raw aws_region 2>/dev/null || true)"
REGION="${REGION:-$(terraform -chdir="$INFRA_DIR" console <<< 'var.aws_region' | tr -d '"')}"

if [[ -z "$REGION" ]]; then
  echo "Unable to determine AWS region" >&2
  exit 1
fi

terraform -chdir="$INFRA_DIR" apply -target=aws_ecr_repository.deblur -auto-approve
REPOSITORY="$(terraform -chdir="$INFRA_DIR" output -raw deblur_repository_url)"
IMAGE_TAG="${DEBLUR_IMAGE_TAG:-$(date -u +%Y%m%d%H%M%S)}"

aws ecr get-login-password --region "$REGION" \
  | docker login --username AWS --password-stdin "${REPOSITORY%%/*}"
docker build --platform linux/amd64 --provenance=false --sbom=false \
  -t "$REPOSITORY:$IMAGE_TAG" "$ROOT_DIR/lambda/deblur"
docker push "$REPOSITORY:$IMAGE_TAG"

terraform -chdir="$INFRA_DIR" apply -var="deblur_image_tag=$IMAGE_TAG" -auto-approve
terraform -chdir="$INFRA_DIR" output deblur_function_name
