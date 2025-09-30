"""
Enhanced similarity search with ensemble models, advanced metrics, and smart re-ranking.
"""

import logging
import numpy as np
from pathlib import Path
from typing import List, Dict, Any, Optional, Union, Tuple
import time
from dataclasses import dataclass, field

# Removed ensemble_extractor import - legacy system deleted
from model_factory import ConfigurableFeatureExtractor, create_feature_extractor_for_index
from elasticsearch_utils import ElasticsearchVectorStore
from config import settings

# Large-scale duplicate detection and similarity search
try:
    from lsh_duplicate_detector import LSHDuplicateDetector, LSHConfig, create_lsh_detector
    from lsh_similarity_search import LSHSimilaritySearchEngine, LSHSearchConfig, create_lsh_similarity_search_engine
    LSH_AVAILABLE = True
except ImportError:
    LSH_AVAILABLE = False
    logging.warning("LSH components not available. For large-scale processing (>1M images), install datasketch: pip install datasketch")

logger = logging.getLogger(__name__)

@dataclass
class SearchConfig:
    """Configuration for enhanced similarity search with LSH support for 30M+ images."""
    # New model factory (recommended, enabled by default)
    use_configurable_models: bool = True  # Use new model factory (default)
    model_configs: List[str] = field(default_factory=list)  # e.g., ['dinov2-large', 'clip-base']
    
    # Legacy ensemble (for backward compatibility)
    use_ensemble: bool = False  # Legacy ensemble (disabled by default)
    ensemble_models: List[str] = field(default_factory=lambda: ["dinov2", "clip"])
    
    # Common settings
    similarity_metric: str = "weighted"  # cosine, euclidean, weighted
    enable_category_boost: bool = True
    enable_reranking: bool = True
    feature_fusion: str = "weighted_concat"
    min_quality_score: float = 0.1
    
    # LSH Search Settings for 30M+ images
    enable_lsh_search: bool = True        # Enable LSH-based similarity search for large datasets
    lsh_auto_threshold: int = 100000      # Auto-enable LSH for datasets larger than this
    lsh_similarity_threshold: float = 0.75 # LSH threshold for candidate selection (lower = more recall)
    lsh_max_candidates: int = 1000        # Maximum LSH candidates before ES refinement
    lsh_es_refinement_limit: int = 500    # Max candidates sent to ES for exact scoring
    lsh_cache_results: bool = True        # Cache search results for performance
    lsh_fallback_to_es: bool = True       # Fallback to standard ES if LSH fails

