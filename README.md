# 🔍 Near-Duplicate Similarity Search

A **clean, high-performance** image similarity search system using advanced AI models (DINOv2, CLIP, SigLIP, EVA-02) and Elasticsearch. Built for production use with LSH optimization for maximum speed.

## ✨ Features

- 🚀 **High Performance**: LSH-optimized search handles millions of images
- 🧠 **Multi-Model Support**: DINOv2, CLIP, SigLIP, EVA-02 with ensemble combinations
- 🔍 **Duplicate Detection**: Advanced near-duplicate detection at scale
- 🌐 **Web Interface**: Beautiful, modern web UI with real-time results
- 📊 **REST API**: Complete FastAPI-based API with comprehensive endpoints
- 🐳 **Docker Ready**: Easy deployment with Docker Compose
- ⚡ **GPU Accelerated**: Automatic CUDA support for faster processing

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

## 📁 Project Structure

```
near-dup-similarity-search/
├── src/                    # Main application code
│   ├── main.py            # FastAPI application
│   ├── similarity_search.py  # Core search engine
│   ├── model_factory.py   # AI model management
│   ├── elasticsearch_utils.py  # Database integration
│   └── ...                # Other core modules
├── static/                # Web interface files
│   ├── index.html         # Main web UI
│   └── js/script.js       # Frontend JavaScript
├── tests/                 # Test files
├── config/                # Configuration files
│   ├── index_config.json  # Index settings
│   └── index_model_mappings.json  # Model mappings
├── docs/                  # Additional documentation
├── docker-compose.yml     # Elasticsearch setup
├── requirements.txt       # Python dependencies
├── run.py                # Main entry point
└── README.md             # This file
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
from src.similarity_search import CleanSimilaritySearchEngine, SearchConfig

# Create search engine
config = SearchConfig(
    model_configs=["dinov2-base", "clip-base"],  # Choose your models
    similarity_metric="weighted",
    enable_reranking=True
)
engine = CleanSimilaritySearchEngine(search_config=config, es_index="my_index")

# Add images
engine.add_images_from_directory("./my_images")

# Search for similar images
results = engine.search_similar_to_file("query.jpg", k=5, min_score=0.8)

# Find duplicates
duplicates = engine.find_duplicates(threshold=0.95)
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
- **`POST /upload`** - Upload image with LSH duplicate detection
  - Parameters: `file`, `check_for_duplicates`, `similarity_threshold`
- **`POST /search`** - Similarity search (always uses LSH optimization)
  - Parameters: `file`, `k`, `min_score`, `category_filter`, `similarity_metric`, `enable_reranking`
- **`GET /duplicates`** - Find all duplicate images in dataset
  - Parameters: `threshold`, `batch_size`, `max_results`

### 📊 Statistics & Monitoring
- **`GET /stats`** - Search engine statistics
  - Returns: dataset size, LSH stats, performance level, cache info
- **`GET /performance-guide`** - Performance recommendations based on dataset size
  - Returns: optimal settings, expected search times, recommendations

### 🤖 Models
- **`GET /models`** - List all available AI models
  - Returns: DINOv2, CLIP, SigLIP, EVA-02 models with dimensions
- **`GET /models/preview?index_name=...`** - Preview model configuration
  - Returns: suggested models based on index name pattern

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
- **`POST /rebuild-indexes`** - Rebuild LSH indexes for optimal performance
  - Returns: rebuild statistics and new index info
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

- **Search Speed**: 0.1-2 seconds depending on dataset size
- **Scalability**: Handles millions of images efficiently
- **Memory Usage**: Optimized for large datasets
- **GPU Acceleration**: Automatic CUDA support when available

## 🧪 Testing

```bash
# Run all tests
python -m pytest tests/

# Run specific test
python tests/demo_quick_test.py

# Comprehensive tests
python tests/run_comprehensive_tests.py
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