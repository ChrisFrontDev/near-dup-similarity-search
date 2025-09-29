# Near-Duplicate Similarity Search

A powerful image similarity search system using a flexible multi-model architecture (DINOv2, CLIP, SigLIP, EVA-02) for superior feature extraction and Elasticsearch for vector storage. This system can detect near-duplicate images and perform efficient similarity searches across large image collections with configurable model quality.

## Features

- **Multi-Model Architecture**: Choose from DINOv2, CLIP, SigLIP, EVA-02 or use ensemble combinations
- **Configurable Model Factory**: Easily switch between models or create custom combinations
- **Advanced Similarity Metrics**: Weighted similarity scoring with category-aware boosting
- **Smart Re-ranking**: Intelligent result re-ranking for improved search quality
- **Elasticsearch Vector Storage**: Efficient vector storage and similarity search using Elasticsearch
- **Duplicate Detection**: Automatically detect and filter near-duplicate images
- **REST API**: Complete FastAPI-based web interface
- **Batch Processing**: Efficiently process entire directories of images
- **Scalable**: Designed to handle large image collections

## Quick Start

### Prerequisites

- Python 3.8+
- Docker and Docker Compose (for Elasticsearch)
- CUDA-compatible GPU (optional, for faster processing)

### 1. Clone and Setup

```bash
git clone <repository-url>
cd near-dup-similarity-search

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Start Elasticsearch

```bash
# Start Elasticsearch using Docker Compose
docker-compose up -d

# Wait for Elasticsearch to be ready (check health)
curl http://localhost:9200/_cluster/health
```

### 3. Configuration (Optional)

Create a `.env` file to customize settings:

```bash
# Elasticsearch Configuration
ELASTICSEARCH_HOST=localhost
ELASTICSEARCH_PORT=9200
ELASTICSEARCH_INDEX=image_embeddings

# Model Configuration (Legacy - see Model Factory below for new approach)
DINOV2_MODEL=facebook/dinov2-base  # Legacy setting for backward compatibility
DEVICE=auto  # auto, cpu, cuda

# New Model Factory Configuration (Recommended)
# Models are auto-selected based on index name or can be specified:
# - dinov2-small: 384D, fastest
# - dinov2-base: 768D, balanced (default)
# - dinov2-large: 1024D, high quality
# - dinov2-giant: 1536D, maximum quality
# - clip-base/large: 768D, good for cross-modal tasks
# - siglip-base/so400m: 768D/1152D, excellent for similarity
# - eva02-large: 1024D, state-of-the-art vision transformer

# Image Processing Settings
MAX_IMAGE_SIZE=1024
SIMILARITY_THRESHOLD=0.8
MAX_RESULTS=10

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000
UPLOAD_DIR=uploads
```

### 4. Run the Application

#### Option A: Use the FastAPI Web Interface

```bash
# Start the web server
python main.py

# The API will be available at http://localhost:8000
# API documentation at http://localhost:8000/docs
```

#### Option B: Use the Python API Directly

```python
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig

# Initialize the enhanced search engine with new model factory
config = SearchConfig(
    use_configurable_models=True,  # Enable new model factory
    enable_reranking=True,
    similarity_metric='weighted'
)
search_engine = EnhancedSimilaritySearchEngine(search_config=config)

# Add images from a directory
stats = search_engine.add_images_from_directory("path/to/images")

# Search for similar images
results = search_engine.search_similar_to_file("query_image.jpg", k=10)

# Find duplicates
duplicates = search_engine.find_duplicates(threshold=0.95)
```

## API Endpoints

### Image Management

- `POST /upload` - Upload and index an image
- `POST /add_directory` - Add all images from a directory
- `DELETE /remove` - Remove an image from the index

### Search

- `POST /search` - Search for similar images by uploading a query image
- `GET /search_by_path` - Search for similar images by file path
- `GET /duplicates` - Find potential duplicate images

### System

- `GET /stats` - Get system statistics
- `GET /health` - Health check endpoint
- `GET /` - API documentation

### Example API Usage

```bash
# Upload an image
curl -X POST "http://localhost:8000/upload" \
     -H "Content-Type: multipart/form-data" \
     -F "file=@image.jpg" \
     -F "check_duplicates=true"

# Search for similar images
curl -X POST "http://localhost:8000/search" \
     -H "Content-Type: multipart/form-data" \
     -F "file=@query.jpg" \
     -F "k=10" \
     -F "min_score=0.7"

# Add directory of images
curl -X POST "http://localhost:8000/add_directory" \
     -H "Content-Type: application/x-www-form-urlencoded" \
     -d "directory_path=/path/to/images&recursive=true&check_duplicates=true"

# Get system statistics
curl http://localhost:8000/stats

