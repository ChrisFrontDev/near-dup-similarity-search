# Helm Deployment Guide

This document explains how to deploy the Near-Duplicate Similarity Search application using Helm, the package manager for Kubernetes.

## What is Helm?

Helm is like `apt`/`yum`/`brew` for Kubernetes. It packages your application and all its Kubernetes resources into a single, versioned chart that can be:
- Easily deployed across environments
- Rolled back if something goes wrong
- Templated for different configurations
- Shared and distributed

## Why Use Helm?

| Feature | kubectl | Helm |
|---------|---------|------|
| **Templating** | ❌ Need Kustomize | ✅ Built-in |
| **Rollback** | ⚠️ Manual | ✅ One command |
| **Versioning** | ❌ Manual | ✅ Automatic |
| **Package Management** | ❌ | ✅ Chart repositories |
| **Values Management** | ⚠️ Environment | ✅ Values files |
| **Dependencies** | ❌ | ✅ Chart dependencies |
| **Hooks** | ❌ | ✅ Pre/post install |
| **Testing** | ❌ | ✅ Built-in |

## Quick Start

### Install Helm

```bash
# macOS
brew install helm

# Linux
curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

# Windows
choco install kubernetes-helm

# Verify installation
helm version
```

### Deploy Application

```bash
cd _infra/helm/

# Development
./deploy-helm.sh dev install

# Staging
./deploy-helm.sh staging upgrade

# Production
./deploy-helm.sh prod upgrade
```

## Helm Chart Structure

```
_infra/helm/similarity-search/
├── Chart.yaml              # Chart metadata (name, version, description)
├── values.yaml             # Default values
├── values-dev.yaml         # Development overrides
├── values-staging.yaml     # Staging overrides
├── values-prod.yaml        # Production overrides
├── .helmignore            # Files to ignore when packaging
├── charts/                # Chart dependencies (if any)
└── templates/             # Kubernetes resource templates
    ├── _helpers.tpl       # Template helper functions
    ├── configmap.yaml     # ConfigMap template
    ├── secret.yaml        # Secret template
    ├── deployment.yaml    # Deployment template
    ├── service.yaml       # Service template
    ├── serviceaccount.yaml
    ├── ingress.yaml       # Ingress template
    ├── hpa.yaml           # HorizontalPodAutoscaler
    ├── pdb.yaml           # PodDisruptionBudget
    └── NOTES.txt          # Post-install instructions
```

## Values Files Explained

### Base Values (`values.yaml`)

Contains all default values that apply across all environments:

```yaml
replicaCount: 3
image:
  repository: your-registry/similarity-search
  tag: "1.0.0"
config:
  elasticsearch:
    host: "elasticsearch-service"
    port: 9200
```

### Environment Overrides

Each environment file overrides only what's different:

**Development** (`values-dev.yaml`):
```yaml
replicaCount: 1              # Fewer replicas
config:
  log:
    level: "DEBUG"            # More logging
  features:
    enableDebugEndpoints: true
```

**Production** (`values-prod.yaml`):
```yaml
replicaCount: 3              # High availability
config:
  log:
    level: "WARNING"          # Less logging
  features:
    enableDebugEndpoints: false
ingress:
  enabled: true
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
```

## Deployment Commands

### Install (First Time)

```bash
helm install similarity-search ./similarity-search \
  --namespace similarity-search \
  --create-namespace \
  --values ./similarity-search/values-dev.yaml
```

### Upgrade (Updates)

```bash
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-prod.yaml \
  --install  # Install if doesn't exist
```

### Dry Run (Test Before Deploy)

```bash
helm install similarity-search ./similarity-search \
  --dry-run \
  --debug \
  --values ./similarity-search/values-dev.yaml
```

### Rollback

```bash
# List revisions
helm history similarity-search --namespace similarity-search

# Rollback to previous
helm rollback similarity-search --namespace similarity-search

# Rollback to specific revision
helm rollback similarity-search 3 --namespace similarity-search
```

### Status and Info

```bash
# Check release status
helm status similarity-search --namespace similarity-search

# List all releases
helm list --namespace similarity-search

# Get values being used
helm get values similarity-search --namespace similarity-search

# Get manifest
helm get manifest similarity-search --namespace similarity-search
```

### Uninstall

```bash
helm uninstall similarity-search --namespace similarity-search
```

## Configuration Examples

### Override Values via Command Line

```bash
helm upgrade similarity-search ./similarity-search \
  --set replicaCount=5 \
  --set image.tag=1.2.0 \
  --set config.log.level=INFO
```

### Use Custom Values File

```bash
# Create custom values
cat > my-custom-values.yaml <<EOF
replicaCount: 4
resources:
  limits:
    cpu: 3000m
    memory: 6Gi
EOF

# Deploy with custom values
helm upgrade similarity-search ./similarity-search \
  --values values-prod.yaml \
  --values my-custom-values.yaml
```

### Set Secrets Securely

```bash
# Never commit secrets to git!
# Set via command line:
helm upgrade similarity-search ./similarity-search \
  --set secrets.elasticsearch.password="$(cat /secure/path/es-password)" \
  --set secrets.aws.accessKeyId="$(cat /secure/path/aws-key)"

# Or use external secret file:
helm upgrade similarity-search ./similarity-search \
  --values values-prod.yaml \
  --values /secure/path/secrets-prod.yaml
```

## Comparison: kubectl vs Helm

### With kubectl (Manual)

