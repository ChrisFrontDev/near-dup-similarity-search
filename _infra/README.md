# Infrastructure Configuration

This directory contains all infrastructure-as-code configurations for deploying the Near-Duplicate Similarity Search application.

## Directory Structure

```
_infra/
├── .gitignore                         # Protect production secrets
├── README.md                          # This file
├── kubernetes/                        # Raw Kubernetes manifests
│   ├── deploy.sh                      # kubectl deployment script
│   ├── kubernetes-deployment.yaml     # Main deployment manifest
│   ├── kubernetes-config-dev.yaml     # Development config
│   ├── kubernetes-config-staging.yaml # Staging config
│   └── kubernetes-config-prod.yaml    # Production config
└── helm/                              # 🆕 Helm chart (recommended)
    ├── deploy-helm.sh                 # Helm deployment script
    ├── README.md                      # Helm documentation
    └── similarity-search/             # Helm chart
        ├── Chart.yaml                 # Chart metadata
        ├── values.yaml                # Default values
        ├── values-dev.yaml            # Dev overrides
        ├── values-staging.yaml        # Staging overrides
        ├── values-prod.yaml           # Prod overrides
        └── templates/                 # Kubernetes templates
            ├── deployment.yaml
            ├── service.yaml
            ├── configmap.yaml
            ├── secret.yaml
            ├── ingress.yaml
            ├── hpa.yaml
            └── ...
```

## Quick Start

### Option 1: Deploy with Helm (Recommended) ⭐

```bash
cd _infra/helm/

# Deploy to development
./deploy-helm.sh dev install

# Deploy to staging
./deploy-helm.sh staging upgrade

# Deploy to production (requires confirmation)
./deploy-helm.sh prod upgrade
```

**Why Helm?**
- ✅ Templating and reusability
- ✅ Easy rollbacks
- ✅ Package management
- ✅ Built-in versioning

See [Helm Documentation](./helm/README.md) for details.

### Option 2: Deploy with kubectl

```bash
cd _infra/kubernetes/

# Deploy to development
./deploy.sh dev

# Deploy to staging
./deploy.sh staging

# Deploy to production (requires confirmation)
./deploy.sh prod
```

### Manual Deployment

```bash
cd _infra/kubernetes/

# Create namespace
kubectl create namespace similarity-search

# Apply environment configuration
kubectl apply -f kubernetes-config-dev.yaml

# Apply deployment
kubectl apply -f kubernetes-deployment.yaml
```

## Files Description

### `deploy.sh`
Helper script that automates the deployment process:
- Validates environment and kubectl connection
- Applies environment-specific configuration
- Deploys the application
- Monitors rollout status
- Shows health check commands

**Usage**: `./deploy.sh [dev|staging|prod]`

### `kubernetes-deployment.yaml`
Main Kubernetes deployment manifest containing:
- **ConfigMap**: Non-sensitive configuration (ES host, log level, etc.)
- **Secret**: Sensitive data template (passwords, API keys)
- **Deployment**: Application deployment with 3 replicas
- **Service**: ClusterIP service for internal communication
- **HorizontalPodAutoscaler**: Auto-scaling configuration
- **PodDisruptionBudget**: High availability configuration

### `kubernetes-config-*.yaml`
Environment-specific configurations:
- **dev**: Development environment (DEBUG logging, permissive CORS)
- **staging**: Staging environment (INFO logging, production-like)
- **prod**: Production environment (WARNING logging, strict settings)

Each contains:
- ConfigMap with environment-specific settings
- Secret with credentials (⚠️ production secrets should NOT be committed)

## Environment Variables

### ConfigMap (Non-sensitive)
- `ELASTICSEARCH_HOST` - Elasticsearch hostname
- `ELASTICSEARCH_PORT` - Elasticsearch port
- `ELASTICSEARCH_INDEX` - Index name
- `LOG_LEVEL` - Logging level (DEBUG/INFO/WARNING)
- `API_VERSION` - API version string
- `CORS_ORIGINS` - Allowed CORS origins

### Secret (Sensitive)
- `ELASTICSEARCH_PASSWORD` - Elasticsearch password
- `AWS_ACCESS_KEY_ID` - AWS access key
- `AWS_SECRET_ACCESS_KEY` - AWS secret key
- `S3_BUCKET_NAME` - S3 bucket name
- `API_KEY` - API authentication key

⚠️ **Production Warning**: Never commit production secrets to git!

## Health Checks

The deployment uses three health check endpoints:

| Endpoint | Type | Purpose |
|----------|------|---------|
| `/health` | Liveness | Check if process is alive |
| `/health/ready` | Readiness | Check if ready to serve traffic |
| `/health/status` | Monitoring | Detailed health metrics |

