"""
FastAPI application for image similarity search.
High-performance API using Elasticsearch native HNSW.
"""

import logging
import time
from pathlib import Path
from typing import List, Dict, Any, Optional
import numpy as np

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Form, Request, Depends
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from .similarity_search import SimilaritySearchEngine, SearchConfig
from .elasticsearch_index_manager import ESIndexManager
from .model_factory import AVAILABLE_MODELS, _mapping_manager
from .config import settings
from .security_utils import (
    validate_uploaded_file,
    sanitize_filename,
    safe_static_url,
    extract_image_metadata
)
from .s3_utils import is_s3_url, download_from_s3, extract_s3_metadata
from .exceptions import (
    SimilaritySearchError,
    IndexNotFoundError,
    FeatureExtractionError,
    VectorSearchError,
    VectorStorageError,
    ConfigurationError,
    ConnectionError as ConnError,
    get_http_status_code
)
from .health_checks import get_comprehensive_health_check

# Setup logging with centralized configuration
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper()),
    format=settings.log_format
)
logger = logging.getLogger(__name__)

# Log S3 configuration if enabled (credentials are passed directly to boto3, not via environment)
if settings.s3_enabled:
    logger.info(f"S3 integration enabled with bucket: {settings.s3_bucket_name or 'not specified'}")
    logger.info(f"AWS region: {settings.aws_default_region}")

# Initialize FastAPI with configuration
app = FastAPI(
    title=settings.api_title,
    description="High-performance image similarity search using Elasticsearch native HNSW",
    version=settings.api_version
)

# CORS middleware with secure configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

# Global exception handler for custom exceptions
@app.exception_handler(SimilaritySearchError)
async def similarity_search_exception_handler(request: Request, exc: SimilaritySearchError):
    """Handle custom similarity search exceptions."""
    status_code = get_http_status_code(exc)
    logger.error(
        "Application error occurred",
        extra={
            "error_type": type(exc).__name__,
            "error_message": exc.message,
            "status_code": status_code,
            "path": request.url.path,
            "details": exc.details
        }
    )
    return JSONResponse(
        status_code=status_code,
        content={
            "error": type(exc).__name__,
            "message": exc.message,
            "details": exc.details
        }
    )

# Global variables
search_engine: Optional[SimilaritySearchEngine] = None
index_manager: Optional[ESIndexManager] = None

# Use system temp directory for query images (auto-cleanup by OS)
import tempfile
temp_dir = Path(tempfile.gettempdir()) / "near_dup_search_queries"
temp_dir.mkdir(exist_ok=True)

# Local development uploads directory (for testing only, production uses S3)
# Use absolute path to ensure it works regardless of current working directory
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
uploads_dir = PROJECT_ROOT / "temp_uploads"
uploads_dir.mkdir(parents=True, exist_ok=True)
logger.info(f"Upload directory configured at: {uploads_dir}")

# Mount static files (using absolute paths)
app.mount("/dataset", StaticFiles(directory=str(PROJECT_ROOT / "dataset")), name="dataset")
app.mount("/temp_uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")
app.mount("/static", StaticFiles(directory=str(PROJECT_ROOT / "static")), name="static")


# =============================================================================
# DEPENDENCY INJECTION PROVIDERS
# =============================================================================
# These functions provide dependencies to endpoints via FastAPI's DI system.
# Benefits:
# - Eliminates repeated "if None" checks in every endpoint
# - Makes testing easier (use app.dependency_overrides)
# - Self-documents what each endpoint needs
# - Centralizes error handling and lifecycle management


def get_search_engine() -> SimilaritySearchEngine:
    """
    Dependency provider for the search engine.
    
    Returns:
        The initialized SimilaritySearchEngine instance
        
    Raises:
        HTTPException: 503 if search engine is not initialized
        
    Usage:
        @app.post("/endpoint")
        async def my_endpoint(
            engine: SimilaritySearchEngine = Depends(get_search_engine)
        ):
            results = engine.search_similar(...)
            
    Testing:
        # Override for testing
        app.dependency_overrides[get_search_engine] = lambda: mock_engine
    """
    if search_engine is None:
        logger.error("Search engine accessed before initialization")
        raise HTTPException(
            status_code=503,
            detail="Search engine not initialized. Service is starting up, please retry in a moment."
        )
    return search_engine


