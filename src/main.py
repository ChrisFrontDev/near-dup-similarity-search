"""
Enhanced FastAPI application with improved similarity search quality.
Drop-in replacement for main.py with ensemble features.
"""

import logging
import time
from pathlib import Path
from typing import List, Dict, Any, Optional
import shutil

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Form
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

# Import similarity search
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
from index_manager import IndexManager
from model_factory import list_available_models
from config import settings

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Near-Duplicate Similarity Search API", 
    description="Multi-model AI similarity search with configurable architectures (DINOv2, CLIP, SigLIP, EVA-02) for superior image similarity detection.",
    version="2.0.0",
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global variables for the enhanced search engine and index manager
enhanced_search_engine: Optional[EnhancedSimilaritySearchEngine] = None
index_manager: Optional[IndexManager] = None

# Create upload directory
upload_dir = Path(settings.upload_dir)
upload_dir.mkdir(exist_ok=True)

def _get_dynamic_model_info():
    """Generate dynamic model info from available models instead of hardcoded."""
    from model_factory import AVAILABLE_MODELS
    
    model_info = {}
    for model_key, config in AVAILABLE_MODELS.items():
        model_type = config.model_type
        if model_type not in model_info:
            model_info[model_type] = []
        
        # Extract variant name from model key
        variant = model_key.replace(f"{model_type}-", "")
        model_info[model_type].append(f"{variant} ({config.feature_dim}D)")
    
    return model_info

