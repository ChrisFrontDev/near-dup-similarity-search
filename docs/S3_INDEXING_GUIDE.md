# S3 Indexing Guide

## 🎯 How S3 Indexing Works

Your application supports **two workflows** for indexing images:

1. **Local Upload** (`/upload`) - Stores files locally (development)
2. **S3 Indexing** (`/index-from-s3`) - References files in S3 (production) ⭐

## 📊 Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     S3 Indexing Workflow                     │
└─────────────────────────────────────────────────────────────┘

Step 1: Upload to S3 (Your responsibility)
┌────────────┐
│ Your Image │──────▶ AWS S3 Bucket
└────────────┘       s3://my-bucket/images/photo.jpg


Step 2: Index from S3 (Application handles this)
┌─────────────────────────────────────────────────────────────┐
│  POST /index-from-s3                                        │
│  s3_url=s3://my-bucket/images/photo.jpg                     │
└─────────────────────────────────────────────────────────────┘
                     │
                     ├─▶ 1. Download to temp file
                     │
                     ├─▶ 2. Extract AI features (embeddings)
                     │      Using DINOv2/CLIP/SigLIP models
                     │
                     ├─▶ 3. Store in Elasticsearch:
                     │      • S3 URL (s3://...)
                     │      • Feature vectors
                     │      • Metadata
                     │
                     └─▶ 4. Delete temp file
                            (Image NOT stored locally!)


Step 3: Search
┌────────────┐
│Query Image │──────▶ Extract Features ──────▶ Search in ES
└────────────┘                                 (Compares vectors)
                                                      │
                                                      ├─▶ Similar images found
                                                      │   (Returns S3 URLs)
                                                      │
                                                      └─▶ Frontend displays
                                                          (Downloads from S3)
```

## 🔑 Key Concepts

### What Gets Stored Where

| Data | Local Storage | S3 | Elasticsearch |
|------|---------------|-----|---------------|
| **Original Image** | ❌ No | ✅ Yes | ❌ No |
| **Feature Vectors** | ❌ No | ❌ No | ✅ Yes |
| **S3 URL** | ❌ No | - | ✅ Yes |
| **Metadata** | ❌ No | Optional | ✅ Yes |

### Storage Breakdown

**S3 (Your bucket)**:
```
s3://my-bucket/
  ├── products/
  │   ├── product1.jpg    ← Original images stored here
  │   ├── product2.jpg
  │   └── product3.jpg
  └── uploads/
      └── user_image.jpg
```

**Elasticsearch (Index)**:
```json
{
  "_id": "abc123",
  "_source": {
    "image_path": "s3://my-bucket/products/product1.jpg",
    "s3_url": "s3://my-bucket/products/product1.jpg",
    "bucket": "my-bucket",
    "s3_key": "products/product1.jpg",
    "features": [0.123, -0.456, ...],  // 768D vector
    "category": "products",
    "source": "s3",
    "width": 1920,
    "height": 1080,
    "indexed_at": "2024-10-02T10:30:00Z"
  }
}
```

**Local Storage (Temporary only)**:
```
/tmp/
  └── s3_download_xyz123.jpg  ← Downloaded, processed, then deleted
```

## 🚀 How to Use

### Step 1: Upload Images to S3

First, upload your images to your S3 bucket:

```bash
# Using AWS CLI
aws s3 cp my-image.jpg s3://my-bucket/images/my-image.jpg

# Or upload multiple
aws s3 sync ./local-images/ s3://my-bucket/images/

# Or use boto3 in Python
import boto3
s3 = boto3.client('s3')
s3.upload_file('my-image.jpg', 'my-bucket', 'images/my-image.jpg')
```

### Step 2: Index from S3

Tell your application to index the S3 image:

#### Via API (curl)

```bash
# Index a single image
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=s3://my-bucket/images/my-image.jpg" \
  -F "category=products"

# With additional metadata
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=s3://my-bucket/images/product123.jpg" \
  -F "category=products" \
  -F 'metadata={"product_id":"123","price":29.99}'
```

#### Via Python Script

```python
import requests

# Index a single image
response = requests.post(
    "http://localhost:8000/index-from-s3",
    data={
        "s3_url": "s3://my-bucket/images/my-image.jpg",
        "category": "products",
        "check_for_duplicates": True,
        "similarity_threshold": 0.85
    }
)
print(response.json())

# Index multiple images
s3_images = [
    "s3://my-bucket/images/img1.jpg",
    "s3://my-bucket/images/img2.jpg",
    "s3://my-bucket/images/img3.jpg",
]

for s3_url in s3_images:
    response = requests.post(
        "http://localhost:8000/index-from-s3",
        data={"s3_url": s3_url, "category": "products"}
    )
    print(f"Indexed: {s3_url} - {response.status_code}")
```

#### Via Frontend

Create a UI component to index from S3:

```javascript
async function indexFromS3() {
    const s3Url = document.getElementById('s3UrlInput').value;
    
    const formData = new FormData();
    formData.append('s3_url', s3Url);
    formData.append('category', 'products');
    
    const response = await fetch('/index-from-s3', {
        method: 'POST',
        body: formData
    });
    
    const result = await response.json();
    console.log('Indexed:', result);
}
```

### Step 3: Search

Search works the same - just upload a query image:

```bash
curl -X POST "http://localhost:8000/search" \
  -F "file=@query-image.jpg" \
  -F "k=10" \
  -F "min_score=0.7"

# Response includes S3 URLs
{
  "results": [
    {
      "image_name": "product1.jpg",
      "score": 0.95,
      "static_url": "s3://my-bucket/products/product1.jpg",
      "metadata": {
        "category": "products",
        "s3_url": "s3://my-bucket/products/product1.jpg"
      }
    }
  ]
}
```

## 📝 Supported URL Formats

Your application supports multiple S3 URL formats:

```python
# ✅ S3 protocol (preferred)
s3://my-bucket/path/to/image.jpg

# ✅ HTTPS URLs
https://my-bucket.s3.amazonaws.com/path/to/image.jpg
https://my-bucket.s3.us-east-1.amazonaws.com/path/to/image.jpg
https://s3.amazonaws.com/my-bucket/path/to/image.jpg

# ✅ S3-compatible (MinIO, etc.)
https://minio.example.com/my-bucket/path/to/image.jpg
```

## 🔄 The Complete Workflow

### Detailed Step-by-Step

**1. Client uploads to S3:**
```python
# Your code (outside the application)
import boto3
s3 = boto3.client('s3')
s3.upload_file('product.jpg', 'my-bucket', 'products/product123.jpg')
```

**2. Application receives index request:**
```python
# POST /index-from-s3
{
  "s3_url": "s3://my-bucket/products/product123.jpg",
  "category": "products"
}
```

**3. Application downloads temporarily:**
```python
# Inside the application (src/s3_utils.py)
def download_from_s3(s3_url: str) -> Path:
    # Download to temp file
    temp_file = Path(tempfile.gettempdir()) / f"s3_download_{uuid4()}.jpg"
    s3.download_file(bucket, key, str(temp_file))
    return temp_file
```

**4. Extract features:**
```python
# Inside the application (src/main.py)
features = search_engine.feature_extractor.extract_features(str(local_temp_file))
# Returns: numpy array [768] for DINOv2-base
```

**5. Store in Elasticsearch:**
```python
# Inside the application
document = {
    "image_path": s3_url,  # S3 URL, not local path!
    "features": features.tolist(),
    "s3_url": s3_url,
    "bucket": "my-bucket",
    "s3_key": "products/product123.jpg",
    "category": "products",
    "source": "s3"
}
es.index(index="image_embeddings", document=document)
```

**6. Clean up:**
```python
# Delete temp file
local_temp_file.unlink()
```

## 🎛️ Configuration

### Set AWS Credentials

Your Helm chart already has AWS credentials configured:

```yaml
# values-local.yaml
secrets:
  aws:
    accessKeyId: "Myacesskey"
    secretAccessKey: "mysecret"

config:
  s3:
    enabled: true
    region: "us-east-1"
    bucketName: "my-bucket"
```

### Environment Variables

The application uses these environment variables:

```bash
AWS_ACCESS_KEY_ID=Myacesskey
AWS_SECRET_ACCESS_KEY=mysecret
AWS_DEFAULT_REGION=us-east-1
S3_BUCKET_NAME=my-bucket
```

## 📊 Batch Indexing from S3

### Index All Images in S3 Bucket

Create a script to index all images from your S3 bucket:

```python
#!/usr/bin/env python3
"""Index all images from S3 bucket"""
import boto3
import requests
from tqdm import tqdm

S3_BUCKET = "my-bucket"
API_URL = "http://localhost:8000/index-from-s3"
CATEGORY = "products"

def list_s3_images(bucket):
    """List all images in S3 bucket"""
    s3 = boto3.client('s3')
    paginator = s3.get_paginator('list_objects_v2')
    
    images = []
    for page in paginator.paginate(Bucket=bucket):
        if 'Contents' in page:
            for obj in page['Contents']:
                key = obj['Key']
                if key.lower().endswith(('.jpg', '.jpeg', '.png')):
                    images.append(f"s3://{bucket}/{key}")
    
    return images

def index_image(s3_url):
    """Index a single image"""
    response = requests.post(
        API_URL,
        data={
            "s3_url": s3_url,
            "category": CATEGORY,
            "check_for_duplicates": True
        }
    )
    return response.json()

# Main execution
print(f"📦 Listing images from s3://{S3_BUCKET}/...")
images = list_s3_images(S3_BUCKET)
print(f"Found {len(images)} images")

print("\n🚀 Indexing images...")
for s3_url in tqdm(images):
    try:
        result = index_image(s3_url)
        if result.get('duplicate_found'):
            print(f"⏭️  Skipped (duplicate): {s3_url}")
        else:
            print(f"✅ Indexed: {s3_url}")
    except Exception as e:
        print(f"❌ Error: {s3_url} - {e}")

print("\n✨ Indexing complete!")
```

Run it:
```bash
python scripts/index_from_s3.py
```

## 🔍 Search Results with S3

When you search, results include S3 URLs:

```json
{
  "results": [
    {
      "image_id": "abc123",
      "image_name": "product1.jpg",
      "score": 0.95,
      "static_url": "s3://my-bucket/products/product1.jpg",
      "metadata": {
        "category": "products",
        "s3_url": "s3://my-bucket/products/product1.jpg",
        "bucket": "my-bucket",
        "s3_key": "products/product1.jpg",
        "source": "s3"
      }
    }
  ],
  "search_method": "es_hnsw",
  "results_count": 1,
  "dataset_size": 1000
}
```

## 🖼️ Displaying S3 Images in Frontend

### Option 1: Pre-signed URLs

Generate temporary URLs for secure access:

```python
import boto3
from botocore.config import Config

s3 = boto3.client('s3', config=Config(signature_version='s3v4'))

def get_presigned_url(s3_url, expiration=3600):
    """Generate pre-signed URL for S3 object"""
    # Parse s3://bucket/key
    parts = s3_url.replace('s3://', '').split('/', 1)
    bucket, key = parts[0], parts[1]
    
    url = s3.generate_presigned_url(
        'get_object',
        Params={'Bucket': bucket, 'Key': key},
        ExpiresIn=expiration
    )
    return url
```

### Option 2: Public Bucket (If appropriate)

Make bucket public and use HTTPS URLs:
```javascript
// Convert s3:// to https://
const s3Url = "s3://my-bucket/products/product1.jpg";
const httpsUrl = s3Url
    .replace('s3://', 'https://s3.amazonaws.com/')
    .replace('//', '.s3.amazonaws.com/');
```

### Option 3: CloudFront (Recommended for production)

Serve images through CloudFront CDN for better performance.

## 🎯 Advantages of S3 Indexing

| Feature | Local Storage | S3 Storage |
|---------|---------------|------------|
| **Scalability** | Limited by disk | ✅ Unlimited |
| **Cost** | Disk cost | ✅ Pay per use |
| **Durability** | Single point of failure | ✅ 99.999999999% |
| **Availability** | Server dependent | ✅ Global CDN |
| **Backup** | Manual | ✅ Automatic |
| **Multi-region** | Complex | ✅ Built-in |
| **Speed** | Fast (local) | ⚡ Fast (CDN) |

## 🚨 Important Notes

1. **Images NOT Stored Locally**
   - Only temporary download for feature extraction
   - Temp files deleted immediately
   - Saves local disk space

2. **S3 URL is the Source of Truth**
   - Elasticsearch stores S3 URL, not local path
   - Frontend fetches from S3, not local server

3. **AWS Credentials Required**
   - Application needs S3 read access
   - Configure via environment variables or IAM roles

4. **Batch Processing**
   - For large datasets, index in batches
   - Consider rate limiting on S3 downloads

## 🧪 Testing

```bash
# 1. Upload to S3
aws s3 cp test.jpg s3://my-bucket/test/test.jpg

# 2. Index from S3
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=s3://my-bucket/test/test.jpg" \
  -F "category=test"

# 3. Search
curl -X POST "http://localhost:8000/search" \
  -F "file=@test.jpg" \
  -F "k=5"

# 4. Verify in Elasticsearch
curl "http://localhost:9200/image_embeddings/_search?q=category:test&pretty"
```

## 📚 Related Documentation

- [S3 Utilities Code](../src/s3_utils.py)
- [Main API Endpoints](../src/main.py#L525)
- [AWS Credentials Setup](./SECRETS_MANAGEMENT.md)
- [Health Checks](./HEALTH_CHECKS.md)

---

**Ready to index from S3?** 🚀

```bash
# 1. Upload to S3
aws s3 cp my-image.jpg s3://my-bucket/images/my-image.jpg

# 2. Index it
curl -X POST "http://localhost:8000/index-from-s3" \
  -F "s3_url=s3://my-bucket/images/my-image.jpg" \
  -F "category=products"
```

