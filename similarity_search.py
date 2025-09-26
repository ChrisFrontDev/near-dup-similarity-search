"""Main similarity search module combining DINOv2 and Elasticsearch."""

import os
import logging
from pathlib import Path
from typing import List, Dict, Any, Union, Optional, Tuple
import numpy as np
from PIL import Image

from dinov2_extractor import DINOv2FeatureExtractor
from elasticsearch_utils import ElasticsearchVectorStore
from config import settings

logger = logging.getLogger(__name__)


class SimilaritySearchEngine:
    """Main engine for near-duplicate image similarity search."""
    
    def __init__(self, 
                 dinov2_model: str = None,
                 device: str = None,
                 elasticsearch_config: Dict[str, Any] = None):
        """Initialize the similarity search engine.
        
        Args:
            dinov2_model: DINOv2 model name
            device: Device to run the model on
            elasticsearch_config: Elasticsearch configuration
        """
        logger.info("Initializing Similarity Search Engine")
        
        # Initialize DINOv2 feature extractor
        self.feature_extractor = DINOv2FeatureExtractor(
            model_name=dinov2_model,
            device=device
        )
        
        # Initialize Elasticsearch vector store
        es_config = elasticsearch_config or {}
        self.vector_store = ElasticsearchVectorStore(**es_config)
        
        # Create index if it doesn't exist
        if not self.vector_store.index_exists():
            feature_dim = self.feature_extractor.get_feature_dimension()
            self.vector_store.create_index(feature_dim)
            logger.info(f"Created new index with feature dimension: {feature_dim}")
        
        logger.info("Similarity Search Engine initialized successfully")
    
    def is_supported_image(self, file_path: str) -> bool:
        """Check if the file is a supported image format.
        
        Args:
            file_path: Path to the image file
            
        Returns:
            True if supported, False otherwise
        """
        return Path(file_path).suffix.lower() in settings.supported_formats
    
    def add_image(self, 
                  image_path: str, 
                  metadata: Dict[str, Any] = None,
                  check_duplicates: bool = True) -> Optional[str]:
        """Add a single image to the search index.
        
        Args:
            image_path: Path to the image file
            metadata: Additional metadata for the image
            check_duplicates: Whether to check for existing duplicates
            
        Returns:
            Document ID if added, None if skipped
        """
        if not os.path.exists(image_path):
            logger.error(f"Image file not found: {image_path}")
            return None
        
        if not self.is_supported_image(image_path):
            logger.warning(f"Unsupported image format: {image_path}")
            return None
        
        try:
            # Check for duplicates if requested
            if check_duplicates:
                similar_images = self.search_similar_to_file(
                    image_path, k=1, min_score=0.95
                )
                if similar_images:
                    logger.info(f"Near-duplicate found for {image_path}, skipping")
                    return None
            
            # Extract features
            features = self.feature_extractor.extract_features(image_path)
            
            # Add to vector store
            doc_id = self.vector_store.add_image_features(
                image_path=image_path,
                features=features,
                metadata=metadata
            )
            
            logger.info(f"Added image {image_path} with ID {doc_id}")
            return doc_id
            
        except Exception as e:
            logger.error(f"Error adding image {image_path}: {str(e)}")
            return None
    
    def add_images_from_directory(self, 
                                directory_path: str, 
                                recursive: bool = True,
                                check_duplicates: bool = True,
                                batch_size: int = 10) -> Dict[str, Any]:
        """Add all images from a directory to the search index.
        
        Args:
            directory_path: Path to the directory containing images
            recursive: Whether to search subdirectories
            check_duplicates: Whether to check for existing duplicates
            batch_size: Number of images to process in each batch
            
        Returns:
            Dictionary with processing statistics
        """
        directory = Path(directory_path)
        if not directory.exists():
            raise ValueError(f"Directory not found: {directory_path}")
        
        # Find all image files
        if recursive:
            image_files = []
            for ext in settings.supported_formats:
                image_files.extend(directory.rglob(f"*{ext}"))
                image_files.extend(directory.rglob(f"*{ext.upper()}"))
        else:
            image_files = []
            for ext in settings.supported_formats:
                image_files.extend(directory.glob(f"*{ext}"))
                image_files.extend(directory.glob(f"*{ext.upper()}"))
        
        logger.info(f"Found {len(image_files)} image files in {directory_path}")
        
        # Process images in batches
        stats = {
            "total_found": len(image_files),
            "added": 0,
            "skipped": 0,
            "errors": 0,
            "duplicates": 0
        }
        
        for i in range(0, len(image_files), batch_size):
            batch = image_files[i:i + batch_size]
            logger.info(f"Processing batch {i//batch_size + 1}/{(len(image_files)-1)//batch_size + 1}")
            
            for image_file in batch:
                try:
                    doc_id = self.add_image(
                        str(image_file), 
                        metadata={"source_directory": directory_path},
                        check_duplicates=check_duplicates
                    )
                    
                    if doc_id:
                        stats["added"] += 1
                    else:
                        if check_duplicates:
                            stats["duplicates"] += 1
                        else:
                            stats["skipped"] += 1
                            
                except Exception as e:
                    logger.error(f"Error processing {image_file}: {str(e)}")
                    stats["errors"] += 1
        
        logger.info(f"Directory processing complete: {stats}")
        return stats
    
    def search_similar_to_file(self, 
                              image_path: str,
                              k: int = None,
                              min_score: float = None) -> List[Dict[str, Any]]:
        """Search for images similar to a given file.
        
        Args:
            image_path: Path to the query image
            k: Number of results to return
            min_score: Minimum similarity score
            
        Returns:
            List of similar images with scores
        """
        if not os.path.exists(image_path):
            raise ValueError(f"Image file not found: {image_path}")
        
        # Extract features from query image
        query_features = self.feature_extractor.extract_features(image_path)
        
        # Search similar images
        return self.search_similar_to_features(
            query_features,
            k=k,
            min_score=min_score,
            exclude_path=image_path
        )
    
    def search_similar_to_features(self, 
                                  query_features: np.ndarray,
                                  k: int = None,
                                  min_score: float = None,
                                  exclude_path: str = None) -> List[Dict[str, Any]]:
        """Search for images similar to given features.
        
        Args:
            query_features: Query feature vector
            k: Number of results to return
            min_score: Minimum similarity score
            exclude_path: Image path to exclude from results
            
        Returns:
            List of similar images with scores
        """
        return self.vector_store.search_similar(
            query_features=query_features,
            k=k,
            min_score=min_score,
            exclude_path=exclude_path
        )
    
    def find_duplicates(self, 
                       threshold: float = 0.95,
                       batch_size: int = 100) -> List[List[Dict[str, Any]]]:
        """Find potential duplicate images in the index.
        
        Args:
            threshold: Similarity threshold for considering images as duplicates
            batch_size: Number of images to process at once
            
        Returns:
            List of duplicate groups
        """
        # This is a simplified approach - for large datasets, 
        # more sophisticated clustering would be needed
        logger.info(f"Finding duplicates with threshold {threshold}")
        
        # Get all documents (this approach works for smaller datasets)
        all_docs = self._get_all_documents(batch_size)
        duplicates = []
        processed = set()
        
        for doc in all_docs:
            if doc['id'] in processed:
                continue
            
            # Search for similar images
            similar = self.search_similar_to_features(
                np.array(doc['features']),
                k=50,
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
                    processed.add(sim['id'])
        
        logger.info(f"Found {len(duplicates)} potential duplicate groups")
        return duplicates
    
    def _get_all_documents(self, batch_size: int = 100) -> List[Dict[str, Any]]:
        """Get all documents from the index (for smaller datasets).
        
        Args:
            batch_size: Number of documents to fetch at once
            
        Returns:
            List of all documents
        """
        # Use scroll API for large datasets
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
            docs.append({
                'id': hit['_id'],
                'image_path': hit['_source']['image_path'],
                'features': hit['_source']['features'],
                'metadata': hit['_source'].get('metadata', {})
            })
        
        # Continue scrolling
        while len(response['hits']['hits']) > 0:
            response = self.vector_store.es.scroll(
                scroll_id=scroll_id,
                scroll='2m'
            )
            
            for hit in response['hits']['hits']:
                docs.append({
                    'id': hit['_id'],
                    'image_path': hit['_source']['image_path'],
                    'features': hit['_source']['features'],
                    'metadata': hit['_source'].get('metadata', {})
                })
        
        # Clear scroll
        self.vector_store.es.clear_scroll(scroll_id=scroll_id)
        
        return docs
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the search engine.
        
        Returns:
            Dictionary with statistics
        """
        return {
            "feature_dimension": self.feature_extractor.get_feature_dimension(),
            "model_name": self.feature_extractor.model_name,
            "device": self.feature_extractor.device,
            "index_info": self.vector_store.get_index_info(),
            "supported_formats": settings.supported_formats
        }
    
    def remove_image(self, image_path: str) -> int:
        """Remove an image from the index.
        
        Args:
            image_path: Path to the image to remove
            
        Returns:
            Number of removed documents
        """
        return self.vector_store.delete_by_path(image_path)