# Mount static files
app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")
app.mount("/dataset", StaticFiles(directory="dataset"), name="dataset")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.on_event("startup")
async def startup_event():
    """Initialize the enhanced search engine and index manager on startup."""
    global enhanced_search_engine, index_manager
    logger.info("Initializing Enhanced Similarity Search Engine and Index Manager...")
    try:
        # Initialize index manager
        index_manager = IndexManager()
        logger.info("Index manager initialized successfully")
        
        # Configure enhanced search with new configurable models
        config = SearchConfig(
            use_configurable_models=True,  # Enable new model factory (auto-detects based on index)
            use_ensemble=False,  # Disable legacy ensemble
            similarity_metric='weighted',
            enable_category_boost=True,
            enable_reranking=True,
            feature_fusion='weighted_concat'
        )
        
        # Use current index from manager, or detect from available indexes
        current_index = index_manager.current_index
        if not current_index:
            # No current index set - pick the first available index dynamically
            available_indexes = index_manager.list_available_indexes()
            if available_indexes:
                current_index = available_indexes[0].get('name', 'default_index')
                logger.warning(f"No current index set, using first available: {current_index}")
            else:
                # No indexes exist - use a safe default that will be auto-detected
                current_index = "auto_created_default"
                logger.warning("No indexes exist, will create default index automatically")
        
        enhanced_search_engine = EnhancedSimilaritySearchEngine(
            search_config=config,
            device=settings.device,
            es_index=current_index
        )
        logger.info(f"Enhanced search engine initialized with index: {current_index}")
    except Exception as e:
        logger.error(f"Failed to initialize enhanced search engine: {str(e)}")
        raise e


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main web UI."""
    try:
        with open("static/index.html", "r") as f:
            content = f.read()
            # Update the title to show enhanced version
            content = content.replace(
                "<title>Near-Duplicate Similarity Search</title>",
                "<title>Enhanced Near-Duplicate Similarity Search</title>"
            )
            content = content.replace(
                "Powered by DINOv2 & Elasticsearch", 
                "Powered by Multi-Model AI & Elasticsearch"
            )
            return content
    except FileNotFoundError:
        return HTMLResponse("""
        <h1>Enhanced Near-Duplicate Similarity Search API</h1>
        <p>Powered by flexible multi-model AI (DINOv2, CLIP, SigLIP, EVA-02)!</p>
        <p>API endpoints available at <a href="/docs">/docs</a></p>
        """)


@app.get("/api")
async def api_info():
    """Enhanced API information endpoint."""
    return {
        "message": "Multi-Model Near-Duplicate Similarity Search API",
        "version": "2.0.0", 
        "features": [
            "Configurable multi-model architecture",
            "Support for DINOv2, CLIP, SigLIP, EVA-02",
            "Flexible ensemble combinations",
            "Advanced similarity metrics",
            "Category-aware search",
            "Enhanced duplicate detection",
            "Smart result re-ranking",
            "Dynamic index management"
        ],
        "models": _get_dynamic_model_info(),
        "capabilities": {
            "configurable_models": True,
            "ensemble_support": True,
            "similarity_metrics": ["cosine", "euclidean", "weighted"],
            "category_boosting": True,
            "cross_category_detection": True,
            "dynamic_switching": True
        }
    }


@app.post("/upload")
async def upload_image_enhanced(
    file: UploadFile = File(...),
    check_for_duplicates: bool = Form(True),
    similarity_threshold: float = Form(0.85)
):
    """Enhanced image upload with ensemble features."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized.")

    file_location = upload_dir / file.filename
    try:
        with open(file_location, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {e}")
    finally:
        file.file.close()

    try:
        # Use enhanced adding with ensemble features
        doc_id = enhanced_search_engine.add_image_enhanced(
            file_location,
            check_for_duplicates=check_for_duplicates,
            similarity_threshold=similarity_threshold
        )
        
        if doc_id:
            # Get actual model information from the search engine
            stats = enhanced_search_engine.get_enhanced_stats()
            model_info = stats.get('enhanced_features', {}).get('model_info', {})
            models = model_info.get('models', [])
            total_dimension = model_info.get('total_dimension', 0)
            
            # Convert model keys to user-friendly description
            if len(models) == 1:
                model_key = models[0]
                if 'siglip' in model_key.lower():
                    features_desc = "SigLIP"
                elif 'dinov2' in model_key.lower():
                    features_desc = "DINOv2"
                elif 'clip' in model_key.lower():
                    features_desc = "CLIP"
                elif 'eva02' in model_key.lower():
                    features_desc = "EVA-02"
                else:
                    features_desc = model_key
            else:
                # Multiple models - ensemble
                model_names = []
                for model_key in models:
                    if 'siglip' in model_key.lower():
                        model_names.append("SigLIP")
                    elif 'dinov2' in model_key.lower():
                        model_names.append("DINOv2")
                    elif 'clip' in model_key.lower():
                        model_names.append("CLIP")
                    elif 'eva02' in model_key.lower():
                        model_names.append("EVA-02")
                    else:
                        model_names.append(model_key)
                features_desc = " + ".join(model_names) + " ensemble"
            
            return JSONResponse(status_code=200, content={
                "message": "Image uploaded and indexed with enhanced features",
                "image_id": doc_id,
                "image_path": str(file_location),
                "static_url": f"/uploads/{file.filename}",
                "features": features_desc,
                "feature_dimension": f"{total_dimension}D"
            })
        else:
            return JSONResponse(status_code=200, content={
                "message": "Image is a near-duplicate and was skipped (enhanced detection)",
                "image_path": str(file_location),
                "static_url": f"/uploads/{file.filename}"
            })
    except Exception as e:
        logger.error(f"Error processing uploaded image {file.filename}: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing image: {e}")


@app.post("/search")
async def search_similar_images_enhanced(
    file: UploadFile = File(...),
    k: int = Form(None, description="Number of results to return (None = unlimited)"),
    min_score: float = Form(0.7, description="Minimum similarity score"),
    category_filter: Optional[str] = Form(None, description="Filter by category (real, fakes, working)"),
    similarity_metric: Optional[str] = Form("weighted", description="Similarity algorithm (cosine, euclidean, weighted)"),
    min_quality_score: Optional[float] = Form(0.1, description="Minimum quality threshold"),
    enable_category_boost: Optional[bool] = Form(True, description="Enable category-based result boosting"),
    enable_reranking: Optional[bool] = Form(True, description="Enable smart result re-ranking"),
    force_lsh_search: Optional[bool] = Form(None, description="Force LSH search (True/False/None for auto-detection)")
):
    """Enhanced similarity search with ensemble features."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized.")

    temp_path = upload_dir / f"query_{file.filename}"
    try:
        with open(temp_path, "wb+") as file_object:
            shutil.copyfileobj(file.file, file_object)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save query file: {e}")
    finally:
        file.file.close()

    try:
        # Use enhanced search with ensemble features and optional LSH
        # Use unlimited results if k is None, otherwise use the specified limit
        k_limit = k if k is not None else 1000  # Cap at 1000 for standard search, LSH can handle more
        
        # Override LSH search setting if specified
        original_lsh_setting = enhanced_search_engine.config.enable_lsh_search
        if force_lsh_search is not None:
            enhanced_search_engine.config.enable_lsh_search = force_lsh_search
        
        try:
            results = enhanced_search_engine.search_similar_enhanced(
                temp_path,
                k=k_limit,
                min_score=min_score,
                category_filter=category_filter,
                similarity_metric=similarity_metric,
                min_quality_score=min_quality_score,
                enable_category_boost=enable_category_boost,
                enable_reranking=enable_reranking
            )
        finally:
            # Restore original LSH setting
            enhanced_search_engine.config.enable_lsh_search = original_lsh_setting
        
        # Add static URLs to results
        for result in results:
            image_path = Path(result['image_path'])
            if 'uploads' in str(image_path):
                result['static_url'] = f"/uploads/{image_path.name}"
            elif 'dataset' in str(image_path):
                rel_path = image_path.relative_to(Path.cwd()) if image_path.is_absolute() else image_path
                result['static_url'] = f"/{rel_path}"
            else:
                result['static_url'] = f"/uploads/{image_path.name}"
        
        # Get current index information for dynamic metadata
        current_index = enhanced_search_engine.vector_store.index_name
        from model_factory import index_model_mapping
        
        # Generate dynamic metadata based on actual models used
        model_configs = index_model_mapping.get(current_index, ['unknown'])
        if len(model_configs) == 1:
            features_used = model_configs[0]
            search_type = "single_model"
        elif len(model_configs) > 1:
            features_used = " + ".join([config.upper().replace('-', '') for config in model_configs])
            search_type = "ensemble_models"
        else:
            features_used = "Unknown"
            search_type = "unknown"
        
        # Determine search method used
        search_method = "standard_elasticsearch"
        if results and len(results) > 0:
            # Check if any result has LSH search method metadata
            first_result_method = results[0].get('search_method', 'es_standard')
            if 'lsh' in first_result_method:
                search_method = "lsh_hybrid"
            elif 'es_fallback' in first_result_method:
                search_method = "elasticsearch_fallback"
        
        # Get current dataset size for context
        try:
            index_info = enhanced_search_engine.vector_store.es.indices.stats(index=current_index)
            total_docs = index_info['indices'][current_index]['total']['docs']['count']
        except Exception:
            total_docs = 'unknown'
        
        return {
            "query_file": file.filename,
            "results_count": len(results),
            "results": results,
            "search_type": search_type,
            "features_used": features_used,
            "similarity_metric": similarity_metric,
            "k_limit": k,
            "unlimited_results": k is None,
            "min_score": min_score,
            # New 30M scale search information
            "search_method": search_method,
            "dataset_size": total_docs,
            "lsh_enabled": enhanced_search_engine.config.enable_lsh_search,
            "lsh_available": enhanced_search_engine.lsh_search_engine is not None,
            "performance_optimized": search_method in ["lsh_hybrid", "elasticsearch_fallback"]
        }
    except Exception as e:
        logger.error(f"Error in enhanced search for {file.filename}: {e}")
        raise HTTPException(status_code=500, detail=f"Error during enhanced search: {e}")
    finally:
        if temp_path.exists():
            temp_path.unlink()


@app.get("/search_by_path")
async def search_by_path_enhanced(
    image_path: str = Query(..., description="Path to the query image"),
    k: int = Query(None, description="Number of results to return (None = unlimited)"),
    min_score: float = Query(0.7, description="Minimum similarity score")
):
    """Search for similar images by file path using enhanced features."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized.")
    
    query_path_obj = Path(image_path)
    if not query_path_obj.is_file():
        raise HTTPException(status_code=404, detail=f"Image file not found: {image_path}")
    
    try:
        # Extract features from query image
        query_features = enhanced_search_engine.feature_extractor.extract_features(query_path_obj)
        
        # Search for similar images (without exclude_path to allow finding duplicates)
        # Use unlimited results if k is None, otherwise use the specified limit
        k_limit = k if k is not None else 1000  # Cap at 1000 to avoid Elasticsearch num_candidates limit
        results = enhanced_search_engine.vector_store.search_similar(
            query_features=query_features,
            k=k_limit,
            min_score=min_score
        )
        
        # Add static URLs to results
        for result in results:
            result_image_path = Path(result['image_path'])
            if 'uploads' in str(result_image_path):
                result['static_url'] = f"/uploads/{result_image_path.name}"
            elif 'dataset' in str(result_image_path):
                rel_path = result_image_path.relative_to(Path.cwd()) if result_image_path.is_absolute() else result_image_path
                result['static_url'] = f"/{rel_path}"
            else:
                result['static_url'] = f"/uploads/{result_image_path.name}"
        
        return {
            "query_path": image_path,
            "results_count": len(results),
            "results": results,
            "k_limit": k,
            "unlimited_results": k is None,
            "min_score": min_score
        }
    except Exception as e:
        logger.error(f"Error searching for similar images to {image_path} with enhanced features: {e}")
        raise HTTPException(status_code=500, detail=f"Error during enhanced search: {e}")


