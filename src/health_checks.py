"""
Health check utilities for monitoring application status.

Provides comprehensive health checks for Elasticsearch, models, disk space,
and overall system health.
"""

import logging
import psutil
import time
from typing import Dict, Any, Optional
from pathlib import Path

from .config import settings

logger = logging.getLogger(__name__)


def check_disk_space(threshold_percent: float = 90.0) -> Dict[str, Any]:
    """
    Check available disk space.
    
    Args:
        threshold_percent: Threshold for warning (default: 90%)
        
    Returns:
        Dictionary with disk space information
    """
    try:
        disk = psutil.disk_usage('/')
        percent_used = disk.percent
        
        status = "healthy"
        if percent_used >= threshold_percent:
            status = "warning"
        
        return {
            "status": status,
            "total_gb": round(disk.total / (1024 ** 3), 2),
            "used_gb": round(disk.used / (1024 ** 3), 2),
            "free_gb": round(disk.free / (1024 ** 3), 2),
            "percent_used": percent_used
        }
    except Exception as e:
        logger.error(f"Error checking disk space: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


def check_memory_usage(threshold_percent: float = 85.0) -> Dict[str, Any]:
    """
    Check memory usage.
    
    Args:
        threshold_percent: Threshold for warning (default: 85%)
        
    Returns:
        Dictionary with memory information
    """
    try:
        memory = psutil.virtual_memory()
        percent_used = memory.percent
        
        status = "healthy"
        if percent_used >= threshold_percent:
            status = "warning"
        
        return {
            "status": status,
            "total_gb": round(memory.total / (1024 ** 3), 2),
            "available_gb": round(memory.available / (1024 ** 3), 2),
            "used_gb": round(memory.used / (1024 ** 3), 2),
            "percent_used": percent_used
        }
    except Exception as e:
        logger.error(f"Error checking memory: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


def check_elasticsearch_health(es_client) -> Dict[str, Any]:
    """
    Check Elasticsearch cluster health.
    
    Args:
        es_client: Elasticsearch client instance
        
    Returns:
        Dictionary with Elasticsearch health information
    """
    try:
        health = es_client.cluster.health()
        
        return {
            "status": health.get("status", "unknown"),
            "cluster_name": health.get("cluster_name", "unknown"),
            "number_of_nodes": health.get("number_of_nodes", 0),
            "active_shards": health.get("active_shards", 0),
            "relocating_shards": health.get("relocating_shards", 0),
            "initializing_shards": health.get("initializing_shards", 0),
            "unassigned_shards": health.get("unassigned_shards", 0)
        }
    except Exception as e:
        logger.error(f"Error checking Elasticsearch health: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


def check_index_health(vector_store) -> Dict[str, Any]:
    """
    Check index health and statistics.
    
    Args:
        vector_store: ElasticsearchVectorStore instance
        
    Returns:
        Dictionary with index health information
    """
    try:
        index_info = vector_store.get_index_info()
        doc_count = vector_store.get_document_count()
        
        status = "healthy"
        if not index_info.get("exists", False):
            status = "error"
        elif doc_count == 0:
            status = "warning"
        
        return {
            "status": status,
            "exists": index_info.get("exists", False),
            "document_count": doc_count,
            "size_bytes": index_info.get("size_in_bytes", 0),
            "index_name": vector_store.index_name
        }
    except Exception as e:
        logger.error(f"Error checking index health: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


def check_model_health(feature_extractor) -> Dict[str, Any]:
    """
    Check model loading status.
    
    Args:
        feature_extractor: Feature extractor instance
        
    Returns:
        Dictionary with model health information
    """
    try:
        if not hasattr(feature_extractor, 'get_model_info'):
            return {
                "status": "warning",
                "message": "Feature extractor does not provide model info"
            }
        
        model_info = feature_extractor.get_model_info()
        models = model_info.get("models", [])
        
        status = "healthy" if models else "error"
        
        return {
            "status": status,
            "models_loaded": models,
            "total_dimension": model_info.get("total_dimension", 0),
            "device": model_info.get("device", "unknown")
        }
    except Exception as e:
        logger.error(f"Error checking model health: {e}")
        return {
            "status": "error",
            "error": str(e)
        }


def get_comprehensive_health_check(
    search_engine=None,
    index_manager=None
) -> Dict[str, Any]:
    """
    Perform comprehensive health check of all system components.
    
    Args:
        search_engine: SimilaritySearchEngine instance (optional)
        index_manager: ESIndexManager instance (optional)
        
    Returns:
        Dictionary with comprehensive health information
    """
    health_status = {
        "status": "healthy",
        "timestamp": time.time(),
        "version": settings.api_version,
        "components": {}
    }
    
    # Check disk space
    disk_health = check_disk_space()
    health_status["components"]["disk"] = disk_health
    if disk_health["status"] != "healthy":
        health_status["status"] = "degraded"
    
    # Check memory
    memory_health = check_memory_usage()
    health_status["components"]["memory"] = memory_health
    if memory_health["status"] != "healthy":
        health_status["status"] = "degraded"
    
    # Check search engine
    if search_engine:
        health_status["components"]["search_engine"] = {"status": "healthy"}
        
        # Check Elasticsearch
        if hasattr(search_engine, 'vector_store') and search_engine.vector_store:
            es_health = check_elasticsearch_health(search_engine.vector_store.es)
            health_status["components"]["elasticsearch"] = es_health
            if es_health["status"] != "green":
                health_status["status"] = "degraded"
            
            # Check index
            index_health = check_index_health(search_engine.vector_store)
            health_status["components"]["index"] = index_health
            if index_health["status"] != "healthy":
                health_status["status"] = "degraded"
        
        # Check models
        if hasattr(search_engine, 'feature_extractor'):
            model_health = check_model_health(search_engine.feature_extractor)
            health_status["components"]["models"] = model_health
            if model_health["status"] != "healthy":
                health_status["status"] = "degraded"
    else:
        health_status["components"]["search_engine"] = {
            "status": "not_initialized"
        }
        health_status["status"] = "unhealthy"
    
    # Check index manager
    if index_manager:
        health_status["components"]["index_manager"] = {
            "status": "healthy",
            "current_index": index_manager.current_index
        }
    else:
        health_status["components"]["index_manager"] = {
            "status": "not_initialized"
        }
        health_status["status"] = "unhealthy"
    
    # Generate recommendations
    health_status["recommendations"] = generate_health_recommendations(health_status)
    
    return health_status


def generate_health_recommendations(health_status: Dict[str, Any]) -> list:
    """
    Generate health recommendations based on status.
    
    Args:
        health_status: Health status dictionary
        
    Returns:
        List of recommendation strings
    """
    recommendations = []
    
    # Check disk space
    disk = health_status.get("components", {}).get("disk", {})
    if disk.get("status") == "warning":
        recommendations.append(
            f"⚠️ Disk space is at {disk.get('percent_used', 0):.1f}%. "
            "Consider freeing up space or expanding storage."
        )
    
    # Check memory
    memory = health_status.get("components", {}).get("memory", {})
    if memory.get("status") == "warning":
        recommendations.append(
            f"⚠️ Memory usage is at {memory.get('percent_used', 0):.1f}%. "
            "Consider reducing batch sizes or increasing system memory."
        )
    
    # Check Elasticsearch
    es = health_status.get("components", {}).get("elasticsearch", {})
    if es.get("status") == "yellow":
        recommendations.append(
            "⚠️ Elasticsearch cluster status is yellow. "
            "Some replica shards may not be assigned."
        )
    elif es.get("status") == "red":
        recommendations.append(
            "🔴 Elasticsearch cluster status is red. "
            "Some primary shards are not assigned!"
        )
    
    # Check index
    index = health_status.get("components", {}).get("index", {})
    if index.get("status") == "warning" and index.get("document_count", 0) == 0:
        recommendations.append(
            "ℹ️ Index is empty. Upload some images to start using the search engine."
        )
    
    if not recommendations:
        recommendations.append("✅ All systems operating normally.")
    
    return recommendations


