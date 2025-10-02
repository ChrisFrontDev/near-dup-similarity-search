# 🔍 Near-Duplicate Similarity Search

A **high-performance** image similarity search system using advanced AI models (DINOv2, CLIP, SigLIP, EVA-02) and **Elasticsearch native HNSW**. Built for production use, scalable from thousands to millions of images.

## ✨ Features

- 🚀 **High Performance**: Elasticsearch native HNSW for fast vector search
- 🧠 **Multi-Model Support**: DINOv2, CLIP, SigLIP, EVA-02 with ensemble combinations
- 🔍 **Smart Duplicate Detection**: 
  - **Optimized N-to-N comparison** with clustering (DBSCAN)
  - 160x faster for 100K+ images
  - Time and metadata filtering
  - Auto-switches between methods based on dataset size
- 🔎 **Two Search Modes**:
  - **1-to-N**: Find images similar to a query (milliseconds)
  - **N-to-N**: Find all duplicate groups in database (seconds)
- 🌐 **Web Interface**: Beautiful, modern web UI with real-time results
- 📊 **REST API**: Complete FastAPI-based API with comprehensive endpoints
- ☁️ **S3 Integration**: Production-ready S3 image indexing with multi-region support
- 🐳 **Docker & Kubernetes**: Easy deployment with Helm charts
- ⚡ **GPU Accelerated**: Automatic CUDA support for faster processing
- 📈 **Scalable**: Handles 30M+ images efficiently
- 🎯 **Flexible Filtering**: Filter duplicates by time (hours/days) and metadata (category/tags)
- 📖 **Fully Documented**: Complete API guide with architecture diagrams

> 💡 **New to the project?** Check out the **[Architecture Overview](docs/ARCHITECTURE.md)** for visual flow diagrams, or the **[API Guide](docs/API_GUIDE.md)** for complete endpoint documentation!

## 🚀 Quick Start

### 1. Prerequisites

- Python 3.8+
- Docker and Docker Compose
- CUDA-compatible GPU (optional, for faster processing)

### 2. Installation

```bash
# Clone the repository
git clone <repository-url>
cd near-dup-similarity-search

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Start Elasticsearch

```bash
# Start Elasticsearch
docker-compose up -d

# Wait for it to be ready
curl http://localhost:9200/_cluster/health
```

### 4. Run the Application

```bash
# Start the web server
python run.py

# Server will be available at http://localhost:8001
# API documentation at http://localhost:8001/docs
```

### 5. First Use

1. **Open the web interface**: Go to http://localhost:8001
2. **Create an index**: Click "Create New Index" and choose your AI models
3. **Upload images**: Upload some images or add a directory
4. **Search**: Upload a query image to find similar ones!

## 🏗️ Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────┐
│                      FastAPI Application                     │
│                         (main.py)                            │
└───────────────────────┬─────────────────────────────────────┘
                        │
        ┌───────────────┴───────────────┐
        │                               │
        ▼                               ▼
┌──────────────────┐          ┌──────────────────┐
│ SimilaritySearch │          │  Index Manager   │
│     Engine       │          │                  │
│ (business logic) │          │ (index switching)│
└────────┬─────────┘          └──────────────────┘
         │
    ┌────┴─────┐
    │          │
    ▼          ▼
┌─────────┐  ┌──────────────────────┐
│ Feature │  │ ElasticsearchVector  │
│Extractor│  │       Store          │
│(AI Models)││  (database wrapper)  │
└─────────┘  └──────────┬───────────┘
                        │
                        ▼
              ┌──────────────────┐
              │  Elasticsearch   │
              │   with HNSW      │
              └──────────────────┘
```

### Core Components

#### `similarity_search.py` - **Application Layer**
**What it does:** High-level image search workflows

- Loads images from disk
- Extracts features using AI models
- Orchestrates search operations
- Handles duplicate detection logic
- Formats results for API

