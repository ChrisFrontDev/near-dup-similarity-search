"""Elasticsearch utilities for vector storage and similarity search."""

import json
import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from elasticsearch import Elasticsearch
from elasticsearch.helpers import streaming_bulk
import numpy as np

from .config import settings
from .es_client_factory import create_elasticsearch_client, verify_elasticsearch_connection

logger = logging.getLogger(__name__)


@dataclass
class BatchResult:
    """Result of a batch indexing operation for a single document."""
    document_id: Optional[str]
    success: bool
    image_path: str
    error: Optional[str] = None
    error_type: Optional[str] = None


class ElasticsearchVectorStore:
    """Elasticsearch wrapper for storing and searching image feature vectors."""
    
    def __init__(self, 
                 index_name: str,
                 host: str = None,
                 port: int = None,
                 username: str = None,
                 password: str = None):
        """Initialize Elasticsearch connection.
        
        Args:
            index_name: Index name for storing vectors (required)
            host: Elasticsearch host (defaults to settings)
            port: Elasticsearch port (defaults to settings)
            username: Authentication username (defaults to settings)
            password: Authentication password (defaults to settings)
        """
        self.index_name = index_name
        
        # Create Elasticsearch client using centralized factory
        self.es = create_elasticsearch_client(
            host=host,
            port=port,
            username=username,
            password=password
        )
        
        # Verify connection
        verify_elasticsearch_connection(self.es)
    
    def create_index(self, feature_dimension: int, delete_if_exists: bool = False):
        """Create the index for storing image vectors.
        
        Args:
            feature_dimension: Dimension of the feature vectors
            delete_if_exists: Whether to delete existing index
        """
        if delete_if_exists and self.es.indices.exists(index=self.index_name):
            self.es.indices.delete(index=self.index_name)
            logger.info(f"Deleted existing index: {self.index_name}")
        
        if not self.es.indices.exists(index=self.index_name):
            index_mapping = {
                "mappings": {
                    "properties": {
                        "image_path": {
                            "type": "keyword",
                            "store": True  # Store for faster retrieval
                        },
                        "image_name": {
                            "type": "text",
                            "analyzer": "standard",
                            "store": True,
                            "fields": {
                                "keyword": {
                                    "type": "keyword",
                                    "ignore_above": 256
                                }
                            }
                        },
                        "features": {
                            "type": "dense_vector",
                            "dims": feature_dimension,
                            "index": True,
                            "similarity": "cosine",
                            "index_options": {
                                "type": "hnsw",
                                "m": 24,  # Higher connectivity for better accuracy
                                "ef_construction": 300  # Higher quality construction
                            }
                        },
                        "metadata": {
                            "type": "object",
                            "dynamic": True,
                            "properties": {
                                "file_size": {"type": "long", "doc_values": True},
                                "image_width": {"type": "integer", "doc_values": True},
                                "image_height": {"type": "integer", "doc_values": True},
                                "format": {"type": "keyword", "doc_values": True},
                                "created_date": {"type": "date"},
                                "processed_date": {"type": "date"},
                                "quality_score": {"type": "float", "doc_values": True},
                                "tags": {"type": "keyword"},
                                "source_directory": {"type": "keyword"},
                                "processing_time_ms": {"type": "float"}
                            }
                        },
                        "timestamp": {
                            "type": "date",
                            "format": "strict_date_optional_time||epoch_millis"
                        }
                    }
                },
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                    "refresh_interval": "30s",  # Slower refresh for better bulk performance
                    "index.merge.policy.max_merged_segment": "5gb",
                    "index.translog.flush_threshold_size": "1gb",
                    "index.codec": "best_compression",  # Better compression for vectors
                    "index.mapping.total_fields.limit": 2000,
                    "index.max_result_window": 100000,  # For large result sets
                    
                    # Advanced performance settings
                    "index.merge.policy.segments_per_tier": 8,
                    "index.merge.policy.max_merge_at_once": 8,
                    "index.translog.sync_interval": "5s",
                    
                    # Search performance optimizations
                    "index.search.slowlog.threshold.query.warn": "2s",
                    "index.search.slowlog.threshold.query.info": "1s",
                    "index.search.slowlog.threshold.fetch.warn": "1s",
                    "index.indexing.slowlog.threshold.index.warn": "5s",
                    
                    # Text analysis for better search
                    "analysis": {
                        "analyzer": {
                            "standard_analyzer": {
                                "type": "standard",
                                "filter": ["lowercase"]
                            }
                        }
                    }
                }
            }
            
            self.es.indices.create(index=self.index_name, body=index_mapping)
            logger.info(f"Created index: {self.index_name} with dimension {feature_dimension}")
    
    def add_image_features(self, 
                          image_path: str, 
                          features: np.ndarray, 
                          metadata: Dict[str, Any] = None,
                          refresh: bool = False) -> str:
        """Add image features to the index.
        
        Args:
            image_path: Path to the image file
            features: Feature vector
            metadata: Additional metadata
            refresh: Whether to refresh index immediately (default: False for better performance)
            
        Returns:
            Document ID
        """
        import os
        from datetime import datetime
        
        doc = {
            "image_path": image_path,
            "image_name": os.path.basename(image_path),
            "features": features.tolist() if isinstance(features, np.ndarray) else features,
            "metadata": metadata or {},
            "timestamp": datetime.now().isoformat()
        }
        
        # Only refresh if explicitly requested (e.g., for immediate search after upload)
        result = self.es.index(index=self.index_name, body=doc, refresh=refresh)
        doc_id = result['_id']
        
        logger.debug(
            "Added image features to index",
            extra={
                "document_id": doc_id,
                "image_path": image_path,
                "image_name": os.path.basename(image_path),
                "feature_dimension": len(features),
                "refresh": refresh
            }
        )
        return doc_id
    
    def add_batch_features(self, 
                          image_data: List[Tuple[str, np.ndarray, Dict[str, Any]]],
                          failure_threshold: float = 0.1) -> List[BatchResult]:
        """Add multiple image features in batch with detailed results.
        
        Args:
            image_data: List of (image_path, features, metadata) tuples
            failure_threshold: Maximum acceptable failure rate (default: 0.1 = 10%)
            
        Returns:
            List of BatchResult objects with detailed success/failure information
            
        Raises:
            VectorStorageError: If failure rate exceeds threshold
        """
        import os
        from datetime import datetime
        from elasticsearch.helpers import streaming_bulk
        
        # Prepare bulk actions with path tracking
        actions = []
        image_paths = []
        
        for image_path, features, metadata in image_data:
            doc = {
                "_index": self.index_name,
                "_source": {
                    "image_path": image_path,
                    "image_name": os.path.basename(image_path),
                    "features": features.tolist() if isinstance(features, np.ndarray) else features,
                    "metadata": metadata or {},
                    "timestamp": datetime.now().isoformat()
                }
            }
            actions.append(doc)
            image_paths.append(image_path)
        
        # Execute bulk operation with streaming_bulk to get real document IDs
        results = []
        success_count = 0
        failed_count = 0
        
        try:
            # streaming_bulk returns (success, info) for each document
            for idx, (success, info) in enumerate(streaming_bulk(
                self.es,
                actions,
                chunk_size=1000,  # Process 1000 docs at a time
                max_retries=3,
                request_timeout=120,
                raise_on_error=False,  # Don't stop on individual failures
                raise_on_exception=False
            )):
                image_path = image_paths[idx] if idx < len(image_paths) else "unknown"
                
                if success:
                    # Extract the real Elasticsearch document ID
                    doc_id = info['index']['_id']
                    results.append(BatchResult(
                        document_id=doc_id,
                        success=True,
                        image_path=image_path
                    ))
                    success_count += 1
                else:
                    # Document failed to index
                    error_info = info.get('index', {})
                    error_msg = str(error_info.get('error', 'Unknown error'))
                    error_type = error_info.get('error', {}).get('type', 'unknown') if isinstance(error_info.get('error'), dict) else 'unknown'
                    
                    results.append(BatchResult(
                        document_id=None,
                        success=False,
                        image_path=image_path,
                        error=error_msg,
                        error_type=error_type
                    ))
                    failed_count += 1
                    
                    logger.warning(
                        "Failed to index document",
                        extra={
                            "image_path": image_path,
                            "error_type": error_type,
                            "error": error_msg
                        }
                    )
            
            logger.info(
                "Bulk indexing completed",
                extra={
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "total": len(image_data),
                    "success_rate": f"{(success_count/len(image_data)*100):.1f}%"
                }
            )
            
            # Check failure rate and raise if exceeds threshold
            if len(image_data) > 0:
                failure_rate = failed_count / len(image_data)
                
                if failure_rate > failure_threshold:
                    from .exceptions import VectorStorageError
                    error_msg = (
                        f"Batch indexing failure rate ({failure_rate:.1%}) "
                        f"exceeded threshold ({failure_threshold:.1%}). "
                        f"Failed: {failed_count}/{len(image_data)} documents"
                    )
                    logger.error(error_msg)
                    raise VectorStorageError(error_msg, details={
                        "total_documents": len(image_data),
                        "failed_count": failed_count,
                        "success_count": success_count,
                        "failure_rate": failure_rate,
                        "threshold": failure_threshold
                    })
            
        except Exception as bulk_error:
            logger.error(
                "Bulk operation failed catastrophically",
                extra={
                    "error": str(bulk_error),
                    "error_type": type(bulk_error).__name__,
                    "processed_count": len(results)
                }
            )
            # Return error results for any documents not yet processed
            while len(results) < len(image_data):
                idx = len(results)
                results.append(BatchResult(
                    document_id=None,
                    success=False,
                    image_path=image_paths[idx] if idx < len(image_paths) else "unknown",
                    error=str(bulk_error),
                    error_type=type(bulk_error).__name__
                ))
        
        return results
    
    def force_refresh(self):
        """Force refresh the index to make documents searchable immediately."""
        try:
            self.es.indices.refresh(index=self.index_name)
            logger.info(f"Refreshed index: {self.index_name}")
        except Exception as e:
            logger.error(f"Error refreshing index: {e}")
    
    def search_similar(self, 
                      query_features: np.ndarray, 
                      k: int = None,
                      min_score: float = None,
                      exclude_path: str = None) -> List[Dict[str, Any]]:
        """Search for similar images.
        
        Args:
            query_features: Query feature vector
            k: Number of results to return
            min_score: Minimum similarity score
            exclude_path: Image path to exclude from results
            
        Returns:
            List of search results with scores
        """
        k = k or settings.max_results
        min_score = min_score or settings.similarity_threshold
        
        # Build optimized KNN query with dynamic parameters
        # Adaptive num_candidates based on index size and search requirements
        doc_count = self.get_document_count()
        
        # Dynamic num_candidates calculation for better accuracy vs speed tradeoff
        if doc_count < 1000:
            num_candidates = min(doc_count, k * 20)
        elif doc_count < 10000:
            num_candidates = min(k * 50, 5000)
        else:
            num_candidates = min(k * 100, 10000)
        
        # Ensure num_candidates is at least k
        num_candidates = max(num_candidates, k)
        
        search_body = {
            "knn": {
                "field": "features",
                "query_vector": query_features.tolist() if isinstance(query_features, np.ndarray) else query_features,
                "k": k,
                "num_candidates": num_candidates
            },
            "size": k,
            "_source": {
                "excludes": ["features"]  # Exclude large vector from response unless needed
            }
        }
        
        # Add exclusion filter if specified
        if exclude_path:
            search_body["knn"]["filter"] = {
                "bool": {
                    "must_not": {
                        "term": {"image_path": exclude_path}
                    }
                }
            }
        
        # Execute search
        try:
            response = self.es.search(
                index=self.index_name,
                body=search_body
            )
        except Exception as e:
            logger.error(
                f"Elasticsearch search failed: {e}",
                extra={
                    "index": self.index_name,
                    "k": k,
                    "num_candidates": num_candidates,
                    "doc_count": doc_count,
                    "query_vector_dims": len(query_features),
                    "error_type": type(e).__name__,
                    "error": str(e)
                }
            )
            raise
        
        # Process results
        results = []
        for hit in response['hits']['hits']:
            score = hit['_score']
            if score >= min_score:
                result = {
                    'id': hit['_id'],
                    'score': score,
                    'image_path': hit['_source']['image_path'],
                    'image_name': hit['_source']['image_name'],
                    'metadata': hit['_source'].get('metadata', {}),
                    'timestamp': hit['_source']['timestamp'],
                    'features': hit['_source'].get('features', [])
                }
                results.append(result)
        
        return results
    
    def delete_by_path(self, image_path: str) -> int:
        """Delete documents by image path.
        
        Args:
            image_path: Path of the image to delete
            
        Returns:
            Number of deleted documents
        """
        query = {
            "term": {"image_path": image_path}
        }
        
        response = self.es.delete_by_query(
            index=self.index_name,
            body={"query": query}
        )
        
        deleted_count = response.get('deleted', 0)
        logger.info(f"Deleted {deleted_count} documents for path: {image_path}")
        return deleted_count
    
    def get_document_count(self) -> int:
        """Get total number of documents in the index."""
        response = self.es.count(index=self.index_name)
        return response['count']
    
    def index_exists(self) -> bool:
        """Check if the index exists."""
        return self.es.indices.exists(index=self.index_name)
    
    def get_index_info(self) -> Dict[str, Any]:
        """Get information about the index with error handling."""
        if not self.index_exists():
            return {"exists": False}
        
        try:
            stats = self.es.indices.stats(index=self.index_name)
            mapping = self.es.indices.get_mapping(index=self.index_name)
            
            # BUGFIX: Add error handling for potential missing keys
            size_bytes = 0
            if 'indices' in stats and self.index_name in stats['indices']:
                if 'total' in stats['indices'][self.index_name]:
                    if 'store' in stats['indices'][self.index_name]['total']:
                        size_bytes = stats['indices'][self.index_name]['total']['store'].get('size_in_bytes', 0)
            
            mapping_data = {}
            if self.index_name in mapping and 'mappings' in mapping[self.index_name]:
                mapping_data = mapping[self.index_name]['mappings']
            
            return {
                "exists": True,
                "document_count": self.get_document_count(),
                "size_in_bytes": size_bytes,
                "mapping": mapping_data
            }
            
        except KeyError as ke:
            logger.error(f"KeyError in get_index_info for index {self.index_name}: {ke}")
            return {
                "exists": True,
                "document_count": self.get_document_count(),
                "size_in_bytes": 0,
                "mapping": {},
                "error": f"KeyError accessing index stats: {ke}"
            }
        except Exception as e:
            logger.error(f"Error getting index info for {self.index_name}: {e}")
            return {
                "exists": True,
                "document_count": 0,
                "size_in_bytes": 0,
                "mapping": {},
                "error": f"Error: {e}"
            }
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get comprehensive performance metrics for optimization."""
        try:
            # Node stats for performance monitoring
            node_stats = self.es.nodes.stats(metric=['jvm', 'process', 'indices'])
            cluster_stats = self.es.cluster.stats()
            
            # Extract key performance indicators
            node_info = list(node_stats['nodes'].values())[0]
            
            metrics = {
                "cluster_health": self.es.cluster.health(),
                "memory": {
                    "heap_used_percent": node_info['jvm']['mem']['heap_used_percent'],
                    "heap_used": node_info['jvm']['mem']['heap_used_in_bytes'],
                    "heap_max": node_info['jvm']['mem']['heap_max_in_bytes']
                },
                "indices": {
                    "search_time_ms": node_info['indices']['search']['query_time_in_millis'],
                    "search_total": node_info['indices']['search']['query_total'],
                    "indexing_time_ms": node_info['indices']['indexing']['index_time_in_millis'],
                    "indexing_total": node_info['indices']['indexing']['index_total']
                },
                "disk_usage": {
                    "available_bytes": node_info.get('fs', {}).get('total', {}).get('available_in_bytes', 0),
                    "used_bytes": node_info.get('fs', {}).get('total', {}).get('used_in_bytes', 0)
                },
                "performance_recommendations": self._get_performance_recommendations(node_info)
            }
            
            return metrics
        except Exception as e:
            logger.error(f"Error getting performance metrics: {e}")
            return {"error": str(e)}
    
    def _get_performance_recommendations(self, node_info: Dict) -> List[str]:
        """Generate performance recommendations based on metrics."""
        recommendations = []
        
        # Memory recommendations
        heap_used_percent = node_info.get('jvm', {}).get('mem', {}).get('heap_used_percent', 0)
        if heap_used_percent > 85:
            recommendations.append("⚠️ Heap memory usage high (>85%). Consider increasing heap size or optimizing queries.")
        
        # Search performance recommendations
        indices_stats = node_info.get('indices', {})
        search_stats = indices_stats.get('search', {})
        
        if search_stats.get('query_total', 0) > 0:
            avg_search_time = search_stats.get('query_time_in_millis', 0) / search_stats.get('query_total', 1)
            if avg_search_time > 100:
                recommendations.append("🔍 Average search time high (>100ms). Consider optimizing vector search parameters.")
        
        # Index recommendations
        if not recommendations:
            recommendations.append("✅ Performance looks good! No immediate optimizations needed.")
        
        return recommendations