def get_index_manager() -> ESIndexManager:
    """
    Dependency provider for the index manager.
    
    Returns:
        The initialized ESIndexManager instance
        
    Raises:
        HTTPException: 503 if index manager is not initialized
        
    Usage:
        @app.post("/endpoint")
        async def my_endpoint(
            manager: ESIndexManager = Depends(get_index_manager)
        ):
            indexes = manager.list_available_indexes()
    """
    if index_manager is None:
        logger.error("Index manager accessed before initialization")
        raise HTTPException(
            status_code=503,
            detail="Index manager not initialized. Service is starting up, please retry in a moment."
        )
    return index_manager


def get_healthy_search_engine(
    search_engine: SimilaritySearchEngine = Depends(get_search_engine)
) -> SimilaritySearchEngine:
    """
    Dependency that ensures search engine is not only initialized but also healthy.
    
    Performs additional health checks beyond just initialization.
    
    Args:
        search_engine: The search engine (injected dependency)
        
    Returns:
        The healthy search engine
        
    Raises:
        HTTPException: 503 if Elasticsearch is unreachable
        
    Usage:
        Use this for critical endpoints that need guaranteed connectivity.
    """
    # Quick ping to Elasticsearch
    try:
        if hasattr(search_engine, 'vector_store') and search_engine.vector_store:
            if not search_engine.vector_store.es.ping():
                raise HTTPException(
                    status_code=503,
                    detail="Elasticsearch cluster unreachable"
                )
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=503,
            detail=f"Search engine health check failed: {str(e)}"
        )
    
    return search_engine


def get_current_index_name(
    index_manager: ESIndexManager = Depends(get_index_manager)
) -> str:
    """
    Dependency that provides the current index name.
    
    Args:
        index_manager: The index manager (injected dependency)
        
    Returns:
        Current index name
        
    Raises:
        HTTPException: 500 if no current index is set
    """
    if not index_manager.current_index:
        raise HTTPException(
            status_code=500,
            detail="No current index configured. Please create or select an index first."
        )
    return index_manager.current_index


# =============================================================================
# HELPER FUNCTIONS (used internally, not as dependencies)
# =============================================================================


def validate_index_configuration(index_manager: ESIndexManager) -> str:
    """
    Validate that a current index is configured.
    
    Args:
        index_manager: The index manager instance
        
    Returns:
        The current index name
        
    Raises:
        ConfigurationError: If no index is configured
    """
    current_index = index_manager.current_index
    if not current_index:
        logger.error(
            "No current index configured",
            extra={
                "elasticsearch_url": f"http://{settings.elasticsearch_host}:{settings.elasticsearch_port}",
                "api_port": settings.api_port
            }
        )
        raise ConfigurationError(
            "No current index configured. Please create an index via the Web UI or API.",
            details={
                "setup_url": f"http://localhost:{settings.api_port}",
                "elasticsearch_url": f"http://{settings.elasticsearch_host}:{settings.elasticsearch_port}"
            }
        )
    
    return current_index


def validate_model_mapping(current_index: str) -> List[str]:
    """
    Validate that the current index has proper model configuration.
    
    Args:
        current_index: The index name to validate
        
    Returns:
        List of model configurations
        
    Raises:
        ConfigurationError: If model mapping is missing
    """
    _mapping_manager.reload_from_file()
    
    if not _mapping_manager.has_mapping(current_index):
        all_mappings = _mapping_manager.get_all_mappings()
        logger.error(
            "Index has no model configuration",
            extra={
                "index": current_index,
                "available_mappings": list(all_mappings.keys())
            }
        )
        raise ConfigurationError(
            f"Index '{current_index}' has no model configuration",
            details={
                "index": current_index,
                "available_indexes": list(all_mappings.keys())
            }
        )
    
    model_configs = _mapping_manager.get_mapping(current_index)
    logger.info(
        "Model configuration validated",
        extra={"index": current_index, "models": model_configs}
    )
    return model_configs


def verify_elasticsearch_connection(index_manager: ESIndexManager, current_index: str) -> None:
    """
    Verify Elasticsearch connection and index existence.
    
    Args:
        index_manager: The index manager instance
        current_index: The index name to check
        
    Raises:
        ConnectionError: If cannot connect to Elasticsearch
        IndexNotFoundError: If index doesn't exist
    """
    try:
        index_exists = index_manager.es.indices.exists(index=current_index)
    except Exception as es_error:
        logger.error(
            "Cannot connect to Elasticsearch",
            extra={
                "host": settings.elasticsearch_host,
                "port": settings.elasticsearch_port,
                "error": str(es_error)
            }
        )
        raise ConnError(
            "Cannot connect to Elasticsearch",
            details={
                "host": settings.elasticsearch_host,
                "port": settings.elasticsearch_port
            }
        )
    
    if not index_exists:
        logger.error(
            "Index does not exist in Elasticsearch",
            extra={"index": current_index}
        )
        raise IndexNotFoundError(
            f"Index '{current_index}' does not exist",
            details={"index": current_index}
        )
    
    logger.info("Elasticsearch connection verified", extra={"index": current_index})


