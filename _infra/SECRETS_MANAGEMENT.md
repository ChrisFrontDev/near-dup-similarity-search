# Secrets Management Guide

## 🔐 Managing AWS Credentials and Secrets

This guide shows you how to securely configure AWS credentials and other secrets for your deployment.

## Current AWS Credentials

Your application needs these AWS credentials:
- `AWS_ACCESS_KEY_ID`: For S3 access
- `AWS_SECRET_ACCESS_KEY`: For S3 authentication
- `AWS_DEFAULT_REGION`: AWS region (us-east-1)

## ⚠️ Security Rules

1. **NEVER commit secrets to git**
2. **Use .gitignore** to prevent accidental commits
3. **Use separate files** for credentials
4. **Encrypt production secrets** with sealed-secrets or external secret managers

## Local Development (Your Machine)

### Option 1: Using Helm with values-local.yaml (Recommended)

I've created `_infra/helm/similarity-search/values-local.yaml` with your credentials.

**Deploy with your credentials:**
```bash
cd _infra/helm/

# Deploy with your AWS credentials
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-dev.yaml \
  --values ./similarity-search/values-local.yaml \
  --install \
  --create-namespace

# The values-local.yaml file is already in .gitignore - safe!
```

**Check it's working:**
```bash
# Port forward
kubectl port-forward -n similarity-search svc/similarity-search 8000:80

# Test S3 upload (if S3 is configured in app)
curl -X POST http://localhost:8000/upload \
  -F "file=@test-image.jpg" \
  -F "category=test"
```

### Option 2: Using kubectl with ConfigMap/Secret

Create a secret file (NOT committed):
```bash
cd _infra/kubernetes/

# Create secret file with your credentials
cat > kubernetes-secrets-local.yaml <<'EOF'
apiVersion: v1
kind: Secret
metadata:
  name: similarity-search-secrets
  namespace: similarity-search
type: Opaque
stringData:
  AWS_ACCESS_KEY_ID: "Myacesskey"
  AWS_SECRET_ACCESS_KEY: "mysecret"
  AWS_REGION: "us-east-1"
  ELASTICSEARCH_PASSWORD: "dev-password"
  API_KEY: "dev-api-key"
EOF

# Apply the secret
kubectl apply -f kubernetes-secrets-local.yaml

# Deploy the app
kubectl apply -f kubernetes-config-dev.yaml
kubectl apply -f kubernetes-deployment.yaml
```

### Option 3: Using Environment Variables

Set credentials as environment variables on your machine:
```bash
# Add to your ~/.bashrc or ~/.zshrc
export AWS_ACCESS_KEY_ID="Myacesskey"
export AWS_SECRET_ACCESS_KEY="mysecret"
export AWS_DEFAULT_REGION="us-east-1"

# Deploy with environment variables
helm upgrade similarity-search ./similarity-search \
  --set secrets.aws.accessKeyId="$AWS_ACCESS_KEY_ID" \
  --set secrets.aws.secretAccessKey="$AWS_SECRET_ACCESS_KEY" \
  --set config.s3.region="$AWS_DEFAULT_REGION"
```

### Option 4: Using Command Line (Quick Test)

```bash
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-dev.yaml \
  --set secrets.aws.accessKeyId="Myacesskey" \
  --set secrets.aws.secretAccessKey="mysecret" \
  --set config.s3.region="us-east-1" \
  --install
```

## CI/CD Environments

### GitHub Actions

Store secrets in GitHub Secrets:

1. Go to: Repository → Settings → Secrets → Actions
2. Add secrets:
   - `AWS_ACCESS_KEY_ID`
   - `AWS_SECRET_ACCESS_KEY`
   - `AWS_REGION`

**GitHub workflow:**
```yaml
name: Deploy
on: [push]
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Deploy with Helm
        env:
          AWS_ACCESS_KEY_ID: ${{ secrets.AWS_ACCESS_KEY_ID }}
          AWS_SECRET_ACCESS_KEY: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
        run: |
          cd _infra/helm/
          helm upgrade similarity-search ./similarity-search \
            --set secrets.aws.accessKeyId="$AWS_ACCESS_KEY_ID" \
            --set secrets.aws.secretAccessKey="$AWS_SECRET_ACCESS_KEY" \
            --install
```

### GitLab CI

Store in GitLab CI/CD Variables:

1. Go to: Project → Settings → CI/CD → Variables
2. Add variables (masked):
   - `AWS_ACCESS_KEY_ID`
   - `AWS_SECRET_ACCESS_KEY`

**.gitlab-ci.yml:**
```yaml
deploy:
  script:
    - cd _infra/helm/
    - |
      helm upgrade similarity-search ./similarity-search \
        --set secrets.aws.accessKeyId="$AWS_ACCESS_KEY_ID" \
        --set secrets.aws.secretAccessKey="$AWS_SECRET_ACCESS_KEY" \
        --install
```

## Production Environments

### Option 1: Sealed Secrets (Recommended for GitOps)

Encrypt secrets so they can be committed to git:

```bash
# Install sealed-secrets controller
kubectl apply -f https://github.com/bitnami-labs/sealed-secrets/releases/download/v0.24.0/controller.yaml

# Create secret
cat > secret.yaml <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: similarity-search-secrets
  namespace: similarity-search
stringData:
  AWS_ACCESS_KEY_ID: "Myacesskey"
  AWS_SECRET_ACCESS_KEY: "mysecret"
EOF

# Seal it (creates encrypted version)
kubeseal --format=yaml < secret.yaml > sealed-secret.yaml

# Now you can commit sealed-secret.yaml to git!
git add sealed-secret.yaml
git commit -m "Add sealed secrets"

# Apply to cluster
kubectl apply -f sealed-secret.yaml
```

