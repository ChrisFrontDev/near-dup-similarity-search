# Kubernetes Deployment Guide

This guide explains how to deploy the Near-Duplicate Similarity Search application to Kubernetes with proper health checks and environment management.

## Files Overview

```
_infra/
└── kubernetes/
    ├── kubernetes-deployment.yaml       # Main deployment manifest
    ├── kubernetes-config-dev.yaml       # Development environment config
    ├── kubernetes-config-staging.yaml   # Staging environment config
    ├── kubernetes-config-prod.yaml      # Production environment config
    ├── deploy.sh                        # Deployment helper script
    └── README.md                        # Infrastructure documentation

docs/
├── HEALTH_CHECKS.md                 # Health check documentation
├── KUBERNETES.md                    # This file
├── KUBERNETES_DEPLOYMENT_SUMMARY.md # Deployment summary
└── QUICK_REFERENCE.md               # Quick reference
```

## Prerequisites

- Kubernetes cluster (1.19+)
- `kubectl` installed and configured
- Docker image built and pushed to registry
- Elasticsearch cluster accessible from the cluster

## Quick Start

### 1. Build and Push Docker Image

```bash
# Build the image
docker build -t your-registry/similarity-search:latest .

# Push to registry
docker push your-registry/similarity-search:latest
```

### 2. Update Configuration

Edit the appropriate config file for your environment:

**Development**:
```bash
vim _infra/kubernetes/kubernetes-config-dev.yaml
```

**Staging**:
```bash
vim _infra/kubernetes/kubernetes-config-staging.yaml
```

**Production**:
```bash
vim _infra/kubernetes/kubernetes-config-prod.yaml
```

Update:
- Elasticsearch host/port
- S3 credentials
- Any other environment-specific settings

### 3. Deploy

Using the helper script:
```bash
cd _infra/kubernetes/

# Deploy to development
./deploy.sh dev

# Deploy to staging
./deploy.sh staging

# Deploy to production
./deploy.sh prod
```

Or manually:
```bash
cd _infra/kubernetes/

# Create namespace
kubectl create namespace similarity-search

# Apply configuration
kubectl apply -f kubernetes-config-dev.yaml

# Apply deployment
kubectl apply -f kubernetes-deployment.yaml
```

## Environment Variables

### Configuration via ConfigMap

Non-sensitive configuration stored in ConfigMap:

| Variable | Description | Default |
|----------|-------------|---------|
| `ELASTICSEARCH_HOST` | ES host address | `elasticsearch-service` |
| `ELASTICSEARCH_PORT` | ES port | `9200` |
| `ELASTICSEARCH_INDEX` | Index name | `image_embeddings` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `API_VERSION` | API version | `1.0.0` |
| `CORS_ORIGINS` | Allowed CORS origins | `["*"]` |

### Secrets via Secret

Sensitive data stored in Kubernetes Secrets:

| Variable | Description |
|----------|-------------|
| `ELASTICSEARCH_USER` | ES username |
| `ELASTICSEARCH_PASSWORD` | ES password |
| `AWS_ACCESS_KEY_ID` | AWS access key |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key |
| `S3_BUCKET_NAME` | S3 bucket name |
| `API_KEY` | API authentication key |

### Managing Secrets

**Development**: Secrets can be stored in git (use kubernetes-config-dev.yaml)

**Production**: DO NOT store in git! Use one of these methods:

#### Method 1: kubectl create secret
```bash
kubectl create secret generic similarity-search-secrets \
  --namespace similarity-search \
  --from-literal=ELASTICSEARCH_USER='elastic' \
  --from-literal=ELASTICSEARCH_PASSWORD='strong-password' \
  --from-literal=AWS_ACCESS_KEY_ID='AKIAIOSFODNN7EXAMPLE' \
  --from-literal=AWS_SECRET_ACCESS_KEY='wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY' \
  --from-literal=S3_BUCKET_NAME='my-prod-bucket'
```

#### Method 2: Sealed Secrets
```bash
# Install Sealed Secrets controller
kubectl apply -f https://github.com/bitnami-labs/sealed-secrets/releases/download/v0.24.0/controller.yaml

# Create sealed secret
kubeseal --format=yaml < secret.yaml > sealed-secret.yaml
kubectl apply -f sealed-secret.yaml
```

#### Method 3: External Secrets Operator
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
  data:
  - secretKey: ELASTICSEARCH_PASSWORD
    remoteRef:
      key: prod/similarity-search/es-password
```

## Health Checks

The application provides three health check endpoints:

### 1. Liveness Probe - `/health`
- **Purpose**: Check if process is alive
- **Returns**: HTTP 200 always (if responding)
- **Used for**: Pod restart decisions

### 2. Readiness Probe - `/health/ready`
- **Purpose**: Check if ready to serve traffic
- **Returns**: HTTP 200 (ready) or 503 (not ready)
- **Checks**: Elasticsearch connectivity, models loaded
- **Used for**: Service routing decisions

### 3. Status Check - `/health/status`
- **Purpose**: Detailed health metrics
- **Returns**: HTTP 200 (healthy/degraded) or 503 (unhealthy)
- **Checks**: All components, disk, memory, ES health
- **Used for**: Monitoring dashboards

See [HEALTH_CHECKS.md](./HEALTH_CHECKS.md) for detailed documentation.

## Deployment Configuration

### Replicas
- **Development**: 1-2 replicas
- **Staging**: 2-3 replicas
- **Production**: 3+ replicas (with HPA)

Update in `kubernetes-deployment.yaml`:
```yaml
spec:
  replicas: 3  # Change this
