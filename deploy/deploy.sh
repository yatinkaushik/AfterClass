#!/usr/bin/env bash
set -euo pipefail

# Deployment helper for AfterClass closed beta (single-host Docker Compose).
COMPOSE_FILE="deploy/docker-compose.prod.yml"
ACTION="${1:-deploy}"

case "${ACTION}" in
  deploy)
    if [ ! -f ".env" ]; then
      echo "Missing .env file. Copy .env.production.example and populate secrets first." >&2
      exit 1
    fi
    docker compose -f "${COMPOSE_FILE}" build
    docker compose -f "${COMPOSE_FILE}" up -d backend
    docker compose -f "${COMPOSE_FILE}" exec -T backend alembic upgrade head
    docker compose -f "${COMPOSE_FILE}" up -d
    curl -fsS http://127.0.0.1/health || curl -fsS -k https://127.0.0.1/health
    curl -fsS http://127.0.0.1/ready || curl -fsS -k https://127.0.0.1/ready
    ;;
  stop)
    docker compose -f "${COMPOSE_FILE}" down
    ;;
  maintenance-on)
    echo "Set MAINTENANCE_MODE=true in .env and run: docker compose -f ${COMPOSE_FILE} up -d backend"
    ;;
  registration-off)
    echo "Set REGISTRATION_ENABLED=false in .env and run: docker compose -f ${COMPOSE_FILE} up -d backend"
    ;;
  *)
    echo "Usage: $0 {deploy|stop|maintenance-on|registration-off}" >&2
    exit 1
    ;;
esac
