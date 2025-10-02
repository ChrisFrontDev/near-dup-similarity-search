#!/bin/bash
# Kubernetes Deployment Script for Similarity Search
# Usage: ./deploy.sh [dev|staging|prod]

set -e

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Default environment
ENVIRONMENT=${1:-dev}

# Validate environment
if [[ ! "$ENVIRONMENT" =~ ^(dev|staging|prod)$ ]]; then
    echo -e "${RED}Error: Invalid environment '$ENVIRONMENT'${NC}"
    echo "Usage: $0 [dev|staging|prod]"
    exit 1
fi

echo -e "${GREEN}Deploying to ${ENVIRONMENT} environment...${NC}"

# Set namespace
NAMESPACE="similarity-search"

# Check if kubectl is installed
if ! command -v kubectl &> /dev/null; then
    echo -e "${RED}Error: kubectl is not installed${NC}"
    exit 1
fi

# Check if connected to cluster
if ! kubectl cluster-info &> /dev/null; then
    echo -e "${RED}Error: Not connected to a Kubernetes cluster${NC}"
    exit 1
fi

echo -e "${YELLOW}Current context:${NC}"
kubectl config current-context

# Confirm deployment
if [ "$ENVIRONMENT" = "prod" ]; then
    echo -e "${RED}WARNING: You are about to deploy to PRODUCTION!${NC}"
    read -p "Are you sure? (type 'yes' to continue): " confirm
    if [ "$confirm" != "yes" ]; then
        echo "Deployment cancelled."
        exit 0
    fi
fi

# Create namespace if it doesn't exist
echo -e "${YELLOW}Creating namespace if needed...${NC}"
kubectl create namespace $NAMESPACE --dry-run=client -o yaml | kubectl apply -f -

# Apply environment-specific configuration
echo -e "${YELLOW}Applying ${ENVIRONMENT} configuration...${NC}"
kubectl apply -f kubernetes-config-${ENVIRONMENT}.yaml

# Apply deployment
echo -e "${YELLOW}Applying deployment manifest...${NC}"
kubectl apply -f kubernetes-deployment.yaml

# Wait for rollout
echo -e "${YELLOW}Waiting for deployment rollout...${NC}"
kubectl rollout status deployment/similarity-search-api -n $NAMESPACE --timeout=5m

# Check health
echo -e "${YELLOW}Checking pod health...${NC}"
kubectl get pods -n $NAMESPACE -l app=similarity-search

# Get service endpoint
echo -e "${GREEN}Deployment complete!${NC}"
echo -e "${YELLOW}Service information:${NC}"
kubectl get svc similarity-search-api -n $NAMESPACE

# Show health check commands
echo ""
echo -e "${GREEN}Health check commands:${NC}"
echo "kubectl port-forward -n $NAMESPACE svc/similarity-search-api 8000:80"
echo "curl http://localhost:8000/health"
echo "curl http://localhost:8000/health/ready"
echo "curl http://localhost:8000/health/status | jq"

# Show logs command
echo ""
echo -e "${GREEN}View logs:${NC}"
echo "kubectl logs -n $NAMESPACE -l app=similarity-search --tail=100 -f"

