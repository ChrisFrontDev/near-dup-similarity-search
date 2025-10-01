"""
CLEAN FastAPI application - ALWAYS USES LSH
Simplified, high-performance API with LSH-only approach.
"""

import logging
import time
from pathlib import Path
from typing import List, Dict, Any, Optional
import shutil
import os

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Form
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .similarity_search import SimilaritySearchEngine, SearchConfig
from .index_manager import IndexManager
from .model_factory import AVAILABLE_MODELS, _mapping_manager
from .config import settings

# Setup logging FIRST
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# For image metadata extraction
try:
    from PIL import Image
    PILLOW_AVAILABLE = True
except ImportError:
    PILLOW_AVAILABLE = False
    logger.warning("Pillow not available. Image metadata extraction disabled.")

# Initialize FastAPI
app = FastAPI(
    title="Near-Duplicate Image Search",
    description="High-performance image similarity search using Elasticsearch native HNSW",
    version="3.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global variables
search_engine: Optional[SimilaritySearchEngine] = None
index_manager: Optional[IndexManager] = None

# Create upload directory
upload_dir = Path("uploads")
upload_dir.mkdir(exist_ok=True)

# Mount static files
app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")
app.mount("/dataset", StaticFiles(directory="dataset"), name="dataset")
app.mount("/static", StaticFiles(directory="static"), name="static")


# Security: Path validation and sanitization functions
def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent directory traversal attacks.
    
    Args:
        filename: Original filename from user input
        
    Returns:
        Safe filename without path components
    """
    import re
    import hashlib
    
    # Remove any directory components (handles both / and \)
    filename = os.path.basename(filename)
    
    # Remove path traversal attempts
    filename = filename.replace('..', '').replace('/', '').replace('\\', '')
    
    # Remove potentially dangerous characters, keep only alphanumeric, dots, dashes, underscores
    filename = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
    
    # Check for Windows reserved names (case-insensitive)
    windows_reserved = ['CON', 'PRN', 'AUX', 'NUL', 'COM1', 'COM2', 'COM3', 'COM4', 
                       'COM5', 'COM6', 'COM7', 'COM8', 'COM9', 'LPT1', 'LPT2', 
                       'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9']
    
    name_without_ext = filename.rsplit('.', 1)[0] if '.' in filename else filename
    if name_without_ext.upper() in windows_reserved:
        # Generate a safe random filename based on hash
        random_hash = hashlib.md5(str(time.time()).encode()).hexdigest()[:8]
        ext = filename.rsplit('.', 1)[1] if '.' in filename else 'jpg'
        filename = f"upload_{random_hash}.{ext}"
    
    # Ensure filename is not empty and doesn't start with a dot (hidden files)
    if not filename or filename.startswith('.') or len(filename) < 3:
        # Generate a safe random filename based on hash
        random_hash = hashlib.md5(str(time.time()).encode()).hexdigest()[:8]
        filename = f"upload_{random_hash}.jpg"
    
    # Limit filename length to prevent issues
    if len(filename) > 255:
        name_parts = filename.rsplit('.', 1)
        if len(name_parts) == 2:
            filename = name_parts[0][:250] + '.' + name_parts[1]
        else:
            filename = filename[:255]
    
    logger.debug(f"Sanitized filename: {filename}")
    return filename


def safe_static_url(image_path: Path) -> str:
    """
    Generate safe static URL with path validation.
    Ensures paths are within allowed directories before exposing.
    
    Args:
        image_path: Path to the image file
        
    Returns:
        Safe static URL or error path
    """
    try:
        # Define allowed directories (resolved to absolute paths)
        allowed_dirs = {
            'uploads': Path('uploads').resolve(),
            'dataset': Path('dataset').resolve()
        }
        
        # Resolve the image path to absolute path
        try:
            resolved_path = Path(image_path).resolve()
        except Exception as e:
            logger.warning(f"Could not resolve path {image_path}: {e}")
            return f"/error/invalid_path"
        
        # Check if resolved path is within any allowed directory
        for dir_name, allowed_dir in allowed_dirs.items():
            try:
                # This will raise ValueError if path is not relative to allowed_dir
                relative = resolved_path.relative_to(allowed_dir)
                
                # Path is within allowed directory - generate safe URL
                if dir_name == 'uploads':
                    return f"/uploads/{resolved_path.name}"
                else:  # dataset
                    # Use path relative to project root
                    try:
                        rel_to_cwd = resolved_path.relative_to(Path.cwd())
                        return f"/{rel_to_cwd}"
                    except ValueError:
                        # Fallback to just filename
                        return f"/dataset/{resolved_path.name}"
                        
            except ValueError:
                # Path is not relative to this allowed directory, try next
                continue
        
        # Path not in any allowed directory - security issue!
        logger.warning(f"Security: Path outside allowed directories: {image_path}")
        return f"/error/unauthorized_path"
        
    except Exception as e:
        logger.error(f"Error generating safe static URL for {image_path}: {e}")
        return f"/error/path_error"


def extract_image_metadata(file_path: Path) -> Dict[str, Any]:
    """Extract metadata from image file for quality scoring."""
    metadata = {}
    
    try:
        # Get file size
        metadata['file_size'] = os.path.getsize(file_path)
        
        # Get file format from extension
        metadata['format'] = file_path.suffix.lower().replace('.', '')
        
        # Get image dimensions if Pillow is available
        if PILLOW_AVAILABLE:
            try:
                with Image.open(file_path) as img:
                    metadata['width'] = img.width
                    metadata['height'] = img.height
                    
                    # Get additional image metadata
                    if hasattr(img, 'format'):
                        metadata['format'] = img.format.lower()
                    
                    # Calculate aspect ratio
                    if img.width and img.height:
                        metadata['aspect_ratio'] = round(img.width / img.height, 2)
                    
            except Exception as e:
                logger.warning(f"Could not extract image dimensions: {e}")
    
    except Exception as e:
        logger.warning(f"Could not extract file metadata: {e}")
    
    return metadata


@app.on_event("startup")
async def startup_event():
    """Initialize the CLEAN search engine on startup."""
    global search_engine, index_manager
    
    logger.info("🚀 Initializing Search Engine")
    
    try:
        # Initialize index manager
        index_manager = IndexManager()
        logger.info("✅ Index manager initialized")
        
        # Get current index - NO FALLBACKS!
        current_index = index_manager.current_index
        if not current_index:
            error_msg = "❌ CRITICAL: No current index configured!"
            logger.error(error_msg)
            logger.error("💡 First-time setup required. Please create an index:")
            logger.error(f"   1. Ensure Elasticsearch is running: http://{settings.elasticsearch_host}:{settings.elasticsearch_port}")
            logger.error(f"   2. Create config/index_config.json with:")
            logger.error(f'      {{"current_index": "eva02_default_v1", "last_updated": "..."}}')
            logger.error(f"   3. Start server and create index via Web UI at http://localhost:{settings.api_port}")
            logger.error(f"   4. Or use API: POST /indexes/create")
            raise ValueError(error_msg)
            
        # Validate that the current index has proper model configuration
        _mapping_manager.reload_from_file()  # Ensure latest mappings are loaded
        
        if not _mapping_manager.has_mapping(current_index):
            error_msg = f"❌ CRITICAL: Index '{current_index}' has no model configuration!"
            logger.error(error_msg)
            all_mappings = _mapping_manager.get_all_mappings()
            if all_mappings:
                logger.error(f"📋 Available configured indexes: {list(all_mappings.keys())}")
                logger.error(f"💡 Option 1: Switch to existing index in config/index_config.json")
            else:
                logger.error("📋 No model mappings found in config/index_model_mappings.json")
                logger.error(f"💡 Add mapping to config/index_model_mappings.json:")
                logger.error(f'   {{"{current_index}": ["eva02-large"]}}')
            logger.error(f"💡 Option 2: Create new index via Web UI with proper model selection")
            raise ValueError(error_msg)
        
        # Get model configuration for the current index
        model_configs = _mapping_manager.get_mapping(current_index)
        logger.info(f"✅ Using models for index '{current_index}': {model_configs}")
        
        # Check Elasticsearch connection and index existence
        try:
            index_exists = index_manager.es.indices.exists(index=current_index)
        except Exception as es_error:
            error_msg = f"❌ CRITICAL: Cannot connect to Elasticsearch: {es_error}"
            logger.error(error_msg)
            logger.error(f"💡 Please ensure Elasticsearch is running on {settings.elasticsearch_host}:{settings.elasticsearch_port}")
            raise RuntimeError(error_msg)
        
        if not index_exists:
            error_msg = f"❌ CRITICAL: Index '{current_index}' does not exist in Elasticsearch!"
            logger.error(error_msg)
            logger.error(f"💡 Please create the index using one of these methods:")
            logger.error(f"   1. Web UI: Go to http://localhost:{settings.api_port} → Index Management → Create New Index")
            logger.error(f"   2. API: POST /indexes/create with index_name='{current_index}' and model_configs={model_configs}")
            logger.error(f"   3. CLI: python -m src.index_manager create --index {current_index} --dimension 1024")
            raise ValueError(error_msg)
        
        logger.info(f"✅ Index '{current_index}' exists and is ready")
        
        # Create search config with explicit models
        config = SearchConfig(
            model_configs=model_configs,
            cache_results=True
        )
        
        # Initialize search engine
        search_engine = SimilaritySearchEngine(
            es_index=current_index,
            search_config=config,
            device=settings.device
        )
        
        logger.info("🎉 Search Engine initialized successfully")
        
    except Exception as e:
        logger.error(f"Failed to initialize CLEAN search engine: {e}")
        raise


@app.get("/")
async def get_homepage():
    """Serve the main HTML page."""
    return FileResponse('static/index.html')


@app.get("/health")
async def health_check():
    """Simple health check endpoint."""
    return True


@app.get("/health/status")
async def health_status():
    """Comprehensive health check endpoint with performance metrics."""
    health_status = {
        "status": "healthy",
        "engine_type": "ES_HNSW", 
        "uses_lsh": False,
        "uses_hnsw": True,
        "performance_level": "MAXIMUM",
        "timestamp": time.time()
    }
    
    # Check search engine health
    if search_engine is None:
        health_status["status"] = "unhealthy"
        health_status["search_engine"] = "not_initialized"
        return health_status
    else:
        health_status["search_engine"] = "initialized"
    
    # Check index manager health
    if index_manager is None:
        health_status["status"] = "unhealthy"
        health_status["index_manager"] = "not_initialized"
        return health_status
    else:
        health_status["index_manager"] = "initialized"
        health_status["current_index"] = index_manager.current_index
    
    # Check Elasticsearch health
    try:
        if hasattr(search_engine, 'vector_store') and search_engine.vector_store:
            es_health = search_engine.vector_store.es.cluster.health()
            health_status["elasticsearch"] = {
                "status": es_health.get("status", "unknown"),
                "cluster_name": es_health.get("cluster_name", "unknown"),
                "number_of_nodes": es_health.get("number_of_nodes", 0)
            }
        else:
            health_status["status"] = "unhealthy"
            health_status["elasticsearch"] = "not_connected"
    except Exception as e:
        health_status["status"] = "unhealthy"
        health_status["elasticsearch"] = f"error: {str(e)}"
    
    # Check model configuration health
    try:
        if hasattr(search_engine, 'feature_extractor'):
            model_info = search_engine.feature_extractor.get_model_info()
            health_status["models"] = {
                "loaded": model_info.get("models", []),
                "total_dimension": model_info.get("total_dimension", 0)
            }
        else:
            health_status["status"] = "unhealthy"
            health_status["models"] = "no_feature_extractor"
    except Exception as e:
        health_status["status"] = "unhealthy"
        health_status["models"] = f"error: {str(e)}"
    
    # Get performance metrics (memory, disk, etc.)
    try:
        if hasattr(search_engine, 'vector_store') and search_engine.vector_store:
            performance_metrics = search_engine.vector_store.get_performance_metrics()
            if "error" not in performance_metrics:
                health_status["performance_metrics"] = performance_metrics
            else:
                logger.warning(f"Could not get performance metrics: {performance_metrics.get('error')}")
    except Exception as e:
        logger.warning(f"Error getting performance metrics: {e}")
    
    return health_status


@app.post("/upload")
async def upload_image(
    file: UploadFile = File(...),
    check_for_duplicates: bool = Form(True),
    similarity_threshold: float = Form(0.85)
):
    """Upload image with LSH duplicate detection."""
    
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")

    # Security: Sanitize filename to prevent directory traversal
    safe_filename = sanitize_filename(file.filename)
    temp_path = upload_dir / safe_filename
    
    try:
        # Save uploaded file
        with open(temp_path, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")
    finally:
        file.file.close()

    try:
        # Extract image metadata for quality scoring
        image_metadata = extract_image_metadata(temp_path)
        
        # Combine with upload metadata
        metadata = {
            "uploaded": True, 
            "filename": file.filename,
            **image_metadata  # Add width, height, file_size, format, aspect_ratio
        }
        
        # Add image using LSH
        image_id = search_engine.add_image(
            image_path=temp_path,
            metadata=metadata,
            check_for_duplicates=check_for_duplicates,
            similarity_threshold=similarity_threshold
        )
        
        if image_id:
            return {
                "message": "Image uploaded successfully",
                "image_id": image_id,
                "filename": file.filename,
                "duplicate_check": check_for_duplicates,
                "duplicate_found": False,
                "search_method": "ES_HNSW"
            }
        else:
            return {
                "message": "Potential duplicate detected, image not added",
                "filename": file.filename,
                "duplicate_check": check_for_duplicates,
                "duplicate_found": True,
                "search_method": "ES_HNSW"
            }
            
    except Exception as e:
        logger.error(f"Error processing uploaded image {file.filename}: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing image: {e}")


@app.post("/search")
async def search_similar_images(
    file: UploadFile = File(...),
    k: int = Form(10, description="Number of results to return"),
    min_score: float = Form(0.7, description="Minimum similarity score"),
    category_filter: Optional[str] = Form(None, description="Filter by category"),
    enable_reranking: Optional[bool] = Form(True, description="Enable smart re-ranking")
):
    """Search for similar images using ES HNSW."""
    
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")

    # Security: Sanitize filename to prevent directory traversal
    safe_filename = sanitize_filename(file.filename)
    temp_path = upload_dir / f"query_{safe_filename}"
    
    try:
        # Save query file
        with open(temp_path, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save query file: {e}")
    finally:
        file.file.close()

    try:
        # Extract query image metadata for scoring
        query_metadata = extract_image_metadata(temp_path)
        logger.info(f"Query image metadata: {query_metadata}")
        
        # ALWAYS use LSH search
        results = search_engine.search_similar(
            query_image_path=temp_path,
            k=k,
            min_score=min_score,
            category_filter=category_filter,
            enable_reranking=enable_reranking
        )
        
        # Security: Add validated static URLs to results
        for result in results:
            image_path = Path(result['image_path'])
            result['static_url'] = safe_static_url(image_path)
        
        # Get current index information
        current_index = search_engine.vector_store.index_name
        model_configs = _mapping_manager.get_mapping(current_index)
        
        if len(model_configs) == 1:
            features_used = model_configs[0]
            search_type = "single_model"
        elif len(model_configs) > 1:
            features_used = " + ".join([config.upper().replace('-', '') for config in model_configs])
            search_type = "ensemble_models"
        else:
            features_used = "Unknown"
            search_type = "unknown"
        
        # Get dataset size
        try:
            stats = search_engine.get_stats()
            dataset_size = stats['dataset_size']
        except Exception:
            dataset_size = 'unknown'
        
        return {
            "query_file": file.filename,
            "results_count": len(results),
            "results": results,
            "search_type": search_type,
            "features_used": features_used,
            "similarity_metric": "cosine",  # Always cosine similarity
            "k_limit": k,
            "min_score": min_score,
            "search_method": "es_hnsw",
            "dataset_size": dataset_size,
            "performance_optimized": True,
            "engine_type": "ES_HNSW",
            "uses_lsh": False
        }

    except Exception as e:
        logger.error(f"Error in search for {file.filename}: {e}")
        raise HTTPException(status_code=500, detail=f"Search failed: {e}")
    finally:
        if temp_path.exists():
            temp_path.unlink()


@app.get("/duplicates")
async def find_duplicates(
    threshold: float = Query(0.95, description="Similarity threshold for duplicates"),
    batch_size: int = Query(100, description="Batch size for processing"),
    max_results: int = Query(None, description="Maximum results per image")
):
    """Find duplicate images using ES HNSW."""
    
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")
    
    try:
        # ALWAYS use LSH for duplicates
        duplicates = search_engine.find_all_duplicates(
            threshold=threshold,
            batch_size=batch_size,
            max_results=max_results
        )
        
        # Security: Add validated static URLs to results
        for group in duplicates:
            for item in group:
                try:
                    if 'image_path' not in item:
                        logger.warning(f"Item missing 'image_path' field: {item.get('id', 'unknown')}")
                        item['static_url'] = f"/error/missing_path_{item.get('id', 'unknown')}"
                        continue
                    
                    image_path = Path(item['image_path'])
                    item['static_url'] = safe_static_url(image_path)
                        
                except Exception as url_error:
                    logger.error(f"Error processing static URL: {url_error}")
                    item['static_url'] = f"/error/path_error_{item.get('id', 'unknown')}"
        
        # Get model information
        models_used = []
        try:
            if hasattr(search_engine.feature_extractor, 'get_model_info'):
                model_info = search_engine.feature_extractor.get_model_info()
                models_used = model_info.get("models", [])
            elif hasattr(search_engine.feature_extractor, 'model_configs'):
                models_used = list(search_engine.feature_extractor.model_configs.keys())
            else:
                models_used = ["CLEAN Models"]
        except Exception:
            models_used = ["Unknown"]
        
        return {
            "threshold": threshold,
            "duplicate_groups": len(duplicates),
            "duplicates": duplicates,
            "models_used": models_used,
            "max_results_per_image": max_results,
            "batch_size": batch_size,
            "search_method": "es_hnsw",
            "performance_level": "MAXIMUM",
            "engine_type": "ES_HNSW"
        }
    
    except Exception as e:
        logger.error(f"Error finding duplicates: {e}")
        raise HTTPException(status_code=500, detail=f"Duplicate detection failed: {e}")


@app.get("/stats")
async def get_search_stats():
    """Get comprehensive search engine statistics."""
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")
    
    try:
        stats = search_engine.get_stats()
        return {
            "status": "success",
            "stats": stats,
            "timestamp": time.time()
        }
    except Exception as e:
        logger.error(f"Error getting search stats: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting statistics: {str(e)}")


@app.post("/rebuild-indexes")
async def rebuild_search_indexes():
    """Rebuild LSH indexes for optimal performance."""
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")
    
    try:
        rebuild_results = search_engine.rebuild_indexes()
        return {
            "status": "success",
            "rebuild_results": rebuild_results,
            "timestamp": time.time()
        }
    except Exception as e:
        logger.error(f"Error rebuilding indexes: {e}")
        raise HTTPException(status_code=500, detail=f"Error rebuilding indexes: {str(e)}")


@app.post("/clear-cache")
async def clear_search_cache():
    """Clear search results cache."""
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")
    
    try:
        search_engine.clear_cache()
        return {
            "status": "success",
            "message": "Search cache cleared successfully",
            "timestamp": time.time()
        }
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")
        raise HTTPException(status_code=500, detail=f"Error clearing cache: {str(e)}")


@app.get("/performance-guide")
async def get_performance_guide():
    """Get performance information and recommendations."""
    if search_engine is None:
        raise HTTPException(status_code=500, detail="Search engine not initialized")
    
    try:
        stats = search_engine.get_stats()
        dataset_size = stats.get('dataset_size', 0)
        
        # CLEAN recommendations - always LSH
        if isinstance(dataset_size, int):
            if dataset_size >= 30_000_000:
                performance_level = "🚀 ULTRA-MAXIMUM (30M+ images)"
                expected_time = "1-5 seconds"
            elif dataset_size >= 1_000_000:
                performance_level = "🔥 MAXIMUM (1M+ images)" 
                expected_time = "0.5-3 seconds"
            elif dataset_size >= 100_000:
                performance_level = "⚡ HIGH (100K+ images)"
                expected_time = "0.2-1 seconds"
            elif dataset_size >= 10_000:
                performance_level = "✨ OPTIMIZED (10K+ images)"
                expected_time = "<1 second"
            else:
                performance_level = "📊 STANDARD (small dataset)"
                expected_time = "<0.5 seconds"
        else:
            performance_level = "🚀 MAXIMUM (unknown size)"
            expected_time = "Optimized"
        
        return {
            "engine_type": "ES_HNSW",
            "dataset_size": dataset_size,
            "performance_level": performance_level,
            "expected_time": expected_time,
            "uses_hnsw": True,
            "uses_lsh": False,
            "recommendations": [
                "✅ Using Elasticsearch native HNSW for optimal performance",
                "✅ Direct vector search with automatic index optimization",
                f"⚡ Expected search time: {expected_time}",
                "🔧 HNSW indexes automatically maintained",
                "🚀 Scales efficiently to millions of images"
            ],
            "endpoints": {
                "search": "POST /search",
                "duplicates": "GET /duplicates", 
                "stats": "GET /stats",
                "rebuild": "POST /rebuild-indexes",
                "clear_cache": "POST /clear-cache"
            }
        }
        
    except Exception as e:
        logger.error(f"Error generating performance guide: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating guide: {str(e)}")


@app.get("/models")
async def get_models_api():
    """HTTP endpoint for listing available models."""
    try:
        # Use the existing function from model_factory instead of duplicating logic
        from .model_factory import list_available_models
        models = list_available_models()
        
        return {
            "models": models,
            "total_models": len(models),
            "model_types": list(set(config.model_type for config in models.values())),
            "engine_type": "ES_HNSW"
        }
    except Exception as e:
        logger.error(f"Error listing models: {e}")
        raise HTTPException(status_code=500, detail=f"Error listing models: {str(e)}")


@app.get("/models/preview")
async def get_model_preview(index_name: str = Query(...)):
    """Preview model configuration for a given index name."""
    try:
        from .model_factory import list_available_models, calculate_feature_dimension
        
        # Try to infer from index name - NO FALLBACK
        preview_models = []
        index_lower = index_name.lower()
        
        if "dinov2-small" in index_lower or "small" in index_lower:
            preview_models = ["dinov2-small"]
        elif "dinov2-large" in index_lower or "large" in index_lower:
            preview_models = ["dinov2-large"]
        elif "dinov2-giant" in index_lower or "giant" in index_lower:
            preview_models = ["dinov2-giant"]
        elif "dinov2-base" in index_lower or "dinov2_base" in index_lower:
            preview_models = ["dinov2-base"]
        elif "clip-large" in index_lower:
            preview_models = ["clip-large"]
        elif "clip" in index_lower:
            preview_models = ["clip-base"]
        elif "siglip-so400m" in index_lower or "so400m" in index_lower:
            preview_models = ["siglip-so400m"]
        elif "siglip" in index_lower:
            preview_models = ["siglip-base"]
        elif "eva02" in index_lower or "eva" in index_lower:
            preview_models = ["eva02-large"]
        
        # NO FALLBACK - if no pattern matches, return empty preview
        if not preview_models:
            raise HTTPException(
                status_code=400, 
                detail=f"Cannot suggest model configuration for '{index_name}'. Use a descriptive name like 'my_dinov2_large_index' or 'clip_portraits'."
            )
        
        models = list_available_models()
        model_details = []
        for model_key in preview_models:
            if model_key in models:
                config = models[model_key]
                model_details.append({
                    "key": model_key,
                    "feature_dim": config.feature_dim,
                    "type": config.model_type,
                    "description": config.description
                })
        
        total_dimension = calculate_feature_dimension(preview_models)
        
        return {
            "model_details": model_details,
            "total_dimension": total_dimension,
            "fusion_method": "single" if len(preview_models) == 1 else "weighted_concat",
            "recommendation": f"Suggested '{preview_models[0]}' based on '{index_name}' name pattern"
        }
        
    except Exception as e:
        logger.error(f"Error generating model preview: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating preview: {str(e)}")


@app.post("/indexes/create")
async def create_index(
    index_name: str = Form(...),
    model_configs: str = Form(...),  # JSON string of model list
    description: str = Form("")
):
    """Create a new index with specified model configuration."""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    try:
        # Parse model configs
        import json
        model_list = json.loads(model_configs)
        
        # Validate models exist
        from .model_factory import AVAILABLE_MODELS
        invalid_models = [m for m in model_list if m not in AVAILABLE_MODELS]
        if invalid_models:
            raise HTTPException(status_code=400, detail=f"Invalid models: {invalid_models}")
        
        # Calculate feature dimension from models
        from .model_factory import calculate_feature_dimension, store_index_model_mapping
        feature_dimension = calculate_feature_dimension(model_list)
        
        # Create index using index manager
        success = index_manager.create_new_index(
            index_name=index_name,
            feature_dimension=feature_dimension,
            description=description
        )
        
        # Store model mapping if index creation succeeded
        if success:
            store_index_model_mapping(index_name, model_list)
            return {
                "status": "success",
                "index_name": index_name,
                "model_configs": model_list,
                "feature_dimension": feature_dimension,
                "description": description,
                "engine_type": "ES_HNSW"
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to create index")
            
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid model_configs JSON")
    except Exception as e:
        logger.error(f"Error creating index: {e}")
        raise HTTPException(status_code=500, detail=f"Error creating index: {str(e)}")


# Index management endpoints (simplified)
@app.get("/indexes")
async def list_indexes():
    """List available indexes."""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    try:
        indexes = index_manager.list_available_indexes()
        
        # Add model configuration info
        clean_indexes = []
        for index in indexes:
            index_name = index.get('name', '')
            model_configs = _mapping_manager.get_mapping(index_name)
            
            model_details = []
            for model_key in model_configs:
                if model_key in AVAILABLE_MODELS:
                    config = AVAILABLE_MODELS[model_key]
                    model_details.append({
                        "key": model_key,
                        "type": config.model_type,
                        "feature_dim": config.feature_dim,
                        "description": config.description
                    })
            
            clean_index = {
                **index,
                "model_configs": model_configs,
                "model_details": model_details,
                "engine_type": "CLEAN_LSH_ONLY"
            }
            clean_indexes.append(clean_index)
        
        return {
            "indexes": clean_indexes,
            "engine_type": "ES_HNSW",
            "uses_hnsw": True,
            "uses_lsh": False
        }
        
    except Exception as e:
        logger.error(f"Error listing indexes: {e}")
        raise HTTPException(status_code=500, detail=f"Error listing indexes: {str(e)}")


# Minimal HTTP wrappers for IndexManager methods (to avoid duplication)
@app.post("/indexes/switch")
async def switch_index(index_name: str = Form(...)):
    """Switch to a different index and reinitialize the search engine."""
    global search_engine
    
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    # First, switch the index configuration
    success = index_manager.switch_to_index(index_name)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to switch index")
    
    # Reinitialize the search engine with the new index
    try:
        logger.info(f"🔄 Reinitializing search engine for new index: {index_name}")
        
        # Clear old search engine's cache (simple - no LSH!)
        if search_engine is not None:
            logger.info("🧹 Clearing old search engine cache...")
            try:
                search_engine.clear_cache()
                logger.info("✅ Old cache cleared")
            except Exception as cleanup_error:
                logger.warning(f"Error during cleanup: {cleanup_error}")
        
        # Validate that the new index has proper model configuration
        _mapping_manager.reload_from_file()  # Reload mappings
        
        if not _mapping_manager.has_mapping(index_name):
            error_msg = f"Index '{index_name}' has no model configuration!"
            logger.error(error_msg)
            raise HTTPException(status_code=400, detail=error_msg)
        
        # Get model configuration for the new index
        model_configs = _mapping_manager.get_mapping(index_name)
        logger.info(f"✅ Using models for index '{index_name}': {model_configs}")
        
        # Check if index exists in Elasticsearch
        if not index_manager.es.indices.exists(index=index_name):
            error_msg = f"Index '{index_name}' does not exist in Elasticsearch!"
            logger.error(error_msg)
            raise HTTPException(status_code=404, detail=error_msg)
        
        # Create new search config with the new models
        config = SearchConfig(
            model_configs=model_configs,
            cache_results=True
        )
        
        # Reinitialize the search engine
        search_engine = SimilaritySearchEngine(
            es_index=index_name,
            search_config=config,
            device=settings.device
        )
        
        logger.info(f"✅ Successfully switched to index: {index_name}")
        
        return {
            "status": "success",
            "current_index": index_name,
            "model_configs": model_configs,
            "message": "Search engine reinitialized with new index"
        }
        
    except Exception as e:
        logger.error(f"Failed to reinitialize search engine: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to reinitialize search engine: {str(e)}")

@app.get("/indexes/info") 
async def get_index_info():
    """Minimal wrapper for IndexManager.get_index_info()"""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    info = index_manager.get_index_info()  # Uses current index
    if "error" in info:
        raise HTTPException(status_code=500, detail=info["error"])
    
    return {"exists": True, **info}

@app.delete("/indexes/{index_name}")
async def delete_index(index_name: str, confirm: bool = Query(False)):
    """Minimal wrapper for IndexManager.delete_index()"""  
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    if not confirm:
        raise HTTPException(status_code=400, detail="Add ?confirm=true to delete")
    
    success = index_manager.delete_index(index_name, confirm=True)
    if success:
        return {"status": "success", "message": f"Deleted index: {index_name}"}
    else:
        raise HTTPException(status_code=500, detail="Failed to delete index")


if __name__ == "__main__":
    logger.info("🚀 Starting Near-Duplicate Search Server")
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
        log_level="info"
    )