def initialize_search_engine_instance(current_index: str, model_configs: List[str]) -> SimilaritySearchEngine:
    """
    Initialize the search engine instance.
    
    Args:
        current_index: The index name
        model_configs: List of model configurations
        
    Returns:
        Initialized SimilaritySearchEngine
    """
    config = SearchConfig(
        model_configs=model_configs,
        cache_results=settings.cache_enabled
    )
    
    engine = SimilaritySearchEngine(
        es_index=current_index,
        search_config=config,
        device=settings.device
    )
    
    logger.info("Search engine initialized successfully")
    return engine


@app.on_event("startup")
async def startup_event():
    """Initialize the search engine on startup."""
    global search_engine, index_manager
    
    logger.info("Initializing search engine", extra={"version": settings.api_version})
    
    try:
        # Initialize index manager
        index_manager = ESIndexManager()
        logger.info("Index manager initialized")
        
        # Validate configuration
        current_index = validate_index_configuration(index_manager)
        model_configs = validate_model_mapping(current_index)
        verify_elasticsearch_connection(index_manager, current_index)
        
        # Initialize search engine
        search_engine = initialize_search_engine_instance(current_index, model_configs)
        
        logger.info(
            "Application startup complete",
            extra={
                "index": current_index,
                "models": model_configs,
                "device": settings.device
            }
        )
        
    except Exception as e:
        logger.exception(
            "Failed to initialize search engine",
            extra={"error_type": type(e).__name__}
        )
        raise


@app.get("/")
async def get_homepage():
    """Serve the main HTML page."""
    return FileResponse('static/index.html')


@app.get("/health")
async def health_check():
    """
    Kubernetes liveness probe endpoint.
    Fast and simple - just checks if the service is responding.
    Returns HTTP 200 if the process can respond.
    """
    return {"status": "healthy"}


@app.get("/health/ready")
async def readiness_check():
    """
    Kubernetes readiness probe endpoint.
    Checks if the application can serve traffic.
    Returns HTTP 200 if ready, HTTP 503 if not ready.
    """
    try:
        # Check if critical components are initialized
        if search_engine is None:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "reason": "search_engine_not_initialized"
                }
            )
        
        if index_manager is None:
            return JSONResponse(
                status_code=503,
                content={
                    "status": "not_ready",
                    "reason": "index_manager_not_initialized"
                }
            )
        
        # Quick Elasticsearch connectivity check
        if hasattr(search_engine, 'vector_store') and search_engine.vector_store:
            try:
                if not search_engine.vector_store.es.ping():
                    return JSONResponse(
                        status_code=503,
                        content={
                            "status": "not_ready",
                            "reason": "elasticsearch_unreachable"
                        }
                    )
            except Exception as es_error:
                logger.warning(f"Elasticsearch ping failed: {es_error}")
                return JSONResponse(
                    status_code=503,
                    content={
                        "status": "not_ready",
                        "reason": "elasticsearch_error",
                        "details": str(es_error)
                    }
                )
        
        # All critical components ready
        return JSONResponse(
            status_code=200,
            content={"status": "ready"}
        )
        
    except Exception as e:
        logger.exception("Readiness check failed")
        return JSONResponse(
            status_code=503,
            content={
                "status": "not_ready",
                "error": str(e)
            }
        )


@app.get("/health/status")
async def health_status():
    """
    Comprehensive health check endpoint with detailed metrics.
    Suitable for monitoring dashboards and detailed diagnostics.
    Returns HTTP 200 for healthy/degraded, HTTP 503 for unhealthy.
    """
    try:
        health = get_comprehensive_health_check(
            search_engine=search_engine,
            index_manager=index_manager
        )
        
        # Add additional metadata
        health["engine_type"] = "ES_HNSW"
        health["uses_hnsw"] = True
        health["performance_level"] = "MAXIMUM"
        
        # Return proper HTTP status codes for Kubernetes
        status = health.get("status", "unknown")
        
        if status == "unhealthy":
            # Cannot serve traffic - remove from service
            return JSONResponse(
                status_code=503,
                content=health
            )
        elif status in ["healthy", "degraded"]:
            # Can serve traffic (maybe slower if degraded)
            return JSONResponse(
                status_code=200,
                content=health
            )
        else:
            # Unknown state - be safe, mark as unhealthy
            logger.warning(f"Unknown health status: {status}")
            return JSONResponse(
                status_code=503,
                content=health
            )
        
    except Exception as e:
        logger.exception("Error performing health check")
        # Exception means we can't determine health - mark as unhealthy
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "error": str(e),
                "timestamp": time.time()
            }
        )