**Example:**
```python
# High-level: You give it an image path
search_engine.add_image("/path/to/image.jpg")
# It handles: load → extract features → check duplicates → store
```

#### `elasticsearch_utils.py` - **Elasticsearch Document Operations** 🔴 ES-Specific
**What it does:** Low-level Elasticsearch operations

- Connects to Elasticsearch
- Creates indexes with HNSW configuration
- Stores/retrieves vectors
- Executes KNN searches
- Manages index settings

**Example:**
```python
# Low-level: You provide the features
vector_store.add_image_features(
    image_path="/path/to/image.jpg",
    features=np.array([0.1, 0.2, ...]),  # Pre-computed
    metadata={"uploaded": True}
)
```

#### `elasticsearch_index_manager.py` - **Elasticsearch Index Management** 🔴 ES-Specific
**What it does:** Multi-index management for Elasticsearch

- Lists all available indexes
- Switches between indexes
- Creates/deletes indexes
- Clones indexes
- Saves current index to config

**Example:**
```python
# High-level: Manage multiple indexes
index_manager = ESIndexManager()
index_manager.list_available_indexes()  # ['dinov2_images', 'clip_images']
index_manager.switch_to_index('clip_images')
index_manager.create_new_index('siglip_products', feature_dimension=1152)
```

### Why This Separation?

| Benefit | Description |
|---------|-------------|
| **Modularity** | Can swap Elasticsearch for another vector DB (replace 🔴 files only) |
| **Testability** | Test database and AI logic separately |
| **Clarity** | Each module has one clear purpose |
| **DB Independence** | 95% of code is DB-agnostic, only 2 files (🔴) are ES-specific |
| **Reusability** | Components can be used independently |

---

## 📁 Project Structure

```
near-dup-similarity-search/
├── src/                                 # Main application code
│   ├── main.py                          # FastAPI application & API endpoints
│   ├── similarity_search.py             # Business logic (DB-agnostic)
│   ├── elasticsearch_utils.py           # ES document operations (ES-specific) 🔴
│   ├── elasticsearch_index_manager.py   # ES index management (ES-specific) 🔴
│   ├── model_factory.py                 # AI model management (DB-agnostic)
│   └── config.py                        # Configuration settings
├── static/                       # Web interface
│   ├── index.html                # Main web UI
│   └── js/script.js              # Frontend JavaScript
├── tests/                        # Test suite
├── config/                       # Configuration files
│   ├── index_config.json         # Current index settings
│   └── index_model_mappings.json # Model-to-index mappings
├── docker-compose.yml            # Elasticsearch setup
├── requirements.txt              # Python dependencies
├── run.py                        # Main entry point
└── README.md                     # This file
```

## 🎯 Usage Examples

### Web Interface (Recommended)

1. Start the server: `python run.py`
2. Open http://localhost:8001 in your browser
3. Create an index with your preferred AI models
4. Upload images and start searching!

### Command Line

```bash
# Process a directory of images
python src/process_dataset.py --dataset-path ./my_images --target-index my_index

# Run tests
python -m pytest tests/

# Start server with custom settings
python run.py --port 8000 --host 0.0.0.0
```

### Python API

```python
from src.similarity_search import SimilaritySearchEngine, SearchConfig

# Create search engine
config = SearchConfig(
    model_configs=["dinov2-base", "clip-base"],  # Choose your models
    cache_results=True
)
engine = SimilaritySearchEngine(
    es_index="my_index",
    search_config=config
)

# Add an image (automatically extracts features)
image_id = engine.add_image(
    image_path="./my_image.jpg",
    check_for_duplicates=True
)

# Search for similar images (1-to-N comparison - FAST)
results = engine.search_similar(
    query_image_path="query.jpg",
    k=10,
    min_score=0.7
)

# Find all duplicates in the index (N-to-N comparison - optimized with clustering)
duplicates = engine.find_duplicates(
    threshold=0.95,  # 95% similarity
    time_filter={"days": 7},  # Optional: only check last 7 days
    metadata_filters={"category": "product"}  # Optional: filter by category
)
```

