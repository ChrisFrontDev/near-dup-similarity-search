# Helm Chart for Similarity Search

This directory contains the Helm chart for deploying the Near-Duplicate Similarity Search application to Kubernetes.

## Why Helm?

Helm provides several advantages over raw Kubernetes manifests:

✅ **Templating** - Single source of truth with environment-specific values  
✅ **Package Management** - Easy versioning and distribution  
✅ **Rollback** - Built-in rollback capabilities  
✅ **Values Management** - Clean separation of config from templates  
✅ **Dependencies** - Manage chart dependencies (e.g., Elasticsearch)  
✅ **Hooks** - Pre/post install/upgrade hooks  
✅ **Testing** - Built-in testing framework  

## Directory Structure

```
_infra/helm/
├── deploy-helm.sh                    # Deployment script
├── README.md                         # This file
└── similarity-search/                # Helm chart
    ├── Chart.yaml                    # Chart metadata
    ├── values.yaml                   # Default values
    ├── values-dev.yaml               # Development overrides
    ├── values-staging.yaml           # Staging overrides
    ├── values-prod.yaml              # Production overrides
    ├── .helmignore                   # Files to ignore
    ├── charts/                       # Chart dependencies
    └── templates/                    # Kubernetes templates
        ├── _helpers.tpl              # Template helpers
        ├── configmap.yaml            # ConfigMap template
        ├── secret.yaml               # Secret template
        ├── deployment.yaml           # Deployment template
        ├── service.yaml              # Service template
        ├── serviceaccount.yaml       # ServiceAccount template
        ├── ingress.yaml              # Ingress template
        ├── hpa.yaml                  # HorizontalPodAutoscaler
        ├── pdb.yaml                  # PodDisruptionBudget
        └── NOTES.txt                 # Post-install notes
```

## Prerequisites

- Kubernetes cluster (1.19+)
- Helm 3.x installed
- kubectl configured

### Install Helm

```bash
# macOS
brew install helm

# Linux
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

# Windows
choco install kubernetes-helm
```

## Quick Start

### 1. Deploy with Script

```bash
cd _infra/helm/

# Development
./deploy-helm.sh dev install

# Staging
./deploy-helm.sh staging upgrade

# Production
./deploy-helm.sh prod upgrade
```

### 2. Deploy Manually

```bash
cd _infra/helm/

# Development
helm install similarity-search ./similarity-search \
  --namespace similarity-search \
  --create-namespace \
  --values ./similarity-search/values-dev.yaml

# Staging
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-staging.yaml \
  --install

# Production
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-prod.yaml \
  --install
```

## Configuration

### Values Files

- **`values.yaml`** - Default values (base configuration)
- **`values-dev.yaml`** - Development overrides
- **`values-staging.yaml`** - Staging overrides
- **`values-prod.yaml`** - Production overrides

### Key Configuration Options

```yaml
# Replicas
replicaCount: 3

# Image
image:
  repository: your-registry/similarity-search
  tag: "1.0.0"
  pullPolicy: IfNotPresent

# Resources
resources:
  limits:
    cpu: 2000m
    memory: 4Gi
  requests:
    cpu: 1000m
    memory: 2Gi

# Autoscaling
autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 10
  targetCPUUtilizationPercentage: 70

# Ingress
ingress:
  enabled: true
  className: "nginx"
  hosts:
    - host: api.example.com
      paths:
        - path: /
          pathType: Prefix
```

### Override Values

```bash
# Via command line
helm upgrade similarity-search ./similarity-search \
  --set replicaCount=5 \
  --set image.tag=1.1.0

# Via values file
helm upgrade similarity-search ./similarity-search \
  --values custom-values.yaml

# Multiple values files
helm upgrade similarity-search ./similarity-search \
  --values values.yaml \
  --values values-prod.yaml \
  --values secrets.yaml
```

## Managing Secrets

### Option 1: Command Line (Dev/Testing)

