#!/bin/bash
# Quick deployment script for local development with AWS credentials
# This uses values-local.yaml which contains your AWS credentials

set -e

echo "🚀 Deploying Similarity Search with your AWS credentials..."

# Check if values-local.yaml exists
if [ ! -f "./similarity-search/values-local.yaml" ]; then
    echo "❌ Error: values-local.yaml not found!"
    echo "Please create it with your AWS credentials:"
    echo ""
    echo "cat > ./similarity-search/values-local.yaml <<EOF"
    echo "config:"
    echo "  s3:"
    echo "    enabled: true"
    echo "    region: \"us-east-1\""
    echo "    bucketName: \"your-bucket-name\""
    echo ""
    echo "secrets:"
    echo "  aws:"
    echo "    accessKeyId: \"your-access-key\""
    echo "    secretAccessKey: \"your-secret-key\""
    echo "EOF"
    exit 1
fi

# Deploy with Helm
echo "📦 Installing/upgrading with Helm..."
helm upgrade similarity-search ./similarity-search \
  --namespace similarity-search \
  --create-namespace \
  --values ./similarity-search/values-dev.yaml \
  --values ./similarity-search/values-local.yaml \
  --install \
  --wait \
  --timeout 5m

echo ""
echo "✅ Deployment complete!"
echo ""
echo "📊 Check status:"
echo "kubectl get pods -n similarity-search"
echo ""
echo "📝 View logs:"
echo "kubectl logs -n similarity-search -l app.kubernetes.io/name=similarity-search -f"
echo ""
echo "🔗 Access the application:"
echo "kubectl port-forward -n similarity-search svc/similarity-search 8000:80"
echo "Then visit: http://localhost:8000"
echo ""
echo "🧪 Test AWS credentials:"
echo "kubectl exec -n similarity-search deployment/similarity-search -- env | grep AWS"