@app.get("/stats")
async def get_enhanced_stats():
    """Get enhanced system statistics."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized.")
    
    try:
        stats = enhanced_search_engine.get_enhanced_stats()
        # Extract actual model information from the search engine
        model_info = stats.get('enhanced_features', {}).get('model_info', {})
        models = model_info.get('models', [])
        total_dimension = model_info.get('total_dimension', 0)
        
        # Convert model keys to user-friendly names
        model_names = []
        for model_key in models:
            if 'siglip' in model_key.lower():
                model_names.append("SigLIP")
            elif 'dinov2' in model_key.lower():
                model_names.append("DINOv2")
            elif 'clip' in model_key.lower():
                model_names.append("CLIP")
            elif 'eva02' in model_key.lower():
                model_names.append("EVA-02")
            else:
                model_names.append(model_key.upper())
        
        return {
            **stats,
            "api_version": "2.0.0",
            "enhancement_status": "active",
            "quality_improvements": {
                "feature_dimension": f"{total_dimension}D" if total_dimension else "Unknown",
                "models_used": model_names if model_names else ["Unknown"],
                "similarity_metrics": ["cosine", "euclidean", "weighted"],
                "category_awareness": True,
                "advanced_reranking": True
            }
        }
    except Exception as e:
        logger.error(f"Error retrieving enhanced stats: {e}")
        raise HTTPException(status_code=500, detail=f"Error retrieving enhanced stats: {e}")


@app.get("/models")
async def get_available_models():
    """Get available model configurations from the model factory."""
    try:
        models = list_available_models()
        
        # Convert to a more frontend-friendly format
        model_list = []
        for key, config in models.items():
            model_list.append({
                "key": key,
                "name": config.model_name,
                "type": config.model_type,
                "feature_dim": config.feature_dim,
                "description": config.description
            })
        
        # Add common dimension groupings for index creation
        dimension_groups = {}
        for model in model_list:
            dim = model["feature_dim"]
            if dim not in dimension_groups:
                dimension_groups[dim] = []
            dimension_groups[dim].append(model)
        
        return {
            "models": model_list,
            "dimension_groups": dimension_groups,
            "available_dimensions": sorted(dimension_groups.keys()),
            "total_models": len(model_list)
        }
        
    except Exception as e:
        logger.error(f"Error retrieving model configurations: {e}")
        raise HTTPException(status_code=500, detail=f"Error retrieving model configurations: {e}")


@app.get("/models/preview")
async def preview_model_config_for_index(index_name: str = Query(..., description="Index name to preview model configuration")):
    """Preview which model configuration will be used for a specific index name."""
    try:
        from model_factory import create_feature_extractor_for_index, AVAILABLE_MODELS, index_model_mapping
        
        # Get model configs for this index (or default)
        # NO MORE HARDCODED FALLBACKS - Use dynamic detection
        model_configs = index_model_mapping.get(index_name)
        if not model_configs:
            # NO MORE STUPID GUESSING! Return error for missing config
            raise HTTPException(
                status_code=400, 
                detail=f"Index '{index_name}' has no model configuration. Create it properly with explicit model_configs."
            )
        
        # Build detailed info about each model
        model_details = []
        total_dimension = 0
        
        for model_key in model_configs:
            if model_key in AVAILABLE_MODELS:
                config = AVAILABLE_MODELS[model_key]
                model_details.append({
                    "key": model_key,
                    "name": config.model_name,
                    "type": config.model_type,
                    "feature_dim": config.feature_dim,
                    "description": config.description
                })
                total_dimension += config.feature_dim
        
        return {
            "index_name": index_name,
            "model_configs": model_configs,
            "model_details": model_details,
            "total_dimension": total_dimension,
            "fusion_method": "weighted_concat" if len(model_configs) > 1 else "single_model",
            "recommendation": "This combination will be automatically used for this index name"
        }
        
    except Exception as e:
        logger.error(f"Error previewing model config for index {index_name}: {e}")
        raise HTTPException(status_code=500, detail=f"Error previewing model config: {e}")


@app.get("/duplicates")
async def find_duplicates(
    threshold: float = Query(0.95, description="Similarity threshold for duplicates"),
    batch_size: int = Query(100, description="Batch size for processing"),
    max_results: int = Query(None, description="Maximum results per image (None = unlimited)"),
    use_lsh: Optional[bool] = Query(None, description="Force LSH approach (True/False). None = auto-detect based on dataset size")
):
    """
    Find potential duplicate images with smart algorithm selection.
    
    AUTOMATIC SCALING:
    - Small datasets (<100K): Uses optimized O(N²) approach
    - Large datasets (>=100K): Uses LSH O(N log N) approach for MUCH faster processing
    
    For 30M+ images, LSH is essential - install: pip install datasketch
    """
    if enhanced_search_engine is None:
        raise HTTPException(status_code=503, detail="Enhanced search engine not initialized")
    
    try:
        duplicates = enhanced_search_engine.find_duplicates(
            threshold=threshold,
            batch_size=batch_size,
            max_results_per_image=max_results,
            use_lsh=use_lsh
        )
        
        # Add static URLs to results with error handling
        for group in duplicates:
            for item in group:
                try:
                    # BUGFIX: Validate item has required 'image_path' field
                    if 'image_path' not in item:
                        logger.warning(f"Item in duplicate group missing 'image_path' field: {item.get('id', 'unknown')}")
                        item['static_url'] = f"/error/missing_path_{item.get('id', 'unknown')}"
                        continue
                    
                    image_path = Path(item['image_path'])
                    if 'uploads' in str(image_path):
                        # Image is in uploads directory
                        item['static_url'] = f"/uploads/{image_path.name}"
                    elif 'dataset' in str(image_path):
                        # Image is in dataset directory - preserve the subdirectory structure
                        rel_path = image_path.relative_to(Path.cwd()) if image_path.is_absolute() else image_path
                        item['static_url'] = f"/{rel_path}"
                    else:
                        # Fallback: try to determine from the full path
                        item['static_url'] = f"/uploads/{image_path.name}"
                        
                except Exception as url_error:
                    logger.error(f"Error processing static URL for item {item.get('id', 'unknown')}: {url_error}")
                    item['static_url'] = f"/error/path_error_{item.get('id', 'unknown')}"
        
        # Get actual model information from the feature extractor
        models_used = []
        if hasattr(enhanced_search_engine.feature_extractor, 'get_model_info'):
            model_info = enhanced_search_engine.feature_extractor.get_model_info()
            models_used = model_info.get("models", [])
        elif hasattr(enhanced_search_engine.feature_extractor, 'model_configs'):
            models_used = list(enhanced_search_engine.feature_extractor.model_configs.keys())
        else:
            models_used = ["Enhanced Models"]
        
        return {
            "threshold": threshold,
            "duplicate_groups": len(duplicates),
            "duplicates": duplicates,
            "enhanced_features": True,
            "models_used": models_used,
            "max_results_per_image": max_results,
            "unlimited_results": max_results is None
        }
    
    except Exception as e:
        logger.error(f"Error finding duplicates with enhanced features: {e}")
        raise HTTPException(status_code=500, detail=f"Error finding duplicates: {str(e)}")


# Index Management Endpoints

@app.get("/indexes")
async def list_indexes():
    """List all available indexes with model configuration information."""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    try:
        indexes = index_manager.list_available_indexes()
        
        # Add model configuration information to each index
        from model_factory import AVAILABLE_MODELS, index_model_mapping
        
        # Enhance each index with model configuration info
        enhanced_indexes = []
        for index in indexes:
            index_name = index.get('name', '')
            # Use the dynamic approach - get saved mapping or detect from name
            model_configs = index_model_mapping.get(index_name)
            if not model_configs:
                # NO GUESSING! Mark as missing configuration
                model_configs = ["MISSING_CONFIG"]
                logger.error(f"Index '{index_name}' has no model configuration!")
            
            # Build model info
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
            
            # Add model configuration to index info
            enhanced_index = {
                **index,
                "model_configs": model_configs,
                "model_details": model_details,
                "model_summary": " + ".join([f"{m['key']}" for m in model_details]),
                "fusion_method": "ensemble" if len(model_configs) > 1 else "single"
            }
            enhanced_indexes.append(enhanced_index)
        
        return {
            "indexes": enhanced_indexes,
            "current_index": index_manager.current_index,
            "count": len(enhanced_indexes)
        }
    except Exception as e:
        logger.error(f"Error listing indexes: {e}")
        raise HTTPException(status_code=500, detail=f"Error listing indexes: {str(e)}")


@app.post("/indexes/switch")
async def switch_index(index_name: str = Form(...)):
    """Switch to a different index."""
    global enhanced_search_engine
    
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    try:
        # Switch the index
        if not index_manager.switch_to_index(index_name):
            raise HTTPException(status_code=400, detail=f"Failed to switch to index: {index_name}")
        
        # Reinitialize the search engine with new index using configurable models
        config = SearchConfig(
            use_configurable_models=True,  # Enable new model factory
            use_ensemble=False,  # Disable legacy ensemble
            similarity_metric='weighted',
            enable_category_boost=True,
            enable_reranking=True,
            feature_fusion='weighted_concat'
        )
        
        enhanced_search_engine = EnhancedSimilaritySearchEngine(
            search_config=config,
            device=settings.device,
            es_index=index_name
        )
        
        logger.info(f"Successfully switched to index: {index_name}")
        return {
            "message": f"Successfully switched to index: {index_name}",
            "current_index": index_name,
            "status": "success"
        }
        
    except Exception as e:
        logger.error(f"Error switching to index {index_name}: {e}")
        raise HTTPException(status_code=500, detail=f"Error switching index: {str(e)}")


# New Search Optimization Endpoints for 30M+ Images

@app.get("/search/stats")
async def get_search_engine_stats():
    """Get comprehensive statistics about search engine capabilities and performance."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized")
    
    try:
        stats = enhanced_search_engine.get_search_engine_stats()
        return {
            "status": "success",
            "stats": stats,
            "timestamp": time.time()
        }
    except Exception as e:
        logger.error(f"Error getting search stats: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting search statistics: {str(e)}")