```bash
helm install similarity-search ./similarity-search \
  --set secrets.elasticsearch.password=mypassword \
  --set secrets.aws.accessKeyId=AKIAIOSFODNN7 \
  --set secrets.aws.secretAccessKey=wJalrXUtnFEMI
```

### Option 2: Separate Values File (Not Committed)

```bash
# Create secrets file (DON'T commit!)
cat > secrets-prod.yaml <<EOF
secrets:
  elasticsearch:
    password: "strong-password"
  aws:
    accessKeyId: "AKIAIOSFODNN7EXAMPLE"
    secretAccessKey: "wJalrXUtnFEMI/K7MDENG/bPxRfiCY"
EOF

# Deploy with secrets
helm upgrade similarity-search ./similarity-search \
  --values values-prod.yaml \
  --values secrets-prod.yaml
```

### Option 3: External Secrets Operator

```bash
# Install External Secrets Operator
helm repo add external-secrets https://charts.external-secrets.io
helm install external-secrets external-secrets/external-secrets

# Create SecretStore and ExternalSecret
kubectl apply -f external-secrets-config.yaml
```

### Option 4: Sealed Secrets

```bash
# Install Sealed Secrets controller
kubectl apply -f https://github.com/bitnami-labs/sealed-secrets/releases/download/v0.24.0/controller.yaml

# Create sealed secret
kubeseal --format=yaml < secrets.yaml > sealed-secrets.yaml
kubectl apply -f sealed-secrets.yaml
```

## Helm Commands

### Install

```bash
# Install new release
helm install my-release ./similarity-search \
  --namespace similarity-search \
  --create-namespace \
  --values values-dev.yaml

# Install with dry-run
helm install my-release ./similarity-search --dry-run --debug
```

### Upgrade

```bash
# Upgrade existing release
helm upgrade my-release ./similarity-search \
  --values values-prod.yaml

# Upgrade with install
helm upgrade my-release ./similarity-search --install

# Upgrade with timeout
helm upgrade my-release ./similarity-search --timeout 10m
```

### Rollback

```bash
# List revisions
helm history my-release

# Rollback to previous version
helm rollback my-release

# Rollback to specific revision
helm rollback my-release 3
```

### Status and Info

```bash
# List releases
helm list --namespace similarity-search

# Get release status
helm status my-release --namespace similarity-search

# Get release values
helm get values my-release --namespace similarity-search

# Get release manifest
helm get manifest my-release --namespace similarity-search
```

### Testing

```bash
# Lint chart
helm lint ./similarity-search

# Lint with values
helm lint ./similarity-search --values values-prod.yaml

# Template rendering (no deployment)
helm template my-release ./similarity-search --values values-dev.yaml

# Dry run install
helm install my-release ./similarity-search --dry-run --debug
```

### Uninstall

```bash
# Uninstall release
helm uninstall my-release --namespace similarity-search

# Keep history
helm uninstall my-release --keep-history
```

## Packaging and Distribution

### Package Chart

```bash
# Package chart
helm package ./similarity-search

# Package with version
helm package ./similarity-search --version 1.0.0
```

### Chart Repository

```bash
# Add repository
helm repo add my-repo https://charts.example.com

# Update repositories
helm repo update

# Search charts
helm search repo similarity-search

# Install from repository
helm install my-release my-repo/similarity-search
```

### OCI Registry (Helm 3.8+)

```bash
# Login to registry
helm registry login registry.example.com

# Push chart
helm push similarity-search-1.0.0.tgz oci://registry.example.com/charts

# Install from OCI
helm install my-release oci://registry.example.com/charts/similarity-search --version 1.0.0
```

## Customization Examples

### Custom Elasticsearch Host

```yaml
# custom-values.yaml
config:
  elasticsearch:
    host: "my-es-cluster.example.com"
    port: 9200
    index: "custom_index"
```

```bash
helm upgrade similarity-search ./similarity-search \
  --values values-prod.yaml \
  --values custom-values.yaml
```

### Add Extra Environment Variables

```yaml
# custom-values.yaml
env:
  - name: CUSTOM_FEATURE
    value: "enabled"
  - name: DEBUG_MODE
    value: "false"
```

