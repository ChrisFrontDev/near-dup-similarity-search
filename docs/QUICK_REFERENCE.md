# Kubernetes Health Checks - Quick Reference

## Health Endpoints

| Endpoint | Use Case | Response Time | HTTP Codes | Dependencies |
|----------|----------|---------------|------------|--------------|
| `/health` | Liveness | < 10ms | Always 200 | None |
| `/health/ready` | Readiness | < 500ms | 200 or 503 | ES, Models |
| `/health/status` | Monitoring | < 2s | 200 or 503 | All |

## Kubernetes Probes

```yaml
# Startup - Wait for initialization (up to 5 min)
startupProbe:
  httpGet:
    path: /health/ready
    port: 8000
  periodSeconds: 5
  failureThreshold: 60

# Liveness - Restart if dead (after 30s failure)
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  periodSeconds: 10
  failureThreshold: 3

# Readiness - Remove from service (after 10s failure)
readinessProbe:
  httpGet:
    path: /health/ready
    port: 8000
  periodSeconds: 5
  failureThreshold: 2
```

## Deployment Commands

### Helm (Recommended) ⭐

```bash
# Navigate to helm directory
cd _infra/helm/

# Deploy to environment
./deploy-helm.sh [dev|staging|prod] [install|upgrade]

# Manual deployment
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-dev.yaml \
  --install

# Rollback
helm rollback similarity-search --namespace similarity-search

# Check status
helm status similarity-search --namespace similarity-search
helm list --namespace similarity-search
```

### kubectl

```bash
# Navigate to kubernetes directory
cd _infra/kubernetes/

# Deploy to environment
./deploy.sh [dev|staging|prod]

# Create production secrets
kubectl create secret generic similarity-search-secrets \
  --namespace similarity-search \
  --from-literal=ELASTICSEARCH_PASSWORD='xxx' \
  --from-literal=AWS_ACCESS_KEY_ID='xxx'

# Apply manually
kubectl apply -f kubernetes-config-dev.yaml
kubectl apply -f kubernetes-deployment.yaml

# Check status
kubectl get pods -n similarity-search
kubectl get svc -n similarity-search
kubectl get hpa -n similarity-search
```

## Testing Health

```bash
# Port forward
kubectl port-forward -n similarity-search svc/similarity-search-api 8000:80

# Test liveness (always succeeds)
curl http://localhost:8000/health

# Test readiness (may fail if ES down)
curl http://localhost:8000/health/ready

# Test detailed status
curl http://localhost:8000/health/status | jq
```

## Troubleshooting

```bash
# View logs
kubectl logs -n similarity-search -l app=similarity-search -f

# Describe pod
kubectl describe pod -n similarity-search POD_NAME

# Check events
kubectl get events -n similarity-search --sort-by='.lastTimestamp'

# Shell into pod
kubectl exec -it -n similarity-search POD_NAME -- /bin/bash

# Restart deployment
kubectl rollout restart deployment/similarity-search-api -n similarity-search

# Rollback
kubectl rollout undo deployment/similarity-search-api -n similarity-search
```

## Health Response Examples

### Liveness (Always OK)
```json
{"status": "healthy"}
```

### Readiness (Ready)
```json
{"status": "ready"}
```

### Readiness (Not Ready)
```json
{
  "status": "not_ready",
  "reason": "elasticsearch_unreachable"
}
```

### Detailed Status (Healthy)
```json
{
  "status": "healthy",
  "components": {
    "elasticsearch": {"status": "green"},
    "models": {"status": "healthy"},
    "disk": {"status": "healthy"}
  }
}
```

## Common Issues

| Issue | Endpoint | Expected | Actual | Fix |
|-------|----------|----------|--------|-----|
| Restart loop | `/health` | 200 | 503 | Liveness checking deps |
| Not receiving traffic | `/health/ready` | 200 | 503 | Check ES connection |
| Pod CrashLoopBackOff | All | 200 | - | Check logs |
| High latency | `/health/status` | < 2s | > 5s | Check ES performance |

## Key Principles

✅ **DO**:
- Use `/health` for liveness (simple, fast)
- Use `/health/ready` for readiness (check dependencies)
- Use `/health/status` for monitoring (detailed)
- Return HTTP status codes (200/503)
- Keep liveness simple

❌ **DON'T**:
- Check dependencies in liveness
- Use same endpoint for everything
- Return 200 when unhealthy
- Have slow health checks
- Create restart loops

## Environment Variables

```bash
# From ConfigMap (non-sensitive)
ELASTICSEARCH_HOST=elasticsearch-service
ELASTICSEARCH_PORT=9200
LOG_LEVEL=INFO

# From Secret (sensitive)
ELASTICSEARCH_PASSWORD=***
AWS_ACCESS_KEY_ID=***
AWS_SECRET_ACCESS_KEY=***
```

## Scaling

```bash
# Manual scale
kubectl scale deployment similarity-search-api -n similarity-search --replicas=5

# Check autoscaling
kubectl get hpa -n similarity-search

# Edit autoscaler
kubectl edit hpa similarity-search-api-hpa -n similarity-search
```

## Files

**Infrastructure**:
- `_infra/helm/` - Helm chart (recommended) ⭐
  - `deploy-helm.sh` - Helm deployment script
  - `similarity-search/` - Helm chart
  - `README.md` - Helm documentation
- `_infra/kubernetes/` - Raw Kubernetes manifests
  - `deploy.sh` - kubectl deployment script
  - `kubernetes-deployment.yaml` - Main manifest
  - `kubernetes-config-{env}.yaml` - Environment configs

**Documentation** (`docs/`):
- `HEALTH_CHECKS.md` - Full health docs
- `KUBERNETES.md` - Full deployment guide
- `HELM_DEPLOYMENT.md` - Helm deployment guide
- `KUBERNETES_DEPLOYMENT_SUMMARY.md` - Implementation summary
- `QUICK_REFERENCE.md` - This file