@app.post("/upload")
async def upload_image(
    file: UploadFile = File(...),
    category: Optional[str] = Form(None),
    check_for_duplicates: bool = Form(True),
    similarity_threshold: float = Form(0.85),
    search_engine: SimilaritySearchEngine = Depends(get_search_engine)
):
    """
    Upload image and add to index.
    
    Local dev: Saves to temp_uploads/ (temporary, for testing only)
    Production: Use image_path parameter with S3 URL instead
    
    Args:
        file: Image file to upload
        category: Optional category for the image
        check_for_duplicates: Whether to check for duplicates before adding
        similarity_threshold: Threshold for duplicate detection
        search_engine: Search engine (injected via DI)
    """

    # Validate file (size, type)
    file_content = await validate_uploaded_file(file, purpose="upload")
    
    # Security: Sanitize filename
    safe_filename = sanitize_filename(file.filename)
    
    # Save to temp uploads directory (local dev only)
    upload_category = category or "dev"
    upload_path = uploads_dir / upload_category
    
    # Ensure upload directory exists
    try:
        upload_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Upload path ensured: {upload_path}")
    except Exception as mkdir_error:
        logger.error(f"Failed to create upload directory {upload_path}: {mkdir_error}")
        raise HTTPException(status_code=500, detail=f"Failed to create upload directory: {mkdir_error}")
    
    final_path = upload_path / safe_filename
    logger.info(f"Saving uploaded file to: {final_path}")
    
    try:
        # Save uploaded file (already read into file_content)
        with open(final_path, "wb") as file_object:
            file_object.write(file_content)
        logger.info(f"Successfully saved file: {final_path}")
    except Exception as e:
        logger.error(f"Failed to save file {final_path}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")

    try:
        # Extract image metadata
        image_metadata = extract_image_metadata(final_path)
        
        # Combine with upload metadata
        metadata = {
            "category": upload_category,
            "uploaded_via_api": True, 
            "filename": file.filename,
            **image_metadata
        }
        
        # Add image to index (may raise FeatureExtractionError or VectorStorageError)
        image_id = search_engine.add_image(
            image_path=final_path,
            metadata=metadata,
            check_for_duplicates=check_for_duplicates,
            similarity_threshold=similarity_threshold
        )
        
        if image_id:
            return {
                "message": "Image uploaded and indexed successfully",
                "image_id": image_id,
                "filename": file.filename,
                "path": str(final_path),
                "category": upload_category,
                "duplicate_check": check_for_duplicates,
                "duplicate_found": False
            }
        else:
            # Duplicate found - delete the uploaded file
            final_path.unlink()
            return {
                "message": "Duplicate detected - image not added",
                "filename": file.filename,
                "duplicate_check": check_for_duplicates,
                "duplicate_found": True
            }
    
    except (FeatureExtractionError, VectorStorageError) as e:
        # Clean up file on feature extraction or storage errors
        if final_path.exists():
            final_path.unlink()
        # Exception will be handled by global exception handler
        raise
    
    except Exception as e:
        # Clean up file on unexpected errors
        if final_path.exists():
            final_path.unlink()
        logger.error(f"Unexpected error processing uploaded image {file.filename}: {e}")
        raise HTTPException(status_code=500, detail=f"Unexpected error processing image: {str(e)}")


