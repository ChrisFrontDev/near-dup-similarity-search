# Near-Duplicate Similarity Search

A powerful image similarity search system using ensemble models (DINOv2 + CLIP) for superior feature extraction and Elasticsearch for vector storage. This system can detect near-duplicate images and perform efficient similarity searches across large image collections with enhanced search quality.

## Features

- **Ensemble Feature Extraction**: Uses multiple models (DINOv2 + CLIP) for superior image embeddings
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

# Model Configuration
DINOV2_MODEL=facebook/dinov2-base  # Options: dinov2-small, dinov2-base, dinov2-large, dinov2-giant
CLIP_MODEL=openai/clip-vit-base-patch32  # Options: clip-vit-base-patch32, clip-vit-large-patch14
DEVICE=auto  # auto, cpu, cuda
USE_ENSEMBLE=true  # Enable ensemble models for better quality
ENABLE_RERANKING=true  # Enable smart re-ranking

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

# Initialize the enhanced search engine
config = SearchConfig(use_ensemble=True, enable_reranking=True)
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
├── dinov2_extractor.py     # DINOv2 feature extraction
├── elasticsearch_utils.py  # Elasticsearch utilities
├── config.py              # Configuration settings
├── example_usage.py       # Example usage script
├── requirements.txt       # Python dependencies
├── docker-compose.yml     # Elasticsearch setup
├── uploads/              # Uploaded images directory
└── README.md             # This file
```

## Configuration Options

### Model Configuration

The system uses an ensemble approach combining multiple models for superior quality:

**DINOv2 Models:**
- `facebook/dinov2-small` - Fastest, 384-dim features
- `facebook/dinov2-base` - Balanced, 768-dim features (default)
- `facebook/dinov2-large` - Better quality, 1024-dim features
- `facebook/dinov2-giant` - Best quality, 1536-dim features

**CLIP Models:**
- `openai/clip-vit-base-patch32` - Fast, good quality (default)
- `openai/clip-vit-large-patch14` - Better quality, slower

**Search Configuration:**
- `use_ensemble`: Enable multi-model ensemble (default: True)
- `enable_reranking`: Smart result re-ranking (default: True)
- `similarity_metric`: cosine, euclidean, or weighted (default: weighted)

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

# Initialize with enhanced features
config = SearchConfig(use_ensemble=True, enable_reranking=True)
engine = EnhancedSimilaritySearchEngine(search_config=config)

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
   # Use CPU mode or smaller models
   config = SearchConfig(
       use_ensemble=False,  # Disable ensemble to save memory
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
4. **Model Selection**: Use smaller models (dinov2-small) for faster processing if quality is adequate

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