```bash
# Edit multiple files for each environment
vim kubernetes-config-dev.yaml    # Change log level
vim kubernetes-config-staging.yaml # Change log level
vim kubernetes-config-prod.yaml   # Change log level

# Apply each file
kubectl apply -f kubernetes-config-dev.yaml
kubectl apply -f kubernetes-deployment.yaml

# Rollback is manual
kubectl rollout undo deployment/similarity-search-api
```

### With Helm (Automated)

```bash
# Single values file change
vim values-dev.yaml  # Change log level once

# Deploy to any environment
helm upgrade similarity-search ./similarity-search \
  --values values-dev.yaml

# Rollback is one command
helm rollback similarity-search
```

## Advanced Features

### Templating

Helm templates use Go templating:

```yaml
# deployment.yaml template
replicas: {{ .Values.replicaCount }}
image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"

{{- if .Values.autoscaling.enabled }}
# HPA will manage replicas
{{- else }}
# Manual replica count
{{- end }}
```

### Helpers

Define reusable template snippets in `_helpers.tpl`:

```yaml
{{- define "similarity-search.fullname" -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" }}
{{- end }}

# Use in templates
name: {{ include "similarity-search.fullname" . }}
```

### Hooks

Run jobs before/after install/upgrade:

```yaml
apiVersion: batch/v1
kind: Job
metadata:
  annotations:
    "helm.sh/hook": pre-upgrade
    "helm.sh/hook-weight": "5"
spec:
  # Run database migration before upgrade
```

### Dependencies

Manage chart dependencies in `Chart.yaml`:

```yaml
dependencies:
  - name: elasticsearch
    version: "8.x.x"
    repository: "https://helm.elastic.co"
    condition: elasticsearch.enabled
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
      
      - name: Install Helm
        uses: azure/setup-helm@v3
      
      - name: Deploy
        run: |
          cd _infra/helm/
          ./deploy-helm.sh staging upgrade
```

### GitLab CI

```yaml
deploy:
  stage: deploy
  image: alpine/helm:latest
  script:
    - cd _infra/helm/
    - helm upgrade similarity-search ./similarity-search 
        --namespace similarity-search
        --values values-$CI_ENVIRONMENT_NAME.yaml
        --install
```

### ArgoCD (GitOps)

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: similarity-search
spec:
  source:
    repoURL: https://github.com/yourorg/similarity-search
    path: _infra/helm/similarity-search
    helm:
      valueFiles:
        - values-prod.yaml
  destination:
    namespace: similarity-search
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
```

## Troubleshooting

### Chart Lint Errors

```bash
# Lint chart
helm lint ./similarity-search

# Lint with specific values
helm lint ./similarity-search --values values-prod.yaml
```

### Template Rendering Issues

```bash
# See rendered templates without deploying
helm template test ./similarity-search --values values-dev.yaml

# Debug specific template
helm template test ./similarity-search --values values-dev.yaml \
  --show-only templates/deployment.yaml
```

### Release Stuck

```bash
# Check release status
helm status similarity-search

# Force delete (dangerous)
helm uninstall similarity-search --no-hooks

# Get hooks
helm get hooks similarity-search
```

### Values Not Applying

```bash
# Check what values are being used
helm get values similarity-search

# Compare with expected
helm template test ./similarity-search --values values-prod.yaml | less
```

## Best Practices

1. ✅ **Use specific image tags** - Never use `latest` in production
2. ✅ **Version your charts** - Increment Chart.yaml version on changes
3. ✅ **Externalize secrets** - Use sealed secrets or external secrets operator
4. ✅ **Test before deploy** - Always use `--dry-run --debug`
5. ✅ **Document changes** - Update Chart.yaml and NOTES.txt
6. ✅ **Use values files** - Not `--set` for complex configs
7. ✅ **Lock dependencies** - Use Chart.lock file
8. ✅ **Validate schemas** - Add values schema validation

## Migration from kubectl

If you're currently using raw kubectl manifests:

```bash
# 1. Keep existing deployment
kubectl get all -n similarity-search

# 2. Install Helm chart (don't create namespace if exists)
cd _infra/helm/
helm install similarity-search ./similarity-search \
  --namespace similarity-search \
  --values values-dev.yaml

# 3. Helm adopts existing resources
# (Resources with same labels will be managed by Helm)

# 4. Delete old kubectl-managed resources if needed
kubectl delete -f kubernetes-deployment.yaml
```

## Resources

- **Helm Documentation**: https://helm.sh/docs/
- **Chart Best Practices**: https://helm.sh/docs/chart_best_practices/
- **Helm Hub**: https://artifacthub.io/
- **Local Docs**: 
  - [Infrastructure README](../_infra/README.md)
  - [Helm README](../_infra/helm/README.md)
  - [Health Checks](./HEALTH_CHECKS.md)

## Summary

### When to Use Helm?

✅ **Use Helm when:**
- Deploying to multiple environments
- Need easy rollbacks
- Want package management
- Complex configuration needs
- Team collaboration

❌ **Use kubectl when:**
- Very simple deployments
- Learning Kubernetes
- One-off testing
- No templating needed

### Quick Commands Cheat Sheet

```bash
# Install
helm install my-release ./chart --values values.yaml

# Upgrade
helm upgrade my-release ./chart --values values.yaml

# Rollback
helm rollback my-release

# Status
helm status my-release

# List
helm list

# Uninstall
helm uninstall my-release

# Debug
helm template my-release ./chart --debug
helm lint ./chart
helm get values my-release
```

---

**Ready to get started with Helm?**

```bash
cd _infra/helm/
./deploy-helm.sh dev install
```

⛵ Happy Helm-ing!