# Find duplicates
curl "http://localhost:8000/duplicates?threshold=0.95"
```

## Project Structure

```
near-dup-similarity-search/
├── main.py                 # FastAPI application  
├── similarity_search.py    # Main similarity search engine
├── model_factory.py        # Multi-model factory (DINOv2, CLIP, SigLIP, EVA-02)
├── easy_model_switcher.py  # Helper for testing different models
├── dinov2_extractor.py     # Legacy DINOv2 feature extraction
├── ensemble_extractor.py   # Legacy ensemble extraction
├── elasticsearch_utils.py  # Elasticsearch utilities
├── index_manager.py        # Index management utilities
├── config.py              # Configuration settings
├── example_usage.py       # Example usage script
├── requirements.txt       # Python dependencies
├── docker-compose.yml     # Elasticsearch setup
├── static/                # Web interface files
│   ├── index.html         # Main web UI
│   └── js/script.js       # Frontend JavaScript
├── uploads/              # Uploaded images directory
└── README.md             # This file
```

## Configuration Options

### Model Configuration

The system uses a flexible model factory that supports multiple architectures and ensemble combinations:

**DINOv2 Models (Self-supervised Vision Transformers):**
- `dinov2-small` - Fastest, 384-dim features
- `dinov2-base` - Balanced, 768-dim features (default)
- `dinov2-large` - High quality, 1024-dim features  
- `dinov2-giant` - Maximum quality, 1536-dim features

**CLIP Models (Multi-modal Vision-Language):**
- `clip-base` - Good general purpose, 768-dim features
- `clip-large` - Better quality, 768-dim features

**SigLIP Models (Improved CLIP-style):**
- `siglip-base` - Better than CLIP for similarity, 768-dim features
- `siglip-so400m` - Excellent for fine-grained similarity, 1152-dim features

**EVA-02 Models (State-of-the-art Vision Transformers):**
- `eva02-large` - SOTA vision transformer, 1024-dim features

**Search Configuration (New Model Factory Approach):**
- `use_configurable_models`: Enable new model factory (default: True)
- `model_configs`: List of specific models to use (e.g., ['dinov2-large', 'clip-base'])
- `enable_reranking`: Smart result re-ranking (default: True)
- `similarity_metric`: cosine, euclidean, or weighted (default: weighted)
- `feature_fusion`: How to combine multiple models (default: weighted_concat)

### Supported Image Formats

- JPEG (.jpg, .jpeg)
- PNG (.png)
- BMP (.bmp)
- TIFF (.tiff)

### Performance Considerations

- **GPU Usage**: Automatically uses CUDA if available for faster processing
- **Batch Processing**: Process multiple images efficiently using batch operations
- **Memory Management**: Large images are automatically resized to stay within memory limits
- **Index Optimization**: Elasticsearch is configured for optimal vector search performance

## Example Usage

### Basic Python Script

```python
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig

# Initialize with new model factory (recommended)
config = SearchConfig(
    use_configurable_models=True,  # Enable flexible model selection
    enable_reranking=True,
    similarity_metric='weighted'
)
engine = EnhancedSimilaritySearchEngine(search_config=config)

# Or specify custom model combinations:
# config = SearchConfig(
#     use_configurable_models=True,
#     model_configs=['dinov2-large', 'siglip-so400m'],  # High-quality combo
#     enable_reranking=True
# )

# Add images from a directory
stats = engine.add_images_from_directory(
    directory_path="./my_images",
    recursive=True,
    check_duplicates=True
)
print(f"Added {stats['added']} images, found {stats['duplicates']} duplicates")

# Search for similar images
results = engine.search_similar_to_file(
    image_path="./query.jpg",
    k=5,
    min_score=0.8
)

for result in results:
    print(f"Similar: {result['image_name']} (score: {result['score']:.3f})")

# Find all duplicates in the collection
duplicate_groups = engine.find_duplicates(threshold=0.95)
print(f"Found {len(duplicate_groups)} groups of potential duplicates")
```

### Running the Example Script

```bash
# Run the provided example
python example_usage.py
```

## Troubleshooting

### Common Issues

1. **Elasticsearch Connection Error**
   ```bash
   # Check if Elasticsearch is running
   curl http://localhost:9200/_cluster/health
   
   # Restart Elasticsearch
   docker-compose down
   docker-compose up -d
   ```

2. **CUDA Out of Memory**
   ```python
   # Use CPU mode or smaller/single models
   config = SearchConfig(
       use_configurable_models=True,
       model_configs=['dinov2-small'],  # Use fastest, smallest model
       similarity_metric="cosine"
   )
   search_engine = EnhancedSimilaritySearchEngine(
       search_config=config,
       device="cpu"
   )
   ```

3. **Large Image Processing**
   ```python
   # Images are automatically resized, but you can adjust the limit
   # in config.py or set MAX_IMAGE_SIZE environment variable
   ```

### Performance Tips

1. **Use GPU**: Ensure CUDA is available for faster feature extraction
2. **Batch Processing**: Use `add_images_from_directory()` for bulk operations  
3. **Index Optimization**: For large collections, consider increasing Elasticsearch heap size
4. **Model Selection**: 
   - Use `dinov2-small` (384D) for fastest processing
   - Use `dinov2-base` (768D) for balanced speed/quality
   - Use `siglip-so400m` (1152D) for best similarity detection
   - Use `dinov2-giant` (1536D) or ensembles for maximum quality
5. **Memory Optimization**: Single models use less RAM than ensemble combinations
6. **Index Strategy**: Create separate indexes for different quality/speed requirements

## Roadmap & Planned Improvements

### Database Migration to SQLite 📋

We're planning to migrate the model mapping storage from JSON files to SQLite for better reliability and performance:

- **🗄️ Migrate model mapping storage** - Move from JSON to SQLite database for better data integrity
- **🔧 Implement SQLite wrapper** - Create `IndexMappingStore` class with ACID transactions and proper error handling  
- **🔄 Add migration script** - Preserve existing JSON mappings during the transition
- **⚙️ Update model factory** - Replace JSON file operations with SQLite database calls

**Benefits when implemented:**
- ✅ ACID transactions (eliminates corruption risk)
- ✅ Concurrent read access for better performance
- ✅ Built-in backup/restore capabilities  
- ✅ Same simplicity as JSON files
- ✅ Better data integrity and consistency

This migration will be seamless - existing mappings will be preserved and the API won't change.

## Development

### Running Tests

```bash
# Install development dependencies
pip install pytest pytest-asyncio

# Run tests (when available)
pytest
```

### Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Acknowledgments

- Meta AI for the DINOv2 model
- Elasticsearch team for the vector search capabilities
- FastAPI team for the excellent web framework