class EnhancedSimilaritySearchEngine:
    """
    Enhanced similarity search engine with multiple models, advanced metrics,
    and intelligent re-ranking for superior search quality.
    """
    
    def __init__(self, 
                 search_config: SearchConfig = None,
                 device: str = settings.device,
                 es_host: str = settings.elasticsearch_host,
                 es_port: int = settings.elasticsearch_port,
                 es_username: Optional[str] = settings.elasticsearch_username,
                 es_password: Optional[str] = settings.elasticsearch_password,
                 es_index: str = settings.elasticsearch_index + "_enhanced"):
        """
        Initialize the enhanced similarity search engine.
        """
        self.config = search_config or SearchConfig()
        logger.info("Initializing Enhanced Similarity Search Engine")
        
        # Initialize feature extractor based on configuration
        if self.config.use_configurable_models:
            logger.info("Using configurable model factory")
            # Use specific model configs if provided
            if self.config.model_configs:
                self.feature_extractor = ConfigurableFeatureExtractor(
                    model_configs=self.config.model_configs,
                    device=device,
                    feature_fusion=self.config.feature_fusion
                )
            else:
                # Auto-detect based on index name
                self.feature_extractor = create_feature_extractor_for_index(
                    index_name=es_index,
                    device=device
                )
        else:
            # Legacy ensemble and DINOv2 extractors have been removed
            # Fall back to configurable models with DINOv2 base
            logger.warning("Legacy ensemble/DINOv2 extractors removed, using configurable models fallback")
            self.feature_extractor = ConfigurableFeatureExtractor(
                model_configs=['dinov2-base'],
                device=device,
                feature_fusion=self.config.feature_fusion
            )
        
        # Advanced similarity metrics and category search removed with ensemble_extractor
        # These features are now handled directly in the search methods
        self.similarity_metrics = None  # Legacy component removed
        self.category_search = None  # Legacy component removed
        
        # Initialize Elasticsearch with enhanced index
        es_config = {
            "host": es_host,
            "port": es_port, 
            "username": es_username,
            "password": es_password,
            "index_name": es_index
        }
        self.vector_store = ElasticsearchVectorStore(**es_config)
        
        # Create enhanced index
        feature_dim = self.feature_extractor.get_feature_dimension() if hasattr(self.feature_extractor, 'get_feature_dimension') else 768
        self.vector_store.create_index(feature_dimension=feature_dim)
        
        # Initialize LSH detector for large-scale duplicate detection
        self.lsh_detector = None
        if LSH_AVAILABLE:
            try:
                self.lsh_detector = create_lsh_detector(self.vector_store)
                logger.info("LSH detector initialized for large-scale duplicate detection")
            except Exception as e:
                logger.warning(f"Failed to initialize LSH detector: {e}")
        
        # Initialize LSH similarity search engine for 30M+ image search
        self.lsh_search_engine = None
        if LSH_AVAILABLE and self.config.enable_lsh_search:
            try:
                self.lsh_search_engine = create_lsh_similarity_search_engine(
                    vector_store=self.vector_store,
                    lsh_threshold=self.config.lsh_similarity_threshold,
                    max_lsh_candidates=self.config.lsh_max_candidates,
                    es_refinement_limit=self.config.lsh_es_refinement_limit
                )
                logger.info("LSH similarity search engine initialized for large-scale search")
            except Exception as e:
                logger.warning(f"Failed to initialize LSH similarity search engine: {e}")
        
        logger.info("Enhanced Similarity Search Engine initialized successfully")

    @staticmethod
    def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        """Calculate cosine similarity between two vectors."""
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8)
    
    @staticmethod
    def _euclidean_similarity(a: np.ndarray, b: np.ndarray) -> float:
        """Calculate euclidean similarity between two vectors."""
        return 1.0 / (1.0 + np.linalg.norm(a - b))

    def add_image_enhanced(self, 
                          image_path: Union[str, Path], 
                          metadata: Optional[Dict[str, Any]] = None,
                          check_for_duplicates: bool = True,
                          similarity_threshold: float = 0.85) -> Optional[str]:
        """
        Add image with enhanced feature extraction and duplicate detection.
        """
        image_path = Path(image_path)
        if not image_path.is_file():
            logger.error(f"Image file not found: {image_path}")
            return None
        
        start_time = time.time()
        
        try:
            logger.info(f"🔄 Processing image: {image_path.name}")
            logger.info(f"   Index: {self.vector_store.index_name}")
            logger.info(f"   Check duplicates: {check_for_duplicates}")
            logger.info(f"   Feature extractor: {type(self.feature_extractor).__name__}")
            
            # Extract enhanced features
            logger.info(f"   ⚙️ Extracting features...")
            features = self.feature_extractor.extract_features(image_path)
            extraction_time = time.time() - start_time
            
            logger.info(f"   ✅ Feature extraction successful: {len(features)} dims in {extraction_time:.3f}s")
            
            # Enhanced metadata
            enhanced_metadata = metadata or {}
            enhanced_metadata.update({
                'filename': image_path.name,
                'source_directory': image_path.parent.name,
                'feature_extraction_time': extraction_time,
                'extractor_type': 'ensemble' if self.config.use_ensemble else 'configurable_models',
                'feature_dimension': len(features)
            })
            
            # Add to index first
            logger.info(f"   💾 Adding to index {self.vector_store.index_name}...")
            doc_id = self.vector_store.add_image_features(
                str(image_path), 
                features, 
                enhanced_metadata
            )
            
            # Enhanced duplicate checking with multiple similarity metrics
            if check_for_duplicates:
                logger.info(f"   🔍 Checking for duplicates with threshold {similarity_threshold}...")
                duplicates = self._find_duplicates_enhanced(
                    features, similarity_threshold, str(image_path)
                )
                # Filter out the document we just added
                duplicates = [d for d in duplicates if d.get('image_path') != str(image_path)]
                if duplicates:
                    best_match = duplicates[0]
                    logger.info(f"   ❌ Duplicate found: {best_match.get('image_name', 'Unknown')} (score: {best_match.get('score', 0):.3f})")
                    # Delete the document we just added since it's a duplicate
                    try:
                        self.vector_store.es.delete(index=self.vector_store.index_name, id=doc_id, refresh=True)
                        logger.info(f"   🗑️ Removed duplicate document {doc_id}")
                    except Exception as e:
                        logger.warning(f"   ⚠️ Could not remove duplicate document: {e}")
                    return None
                else:
                    logger.info(f"   ✅ No duplicates found")
            else:
                logger.info(f"   ⏭️ Skipping duplicate check as requested")
                
            total_time = time.time() - start_time
            logger.info(f"   🎉 Successfully added {image_path.name} with ID {doc_id} in {total_time:.3f}s")
            return doc_id
            
        except Exception as e:
            logger.error(f"❌ EXCEPTION in add_image_enhanced for {image_path.name}: {type(e).__name__}: {e}")
            import traceback
            logger.error(f"📍 Full traceback:\n{traceback.format_exc()}")
            return None

    def _find_duplicates_enhanced(self, 
                                 query_features: List[float],
                                 threshold: float,
                                 exclude_path: str) -> List[Dict[str, Any]]:
        """
        Enhanced duplicate detection using multiple similarity metrics.
        """
        # Standard Elasticsearch search (without exclude_path to find duplicates)
        es_results = self.vector_store.search_similar(
            query_features, k=10, min_score=threshold*0.8
        )
        
        if not es_results:
            return []
        
        # Re-score using advanced similarity metrics
        enhanced_results = []
        query_features_np = np.array(query_features)
        
        for result in es_results:
            result_features_np = np.array(result.get('features', []))
            
            if len(result_features_np) == 0:
                continue
            
            # Calculate multiple similarity scores using class methods
            similarities = {
                'cosine': self._cosine_similarity(query_features_np, result_features_np),
                'euclidean': self._euclidean_similarity(query_features_np, result_features_np),
                'pearson': self._cosine_similarity(query_features_np, result_features_np)  # Fallback to cosine
            }
            
            # Weighted combination (simplified to cosine for now)
            if self.config.similarity_metric == "weighted":
                final_score = similarities['cosine']  # Use cosine as weighted fallback
            else:
                final_score = similarities.get(self.config.similarity_metric, similarities['cosine'])
            
            if final_score >= threshold:
                result['enhanced_score'] = final_score
                result['similarity_breakdown'] = similarities
                enhanced_results.append(result)
        
        # Sort by enhanced score
        enhanced_results.sort(key=lambda x: x['enhanced_score'], reverse=True)
        return enhanced_results

    def search_similar_enhanced(self, 
                               query_image_path: Union[str, Path],
                               k: int = 10,
                               min_score: float = 0.7,
                               category_filter: Optional[str] = None,
                               similarity_metric: Optional[str] = None,
                               min_quality_score: Optional[float] = None,
                               enable_category_boost: Optional[bool] = None,
                               enable_reranking: Optional[bool] = None) -> List[Dict[str, Any]]:
        """
        Enhanced similarity search with advanced re-ranking and filtering.
        
        Args:
            query_image_path: Path to the query image
            k: Number of results to return
            min_score: Minimum similarity score
            category_filter: Filter by specific category
            similarity_metric: Override similarity metric (cosine, euclidean, weighted)
            min_quality_score: Override minimum quality score
            enable_category_boost: Override category boost setting
            enable_reranking: Override reranking setting
        """
        query_image_path = Path(query_image_path)
        if not query_image_path.is_file():
            logger.error(f"Query image not found: {query_image_path}")
            return []
        
        # Store original config values for restoration
        original_similarity_metric = self.config.similarity_metric
        original_min_quality_score = self.config.min_quality_score
        original_enable_category_boost = self.config.enable_category_boost
        original_enable_reranking = self.config.enable_reranking
        
        # Temporarily override config with provided parameters
        if similarity_metric is not None:
            self.config.similarity_metric = similarity_metric
        if min_quality_score is not None:
            self.config.min_quality_score = min_quality_score
        if enable_category_boost is not None:
            self.config.enable_category_boost = enable_category_boost
        if enable_reranking is not None:
            self.config.enable_reranking = enable_reranking
        
        start_time = time.time()
        
        try:
            # Extract query features
            query_features = self.feature_extractor.extract_features(query_image_path)
            query_category = self._infer_category(query_image_path)
            
            extraction_time = time.time() - start_time
            
            # Determine search strategy: LSH for large datasets, ES for smaller ones
            base_results = self._search_with_optimal_strategy(
                query_features=query_features,
                k=k,
                min_score=min_score,
                exclude_path=str(query_image_path)
            )
            
            if not base_results:
                return []
            
            # Enhanced re-scoring
            enhanced_results = self._rescore_results_enhanced(
                query_features, base_results, query_category
            )
            
            # Category-aware re-ranking (skip if category_search is None)
            if self.config.enable_category_boost and query_category and self.category_search:
                enhanced_results = self.category_search.rerank_results(
                    enhanced_results, query_category
                )
            
            # Apply category filter if specified
            if category_filter:
                enhanced_results = [
                    r for r in enhanced_results 
                    if r.get('metadata', {}).get('category') == category_filter
                ]
            
            # Final filtering and selection
            final_results = [
                r for r in enhanced_results[:k] 
                if (r.get('enhanced_score', r['score']) >= min_score and 
                    r.get('enhanced_score', r['score']) >= self.config.min_quality_score)
            ]
            
            search_time = time.time() - start_time
            logger.info(f"Enhanced search completed in {search_time:.3f}s "
                       f"(extraction: {extraction_time:.3f}s, found {len(final_results)} results)")
            
            return final_results
            
        except Exception as e:
            logger.error(f"Error in enhanced search: {e}")
            return []
            
        finally:
            # Restore original config values
            self.config.similarity_metric = original_similarity_metric
            self.config.min_quality_score = original_min_quality_score
            self.config.enable_category_boost = original_enable_category_boost
            self.config.enable_reranking = original_enable_reranking

    def _search_with_optimal_strategy(self,
                                     query_features: List[float],
                                     k: int,
                                     min_score: float,
                                     exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Choose optimal search strategy: LSH for large datasets, ES for smaller ones.
        
        Args:
            query_features: Query feature vector
            k: Number of results to return
            min_score: Minimum similarity score
            exclude_path: Path to exclude from results
            
        Returns:
            List of search results
        """
        # Determine dataset size to choose search strategy
        try:
            index_info = self.vector_store.es.indices.stats(index=self.vector_store.index_name)
            total_docs = index_info['indices'][self.vector_store.index_name]['total']['docs']['count']
        except Exception as e:
            logger.warning(f"Could not determine dataset size: {e}, defaulting to ES search")
            total_docs = 0

        # Strategy 1: Use LSH search for large datasets (30M+ images)
        if (total_docs >= self.config.lsh_auto_threshold and 
            self.lsh_search_engine is not None and 
            self.config.enable_lsh_search):
            
            logger.info(f"🚀 Using LSH search for large dataset ({total_docs:,} images)")
            
            try:
                # Use LSH search with more candidates for re-ranking
                lsh_results = self.lsh_search_engine.search_similar_lsh(
                    query_features=query_features,
                    k=k*3,  # Get more candidates for re-ranking
                    min_score=min_score*0.7,  # Lower threshold for re-ranking
                    exclude_path=exclude_path
                )
                
                logger.info(f"LSH search found {len(lsh_results)} candidates")
                return lsh_results
                
            except Exception as e:
                logger.error(f"LSH search failed: {e}")
                if self.config.lsh_fallback_to_es:
                    logger.info("Falling back to standard Elasticsearch search")
                    # Fall through to ES search
                else:
                    raise e

        # Strategy 2: Use standard Elasticsearch search for smaller datasets
        logger.info(f"📊 Using standard ES search for dataset ({total_docs:,} images)")
        
        try:
            base_results = self.vector_store.search_similar(
                query_features=np.array(query_features), 
                k=k*2,  # Get more candidates for re-ranking
                min_score=min_score*0.8,  # Lower threshold for re-ranking
                exclude_path=exclude_path
            )
            
            logger.info(f"ES search found {len(base_results)} candidates")
            return base_results
            
        except Exception as e:
            logger.error(f"Standard ES search failed: {e}")
            return []

    def _rescore_results_enhanced(self, 
                                 query_features: List[float],
                                 results: List[Dict[str, Any]],
                                 query_category: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Re-score search results using advanced similarity metrics.
        """
        query_features_np = np.array(query_features)
        enhanced_results = []
        
        for result in results:
            # Get or fetch result features
            result_features = result.get('features')
            if not result_features:
                # Fetch from document if not included
                doc = self.vector_store.get_document_by_path(result['image_path'])
                if doc:
                    result_features = doc.get('features', [])
            
            if not result_features:
                continue
                
            result_features_np = np.array(result_features)
            
            # Calculate enhanced similarity using class methods
            if self.config.similarity_metric == "weighted":
                enhanced_score = self._cosine_similarity(query_features_np, result_features_np)  # Use cosine as weighted fallback
            elif self.config.similarity_metric == "euclidean":
                enhanced_score = self._euclidean_similarity(query_features_np, result_features_np)
            else:  # cosine (default)
                enhanced_score = self._cosine_similarity(query_features_np, result_features_np)
            
            # Quality filtering
            if enhanced_score < self.config.min_quality_score:
                continue
            
            result['enhanced_score'] = enhanced_score
            result['original_score'] = result['score']
            enhanced_results.append(result)
        
        # Sort by enhanced score
        enhanced_results.sort(key=lambda x: x['enhanced_score'], reverse=True)
        return enhanced_results

    def _infer_category(self, image_path: Path) -> Optional[str]:
        """
        Infer image category from path structure.
        """
        if 'real' in str(image_path).lower():
            return 'real'
        elif 'fake' in str(image_path).lower():
            return 'fakes'
        elif 'working' in str(image_path).lower():
            return 'working'
        return None

    def benchmark_similarity_metrics(self, 
                                   sample_images: List[str],
                                   ground_truth_pairs: List[Tuple[int, int]] = None) -> Dict[str, float]:
        """
        Benchmark different similarity metrics on a sample of images.
        """
        logger.info("Benchmarking similarity metrics...")
        
        metrics = ['cosine', 'euclidean', 'weighted']
        results = {}
        
        for metric in metrics:
            original_metric = self.config.similarity_metric
            self.config.similarity_metric = metric
            
            # Test search quality (simplified benchmark)
            total_score = 0
            test_count = 0
            
            for img_path in sample_images[:5]:  # Test first 5 images
                try:
                    search_results = self.search_similar_enhanced(
                        img_path, k=5, min_score=0.5
                    )
                    if search_results:
                        avg_score = np.mean([r['enhanced_score'] for r in search_results])
                        total_score += avg_score
                        test_count += 1
                except Exception as e:
                    logger.warning(f"Benchmark error for {metric}: {e}")
            
            avg_quality = total_score / test_count if test_count > 0 else 0
            results[metric] = avg_quality
            
            # Restore original metric
            self.config.similarity_metric = original_metric
        
        logger.info(f"Benchmark results: {results}")
        return results

    def search_similar_to_features(self, 
                                   query_features: np.ndarray,
                                   k: int = 10,
                                   min_score: float = 0.7,
                                   exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        Enhanced search for similar images using feature vectors.
        """
        # Convert numpy array to list for Elasticsearch
        query_features_list = query_features.tolist() if hasattr(query_features, 'tolist') else list(query_features)
        
        # Get initial results from Elasticsearch
        es_results = self.vector_store.search_similar(
            query_features_list, k=k*2, min_score=min_score*0.8  # Get more results for reranking
        )
        
        if not es_results:
            return []
        
        # Enhanced re-ranking using multiple similarity metrics
        enhanced_results = []
        query_features_np = np.array(query_features_list)
        
        for result in es_results:
            # Skip excluded path if specified
            if exclude_path and result.get('image_path') == exclude_path:
                continue
                
            result_features_np = np.array(result.get('features', []))
            
            if len(result_features_np) == 0:
                continue
            
            # Calculate multiple similarity scores using class methods
            similarities = {
                'cosine': self._cosine_similarity(query_features_np, result_features_np),
                'euclidean': self._euclidean_similarity(query_features_np, result_features_np),
                'pearson': self._cosine_similarity(query_features_np, result_features_np)  # Fallback to cosine
            }
            
            # Use weighted combination based on config
            if self.config.similarity_metric == "weighted":
                final_score = similarities['cosine']  # Use cosine as weighted fallback
            else:
                final_score = similarities.get(self.config.similarity_metric, similarities['cosine'])
            
            if final_score >= min_score:
                result['enhanced_score'] = final_score
                result['similarity_breakdown'] = similarities
                enhanced_results.append(result)
        
        # Sort by enhanced score and limit to k results
        enhanced_results.sort(key=lambda x: x['enhanced_score'], reverse=True)
        return enhanced_results[:k]

    def find_duplicates(self, 
                       threshold: float = 0.95,
                       batch_size: int = 100,
                       max_results_per_image: int = None,
                       use_lsh: Optional[bool] = None) -> List[List[Dict[str, Any]]]:
        """
        Find potential duplicate images with automatic algorithm selection.
        
        SMART SCALING:
        - Small datasets (<100K images): Uses optimized O(N²) approach
        - Large datasets (>=100K images): Uses LSH O(N log N) approach
        
        Args:
            threshold: Similarity threshold for considering images as duplicates
            batch_size: Number of images to process at once
            max_results_per_image: Maximum similar images to find per image (None = unlimited)
            use_lsh: Force LSH usage (True) or disable it (False). None = auto-detect based on size
            
        Returns:
            List of duplicate groups
        """
        logger.info(f"Finding duplicates with enhanced features, threshold {threshold}")
        
        # Get dataset size to determine approach with error handling
        try:
            index_stats = self.vector_store.get_index_info()
            total_docs = index_stats.get('document_count', 0)
        except KeyError as ke:
            logger.error(f"KeyError in get_index_info: {ke}")
            logger.error(f"Index stats response: {index_stats if 'index_stats' in locals() else 'unavailable'}")
            # Fallback to getting document count directly
            try:
                total_docs = self.vector_store.get_document_count()
                logger.info(f"Using fallback document count: {total_docs}")
            except:
                total_docs = 0
                logger.warning("Could not determine document count, defaulting to 0")
        except Exception as e:
            logger.error(f"Error getting index info: {type(e).__name__}: {e}")
            total_docs = 0
        
        # SMART ALGORITHM SELECTION
        should_use_lsh = use_lsh
        if use_lsh is None:
            # Auto-detect: Use LSH for datasets >= 100K images
            should_use_lsh = (total_docs >= 100_000)
        
        # LSH APPROACH: For large datasets (30M+ images)
        if should_use_lsh and self.lsh_detector and LSH_AVAILABLE:
            logger.info(f"🚀 Using LSH approach for large dataset ({total_docs:,} images)")
            logger.info("⚡ This will be MUCH faster than O(N²) approach!")
            
            try:
                logger.info("Starting LSH duplicate detection...")
                result = self.lsh_detector.find_duplicates_lsh(
                    threshold=threshold,
                    batch_size=batch_size,
                    max_results_per_image=max_results_per_image
                )
                logger.info(f"LSH duplicate detection completed successfully with {len(result)} groups")
                return result
            except Exception as e:
                logger.error(f"LSH approach failed with error: {type(e).__name__}: {e}")
                import traceback
                logger.error(f"Full LSH error traceback:\n{traceback.format_exc()}")
                logger.info("Falling back to optimized O(N²) approach...")
        
        # STANDARD OPTIMIZED APPROACH: For smaller datasets
        elif should_use_lsh:
            logger.warning(f"LSH requested but not available (dataset: {total_docs:,} images)")
            logger.warning("Install datasketch for large-scale processing: pip install datasketch")
        
        logger.info(f"🐌 Using optimized O(N²) approach ({total_docs:,} images)")
        if total_docs > 1_000_000:
            logger.warning("⚠️  This may take a very long time for large datasets!")
            logger.warning("⚠️  Consider using LSH approach: install datasketch")
        
        # Original optimized approach for smaller datasets
        return self._find_duplicates_standard(threshold, batch_size, max_results_per_image)

    def get_search_engine_stats(self) -> Dict[str, Any]:
        """
        Get comprehensive statistics about the search engine capabilities.
        
        Returns:
            Dictionary with search engine statistics
        """
        stats = {
            'enhanced_search_engine': {
                'feature_extractor': type(self.feature_extractor).__name__,
                'vector_store_index': self.vector_store.index_name,
                'lsh_detector_available': self.lsh_detector is not None,
                'lsh_search_engine_available': self.lsh_search_engine is not None,
                'config': {
                    'similarity_metric': self.config.similarity_metric,
                    'enable_reranking': self.config.enable_reranking,
                    'enable_category_boost': self.config.enable_category_boost,
                    'enable_lsh_search': self.config.enable_lsh_search,
                    'lsh_auto_threshold': self.config.lsh_auto_threshold
                }
            }
        }
        
        # Get dataset size
        try:
            index_info = self.vector_store.es.indices.stats(index=self.vector_store.index_name)
            total_docs = index_info['indices'][self.vector_store.index_name]['total']['docs']['count']
            stats['dataset_size'] = total_docs
            stats['recommended_search_method'] = 'LSH' if total_docs >= self.config.lsh_auto_threshold else 'Elasticsearch'
        except Exception as e:
            stats['dataset_size'] = 'unknown'
            stats['dataset_size_error'] = str(e)
        
        # Get LSH search engine stats if available
        if self.lsh_search_engine:
            try:
                lsh_stats = self.lsh_search_engine.get_search_stats()
                stats['lsh_search_engine'] = lsh_stats
            except Exception as e:
                stats['lsh_search_engine'] = {'error': str(e)}
        
        return stats

    def rebuild_search_indexes(self) -> Dict[str, bool]:
        """
        Rebuild search indexes for optimal performance.
        
        Returns:
            Dictionary indicating success of each rebuild operation
        """
        results = {}
        
        # Rebuild LSH search index if available
        if self.lsh_search_engine:
            logger.info("Rebuilding LSH search index...")
            try:
                results['lsh_search_index'] = self.lsh_search_engine.rebuild_lsh_index()
            except Exception as e:
                logger.error(f"Failed to rebuild LSH search index: {e}")
                results['lsh_search_index'] = False
        else:
            results['lsh_search_index'] = 'not_available'
        
        # Rebuild LSH duplicate detection index if available
        if self.lsh_detector:
            logger.info("Rebuilding LSH duplicate detection index...")
            try:
                # Clear existing index and rebuild
                self.lsh_detector.lsh_index = None
                indexed_count = self.lsh_detector.build_lsh_index()
                results['lsh_duplicate_index'] = indexed_count > 0
            except Exception as e:
                logger.error(f"Failed to rebuild LSH duplicate index: {e}")
                results['lsh_duplicate_index'] = False
        else:
            results['lsh_duplicate_index'] = 'not_available'
        
        return results

    def optimize_for_dataset_size(self, force_rebuild: bool = False) -> Dict[str, Any]:
        """
        Optimize search engine configuration based on current dataset size.
        
        Args:
            force_rebuild: Force rebuild indexes even if not needed
            
        Returns:
            Dictionary with optimization results
        """
        try:
            index_info = self.vector_store.es.indices.stats(index=self.vector_store.index_name)
            total_docs = index_info['indices'][self.vector_store.index_name]['total']['docs']['count']
        except Exception as e:
            return {'error': f"Could not determine dataset size: {e}"}
        
        optimization_results = {
            'dataset_size': total_docs,
            'optimizations_applied': [],
            'recommendations': []
        }
        
        # Large dataset optimizations (100K+)
        if total_docs >= self.config.lsh_auto_threshold:
            optimization_results['recommendations'].append('Use LSH search for optimal performance')
            
            # Enable LSH search if not already enabled
            if not self.config.enable_lsh_search:
                self.config.enable_lsh_search = True
                optimization_results['optimizations_applied'].append('Enabled LSH search')
            
            # Ensure LSH search engine is available
            if self.lsh_search_engine is None and LSH_AVAILABLE:
                try:
                    self.lsh_search_engine = create_lsh_similarity_search_engine(
                        vector_store=self.vector_store,
                        lsh_threshold=self.config.lsh_similarity_threshold,
                        max_lsh_candidates=self.config.lsh_max_candidates,
                        es_refinement_limit=self.config.lsh_es_refinement_limit
                    )
                    optimization_results['optimizations_applied'].append('Initialized LSH search engine')
                except Exception as e:
                    optimization_results['warnings'] = [f"Could not initialize LSH search engine: {e}"]
            
            # Build LSH index if needed or forced
            if self.lsh_search_engine and (force_rebuild or not self.lsh_search_engine.lsh_detector.lsh_index):
                try:
                    if self.lsh_search_engine.ensure_lsh_index_built():
                        optimization_results['optimizations_applied'].append('Built LSH search index')
                    else:
                        optimization_results['warnings'] = optimization_results.get('warnings', []) + ['Failed to build LSH index']
                except Exception as e:
                    optimization_results['warnings'] = optimization_results.get('warnings', []) + [f"LSH index build error: {e}"]
        
        # Small dataset optimizations
        else:
            optimization_results['recommendations'].append('Standard Elasticsearch search is optimal for this dataset size')
            
            # For very large datasets, suggest LSH anyway
            if total_docs > 1_000_000:
                optimization_results['recommendations'].append('Consider enabling LSH search for better performance with 1M+ images')
        
        return optimization_results

    def _find_duplicates_standard(self, 
                                 threshold: float,
                                 batch_size: int,
                                 max_results_per_image: int) -> List[List[Dict[str, Any]]]:
        """
        Standard optimized duplicate detection (O(N²) but optimized).
        Good for datasets < 100K images.
        """
        # Get all documents from the enhanced index
        all_docs = self._get_all_documents(batch_size)
        duplicates = []
        processed = set()
        
        # OPTIMIZATION 1: Cap search results to reasonable limit (was unlimited/1000)
        max_k = min(max_results_per_image or 50, 50)  # Much smaller search scope
        logger.info(f"Processing {len(all_docs)} documents with max {max_k} results per image")
        
        # OPTIMIZATION 2: Track progress and add early termination
        total_docs = len(all_docs)
        processed_count = 0
        
        for doc in all_docs:
            if doc['id'] in processed:
                continue
            
            processed_count += 1
            if processed_count % 100 == 0:  # Log progress every 100 documents
                logger.info(f"Progress: {processed_count}/{total_docs} documents processed, {len(duplicates)} duplicate groups found")
            
            # Check if doc has required fields
            if 'image_path' not in doc or 'features' not in doc:
                logger.warning(f"Document {doc.get('id', 'unknown')} missing required fields, skipping")
                continue
            
            # OPTIMIZATION 3: Use faster similarity search with smaller scope
            similar = self._find_similar_fast(
                np.array(doc['features']),
                k=max_k,
                min_score=threshold,
                exclude_path=doc['image_path']
            )
            
            if similar:
                # Create duplicate group
                group = [doc] + similar
                duplicates.append(group)
                
                # Mark all as processed
                processed.add(doc['id'])
                for sim in similar:
                    processed.add(sim.get('id', sim.get('_id', 'unknown')))
        
        logger.info(f"Found {len(duplicates)} potential duplicate groups using standard approach")
        return duplicates

    def _find_similar_fast(self, 
                          query_features: np.ndarray,
                          k: int = 50,
                          min_score: float = 0.95,
                          exclude_path: str = None) -> List[Dict[str, Any]]:
        """
        OPTIMIZED: Faster similarity search for duplicate detection.
        Skips expensive re-ranking and uses only cosine similarity.
        """
        # Convert numpy array to list for Elasticsearch
        query_features_list = query_features.tolist() if hasattr(query_features, 'tolist') else list(query_features)
        
        # OPTIMIZATION: Use higher min_score for initial ES search to reduce candidates
        es_results = self.vector_store.search_similar(
            query_features_list, 
            k=k, 
            min_score=min_score * 0.95  # Higher threshold, less re-ranking needed
        )
        
        if not es_results:
            return []
        
        # OPTIMIZATION: Skip expensive multi-metric re-ranking for duplicates
        # Just use cosine similarity which is already computed by Elasticsearch
        filtered_results = []
        
        for result in es_results:
            # Skip excluded path if specified
            if exclude_path and result.get('image_path') == exclude_path:
                continue
            
            # Use existing Elasticsearch score (which is cosine similarity)
            if result.get('score', 0) >= min_score:
                # Keep original score, skip expensive recalculation
                result['enhanced_score'] = result['score']
                filtered_results.append(result)
        
        # Sort by score (already sorted by ES, but ensure consistency)
        filtered_results.sort(key=lambda x: x.get('enhanced_score', x.get('score', 0)), reverse=True)
        return filtered_results[:k]
    
    def _get_all_documents(self, batch_size: int = 100) -> List[Dict[str, Any]]:
        """
        Get all documents from the enhanced index.
        
        Args:
            batch_size: Number of documents to fetch at once
            
        Returns:
            List of all documents with enhanced metadata
        """
        docs = []
        
        response = self.vector_store.es.search(
            index=self.vector_store.index_name,
            body={
                "query": {"match_all": {}},
                "_source": ["image_path", "features", "metadata"]
            },
            size=batch_size,
            scroll='2m'
        )
        
        scroll_id = response['_scroll_id']
        
        # Process initial batch
        for hit in response['hits']['hits']:
            source = hit['_source']
            # Skip documents that don't have required fields
            if 'image_path' not in source or 'features' not in source:
                logger.warning(f"Document {hit['_id']} missing required fields, skipping")
                continue
                
            docs.append({
                'id': hit['_id'],
                'image_path': source['image_path'],
                'features': source['features'],
                'metadata': source.get('metadata', {}),
                'enhanced': True  # Mark as enhanced feature
            })
        
        # Continue scrolling for large datasets
        while len(response['hits']['hits']) > 0:
            response = self.vector_store.es.scroll(
                scroll_id=scroll_id,
                scroll='2m'
            )
            
            for hit in response['hits']['hits']:
                source = hit['_source']
                # Skip documents that don't have required fields
                if 'image_path' not in source or 'features' not in source:
                    logger.warning(f"Document {hit['_id']} missing required fields, skipping")
                    continue
                    
                docs.append({
                    'id': hit['_id'],
                    'image_path': source['image_path'],
                    'features': source['features'],
                    'metadata': source.get('metadata', {}),
                    'enhanced': True
                })
        
        # Clear scroll
        self.vector_store.es.clear_scroll(scroll_id=scroll_id)
        
        logger.info(f"Retrieved {len(docs)} documents from enhanced index")
        return docs

    def get_enhanced_stats(self) -> Dict[str, Any]:
        """
        Get enhanced statistics about the search engine.
        """
        base_stats = self.vector_store.get_index_info()
        
        model_info = {}
        if hasattr(self.feature_extractor, 'get_model_info'):
            model_info = self.feature_extractor.get_model_info()
        
        return {
            **base_stats,
            'enhanced_features': {
                'ensemble_enabled': self.config.use_ensemble,
                'similarity_metric': self.config.similarity_metric,
                'category_boost': self.config.enable_category_boost,
                'reranking_enabled': self.config.enable_reranking,
                'model_info': model_info
            }
        }


# Example usage
if __name__ == "__main__":
    # Test enhanced similarity search with new model factory
    config = SearchConfig(
        use_configurable_models=True,  # Use new model factory (default)
        similarity_metric='weighted',
        enable_category_boost=True,
        enable_reranking=True
    )
    
    engine = EnhancedSimilaritySearchEngine(
        search_config=config,
        device='cpu'
    )
    
    print("Enhanced similarity search engine initialized")
    print("Stats:", engine.get_enhanced_stats())