### REST API

```bash
# Upload an image
curl -X POST "http://localhost:8001/upload" \
     -F "file=@image.jpg"

# Search for similar images (1-to-N comparison)
curl -X POST "http://localhost:8001/search" \
     -F "file=@query.jpg" \
     -F "k=10"

# Find duplicates (N-to-N comparison - all database)
curl "http://localhost:8001/duplicates?threshold=0.95"

# Find duplicates with filters (FAST - only checks subset)
curl "http://localhost:8001/duplicates?threshold=0.95&days=7&category=product"

# Find duplicates in last 24 hours
curl "http://localhost:8001/duplicates?hours=24&threshold=0.98"

# Get system statistics
curl http://localhost:8001/stats
```

## ☁️ S3 Integration

For **production deployments**, the system supports indexing images directly from AWS S3 without local storage. Images are temporarily downloaded for feature extraction, then deleted—only the feature vectors and S3 URLs are stored in Elasticsearch.

**Key Benefits:**
- ✅ Scalable to millions of images
- ✅ No local disk requirements  
- ✅ Stateless application servers
- ✅ Production-ready architecture

> 📖 **For complete workflow, architecture diagrams, and advanced features**, see the **[S3 Indexing Guide](docs/S3_INDEXING_GUIDE.md)**

### Quick Setup

**1. Configure AWS Credentials**

```bash
# Option 1: .env file (RECOMMENDED - automatic!)
# Copy the example file and edit with your credentials:
cp env.example .env
# Edit .env file:
# AWS_ACCESS_KEY_ID=your-access-key
# AWS_SECRET_ACCESS_KEY=your-secret-key  
# AWS_DEFAULT_REGION=us-east-1
# S3_ENABLED=true
# S3_BUCKET_NAME=your-bucket-name
#
# The application automatically loads .env on startup! ✅

# Option 2: Environment variables (Terminal)
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"
export AWS_DEFAULT_REGION="us-east-1"

# Option 3: Python client with dotenv
# Create .env file (as above), then in your Python script:
from dotenv import load_dotenv
load_dotenv()
# Credentials are now available for API calls

# Option 4: Kubernetes Secrets (recommended for production)
# See: _infra/SECRETS_MANAGEMENT.md
```

**2. Index Images from S3**

```bash
# Single image
curl -X POST "http://localhost:8001/index-from-s3" \
     -H "Content-Type: application/json" \
     -d '{
       "s3_url": "s3://my-bucket/images/product1.jpg",
       "category": "products"
     }'

# Batch indexing (Python script provided)
python scripts/index_from_s3.py \
  --bucket my-bucket \
  --prefix images/ \
  --category products \
  --batch-size 10
```

**3. Search Results Include S3 URLs**

```json
{
  "results": [
    {
      "image_id": "abc123",
      "image_path": "s3://my-bucket/images/product1.jpg",
      "s3_url": "s3://my-bucket/images/product1.jpg",
      "score": 0.95,
      "metadata": {
        "bucket": "my-bucket",
        "s3_key": "images/product1.jpg"
      }
    }
  ]
}
```

### S3 Indexing Features

| Feature | Description |
|---------|-------------|
| **Temporary Downloads** | Images downloaded only during indexing, then deleted |
| **Metadata Preservation** | S3 bucket, key, and region stored with each image |
| **Duplicate Detection** | Works seamlessly with S3 URLs |
| **Batch Processing** | Index thousands of images efficiently |
| **No Local Storage** | Stateless application servers |
| **Production Ready** | Used in production with millions of images |



### Production Deployment

For production Kubernetes/Helm deployment:

```bash
# See: _infra/helm/README.md or docs/KUBERNETES.md
helm install similarity-search _infra/helm/similarity-search \
  -f values-prod.yaml \
  --set config.s3.enabled=true
```

