#!/bin/bash
# Validate the sample workflow in a disposable, offline container.
set -euo pipefail
cd "$(dirname "$0")"
docker compose run --rm -T --user "$(id -u):$(id -g)" scheduler dagu validate dags/example.yaml
echo "Example workflow validated. No schedule started."
