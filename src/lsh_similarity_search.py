"""
Large Scale Similarity Search using Locality-Sensitive Hashing (LSH)
Designed for 30M+ images with hybrid LSH + Elasticsearch approach.

This module extends the duplicate detection LSH to provide similarity search
that can efficiently handle massive datasets by using LSH for candidate selection
and Elasticsearch for accurate refinement.
"""

import logging
import numpy as np
from typing import List, Dict, Set, Any, Tuple, Optional, Union
from pathlib import Path
import time
from dataclasses import dataclass, field
import json
from concurrent.futures import ThreadPoolExecutor
import threading

try:
    from datasketch import MinHashLSH, MinHash
    LSH_AVAILABLE = True
except ImportError:
    LSH_AVAILABLE = False
    logging.warning("datasketch not available. Install with: pip install datasketch")

from elasticsearch_utils import ElasticsearchVectorStore
from lsh_duplicate_detector import LSHDuplicateDetector, LSHConfig

logger = logging.getLogger(__name__)

@dataclass
class LSHSearchConfig:
    """Configuration for LSH-based similarity search optimized for 30M+ images."""
    
    # LSH Parameters for candidate selection
    lsh_threshold: float = 0.75  # LSH similarity threshold (lower = more recall, more candidates)
    num_perm: int = 64          # Number of hash functions (balance speed/accuracy)
    max_lsh_candidates: int = 1000  # Maximum LSH candidates before ES refinement
    
    # Search behavior
    enable_hybrid_search: bool = True     # Use LSH + ES hybrid approach
    es_refinement_limit: int = 500       # Max candidates sent to ES for refinement  
    auto_scale_threshold: int = 100000   # Dataset size to auto-enable LSH search
    
    # Performance optimizations
    cache_lsh_results: bool = True       # Cache LSH results for frequently queried images
    batch_es_verification: bool = True   # Use batch ES queries for candidate verification
    max_cache_size: int = 10000         # Maximum cached search results
    
    # Fallback settings
    fallback_to_es: bool = True         # Fallback to standard ES if LSH fails
    es_fallback_candidates: int = 10000  # ES candidates when LSH not available