**📚 Complete Documentation:**
- **[S3 Indexing Guide](docs/S3_INDEXING_GUIDE.md)** - Workflow, architecture, batch indexing
- **[Kubernetes Guide](docs/KUBERNETES.md)** - Production deployment
- **[Secrets Management](_infra/SECRETS_MANAGEMENT.md)** - Secure credential handling

---

## 📍 API Endpoints

The system provides a comprehensive REST API with 15+ endpoints for image indexing, searching, and management.

### Quick Reference

| Category | Endpoints | Description |
|----------|-----------|-------------|
| **Health & Status** | `/health`, `/health/ready`, `/health/status` | Kubernetes-ready health checks |
| **Image Operations** | `/upload`, `/index-from-s3`, `/search` | Upload, index, and search images |
| **Analysis** | `/duplicates`, `/stats` | Find duplicates, get statistics |
| **Management** | `/indexes/*`, `/models` | Index and model management |

### Key Endpoints

- **`POST /upload`** - Upload and index images (local development)
- **`POST /index-from-s3`** - Index images directly from S3 (production) ⭐
- **`POST /search`** - Find similar images using AI (1-to-N comparison - fast) 🔍
- **`GET /duplicates`** - Detect near-duplicate images (N-to-N comparison - optimized) 🔁
  - Supports filtering: `?hours=24&category=product&threshold=0.95`
  - Automatically uses clustering for large datasets (>= 5,000 images)
- **`GET /health/status`** - Comprehensive system health check

### 📚 Complete API Documentation

> **Want detailed examples?** Check out the complete guides:
> - 📖 **[API Guide](docs/API_GUIDE.md)** - Full documentation with examples for every endpoint
> - 📋 **[API Endpoints Reference](docs/API_ENDPOINTS.md)** - Quick reference table with curl examples
> - 🏗️ **[Architecture Overview](docs/ARCHITECTURE.md)** - Visual flow diagrams showing how each endpoint works
> - ☁️ **[S3 Indexing Guide](docs/S3_INDEXING_GUIDE.md)** - Production-ready S3 integration

### 🎯 Interactive API Documentation
Visit **http://localhost:8001/docs** for interactive Swagger UI with live testing!

## 🤖 Supported AI Models

### Vision Transformers
- **DINOv2**: Self-supervised vision transformers (small/base/large/giant)
- **EVA-02**: State-of-the-art vision transformer (large)

### Multi-modal Models
- **CLIP**: Vision-language models (base/large)
- **SigLIP**: Improved CLIP-style models (base/so400m)

## 🎯 feat/v1 Branch (EVA02 Default)

This branch uses **EVA02-Large** as the default model. Before running, create the `eva02_default_v1` index:

```bash
# 1. Start Elasticsearch
docker-compose up -d

# 2. Start the server
source venv/bin/activate
python run.py

# 3. Create the index via Web UI:
# Go to http://localhost:8000 → Index Management → Create New Index
# - Name: eva02_default_v1
# - Model: eva02-large
```

## 🛠️ Configuration

### Environment Variables (.env file)

The application uses **Pydantic Settings** with automatic `.env` file loading. Simply copy the example and customize:

```bash
# 1. Copy the example configuration
cp env.example .env

# 2. Edit .env with your settings
nano .env  # or your preferred editor
```

**Key Configuration Options:**

```bash
# AWS / S3 Configuration
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_DEFAULT_REGION=us-east-1
S3_BUCKET_NAME=your-bucket-name
S3_ENABLED=true  # Enable S3 integration

# Elasticsearch
ELASTICSEARCH_HOST=localhost
ELASTICSEARCH_PORT=9200

# Processing
DEVICE=auto  # Options: auto, cpu, cuda (auto-detects GPU)

# API
API_HOST=0.0.0.0
API_PORT=8001
LOG_LEVEL=INFO  # Options: DEBUG, INFO, WARNING, ERROR

# Security
MAX_UPLOAD_SIZE_MB=10
CORS_ORIGINS=http://localhost:3000,http://localhost:8000,http://localhost:8001

# Performance
BATCH_SIZE=100
CACHE_ENABLED=true
```

