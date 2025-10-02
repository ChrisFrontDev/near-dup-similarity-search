# API Endpoints Quick Reference

Quick reference table for all API endpoints.

## 📖 Related Documentation

- **[API Guide](API_GUIDE.md)** - Complete guide with examples for each endpoint
- **[Architecture Overview](ARCHITECTURE.md)** - Visual flow diagrams & system architecture
- **[S3 Indexing Guide](S3_INDEXING_GUIDE.md)** - Detailed S3 workflow

## Endpoints Overview

| Endpoint | Method | Purpose | Auth Required |
|----------|--------|---------|---------------|
| [`/`](#homepage) | GET | Serve frontend | ❌ No |
| [`/health`](#health-liveness) | GET | Liveness probe | ❌ No |
| [`/health/ready`](#health-readiness) | GET | Readiness probe | ❌ No |
| [`/health/status`](#health-detailed) | GET | Detailed health | ❌ No |
| [`/upload`](#upload) | POST | Upload & index image | ❌ No |
| [`/index-from-s3`](#s3-indexing) | POST | Index from S3 | ❌ No |
| [`/search`](#search) | POST | Search similar images | ❌ No |
| [`/duplicates`](#duplicates) | GET | Find duplicates | ❌ No |
| [`/stats`](#statistics) | GET | System statistics | ❌ No |
| [`/clear-cache`](#clear-cache) | POST | Clear cache | ❌ No |
| [`/models`](#list-models) | GET | List available models | ❌ No |
| [`/indexes`](#list-indexes) | GET | List indexes | ❌ No |
| [`/indexes/info`](#index-info) | GET | Current index info | ❌ No |
| [`/indexes/create`](#create-index) | POST | Create new index | ❌ No |
| [`/indexes/switch`](#switch-index) | POST | Switch active index | ❌ No |
| [`/indexes/{name}`](#delete-index) | DELETE | Delete index | ❌ No |

## Quick Examples

### Homepage
```bash
curl http://localhost:8000/
```

### Health (Liveness)
```bash
curl http://localhost:8000/health
# {"status":"healthy"}
```

### Health (Readiness)
```bash
curl http://localhost:8000/health/ready
# {"status":"ready"} or {"status":"not_ready","reason":"..."}
```

### Health (Detailed)
```bash
curl http://localhost:8000/health/status | jq
```

### Upload
```bash
curl -X POST http://localhost:8000/upload \
  -F "file=@image.jpg" \
  -F "category=products"
```

### S3 Indexing
```bash
curl -X POST http://localhost:8000/index-from-s3 \
  -F "s3_url=s3://bucket/image.jpg" \
  -F "category=products"
```

### Search
```bash
curl -X POST http://localhost:8000/search \
  -F "file=@query.jpg" \
  -F "k=10" \
  -F "min_score=0.7"
```

### Duplicates
```bash
curl "http://localhost:8000/duplicates?threshold=0.95"
```

### Statistics
```bash
curl http://localhost:8000/stats | jq
```

### Clear Cache
```bash
curl -X POST http://localhost:8000/clear-cache
```

### List Models
```bash
curl http://localhost:8000/models | jq
```

### List Indexes
```bash
curl http://localhost:8000/indexes | jq
```

### Index Info
```bash
curl http://localhost:8000/indexes/info | jq
```

### Create Index
```bash
curl -X POST http://localhost:8000/indexes/create \
  -F "index_name=my_index" \
  -F 'model_configs=["dinov2-base"]'
```

### Switch Index
```bash
curl -X POST http://localhost:8000/indexes/switch \
  -F "index_name=my_index"
```

### Delete Index
```bash
curl -X DELETE "http://localhost:8000/indexes/my_index?confirm=true"
```

## Common Workflows

### Initial Setup
```bash
# 1. Check health
curl http://localhost:8000/health

# 2. Check available models
curl http://localhost:8000/models | jq '.available_models'

# 3. Get current stats
curl http://localhost:8000/stats | jq
```

### Upload & Search
```bash
# 1. Upload image
curl -X POST http://localhost:8000/upload \
  -F "file=@product.jpg" \
  -F "category=products"

# 2. Search for similar
curl -X POST http://localhost:8000/search \
  -F "file=@query.jpg" \
  -F "k=5"
```

### S3 Workflow
```bash
# 1. Upload to S3 (your code)
aws s3 cp image.jpg s3://my-bucket/images/

# 2. Index from S3
curl -X POST http://localhost:8000/index-from-s3 \
  -F "s3_url=s3://my-bucket/images/image.jpg"

# 3. Search
curl -X POST http://localhost:8000/search \
  -F "file=@query.jpg"
```

### Index Management
```bash
# 1. List indexes
curl http://localhost:8000/indexes | jq '.indexes[].name'

# 2. Create new index
curl -X POST http://localhost:8000/indexes/create \
  -F "index_name=products" \
  -F 'model_configs=["dinov2-base","clip-base"]'

# 3. Switch to it
curl -X POST http://localhost:8000/indexes/switch \
  -F "index_name=products"

# 4. Verify
curl http://localhost:8000/indexes | jq '.current_index'
```

### Cleanup
```bash
# 1. Find duplicates
curl "http://localhost:8000/duplicates?threshold=0.95" | jq

# 2. Clear cache
curl -X POST http://localhost:8000/clear-cache

# 3. Delete old index
curl -X DELETE "http://localhost:8000/indexes/old_index?confirm=true"
```

## Response Codes

| Code | Meaning | Action |
|------|---------|--------|
| 200 | Success | ✅ Request succeeded |
| 400 | Bad Request | ❌ Check parameters |
| 403 | Forbidden | ❌ Check S3 credentials |
| 404 | Not Found | ❌ Resource doesn't exist |
| 413 | Too Large | ❌ File exceeds limit |
| 422 | Invalid | ❌ Invalid image format |
| 500 | Server Error | ❌ Check logs |
| 503 | Unavailable | ⏳ Wait or check health |

## Parameter Reference

### Upload & S3 Indexing
- `file` - Image file (required for /upload)
- `s3_url` - S3 URL (required for /index-from-s3)
- `category` - Category name (optional, default varies)
- `check_for_duplicates` - Boolean (default: true)
- `similarity_threshold` - Float 0.0-1.0 (default: 0.85)
- `metadata` - JSON object (optional)

### Search
- `file` - Query image (required)
- `k` - Max results (optional, default: 10, null for unlimited)
- `min_score` - Minimum similarity 0.0-1.0 (default: 0.7)
- `category_filter` - Category to filter (optional)

### Duplicates
- `threshold` - Similarity threshold (default: 0.95)
- `batch_size` - Processing batch size (default: 100)
- `max_results` - Max duplicates per image (optional)

### Index Management
- `index_name` - Index name (required)
- `model_configs` - JSON array of models (required for create)
- `description` - Description text (optional)
- `confirm` - Boolean confirmation (required for delete)

## Model Keys

Available for index creation:
- `dinov2-base` - 768D, balanced
- `dinov2-large` - 1024D, high quality
- `dinov2-giant` - 1536D, maximum quality
- `clip-base` - 768D, text+image
- `siglip-so400m` - 1152D, fine-grained
- `eva02-large` - 1024D, advanced

## Similarity Scores

| Range | Meaning | Use Case |
|-------|---------|----------|
| 1.00 | Exact match | Same image |
| 0.95-0.99 | Nearly identical | Duplicates, minor edits |
| 0.85-0.94 | Very similar | Near-duplicates |
| 0.70-0.84 | Similar | Related images |
| < 0.70 | Different | Not similar |

## Testing Commands

```bash
# Test all health endpoints
curl http://localhost:8000/health
curl http://localhost:8000/health/ready
curl http://localhost:8000/health/status

# Test image workflow
TEST_IMG="test.jpg"
curl -X POST http://localhost:8000/upload -F "file=@$TEST_IMG"
curl -X POST http://localhost:8000/search -F "file=@$TEST_IMG" -F "k=5"

# Test stats
curl http://localhost:8000/stats | jq '.index_info.document_count'

# Test models
curl http://localhost:8000/models | jq '.available_models'

# Test indexes
curl http://localhost:8000/indexes | jq '.indexes | length'
```

## Python Client Example

```python
import requests

class SimilaritySearchClient:
    def __init__(self, base_url="http://localhost:8000"):
        self.base_url = base_url
    
    def upload(self, filepath, category="uploaded"):
        with open(filepath, 'rb') as f:
            response = requests.post(
                f"{self.base_url}/upload",
                files={'file': f},
                data={'category': category}
            )
        return response.json()
    
    def search(self, filepath, k=10, min_score=0.7):
        with open(filepath, 'rb') as f:
            response = requests.post(
                f"{self.base_url}/search",
                files={'file': f},
                data={'k': k, 'min_score': min_score}
            )
        return response.json()
    
    def stats(self):
        response = requests.get(f"{self.base_url}/stats")
        return response.json()
    
    def health(self):
        response = requests.get(f"{self.base_url}/health")
        return response.json()

# Usage
client = SimilaritySearchClient()
print(client.health())
result = client.upload("image.jpg", category="products")
results = client.search("query.jpg", k=5)
```

## Documentation

📖 **Full Documentation**: [API_GUIDE.md](./API_GUIDE.md)

📖 **Other Guides**:
- [S3 Indexing](./S3_INDEXING_GUIDE.md)
- [Health Checks](./HEALTH_CHECKS.md)
- [Kubernetes](./KUBERNETES.md)
- [Helm Deployment](./HELM_DEPLOYMENT.md)
- [Quick Reference](./QUICK_REFERENCE.md)

---

**Need more details?** Check the [Complete API Guide](./API_GUIDE.md) 📚

