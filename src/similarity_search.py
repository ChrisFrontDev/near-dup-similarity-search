"""
CLEAN Similarity Search Engine - ALWAYS USES LSH
Simplified, high-performance search engine with LSH-only approach.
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

# LSH imports - REQUIRED (no fallback)
try:
    from .lsh_duplicate_detector import LSHDuplicateDetector, LSHConfig, create_lsh_detector
    from .lsh_similarity_search import LSHSimilaritySearchEngine, LSHSearchConfig, create_lsh_similarity_search_engine
except ImportError:
    raise ImportError("LSH components required. Install with: pip install datasketch")

logger = logging.getLogger(__name__)


@dataclass
class SearchConfig:
    """CLEAN configuration - LSH always enabled, no complex conditionals."""
    
    # Model settings
    model_configs: List[str] = field(default_factory=list)
    feature_fusion: str = "weighted_concat"
    
    # LSH settings (ALWAYS ENABLED)
    lsh_threshold: float = 0.75       # LSH candidate selection threshold
    lsh_max_candidates: int = 1000    # Max LSH candidates
    lsh_refinement_limit: int = 500   # Max candidates for ES refinement
    cache_results: bool = True        # Enable result caching


class CleanSimilaritySearchEngine:
    """
    CLEAN similarity search engine that ALWAYS uses LSH.
    No conditional logic, no fallbacks, maximum performance.
    """
    
    def __init__(self,
                 es_index: str,  # Required! Must come from IndexManager
                 search_config: SearchConfig = None,
                 device: str = settings.device,
                 es_host: str = settings.elasticsearch_host,
                 es_port: int = settings.elasticsearch_port,
                 es_username: Optional[str] = settings.elasticsearch_username,
                 es_password: Optional[str] = settings.elasticsearch_password):
        """Initialize CLEAN search engine - ALWAYS with LSH.
        
        Args:
            es_index: Elasticsearch index name (must be explicitly provided from IndexManager)
            search_config: Search configuration
            device: Device to run models on
            es_host: Elasticsearch host
            es_port: Elasticsearch port
            es_username: Elasticsearch username (optional)
            es_password: Elasticsearch password (optional)
        """
        
        self.config = search_config or SearchConfig()
        logger.info("🚀 Initializing CLEAN Search Engine (LSH-ONLY)")
        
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
        
        # Create index - NO SILENT FALLBACKS!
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
        
        # Initialize LSH components (REQUIRED - NO FALLBACK)
        logger.info("🔧 Initializing LSH components (required)")
        
        # LSH duplicate detector
        self.lsh_detector = create_lsh_detector(
            vector_store=self.vector_store,
            lsh_threshold=self.config.lsh_threshold
        )
        
        # LSH search engine  
        self.lsh_search_engine = create_lsh_similarity_search_engine(
            vector_store=self.vector_store,
            lsh_threshold=self.config.lsh_threshold,
            max_lsh_candidates=self.config.lsh_max_candidates,
            es_refinement_limit=self.config.lsh_refinement_limit
        )
        
        logger.info("✅ CLEAN Search Engine initialized successfully (LSH-ONLY)")

    def add_image(self, 
                  image_path: Union[str, Path], 
                  metadata: Optional[Dict[str, Any]] = None,
                  check_for_duplicates: bool = True,
                  similarity_threshold: float = 0.85) -> Optional[str]:
        """Add image with LSH duplicate detection."""
        
        image_path = Path(image_path)
        if not image_path.is_file():
            logger.error(f"Image file not found: {image_path}")
            return None
        
        start_time = time.time()
        
        try:
            logger.info(f"🔄 Processing image: {image_path.name}")
            
            # Extract features
            features = self.feature_extractor.extract_features(image_path)
            
            # Check for duplicates using LSH
            duplicates = []
            if check_for_duplicates:
                duplicates = self.lsh_detector.get_lsh_candidates(
                    features.tolist(), max_candidates=10
                )
                
                if duplicates:
                    verified_duplicates = self.lsh_detector.verify_candidates_exact(
                        features.tolist(), duplicates
                    )
                    
                    high_similarity = [d for d in verified_duplicates if d['score'] >= similarity_threshold]
                    
                    if high_similarity:
                        logger.info(f"⚠️  Found {len(high_similarity)} potential duplicates")
                        return None  # Don't add duplicate
            
            # Add to vector store (using correct method name)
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
        CLEAN similarity search - ALWAYS uses LSH.
        No conditional logic, maximum performance.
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
            
            # ALWAYS use LSH search
            logger.info(f"🚀 Using LSH search (ALWAYS)")
            
            results = self.lsh_search_engine.search_similar_lsh(
                query_features=query_features,
                k=k * 2,  # Get more candidates for re-ranking
                min_score=min_score * 0.8,  # Lower threshold for re-ranking
                exclude_path=str(query_image_path)
            )
            
            if not results:
                return []
            
            # Re-scoring if enabled
            if enable_reranking is not False:
                results = self._rescore_results(query_features, results)
            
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
            logger.info(f"✅ LSH search completed in {search_time:.3f}s "
                       f"(extraction: {extraction_time:.3f}s, found {len(final_results)} results)")
            
            return final_results
            
        except Exception as e:
            logger.error(f"Error in LSH search: {e}")
            # FAIL FAST - no fallback
            raise RuntimeError(f"LSH search failed: {e}")

    def find_duplicates(self, 
                       threshold: float = 0.95,
                       batch_size: int = 1000,
                       max_results_per_image: int = None) -> List[List[Dict[str, Any]]]:
        """
        Find duplicates - ALWAYS uses LSH.
        No conditional logic, maximum performance.
        """
        
        logger.info(f"🚀 Finding duplicates with LSH (ALWAYS)")
        
        try:
            # ALWAYS use LSH for duplicates
            return self.lsh_detector.find_duplicates_lsh(
                threshold=threshold,
                batch_size=batch_size,
                max_results_per_image=max_results_per_image
            )
            
        except Exception as e:
            logger.error(f"LSH duplicate detection failed: {e}")
            # FAIL FAST - no fallback
            raise RuntimeError(f"LSH duplicate detection failed: {e}")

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
            
            # Compute final similarity score
            try:
                result_features_np = np.array(result_features, dtype=np.float32)
                
                # PURE VISUAL SIMILARITY - NOTHING ELSE
                cosine_sim = np.dot(query_features_np, result_features_np) / (
                    np.linalg.norm(query_features_np) * np.linalg.norm(result_features_np) + 1e-8
                )
                
                # That's it - just pure similarity
                final_score = cosine_sim
                
                result['final_score'] = float(final_score)
                result['component_scores'] = {
                    'similarity': float(cosine_sim)
                }
                scored_results.append(result)
                
            except Exception as e:
                logger.warning(f"Error re-scoring result: {e}")
                scored_results.append(result)
        
        # Sort by final score
        scored_results.sort(key=lambda x: x.get('final_score', x['score']), reverse=True)
        return scored_results
    
    # Removed quality and category scoring - just pure similarity now

    def get_stats(self) -> Dict[str, Any]:
        """Get search engine statistics."""
        
        # Get dataset size
        try:
            index_info = self.vector_store.es.indices.stats(index=self.vector_store.index_name)
            total_docs = index_info['indices'][self.vector_store.index_name]['total']['docs']['count']
        except Exception:
            total_docs = 'unknown'
        
        # Get LSH stats
        lsh_stats = {}
        if self.lsh_search_engine:
            try:
                lsh_stats = self.lsh_search_engine.get_search_stats()
            except Exception as e:
                lsh_stats = {'error': str(e)}
        
        return {
            'engine_type': 'CLEAN_LSH_ONLY',
            'dataset_size': total_docs,
            'feature_extractor': type(self.feature_extractor).__name__,
            'vector_store_index': self.vector_store.index_name,
            'lsh_always_enabled': True,
            'lsh_stats': lsh_stats,
            'performance_level': 'MAXIMUM',
            'fallbacks_available': False,  # Clean approach - no fallbacks
            'config': {
                'lsh_threshold': self.config.lsh_threshold,
                'lsh_max_candidates': self.config.lsh_max_candidates,
                'cache_results': self.config.cache_results
            }
        }

    def rebuild_indexes(self) -> Dict[str, bool]:
        """Rebuild LSH indexes for optimal performance."""
        
        results = {}
        
        logger.info("🔧 Rebuilding LSH indexes...")
        
        # Rebuild LSH search index
        try:
            if self.lsh_search_engine.rebuild_lsh_index():
                results['lsh_search_index'] = True
                logger.info("✅ LSH search index rebuilt successfully")
            else:
                results['lsh_search_index'] = False
                logger.error("❌ Failed to rebuild LSH search index")
        except Exception as e:
            logger.error(f"Error rebuilding LSH search index: {e}")
            results['lsh_search_index'] = False
        
        # Rebuild LSH duplicate detection index
        try:
            self.lsh_detector.lsh_index = None
            indexed_count = self.lsh_detector.build_lsh_index()
            results['lsh_duplicate_index'] = indexed_count > 0
            
            if results['lsh_duplicate_index']:
                logger.info("✅ LSH duplicate index rebuilt successfully")
            else:
                logger.error("❌ Failed to rebuild LSH duplicate index")
                
        except Exception as e:
            logger.error(f"Error rebuilding LSH duplicate index: {e}")
            results['lsh_duplicate_index'] = False
        
        return results

    def find_all_duplicates(self, threshold: float = 0.95, batch_size: int = 1000, max_results: int = None) -> List[Dict[str, Any]]:
        """Find all duplicate groups using LSH duplicate detector."""
        
        try:
            logger.info(f"🔍 Finding duplicates with threshold {threshold}")
            
            # Use LSH duplicate detector (using the correct method name)
            # find_duplicates_lsh returns List[List[Dict]] where each inner list is a duplicate group
            duplicate_groups = self.lsh_detector.find_duplicates_lsh(
                threshold=threshold,
                batch_size=batch_size,
                max_results_per_image=max_results
            )
            
            # Format results for API - convert from list of lists to structured format
            formatted_groups = []
            total_found = 0
            
            for group in duplicate_groups:
                if max_results and total_found >= max_results:
                    break
                
                # Group is already a list of dicts with image info
                if len(group) >= 2:  # Must have at least 2 images to be duplicates
                    formatted_group = {
                        'group_id': f"group_{total_found + 1}",
                        'count': len(group),
                        'representative': group[0] if group else {},  # First image as representative
                        'duplicates': group[1:],  # Rest are duplicates
                        'avg_similarity': sum(item.get('score', threshold) for item in group) / len(group)
                    }
                    formatted_groups.append(formatted_group)
                    total_found += 1
            
            logger.info(f"✅ Found {len(formatted_groups)} duplicate groups")
            return formatted_groups
            
        except Exception as e:
            logger.error(f"Error finding duplicates: {e}")
            return []

    def get_duplicate_stats(self, threshold: float = 0.95) -> Dict[str, Any]:
        """Get duplicate detection statistics."""
        
        try:
            # Get basic statistics
            stats = self.get_stats()
            
            # Add duplicate-specific stats
            duplicate_stats = {
                'engine_type': 'CLEAN_LSH_ONLY',
                'dataset_size': stats.get('dataset_size', 'unknown'),
                'duplicate_threshold': threshold,
                'lsh_enabled': True,
                'detection_method': 'LSH (Locality Sensitive Hashing)',
                'performance_level': 'MAXIMUM',
                'estimated_time': 'Fast (LSH optimized)'
            }
            
            # Try to get actual duplicate count if possible
            try:
                if hasattr(self.lsh_detector, 'get_stats'):
                    lsh_detector_stats = self.lsh_detector.get_stats()
                    duplicate_stats['lsh_detector_stats'] = lsh_detector_stats
            except Exception as e:
                logger.warning(f"Could not get LSH detector stats: {e}")
                
            return duplicate_stats
            
        except Exception as e:
            logger.error(f"Error getting duplicate stats: {e}")
            return {
                'engine_type': 'CLEAN_LSH_ONLY',
                'error': str(e),
                'dataset_size': 'unknown'
            }

    def clear_cache(self):
        """Clear search results cache."""
        if self.lsh_search_engine:
            self.lsh_search_engine.clear_cache()
        logger.info("🧹 Search cache cleared")
