"""
Similarity Search Engine using Elasticsearch HNSW.

High-performance image similarity search leveraging Elasticsearch 8+ native
HNSW (Hierarchical Navigable Small World) vector indexing.
"""

import logging
import numpy as np
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
import time
from dataclasses import dataclass, field

from .model_factory import ConfigurableFeatureExtractor, create_feature_extractor_for_index
from .elasticsearch_utils import ElasticsearchVectorStore
from .config import settings

logger = logging.getLogger(__name__)


@dataclass
class SearchConfig:
    """Search engine configuration."""
    
    # Model settings
    model_configs: List[str] = field(default_factory=list)
    feature_fusion: str = "weighted_concat"
    
    # Search settings
    min_score: float = 0.7
    cache_results: bool = True


class SimilaritySearchEngine:
    """
    Similarity search engine using Elasticsearch native HNSW.
    
    Fast, accurate vector search leveraging ES 8+ built-in HNSW indexing.
    Optimized for datasets from thousands to millions of images.
    """
    
    def __init__(self,
                 es_index: str,
                 search_config: SearchConfig = None,
                 device: str = settings.device,
                 es_host: str = settings.elasticsearch_host,
                 es_port: int = settings.elasticsearch_port,
                 es_username: Optional[str] = settings.elasticsearch_username,
                 es_password: Optional[str] = settings.elasticsearch_password):
        """Initialize SIMPLE search engine - Pure ES HNSW.
        
        Args:
            es_index: Elasticsearch index name
            search_config: Search configuration
            device: Device to run models on
            es_host: Elasticsearch host
            es_port: Elasticsearch port
            es_username: Elasticsearch username (optional)
            es_password: Elasticsearch password (optional)
        """
        
        self.config = search_config or SearchConfig()
        logger.info("🚀 Initializing Similarity Search Engine (ES HNSW)")
        
        # Initialize feature extractor
        if self.config.model_configs:
            self.feature_extractor = ConfigurableFeatureExtractor(
                model_configs=self.config.model_configs,
                device=device,
                feature_fusion=self.config.feature_fusion
            )
        else:
            self.feature_extractor = create_feature_extractor_for_index(
                index_name=es_index,
                device=device
            )
        
        # Initialize Elasticsearch
        self.vector_store = ElasticsearchVectorStore(
            index_name=es_index,
            host=es_host,
            port=es_port,
            username=es_username,
            password=es_password
        )
        
        # Create index with HNSW
        if not hasattr(self.feature_extractor, 'get_feature_dimension'):
            error_msg = "❌ CRITICAL: Feature extractor missing get_feature_dimension method!"
            logger.error(error_msg)
            raise AttributeError(error_msg)
            
        feature_dim = self.feature_extractor.get_feature_dimension()
        if not feature_dim or feature_dim <= 0:
            error_msg = f"❌ CRITICAL: Invalid feature dimension: {feature_dim}"
            logger.error(error_msg)
            raise ValueError(error_msg)
            
        logger.info(f"✅ Using feature dimension: {feature_dim}")
        self.vector_store.create_index(feature_dimension=feature_dim)
        
        # Simple result cache (optional)
        self.search_cache = {} if self.config.cache_results else None
        
        logger.info("✅ Similarity Search Engine initialized")

    def add_image(self, 
                  image_path: Union[str, Path], 
                  metadata: Optional[Dict[str, Any]] = None,
                  check_for_duplicates: bool = True,
                  similarity_threshold: float = 0.85) -> Optional[str]:
        """Add image with optional duplicate detection."""
        
        image_path = Path(image_path)
        if not image_path.is_file():
            logger.error(
                "Image file not found",
                extra={
                    "image_path": str(image_path),
                    "operation": "add_image"
                }
            )
            return None
        
        start_time = time.time()
        
        try:
            logger.info(
                "Processing image for indexing",
                extra={
                    "image_name": image_path.name,
                    "image_path": str(image_path),
                    "check_duplicates": check_for_duplicates,
                    "similarity_threshold": similarity_threshold
                }
            )
            
            # Extract features
            feature_start = time.time()
            features = self.feature_extractor.extract_features(image_path)
            feature_time = time.time() - feature_start
            
            # Check for duplicates using direct ES search
            duplicate_count = 0
            if check_for_duplicates:
                dup_start = time.time()
                duplicates = self.vector_store.search_similar(
                    query_features=features,
                    k=5,
                    min_score=similarity_threshold,
                    exclude_path=str(image_path)
                )
                dup_time = time.time() - dup_start
                duplicate_count = len(duplicates)
                
                if duplicates:
                    logger.info(
                        "Duplicate image detected, skipping",
                        extra={
                            "image_name": image_path.name,
                            "duplicate_count": duplicate_count,
                            "threshold": similarity_threshold,
                            "duplicate_check_time_ms": dup_time * 1000
                        }
                    )
                    return None  # Don't add duplicate
            
            # Add to vector store with immediate refresh for availability
            index_start = time.time()
            image_id = self.vector_store.add_image_features(
                image_path=str(image_path),
                features=np.array(features) if not isinstance(features, np.ndarray) else features,
                metadata=metadata or {},
                refresh=True  # Refresh immediately for single image uploads
            )
            index_time = time.time() - index_start
            
            processing_time = time.time() - start_time
            logger.info(
                "Image indexed successfully",
                extra={
                    "image_name": image_path.name,
                    "document_id": image_id,
                    "total_time_ms": processing_time * 1000,
                    "feature_extraction_ms": feature_time * 1000,
                    "indexing_ms": index_time * 1000,
                    "duplicate_check": check_for_duplicates,
                    "duplicates_found": duplicate_count
                }
            )
            
            return image_id
            
        except Exception as e:
            logger.error(
                "Failed to process image",
                extra={
                    "image_path": str(image_path),
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_time_ms": (time.time() - start_time) * 1000
                }
            )
            return None

    def search_similar(self, 
                      query_image_path: Union[str, Path],
                      k: int = 10,
                      min_score: float = 0.7,
                      category_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Search for similar images using ES HNSW.
        
        Fast, accurate vector similarity search.
        """
        
        query_image_path = Path(query_image_path)
        if not query_image_path.is_file():
            logger.error(
                "Query image not found",
                extra={
                    "query_image": str(query_image_path),
                    "operation": "search_similar"
                }
            )
            return []
        
        start_time = time.time()
        
        try:
            # Extract query features
            feature_start = time.time()
            query_features = self.feature_extractor.extract_features(query_image_path)
            extraction_time = time.time() - feature_start
            
            logger.info(
                "Performing similarity search",
                extra={
                    "query_image": query_image_path.name,
                    "k": k,
                    "min_score": min_score,
                    "category_filter": category_filter,
                    "feature_extraction_ms": extraction_time * 1000
                }
            )
            
            # Direct ES HNSW search
            search_start = time.time()
            results = self.vector_store.search_similar(
                query_features=query_features,
                k=k,
                min_score=min_score,
                exclude_path=str(query_image_path)
            )
            vector_search_time = time.time() - search_start
            
            if not results:
                logger.info(
                    "No similar images found",
                    extra={
                        "query_image": query_image_path.name,
                        "k": k,
                        "min_score": min_score,
                        "search_time_ms": vector_search_time * 1000
                    }
                )
                return []
            
            # Apply category filter
            initial_count = len(results)
            if category_filter:
                results = [
                    r for r in results 
                    if r.get('metadata', {}).get('category') == category_filter
                ]
            
            # Final filtering
            final_results = [
                r for r in results[:k] 
                if r.get('final_score', r['score']) >= min_score
            ]
            
            search_time = time.time() - start_time
            logger.info(
                "Similarity search completed",
                extra={
                    "query_image": query_image_path.name,
                    "total_time_ms": search_time * 1000,
                    "feature_extraction_ms": extraction_time * 1000,
                    "vector_search_ms": vector_search_time * 1000,
                    "initial_results": initial_count,
                    "filtered_results": len(results),
                    "final_results": len(final_results),
                    "category_filter": category_filter
                }
            )
            
            return final_results
            
        except Exception as e:
            logger.error(
                "Similarity search failed",
                extra={
                    "query_image": str(query_image_path),
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "k": k,
                    "min_score": min_score
                }
            )
            raise RuntimeError(f"ES HNSW search failed: {e}")

    def find_duplicates(self, 
                       threshold: float = 0.95,
                       batch_size: int = 100,
                       max_results_per_image: int = None) -> List[List[Dict[str, Any]]]:
        """
        Find duplicates using ES HNSW - simple batch processing.
        """
        
        start_time = time.time()
        logger.info(
            "Starting duplicate detection",
            extra={
                "threshold": threshold,
                "batch_size": batch_size,
                "max_results_per_image": max_results_per_image
            }
        )
        
        try:
            duplicate_groups = []
            processed_ids = set()
            
            # Get all documents in batches
            fetch_start = time.time()
            all_docs = self._get_all_documents(batch_size=batch_size)
            total_docs = len(all_docs)
            fetch_time = time.time() - fetch_start
            
            logger.info(
                "Documents fetched for duplicate detection",
                extra={
                    "total_documents": total_docs,
                    "fetch_time_ms": fetch_time * 1000
                }
            )
            
            for i, doc in enumerate(all_docs):
                doc_id = doc['id']
                
                # Skip if already in a duplicate group
                if doc_id in processed_ids:
                    continue
                
                features = doc.get('features')
                if not features:
                    continue
                
                # Search for similar images
                similar = self.vector_store.search_similar(
                    query_features=np.array(features),
                    k=max_results_per_image or 10,
                    min_score=threshold,
                    exclude_path=doc.get('image_path')
                )
                
                # If we found duplicates, create a group
                if similar:
                    group = [doc]
                    processed_ids.add(doc_id)
                    
                    for sim_result in similar:
                        sim_id = sim_result.get('id')
                        if sim_id and sim_id not in processed_ids:
                            group.append(sim_result)
                            processed_ids.add(sim_id)
                    
                    if len(group) > 1:
                        duplicate_groups.append(group)
                
                # Progress logging every 100 documents
                if (i + 1) % 100 == 0:
                    progress = (i + 1) / total_docs * 100
                    logger.info(
                        "Duplicate detection progress",
                        extra={
                            "processed": i + 1,
                            "total": total_docs,
                            "progress_percent": f"{progress:.1f}%",
                            "groups_found": len(duplicate_groups),
                            "images_in_groups": len(processed_ids)
                        }
                    )
            
            total_time = time.time() - start_time
            logger.info(
                "Duplicate detection completed",
                extra={
                    "total_documents": total_docs,
                    "duplicate_groups": len(duplicate_groups),
                    "images_in_duplicates": len(processed_ids),
                    "total_time_seconds": total_time,
                    "threshold": threshold,
                    "avg_time_per_doc_ms": (total_time / total_docs * 1000) if total_docs > 0 else 0
                }
            )
            return duplicate_groups
            
        except Exception as e:
            logger.error(
                "Duplicate detection failed",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "threshold": threshold,
                    "elapsed_time_seconds": time.time() - start_time
                }
            )
            raise RuntimeError(f"ES HNSW duplicate detection failed: {e}")

    def _get_all_documents(self, batch_size: int = 100) -> List[Dict[str, Any]]:
        """Get all documents from ES using scroll API with proper error handling."""
        
        all_docs = []
        scroll_id = None
        
        try:
            response = self.vector_store.es.search(
                index=self.vector_store.index_name,
                body={
                    "query": {"match_all": {}},
                    "_source": ["image_path", "features", "metadata", "image_name", "timestamp"]
                },
                size=batch_size,
                scroll='5m'
            )
            
            scroll_id = response['_scroll_id']
            
            while True:
                hits = response['hits']['hits']
                if not hits:
                    break
                
                for hit in hits:
                    all_docs.append({
                        'id': hit['_id'],
                        'image_path': hit['_source'].get('image_path'),
                        'image_name': hit['_source'].get('image_name'),
                        'features': hit['_source'].get('features'),
                        'metadata': hit['_source'].get('metadata', {}),
                        'timestamp': hit['_source'].get('timestamp')
                    })
                
                response = self.vector_store.es.scroll(scroll_id=scroll_id, scroll='5m')
            
            return all_docs
            
        finally:
            # Always clear scroll context to free Elasticsearch resources
            if scroll_id:
                try:
                    self.vector_store.es.clear_scroll(scroll_id=scroll_id)
                    logger.debug(f"Cleared scroll context: {scroll_id}")
                except Exception as scroll_error:
                    logger.warning(f"Failed to clear scroll context: {scroll_error}")

    def _rescore_results(self, 
                        query_features: np.ndarray,
                        results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Re-score results using pure cosine similarity."""
        
        query_features_np = np.array(query_features, dtype=np.float32)
        scored_results = []
        
        for result in results:
            result_features = result.get('features')
            if not result_features:
                scored_results.append(result)
                continue
            
            try:
                result_features_np = np.array(result_features, dtype=np.float32)
                
                # Pure cosine similarity
                cosine_sim = np.dot(query_features_np, result_features_np) / (
                    np.linalg.norm(query_features_np) * np.linalg.norm(result_features_np) + 1e-8
                )
                
                result['final_score'] = float(cosine_sim)
                result['component_scores'] = {'similarity': float(cosine_sim)}
                scored_results.append(result)
                
            except Exception as e:
                logger.warning(f"Error re-scoring result: {e}")
                scored_results.append(result)
        
        # Sort by final score
        scored_results.sort(key=lambda x: x.get('final_score', x['score']), reverse=True)
        return scored_results

    def get_stats(self) -> Dict[str, Any]:
        """Get search engine statistics."""
        
        try:
            index_info = self.vector_store.es.indices.stats(index=self.vector_store.index_name)
            total_docs = index_info['indices'][self.vector_store.index_name]['total']['docs']['count']
        except Exception:
            total_docs = 'unknown'
        
        return {
            'engine_type': 'ES_HNSW',
            'dataset_size': total_docs,
            'feature_extractor': type(self.feature_extractor).__name__,
            'vector_store_index': self.vector_store.index_name,
            'uses_hnsw': True,
            'performance_level': 'MAXIMUM (Native HNSW)',
            'config': {
                'min_score': self.config.min_score,
                'cache_results': self.config.cache_results
            }
        }

    def find_all_duplicates(self, threshold: float = 0.95, batch_size: int = 100, max_results: int = None) -> List[Dict[str, Any]]:
        """Find all duplicate groups."""
        
        try:
            logger.info(f"🔍 Finding duplicates with threshold {threshold}")
            
            duplicate_groups = self.find_duplicates(
                threshold=threshold,
                batch_size=batch_size,
                max_results_per_image=max_results
            )
            
            # Format results for API
            formatted_groups = []
            
            for i, group in enumerate(duplicate_groups):
                if len(group) >= 2:
                    formatted_group = {
                        'group_id': f"group_{i + 1}",
                        'count': len(group),
                        'representative': group[0] if group else {},
                        'duplicates': group[1:],
                        'avg_similarity': sum(item.get('score', threshold) for item in group) / len(group)
                    }
                    formatted_groups.append(formatted_group)
            
            logger.info(f"✅ Found {len(formatted_groups)} duplicate groups")
            return formatted_groups
            
        except Exception as e:
            logger.error(f"Error finding duplicates: {e}")
            return []

    def clear_cache(self):
        """Clear search results cache."""
        if self.search_cache is not None:
            self.search_cache.clear()
        logger.info("🧹 Search cache cleared")

