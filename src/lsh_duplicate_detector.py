"""
Large Scale Duplicate Detection using Locality-Sensitive Hashing (LSH)
Designed for 30M+ images with O(N log N) complexity instead of O(N²).
"""

import logging
import numpy as np
from typing import List, Dict, Set, Any, Tuple, Optional
from pathlib import Path
import time
from dataclasses import dataclass
import hashlib

try:
    from datasketch import MinHashLSH, MinHash
    LSH_AVAILABLE = True
except ImportError:
    LSH_AVAILABLE = False
    logging.warning("datasketch not available. Install with: pip install datasketch")

from .elasticsearch_utils import ElasticsearchVectorStore

logger = logging.getLogger(__name__)

@dataclass
class LSHConfig:
    """OPTIMIZED Configuration for LSH-based duplicate detection at scale."""
    threshold: float = 0.85  # LSH similarity threshold (lower = better recall, more candidates)
    num_perm: int = 64      # Number of hash functions (64 = good speed/accuracy balance for 30M+)
    chunk_size: int = 100_000  # Process in larger chunks for better throughput
    exact_threshold: float = 0.95  # Exact similarity threshold for LSH candidates
    max_candidates: int = 100  # Maximum LSH candidates per image (reduced for speed)

class LSHDuplicateDetector:
    """
    Large-scale duplicate detection using Locality-Sensitive Hashing.
    
    This replaces the O(N²) brute-force approach with O(N log N) LSH approach,
    making it feasible to process 30M+ images.
    """
    
    def __init__(self, 
                 vector_store: ElasticsearchVectorStore,
                 config: LSHConfig = None):
        """
        Initialize LSH duplicate detector.
        
        Args:
            vector_store: Elasticsearch vector store for feature storage
            config: LSH configuration parameters
        """
        if not LSH_AVAILABLE:
            raise ImportError("datasketch library required. Install with: pip install datasketch")
        
        self.vector_store = vector_store
        self.config = config or LSHConfig()
        self.lsh_index = None
        self.feature_cache = {}  # Cache for frequently accessed features
        
        logger.info(f"Initialized LSH Duplicate Detector with config: {self.config}")

    def _features_to_minhash(self, features: List[float]) -> MinHash:
        """
        OPTIMIZED: Convert feature vector to MinHash representation.
        
        Args:
            features: Feature vector
            
        Returns:
            MinHash object for LSH indexing
        """
        # OPTIMIZATION 1: Use numpy operations instead of loops
        feature_array = np.array(features, dtype=np.float32)  # Use float32 for speed
        
        # OPTIMIZATION 2: Simplified and faster discretization
        # Use quantile-based discretization for better distribution
        normalized = (feature_array - np.mean(feature_array)) / (np.std(feature_array) + 1e-8)
        discretized = np.round(normalized * 50).astype(np.int32)  # Reduced precision for speed
        
        # OPTIMIZATION 3: Vectorized hash creation
        minhash = MinHash(num_perm=self.config.num_perm)
        
        # Create hash values more efficiently
        indices = np.arange(len(discretized), dtype=np.int32)
        
        # Generate base hashes
        base_strings = [f"{i}_{val}" for i, val in zip(indices, discretized)]
        
        # OPTIMIZATION 4: Reduced tolerance for speed (only current value, no offsets)
        for hash_str in base_strings:
            minhash.update(hash_str.encode())
        
        return minhash

    def build_lsh_index(self, batch_size: int = None) -> int:
        """
        OPTIMIZED: Build LSH index from all documents in Elasticsearch.
        
        Args:
            batch_size: Batch size for processing documents
            
        Returns:
            Number of documents indexed
        """
        # OPTIMIZATION: Use larger batch size for better throughput
        batch_size = batch_size or min(self.config.chunk_size, 1000)  # Increased to 1000
        logger.info(f"Building LSH index with threshold {self.config.threshold} (batch_size: {batch_size})")
        
        # Initialize LSH index
        self.lsh_index = MinHashLSH(threshold=self.config.threshold, num_perm=self.config.num_perm)
        
        # Get documents in batches
        indexed_count = 0
        start_time = time.time()
        
        # OPTIMIZATION: Use scroll API with longer timeout
        response = self.vector_store.es.search(
            index=self.vector_store.index_name,
            body={
                "query": {"match_all": {}},
                "_source": ["image_path", "features"]  # Only fetch required fields
            },
            size=batch_size,
            scroll='15m'  # Longer scroll context
        )
        
        scroll_id = response['_scroll_id']
        
        # Process initial batch
        batch_count = 0
        total_batch_time = 0
        
        while True:
            hits = response['hits']['hits']
            if not hits:
                break
            
            batch_count += 1
            batch_start_time = time.time()
            
            # OPTIMIZATION: Batch process MinHash creation
            batch_docs = []
            batch_features = []
            batch_ids = []
            
            # BUGFIX: Collect valid documents in batch with better validation
            for hit in hits:
                doc_id = hit['_id']
                source = hit['_source']
                
                # Validate required fields
                if 'features' not in source:
                    logger.warning(f"Document {doc_id} missing 'features' field during indexing, skipping")
                    continue
                    
                if not source['features'] or len(source['features']) == 0:
                    logger.warning(f"Document {doc_id} has empty features during indexing, skipping")
                    continue
                
                batch_docs.append((doc_id, source))
                batch_features.append(source['features'])
                batch_ids.append(doc_id)
            
            # OPTIMIZATION: Process all MinHashes for the batch
            try:
                for i, (doc_id, source) in enumerate(batch_docs):
                    features = batch_features[i]
                    minhash = self._features_to_minhash(features)
                    
                    # Add to LSH index
                    self.lsh_index.insert(doc_id, minhash)
                    
                    # Cache features for later exact similarity computation
                    self.feature_cache[doc_id] = features
                    
                    indexed_count += 1
                    
            except Exception as e:
                logger.warning(f"Error processing batch {batch_count}: {e}")
            
            batch_time = time.time() - batch_start_time
            total_batch_time += batch_time
            
            # OPTIMIZATION: Log progress less frequently for large datasets
            if batch_count % 10 == 0 or len(hits) < batch_size:  # Every 10 batches or final batch
                logger.info(f"Batch {batch_count}: Indexed {len(batch_docs)} documents in {batch_time:.2f}s "
                           f"(Total: {indexed_count}, Rate: {len(batch_docs)/batch_time:.1f} docs/sec)")
            
            # Get next batch
            try:
                response = self.vector_store.es.scroll(scroll_id=scroll_id, scroll='15m')
            except Exception as e:
                logger.error(f"Error scrolling: {e}")
                break
        
        # Clear scroll
        try:
            self.vector_store.es.clear_scroll(scroll_id=scroll_id)
        except:
            pass  # Scroll might have already expired
        
        total_time = time.time() - start_time
        logger.info(f"LSH index built: {indexed_count} documents in {total_time:.2f}s "
                   f"({indexed_count/total_time:.1f} docs/sec, {len(self.feature_cache)} features cached)")
        
        return indexed_count

    def find_duplicate_candidates(self, doc_id: str, features: List[float]) -> List[str]:
        """
        Find potential duplicate candidates using LSH.
        
        Args:
            doc_id: Document ID to exclude from results
            features: Feature vector for similarity search
            
        Returns:
            List of candidate document IDs
        """
        if self.lsh_index is None:
            raise RuntimeError("LSH index not built. Call build_lsh_index() first.")
        
        # Convert features to MinHash
        query_minhash = self._features_to_minhash(features)
        
        # Query LSH index for candidates
        candidates = self.lsh_index.query(query_minhash)
        
        # Remove the query document itself
        candidates = [cand for cand in candidates if cand != doc_id]
        
        # Limit candidates to avoid memory issues
        if len(candidates) > self.config.max_candidates:
            candidates = candidates[:self.config.max_candidates]
        
        return candidates
    
    def get_lsh_candidates(self, features: List[float], max_candidates: int = None) -> List[str]:
        """
        Get LSH candidates without a specific document ID (for new queries).
        This is an API-compatible wrapper used by similarity_search.py and main.py.
        
        Args:
            features: Feature vector for similarity search
            max_candidates: Maximum number of candidates to return (overrides config)
            
        Returns:
            List of candidate document IDs
        """
        if self.lsh_index is None:
            # Auto-build index if not available
            logger.info("LSH index not built, building now...")
            self.build_lsh_index()
        
        # Convert features to MinHash
        query_minhash = self._features_to_minhash(features)
        
        # Query LSH index for candidates
        candidates = self.lsh_index.query(query_minhash)
        
        # Apply limit
        limit = max_candidates if max_candidates else self.config.max_candidates
        if len(candidates) > limit:
            candidates = candidates[:limit]
        
        return candidates

    def verify_candidates_exact(self, query_features: List[float], 
                              candidates: List[str]) -> List[Dict[str, Any]]:
        """
        OPTIMIZED: Verify LSH candidates using exact similarity computation.
        
        Args:
            query_features: Query feature vector
            candidates: List of candidate document IDs from LSH
            
        Returns:
            List of verified duplicates with exact similarity scores
        """
        if not candidates:
            return []
        
        verified_duplicates = []
        query_features_np = np.array(query_features, dtype=np.float32)  # Use float32 for speed
        
        # OPTIMIZATION 1: Separate cached vs non-cached candidates
        cached_candidates = []
        uncached_candidates = []
        
        for candidate_id in candidates:
            if candidate_id in self.feature_cache:
                cached_candidates.append(candidate_id)
            else:
                uncached_candidates.append(candidate_id)
        
        # OPTIMIZATION 2: Process cached candidates with batch metadata fetching
        cached_above_threshold = []
        cached_metadata_needed = []
        
        # First pass: compute similarities for cached candidates
        for candidate_id in cached_candidates:
            try:
                candidate_features = self.feature_cache[candidate_id]
                candidate_features_np = np.array(candidate_features, dtype=np.float32)
                
                # Compute exact cosine similarity
                similarity = np.dot(query_features_np, candidate_features_np) / (
                    np.linalg.norm(query_features_np) * np.linalg.norm(candidate_features_np) + 1e-8
                )
                
                # Only collect metadata for candidates above threshold
                if similarity >= self.config.exact_threshold:
                    cached_above_threshold.append((candidate_id, similarity, candidate_features))
                    cached_metadata_needed.append(candidate_id)
                    
            except Exception as e:
                logger.warning(f"Error verifying cached candidate {candidate_id}: {e}")
        
        # PERFORMANCE OPTIMIZATION: Batch fetch metadata for cached candidates
        cached_metadata = {}
        if cached_metadata_needed:
            try:
                docs_response = self.vector_store.es.mget(
                    index=self.vector_store.index_name,
                    body={"ids": cached_metadata_needed},
                    _source=["image_path", "metadata"]
                )
                
                for doc_response in docs_response['docs']:
                    if doc_response.get('found', False):
                        cached_metadata[doc_response['_id']] = doc_response['_source']
                        
            except Exception as e:
                logger.warning(f"Batch metadata fetch failed for cached candidates: {e}")
        
        # Build results for cached candidates
        for candidate_id, similarity, candidate_features in cached_above_threshold:
            metadata_doc = cached_metadata.get(candidate_id, {})
            verified_duplicates.append({
                'id': candidate_id,
                'score': float(similarity),
                'final_score': float(similarity),
                'image_path': metadata_doc.get('image_path', f'cached_document_{candidate_id}'),
                'metadata': metadata_doc.get('metadata', {}),
                'features': candidate_features,
                'from_cache': True  # Mark as from cache
            })
        
        # OPTIMIZATION 3: Batch fetch uncached candidates (if any)
        if uncached_candidates:
            try:
                # Use multi-get to fetch all uncached documents at once
                docs_response = self.vector_store.es.mget(
                    index=self.vector_store.index_name,
                    body={"ids": uncached_candidates},
                    _source=["image_path", "features", "metadata"]
                )
                
                for doc_info in docs_response['docs']:
                    if not doc_info['found']:
                        continue
                    
                    candidate_id = doc_info['_id']
                    source = doc_info['_source']
                    
                    if 'features' not in source:
                        continue
                    
                    candidate_features = source['features']
                    candidate_features_np = np.array(candidate_features, dtype=np.float32)
                    
                    # Compute exact cosine similarity
                    similarity = np.dot(query_features_np, candidate_features_np) / (
                        np.linalg.norm(query_features_np) * np.linalg.norm(candidate_features_np) + 1e-8
                    )
                    
                    # Only include if above exact threshold
                    if similarity >= self.config.exact_threshold:
                        # BUGFIX: Safely get image_path with validation
                        if 'image_path' not in source:
                            logger.warning(f"Document {candidate_id} missing 'image_path' field, skipping")
                            continue
                            
                        verified_duplicates.append({
                            'id': candidate_id,
                            'score': float(similarity),
                            'final_score': float(similarity),
                            'image_path': source['image_path'],
                            'metadata': source.get('metadata', {}),
                            'features': candidate_features,
                            'from_cache': False  # Mark as from ES
                        })
                    
                    # Cache for future use
                    self.feature_cache[candidate_id] = candidate_features
                    
            except Exception as e:
                logger.warning(f"Error batch verifying uncached candidates: {e}")
                # Fallback to individual requests only if batch fails
                for candidate_id in uncached_candidates:
                    try:
                        doc = self.vector_store.es.get(
                            index=self.vector_store.index_name,
                            id=candidate_id,
                            _source=["image_path", "features", "metadata"]
                        )
                        candidate_features = doc['_source']['features']
                        candidate_features_np = np.array(candidate_features, dtype=np.float32)
                        
                        similarity = np.dot(query_features_np, candidate_features_np) / (
                            np.linalg.norm(query_features_np) * np.linalg.norm(candidate_features_np) + 1e-8
                        )
                        
                        if similarity >= self.config.exact_threshold:
                            verified_duplicates.append({
                                'id': candidate_id,
                                'score': float(similarity),
                                'final_score': float(similarity),
                                'image_path': doc['_source']['image_path'],
                                'metadata': doc['_source'].get('metadata', {}),
                                'features': candidate_features
                            })
                        
                        self.feature_cache[candidate_id] = candidate_features
                        
                    except Exception as e2:
                        logger.warning(f"Error verifying individual candidate {candidate_id}: {e2}")
        
        # Sort by similarity score
        verified_duplicates.sort(key=lambda x: x['score'], reverse=True)
        
        return verified_duplicates

    def find_duplicates_lsh(self, 
                           threshold: float = 0.95,
                           batch_size: int = None,
                           max_results_per_image: int = None) -> List[List[Dict[str, Any]]]:
        """
        Find duplicate images using LSH approach - MUCH faster than O(N²) method.
        
        Args:
            threshold: Exact similarity threshold for final verification
            batch_size: Batch size for processing
            max_results_per_image: Maximum duplicates per image
            
        Returns:
            List of duplicate groups
        """
        try:
            return self._find_duplicates_lsh_internal(threshold, batch_size, max_results_per_image)
        except KeyError as ke:
            logger.error(f"KEYERROR in LSH duplicate detection: {ke}")
            logger.error(f"KeyError details: Missing key '{ke.args[0]}' if available")
            import traceback
            logger.error(f"KeyError traceback:\n{traceback.format_exc()}")
            raise ke
        except Exception as e:
            logger.error(f"General error in LSH duplicate detection: {type(e).__name__}: {e}")
            import traceback
            logger.error(f"Error traceback:\n{traceback.format_exc()}")
            raise e

    def _find_duplicates_lsh_internal(self, 
                                     threshold: float = 0.95,
                                     batch_size: int = None,
                                     max_results_per_image: int = None) -> List[List[Dict[str, Any]]]:
        """Internal LSH duplicate detection with detailed error tracking."""
        if self.lsh_index is None:
            logger.info("LSH index not found, building it...")
            self.build_lsh_index(batch_size)
        
        batch_size = batch_size or self.config.chunk_size
        self.config.exact_threshold = threshold
        max_k = min(max_results_per_image or 100, self.config.max_candidates)
        
        logger.info(f"Finding duplicates using LSH with exact threshold {threshold}")
        logger.info(f"LSH threshold: {self.config.threshold}, Max results per image: {max_k}")
        
        duplicates = []
        processed = set()
        processed_count = 0
        
        # Get all documents for processing
        all_docs = self._get_all_documents_streaming(batch_size)
        total_docs = len(all_docs)
        
        start_time = time.time()
        
        for doc in all_docs:
            if doc['id'] in processed:
                continue
            
            processed_count += 1
            
            # Progress logging
            if processed_count % 10000 == 0:
                elapsed = time.time() - start_time
                rate = processed_count / elapsed
                eta = (total_docs - processed_count) / rate / 3600  # ETA in hours
                logger.info(f"Progress: {processed_count}/{total_docs} ({processed_count/total_docs*100:.1f}%) "
                           f"Rate: {rate:.1f} docs/sec, ETA: {eta:.1f}h, Found: {len(duplicates)} groups")
            
            # BUGFIX: Validate document has required fields
            try:
                if 'image_path' not in doc:
                    logger.warning(f"Document {doc.get('id', 'unknown')} missing 'image_path', skipping")
                    continue
                    
                if 'features' not in doc:
                    logger.warning(f"Document {doc.get('id', 'unknown')} missing 'features', skipping")
                    continue
                
                if not doc['features'] or len(doc['features']) == 0:
                    logger.warning(f"Document {doc.get('id', 'unknown')} has empty features, skipping")
                    continue
                
                # Phase 1: Get LSH candidates (FAST - O(log N))
                candidates = self.find_duplicate_candidates(doc['id'], doc['features'])
                
                if not candidates:
                    continue
                
                # Phase 2: Verify candidates with exact similarity (LIMITED SCOPE)
                similar = self.verify_candidates_exact(doc['features'], candidates)
                
                # Limit results per image
                if max_results_per_image and len(similar) > max_results_per_image:
                    similar = similar[:max_results_per_image]
                
                if similar:
                    # DEBUGGING: Validate all documents in the group have required fields
                    try:
                        # Validate the main document
                        if 'image_path' not in doc:
                            logger.error(f"Main document {doc.get('id', 'unknown')} missing 'image_path' when creating group")
                            continue
                        
                        # Validate all similar documents
                        valid_similar = []
                        for sim in similar:
                            if 'image_path' not in sim:
                                logger.warning(f"Similar document {sim.get('id', 'unknown')} missing 'image_path', excluding from group")
                                continue
                            valid_similar.append(sim)
                        
                        if not valid_similar:
                            logger.info(f"No valid similar documents for {doc.get('id', 'unknown')}")
                            continue
                        
                        # Create duplicate group with validated documents
                        group = [doc] + valid_similar
                        duplicates.append(group)
                        
                        # Mark all as processed
                        processed.add(doc['id'])
                        for sim in valid_similar:
                            processed.add(sim.get('id', sim.get('_id', 'unknown')))
                            
                        logger.debug(f"Created duplicate group with {len(group)} images for document {doc['id']}")
                        
                    except Exception as group_error:
                        logger.error(f"Error creating duplicate group for document {doc.get('id', 'unknown')}: {group_error}")
                        continue
                
            except Exception as e:
                logger.error(f"Error processing document {doc.get('id', 'unknown')}: {e}")
                # Continue processing other documents instead of failing completely
                continue
        
        total_time = time.time() - start_time
        logger.info(f"LSH duplicate detection completed: {len(duplicates)} groups found in {total_time:.2f}s "
                   f"({processed_count/total_time:.1f} docs/sec)")
        
        return duplicates

    def _get_all_documents_streaming(self, batch_size: int) -> List[Dict[str, Any]]:
        """
        Get all documents efficiently using streaming/scrolling.
        
        Args:
            batch_size: Batch size for scrolling
            
        Returns:
            List of all documents
        """
        docs = []
        
        response = self.vector_store.es.search(
            index=self.vector_store.index_name,
            body={
                "query": {"match_all": {}},
                "_source": ["image_path", "features", "metadata"]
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
                source = hit['_source']
                doc_id = hit['_id']
                
                # BUGFIX: Strict validation of required fields
                if 'image_path' not in source:
                    logger.warning(f"Document {doc_id} missing 'image_path' field, skipping")
                    continue
                    
                if 'features' not in source:
                    logger.warning(f"Document {doc_id} missing 'features' field, skipping")
                    continue
                
                # Additional validation
                if not source['features'] or len(source['features']) == 0:
                    logger.warning(f"Document {doc_id} has empty features, skipping")
                    continue
                
                docs.append({
                    'id': doc_id,
                    'image_path': source['image_path'],
                    'features': source['features'],
                    'metadata': source.get('metadata', {}),
                    'lsh_optimized': True
                })
            
            # Get next batch
            try:
                response = self.vector_store.es.scroll(scroll_id=scroll_id, scroll='5m')
            except:
                break
        
        # Clear scroll
        try:
            self.vector_store.es.clear_scroll(scroll_id=scroll_id)
        except:
            pass
        
        logger.info(f"Retrieved {len(docs)} documents for LSH duplicate detection")
        return docs

    def get_lsh_stats(self) -> Dict[str, Any]:
        """Get LSH index statistics."""
        if self.lsh_index is None:
            return {"error": "LSH index not built"}
        
        # Note: MinHashLSH doesn't expose internal stats directly
        return {
            "threshold": self.config.threshold,
            "num_perm": self.config.num_perm,
            "indexed": True,
            "cache_size": len(self.feature_cache)
        }


# Integration function to replace the O(N²) method
def create_lsh_detector(vector_store: ElasticsearchVectorStore, 
                       lsh_threshold: float = 0.80,  # OPTIMIZED: Balanced for performance + recall
                       exact_threshold: float = 0.95) -> LSHDuplicateDetector:
    """
    Create a MAXIMUM-PERFORMANCE LSH-based duplicate detector.
    
    ALWAYS-OPTIMIZED configuration for best performance:
    - Aggressive caching and batch processing
    - Optimized hash parameters for speed
    - Large chunk sizes for throughput
    
    Args:
        vector_store: Elasticsearch vector store
        lsh_threshold: LSH similarity threshold (optimized for performance)
        exact_threshold: Exact similarity threshold (final filtering)
        
    Returns:
        MAXIMUM-PERFORMANCE LSH duplicate detector
    """
    config = LSHConfig(
        threshold=lsh_threshold,  # OPTIMIZED: Balanced threshold
        exact_threshold=exact_threshold,
        num_perm=64,  # OPTIMIZED: 64 perms = best speed/accuracy balance
        chunk_size=100_000,  # OPTIMIZED: Large chunks for maximum throughput  
        max_candidates=150  # OPTIMIZED: More candidates for better recall
    )
    
    return LSHDuplicateDetector(vector_store, config)