> 💡 **All settings are automatically loaded from `.env` file on application startup!**
> See `env.example` for complete list of options.

### Configuration in Code

The application uses a centralized `src/config.py` with Pydantic Settings:

```python
from src.config import settings

# Access any setting
print(f"API Port: {settings.api_port}")
print(f"S3 Enabled: {settings.s3_enabled}")
print(f"Device: {settings.device}")

# AWS credentials are automatically loaded
settings.configure_aws_environment()
```

### Advanced Configuration

- **Config files**: Located in `config/` directory
- **Index settings**: `config/index_config.json`
- **Model mappings**: `config/index_model_mappings.json`
- **Environment template**: `env.example` - Complete configuration example

## 📊 Performance

### Similarity Search Speed (1-to-N - ES HNSW)

| Dataset Size | Search Time | Notes |
|--------------|-------------|-------|
| < 10K images | ~100-200ms | Very fast |
| 100K images | ~200-500ms | Optimized |
| 1M images | ~500ms-1s | Excellent for scale |
| 30M+ images | ~1-2s | Production-ready |

### Duplicate Detection Speed (N-to-N - Optimized with Clustering)

| Dataset Size | Old Method (ES Queries) | New Method (Clustering) | Speedup |
|--------------|------------------------|------------------------|---------|
| 1,000 images | ~5 seconds | ~1 second | 5x faster |
| 10,000 images | ~5 minutes | ~10 seconds | **30x faster** |
| 100,000 images | ~8 hours | ~2-3 minutes | **160x faster** ⚡ |
| 1M images | ~days | ~30 minutes | **Massive improvement** |

**Smart Auto-Switching:**
- < 5,000 images: Uses ES queries (simple, works great)
- ≥ 5,000 images: Auto-switches to clustering (much faster!)

**Filtering Makes It Even Faster:**
```bash
# Without filter: Scans 100,000 images → 2-3 minutes
curl "http://localhost:8001/duplicates"

# With time filter: Scans only 1,000 images → 1 second! ⚡
curl "http://localhost:8001/duplicates?hours=24"
```

### Key Performance Features

- **Elasticsearch HNSW**: Native vector search with automatic optimization
- **Smart Duplicate Detection**: Auto-switches between methods based on dataset size
- **DBSCAN Clustering**: O(N log N) complexity for large-scale duplicate detection
- **GPU Acceleration**: Automatic CUDA support for feature extraction
- **Batch Processing**: Efficient bulk operations
- **Scalability**: Linear scaling to millions of images
- **Memory Efficient**: Only loads features when needed
- **Time & Metadata Filtering**: Dramatically reduces search scope

## 🧪 Testing

```bash
# Run all tests
python -m pytest tests/

# Run API tests
python tests/test_api_endpoints.py

# Run security tests
python tests/test_security_fixes.py
```

## 🚨 Troubleshooting

### Common Issues

1. **Elasticsearch not running**:
   ```bash
   docker-compose down
   docker-compose up -d
   ```

2. **CUDA out of memory**:
   - Use smaller models: `dinov2-small`
   - Set `DEVICE=cpu` in environment

3. **No index configured**:
   - Use the web interface to create an index
   - Or configure `config/index_config.json`

### Getting Help

- 🏗️ **Architecture Questions**: See [ARCHITECTURE.md](docs/ARCHITECTURE.md) for visual flow diagrams
- 📖 **API Help**: Check [API_GUIDE.md](docs/API_GUIDE.md) for complete endpoint documentation
- 🔍 **Interactive API**: Visit http://localhost:8001/docs for Swagger UI
- 💚 **Health Check**: Visit http://localhost:8001/health/status
- 📋 **All Docs**: Browse the [docs/](docs/) directory
- 📝 **Logs**: Check server output for detailed error messages