### Option 2: External Secrets Operator

Store secrets in AWS Secrets Manager:

```bash
# Store in AWS Secrets Manager
aws secretsmanager create-secret \
  --name similarity-search/aws-credentials \
  --secret-string '{"accessKeyId":"Myacesskey","secretAccessKey":"mysecret"}' \
  --region us-east-1

# Install External Secrets Operator
helm repo add external-secrets https://charts.external-secrets.io
helm install external-secrets external-secrets/external-secrets

# Create ExternalSecret
cat > external-secret.yaml <<EOF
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
  - secretKey: AWS_ACCESS_KEY_ID
    remoteRef:
      key: similarity-search/aws-credentials
      property: accessKeyId
  - secretKey: AWS_SECRET_ACCESS_KEY
    remoteRef:
      key: similarity-search/aws-credentials
      property: secretAccessKey
EOF

kubectl apply -f external-secret.yaml
```

### Option 3: HashiCorp Vault

```bash
# Store in Vault
vault kv put secret/similarity-search \
  aws_access_key_id="Myacesskey" \
  aws_secret_access_key="mysecret"

# Use Vault Agent to inject secrets
```

### Option 4: Manual kubectl secret

```bash
# Create secret directly in production cluster
kubectl create secret generic similarity-search-secrets \
  --namespace similarity-search \
  --from-literal=AWS_ACCESS_KEY_ID='Myacesskey' \
  --from-literal=AWS_SECRET_ACCESS_KEY='mysecret' \
  --from-literal=AWS_REGION='us-east-1'
```

## Verify Secrets

### Check Secret Exists
```bash
kubectl get secrets -n similarity-search
```

### Check Secret Contents (Base64 encoded)
```bash
kubectl get secret similarity-search-secrets -n similarity-search -o yaml
```

### Decode Secret (for debugging)
```bash
kubectl get secret similarity-search-secrets -n similarity-search \
  -o jsonpath='{.data.AWS_ACCESS_KEY_ID}' | base64 --decode
```

### Check Pod Has Secrets
```bash
# Check environment variables in pod
kubectl exec -n similarity-search deployment/similarity-search \
  -- env | grep AWS
```

## Testing S3 Access

### Test from Pod
```bash
# Exec into pod
kubectl exec -it -n similarity-search deployment/similarity-search -- /bin/bash

# Test AWS credentials
python3 -c "
import boto3
s3 = boto3.client('s3')
print('Buckets:', [b['Name'] for b in s3.list_buckets()['Buckets']])
"
```

### Test from Application
```bash
# Port forward
kubectl port-forward -n similarity-search svc/similarity-search 8000:80

# Upload image (should use S3 if configured)
curl -X POST http://localhost:8000/upload \
  -F "file=@test.jpg" \
  -F "category=test"

# Check logs
kubectl logs -n similarity-search -l app.kubernetes.io/name=similarity-search -f
```

## Current Configuration

Your credentials are configured in:
- **Local dev**: `_infra/helm/similarity-search/values-local.yaml` (not committed)
- **Protected by**: `_infra/.gitignore` and `_infra/helm/similarity-search/.helmignore`

## Quick Start Commands

```bash
# Deploy with your AWS credentials
cd _infra/helm/
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-dev.yaml \
  --values ./similarity-search/values-local.yaml \
  --install \
  --create-namespace

# Check it's working
kubectl get pods -n similarity-search
kubectl logs -n similarity-search -l app.kubernetes.io/name=similarity-search

# Test the application
kubectl port-forward -n similarity-search svc/similarity-search 8000:80
curl http://localhost:8000/health
```

## Security Checklist

- [x] AWS credentials stored in values-local.yaml
- [x] values-local.yaml added to .gitignore
- [x] values-local.yaml added to .helmignore
- [ ] Verify secrets not in git: `git status`
- [ ] Test deployment with secrets
- [ ] Consider sealed-secrets for production
- [ ] Rotate credentials regularly
- [ ] Use IAM roles instead of keys (when possible)

## Best Practices

1. **Development**: Use values-local.yaml (not committed)
2. **Staging**: Use CI/CD secrets or sealed-secrets
3. **Production**: Use External Secrets Operator or Vault
4. **Never**: Commit plain-text credentials to git
5. **Always**: Use different credentials per environment
6. **Rotate**: Change credentials every 90 days

## Troubleshooting

### Secret not found
```bash
kubectl get secrets -n similarity-search
# If missing, apply values-local.yaml again
```

### Pod can't access S3
```bash
# Check environment variables
kubectl exec -n similarity-search deployment/similarity-search -- env | grep AWS

# Check AWS CLI works
kubectl exec -n similarity-search deployment/similarity-search \
  -- aws s3 ls --region us-east-1
```

### Permission denied
- Check IAM permissions for your AWS access key
- Verify bucket name is correct
- Check bucket policy allows your credentials

---

## 🚀 Quick Deploy Now

```bash
cd _infra/helm/
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --values ./similarity-search/values-dev.yaml \
  --values ./similarity-search/values-local.yaml \
  --install \
  --create-namespace
```

Your AWS credentials are secure and ready to use! 🔐