@app.post("/search/optimize")
async def optimize_search_for_dataset():
    """Optimize search engine configuration based on current dataset size."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized")
    
    try:
        optimization_results = enhanced_search_engine.optimize_for_dataset_size(force_rebuild=False)
        return {
            "status": "success",
            "optimization_results": optimization_results,
            "timestamp": time.time()
        }
    except Exception as e:
        logger.error(f"Error optimizing search: {e}")
        raise HTTPException(status_code=500, detail=f"Error optimizing search: {str(e)}")


@app.post("/search/rebuild-indexes")
async def rebuild_search_indexes():
    """Rebuild search indexes for optimal performance (LSH + duplicate detection)."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized")
    
    try:
        rebuild_results = enhanced_search_engine.rebuild_search_indexes()
        return {
            "status": "success",
            "rebuild_results": rebuild_results,
            "timestamp": time.time()
        }
    except Exception as e:
        logger.error(f"Error rebuilding indexes: {e}")
        raise HTTPException(status_code=500, detail=f"Error rebuilding indexes: {str(e)}")


@app.post("/search/clear-cache")
async def clear_search_cache():
    """Clear search results cache for fresh results."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized")
    
    try:
        # Clear LSH search cache if available
        if enhanced_search_engine.lsh_search_engine:
            enhanced_search_engine.lsh_search_engine.clear_cache()
            return {
                "status": "success",
                "message": "Search cache cleared successfully",
                "timestamp": time.time()
            }
        else:
            return {
                "status": "success", 
                "message": "No cache to clear (LSH search not available)",
                "timestamp": time.time()
            }
    except Exception as e:
        logger.error(f"Error clearing cache: {e}")
        raise HTTPException(status_code=500, detail=f"Error clearing cache: {str(e)}")


@app.get("/search/performance-guide")
async def get_performance_optimization_guide():
    """Get recommendations for optimizing search performance based on current dataset."""
    if enhanced_search_engine is None:
        raise HTTPException(status_code=500, detail="Enhanced search engine not initialized")
    
    try:
        # Get current dataset size
        try:
            index_info = enhanced_search_engine.vector_store.es.indices.stats(index=enhanced_search_engine.vector_store.index_name)
            total_docs = index_info['indices'][enhanced_search_engine.vector_store.index_name]['total']['docs']['count']
        except Exception:
            total_docs = 0
        
        # Generate recommendations based on dataset size
        recommendations = []
        
        if total_docs >= 30_000_000:
            recommendations = [
                "🚀 MASSIVE DATASET (30M+ images) - LSH search is CRITICAL",
                "✅ Enable LSH search: /search?force_lsh_search=true",
                "✅ Build LSH index: POST /search/rebuild-indexes",  
                "⚡ Expected search time: 1-5 seconds vs hours without LSH",
                "🔧 Optimize ES heap: 32+ GB RAM recommended",
                "📊 Monitor with: GET /search/stats"
            ]
        elif total_docs >= 10_000_000:
            recommendations = [
                "🔥 VERY LARGE DATASET (10M+ images) - LSH strongly recommended",
                "✅ Enable LSH search for best performance",
                "⚡ Expected search time: 0.5-2 seconds",
                "🔧 Optimize ES heap: 16+ GB RAM recommended"
            ]
        elif total_docs >= 1_000_000:
            recommendations = [
                "📈 LARGE DATASET (1M+ images) - Consider LSH for performance",
                "⚡ LSH can improve search time from minutes to seconds", 
                "🔧 Standard ES search may still work but slower"
            ]
        elif total_docs >= 100_000:
            recommendations = [
                "📊 MEDIUM DATASET (100K+ images) - LSH available but optional",
                "⚡ Standard ES search should work well",
                "🔧 LSH provides marginal benefits"
            ]
        else:
            recommendations = [
                "📋 SMALL DATASET (<100K images) - Standard ES search optimal",
                "⚡ Expected search time: <1 second",
                "🔧 No optimization needed"
            ]
        
        return {
            "dataset_size": total_docs,
            "recommendations": recommendations,
            "lsh_available": enhanced_search_engine.lsh_search_engine is not None,
            "lsh_enabled": enhanced_search_engine.config.enable_lsh_search,
            "current_search_method": "LSH" if (total_docs >= enhanced_search_engine.config.lsh_auto_threshold and enhanced_search_engine.config.enable_lsh_search) else "Elasticsearch",
            "optimization_endpoints": {
                "get_stats": "GET /search/stats",
                "optimize": "POST /search/optimize", 
                "rebuild_indexes": "POST /search/rebuild-indexes",
                "clear_cache": "POST /search/clear-cache"
            }
        }
        
    except Exception as e:
        logger.error(f"Error generating performance guide: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating performance guide: {str(e)}")


@app.post("/indexes/create")
async def create_index(
    index_name: str = Form(...),
    model_configs: str = Form(...),
    description: str = Form(None)
):
    """Create a new index with specified model configurations."""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    try:
        # Parse model configurations
        import json
        try:
            model_config_list = json.loads(model_configs)
            if not isinstance(model_config_list, list) or len(model_config_list) == 0:
                raise ValueError("model_configs must be a non-empty list")
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="Invalid model_configs format. Must be a JSON array.")
        
        # Calculate feature dimension based on selected models
        from model_factory import AVAILABLE_MODELS, calculate_feature_dimension
        
        # Validate all models exist
        for model_key in model_config_list:
            if model_key not in AVAILABLE_MODELS:
                raise HTTPException(status_code=400, detail=f"Unknown model: {model_key}")
        
        # Calculate total feature dimension
        total_dimension = calculate_feature_dimension(model_config_list)
        
        # Create the index with calculated dimension
        if not index_manager.create_new_index(index_name, total_dimension, description):
            raise HTTPException(status_code=400, detail=f"Failed to create index: {index_name}")
        
        # Store model configuration mapping for this index
        from model_factory import store_index_model_mapping
        store_index_model_mapping(index_name, model_config_list)
        
        logger.info(f"Created index '{index_name}' with models {model_config_list} (dimension: {total_dimension})")
        
        return {
            "message": f"Successfully created index: {index_name}",
            "index_name": index_name,
            "model_configs": model_config_list,
            "feature_dimension": total_dimension,
            "description": description,
            "status": "success"
        }
        
    except Exception as e:
        logger.error(f"Error creating index {index_name}: {e}")
        raise HTTPException(status_code=500, detail=f"Error creating index: {str(e)}")


@app.get("/indexes/info")
async def get_index_info(index_name: str = Query(None)):
    """Get information about an index."""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    try:
        info = index_manager.get_index_info(index_name)
        if "error" in info:
            raise HTTPException(status_code=400, detail=info["error"])
        
        return info
        
    except Exception as e:
        logger.error(f"Error getting index info: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting index info: {str(e)}")


@app.delete("/indexes/{index_name}")
async def delete_index(index_name: str, confirm: bool = Query(False)):
    """Delete an index (requires confirmation)."""
    if index_manager is None:
        raise HTTPException(status_code=500, detail="Index manager not initialized")
    
    if not confirm:
        raise HTTPException(status_code=400, detail="Must set confirm=true to delete index")
    
    try:
        if not index_manager.delete_index(index_name, confirm=True):
            raise HTTPException(status_code=400, detail=f"Failed to delete index: {index_name}")
        
        # Remove model configuration mapping for this deleted index
        from model_factory import remove_index_model_mapping
        remove_index_model_mapping(index_name)
        
        return {
            "message": f"Successfully deleted index: {index_name}",
            "deleted_index": index_name,
            "status": "success"
        }
        
    except Exception as e:
        logger.error(f"Error deleting index {index_name}: {e}")
        raise HTTPException(status_code=500, detail=f"Error deleting index: {str(e)}")


@app.get("/health")
async def health_check():
    """Enhanced health check endpoint."""
    try:
        if enhanced_search_engine is None:
            return {"status": "error", "message": "Enhanced search engine not initialized"}
        
        # Get basic stats to verify system health
        stats = enhanced_search_engine.get_enhanced_stats()
        
        # Extract actual model information from the search engine
        model_info = stats.get('enhanced_features', {}).get('model_info', {})
        models = model_info.get('models', [])
        total_dimension = model_info.get('total_dimension', 0)
        
        # Convert model keys to user-friendly names
        model_names = []
        for model_key in models:
            if 'siglip' in model_key.lower():
                model_names.append("SigLIP")
            elif 'dinov2' in model_key.lower():
                model_names.append("DINOv2")
            elif 'clip' in model_key.lower():
                model_names.append("CLIP")
            elif 'eva02' in model_key.lower():
                model_names.append("EVA-02")
            else:
                model_names.append(model_key.upper())
        
        return {
            "status": "healthy",
            "version": "enhanced-2.0.0",
            "search_engine": "configurable-models",
            "models": model_names if model_names else ["Unknown"],
            "feature_dimension": f"{total_dimension}D" if total_dimension else "Unknown",
            "document_count": stats.get('document_count', 0),
            "current_index": index_manager.current_index if index_manager else None
        }
    except Exception as e:
        return {"status": "error", "message": f"Health check failed: {str(e)}"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)  # Different port for enhanced version