See [docs/HEALTH_CHECKS.md](../docs/HEALTH_CHECKS.md) for detailed documentation.

## Probe Configuration

```yaml
# Startup Probe - Wait up to 5 minutes for initialization
startupProbe:
  httpGet:
    path: /health/ready
    port: 8000
  periodSeconds: 5
  failureThreshold: 60

# Liveness Probe - Restart if dead after 30 seconds
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  periodSeconds: 10
  failureThreshold: 3

# Readiness Probe - Remove from service after 10 seconds
readinessProbe:
  httpGet:
    path: /health/ready
    port: 8000
  periodSeconds: 5
  failureThreshold: 2
```

## Testing Deployment

### Check Pod Status
```bash
kubectl get pods -n similarity-search
```

### View Logs
```bash
kubectl logs -n similarity-search -l app=similarity-search -f
```

### Test Health Endpoints
```bash
# Port forward to local machine
kubectl port-forward -n similarity-search svc/similarity-search-api 8000:80

# In another terminal
curl http://localhost:8000/health
curl http://localhost:8000/health/ready
curl http://localhost:8000/health/status | jq
```

### Monitor Rollout
```bash
kubectl rollout status deployment/similarity-search-api -n similarity-search
```

## Scaling

### Manual Scaling
```bash
kubectl scale deployment similarity-search-api -n similarity-search --replicas=5
```

### Auto-scaling
The HPA automatically scales based on:
- CPU utilization (target: 70%)
- Memory utilization (target: 80%)
- Min replicas: 3
- Max replicas: 10

```bash
# Check autoscaler status
kubectl get hpa -n similarity-search

# Edit autoscaler
kubectl edit hpa similarity-search-api-hpa -n similarity-search
```

## Production Secrets Management

### Option 1: Manual Secret Creation
```bash
kubectl create secret generic similarity-search-secrets \
  --namespace similarity-search \
  --from-literal=ELASTICSEARCH_PASSWORD='strong-password' \
  --from-literal=AWS_ACCESS_KEY_ID='AKIAIOSFODNN7EXAMPLE' \
  --from-literal=AWS_SECRET_ACCESS_KEY='wJalrXUtnFEMI/K7MDENG/bPxRfiCY'
```

### Option 2: External Secrets Operator
```yaml
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: similarity-search-secrets
spec:
  secretStoreRef:
    name: aws-secrets-manager
  target:
    name: similarity-search-secrets
```

### Option 3: Sealed Secrets
```bash
kubeseal --format=yaml < secret.yaml > sealed-secret.yaml
kubectl apply -f sealed-secret.yaml
```

## Troubleshooting

### Pod Not Starting
```bash
# Check pod status
kubectl describe pod -n similarity-search POD_NAME

# Check logs
kubectl logs -n similarity-search POD_NAME

# Check previous logs (if crashed)
kubectl logs -n similarity-search POD_NAME --previous
```

### Deployment Stuck
```bash
# Check rollout status
kubectl rollout status deployment/similarity-search-api -n similarity-search

# Check events
kubectl get events -n similarity-search --sort-by='.lastTimestamp'

# Rollback if needed
kubectl rollout undo deployment/similarity-search-api -n similarity-search
```

### Health Check Failures
```bash
# Check readiness
kubectl get pods -n similarity-search -o wide

# Port forward and test manually
kubectl port-forward -n similarity-search POD_NAME 8000:8000
curl -v http://localhost:8000/health/ready
```

## Documentation

For more detailed information, see:
- [Health Checks Documentation](../docs/HEALTH_CHECKS.md)
- [Kubernetes Deployment Guide](../docs/KUBERNETES.md)
- [Quick Reference](../docs/QUICK_REFERENCE.md)
- [Deployment Summary](../docs/KUBERNETES_DEPLOYMENT_SUMMARY.md)

## Clean Up

### Remove Deployment
```bash
cd _infra/kubernetes/
kubectl delete -f kubernetes-deployment.yaml
kubectl delete -f kubernetes-config-dev.yaml
```

### Remove Everything
```bash
kubectl delete namespace similarity-search
```

## CI/CD Integration

### GitHub Actions Example
```yaml
- name: Deploy to Kubernetes
  run: |
    cd _infra/kubernetes/
    ./deploy.sh ${{ github.ref_name }}
```

### GitLab CI Example
```yaml
deploy:
  script:
    - cd _infra/kubernetes/
    - ./deploy.sh ${CI_ENVIRONMENT_NAME}
```

## Best Practices

✅ Always test in dev/staging before production
✅ Use environment-specific configurations
✅ Never commit production secrets
✅ Monitor health checks and logs
✅ Set appropriate resource limits
✅ Use PodDisruptionBudgets for HA
✅ Configure auto-scaling for production
✅ Regular backup of Elasticsearch data

