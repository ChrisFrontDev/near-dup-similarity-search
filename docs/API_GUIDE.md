# Complete API Guide

Comprehensive guide for all Near-Duplicate Similarity Search API endpoints.

> 💡 **Want visual flow diagrams?** Check out the [Architecture Overview](ARCHITECTURE.md) for detailed visual explanations of how each endpoint works internally!

## 📚 Table of Contents

- [Overview](#overview)
- [Health Check Endpoints](#health-check-endpoints)
- [Image Indexing Endpoints](#image-indexing-endpoints)
- [Search Endpoints](#search-endpoints)
- [Statistics & Monitoring](#statistics--monitoring)
- [Index Management](#index-management)
- [Model Management](#model-management)

## 📖 Related Documentation

- **[Architecture Overview](ARCHITECTURE.md)** - Visual flow diagrams & system architecture
- **[API Endpoints Reference](API_ENDPOINTS.md)** - Quick reference table
- **[S3 Indexing Guide](S3_INDEXING_GUIDE.md)** - Detailed S3 workflow

---

## Overview

**Base URL**: `http://localhost:8000`

**Authentication**: Not required (for development)

**Response Format**: JSON

**Supported Image Formats**: JPG, JPEG, PNG, BMP, TIFF, GIF, WEBP

---

## Health Check Endpoints

### GET `/health`

**Purpose**: Kubernetes liveness probe - checks if service is responding

**When to use**: 
- Kubernetes liveness probes
- Basic service availability check
- Load balancer health checks

**Parameters**: None

**Response**:
```json
{
  "status": "healthy"
}
```

**HTTP Status Codes**:
- `200` - Service is responding

**Example**:
```bash
curl http://localhost:8000/health
```

**Use in Kubernetes**:
```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  periodSeconds: 10
```

---

### GET `/health/ready`

**Purpose**: Kubernetes readiness probe - checks if service can handle traffic

**When to use**:
- Kubernetes readiness/startup probes
- Check if dependencies are available
- Verify system is fully initialized

**Parameters**: None

**Response (Ready)**:
```json
{
  "status": "ready"
}
```

**Response (Not Ready)**:
```json
{
  "status": "not_ready",
  "reason": "elasticsearch_unreachable"
}
```

**HTTP Status Codes**:
- `200` - Ready to serve traffic
- `503` - Not ready

**Possible Reasons**:
- `search_engine_not_initialized`
- `index_manager_not_initialized`
- `elasticsearch_unreachable`
- `elasticsearch_error`

**Example**:
```bash
curl -v http://localhost:8000/health/ready
```

---

### GET `/health/status`

**Purpose**: Comprehensive health check with detailed metrics

**When to use**:
- Monitoring dashboards
- Detailed diagnostics
- Troubleshooting issues
- Ops team health checks

**Parameters**: None

**Response**:
```json
{
  "status": "healthy",
  "timestamp": 1696234567.89,
  "version": "1.0.0",
  "engine_type": "ES_HNSW",
  "uses_hnsw": true,
  "performance_level": "MAXIMUM",
  "components": {
    "disk": {
      "status": "healthy",
      "total_gb": 500.0,
      "used_gb": 225.0,
      "free_gb": 275.0,
      "percent_used": 45.0
    },
    "memory": {
      "status": "healthy",
      "total_gb": 16.0,
      "available_gb": 8.5,
      "used_gb": 7.5,
      "percent_used": 47.0
    },
    "elasticsearch": {
      "status": "green",
      "cluster_name": "docker-cluster",
      "number_of_nodes": 1,
      "active_shards": 5
    },
    "index": {
      "status": "healthy",
      "exists": true,
      "document_count": 12543,
      "size_bytes": 3458945,
      "index_name": "image_embeddings"
    },
    "models": {
      "status": "healthy",
      "models_loaded": ["dinov2-base"],
      "total_dimension": 768,
      "device": "cuda"
    },
    "index_manager": {
      "status": "healthy",
      "current_index": "image_embeddings"
    }
  },
  "recommendations": [
    "✅ All systems operating normally."
  ]
}
```

**HTTP Status Codes**:
- `200` - Healthy or degraded
- `503` - Unhealthy

**Status Values**:
- `healthy` - All systems operational
- `degraded` - Some non-critical issues
- `unhealthy` - Critical failures

**Example**:
```bash
curl http://localhost:8000/health/status | jq
```

**Use in monitoring**:
```bash
# Check specific component
curl -s http://localhost:8000/health/status | jq '.components.elasticsearch'

# Get recommendations
curl -s http://localhost:8000/health/status | jq '.recommendations[]'
```

---

## Image Indexing Endpoints

### POST `/upload`

**Purpose**: Upload and index an image file (local development)

**When to use**:
- Development and testing
- Quick uploads from local machine
- Frontend file uploads

**Parameters**:
| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `file` | File | ✅ Yes | - | Image file to upload |
| `category` | String | No | "uploaded" | Image category |
| `check_for_duplicates` | Boolean | No | true | Check for duplicates before adding |
| `similarity_threshold` | Float | No | 0.85 | Duplicate detection threshold (0.0-1.0) |

**Response (Success)**:
```json
{
  "message": "Image uploaded and indexed successfully",
  "image_id": "abc123def456",
  "image_name": "my-photo.jpg",
  "category": "uploaded",
  "path": "/temp_uploads/uploaded/my-photo.jpg",
  "features_extracted": true,
  "duplicate_found": false
}
```

**Response (Duplicate Found)**:
```json
{
  "message": "Duplicate image detected - image NOT added to index",
  "duplicate_found": true,
  "duplicate_image_id": "existing123",
  "similarity_score": 0.96,
  "existing_category": "products"
}
```

**HTTP Status Codes**:
- `200` - Success (may include duplicate detection)
- `400` - Invalid file or parameters
- `413` - File too large
- `422` - Invalid image format or corrupt file
- `500` - Server error

**Example (curl)**:
```bash
# Basic upload
curl -X POST "http://localhost:8000/upload" \
  -F "file=@my-image.jpg"

# With category
curl -X POST "http://localhost:8000/upload" \
  -F "file=@product-photo.jpg" \
  -F "category=products"

# Skip duplicate check
curl -X POST "http://localhost:8000/upload" \
  -F "file=@image.jpg" \
  -F "check_for_duplicates=false"

# Custom threshold
curl -X POST "http://localhost:8000/upload" \
  -F "file=@image.jpg" \
  -F "similarity_threshold=0.90"
```

**Example (Python)**:
```python
import requests

# Upload image
with open('my-image.jpg', 'rb') as f:
    response = requests.post(
        'http://localhost:8000/upload',
        files={'file': f},
        data={
            'category': 'products',
            'check_for_duplicates': True,
            'similarity_threshold': 0.85
        }
    )

result = response.json()
print(f"Uploaded: {result['image_id']}")
```

**Example (JavaScript)**:
```javascript
const formData = new FormData();
formData.append('file', fileInput.files[0]);
formData.append('category', 'products');

const response = await fetch('/upload', {
    method: 'POST',
    body: formData
});

const result = await response.json();
console.log('Uploaded:', result);
```

---

### POST `/index-from-s3`

**Purpose**: Index an image from S3 URL (production workflow)

**When to use**:
- Production deployments
- Images already in S3
- Batch indexing from S3
- Cloud-native workflows

**Parameters**:
| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `s3_url` | String | ✅ Yes | - | S3 URL (s3://bucket/key or https://) |
| `category` | String | No | "s3_uploaded" | Image category |
| `check_for_duplicates` | Boolean | No | true | Check for duplicates |
| `similarity_threshold` | Float | No | 0.85 | Duplicate threshold |
| `metadata` | JSON | No | {} | Additional metadata |

**Supported URL Formats**:
- `s3://bucket/path/image.jpg`
- `https://bucket.s3.amazonaws.com/path/image.jpg`
- `https://bucket.s3.region.amazonaws.com/path/image.jpg`

**Response (Success)**:
```json
{
  "message": "Image indexed from S3 successfully",
  "image_id": "xyz789abc123",
  "s3_url": "s3://my-bucket/images/photo.jpg",
  "bucket": "my-bucket",
  "s3_key": "images/photo.jpg",
  "category": "products",
  "features_extracted": true,
  "duplicate_found": false,
  "metadata": {
    "width": 1920,
    "height": 1080,
    "format": "JPEG",
    "source": "s3"
  }
}
```

**HTTP Status Codes**:
- `200` - Success
- `400` - Invalid S3 URL format
- `403` - S3 access denied (check credentials)
- `404` - S3 object not found
- `413` - File too large
- `422` - Invalid image format
- `500` - Server error

**Example (curl)**:
```bash
# Basic S3 indexing
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=s3://my-bucket/images/photo.jpg" \
  -F "category=products"

# With custom metadata
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=s3://my-bucket/products/item123.jpg" \
  -F "category=products" \
  -F 'metadata={"product_id":"123","price":29.99}'

# HTTPS URL format
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=https://my-bucket.s3.amazonaws.com/photo.jpg"
```

**Example (Python)**:
```python
import requests

# Index from S3
response = requests.post(
    'http://localhost:8000/index-from-s3',
    data={
        's3_url': 's3://my-bucket/images/photo.jpg',
        'category': 'products',
        'metadata': '{"product_id":"123"}'
    }
)

result = response.json()
print(f"Indexed: {result['image_id']}")

# Batch indexing
s3_urls = [
    "s3://my-bucket/img1.jpg",
    "s3://my-bucket/img2.jpg",
    "s3://my-bucket/img3.jpg"
]

for url in s3_urls:
    response = requests.post(
        'http://localhost:8000/index-from-s3',
        data={'s3_url': url, 'category': 'batch'}
    )
    print(f"{url}: {response.status_code}")
```

**How It Works**:
1. Downloads image from S3 to temporary file
2. Extracts AI features (embeddings)
3. Stores S3 URL + features in Elasticsearch
4. Deletes temporary file
5. Image stays in S3 (not stored locally)

**See Also**: [S3 Indexing Guide](./S3_INDEXING_GUIDE.md)

---

## Search Endpoints

### POST `/search`

**Purpose**: Search for similar images using a query image

**When to use**:
- Find visually similar images
- Duplicate detection
- Reverse image search
- Product matching

**Parameters**:
| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `file` | File | ✅ Yes | - | Query image file |
| `k` | Integer | No | 10 | Number of results (null for unlimited) |
| `min_score` | Float | No | 0.7 | Minimum similarity (0.0-1.0) |
| `category_filter` | String | No | null | Filter by category |

**Response**:
```json
{
  "query_image": "query.jpg",
  "results": [
    {
      "image_id": "abc123",
      "image_name": "similar-image.jpg",
      "score": 0.95,
      "final_score": 0.95,
      "static_url": "/temp_uploads/products/similar-image.jpg",
      "metadata": {
        "category": "products",
        "width": 1920,
        "height": 1080,
        "indexed_at": "2024-10-02T10:30:00Z"
      }
    }
  ],
  "results_count": 1,
  "dataset_size": 10000,
  "search_method": "es_hnsw",
  "performance_optimized": true,
  "min_score": 0.7,
  "features_used": "multi-model"
}
```

**HTTP Status Codes**:
- `200` - Success (may return 0 results)
- `400` - Invalid parameters
- `422` - Invalid image file
- `500` - Server error

**Similarity Score**:
- `1.0` - Exact match (same image)
- `0.95-0.99` - Nearly identical
- `0.85-0.94` - Very similar
- `0.70-0.84` - Similar
- `< 0.70` - Different

**Example (curl)**:
```bash
# Basic search
curl -X POST "http://localhost:8000/search" \
  -F "file=@query-image.jpg"

# Top 20 results
curl -X POST "http://localhost:8000/search" \
  -F "file=@query.jpg" \
  -F "k=20"

# Minimum 80% similarity
curl -X POST "http://localhost:8000/search" \
  -F "file=@query.jpg" \
  -F "min_score=0.80"

# Filter by category
curl -X POST "http://localhost:8000/search" \
  -F "file=@query.jpg" \
  -F "category_filter=products"

# Unlimited results (all matches above threshold)
curl -X POST "http://localhost:8000/search" \
  -F "file=@query.jpg" \
  -F "min_score=0.90" \
  # k is null for unlimited

# Combined filters
curl -X POST "http://localhost:8000/search" \
  -F "file=@query.jpg" \
  -F "k=50" \
  -F "min_score=0.75" \
  -F "category_filter=products"
```

**Example (Python)**:
```python
import requests

# Search for similar images
with open('query-image.jpg', 'rb') as f:
    response = requests.post(
        'http://localhost:8000/search',
        files={'file': f},
        data={
            'k': 10,
            'min_score': 0.8,
            'category_filter': 'products'
        }
    )

results = response.json()
print(f"Found {results['results_count']} similar images")

for result in results['results']:
    print(f"  - {result['image_name']}: {result['score']:.2f}")
```

**Example (JavaScript)**:
```javascript
const formData = new FormData();
formData.append('file', queryImage);
formData.append('k', 10);
formData.append('min_score', 0.7);

const response = await fetch('/search', {
    method: 'POST',
    body: formData
});

const data = await response.json();
console.log(`Found ${data.results_count} matches`);
```

**Search Algorithm**:
- Uses ES HNSW (Hierarchical Navigable Small World)
- Cosine similarity on feature vectors
- Multi-model ensemble (DINOv2 + CLIP + SigLIP)
- Optimized for speed and accuracy

---

### GET `/duplicates`

**Purpose**: Find all duplicate images in the dataset

**When to use**:
- Dataset cleanup
- Remove duplicate images
- Find near-duplicates across entire index
- Quality control

**Parameters**:
| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `threshold` | Float | No | 0.95 | Similarity threshold for duplicates |
| `batch_size` | Integer | No | 100 | Batch processing size |
| `max_results` | Integer | No | null | Max duplicates per image |

**Response**:
```json
{
  "duplicates": [
    [
      {
        "image_id": "img1",
        "image_name": "photo1.jpg",
        "score": "base",
        "static_url": "/temp_uploads/photo1.jpg"
      },
      {
        "image_id": "img2",
        "image_name": "photo1_copy.jpg",
        "score": 0.98,
        "final_score": 0.98,
        "static_url": "/temp_uploads/photo1_copy.jpg"
      }
    ],
    [
      {
        "image_id": "img3",
        "image_name": "product.jpg",
        "score": "base"
      },
      {
        "image_id": "img4",
        "image_name": "product_duplicate.jpg",
        "score": 0.96
      }
    ]
  ],
  "duplicate_groups": 2,
  "total_duplicates": 4,
  "threshold": 0.95
}
```

**HTTP Status Codes**:
- `200` - Success (may return 0 duplicates)
- `400` - Invalid parameters
- `500` - Server error

**Example (curl)**:
```bash
# Find duplicates with default threshold (0.95)
curl "http://localhost:8000/duplicates"

# Custom threshold (more strict)
curl "http://localhost:8000/duplicates?threshold=0.98"

# More lenient threshold
curl "http://localhost:8000/duplicates?threshold=0.90"

# Limit results
curl "http://localhost:8000/duplicates?threshold=0.95&max_results=100"
```

**Example (Python)**:
```python
import requests

# Find duplicates
response = requests.get(
    'http://localhost:8000/duplicates',
    params={'threshold': 0.95}
)

data = response.json()
print(f"Found {data['duplicate_groups']} duplicate groups")

for group in data['duplicates']:
    print(f"\nDuplicate Group:")
    for img in group:
        print(f"  - {img['image_name']}: {img['score']}")
```

**Use Cases**:
- **Dataset Cleanup**: Remove duplicate uploads
- **Quality Control**: Verify unique images
- **Storage Optimization**: Delete duplicates to save space
- **Compliance**: Ensure no duplicate content

---

## Statistics & Monitoring

### GET `/stats`

**Purpose**: Get comprehensive system statistics

**When to use**:
- Dashboard metrics
- Performance monitoring
- Capacity planning
- System health overview

**Parameters**: None

**Response**:
```json
{
  "index_info": {
    "exists": true,
    "document_count": 12543,
    "size_in_bytes": 34589450,
    "index_name": "image_embeddings"
  },
  "quality_improvements": {
    "models_used": ["dinov2-base", "clip-base"],
    "feature_dimension": 1536,
    "fusion_method": "ensemble"
  },
  "feature_dimension": 1536,
  "device": "cuda",
  "elasticsearch_host": "localhost:9200",
  "elasticsearch_health": "green"
}
```

**HTTP Status Codes**:
- `200` - Success
- `500` - Server error

**Example (curl)**:
```bash
# Get statistics
curl http://localhost:8000/stats | jq

# Check document count
curl -s http://localhost:8000/stats | jq '.index_info.document_count'

# Check index size
curl -s http://localhost:8000/stats | jq '.index_info.size_in_bytes'
```

**Example (Python)**:
```python
import requests

response = requests.get('http://localhost:8000/stats')
stats = response.json()

print(f"Total Images: {stats['index_info']['document_count']}")
print(f"Index Size: {stats['index_info']['size_in_bytes'] / (1024**2):.1f} MB")
print(f"Models: {', '.join(stats['quality_improvements']['models_used'])}")
print(f"Device: {stats['device']}")
```

---

### POST `/clear-cache`

**Purpose**: Clear search results cache

**When to use**:
- After bulk indexing
- Memory management
- Testing/debugging
- Performance issues

**Parameters**: None

**Response**:
```json
{
  "message": "Search cache cleared successfully",
  "cache_size_before": 150,
  "cache_cleared": true
}
```

**HTTP Status Codes**:
- `200` - Success
- `500` - Server error

**Example (curl)**:
```bash
curl -X POST http://localhost:8000/clear-cache
```

**Example (Python)**:
```python
import requests

response = requests.post('http://localhost:8000/clear-cache')
result = response.json()
print(f"Cache cleared: {result['cache_size_before']} entries")
```

---

## Index Management

### GET `/indexes`

**Purpose**: List all available Elasticsearch indexes

**When to use**:
- View available indexes
- Check index status
- Compare configurations
- Index management UI

**Parameters**: None

**Response**:
```json
{
  "indexes": [
    {
      "name": "image_embeddings",
      "document_count": 12543,
      "size": "32.9MB",
      "health": "green",
      "is_current": true,
      "feature_dimension": 768,
      "model_configs": ["dinov2-base"],
      "fusion_method": "single",
      "model_summary": "DINOv2 Base (768D)",
      "model_details": [
        {
          "key": "dinov2-base",
          "feature_dim": 768,
          "description": "DINOv2 Base"
        }
      ]
    },
    {
      "name": "products_index",
      "document_count": 5432,
      "size": "18.5MB",
      "health": "green",
      "is_current": false,
      "feature_dimension": 1536,
      "model_configs": ["dinov2-base", "clip-base"],
      "fusion_method": "ensemble"
    }
  ],
  "current_index": "image_embeddings"
}
```

**HTTP Status Codes**:
- `200` - Success
- `500` - Server error

**Example (curl)**:
```bash
# List all indexes
curl http://localhost:8000/indexes | jq

# Get current index name
curl -s http://localhost:8000/indexes | jq '.current_index'

# Count indexes
curl -s http://localhost:8000/indexes | jq '.indexes | length'
```

**Example (Python)**:
```python
import requests

response = requests.get('http://localhost:8000/indexes')
data = response.json()

print(f"Current Index: {data['current_index']}")
print(f"\nAvailable Indexes:")

for idx in data['indexes']:
    status = "✅ CURRENT" if idx['is_current'] else ""
    print(f"  - {idx['name']}: {idx['document_count']} docs, {idx['size']} {status}")
```

---

### GET `/indexes/info`

**Purpose**: Get detailed information about current index

**When to use**:
- Check current index configuration
- Verify index settings
- Debugging

**Parameters**: None

**Response**:
```json
{
  "exists": true,
  "name": "image_embeddings",
  "document_count": 12543,
  "size_in_bytes": 34589450,
  "mapping": {
    "properties": {
      "features": {
        "type": "dense_vector",
        "dims": 768,
        "index": true,
        "similarity": "cosine"
      },
      "image_path": {"type": "keyword"},
      "category": {"type": "keyword"}
    }
  }
}
```

**HTTP Status Codes**:
- `200` - Success
- `404` - Index not found
- `500` - Server error

**Example (curl)**:
```bash
curl http://localhost:8000/indexes/info | jq
```

---

### POST `/indexes/create`

**Purpose**: Create a new Elasticsearch index with specific model configuration

**When to use**:
- Create specialized indexes
- Test different models
- Separate datasets
- Multi-tenant setups

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `index_name` | String | ✅ Yes | Index name (lowercase, no spaces) |
| `model_configs` | String | ✅ Yes | JSON array of model keys |
| `description` | String | No | Index description |

**Available Models**:
- `dinov2-base` (768D) - Balanced performance
- `dinov2-large` (1024D) - High quality
- `dinov2-giant` (1536D) - Maximum quality
- `clip-base` (768D) - Text-image understanding
- `siglip-so400m` (1152D) - Fine-grained similarity
- `eva02-large` (1024D) - Advanced vision

**Request Body**:
```bash
# Single model
model_configs='["dinov2-base"]'

# Multi-model ensemble
model_configs='["dinov2-base","clip-base"]'
```

**Response**:
```json
{
  "message": "Index 'products_index' created successfully",
  "index_name": "products_index",
  "model_configs": ["dinov2-base"],
  "feature_dimension": 768,
  "description": "Products index"
}
```

**HTTP Status Codes**:
- `200` - Success
- `400` - Invalid parameters or index exists
- `500` - Server error

**Example (curl)**:
```bash
# Single model index
curl -X POST "http://localhost:8000/indexes/create" \
  -F "index_name=products_index" \
  -F 'model_configs=["dinov2-base"]' \
  -F "description=Products similarity search"

# Multi-model ensemble
curl -X POST "http://localhost:8000/indexes/create" \
  -F "index_name=high_quality_index" \
  -F 'model_configs=["dinov2-base","clip-base","siglip-so400m"]' \
  -F "description=High quality multi-model index"
```

**Example (Python)**:
```python
import requests
import json

# Create index
response = requests.post(
    'http://localhost:8000/indexes/create',
    data={
        'index_name': 'products_index',
        'model_configs': json.dumps(['dinov2-base']),
        'description': 'Products index'
    }
)

result = response.json()
print(f"Created: {result['index_name']}")
```

**Index Naming Rules**:
- Must be lowercase
- Can contain letters, numbers, underscores
- Must start with a letter
- No spaces or special characters

---

### POST `/indexes/switch`

**Purpose**: Switch to a different index and reinitialize search engine

**When to use**:
- Switch between datasets
- Test different configurations
- A/B testing
- Multi-tenant routing

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `index_name` | String | ✅ Yes | Target index name |

**Response**:
```json
{
  "message": "Successfully switched to index: products_index",
  "previous_index": "image_embeddings",
  "current_index": "products_index",
  "document_count": 5432,
  "feature_dimension": 768
}
```

**HTTP Status Codes**:
- `200` - Success
- `400` - Invalid index name
- `404` - Index not found
- `500` - Server error

**Example (curl)**:
```bash
# Switch to different index
curl -X POST "http://localhost:8000/indexes/switch" \
  -F "index_name=products_index"
```

**Example (Python)**:
```python
import requests

# Switch index
response = requests.post(
    'http://localhost:8000/indexes/switch',
    data={'index_name': 'products_index'}
)

result = response.json()
print(f"Switched from {result['previous_index']} to {result['current_index']}")
```

**Note**: Switching indexes:
- Reinitializes the search engine
- Reloads models if configuration changed
- Clears search cache
- May take a few seconds

---

### DELETE `/indexes/{index_name}`

**Purpose**: Delete an Elasticsearch index

**When to use**:
- Remove old indexes
- Clean up test indexes
- Free disk space
- Index management

**Parameters**:
| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `index_name` | String | ✅ Yes | Index to delete (in path) |
| `confirm` | Boolean | ✅ Yes | Must be `true` (query param) |

**Response**:
```json
{
  "message": "Index 'old_index' deleted successfully",
  "index_name": "old_index"
}
```

**HTTP Status Codes**:
- `200` - Success
- `400` - Confirmation not provided or cannot delete current index
- `404` - Index not found
- `500` - Server error

**Example (curl)**:
```bash
# Delete index (requires confirmation)
curl -X DELETE "http://localhost:8000/indexes/old_index?confirm=true"

# Without confirmation (fails)
curl -X DELETE "http://localhost:8000/indexes/old_index"
# Error: "Deletion not confirmed"
```

**Example (Python)**:
```python
import requests

# Delete index
response = requests.delete(
    'http://localhost:8000/indexes/old_index',
    params={'confirm': True}
)

result = response.json()
print(f"Deleted: {result['index_name']}")
```

**Safety Checks**:
- ⚠️ Cannot delete current/active index
- ⚠️ Requires explicit confirmation
- ⚠️ Operation is irreversible
- ⚠️ All data will be permanently lost

---

## Model Management

### GET `/models`

**Purpose**: List all available ML models and their configurations

**When to use**:
- Check available models
- View model specifications
- Plan index creation
- Model selection UI

**Parameters**: None

**Response**:
```json
{
  "available_models": [
    "dinov2-base",
    "dinov2-large",
    "dinov2-giant",
    "clip-base",
    "siglip-so400m",
    "eva02-large"
  ],
  "dimension_groups": {
    "768": [
      {
        "key": "dinov2-base",
        "feature_dim": 768,
        "type": "vision",
        "description": "DINOv2 Base (768D) - Balanced performance"
      },
      {
        "key": "clip-base",
        "feature_dim": 768,
        "type": "multimodal",
        "description": "CLIP Base (768D) - Text-image understanding"
      }
    ],
    "1024": [
      {
        "key": "dinov2-large",
        "feature_dim": 1024,
        "type": "vision",
        "description": "DINOv2 Large (1024D) - High quality"
      },
      {
        "key": "eva02-large",
        "feature_dim": 1024,
        "type": "vision",
        "description": "EVA-02 Large (1024D) - Advanced vision"
      }
    ],
    "1152": [
      {
        "key": "siglip-so400m",
        "feature_dim": 1152,
        "type": "multimodal",
        "description": "SigLIP SO400M (1152D) - Fine-grained"
      }
    ],
    "1536": [
      {
        "key": "dinov2-giant",
        "feature_dim": 1536,
        "type": "vision",
        "description": "DINOv2 Giant (1536D) - Maximum quality"
      }
    ]
  },
  "available_dimensions": [768, 1024, 1152, 1536],
  "total_models": 6
}
```

**HTTP Status Codes**:
- `200` - Success
- `500` - Server error

**Example (curl)**:
```bash
# List all models
curl http://localhost:8000/models | jq

# Get models by dimension
curl -s http://localhost:8000/models | jq '.dimension_groups["768"]'

# Count models
curl -s http://localhost:8000/models | jq '.total_models'
```

**Example (Python)**:
```python
import requests

response = requests.get('http://localhost:8000/models')
models = response.json()

print("Available Models:")
for key in models['available_models']:
    print(f"  - {key}")

print("\nBy Dimension:")
for dim, models_list in models['dimension_groups'].items():
    print(f"\n{dim}D Models:")
    for model in models_list:
        print(f"  - {model['key']}: {model['description']}")
```

**Model Types**:
- **Vision**: Image-only models (DINOv2, EVA-02)
- **Multimodal**: Text+image models (CLIP, SigLIP)

**Model Selection Guide**:
- **Speed**: DINOv2 Base (768D)
- **Quality**: DINOv2 Giant (1536D)
- **Balance**: DINOv2 Large (1024D)
- **Text search**: CLIP Base (768D)
- **Fine details**: SigLIP (1152D)
- **Multi-model**: Combine 2-3 models for best results

---

## Error Codes Reference

| Status Code | Meaning | Common Causes |
|-------------|---------|---------------|
| `200` | Success | - |
| `400` | Bad Request | Invalid parameters, malformed request |
| `403` | Forbidden | S3 access denied, insufficient permissions |
| `404` | Not Found | Index not found, S3 object not found |
| `413` | Payload Too Large | File exceeds size limit |
| `422` | Unprocessable Entity | Invalid image format, corrupt file |
| `500` | Internal Server Error | Server error, Elasticsearch down |
| `503` | Service Unavailable | Dependencies not ready (health checks) |

---

## Rate Limiting

Currently no rate limiting implemented. For production:
- Consider adding rate limiting middleware
- Use API gateways (Kong, AWS API Gateway)
- Implement per-IP or per-user limits

---

## Best Practices

### Image Upload
✅ **DO**:
- Use S3 indexing for production
- Check for duplicates before indexing
- Use appropriate categories
- Compress images before upload

❌ **DON'T**:
- Upload extremely large files (> 50MB)
- Skip duplicate checking in production
- Use special characters in filenames

### Search
✅ **DO**:
- Use appropriate similarity thresholds
- Filter by category when possible
- Limit results with `k` parameter
- Use min_score to filter low-quality matches

❌ **DON'T**:
- Request unlimited results without min_score
- Search with very low thresholds (< 0.5)
- Skip error handling

### Index Management
✅ **DO**:
- Create separate indexes for different use cases
- Use descriptive index names
- Test new indexes before production
- Monitor index size and performance

❌ **DON'T**:
- Delete indexes without backups
- Constantly switch indexes
- Create too many indexes

---

## Postman Collection

Import this collection to test all endpoints:

```json
{
  "info": {
    "name": "Similarity Search API",
    "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
  },
  "item": [
    {
      "name": "Health Check",
      "request": {
        "method": "GET",
        "url": "http://localhost:8000/health"
      }
    },
    {
      "name": "Upload Image",
      "request": {
        "method": "POST",
        "url": "http://localhost:8000/upload",
        "body": {
          "mode": "formdata",
          "formdata": [
            {"key": "file", "type": "file"},
            {"key": "category", "value": "test"}
          ]
        }
      }
    },
    {
      "name": "Search",
      "request": {
        "method": "POST",
        "url": "http://localhost:8000/search",
        "body": {
          "mode": "formdata",
          "formdata": [
            {"key": "file", "type": "file"},
            {"key": "k", "value": "10"},
            {"key": "min_score", "value": "0.7"}
          ]
        }
      }
    }
  ]
}
```

---

## Quick Reference

### Most Common Endpoints

```bash
# Health check
curl http://localhost:8000/health

# Upload image
curl -X POST http://localhost:8000/upload -F "file=@image.jpg"

# Search
curl -X POST http://localhost:8000/search -F "file=@query.jpg" -F "k=10"

# Get stats
curl http://localhost:8000/stats

# List indexes
curl http://localhost:8000/indexes
```

---

## Related Documentation

- [S3 Indexing Guide](./S3_INDEXING_GUIDE.md) - Detailed S3 workflow
- [Health Checks Guide](./HEALTH_CHECKS.md) - Health endpoint details
- [Kubernetes Deployment](./KUBERNETES.md) - Production deployment
- [Helm Deployment](./HELM_DEPLOYMENT.md) - Helm chart usage
- [Quick Reference](./QUICK_REFERENCE.md) - Command cheat sheet

---

**Need help?** Check the [main README](../README.md) or [file an issue](https://github.com/yourorg/similarity-search/issues)! 🚀