### Mount Additional Volumes

```yaml
# custom-values.yaml
extraVolumes:
  - name: model-cache
    persistentVolumeClaim:
      claimName: model-cache-pvc

extraVolumeMounts:
  - name: model-cache
    mountPath: /app/models
```

### Custom Ingress Annotations

```yaml
# custom-values.yaml
ingress:
  enabled: true
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
    nginx.ingress.kubernetes.io/rate-limit: "100"
    nginx.ingress.kubernetes.io/proxy-body-size: "10m"
```

## CI/CD Integration

### GitHub Actions

```yaml
name: Deploy with Helm
on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Setup Helm
        uses: azure/setup-helm@v3
      
      - name: Setup kubectl
        uses: azure/setup-kubectl@v3
      
      - name: Configure kubeconfig
        run: |
          echo "${{ secrets.KUBECONFIG }}" | base64 -d > kubeconfig
          export KUBECONFIG=./kubeconfig
      
      - name: Deploy
        run: |
          cd _infra/helm/
          ./deploy-helm.sh staging upgrade
```

### GitLab CI

```yaml
deploy:staging:
  stage: deploy
  image: alpine/helm:latest
  script:
    - cd _infra/helm/
    - helm upgrade similarity-search ./similarity-search 
        --namespace similarity-search
        --values values-staging.yaml
        --install
  only:
    - staging
```

### ArgoCD (GitOps)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: similarity-search
spec:
  project: default
  source:
    repoURL: https://github.com/yourusername/similarity-search
    targetRevision: HEAD
    path: _infra/helm/similarity-search
    helm:
      valueFiles:
        - values-prod.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: similarity-search
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

## Troubleshooting

### Chart Fails to Install

```bash
# Check chart syntax
helm lint ./similarity-search

# Dry run to see rendered templates
helm install test ./similarity-search --dry-run --debug

# Check specific template
helm template test ./similarity-search | grep -A 20 "kind: Deployment"
```

### Values Not Applied

```bash
# Check values being used
helm get values my-release

# Compare with expected values
helm template my-release ./similarity-search --values values-dev.yaml | less
```

### Rollback Failed Upgrade

```bash
# List revisions
helm history my-release

# Rollback to last working version
helm rollback my-release 2
```

## Best Practices

1. **Version your charts** - Increment `Chart.yaml` version on changes
2. **Use specific image tags** - Avoid `latest` in production
3. **Externalize secrets** - Never commit secrets to values files
4. **Test before deploying** - Always use `--dry-run` first
5. **Document changes** - Update Chart.yaml annotations
6. **Use semantic versioning** - Follow semver for chart versions
7. **Validate values** - Use JSON schema validation
8. **Pin dependencies** - Lock dependency versions in Chart.lock

## Comparison: Helm vs kubectl

| Feature | kubectl | Helm |
|---------|---------|------|
| Templating | ❌ | ✅ |
| Versioning | ❌ | ✅ |
| Rollback | ⚠️ Manual | ✅ Automatic |
| Package Management | ❌ | ✅ |
| Values Management | ⚠️ Kustomize | ✅ Native |
| Dependencies | ❌ | ✅ |
| Hooks | ❌ | ✅ |
| Testing | ❌ | ✅ |

## Documentation

- [Helm Documentation](https://helm.sh/docs/)
- [Best Practices](https://helm.sh/docs/chart_best_practices/)
- [Chart Development](https://helm.sh/docs/topics/charts/)
- [Values Files](https://helm.sh/docs/chart_template_guide/values_files/)

## Support

For issues specific to this Helm chart:
- Check [Health Checks Documentation](../../docs/HEALTH_CHECKS.md)
- See [Kubernetes Guide](../../docs/KUBERNETES.md)
- Review [Quick Reference](../../docs/QUICK_REFERENCE.md)

---

**Ready to deploy?**

```bash
cd _infra/helm/
./deploy-helm.sh dev install
```

Happy Helm-ing! ⛵

