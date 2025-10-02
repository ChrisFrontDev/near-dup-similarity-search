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
from sklearn.cluster import DBSCAN
from sklearn.metrics.pairwise import cosine_similarity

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
    
    Provides two main similarity operations:
    
    1. **Similarity Search (1-to-N)**: search_similar()
       - Compare ONE query image against N database images
       - Use case: "Find images similar to THIS one"
       - Fast: Single vector search query
       
    2. **Duplicate Detection (N-to-N)**: find_duplicates()
       - Compare ALL N images against ALL N images
       - Use case: "Find all duplicate groups in database"
       - Slower: Requires comparing entire dataset
       - Optimized: Uses clustering for large datasets (>= 5,000 images)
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
        """
        Add image with optional duplicate detection.
        
        Args:
            image_path: Path to the image file
            metadata: Optional metadata to store with the image
            check_for_duplicates: Whether to check for duplicates before adding
            similarity_threshold: Threshold for duplicate detection
            
        Returns:
            Document ID if image was added, None if duplicate was found
            
        Raises:
            FileNotFoundError: If image file doesn't exist
            FeatureExtractionError: If feature extraction fails
            VectorStorageError: If storing to database fails
        """
        from .exceptions import FeatureExtractionError, VectorStorageError
        
        image_path = Path(image_path)
        if not image_path.is_file():
            error_msg = f"Image file not found: {image_path}"
            logger.error(
                "Image file not found",
                extra={
                    "image_path": str(image_path),
                    "operation": "add_image"
                }
            )
            raise FileNotFoundError(error_msg)
        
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
            try:
                features = self.feature_extractor.extract_features(image_path)
            except Exception as e:
                raise FeatureExtractionError(
                    f"Failed to extract features from image: {image_path.name}",
                    details={"image_path": str(image_path), "error": str(e)}
                )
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
            try:
                image_id = self.vector_store.add_image_features(
                    image_path=str(image_path),
                    features=np.array(features) if not isinstance(features, np.ndarray) else features,
                    metadata=metadata or {},
                    refresh=True  # Refresh immediately for single image uploads
                )
            except Exception as e:
                raise VectorStorageError(
                    f"Failed to store image features in database: {image_path.name}",
                    details={"image_path": str(image_path), "error": str(e)}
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
            
        except (FeatureExtractionError, VectorStorageError):
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            # Wrap unexpected exceptions
            logger.error(
                "Unexpected error processing image",
                extra={
                    "image_path": str(image_path),
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "processing_time_ms": (time.time() - start_time) * 1000
                }
            )
            raise RuntimeError(
                f"Unexpected error processing image: {image_path.name}"
            ) from e

    def search_similar(self, 
                      query_image_path: Union[str, Path],
                      k: int = 10,
                      min_score: float = 0.7,
                      category_filter: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Search for similar images using ES HNSW (1-to-N comparison).
        
        Compares ONE query image against ALL N images in the database.
        Fast, accurate vector similarity search using HNSW indexing.
        
        Args:
            query_image_path: Path to the query image
            k: Number of similar images to return
            min_score: Minimum similarity score (0.0-1.0)
            category_filter: Optional category filter
            
        Returns:
            List of top K similar images with scores (can be empty if no matches)
            
        Raises:
            FileNotFoundError: If query image doesn't exist
            FeatureExtractionError: If feature extraction fails
            VectorSearchError: If Elasticsearch search fails
            
        Performance:
            - Single ES query
            - ~100-500ms for millions of images
            - O(log N) with HNSW
        """
        from .exceptions import FeatureExtractionError, VectorSearchError
        
        query_image_path = Path(query_image_path)
        if not query_image_path.is_file():
            error_msg = f"Query image not found: {query_image_path}"
            logger.error(
                "Query image not found",
                extra={
                    "query_image": str(query_image_path),
                    "operation": "search_similar"
                }
            )
            raise FileNotFoundError(error_msg)
        
        start_time = time.time()
        
        try:
            # Extract query features
            feature_start = time.time()
            try:
                query_features = self.feature_extractor.extract_features(query_image_path)
            except Exception as e:
                raise FeatureExtractionError(
                    f"Failed to extract features from query image: {query_image_path.name}",
                    details={"query_image": str(query_image_path), "error": str(e)}
                )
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
            try:
                results = self.vector_store.search_similar(
                    query_features=query_features,
                    k=k,
                    min_score=min_score,
                    exclude_path=str(query_image_path)
                )
            except Exception as e:
                raise VectorSearchError(
                    f"Elasticsearch search failed for query: {query_image_path.name}",
                    details={"query_image": str(query_image_path), "k": k, "min_score": min_score, "error": str(e)}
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
            
        except (FeatureExtractionError, VectorSearchError):
            # Re-raise our custom exceptions
            raise
        except Exception as e:
            # Wrap unexpected exceptions
            logger.error(
                "Unexpected error during similarity search",
                extra={
                    "query_image": str(query_image_path),
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "k": k,
                    "min_score": min_score
                }
            )
            raise RuntimeError(
                f"Unexpected error during similarity search: {query_image_path.name}"
            ) from e

    def find_duplicates(self, 
                       threshold: float = 0.95,
                       batch_size: int = 1000,
                       max_results_per_image: int = None,
                       use_clustering: Optional[bool] = None,
                       time_filter: Optional[Dict[str, Any]] = None,
                       metadata_filters: Optional[Dict[str, Any]] = None) -> List[List[Dict[str, Any]]]:
        """
        Find duplicate images across entire dataset (N-to-N comparison).
        
        Compares ALL N images against ALL N images to find duplicate groups.
        This is fundamentally different from search_similar() which compares
        1 query image against N database images.
        
        Automatically selects optimal method based on dataset size:
        - Small datasets (< 5,000): Uses iterative ES queries (N × kNN searches)
        - Large datasets (>= 5,000): Uses clustering (DBSCAN) - MUCH faster!
        
        Args:
            threshold: Similarity threshold (0.95 = 95% similar)
            batch_size: Batch size for scroll API
            max_results_per_image: Max results per image (only for ES query method)
            use_clustering: Force method (None=auto-detect, True=clustering, False=ES queries)
            time_filter: Time-based filter (optional)
                Examples:
                - {"hours": 24} - Last 24 hours
                - {"days": 7} - Last 7 days
                - {"start": "2024-01-01", "end": "2024-12-31"} - Date range
            metadata_filters: Metadata-based filters (optional)
                Examples:
                - {"category": "product"} - Single filter
                - {"category": "product", "brand": "nike"} - Multiple filters
                - {"tags": ["summer", "sale"]} - Array contains
            
        Returns:
            List of duplicate groups, each group is a list of similar images
            
        Performance (N-to-N is inherently slower than 1-to-N):
            - 10,000 images: ~10 seconds (clustering) vs ~5 minutes (ES queries)
            - 100,000 images: ~2-3 minutes (clustering) vs ~8 hours (ES queries)
            - Complexity: O(N log N) with clustering vs O(N²) with ES queries
            
        Examples:
            # Find duplicates in last 24 hours
            find_duplicates(threshold=0.95, time_filter={"hours": 24})
            
            # Find duplicates in specific category
            find_duplicates(threshold=0.95, metadata_filters={"category": "fashion"})
            
            # Combine filters
            find_duplicates(
                threshold=0.95,
                time_filter={"days": 7},
                metadata_filters={"category": "product", "status": "active"}
            )
            
        Note:
            This is N-to-N comparison (all vs all), not 1-to-N like search_similar().
            Use time/metadata filters to reduce N and improve performance.
        """
        
        start_time = time.time()
        logger.info(
            "Starting duplicate detection",
            extra={
                "threshold": threshold,
                "batch_size": batch_size,
                "use_clustering": use_clustering,
                "time_filter": time_filter,
                "metadata_filters": metadata_filters
            }
        )
        
        try:
            # Fetch all documents once using scroll API (with filters)
            fetch_start = time.time()
            all_docs = self._get_all_documents(
                batch_size=batch_size,
                time_filter=time_filter,
                metadata_filters=metadata_filters
            )
            total_docs = len(all_docs)
            fetch_time = time.time() - fetch_start
            
            logger.info(
                "Documents fetched for duplicate detection",
                extra={
                    "total_documents": total_docs,
                    "fetch_time_seconds": fetch_time
                }
            )
            
            # Auto-detect best method based on dataset size
            if use_clustering is None:
                use_clustering = total_docs >= 5000
            
            method = "clustering" if use_clustering else "es_queries"
            logger.info(
                f"Using {method} method for duplicate detection",
                extra={
                    "method": method,
                    "total_documents": total_docs,
                    "auto_detected": use_clustering is None
                }
            )
            
            # Use appropriate method
            if use_clustering:
                duplicate_groups = self._find_duplicates_clustering(all_docs, threshold)
            else:
                duplicate_groups = self._find_duplicates_es_queries(
                    all_docs, threshold, max_results_per_image
                )
            
            total_time = time.time() - start_time
            images_in_groups = sum(len(group) for group in duplicate_groups)
            
            logger.info(
                "Duplicate detection completed",
                extra={
                    "method": method,
                    "total_documents": total_docs,
                    "duplicate_groups": len(duplicate_groups),
                    "images_in_duplicates": images_in_groups,
                    "total_time_seconds": round(total_time, 2),
                    "threshold": threshold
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
            raise RuntimeError(f"Duplicate detection failed: {e}")
    
    def _find_duplicates_clustering(self, 
                                   all_docs: List[Dict[str, Any]], 
                                   threshold: float) -> List[List[Dict[str, Any]]]:
        """
        Find duplicates using DBSCAN clustering - O(n log n) performance.
        
        N-to-N Comparison Strategy:
        Instead of N ES queries (comparing each image to database separately),
        we cluster all N images at once based on feature similarity.
        
        This is much faster than querying ES for each document because:
        1. We already have all features in memory (from scroll)
        2. We compute similarities in bulk using NumPy
        3. We cluster similar images together without additional ES queries
        4. DBSCAN naturally groups similar items → duplicate groups!
        """
        
        logger.info("Using clustering method for duplicate detection")
        
        # Filter docs with features
        docs_with_features = [doc for doc in all_docs if doc.get('features')]
        
        if len(docs_with_features) < 2:
            return []
        
        # Convert to numpy array for fast computation
        features_matrix = np.array([doc['features'] for doc in docs_with_features])
        
        logger.info(f"Clustering {len(docs_with_features)} images with DBSCAN")
        
        # DBSCAN clustering
        # eps = 1 - threshold (cosine distance)
        # min_samples = 2 (need at least 2 images to be a duplicate group)
        clustering = DBSCAN(
            eps=1 - threshold,
            min_samples=2,
            metric='cosine',
            n_jobs=-1  # Use all CPU cores
        )
        
        cluster_start = time.time()
        labels = clustering.fit_predict(features_matrix)
        cluster_time = time.time() - cluster_start
        
        logger.info(
            f"Clustering completed in {cluster_time:.2f}s",
            extra={
                "cluster_time_seconds": cluster_time,
                "unique_clusters": len(set(labels)) - (1 if -1 in labels else 0)
            }
        )
        
        # Group documents by cluster label
        clusters = {}
        for idx, label in enumerate(labels):
            if label == -1:  # Noise points (no duplicates)
                continue
            
            if label not in clusters:
                clusters[label] = []
            
            doc = docs_with_features[idx].copy()
            # Add similarity score (compute within cluster)
            doc['score'] = 1.0  # Will be updated below
            clusters[label].append(doc)
        
        # Convert to list of groups and compute accurate similarity scores
        duplicate_groups = []
        for label, group in clusters.items():
            if len(group) >= 2:
                # Compute pairwise similarities within group for accurate scores
                group_features = np.array([doc['features'] for doc in group])
                similarities = cosine_similarity(group_features)
                
                # Update scores with average similarity to other images in group
                for i, doc in enumerate(group):
                    # Average similarity to all others in group
                    doc['score'] = float(np.mean([similarities[i, j] 
                                                  for j in range(len(group)) if i != j]))
                
                # Sort by score (highest first)
                group.sort(key=lambda x: x['score'], reverse=True)
                duplicate_groups.append(group)
        
        # Sort groups by size (largest first)
        duplicate_groups.sort(key=len, reverse=True)
        
        return duplicate_groups
    
    def _find_duplicates_es_queries(self,
                                   all_docs: List[Dict[str, Any]],
                                   threshold: float,
                                   max_results_per_image: Optional[int]) -> List[List[Dict[str, Any]]]:
        """
        Find duplicates using iterative ES queries - O(n²) performance.
        
        N-to-N Comparison Strategy:
        For each of the N images, perform a separate kNN search to find similar images.
        This results in N ES queries total (1-to-N search repeated N times).
        
        This is slower but works well for small datasets (< 5,000 images).
        For each document, we query ES to find similar images.
        """
        
        logger.info("Using ES queries method for duplicate detection")
        
        duplicate_groups = []
        processed_ids = set()
        total_docs = len(all_docs)
        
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
        
        return duplicate_groups

    def _get_all_documents(self, 
                          batch_size: int = 100,
                          time_filter: Optional[Dict[str, Any]] = None,
                          metadata_filters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """
        Get all documents from ES using scroll API with optional filters.
        
        Args:
            batch_size: Number of documents per scroll batch
            time_filter: Time-based filter (hours, days, or date range)
            metadata_filters: Metadata field filters
        """
        
        all_docs = []
        scroll_id = None
        
        # Build Elasticsearch query with filters
        query = self._build_filter_query(time_filter, metadata_filters)
        
        try:
            response = self.vector_store.es.search(
                index=self.vector_store.index_name,
                body={
                    "query": query,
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
    
    def _build_filter_query(self, 
                           time_filter: Optional[Dict[str, Any]] = None,
                           metadata_filters: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """
        Build Elasticsearch query with time and metadata filters.
        
        Args:
            time_filter: Time-based filter
            metadata_filters: Metadata field filters
            
        Returns:
            Elasticsearch query dict
        """
        
        # Start with match_all if no filters
        if not time_filter and not metadata_filters:
            return {"match_all": {}}
        
        # Build bool query with filters
        must_clauses = []
        
        # Add time filter
        if time_filter:
            time_clause = self._build_time_filter(time_filter)
            if time_clause:
                must_clauses.append(time_clause)
        
        # Add metadata filters
        if metadata_filters:
            for field, value in metadata_filters.items():
                if isinstance(value, list):
                    # Array contains - any of the values
                    must_clauses.append({
                        "terms": {f"metadata.{field}": value}
                    })
                else:
                    # Exact match
                    must_clauses.append({
                        "term": {f"metadata.{field}.keyword": value}
                    })
        
        # Return bool query or match_all
        if must_clauses:
            return {"bool": {"must": must_clauses}}
        else:
            return {"match_all": {}}
    
    def _build_time_filter(self, time_filter: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Build time-based filter for Elasticsearch.
        
        Args:
            time_filter: Dict with 'hours', 'days', or 'start'/'end' keys
            
        Returns:
            Elasticsearch range query or None
        """
        from datetime import datetime, timedelta
        
        if "hours" in time_filter:
            hours = time_filter["hours"]
            start_time = datetime.utcnow() - timedelta(hours=hours)
            return {
                "range": {
                    "timestamp": {
                        "gte": start_time.isoformat()
                    }
                }
            }
        
        elif "days" in time_filter:
            days = time_filter["days"]
            start_time = datetime.utcnow() - timedelta(days=days)
            return {
                "range": {
                    "timestamp": {
                        "gte": start_time.isoformat()
                    }
                }
            }
        
        elif "start" in time_filter or "end" in time_filter:
            range_filter = {"timestamp": {}}
            
            if "start" in time_filter:
                range_filter["timestamp"]["gte"] = time_filter["start"]
            
            if "end" in time_filter:
                range_filter["timestamp"]["lte"] = time_filter["end"]
            
            return {"range": range_filter}
        
        return None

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

