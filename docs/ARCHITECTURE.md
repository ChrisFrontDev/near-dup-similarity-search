# API Architecture & Flow Diagrams

Visual architecture and detailed flow diagrams for each API endpoint.

## Table of Contents

- [System Overview](#system-overview)
- [Upload Endpoint](#upload-endpoint-post-upload)
- [Index from S3](#index-from-s3-post-index-from-s3)
- [Search Endpoint](#search-endpoint-post-search)
- [Duplicates Detection](#duplicates-detection-get-duplicates)
- [Index Management](#index-management-endpoints)
- [Health Checks](#health-check-endpoints)
- [Component Interactions](#component-interactions)

---

## System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    Near-Duplicate Similarity Search              │
│                         System Architecture                      │
└─────────────────────────────────────────────────────────────────┘

┌──────────────┐
│   Client     │ (Frontend, API Consumer, CLI)
└──────┬───────┘
       │ HTTP/REST
       ▼
┌─────────────────────────────────────────────────────────────────┐
│                         FastAPI Server                           │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │              Endpoint Handlers (src/main.py)               │ │
│  │  /upload  /search  /duplicates  /indexes  /health  /stats │ │
│  └────────────────────────────────────────────────────────────┘ │
└───────────────┬─────────────────────────┬───────────────────────┘
                │                         │
                ▼                         ▼
┌───────────────────────────┐   ┌──────────────────────────┐
│  SimilaritySearchEngine   │   │   ESIndexManager         │
│  (similarity_search.py)   │   │   (elasticsearch_        │
│                           │   │    index_manager.py)     │
│  ┌─────────────────────┐ │   │                          │
│  │ Feature Extractor   │ │   │  ┌────────────────────┐  │
│  │ (model_factory.py)  │ │   │  │ Index Operations   │  │
│  │                     │ │   │  │ - Create           │  │
│  │ • DINOv2           │ │   │  │ - Switch           │  │
│  │ • CLIP             │ │   │  │ - Delete           │  │
│  │ • SigLIP           │ │   │  │ - List             │  │
│  │ • EVA-02           │ │   │  └────────────────────┘  │
│  └─────────────────────┘ │   └──────────────────────────┘
│                           │
│  ┌─────────────────────┐ │
│  │ Vector Store        │ │
│  │ (elasticsearch_     │ │
│  │  utils.py)          │ │
│  └─────────────────────┘ │
└───────────┬───────────────┘
            │
            ▼
┌─────────────────────────────────────┐
│      Elasticsearch Cluster          │
│  ┌───────────────────────────────┐  │
│  │    Index: image_embeddings    │  │
│  │                               │  │
│  │  Document:                    │  │
│  │  {                            │  │
│  │    "image_id": "abc123",      │  │
│  │    "image_path": "s3://...",  │  │
│  │    "features": [768D vector], │  │
│  │    "metadata": {...},         │  │
│  │    "category": "products"     │  │
│  │  }                            │  │
│  │                               │  │
│  │  HNSW Index for fast search   │  │
│  └───────────────────────────────┘  │
└─────────────────────────────────────┘

External Storage:
┌──────────────┐         ┌──────────────┐
│   AWS S3     │         │ Local Disk   │
│              │         │ (dev only)   │
│ Images live  │         │ /temp_uploads│
│ in S3 bucket │         │              │
└──────────────┘         └──────────────┘
```

---

## Upload Endpoint: POST `/upload`

### Architecture Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    Upload & Index Workflow                       │
└─────────────────────────────────────────────────────────────────┘

Client Upload
┌──────────┐
│ Browser  │ POST /upload
│ or API   │ multipart/form-data
└─────┬────┘ file=image.jpg, category=products
      │
      ▼
┌─────────────────────────────────────────────────────────────────┐
│ 1. Request Validation (FastAPI)                                 │
│    • Check file is present                                      │
│    • Validate content type (image/*)                            │
│    • Check file size (< max_upload_size_mb)                     │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 2. Security Validation (security_utils.py)                      │
│    • validate_uploaded_file()                                   │
│      - Check file extension                                     │
│      - Verify MIME type                                         │
│      - Scan for malicious content                               │
│    • sanitize_filename()                                        │
│      - Remove dangerous characters                              │
│      - Generate safe filename                                   │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 3. Save to Disk (Local Development Only)                        │
│    • Create category directory: /temp_uploads/{category}/       │
│    • Generate unique filename with UUID                         │
│    • Save file: /temp_uploads/{category}/{filename}             │
│    • Extract image metadata (dimensions, format)                │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 4. Duplicate Check (if enabled)                                 │
│    check_for_duplicates = True                                  │
│                                                                  │
│    ┌──────────────────────────────────────────┐                │
│    │ A. Extract Features (quick)              │                │
│    │    • Load image                          │                │
│    │    • Resize/normalize                    │                │
│    │    • Run through models                  │                │
│    │    • Get feature vector [768D]           │                │
│    └──────────────┬───────────────────────────┘                │
│                   │                                              │
│                   ▼                                              │
│    ┌──────────────────────────────────────────┐                │
│    │ B. Search for Similar (ES)               │                │
│    │    • Query Elasticsearch with features   │                │
│    │    • Cosine similarity search            │                │
│    │    • threshold: similarity_threshold     │                │
│    │    • Get top match                       │                │
│    └──────────────┬───────────────────────────┘                │
│                   │                                              │
│                   ├─▶ Duplicate Found (score > threshold)?      │
│                   │   YES ──▶ Return duplicate info, STOP       │
│                   │   NO ───▶ Continue to indexing              │
└───────────────────┴──────────────────────────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────────────────────────┐
│ 5. Feature Extraction (Full)                                    │
│    • Load image from disk                                       │
│    • Preprocess (resize, normalize, to tensor)                  │
│    • Run through AI models:                                     │
│      ┌────────────────┐                                         │
│      │ DINOv2-base    │ → [768D vector]                         │
│      └────────────────┘                                         │
│      ┌────────────────┐                                         │
│      │ CLIP-base      │ → [768D vector] (if multi-model)       │
│      └────────────────┘                                         │
│    • Combine vectors (if ensemble)                              │
│    • Normalize final vector                                     │
│    Result: features = [768D or 1536D normalized vector]         │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 6. Index to Elasticsearch                                       │
│    • Create document:                                           │
│      {                                                          │
│        "_id": "generated_uuid",                                 │
│        "image_id": "generated_uuid",                            │
│        "image_path": "/temp_uploads/products/image.jpg",       │
│        "image_name": "image.jpg",                               │
│        "features": [0.123, -0.456, ...],  # 768D vector        │
│        "category": "products",                                  │
│        "metadata": {                                            │
│          "width": 1920,                                         │
│          "height": 1080,                                        │
│          "format": "JPEG",                                      │
│          "file_size": 2456789,                                  │
│          "indexed_at": "2024-10-02T10:30:00Z"                  │
│        }                                                        │
│      }                                                          │
│    • Index using ES HNSW for fast similarity search             │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 7. Response                                                      │
│    HTTP 200 OK                                                   │
│    {                                                            │
│      "message": "Image uploaded and indexed successfully",      │
│      "image_id": "abc123def456",                                │
│      "image_name": "image.jpg",                                 │
│      "category": "products",                                    │
│      "path": "/temp_uploads/products/image.jpg",               │
│      "features_extracted": true,                                │
│      "duplicate_found": false                                   │
│    }                                                            │
└─────────────────────────────────────────────────────────────────┘

Performance Metrics:
├─ File save: ~10-50ms
├─ Feature extraction: ~200-500ms (GPU) or ~1-2s (CPU)
├─ Duplicate check: ~50-100ms
├─ ES indexing: ~50-100ms
└─ Total: ~300-700ms (GPU) or ~1-2.5s (CPU)
```

### Component Details

**Input Processing**:
- Accepts multipart/form-data
- Max file size: 50MB (configurable)
- Supported formats: JPG, PNG, BMP, TIFF, GIF, WEBP

**Feature Extraction**:
- Models run on GPU if available (CUDA)
- Falls back to CPU automatically
- Batch processing for efficiency
- Caching for repeated queries

**Storage**:
- Development: Local filesystem (`/temp_uploads/`)
- Production: Should use S3 (see `/index-from-s3`)

---

## Index from S3: POST `/index-from-s3`

### Architecture Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    S3 Indexing Workflow                          │
│              (Production-Ready, No Local Storage)                │
└─────────────────────────────────────────────────────────────────┘

Step 1: Client Request
┌──────────┐
│  Client  │ POST /index-from-s3
└─────┬────┘ s3_url=s3://bucket/image.jpg
      │
      ▼
┌─────────────────────────────────────────────────────────────────┐
│ 1. Validate S3 URL (s3_utils.py)                                │
│    • Check format: s3://bucket/key or https://...              │
│    • Parse bucket and key                                       │
│    • Validate S3 URL structure                                  │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 2. Download from S3 (Temporary)                                  │
│    • boto3.client('s3')                                         │
│    • download_file(bucket, key, temp_path)                      │
│    • temp_path = /tmp/s3_download_{uuid}.jpg                   │
│    • Validate file size (max 50MB)                              │
│    • Check download success                                     │
│                                                                  │
│    AWS S3                            Local Temp                 │
│    ┌──────────────┐                 ┌──────────┐               │
│    │ bucket/      │  ───download──▶ │ /tmp/    │               │
│    │  image.jpg   │                 │  abc.jpg │               │
│    └──────────────┘                 └──────────┘               │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 3. Extract Metadata                                              │
│    • S3 metadata: bucket, key, filename, region                 │
│    • Image metadata: width, height, format, file_size           │
│    • Combined metadata for ES document                          │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 4. Duplicate Check (if enabled)                                 │
│    • Extract features from temp file                            │
│    • Search ES for similar images                               │
│    • If duplicate: return info, delete temp, STOP               │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 5. Feature Extraction                                            │
│    • Load temp file into memory                                 │
│    • Run through AI models (DINOv2, CLIP, etc.)                │
│    • Generate feature vector [768D or higher]                   │
│    • Keep only features, not the image data                     │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 6. Index to Elasticsearch                                       │
│    • Create document with S3 URL (not local path!)             │
│      {                                                          │
│        "image_id": "xyz789",                                    │
│        "image_path": "s3://bucket/image.jpg",  ← S3 URL!       │
│        "s3_url": "s3://bucket/image.jpg",                       │
│        "bucket": "bucket",                                      │
│        "s3_key": "images/image.jpg",                            │
│        "features": [768D vector],                               │
│        "category": "products",                                  │
│        "source": "s3",                                          │
│        "metadata": {                                            │
│          "width": 1920,                                         │
│          "height": 1080,                                        │
│          "format": "JPEG"                                       │
│        }                                                        │
│      }                                                          │
│    • Note: Original image stays in S3                           │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 7. Cleanup                                                       │
│    • Delete temp file: /tmp/s3_download_{uuid}.jpg             │
│    • Free memory                                                │
│    • No local storage used!                                     │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 8. Response                                                      │
│    HTTP 200 OK                                                   │
│    {                                                            │
│      "message": "Image indexed from S3 successfully",           │
│      "image_id": "xyz789",                                      │
│      "s3_url": "s3://bucket/image.jpg",                         │
│      "bucket": "bucket",                                        │
│      "s3_key": "images/image.jpg",                              │
│      "category": "products",                                    │
│      "features_extracted": true,                                │
│      "duplicate_found": false                                   │
│    }                                                            │
└─────────────────────────────────────────────────────────────────┘

Storage Architecture:
┌─────────────────────────────────────────────────────────────────┐
│                         Storage Layers                           │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  AWS S3 (Permanent)           Elasticsearch (Permanent)         │
│  ┌────────────────┐           ┌──────────────────────┐         │
│  │ Original Image │           │ • S3 URL             │         │
│  │ s3://bucket/   │           │ • Feature vectors    │         │
│  │   image.jpg    │           │ • Metadata           │         │
│  └────────────────┘           └──────────────────────┘         │
│         ▲                                                        │
│         │                                                        │
│         │ (Downloads temporarily)                               │
│         │                                                        │
│  /tmp/ (Temporary - Deleted)                                    │
│  ┌────────────────┐                                             │
│  │ Download only  │ ──▶ Extract features ──▶ Delete            │
│  │ for processing │                                             │
│  └────────────────┘                                             │
│                                                                  │
│  Local Disk: NOT USED ✅                                        │
└─────────────────────────────────────────────────────────────────┘

Benefits:
✅ Scalable - No local storage needed
✅ Cost-effective - Pay only for S3 + ES
✅ Reliable - S3 durability (99.999999999%)
✅ Fast - Direct S3 downloads
```

---

## Search Endpoint: POST `/search`

### Architecture Flow

```
┌─────────────────────────────────────────────────────────────────┐
│              Similarity Search Workflow                          │
│           (Powered by ES HNSW + AI Models)                       │
└─────────────────────────────────────────────────────────────────┘

Client Search
┌──────────┐
│  Client  │ POST /search
└─────┬────┘ file=query.jpg, k=10, min_score=0.7
      │
      ▼
┌─────────────────────────────────────────────────────────────────┐
│ 1. Validate Query Image                                          │
│    • Check file is present and valid                            │
│    • Validate image format                                      │
│    • Check file size                                            │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 2. Save Query to Temp (Auto-cleanup)                            │
│    • Save to /tmp/near_dup_search_queries/{uuid}.jpg           │
│    • System auto-cleans this directory                          │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 3. Extract Query Features                                        │
│    ┌──────────────────────────────────────────┐                │
│    │  Load & Preprocess Image                 │                │
│    │  • Resize to model input size            │                │
│    │  • Normalize pixel values                │                │
│    │  • Convert to tensor                     │                │
│    └──────────────┬───────────────────────────┘                │
│                   │                                              │
│                   ▼                                              │
│    ┌──────────────────────────────────────────┐                │
│    │  Run Through AI Models                   │                │
│    │                                          │                │
│    │  DINOv2-base                             │                │
│    │  ┌────────────┐                          │                │
│    │  │   Image    │                          │                │
│    │  │            │ → CNN/ViT → [768D]       │                │
│    │  └────────────┘                          │                │
│    │                                          │                │
│    │  CLIP-base (if multi-model)              │                │
│    │  ┌────────────┐                          │                │
│    │  │   Image    │                          │                │
│    │  │            │ → Vision Enc → [768D]    │                │
│    │  └────────────┘                          │                │
│    │                                          │                │
│    │  Combine (if ensemble):                  │                │
│    │  • Concatenate: [768D] + [768D] = [1536D]│                │
│    │  • Or weighted average                   │                │
│    │  • Normalize final vector                │                │
│    └──────────────┬───────────────────────────┘                │
│                   │                                              │
│                   ▼                                              │
│    Result: query_features = [768D or 1536D vector]             │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 4. Vector Search in Elasticsearch                               │
│    ┌─────────────────────────────────────────┐                 │
│    │ ES HNSW (Hierarchical Navigable         │                 │
│    │         Small World) Algorithm           │                 │
│    │                                          │                 │
│    │  Query Vector: [0.123, -0.456, ...]     │                 │
│    │                                          │                 │
│    │  HNSW Graph Search:                      │                 │
│    │  ┌───────────────────────────┐           │                 │
│    │  │  Entry Point              │           │                 │
│    │  └───────┬───────────────────┘           │                 │
│    │          │                               │                 │
│    │          ├──▶ Layer 2 (coarse)          │                 │
│    │          │                               │                 │
│    │          ├──▶ Layer 1 (medium)          │                 │
│    │          │                               │                 │
│    │          └──▶ Layer 0 (fine-grained)    │                 │
│    │                                          │                 │
│    │  Cosine Similarity:                      │                 │
│    │  similarity = dot(query, doc) /          │                 │
│    │               (norm(query) * norm(doc))  │                 │
│    │                                          │                 │
│    │  Filter:                                 │                 │
│    │  • score >= min_score (0.7)             │                 │
│    │  • category = filter (if specified)     │                 │
│    │  • limit = k (10 results)               │                 │
│    └──────────────┬────────────────────────────┘                 │
│                   │                                              │
│                   ▼                                              │
│    ES Query DSL:                                                │
│    {                                                            │
│      "knn": {                                                   │
│        "field": "features",                                     │
│        "query_vector": [0.123, -0.456, ...],                   │
│        "k": 10,                                                 │
│        "num_candidates": 100                                    │
│      },                                                         │
│      "query": {                                                 │
│        "bool": {                                                │
│          "filter": [                                            │
│            {"range": {"_score": {"gte": 0.7}}},               │
│            {"term": {"category": "products"}}  (optional)      │
│          ]                                                      │
│        }                                                        │
│      }                                                          │
│    }                                                            │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 5. Process Results                                               │
│    • Receive top K matches from ES                              │
│    • Each result includes:                                      │
│      - Document ID                                              │
│      - Similarity score (0.0-1.0)                               │
│      - Image path (local or S3 URL)                             │
│      - Metadata (category, dimensions, etc.)                    │
│    • Sort by score (descending)                                 │
│    • Format for API response                                    │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 6. Response                                                      │
│    HTTP 200 OK                                                   │
│    {                                                            │
│      "query_image": "query.jpg",                                │
│      "results": [                                               │
│        {                                                        │
│          "image_id": "abc123",                                  │
│          "image_name": "similar1.jpg",                          │
│          "score": 0.95,                  ← Cosine similarity    │
│          "static_url": "/uploads/similar1.jpg",                 │
│          "metadata": {                                          │
│            "category": "products",                              │
│            "width": 1920,                                       │
│            "height": 1080                                       │
│          }                                                      │
│        },                                                       │
│        {                                                        │
│          "image_id": "def456",                                  │
│          "score": 0.87,                                         │
│          ...                                                    │
│        }                                                        │
│      ],                                                         │
│      "results_count": 10,                                       │
│      "dataset_size": 10000,                                     │
│      "search_method": "es_hnsw",                                │
│      "performance_optimized": true,                             │
│      "min_score": 0.7                                           │
│    }                                                            │
└─────────────────────────────────────────────────────────────────┘

Performance Metrics:
├─ Query feature extraction: ~200-500ms (GPU)
├─ ES HNSW search: ~10-50ms (for 1M images!)
├─ Result formatting: ~5-10ms
└─ Total: ~220-570ms

Scalability:
• ES HNSW scales to millions of images
• Sub-second search even with 10M+ images
• Logarithmic search complexity: O(log N)
• GPU acceleration for feature extraction
```

### Search Algorithm Details

**HNSW (Hierarchical Navigable Small World)**:
- Graph-based approximate nearest neighbor search
- Multiple layers of graphs (hierarchical)
- Fast traversal through layers
- Very high recall (>95%) with low latency

**Cosine Similarity**:
```
similarity = (A · B) / (||A|| × ||B||)

Where:
A = query vector
B = indexed document vector
· = dot product
||·|| = L2 norm
```

Result ranges from -1 to 1:
- 1.0 = Identical
- 0.0 = Orthogonal (no similarity)
- -1.0 = Opposite

---

## Duplicates Detection: GET `/duplicates`

### Architecture Flow

```
┌─────────────────────────────────────────────────────────────────┐
│            Duplicate Detection Workflow                          │
│         (Find all duplicates in entire dataset)                  │
└─────────────────────────────────────────────────────────────────┘

Client Request
┌──────────┐
│  Client  │ GET /duplicates?threshold=0.95
└─────┬────┘
      │
      ▼
┌─────────────────────────────────────────────────────────────────┐
│ 1. Fetch All Images from ES                                     │
│    • Scroll through entire index                                │
│    • Batch size: 100 documents                                  │
│    • Get: image_id, features, metadata                          │
│                                                                  │
│    ES Scroll API:                                               │
│    {                                                            │
│      "query": {"match_all": {}},                                │
│      "size": 100,                                               │
│      "_source": ["image_id", "features", "image_path"]         │
│    }                                                            │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 2. Process in Batches                                            │
│                                                                  │
│    For each image in dataset:                                   │
│    ┌────────────────────────────────────────┐                  │
│    │  Image A (base)                        │                  │
│    │  features_A = [768D vector]            │                  │
│    │                                         │                  │
│    │  Search for similar:                   │                  │
│    │  ┌──────────────────────────────┐      │                  │
│    │  │ ES KNN Search                │      │                  │
│    │  │ • query_vector = features_A  │      │                  │
│    │  │ • k = 10 (or max_results)    │      │                  │
│    │  │ • min_score = threshold      │      │                  │
│    │  │   (default 0.95)             │      │                  │
│    │  └──────────────────────────────┘      │                  │
│    │                                         │                  │
│    │  Results:                               │                  │
│    │  • Image B: similarity = 0.98           │                  │
│    │  • Image C: similarity = 0.96           │                  │
│    │                                         │                  │
│    │  Group: [Image A, Image B, Image C]    │                  │
│    └────────────────────────────────────────┘                  │
│                                                                  │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 3. Build Duplicate Groups                                       │
│                                                                  │
│    Algorithm:                                                   │
│    ┌─────────────────────────────────────┐                     │
│    │ processed = set()                   │                     │
│    │ groups = []                         │                     │
│    │                                     │                     │
│    │ for image in all_images:           │                     │
│    │   if image in processed:           │                     │
│    │     continue                        │                     │
│    │                                     │                     │
│    │   duplicates = search_similar(     │                     │
│    │     image,                          │                     │
│    │     threshold=0.95                  │                     │
│    │   )                                 │                     │
│    │                                     │                     │
│    │   if len(duplicates) > 0:          │                     │
│    │     group = [image] + duplicates   │                     │
│    │     groups.append(group)            │                     │
│    │     processed.update(group)         │                     │
│    └─────────────────────────────────────┘                     │
│                                                                  │
│    Example Output:                                              │
│    groups = [                                                   │
│      [img1, img2, img3],  ← Group 1: 3 duplicates              │
│      [img4, img5],        ← Group 2: 2 duplicates              │
│      [img6, img7, img8]   ← Group 3: 3 duplicates              │
│    ]                                                            │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 4. Format Response                                               │
│    • Each group contains:                                       │
│      - Base image (score = "base")                              │
│      - Duplicate images (with similarity scores)                │
│    • Sort by similarity within group                            │
│    • Count total groups and duplicates                          │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 5. Response                                                      │
│    HTTP 200 OK                                                   │
│    {                                                            │
│      "duplicates": [                                            │
│        [                                                        │
│          {                                                      │
│            "image_id": "img1",                                  │
│            "image_name": "photo1.jpg",                          │
│            "score": "base",        ← Base image                 │
│            "static_url": "/uploads/photo1.jpg"                  │
│          },                                                     │
│          {                                                      │
│            "image_id": "img2",                                  │
│            "image_name": "photo1_copy.jpg",                     │
│            "score": 0.98,          ← Duplicate                  │
│            "static_url": "/uploads/photo1_copy.jpg"             │
│          }                                                      │
│        ],                                                       │
│        [                                                        │
│          { base image },                                        │
│          { duplicate 1 },                                       │
│          { duplicate 2 }                                        │
│        ]                                                        │
│      ],                                                         │
│      "duplicate_groups": 2,                                     │
│      "total_duplicates": 5,                                     │
│      "threshold": 0.95                                          │
│    }                                                            │
└─────────────────────────────────────────────────────────────────┘

Performance:
├─ Dataset scan: O(N) where N = total images
├─ Search per image: O(log N) with HNSW
├─ Total complexity: O(N log N)
├─ For 10,000 images: ~5-10 seconds
└─ For 100,000 images: ~1-2 minutes
```

---

## Index Management Endpoints

### Create Index Flow

```
POST /indexes/create
┌─────────────────────────────────────────────────────────────────┐
│ 1. Validate Parameters                                           │
│    • index_name: must be lowercase, alphanumeric                │
│    • model_configs: JSON array of model keys                    │
│    • Check index doesn't already exist                          │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 2. Calculate Feature Dimension                                   │
│    • Single model: dimension = model dimension                  │
│      Example: ["dinov2-base"] → 768D                            │
│    • Multi-model: dimension = sum of dimensions                 │
│      Example: ["dinov2-base", "clip-base"] → 1536D             │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 3. Create ES Index with Mapping                                 │
│    PUT /index_name                                              │
│    {                                                            │
│      "mappings": {                                              │
│        "properties": {                                          │
│          "features": {                                          │
│            "type": "dense_vector",                              │
│            "dims": 768,              ← Calculated dimension     │
│            "index": true,                                       │
│            "similarity": "cosine"    ← HNSW with cosine        │
│          },                                                     │
│          "image_id": {"type": "keyword"},                       │
│          "image_path": {"type": "keyword"},                     │
│          "category": {"type": "keyword"},                       │
│          "metadata": {"type": "object"}                         │
│        }                                                        │
│      },                                                         │
│      "settings": {                                              │
│        "number_of_shards": 1,                                   │
│        "number_of_replicas": 1                                  │
│      }                                                          │
│    }                                                            │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 4. Store Model Configuration Metadata                           │
│    • Save to index config registry                              │
│    • Store: models, dimension, fusion method                    │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 5. Response                                                      │
│    {                                                            │
│      "message": "Index created successfully",                   │
│      "index_name": "products_index",                            │
│      "model_configs": ["dinov2-base"],                          │
│      "feature_dimension": 768                                   │
│    }                                                            │
└─────────────────────────────────────────────────────────────────┘
```

### Switch Index Flow

```
POST /indexes/switch
┌─────────────────────────────────────────────────────────────────┐
│ 1. Validate Index Exists                                        │
│    • Check index exists in ES                                   │
│    • Get index configuration                                    │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 2. Load Model Configuration                                      │
│    • Read model configs from index metadata                     │
│    • Determine required models                                  │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 3. Reinitialize Search Engine                                   │
│    • Clear current search engine                                │
│    • Load new models (if different)                             │
│    • Create new SimilaritySearchEngine                          │
│    • Connect to new ES index                                    │
│    • Clear caches                                               │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 4. Update Global State                                          │
│    • Set index_manager.current_index = new_index                │
│    • Update search_engine reference                             │
└─────────────────────────────────┬───────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│ 5. Response                                                      │
│    {                                                            │
│      "message": "Successfully switched to index: new_index",    │
│      "previous_index": "old_index",                             │
│      "current_index": "new_index",                              │
│      "document_count": 5432,                                    │
│      "feature_dimension": 768                                   │
│    }                                                            │
└─────────────────────────────────────────────────────────────────┘

Note: Switching may take 2-5 seconds if models need to be reloaded
```

---

## Health Check Endpoints

### Health Check Hierarchy

```
                    ┌─────────────────┐
                    │   /health       │
                    │   (Liveness)    │
                    └────────┬────────┘
                             │
            ┌────────────────┼────────────────┐
            │                                 │
            ▼                                 ▼
    ┌───────────────┐              ┌──────────────────┐
    │ /health/ready │              │ /health/status   │
    │ (Readiness)   │              │ (Detailed)       │
    └───────────────┘              └──────────────────┘

/health (Liveness)
├─ Purpose: Is process alive?
├─ Checks: Can FastAPI respond?
├─ Response time: < 5ms
└─ Use: Kubernetes liveness probe

/health/ready (Readiness)
├─ Purpose: Ready for traffic?
├─ Checks:
│  ├─ Search engine initialized?
│  ├─ Index manager initialized?
│  └─ Elasticsearch reachable?
├─ Response time: < 100ms
└─ Use: Kubernetes readiness probe

/health/status (Detailed)
├─ Purpose: Full system diagnostics
├─ Checks:
│  ├─ Disk space
│  ├─ Memory usage
│  ├─ Elasticsearch health (cluster status)
│  ├─ Index health (exists, doc count)
│  ├─ Model status (loaded, device)
│  └─ Index manager status
├─ Response time: < 500ms
└─ Use: Monitoring dashboards
```

---

## Component Interactions

### System Component Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                   Component Interaction Map                      │
└─────────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────┐
│                         FastAPI Layer                            │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │  Request Handlers (main.py)                                │  │
│  │  • Route definitions                                       │  │
│  │  • Input validation                                        │  │
│  │  • Response formatting                                     │  │
│  │  • Error handling                                          │  │
│  └────────────────────────────────────────────────────────────┘  │
└──┬───────────────────────────────┬────────────────────────────┬──┘
   │                               │                            │
   │ Calls                         │ Calls                      │ Calls
   │                               │                            │
   ▼                               ▼                            ▼
┌────────────────┐    ┌──────────────────────┐    ┌──────────────────┐
│ SecurityUtils  │    │ SimilaritySearch     │    │ ESIndexManager   │
│ (security_     │    │ Engine               │    │ (elasticsearch_  │
│  utils.py)     │    │ (similarity_         │    │  index_          │
│                │    │  search.py)          │    │  manager.py)     │
│ • File         │    │                      │    │                  │
│   validation   │    │ ┌────────────────┐   │    │ • Create index   │
│ • Sanitization │    │ │FeatureExtractor│   │    │ • Delete index   │
│ • Metadata     │    │ │(model_         │   │    │ • Switch index   │
│   extraction   │    │ │ factory.py)    │   │    │ • List indexes   │
└────────────────┘    │ │                │   │    │ • Get info       │
                      │ │ • Load models  │   │    └──────┬───────────┘
                      │ │ • Extract      │   │           │
                      │ │   features     │   │           │ Manages
                      │ │ • Batch        │   │           │
                      │ │   processing   │   │           ▼
                      │ └───────┬────────┘   │    ┌──────────────────┐
                      │         │            │    │ Index Config     │
                      │         │ Uses       │    │ Registry         │
                      │         │            │    │ (index_model_    │
                      │         ▼            │    │  mappings.json)  │
                      │ ┌────────────────┐   │    │                  │
                      │ │ VectorStore    │   │    │ • Model configs  │
                      │ │(elasticsearch_ │   │    │ • Dimensions     │
                      │ │ utils.py)      │   │    │ • Fusion methods │
                      │ │                │   │    └──────────────────┘
                      │ │ • Index docs   │   │
                      │ │ • Search       │   │
                      │ │ • Bulk ops     │   │
                      │ └───────┬────────┘   │
                      └─────────┼────────────┘
                                │
                                │ Communicates with
                                │
                                ▼
                ┌────────────────────────────────┐
                │    Elasticsearch Cluster       │
                │                                │
                │  ┌──────────────────────────┐  │
                │  │  Index: image_embeddings │  │
                │  │                          │  │
                │  │  Dense Vector Field:     │  │
                │  │  • HNSW algorithm        │  │
                │  │  • Cosine similarity     │  │
                │  │  • Fast KNN search       │  │
                │  └──────────────────────────┘  │
                └────────────────────────────────┘

External Dependencies:
┌────────────┐         ┌──────────────┐        ┌─────────────┐
│   AWS S3   │         │  Local Disk  │        │  AI Models  │
│            │         │              │        │  (HuggingFace)│
│ • Images   │         │ /temp_uploads│        │             │
│ • Storage  │         │ /tmp/        │        │ • DINOv2    │
└────────────┘         └──────────────┘        │ • CLIP      │
                                               │ • SigLIP    │
                                               │ • EVA-02    │
                                               └─────────────┘
```

### Data Flow

```
Upload Flow:
Client → FastAPI → SecurityUtils → FeatureExtractor → VectorStore → ES

Search Flow:
Client → FastAPI → FeatureExtractor → VectorStore → ES → Format → Client

S3 Index Flow:
Client → FastAPI → S3Utils → FeatureExtractor → VectorStore → ES
                       ↓
                   (Download to /tmp, then delete)

Index Management Flow:
Client → FastAPI → ESIndexManager → ES → Update Registry
                       ↓
                   Reinitialize SearchEngine
```

---

## Performance Characteristics

| Operation | Latency (GPU) | Latency (CPU) | Scalability |
|-----------|---------------|---------------|-------------|
| **Upload** | 300-700ms | 1-2.5s | Linear O(1) |
| **Search** | 220-570ms | 1-2s | Logarithmic O(log N) |
| **Duplicates** | 5-10s (10K images) | 30-60s | O(N log N) |
| **Index Create** | 100-200ms | 100-200ms | Constant O(1) |
| **Index Switch** | 2-5s | 2-5s | Constant O(1) |
| **Health Check** | < 5ms | < 5ms | Constant O(1) |

**Bottlenecks**:
- Feature extraction (model inference) - GPU highly recommended
- Large dataset duplicate detection - Consider batching
- Model loading on index switch - Cache models when possible

**Optimizations**:
- ✅ ES HNSW for fast similarity search
- ✅ Batch processing for bulk operations
- ✅ Model caching across requests
- ✅ GPU acceleration for feature extraction
- ✅ Asynchronous FastAPI endpoints

---

## Error Handling Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                      Error Handling                              │
└─────────────────────────────────────────────────────────────────┘

Request
   │
   ▼
┌──────────────────────────────────────┐
│ Input Validation                     │
│ • File present?                      │
│ • Valid format?                      │
│ • Size OK?                           │
└────┬─────────────────────────────────┘
     │
     ├─▶ Invalid ──▶ HTTP 400 Bad Request
     │
     ▼ Valid
┌──────────────────────────────────────┐
│ Security Check                       │
│ • Malicious content?                 │
│ • Safe filename?                     │
└────┬─────────────────────────────────┘
     │
     ├─▶ Unsafe ──▶ HTTP 422 Unprocessable Entity
     │
     ▼ Safe
┌──────────────────────────────────────┐
│ Business Logic                       │
│ • Feature extraction                 │
│ • ES operations                      │
│ • Model inference                    │
└────┬─────────────────────────────────┘
     │
     ├─▶ ES Error ──▶ HTTP 503 Service Unavailable
     ├─▶ Model Error ──▶ HTTP 500 Internal Server Error
     ├─▶ S3 Error ──▶ HTTP 403 Forbidden / 404 Not Found
     │
     ▼ Success
┌──────────────────────────────────────┐
│ HTTP 200 OK                          │
│ • Success response                   │
│ • Formatted data                     │
└──────────────────────────────────────┘
```

---

## Related Documentation

- [Complete API Guide](./API_GUIDE.md) - Full endpoint documentation
- [API Endpoints Reference](./API_ENDPOINTS.md) - Quick reference
- [S3 Indexing Guide](./S3_INDEXING_GUIDE.md) - S3 workflow details
- [Health Checks](./HEALTH_CHECKS.md) - Health endpoint details

---

**Understanding the architecture helps you:**
- ✅ Debug issues faster
- ✅ Optimize performance
- ✅ Plan capacity
- ✅ Customize for your needs
- ✅ Contribute improvements

Need more details on a specific component? Check the [source code](../src/)! 🚀