@app.post("/index-from-s3")
async def index_image_from_s3(
    s3_url: str = Form(..., description="S3 URL of the image"),
    category: Optional[str] = Form(None, description="Image category"),
    check_for_duplicates: bool = Form(True),
    similarity_threshold: float = Form(0.85),
    metadata: Optional[Dict[str, Any]] = Form(None, description="Additional metadata as JSON"),
    search_engine: SimilaritySearchEngine = Depends(get_search_engine)
):
    """
    Index an image from S3 URL (production workflow).
    
    Downloads the image temporarily, extracts features, stores S3 URL in index.
    The image is NOT saved locally - only S3 URL is stored.
    
    Args:
        s3_url: S3 URL of the image
        category: Optional image category
        check_for_duplicates: Whether to check for duplicates
        similarity_threshold: Threshold for duplicate detection
        metadata: Additional metadata as JSON
        search_engine: Search engine (injected via DI)
        
    Example:
        curl -X POST "http://localhost:8000/index-from-s3" \\
          -F "s3_url=s3://my-bucket/images/photo.jpg" \\
          -F "category=products"
    """
    
    # Validate S3 URL format
    if not is_s3_url(s3_url):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid S3 URL format. Expected s3://bucket/key or https://... format, got: {s3_url}"
        )
    
    local_temp_file = None
    
    try:
        # Extract S3 metadata
        s3_metadata = extract_s3_metadata(s3_url)
        
        logger.info(
            "Indexing image from S3",
            extra={
                "s3_url": s3_url,
                "bucket": s3_metadata["bucket"],
                "key": s3_metadata["key"]
            }
        )
        
        # Download from S3 to temporary file
        local_temp_file = download_from_s3(s3_url)
        
        # Validate downloaded file
        if not local_temp_file.exists() or local_temp_file.stat().st_size == 0:
            raise HTTPException(status_code=500, detail="Failed to download from S3")
        
        # Extract features (using local temp file)
        logger.info(f"Extracting features from downloaded S3 image")
        
        # Prepare metadata (combine S3 metadata with user metadata)
        combined_metadata = {
            "s3_url": s3_url,
            "bucket": s3_metadata["bucket"],
            "s3_key": s3_metadata["key"],
            "category": category or "s3_uploaded",
            "source": "s3",
            "filename": s3_metadata["filename"],
            **(metadata or {})
        }
        
        # Extract image metadata (dimensions, etc.)
        image_metadata = extract_image_metadata(local_temp_file)
        combined_metadata.update(image_metadata)
        
        # Add to index (uses temp file for features, but stores S3 URL as image_path)
        # This is the key: we extract features from local temp, but store S3 URL
        features = search_engine.feature_extractor.extract_features(str(local_temp_file))
        
        if features is None:
            raise HTTPException(status_code=422, detail="Failed to extract features from image")
        
        # Check for duplicates if requested
        if check_for_duplicates:
            similar_images = search_engine.search_by_features(
                features, k=1, min_score=similarity_threshold
            )
            
            if similar_images and similar_images[0]["score"] >= similarity_threshold:
                return {
                    "message": "Duplicate detected - image not added",
                    "s3_url": s3_url,
                    "duplicate_check": True,
                    "duplicate_found": True,
                    "similar_image": similar_images[0]
                }
        
        # Store in Elasticsearch with S3 URL as image_path
        doc_id = search_engine.vector_store.add_image_features(
            image_path=s3_url,  # Store S3 URL, not local path!
            features=np.array(features),
            metadata=combined_metadata,
            refresh=True
        )
        
        logger.info(
            "Successfully indexed S3 image",
            extra={
                "s3_url": s3_url,
                "doc_id": doc_id
            }
        )
        
        return {
            "message": "Image indexed successfully from S3",
            "image_id": doc_id,
            "s3_url": s3_url,
            "bucket": s3_metadata["bucket"],
            "key": s3_metadata["key"],
            "filename": s3_metadata["filename"],
            "category": combined_metadata["category"],
            "duplicate_check": check_for_duplicates,
            "duplicate_found": False
        }
        
    except ImportError as e:
        raise HTTPException(
            status_code=500,
            detail="boto3 is required for S3 support. Install with: pip install boto3"
        )
    except ValueError as e:
        # File size, invalid URL, or validation errors
        logger.warning(
            "S3 validation error",
            extra={"s3_url": s3_url, "error": str(e)}
        )
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        # S3 access denied
        logger.error(
            "S3 permission denied",
            extra={"s3_url": s3_url, "error": str(e)}
        )
        raise HTTPException(status_code=403, detail=str(e))
    except HTTPException:
        raise  # Re-raise HTTPExceptions as-is
    except Exception as e:
        logger.error(
            "Unexpected error indexing image from S3",
            extra={"s3_url": s3_url, "error": str(e), "error_type": type(e).__name__}
        )
        raise HTTPException(
            status_code=500,
            detail=f"Error indexing image from S3: {str(e)}"
        )
    finally:
        # Clean up temporary file
        if local_temp_file and local_temp_file.exists():
            try:
                local_temp_file.unlink()
                logger.debug(f"Cleaned up temp file: {local_temp_file}")
            except Exception as cleanup_error:
                logger.warning(f"Failed to clean up temp file: {cleanup_error}")


