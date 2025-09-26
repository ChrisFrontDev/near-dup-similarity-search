"""FastAPI application for near-duplicate similarity search."""

import os
import logging
import tempfile
from pathlib import Path
from typing import List, Dict, Any, Optional
import shutil

from fastapi import FastAPI, File, UploadFile, HTTPException, Query, Form
from fastapi.responses import JSONResponse, FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from similarity_search import SimilaritySearchEngine
from config import settings

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Near-Duplicate Similarity Search",
    description="Image similarity search using DINOv2 and Elasticsearch",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global search engine instance
search_engine: Optional[SimilaritySearchEngine] = None

# Create upload directory
upload_dir = Path(settings.upload_dir)
upload_dir.mkdir(exist_ok=True)

# Mount static files for serving uploaded images, dataset images, and web UI
app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")
app.mount("/dataset", StaticFiles(directory="dataset"), name="dataset")
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.on_event("startup")
async def startup_event():
    """Initialize the search engine on startup."""
    global search_engine
    try:
        logger.info("Initializing similarity search engine...")
        search_engine = SimilaritySearchEngine()
        logger.info("Search engine initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize search engine: {str(e)}")
        raise e


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the main web UI."""
    try:
        with open("static/index.html", "r") as f:
            return f.read()
    except FileNotFoundError:
        return HTMLResponse("""
        <h1>Near-Duplicate Similarity Search API</h1>
        <p>Web UI not found. API endpoints available at <a href="/docs">/docs</a></p>
        """)

@app.get("/api")
async def api_info():
    """API information endpoint."""
    return {
        "message": "Near-Duplicate Similarity Search API",
        "version": "1.0.0",
        "endpoints": {
            "upload": "/upload - Upload and index an image",
            "search": "/search - Search for similar images by uploading a query image",
            "search_by_path": "/search_by_path - Search for similar images by file path",
            "add_directory": "/add_directory - Add all images from a directory",
            "stats": "/stats - Get system statistics",
            "duplicates": "/duplicates - Find potential duplicates",
            "remove": "/remove - Remove an image from the index"
        }
    }


@app.post("/upload")
async def upload_image(
    file: UploadFile = File(...),
    check_duplicates: bool = Form(True),
    metadata: Optional[str] = Form(None)
):
    """Upload and index an image.
    
    Args:
        file: Image file to upload
        check_duplicates: Whether to check for existing duplicates
        metadata: JSON string with additional metadata
    """
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    # Validate file type
    if not file.content_type or not file.content_type.startswith('image/'):
        raise HTTPException(status_code=400, detail="File must be an image")
    
    # Save uploaded file
    file_path = upload_dir / file.filename
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Parse metadata if provided
        import json
        parsed_metadata = {}
        if metadata:
            try:
                parsed_metadata = json.loads(metadata)
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="Invalid metadata JSON")
        
        parsed_metadata["upload_filename"] = file.filename
        parsed_metadata["content_type"] = file.content_type
        
        # Add to search index
        doc_id = search_engine.add_image(
            str(file_path),
            metadata=parsed_metadata,
            check_duplicates=check_duplicates
        )
        
        if doc_id:
            return {
                "message": "Image uploaded and indexed successfully",
                "document_id": doc_id,
                "file_path": str(file_path),
                "static_url": f"/uploads/{file.filename}"
            }
        else:
            if check_duplicates:
                return {
                    "message": "Image not indexed - potential duplicate found",
                    "file_path": str(file_path),
                    "static_url": f"/uploads/{file.filename}"
                }
            else:
                raise HTTPException(status_code=400, detail="Failed to index image")
    
    except Exception as e:
        # Clean up file if there was an error
        if file_path.exists():
            file_path.unlink()
        raise HTTPException(status_code=500, detail=f"Error processing image: {str(e)}")


@app.post("/search")
async def search_similar(
    file: UploadFile = File(...),
    k: int = Query(10, description="Number of results to return"),
    min_score: float = Query(0.7, description="Minimum similarity score")
):
    """Search for similar images by uploading a query image.
    
    Args:
        file: Query image file
        k: Number of results to return
        min_score: Minimum similarity score
    """
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    # Validate file type
    if not file.content_type or not file.content_type.startswith('image/'):
        raise HTTPException(status_code=400, detail="File must be an image")
    
    # Save temporary file
    with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file.filename).suffix) as temp_file:
        shutil.copyfileobj(file.file, temp_file)
        temp_path = temp_file.name
    
    try:
        # Search for similar images
        results = search_engine.search_similar_to_file(
            temp_path,
            k=k,
            min_score=min_score
        )
        
        # Add static URLs to results
        for result in results:
            image_path = Path(result['image_path'])
            if 'uploads' in str(image_path):
                # Image is in uploads directory
                result['static_url'] = f"/uploads/{image_path.name}"
            elif 'dataset' in str(image_path):
                # Image is in dataset directory - preserve the subdirectory structure
                # e.g., dataset/real/123.jpg -> /dataset/real/123.jpg
                rel_path = image_path.relative_to(Path.cwd()) if image_path.is_absolute() else image_path
                result['static_url'] = f"/{rel_path}"
            else:
                # Fallback: try to determine from the full path
                result['static_url'] = f"/uploads/{image_path.name}"
        
        return {
            "query_file": file.filename,
            "results_count": len(results),
            "results": results
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error searching for similar images: {str(e)}")
    
    finally:
        # Clean up temporary file
        if os.path.exists(temp_path):
            os.unlink(temp_path)


@app.get("/search_by_path")
async def search_by_path(
    image_path: str = Query(..., description="Path to the query image"),
    k: int = Query(10, description="Number of results to return"),
    min_score: float = Query(0.7, description="Minimum similarity score")
):
    """Search for similar images by file path.
    
    Args:
        image_path: Path to the query image
        k: Number of results to return
        min_score: Minimum similarity score
    """
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    try:
        results = search_engine.search_similar_to_file(
            image_path,
            k=k,
            min_score=min_score
        )
        
        # Add static URLs to results
        for result in results:
            image_path = Path(result['image_path'])
            if 'uploads' in str(image_path):
                # Image is in uploads directory
                result['static_url'] = f"/uploads/{image_path.name}"
            elif 'dataset' in str(image_path):
                # Image is in dataset directory - preserve the subdirectory structure
                rel_path = image_path.relative_to(Path.cwd()) if image_path.is_absolute() else image_path
                result['static_url'] = f"/{rel_path}"
            else:
                # Fallback: try to determine from the full path
                result['static_url'] = f"/uploads/{image_path.name}"
        
        return {
            "query_path": image_path,
            "results_count": len(results),
            "results": results
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error searching for similar images: {str(e)}")


@app.post("/add_directory")
async def add_directory(
    directory_path: str = Form(...),
    recursive: bool = Form(True),
    check_duplicates: bool = Form(True),
    batch_size: int = Form(10)
):
    """Add all images from a directory to the search index.
    
    Args:
        directory_path: Path to the directory containing images
        recursive: Whether to search subdirectories
        check_duplicates: Whether to check for existing duplicates
        batch_size: Number of images to process in each batch
    """
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    try:
        stats = search_engine.add_images_from_directory(
            directory_path,
            recursive=recursive,
            check_duplicates=check_duplicates,
            batch_size=batch_size
        )
        
        return {
            "message": "Directory processing completed",
            "directory_path": directory_path,
            "statistics": stats
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing directory: {str(e)}")


@app.get("/stats")
async def get_stats():
    """Get system statistics."""
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    try:
        stats = search_engine.get_stats()
        return stats
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting statistics: {str(e)}")


@app.get("/duplicates")
async def find_duplicates(
    threshold: float = Query(0.95, description="Similarity threshold for duplicates"),
    batch_size: int = Query(100, description="Batch size for processing")
):
    """Find potential duplicate images."""
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    try:
        duplicates = search_engine.find_duplicates(
            threshold=threshold,
            batch_size=batch_size
        )
        
        # Add static URLs to results
        for group in duplicates:
            for item in group:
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
        
        return {
            "threshold": threshold,
            "duplicate_groups": len(duplicates),
            "duplicates": duplicates
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error finding duplicates: {str(e)}")


@app.delete("/remove")
async def remove_image(
    image_path: str = Query(..., description="Path to the image to remove")
):
    """Remove an image from the search index."""
    if not search_engine:
        raise HTTPException(status_code=503, detail="Search engine not initialized")
    
    try:
        deleted_count = search_engine.remove_image(image_path)
        
        return {
            "message": f"Removed {deleted_count} documents",
            "image_path": image_path,
            "deleted_count": deleted_count
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error removing image: {str(e)}")


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    if not search_engine:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "message": "Search engine not initialized"}
        )
    
    try:
        # Test Elasticsearch connection
        es_healthy = search_engine.vector_store.es.ping()
        
        return {
            "status": "healthy" if es_healthy else "degraded",
            "elasticsearch": "connected" if es_healthy else "disconnected",
            "search_engine": "initialized"
        }
    
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "error": str(e)}
        )


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=True,
        log_level="info"
    )
