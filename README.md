# 🔍 Near-Duplicate Similarity Search

A **high-performance** image similarity search system using advanced AI models (DINOv2, CLIP, SigLIP, EVA-02) and **Elasticsearch native HNSW**. Built for production use, scalable from thousands to millions of images.

## ✨ Features

- 🚀 **High Performance**: Elasticsearch native HNSW for fast vector search
- 🧠 **Multi-Model Support**: DINOv2, CLIP, SigLIP, EVA-02 with ensemble combinations
- 🔍 **Duplicate Detection**: Advanced near-duplicate detection at scale
- 🌐 **Web Interface**: Beautiful, modern web UI with real-time results
- 📊 **REST API**: Complete FastAPI-based API with comprehensive endpoints
- 🐳 **Docker Ready**: Easy deployment with Docker Compose
- ⚡ **GPU Accelerated**: Automatic CUDA support for faster processing
- 📈 **Scalable**: Handles 30M+ images efficiently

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

# Search for similar images
results = engine.search_similar(
    query_image_path="query.jpg",
    k=10,
    min_score=0.7
)

# Find all duplicates in the index
duplicates = engine.find_all_duplicates(threshold=0.95)
```

### REST API

```bash
# Upload an image
curl -X POST "http://localhost:8001/upload" \
     -F "file=@image.jpg"

# Search for similar images
curl -X POST "http://localhost:8001/search" \
     -F "file=@query.jpg" \
     -F "k=10"

# Get system statistics
curl http://localhost:8001/stats

# Find duplicates
curl "http://localhost:8001/duplicates?threshold=0.95"
```

## 📍 API Endpoints Reference

### 🏠 Interface & Health
- **`GET /`** - Main web interface (HTML)
- **`GET /health`** - Comprehensive health check with performance metrics
  - Returns: status, models loaded, Elasticsearch health, **memory usage**, disk usage, performance recommendations

### 🔍 Search & Upload
- **`POST /upload`** - Upload image and add to index
  - Parameters: `file`, `category`, `check_for_duplicates`, `similarity_threshold`
  - Saves to: `dataset/{category}/` (organized by category)
- **`POST /search`** - Similarity search using ES HNSW
  - Parameters: `file`, `k`, `min_score`, `category_filter`
- **`GET /duplicates`** - Find all duplicate images in dataset
  - Parameters: `threshold`, `batch_size`, `max_results`

### 📊 Statistics & Monitoring
- **`GET /stats`** - Search engine statistics
  - Returns: dataset size, engine type, performance level, HNSW stats

### 🤖 Models
- **`GET /models`** - List all available AI models
  - Returns: DINOv2, CLIP, SigLIP, EVA-02 models with dimensions

### 🗂️ Index Management
- **`GET /indexes`** - List all available indexes
  - Returns: indexes with model configurations, document counts, sizes
- **`GET /indexes/info`** - Get current index information
  - Returns: detailed stats about the active index
- **`POST /indexes/create`** - Create new index with model configuration
  - Parameters: `index_name`, `model_configs` (JSON), `description`
- **`POST /indexes/switch`** - Switch to another index
  - Parameters: `index_name`
- **`DELETE /indexes/{index_name}?confirm=true`** - Delete an index
  - Parameters: `index_name` (path), `confirm=true` (query)

### ⚙️ Maintenance
- **`POST /clear-cache`** - Clear search results cache
  - Returns: success confirmation

### 📖 Interactive API Documentation
Visit **http://localhost:8001/docs** for interactive Swagger UI documentation with request/response examples.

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

### Environment Variables

Create a `.env` file for custom settings:

```bash
# Elasticsearch
ELASTICSEARCH_HOST=localhost
ELASTICSEARCH_PORT=9200

# Processing
DEVICE=auto  # auto, cpu, cuda
MAX_IMAGE_SIZE=1024

# API
API_HOST=0.0.0.0
API_PORT=8001
```

### Advanced Configuration

- **Config files**: Located in `config/` directory
- **Index settings**: `config/index_config.json`
- **Model mappings**: `config/index_model_mappings.json`

## 📊 Performance

### Search Speed (ES HNSW)

| Dataset Size | Search Time | Notes |
|--------------|-------------|-------|
| < 10K images | ~100-200ms | Very fast |
| 100K images | ~500ms-1s | Optimized |
| 1M images | ~1-2s | Excellent for scale |
| 30M+ images | ~2-4s | Production-ready |

### Key Performance Features

- **Elasticsearch HNSW**: Native vector search with automatic optimization
- **GPU Acceleration**: Automatic CUDA support for feature extraction
- **Batch Processing**: Efficient bulk operations
- **Scalability**: Linear scaling to millions of images
- **Memory Efficient**: Only loads features when needed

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

- **Logs**: Check server output for detailed error messages
- **Health Check**: Visit http://localhost:8001/health
- **API Docs**: Visit http://localhost:8001/docs
- **Additional Docs**: Check the `docs/` directory

## 📖 Documentation

- **Main README**: This file (getting started)
- **Technical Details**: `docs/` directory
- **API Reference**: Available at `/docs` endpoint when server is running
- **Testing Guide**: `tests/TESTING_GUIDE.md`

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes with tests
4. Submit a pull request

## 📄 License

This project is licensed under the MIT License.

---

**Need help?** Check the `docs/` directory for detailed technical documentation, or visit the API docs at http://localhost:8001/docs when the server is running.