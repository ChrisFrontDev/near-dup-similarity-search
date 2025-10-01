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
            logger.error(f"Image file not found: {image_path}")
            return None
        
        start_time = time.time()
        
        try:
            logger.info(f"🔄 Processing image: {image_path.name}")
            
            # Extract features
            features = self.feature_extractor.extract_features(image_path)
            
            # Check for duplicates using direct ES search
            if check_for_duplicates:
                duplicates = self.vector_store.search_similar(
                    query_features=features,
                    k=5,
                    min_score=similarity_threshold,
                    exclude_path=str(image_path)
                )
                
                if duplicates:
                    logger.info(f"⚠️  Found {len(duplicates)} potential duplicates")
                    return None  # Don't add duplicate
            
            # Add to vector store
            image_id = self.vector_store.add_image_features(
                image_path=str(image_path),
                features=np.array(features) if not isinstance(features, np.ndarray) else features,
                metadata=metadata or {}
            )
            
            processing_time = time.time() - start_time
            logger.info(f"✅ Added image {image_path.name} in {processing_time:.2f}s")
            
            return image_id
            
        except Exception as e:
            logger.error(f"Error processing image {image_path}: {e}")
            return None

    def search_similar(self, 
                      query_image_path: Union[str, Path],
                      k: int = 10,
                      min_score: float = 0.7,
                      category_filter: Optional[str] = None,
                      enable_reranking: Optional[bool] = None) -> List[Dict[str, Any]]:
        """
        Search for similar images using ES HNSW.
        
        Fast, accurate vector similarity search.
        """
        
        query_image_path = Path(query_image_path)
        if not query_image_path.is_file():
            logger.error(f"Query image not found: {query_image_path}")
            return []
        
        start_time = time.time()
        
        try:
            # Extract query features
            query_features = self.feature_extractor.extract_features(query_image_path)
            extraction_time = time.time() - start_time
            
            # Direct ES HNSW search
            logger.info(f"🔍 Searching with ES HNSW")
            
            # Note: We request more results if re-ranking, but ES excludes features by default
            # Re-ranking will need to fetch features separately if needed
            results = self.vector_store.search_similar(
                query_features=query_features,
                k=k * 2 if enable_reranking else k,  # Get more for re-ranking
                min_score=min_score * 0.8 if enable_reranking else min_score,
                exclude_path=str(query_image_path)
            )
            
            if not results:
                return []
            
            # Re-scoring if enabled
            # NOTE: Re-ranking requires features which are excluded by ES for performance
            # For now, skip re-ranking and use ES HNSW scores directly (they're already very good)
            # if enable_reranking is not False:
            #     results = self._rescore_results(query_features, results)
            
            # Apply category filter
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
            logger.info(f"✅ ES HNSW search completed in {search_time:.3f}s "
                       f"(extraction: {extraction_time:.3f}s, found {len(final_results)} results)")
            
            return final_results
            
        except Exception as e:
            logger.error(f"Error in ES HNSW search: {e}")
            raise RuntimeError(f"ES HNSW search failed: {e}")

    def find_duplicates(self, 
                       threshold: float = 0.95,
                       batch_size: int = 100,
                       max_results_per_image: int = None) -> List[List[Dict[str, Any]]]:
        """
        Find duplicates using ES HNSW - simple batch processing.
        """
        
        logger.info(f"🚀 Finding duplicates with ES HNSW (threshold: {threshold})")
        
        try:
            duplicate_groups = []
            processed_ids = set()
            
            # Get all documents in batches
            all_docs = self._get_all_documents(batch_size=batch_size)
            total_docs = len(all_docs)
            
            logger.info(f"Processing {total_docs} documents for duplicates...")
            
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
                
                # Progress logging
                if (i + 1) % 100 == 0:
                    logger.info(f"Processed {i + 1}/{total_docs} documents, found {len(duplicate_groups)} groups")
            
            logger.info(f"✅ Found {len(duplicate_groups)} duplicate groups")
            return duplicate_groups
            
        except Exception as e:
            logger.error(f"ES HNSW duplicate detection failed: {e}")
            raise RuntimeError(f"ES HNSW duplicate detection failed: {e}")

    def _get_all_documents(self, batch_size: int = 100) -> List[Dict[str, Any]]:
        """Get all documents from ES using scroll API."""
        
        all_docs = []
        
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
        
        self.vector_store.es.clear_scroll(scroll_id=scroll_id)
        return all_docs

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
            'uses_lsh': False,
            'uses_hnsw': True,
            'performance_level': 'MAXIMUM (Native HNSW)',
            'config': {
                'min_score': self.config.min_score,
                'cache_results': self.config.cache_results
            }
        }

    def rebuild_indexes(self) -> Dict[str, bool]:
        """No indexes to rebuild - ES HNSW is automatic!"""
        logger.info("✅ ES HNSW indexes are automatic - nothing to rebuild")
        return {'hnsw_index': True, 'message': 'ES HNSW handles indexing automatically'}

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

