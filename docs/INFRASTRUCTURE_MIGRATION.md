# Infrastructure Files Migration

All Kubernetes infrastructure files have been moved to a dedicated `_infra/` directory for better organization and separation of concerns.

## New Directory Structure

```
near-dup-similarity-search/
├── _infra/                                    # 🆕 Infrastructure as Code
│   ├── .gitignore                            # Ignore production secrets
│   ├── README.md                             # Infrastructure documentation
│   └── kubernetes/
│       ├── deploy.sh                         # Deployment helper script
│       ├── kubernetes-deployment.yaml        # Main deployment manifest
│       ├── kubernetes-config-dev.yaml        # Development config
│       ├── kubernetes-config-staging.yaml    # Staging config
│       └── kubernetes-config-prod.yaml       # Production config
│
├── docs/                                      # Documentation
│   ├── HEALTH_CHECKS.md                      # Health check guide
│   ├── KUBERNETES.md                         # Kubernetes deployment guide
│   ├── KUBERNETES_DEPLOYMENT_SUMMARY.md      # Implementation summary
│   ├── QUICK_REFERENCE.md                    # Quick reference card
│   ├── INFRASTRUCTURE_MIGRATION.md           # This file
│   └── ...
│
└── src/                                       # Application code
    └── main.py                               # Health endpoints
```

## What Changed

### Files Moved
All these files moved from `docs/` to `_infra/kubernetes/`:
- ✅ `kubernetes-deployment.yaml`
- ✅ `kubernetes-config-dev.yaml`
- ✅ `kubernetes-config-staging.yaml`
- ✅ `kubernetes-config-prod.yaml`
- ✅ `deploy.sh`

### Files Created
- ✅ `_infra/README.md` - Infrastructure documentation
- ✅ `_infra/.gitignore` - Protect production secrets

### Documentation Updated
All documentation files now reference the new `_infra/` paths:
- ✅ `docs/KUBERNETES.md`
- ✅ `docs/KUBERNETES_DEPLOYMENT_SUMMARY.md`
- ✅ `docs/QUICK_REFERENCE.md`

## Quick Start (Updated)

### Old Way ❌
```bash
cd docs/
./deploy.sh dev
```

### New Way ✅
```bash
cd _infra/kubernetes/
./deploy.sh dev
```

## Benefits of This Structure

### 1. Clear Separation of Concerns
- **`_infra/`** - Infrastructure as Code (deployment configs, scripts)
- **`docs/`** - Documentation (guides, references)
- **`src/`** - Application code (Python source)

### 2. Better Git Management
- Infrastructure changes clearly visible in PRs
- `.gitignore` specifically for infrastructure secrets
- Easier to apply different access controls

### 3. CI/CD Friendly
```yaml
# GitHub Actions
- name: Deploy
  run: |
    cd _infra/kubernetes/
    ./deploy.sh ${{ env.ENVIRONMENT }}
```

### 4. Multi-Cloud Ready
Future structure can include:
```
_infra/
├── kubernetes/
├── terraform/
├── cloudformation/
├── ansible/
└── docker/
```

### 5. Security
- Production secrets clearly separated
- `.gitignore` prevents accidental commits
- Easier to audit infrastructure changes

## Usage Examples

### Deploy to Environment
```bash
cd _infra/kubernetes/

# Development
./deploy.sh dev

# Staging
./deploy.sh staging

# Production
./deploy.sh prod
```

### Manual Deployment
```bash
cd _infra/kubernetes/

# Apply config
kubectl apply -f kubernetes-config-dev.yaml

# Apply deployment
kubectl apply -f kubernetes-deployment.yaml
```

### View Infrastructure
```bash
# List all infrastructure files
ls -la _infra/kubernetes/

# View deployment config
cat _infra/kubernetes/kubernetes-deployment.yaml

# View environment config
cat _infra/kubernetes/kubernetes-config-dev.yaml
```

## CI/CD Integration

### GitHub Actions
```yaml
name: Deploy to Kubernetes
on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Setup kubectl
        uses: azure/setup-kubectl@v3
      
      - name: Configure kubectl
        run: |
          echo "${{ secrets.KUBECONFIG }}" | base64 -d > kubeconfig
          export KUBECONFIG=./kubeconfig
      
      - name: Deploy
        run: |
          cd _infra/kubernetes/
          ./deploy.sh staging
```

### GitLab CI
```yaml
deploy:staging:
  stage: deploy
  image: bitnami/kubectl:latest
  script:
    - cd _infra/kubernetes/
    - ./deploy.sh staging
  only:
    - staging
```

### Jenkins
```groovy
stage('Deploy') {
    steps {
        dir('_infra/kubernetes') {
            sh './deploy.sh ${ENV}'
        }
    }
}
```

## Migration Checklist

If you have existing deployments:

- [ ] Update CI/CD pipelines to use new paths
- [ ] Update deployment scripts to reference `_infra/`
- [ ] Update team documentation
- [ ] Update runbooks and playbooks
- [ ] Test deployment from new location
- [ ] Update `.gitignore` if needed
- [ ] Archive old paths if necessary

## Troubleshooting

### Path Not Found
```bash
# Old path (won't work)
cd docs/ && ./deploy.sh dev

# New path
cd _infra/kubernetes/ && ./deploy.sh dev
```

### Script Not Executable
```bash
chmod +x _infra/kubernetes/deploy.sh
```

### Wrong Working Directory
The `deploy.sh` script uses relative paths, so always run from `_infra/kubernetes/`:
```bash
cd _infra/kubernetes/
./deploy.sh dev
```

## Best Practices

### 1. Never Commit Production Secrets
```bash
# Add to _infra/.gitignore
*-prod-secrets*.yaml
*.secret.yaml
```

### 2. Use Environment-Specific Configs
```bash
# Development
kubectl apply -f _infra/kubernetes/kubernetes-config-dev.yaml

# Production (with external secrets)
kubectl create secret generic ... # from vault/secrets manager
kubectl apply -f _infra/kubernetes/kubernetes-config-prod.yaml
```

### 3. Version Control Infrastructure
```bash
# Tag infrastructure releases
git tag -a infra-v1.0.0 -m "Initial production deployment"
git push --tags
```

### 4. Review Infrastructure Changes
- All changes to `_infra/` should be reviewed
- Test in dev/staging before production
- Use GitOps for production deployments

## Documentation Links

- **Infrastructure Overview**: [`_infra/README.md`](../_infra/README.md)
- **Health Checks**: [`docs/HEALTH_CHECKS.md`](./HEALTH_CHECKS.md)
- **Kubernetes Guide**: [`docs/KUBERNETES.md`](./KUBERNETES.md)
- **Quick Reference**: [`docs/QUICK_REFERENCE.md`](./QUICK_REFERENCE.md)

## Summary

✅ All infrastructure files now in `_infra/kubernetes/`  
✅ Documentation updated with new paths  
✅ `.gitignore` protects production secrets  
✅ Clear separation of concerns  
✅ CI/CD friendly structure  
✅ Ready for multi-cloud expansion  

Your infrastructure is now better organized and production-ready! 🚀