@app.post("/search")
async def search_similar_images(
    file: UploadFile = File(...),
    k: int = Form(10, description="Number of results to return"),
    min_score: float = Form(0.7, description="Minimum similarity score"),
    category_filter: Optional[str] = Form(None, description="Filter by category"),
    search_engine: SimilaritySearchEngine = Depends(get_healthy_search_engine)
):
    """
    Search for similar images using ES HNSW (1-to-N comparison).
    
    Compares the uploaded query image against all images in the database.
    Returns the top K most similar images.
    
    Args:
        file: Query image file
        k: Number of results to return
        min_score: Minimum similarity score (0.0-1.0)
        category_filter: Optional category filter
        search_engine: Search engine with health check (injected via DI)
    
    Note: Uses get_healthy_search_engine to ensure Elasticsearch is reachable.
    """

    # Validate file (size, type)
    file_content = await validate_uploaded_file(file, purpose="search")

    # Security: Sanitize filename to prevent directory traversal
    safe_filename = sanitize_filename(file.filename)
    temp_path = temp_dir / f"query_{safe_filename}"
    
    try:
        # Save query file (already read into file_content)
        with open(temp_path, "wb") as file_object:
            file_object.write(file_content)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save query file: {e}")

    try:
        # Extract query image metadata
        query_metadata = extract_image_metadata(temp_path)
        logger.info(
            "Processing search query",
            extra={
                "query_filename": file.filename,
                "k": k,
                "min_score": min_score,
                "metadata": query_metadata
            }
        )
        
        # Search using ES HNSW (may raise FeatureExtractionError or VectorSearchError)
        results = search_engine.search_similar(
            query_image_path=temp_path,
            k=k,
            min_score=min_score,
            category_filter=category_filter
        )
        
        # Security: Add validated static URLs to results
        for result in results:
            # Don't convert S3 URLs to Path - it corrupts them (s3:// becomes s3:/)
            image_path = result['image_path']
            if not str(image_path).startswith('s3://'):
                image_path = Path(image_path)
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
        
        logger.info(
            "Search completed successfully",
            extra={
                "query_filename": file.filename,
                "results_count": len(results),
                "search_type": search_type
            }
        )
        
        return {
            "query_file": file.filename,
            "results_count": len(results),
            "results": results,
            "search_type": search_type,
            "features_used": features_used,
            "similarity_metric": "cosine",
            "k_limit": k,
            "min_score": min_score,
            "search_method": "es_hnsw",
            "dataset_size": dataset_size,
            "performance_optimized": True,
            "engine_type": "ES_HNSW"
        }

    except (FeatureExtractionError, VectorSearchError):
        # Custom exceptions are handled by the global exception handler
        raise
    except FileNotFoundError as e:
        # This shouldn't happen as we create the temp file, but handle it anyway
        logger.error(f"Query image file not found: {e}")
        raise HTTPException(status_code=500, detail="Internal error: query image file missing")
    except Exception as e:
        logger.exception(
            "Unexpected error during search",
            extra={"query_filename": file.filename}
        )
        raise HTTPException(
            status_code=500,
            detail=f"Unexpected error occurred during search: {str(e)}"
        )
    finally:
        if temp_path.exists():
            temp_path.unlink()