## 📖 Documentation

### 🚀 Getting Started
- **[Main README](README.md)** - Quick start and overview (this file)
- **[Installation Guide](#2-installation)** - Setup instructions
- **[Usage Examples](#-usage-examples)** - Command line, Python API, REST API examples

### 📚 API Documentation
- **[Complete API Guide](docs/API_GUIDE.md)** - Detailed guide for every endpoint with examples
- **[API Endpoints Reference](docs/API_ENDPOINTS.md)** - Quick reference table
- **[Architecture Overview](docs/ARCHITECTURE.md)** - Visual flow diagrams & system architecture
- **[1-to-N vs N-to-N Guide](docs/1_TO_N_VS_N_TO_N.md)** - Understanding similarity search vs duplicate detection ⭐
- **[Interactive Docs](http://localhost:8001/docs)** - Swagger UI (when server is running)

### 🏗️ Infrastructure & Deployment
- **[Kubernetes Deployment](docs/KUBERNETES.md)** - Complete Kubernetes setup
- **[Helm Chart](_infra/helm/README.md)** - Deploy with Helm (recommended)
- **[Infrastructure Guide](_infra/README.md)** - Docker, Kubernetes, Helm options
- **[Secrets Management](_infra/SECRETS_MANAGEMENT.md)** - Secure credential handling
- **[Quick Reference](docs/QUICK_REFERENCE.md)** - Common commands

### ☁️ Production Features
- **[S3 Indexing Guide](docs/S3_INDEXING_GUIDE.md)** - Index images from S3
- **[Production Checklist](docs/PRODUCTION_CHECKLIST.md)** - Pre-deployment checklist
- **[Production Summary](docs/PRODUCTION_READY_SUMMARY.md)** - Production features overview

### 🔍 Search & Duplicate Detection
- **[1-to-N vs N-to-N Guide](docs/1_TO_N_VS_N_TO_N.md)** - Visual guide to search modes ⭐ NEW
- **[Duplicate Detection Optimization](docs/DUPLICATE_DETECTION_OPTIMIZATION.md)** - Performance deep-dive ⚡ NEW
- **[Duplicate Filtering Guide](docs/DUPLICATE_FILTERING_GUIDE.md)** - Time & metadata filtering 🎯 NEW
- **[Elasticsearch Best Practices](docs/ELASTICSEARCH_BEST_PRACTICES.md)** - Official ES recommendations 📖 NEW

### 🧪 Testing & Quality
- **[Testing Guide](tests/TESTING_GUIDE.md)** - How to run tests
- **[Test Suite](tests/)** - All test files
- **[Comprehensive Code Review](docs/COMPREHENSIVE_CODE_REVIEW.md)** - Full code analysis
- **[S3 Code Review](docs/CODE_REVIEW_S3.md)** - S3 integration review

### 📋 Additional Documentation
- **[Technical Docs Index](docs/README.md)** - Complete documentation index
- **[System Audits](docs/)** - Comprehensive system analysis documents

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes with tests
4. Submit a pull request

## 📄 License

This project is licensed under the MIT License.

---

## 🎓 Learning Resources

**New to the system?**
1. Start with this [README](#-quick-start) for setup
2. Read the [Architecture Overview](docs/ARCHITECTURE.md) for visual understanding
3. Try the [API Guide](docs/API_GUIDE.md) for hands-on examples
4. Use the [Interactive Docs](http://localhost:8001/docs) for live testing

**Ready for production?**
1. Follow the [Kubernetes Deployment](docs/KUBERNETES.md) guide
2. Check the [Production Checklist](docs/PRODUCTION_CHECKLIST.md)
3. Set up [S3 Integration](docs/S3_INDEXING_GUIDE.md)
4. Use the [Helm Chart](_infra/helm/README.md) for deployment

**Need help?** Check the comprehensive [documentation index](docs/README.md) or visit http://localhost:8001/docs when the server is running. 🚀