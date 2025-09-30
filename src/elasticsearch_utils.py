"""Elasticsearch utilities for vector storage and similarity search."""

import json
import logging
from typing import List, Dict, Any, Optional, Tuple
from elasticsearch import Elasticsearch
from elasticsearch.helpers import bulk
import numpy as np

from .config import settings

logger = logging.getLogger(__name__)


class ElasticsearchVectorStore:
    """Elasticsearch wrapper for storing and searching image feature vectors."""
    
    def __init__(self, 
                 host: str = None,
                 port: int = None,
                 username: str = None,
                 password: str = None,
                 index_name: str = None):
        """Initialize Elasticsearch connection.
        
        Args:
            host: Elasticsearch host
            port: Elasticsearch port
            username: Authentication username
            password: Authentication password
            index_name: Index name for storing vectors
        """
        self.host = host or settings.elasticsearch_host
        self.port = port or settings.elasticsearch_port
        self.username = username or settings.elasticsearch_username
        self.password = password or settings.elasticsearch_password
        self.index_name = index_name or settings.elasticsearch_index
        
        # Build connection URL
        if self.username and self.password:
            # With authentication
            es_url = f"http://{self.username}:{self.password}@{self.host}:{self.port}"
        else:
            # Without authentication
            es_url = f"http://{self.host}:{self.port}"
        
        self.es = Elasticsearch(
            [es_url],
            verify_certs=False,
            ssl_show_warn=False
        )
        
        logger.info(f"Connected to Elasticsearch at {self.host}:{self.port}")
        
        # Verify connection
        try:
            # Use cluster health as a more reliable connection test
            health = self.es.cluster.health()
            logger.info(f"Elasticsearch cluster status: {health.get('status', 'unknown')}")
        except Exception as e:
            logger.error(f"Failed to connect to Elasticsearch: {str(e)}")
            raise ConnectionError(f"Could not connect to Elasticsearch: {str(e)}")
    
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
                            "type": "keyword"
                        },
                        "image_name": {
                            "type": "text"
                        },
                        "features": {
                            "type": "dense_vector",
                            "dims": feature_dimension,
                            "index": True,
                            "similarity": "cosine"
                        },
                        "metadata": {
                            "type": "object",
                            "dynamic": True
                        },
                        "timestamp": {
                            "type": "date"
                        }
                    }
                },
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0
                }
            }
            
            self.es.indices.create(index=self.index_name, body=index_mapping)
            logger.info(f"Created index: {self.index_name} with dimension {feature_dimension}")
    
    def add_image_features(self, 
                          image_path: str, 
                          features: np.ndarray, 
                          metadata: Dict[str, Any] = None) -> str:
        """Add image features to the index.
        
        Args:
            image_path: Path to the image file
            features: Feature vector
            metadata: Additional metadata
            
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
        
        result = self.es.index(index=self.index_name, body=doc, refresh=True)
        doc_id = result['_id']
        
        logger.debug(f"Added features for {image_path} with ID {doc_id}")
        return doc_id
    
    def add_batch_features(self, 
                          image_data: List[Tuple[str, np.ndarray, Dict[str, Any]]]) -> List[str]:
        """Add multiple image features in batch.
        
        Args:
            image_data: List of (image_path, features, metadata) tuples
            
        Returns:
            List of document IDs
        """
        import os
        from datetime import datetime
        
        actions = []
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
        
        # Execute bulk operation
        success, failed = bulk(self.es, actions, refresh=True)
        logger.info(f"Bulk indexed {success} documents, {len(failed)} failed")
        
        # Return the IDs (this is a simplified approach)
        return [f"bulk_{i}" for i in range(len(image_data))]
    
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
        
        # Build query using the new KNN body parameter format
        # Cap num_candidates at Elasticsearch's maximum limit of 10000
        num_candidates = min(k * 10, 10000)
        search_body = {
            "knn": {
                "field": "features",
                "query_vector": query_features.tolist() if isinstance(query_features, np.ndarray) else query_features,
                "k": k,
                "num_candidates": num_candidates
            },
            "size": k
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
        response = self.es.search(
            index=self.index_name,
            body=search_body
        )
        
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