@app.post("/search-s3")
async def search_similar_images_s3(
    s3_url: str = Form(..., description="S3 URL of the query image"),
    k: int = Form(10, description="Number of results to return"),
    min_score: float = Form(0.7, description="Minimum similarity score"),
    category_filter: Optional[str] = Form(None, description="Filter by category"),
    search_engine: SimilaritySearchEngine = Depends(get_healthy_search_engine)
):
    """
    Search for similar images using an S3 URL as the query.
    
    Downloads the image from S3 temporarily, extracts features, and searches
    for similar images in the index.
    
    Args:
        s3_url: S3 URL of the query image (e.g., s3://bucket/path/image.jpg)
        k: Number of results to return
        min_score: Minimum similarity score (0.0-1.0)
        category_filter: Optional category filter
        search_engine: Search engine with health check (injected via DI)
    
    Example:
        curl -X POST "http://localhost:8000/search-s3" \\
          -F "s3_url=s3://my-bucket/query-image.jpg" \\
          -F "k=5" \\
          -F "min_score=0.8"
    
    Returns:
        Search results with similar images
    """
    # Validate S3 URL
    if not is_s3_url(s3_url):
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid S3 URL format: {s3_url}. Expected s3://bucket/key"
        )
    
    local_file = None
    try:
        # Download from S3 to temporary location
        logger.info(f"Downloading query image from S3: {s3_url}")
        local_file = download_from_s3(s3_url)
        
        # Extract query image metadata
        query_metadata = extract_image_metadata(local_file)
        logger.info(
            "Processing S3 search query",
            extra={
                "s3_url": s3_url,
                "k": k,
                "min_score": min_score,
                "metadata": query_metadata
            }
        )
        
        # Search for similar images
        results = search_engine.search_similar(
            query_image_path=local_file,
            k=k,
            min_score=min_score,
            category_filter=category_filter if category_filter else None
        )
        
        # Security: Add validated static URLs to results
        for result in results:
            # Don't convert S3 URLs to Path - it corrupts them (s3:// becomes s3:/)
            image_path = result['image_path']
            if not str(image_path).startswith('s3://'):
                image_path = Path(image_path)
            result['static_url'] = safe_static_url(image_path)
        
        # Get search type from metadata
        search_type = "1-to-N (ES HNSW)"
        features_used = search_engine.feature_extractor.get_model_info()['models'] if hasattr(search_engine.feature_extractor, 'get_model_info') else []
        
        # Get dataset size
        try:
            stats = search_engine.get_stats()
            dataset_size = stats.get('dataset_size', 'unknown')
        except:
            dataset_size = 'unknown'
        
        logger.info(
            "S3 search completed successfully",
            extra={
                "s3_url": s3_url,
                "results_count": len(results),
                "search_type": search_type
            }
        )
        
        return {
            "query_s3_url": s3_url,
            "results_count": len(results),
            "results": results,
            "search_type": search_type,
            "features_used": features_used,
            "similarity_metric": "cosine",
            "k_limit": k,
            "min_score": min_score,
            "search_method": "es_hnsw",
            "dataset_size": dataset_size,
            "performance_optimized": True,
            "engine_type": "ES_HNSW"
        }
    
    except (FeatureExtractionError, VectorSearchError):
        # Custom exceptions are handled by the global exception handler
        raise
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"S3 file not found: {str(e)}")
    except Exception as e:
        logger.error(f"Error processing S3 search: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing S3 search: {str(e)}")
    finally:
        # Clean up temporary downloaded file
        if local_file and local_file.exists():
            local_file.unlink()
            logger.debug(f"Cleaned up temporary file: {local_file}")


@app.get("/duplicates")
async def find_duplicates(
    threshold: float = Query(0.95, description="Similarity threshold for duplicates (0.0-1.0)"),
    batch_size: int = Query(1000, description="Batch size for scroll processing"),
    max_results: int = Query(None, description="Maximum results per image (ES query method only)"),
    use_clustering: Optional[bool] = Query(None, description="Force clustering (True) or ES queries (False). None=auto-detect"),
    hours: Optional[int] = Query(None, description="Filter by last N hours"),
    days: Optional[int] = Query(None, description="Filter by last N days"),
    start_date: Optional[str] = Query(None, description="Filter start date (ISO format: 2024-01-01)"),
    end_date: Optional[str] = Query(None, description="Filter end date (ISO format: 2024-12-31)"),
    category: Optional[str] = Query(None, description="Filter by category metadata"),
    search_engine: SimilaritySearchEngine = Depends(get_search_engine)
):
    """
    Find duplicate images across entire dataset (N-to-N comparison).
    
    Compares ALL images in the database against ALL images to find duplicate groups.
    This is fundamentally different from /search which compares ONE query image
    against the database (1-to-N comparison).
    
    Automatically uses clustering for datasets >= 5,000 images for better performance.
    
    Args:
        threshold: Similarity threshold (0.95 = 95% similar)
        batch_size: Batch size for scroll processing
        max_results: Max results per image (ES query method only)
        use_clustering: Force method selection (None=auto-detect)
        hours: Filter by last N hours
        days: Filter by last N days
        start_date: Filter start date (ISO format)
        end_date: Filter end date (ISO format)
        category: Filter by category metadata
        search_engine: Search engine (injected via DI)
        
    Examples:
        - Find all duplicates: /duplicates
        - Last 24 hours: /duplicates?hours=24
        - Last 7 days: /duplicates?days=7
        - Specific category: /duplicates?category=product
        - Combined: /duplicates?days=7&category=fashion&threshold=0.90
    """
    
    try:
        # Build time filter
        time_filter = None
        if hours is not None:
            time_filter = {"hours": hours}
        elif days is not None:
            time_filter = {"days": days}
        elif start_date or end_date:
            time_filter = {}
            if start_date:
                time_filter["start"] = start_date
            if end_date:
                time_filter["end"] = end_date
        
        # Build metadata filters
        metadata_filters = None
        if category:
            metadata_filters = {"category": category}
        
        # Find duplicates with filters
        duplicates = search_engine.find_duplicates(
            threshold=threshold,
            batch_size=batch_size,
            max_results_per_image=max_results,
            use_clustering=use_clustering,
            time_filter=time_filter,
            metadata_filters=metadata_filters
        )
        
        # Security: Add validated static URLs to results
        for group in duplicates:
            for item in group:
                try:
                    if 'image_path' not in item:
                        logger.warning(f"Item missing 'image_path' field: {item.get('id', 'unknown')}")
                        item['static_url'] = f"/error/missing_path_{item.get('id', 'unknown')}"
                        continue
                    
                    # Don't convert S3 URLs to Path - it corrupts them (s3:// becomes s3:/)
                    image_path = item['image_path']
                    if not str(image_path).startswith('s3://'):
                        image_path = Path(image_path)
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
        
        # Count total images in duplicate groups
        total_images = sum(len(group) for group in duplicates)
        
        return {
            "threshold": threshold,
            "duplicate_groups": len(duplicates),
            "total_images_in_groups": total_images,
            "duplicates": duplicates,
            "models_used": models_used,
            "filters_applied": {
                "time_filter": time_filter,
                "category": category,
                "metadata_filters": metadata_filters
            },
            "method_used": "clustering" if (use_clustering or (use_clustering is None and total_images >= 5000)) else "es_queries",
            "max_results_per_image": max_results,
            "batch_size": batch_size,
            "search_method": "es_hnsw",
            "performance_level": "OPTIMIZED"
        }
    
    except Exception as e:
        logger.error(f"Error finding duplicates: {e}")
        raise HTTPException(status_code=500, detail=f"Duplicate detection failed: {e}")