class LSHSimilaritySearchEngine:
    """
    Large-scale similarity search engine using LSH for candidate selection
    and Elasticsearch for accurate similarity computation.
    
    This provides O(log N) similarity search instead of O(N) for massive datasets.
    """
    
    def __init__(self, 
                 vector_store: ElasticsearchVectorStore,
                 lsh_config: LSHSearchConfig = None):
        """
        Initialize LSH similarity search engine.
        
        Args:
            vector_store: Elasticsearch vector store
            lsh_config: LSH search configuration
        """
        if not LSH_AVAILABLE:
            logger.warning("LSH not available. Similarity search will fallback to standard Elasticsearch.")
            
        self.vector_store = vector_store
        self.config = lsh_config or LSHSearchConfig()
        self.lsh_index = None
        self.lsh_detector = None
        self.search_cache = {}  # Cache for search results
        self._lock = threading.Lock()  # Thread safety for cache
        
        logger.info(f"Initialized LSH Similarity Search Engine with config: {self.config}")
        
        # Initialize LSH detector for index building
        if LSH_AVAILABLE:
            try:
                lsh_detector_config = LSHConfig(
                    threshold=self.config.lsh_threshold,
                    num_perm=self.config.num_perm,
                    chunk_size=100000,
                    max_candidates=self.config.max_lsh_candidates
                )
                self.lsh_detector = LSHDuplicateDetector(vector_store, lsh_detector_config)
                logger.info("LSH detector initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize LSH detector: {e}")
                self.lsh_detector = None

    def _should_use_lsh_search(self, force_lsh: bool = None) -> bool:
        """
        Determine if LSH search should be used based on dataset size and configuration.
        
        Args:
            force_lsh: Force LSH usage (True/False) or None for auto-detection
            
        Returns:
            Whether to use LSH search
        """
        if force_lsh is not None:
            return force_lsh and LSH_AVAILABLE and self.lsh_detector is not None
            
        if not LSH_AVAILABLE or self.lsh_detector is None:
            return False
            
        if not self.config.enable_hybrid_search:
            return False
            
        # Auto-detect based on dataset size
        try:
            index_info = self.vector_store.es.indices.stats(index=self.vector_store.index_name)
            total_docs = index_info['indices'][self.vector_store.index_name]['total']['docs']['count']
            
            should_use = total_docs >= self.config.auto_scale_threshold
            
            if should_use:
                logger.info(f"Using LSH search for large dataset ({total_docs:,} images)")
            else:
                logger.info(f"Using standard ES search for smaller dataset ({total_docs:,} images)")
                
            return should_use
            
        except Exception as e:
            logger.warning(f"Could not determine dataset size for LSH auto-detection: {e}")
            return False

    def ensure_lsh_index_built(self) -> bool:
        """
        Ensure LSH index is built and ready for search.
        
        Returns:
            Whether LSH index is available
        """
        if not LSH_AVAILABLE or self.lsh_detector is None:
            return False
            
        # Check if index is already built
        if self.lsh_detector.lsh_index is not None:
            logger.debug("LSH index already built")
            return True
            
        # Build LSH index
        logger.info("Building LSH index for similarity search...")
        try:
            start_time = time.time()
            indexed_count = self.lsh_detector.build_lsh_index(batch_size=1000)
            build_time = time.time() - start_time
            
            if indexed_count > 0:
                logger.info(f"LSH index built successfully: {indexed_count:,} documents in {build_time:.1f}s")
                return True
            else:
                logger.warning("LSH index building resulted in 0 documents")
                return False
                
        except Exception as e:
            logger.error(f"Failed to build LSH index: {e}")
            return False

    def search_similar_lsh(self, 
                          query_features: Union[List[float], np.ndarray],
                          k: int = 10,
                          min_score: float = 0.7,
                          force_lsh: bool = None,
                          exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Search for similar images using LSH + Elasticsearch hybrid approach.
        
        Args:
            query_features: Query feature vector
            k: Number of results to return
            min_score: Minimum similarity score
            force_lsh: Force LSH usage (True/False/None for auto-detection)
            exclude_path: Path to exclude from results
            
        Returns:
            List of similar images with scores
        """
        start_time = time.time()
        
        # Convert features to list if numpy array
        if isinstance(query_features, np.ndarray):
            query_features_list = query_features.tolist()
        else:
            query_features_list = query_features
            
        # Generate cache key for results caching
        cache_key = None
        if self.config.cache_lsh_results:
            cache_key = self._generate_cache_key(query_features_list, k, min_score, exclude_path)
            
            with self._lock:
                if cache_key in self.search_cache:
                    logger.debug("Returning cached search results")
                    return self.search_cache[cache_key]

        # Decide whether to use LSH or fallback to standard ES
        use_lsh = self._should_use_lsh_search(force_lsh)
        
        results = []
        search_method = "unknown"
        
        if use_lsh:
            # LSH + ES Hybrid approach
            try:
                results = self._search_hybrid_lsh_es(
                    query_features_list, k, min_score, exclude_path
                )
                search_method = "lsh_hybrid"
                
            except Exception as e:
                logger.error(f"LSH search failed: {e}")
                if self.config.fallback_to_es:
                    logger.info("Falling back to standard Elasticsearch search")
                    results = self._search_standard_es(
                        query_features_list, k, min_score, exclude_path
                    )
                    search_method = "es_fallback"
                else:
                    raise e
        else:
            # Standard Elasticsearch search
            results = self._search_standard_es(
                query_features_list, k, min_score, exclude_path
            )
            search_method = "es_standard"
        
        # Cache results if caching enabled
        if self.config.cache_lsh_results and cache_key:
            with self._lock:
                # Implement LRU cache behavior
                if len(self.search_cache) >= self.config.max_cache_size:
                    # Remove oldest entry
                    oldest_key = next(iter(self.search_cache))
                    del self.search_cache[oldest_key]
                    
                self.search_cache[cache_key] = results
        
        search_time = time.time() - start_time
        logger.info(f"Similarity search completed using {search_method} in {search_time:.3f}s "
                   f"(found {len(results)} results)")
        
        return results

    def _search_hybrid_lsh_es(self, 
                             query_features: List[float],
                             k: int,
                             min_score: float,
                             exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Hybrid LSH + Elasticsearch search for maximum efficiency and accuracy.
        
        Step 1: Use LSH to get candidate documents (fast, approximate)
        Step 2: Use Elasticsearch to compute exact similarities for candidates (accurate)
        Step 3: Rank and return top results
        """
        # Ensure LSH index is built
        if not self.ensure_lsh_index_built():
            raise RuntimeError("LSH index not available for hybrid search")
        
        # Step 1: Get LSH candidates
        logger.debug("Getting LSH candidates...")
        lsh_candidates = self.lsh_detector.get_lsh_candidates(
            query_features, max_candidates=self.config.max_lsh_candidates
        )
        
        if not lsh_candidates:
            logger.info("No LSH candidates found")
            return []
        
        # Step 2: Limit candidates for ES processing
        limited_candidates = lsh_candidates[:self.config.es_refinement_limit]
        logger.debug(f"Processing {len(limited_candidates)} candidates with Elasticsearch")
        
        # Step 3: Use Elasticsearch to get exact similarities for candidates
        if self.config.batch_es_verification:
            results = self._batch_verify_candidates_es(
                query_features, limited_candidates, min_score, exclude_path
            )
        else:
            results = self._individual_verify_candidates_es(
                query_features, limited_candidates, min_score, exclude_path
            )
        
        # Step 4: Sort by score and return top k
        results.sort(key=lambda x: x.get('enhanced_score', x['score']), reverse=True)
        return results[:k]

    def _batch_verify_candidates_es(self, 
                                   query_features: List[float],
                                   candidates: List[str],
                                   min_score: float,
                                   exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Batch verify LSH candidates using Elasticsearch multi-get and vector similarity.
        """
        if not candidates:
            return []
        
        # Batch fetch candidate documents
        try:
            docs_response = self.vector_store.es.mget(
                index=self.vector_store.index_name,
                body={
                    "ids": candidates,
                    "_source": ["image_path", "features", "metadata", "image_name", "timestamp"]
                }
            )
        except Exception as e:
            logger.error(f"Batch ES fetch failed: {e}")
            return []
        
        verified_results = []
        query_features_np = np.array(query_features, dtype=np.float32)
        
        # Process each candidate document
        for doc_response in docs_response['docs']:
            if not doc_response.get('found', False):
                continue
                
            doc = doc_response['_source']
            doc_id = doc_response['_id']
            
            # Skip if excluded path
            if exclude_path and doc.get('image_path') == exclude_path:
                continue
            
            # Get candidate features
            candidate_features = doc.get('features')
            if not candidate_features:
                continue
            
            # Compute exact cosine similarity
            try:
                candidate_features_np = np.array(candidate_features, dtype=np.float32)
                similarity = np.dot(query_features_np, candidate_features_np) / (
                    np.linalg.norm(query_features_np) * np.linalg.norm(candidate_features_np) + 1e-8
                )
                
                # Only include if above minimum score
                if similarity >= min_score:
                    verified_results.append({
                        'id': doc_id,
                        'score': float(similarity),
                        'enhanced_score': float(similarity),  # Could add additional scoring here
                        'image_path': doc.get('image_path', 'unknown'),
                        'image_name': doc.get('image_name', 'unknown'),
                        'metadata': doc.get('metadata', {}),
                        'timestamp': doc.get('timestamp'),
                        'features': candidate_features,
                        'search_method': 'lsh_hybrid'
                    })
                    
            except Exception as e:
                logger.warning(f"Error computing similarity for candidate {doc_id}: {e}")
                continue
        
        return verified_results

    def _individual_verify_candidates_es(self, 
                                        query_features: List[float],
                                        candidates: List[str],
                                        min_score: float,
                                        exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Verify LSH candidates individually (fallback method).
        """
        verified_results = []
        query_features_np = np.array(query_features, dtype=np.float32)
        
        for candidate_id in candidates:
            try:
                # Get document
                doc = self.vector_store.es.get(
                    index=self.vector_store.index_name,
                    id=candidate_id,
                    _source=["image_path", "features", "metadata", "image_name", "timestamp"]
                )
                
                doc_data = doc['_source']
                
                # Skip if excluded path
                if exclude_path and doc_data.get('image_path') == exclude_path:
                    continue
                
                # Get features and compute similarity
                candidate_features = doc_data.get('features')
                if not candidate_features:
                    continue
                
                candidate_features_np = np.array(candidate_features, dtype=np.float32)
                similarity = np.dot(query_features_np, candidate_features_np) / (
                    np.linalg.norm(query_features_np) * np.linalg.norm(candidate_features_np) + 1e-8
                )
                
                # Only include if above minimum score
                if similarity >= min_score:
                    verified_results.append({
                        'id': candidate_id,
                        'score': float(similarity),
                        'enhanced_score': float(similarity),
                        'image_path': doc_data.get('image_path', 'unknown'),
                        'image_name': doc_data.get('image_name', 'unknown'),
                        'metadata': doc_data.get('metadata', {}),
                        'timestamp': doc_data.get('timestamp'),
                        'features': candidate_features,
                        'search_method': 'lsh_hybrid'
                    })
                    
            except Exception as e:
                logger.warning(f"Error verifying individual candidate {candidate_id}: {e}")
                continue
                
        return verified_results

    def _search_standard_es(self, 
                           query_features: List[float],
                           k: int,
                           min_score: float,
                           exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Standard Elasticsearch vector search (fallback method).
        """
        try:
            # Use the vector store's existing search method
            results = self.vector_store.search_similar(
                query_features=np.array(query_features),
                k=min(k, self.config.es_fallback_candidates),  # Respect ES limits
                min_score=min_score,
                exclude_path=exclude_path
            )
            
            # Add search method metadata
            for result in results:
                result['search_method'] = 'es_standard'
                
            return results
            
        except Exception as e:
            logger.error(f"Standard ES search failed: {e}")
            return []

    def _generate_cache_key(self, 
                           query_features: List[float],
                           k: int,
                           min_score: float,
                           exclude_path: str = None) -> str:
        """
        Generate a cache key for search results.
        """
        import hashlib
        
        # Create a deterministic hash of search parameters
        key_data = {
            'features_hash': hashlib.md5(str(query_features[:10]).encode()).hexdigest()[:8],  # First 10 features
            'k': k,
            'min_score': min_score,
            'exclude_path': exclude_path or 'none'
        }
        
        key_string = f"{key_data['features_hash']}_{key_data['k']}_{key_data['min_score']}_{key_data['exclude_path']}"
        return key_string

    def get_search_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the LSH similarity search engine.
        
        Returns:
            Dictionary with search statistics
        """
        stats = {
            'lsh_available': LSH_AVAILABLE,
            'lsh_detector_ready': self.lsh_detector is not None and self.lsh_detector.lsh_index is not None,
            'cache_enabled': self.config.cache_lsh_results,
            'cached_searches': len(self.search_cache),
            'max_cache_size': self.config.max_cache_size,
            'hybrid_search_enabled': self.config.enable_hybrid_search,
            'auto_scale_threshold': self.config.auto_scale_threshold,
            'config': {
                'lsh_threshold': self.config.lsh_threshold,
                'num_perm': self.config.num_perm,
                'max_lsh_candidates': self.config.max_lsh_candidates,
                'es_refinement_limit': self.config.es_refinement_limit
            }
        }
        
        # Add LSH detector stats if available
        if self.lsh_detector:
            try:
                lsh_stats = self.lsh_detector.get_lsh_stats()
                stats['lsh_detector_stats'] = lsh_stats
            except Exception as e:
                stats['lsh_detector_stats'] = {'error': str(e)}
        
        return stats

    def clear_cache(self):
        """Clear the search results cache."""
        with self._lock:
            self.search_cache.clear()
        logger.info("Search cache cleared")

    def rebuild_lsh_index(self, batch_size: int = 1000) -> bool:
        """
        Rebuild the LSH index (useful for index updates).
        
        Args:
            batch_size: Batch size for index building
            
        Returns:
            Whether rebuild was successful
        """
        if not LSH_AVAILABLE or self.lsh_detector is None:
            logger.warning("Cannot rebuild LSH index: LSH not available")
            return False
        
        logger.info("Rebuilding LSH index...")
        try:
            # Clear existing index
            self.lsh_detector.lsh_index = None
            
            # Clear cache as it may be invalid
            self.clear_cache()
            
            # Rebuild index
            return self.ensure_lsh_index_built()
            
        except Exception as e:
            logger.error(f"Failed to rebuild LSH index: {e}")
            return False


def create_lsh_similarity_search_engine(vector_store: ElasticsearchVectorStore,
                                       lsh_threshold: float = 0.75,
                                       max_lsh_candidates: int = 1000,
                                       es_refinement_limit: int = 500) -> LSHSimilaritySearchEngine:
    """
    Create an optimized LSH similarity search engine for 30M+ images.
    
    Args:
        vector_store: Elasticsearch vector store
        lsh_threshold: LSH similarity threshold (lower = more recall)
        max_lsh_candidates: Maximum LSH candidates before refinement
        es_refinement_limit: Maximum candidates sent to ES for exact scoring
        
    Returns:
        LSH similarity search engine optimized for large scale
    """
    config = LSHSearchConfig(
        lsh_threshold=lsh_threshold,
        num_perm=64,  # Good balance for 30M images
        max_lsh_candidates=max_lsh_candidates,
        enable_hybrid_search=True,
        es_refinement_limit=es_refinement_limit,
        auto_scale_threshold=100000,  # Auto-enable LSH for 100K+ images
        cache_lsh_results=True,
        batch_es_verification=True,
        max_cache_size=10000,
        fallback_to_es=True,
        es_fallback_candidates=10000
    )
    
    return LSHSimilaritySearchEngine(vector_store, config)