```

### Resources

Default resource limits:
```yaml
resources:
  requests:
    memory: "2Gi"
    cpu: "1000m"
  limits:
    memory: "4Gi"
    cpu: "2000m"
```

Adjust based on:
- **Model size**: Larger models need more memory
- **Batch size**: More concurrent requests need more CPU
- **GPU**: Add GPU requests if using GPU inference

### Horizontal Pod Autoscaler (HPA)

The deployment includes an HPA that scales based on CPU and memory:

```yaml
minReplicas: 3
maxReplicas: 10
metrics:
- type: Resource
  resource:
    name: cpu
    target:
      type: Utilization
      averageUtilization: 70
```

Monitor autoscaling:
```bash
kubectl get hpa -n similarity-search
```

## Monitoring

### Check Pod Status
```bash
kubectl get pods -n similarity-search
```

### View Logs
```bash
# All pods
kubectl logs -n similarity-search -l app=similarity-search --tail=100 -f

# Specific pod
kubectl logs -n similarity-search similarity-search-api-xxxx -f
```

### Check Health
```bash
# Port forward
kubectl port-forward -n similarity-search svc/similarity-search-api 8000:80

# In another terminal
curl http://localhost:8000/health
curl http://localhost:8000/health/ready
curl http://localhost:8000/health/status | jq
```

### Events
```bash
kubectl get events -n similarity-search --sort-by='.lastTimestamp'
```

### Describe Resources
```bash
kubectl describe pod -n similarity-search similarity-search-api-xxxx
kubectl describe deployment -n similarity-search similarity-search-api
```

## Troubleshooting

### Pod is CrashLoopBackOff

1. Check logs:
```bash
kubectl logs -n similarity-search similarity-search-api-xxxx --previous
```

2. Check events:
```bash
kubectl describe pod -n similarity-search similarity-search-api-xxxx
```

3. Common causes:
   - Elasticsearch unreachable
   - Invalid configuration
   - Model loading failed
   - Out of memory

### Pod is not ready

1. Check readiness probe:
```bash
kubectl describe pod -n similarity-search similarity-search-api-xxxx
```

2. Test health endpoint:
```bash
kubectl port-forward -n similarity-search similarity-search-api-xxxx 8000:8000
curl http://localhost:8000/health/ready
```

3. Common causes:
   - Elasticsearch not ready
   - Models still loading
   - Network issues

### Deployment is stuck

1. Check rollout status:
```bash
kubectl rollout status deployment/similarity-search-api -n similarity-search
```

2. Check pod disruption budget:
```bash
kubectl get pdb -n similarity-search
```

3. Rollback if needed:
```bash
kubectl rollout undo deployment/similarity-search-api -n similarity-search
```

## Scaling

### Manual Scaling
```bash
kubectl scale deployment similarity-search-api -n similarity-search --replicas=5
```

### Update Autoscaling
```bash
kubectl edit hpa similarity-search-api-hpa -n similarity-search
```

## Updates and Rollouts

### Rolling Update
```bash
# Update image
kubectl set image deployment/similarity-search-api \
  api=your-registry/similarity-search:v1.1.0 \
  -n similarity-search

# Watch rollout
kubectl rollout status deployment/similarity-search-api -n similarity-search
```

### Rollback
```bash
# Undo to previous version
kubectl rollout undo deployment/similarity-search-api -n similarity-search

# Rollback to specific revision
kubectl rollout undo deployment/similarity-search-api -n similarity-search --to-revision=2

# Check history
kubectl rollout history deployment/similarity-search-api -n similarity-search
```

## Production Best Practices

### 1. Use Multiple Availability Zones
```yaml
affinity:
  podAntiAffinity:
    preferredDuringSchedulingIgnoredDuringExecution:
    - weight: 100
      podAffinityTerm:
        topologyKey: topology.kubernetes.io/zone
```

### 2. Set Pod Disruption Budget
```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: similarity-search-api-pdb
spec:
  minAvailable: 2
```

### 3. Use Resource Quotas
```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: similarity-search-quota
spec:
  hard:
    requests.cpu: "10"
    requests.memory: 20Gi
    limits.cpu: "20"
    limits.memory: 40Gi
```

### 4. Configure Network Policies
```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: similarity-search-api-netpol
spec:
  podSelector:
    matchLabels:
      app: similarity-search
  ingress:
  - from:
    - podSelector:
        matchLabels:
          role: frontend
```

### 5. Enable Monitoring
- Use Prometheus for metrics
- Set up alerting for pod failures
- Monitor health check endpoints
- Track request latency

## Clean Up

### Delete Deployment
```bash
cd _infra/kubernetes/
kubectl delete -f kubernetes-deployment.yaml
```

### Delete Configuration
```bash
cd _infra/kubernetes/
kubectl delete -f kubernetes-config-dev.yaml
```

### Delete Namespace (removes everything)
```bash
kubectl delete namespace similarity-search
```

## Further Reading

- [Health Checks Documentation](./HEALTH_CHECKS.md)
- [Kubernetes Best Practices](https://kubernetes.io/docs/concepts/configuration/overview/)
- [Production Checklist](./PRODUCTION_CHECKLIST.md)