@app.get("/stats")
async def get_search_stats(
    search_engine: SimilaritySearchEngine = Depends(get_search_engine)
):
    """
    Get comprehensive search engine statistics.
    
    Args:
        search_engine: Search engine (injected via DI)
    """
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


@app.post("/clear-cache")
async def clear_search_cache(
    search_engine: SimilaritySearchEngine = Depends(get_search_engine)
):
    """
    Clear search results cache.
    
    Args:
        search_engine: Search engine (injected via DI)
    """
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


@app.post("/indexes/create")
async def create_index(
    index_name: str = Form(...),
    model_configs: str = Form(...),  # JSON string of model list
    description: str = Form(""),
    index_manager: ESIndexManager = Depends(get_index_manager)
):
    """
    Create a new index with specified model configuration.
    
    Args:
        index_name: Name for the new index
        model_configs: JSON string of model list
        description: Optional description
        index_manager: Index manager (injected via DI)
    """
    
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
async def list_indexes(
    index_manager: ESIndexManager = Depends(get_index_manager)
):
    """
    List available indexes.
    
    Args:
        index_manager: Index manager (injected via DI)
    """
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
                "engine_type": "ES_HNSW"
            }
            clean_indexes.append(clean_index)
        
        return {
            "indexes": clean_indexes,
            "engine_type": "ES_HNSW",
            "uses_hnsw": True
        }
        
    except Exception as e:
        logger.error(f"Error listing indexes: {e}")
        raise HTTPException(status_code=500, detail=f"Error listing indexes: {str(e)}")


# Minimal HTTP wrappers for ESIndexManager methods (to avoid duplication)
@app.post("/indexes/switch")
async def switch_index(
    index_name: str = Form(...),
    index_manager: ESIndexManager = Depends(get_index_manager)
):
    """
    Switch to a different index and reinitialize the search engine.
    
    Args:
        index_name: Name of index to switch to
        index_manager: Index manager (injected via DI)
    """
    global search_engine
    
    # First, switch the index configuration
    success = index_manager.switch_to_index(index_name)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to switch index")
    
    # Reinitialize the search engine with the new index
    try:
        logger.info(f"🔄 Reinitializing search engine for new index: {index_name}")
        
        # Clear old search engine's cache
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
async def get_index_info(
    index_manager: ESIndexManager = Depends(get_index_manager)
):
    """
    Get current index information.
    
    Args:
        index_manager: Index manager (injected via DI)
    """
    info = index_manager.get_index_info()  # Uses current index
    if "error" in info:
        raise HTTPException(status_code=500, detail=info["error"])
    
    return {"exists": True, **info}

@app.delete("/indexes/{index_name}")
async def delete_index(
    index_name: str,
    confirm: bool = Query(False),
    index_manager: ESIndexManager = Depends(get_index_manager)
):
    """
    Delete an index.
    
    Args:
        index_name: Name of index to delete
        confirm: Must be True to actually delete
        index_manager: Index manager (injected via DI)
    """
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
