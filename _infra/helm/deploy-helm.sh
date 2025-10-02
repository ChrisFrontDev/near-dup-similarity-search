#!/bin/bash
# Helm Deployment Script for Similarity Search
# Usage: ./deploy-helm.sh [dev|staging|prod] [install|upgrade]

set -e

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

# Variables
ENVIRONMENT=${1:-dev}
ACTION=${2:-upgrade}
CHART_NAME="similarity-search"
RELEASE_NAME="similarity-search"
NAMESPACE="similarity-search"
CHART_PATH="./similarity-search"

# Validate environment
if [[ ! "$ENVIRONMENT" =~ ^(dev|staging|prod)$ ]]; then
    echo -e "${RED}Error: Invalid environment '$ENVIRONMENT'${NC}"
    echo "Usage: $0 [dev|staging|prod] [install|upgrade]"
    exit 1
fi

# Validate action
if [[ ! "$ACTION" =~ ^(install|upgrade)$ ]]; then
    echo -e "${RED}Error: Invalid action '$ACTION'${NC}"
    echo "Usage: $0 [dev|staging|prod] [install|upgrade]"
    exit 1
fi

echo -e "${GREEN}Deploying Similarity Search with Helm...${NC}"
echo -e "${YELLOW}Environment: ${ENVIRONMENT}${NC}"
echo -e "${YELLOW}Action: ${ACTION}${NC}"
echo -e "${YELLOW}Release: ${RELEASE_NAME}${NC}"
echo -e "${YELLOW}Namespace: ${NAMESPACE}${NC}"

# Check if Helm is installed
if ! command -v helm &> /dev/null; then
    echo -e "${RED}Error: Helm is not installed${NC}"
    echo "Install Helm: https://helm.sh/docs/intro/install/"
    exit 1
fi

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

# Production confirmation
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

# Lint the chart
echo -e "${YELLOW}Linting Helm chart...${NC}"
helm lint $CHART_PATH --values $CHART_PATH/values-${ENVIRONMENT}.yaml

# Dry run
echo -e "${YELLOW}Running dry-run...${NC}"
helm $ACTION $RELEASE_NAME $CHART_PATH \
  --namespace $NAMESPACE \
  --values $CHART_PATH/values-${ENVIRONMENT}.yaml \
  --dry-run \
  --debug

# Ask for confirmation
if [ "$ENVIRONMENT" != "dev" ]; then
    read -p "Proceed with deployment? (y/n): " proceed
    if [ "$proceed" != "y" ]; then
        echo "Deployment cancelled."
        exit 0
    fi
fi

# Deploy
echo -e "${YELLOW}Deploying with Helm...${NC}"
if [ "$ACTION" = "install" ]; then
    helm install $RELEASE_NAME $CHART_PATH \
      --namespace $NAMESPACE \
      --create-namespace \
      --values $CHART_PATH/values-${ENVIRONMENT}.yaml \
      --wait \
      --timeout 10m
else
    helm upgrade $RELEASE_NAME $CHART_PATH \
      --namespace $NAMESPACE \
      --values $CHART_PATH/values-${ENVIRONMENT}.yaml \
      --wait \
      --timeout 10m \
      --install
fi

# Check deployment status
echo -e "${YELLOW}Checking deployment status...${NC}"
kubectl rollout status deployment/$RELEASE_NAME --namespace $NAMESPACE --timeout=5m

# Get pods
echo -e "${YELLOW}Pods:${NC}"
kubectl get pods --namespace $NAMESPACE -l "app.kubernetes.io/name=${CHART_NAME}"

# Get service
echo -e "${YELLOW}Service:${NC}"
kubectl get svc --namespace $NAMESPACE $RELEASE_NAME

# Show release info
echo ""
echo -e "${GREEN}Deployment complete!${NC}"
echo -e "${YELLOW}Release information:${NC}"
helm list --namespace $NAMESPACE

# Show values used
echo ""
echo -e "${YELLOW}Values used:${NC}"
helm get values $RELEASE_NAME --namespace $NAMESPACE

# Show useful commands
echo ""
echo -e "${GREEN}Useful commands:${NC}"
echo "# Port forward:"
echo "kubectl port-forward -n $NAMESPACE svc/$RELEASE_NAME 8000:80"
echo ""
echo "# View logs:"
echo "kubectl logs -n $NAMESPACE -l app.kubernetes.io/name=${CHART_NAME} -f"
echo ""
echo "# Health checks:"
echo "curl http://localhost:8000/health"
echo "curl http://localhost:8000/health/ready"
echo "curl http://localhost:8000/health/status | jq"
echo ""
echo "# Upgrade release:"
echo "./deploy-helm.sh $ENVIRONMENT upgrade"
echo ""
echo "# Rollback release:"
echo "helm rollback $RELEASE_NAME --namespace $NAMESPACE"
echo ""
echo "# Uninstall release:"
echo "helm uninstall $RELEASE_NAME --namespace $NAMESPACE"

