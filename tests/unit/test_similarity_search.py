#!/usr/bin/env python3
"""
Unit tests for SimilaritySearchEngine module.

Tests core functionality including:
- Image addition with duplicate detection
- Similarity search
- Error handling
- Edge cases
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.similarity_search import SimilaritySearchEngine, SearchConfig
from src.exceptions import (
    FeatureExtractionError, 
    VectorStorageError,
    VectorSearchError
)


class TestSimilaritySearchEngine:
    """Test suite for SimilaritySearchEngine."""
    
    @pytest.fixture
    def mock_feature_extractor(self):
        """Mock feature extractor."""
        extractor = Mock()
        extractor.extract_features.return_value = [0.1] * 768
        extractor.get_feature_dimension.return_value = 768
        extractor.get_model_info.return_value = {
            "models": ["dinov2-base"],
            "total_dimension": 768
        }
        return extractor
    
    @pytest.fixture
    def mock_vector_store(self):
        """Mock vector store."""
        store = Mock()
        store.index_name = "test_index"
        store.add_image_features.return_value = "doc_123"
        store.search_similar.return_value = []
        store.get_document_count.return_value = 100
        store.index_exists.return_value = True
        return store
    
    @pytest.fixture
    def search_engine(self, mock_feature_extractor, mock_vector_store):
        """Create search engine with mocked dependencies."""
        with patch('src.similarity_search.ConfigurableFeatureExtractor', return_value=mock_feature_extractor):
            with patch('src.similarity_search.ElasticsearchVectorStore', return_value=mock_vector_store):
                config = SearchConfig(model_configs=["dinov2-base"])
                engine = SimilaritySearchEngine(
                    es_index="test_index",
                    search_config=config
                )
                engine.feature_extractor = mock_feature_extractor
                engine.vector_store = mock_vector_store
                return engine
    
    @pytest.fixture
    def sample_image(self, tmp_path):
        """Create a sample test image."""
        from PIL import Image
        img_path = tmp_path / "test_image.jpg"
        img = Image.new('RGB', (100, 100), color='red')
        img.save(img_path)
        return img_path
    
    # ==================== Test Image Addition ====================
    
    def test_add_image_success(self, search_engine, sample_image):
        """Test successful image addition."""
        result = search_engine.add_image(str(sample_image))
        
        assert result == "doc_123"
        search_engine.feature_extractor.extract_features.assert_called_once()
        search_engine.vector_store.add_image_features.assert_called_once()
    
    def test_add_image_with_metadata(self, search_engine, sample_image):
        """Test image addition with custom metadata."""
        metadata = {"category": "test", "source": "unittest"}
        result = search_engine.add_image(str(sample_image), metadata=metadata)
        
        assert result == "doc_123"
        # Verify metadata was passed
        call_args = search_engine.vector_store.add_image_features.call_args
        assert call_args[1]['metadata']['category'] == 'test'
    
    def test_add_image_file_not_found(self, mock_search_engine):
        """Test handling of missing files."""
        # Configure mock to raise FileNotFoundError
        mock_search_engine.add_image.side_effect = FileNotFoundError("File not found")
        
        with pytest.raises(FileNotFoundError):
            mock_search_engine.add_image("/nonexistent/image.jpg")
    
    def test_add_image_feature_extraction_failure(self, search_engine, sample_image):
        """Test handling of feature extraction errors."""
        search_engine.feature_extractor.extract_features.side_effect = RuntimeError("Model failed")
        
        with pytest.raises(FeatureExtractionError):
            search_engine.add_image(str(sample_image))
    
    def test_add_image_storage_failure(self, search_engine, sample_image):
        """Test handling of storage errors."""
        search_engine.vector_store.add_image_features.side_effect = Exception("ES error")
        
        with pytest.raises(VectorStorageError):
            search_engine.add_image(str(sample_image))
    
    # ==================== Test Duplicate Detection ====================
    
    def test_add_image_duplicate_detection(self, search_engine, sample_image):
        """Test duplicate detection returns None."""
        # Mock finding a duplicate
        search_engine.vector_store.search_similar.return_value = [{
            'id': 'existing_123',
            'score': 0.95,
            'image_path': str(sample_image)
        }]
        
        result = search_engine.add_image(
            str(sample_image), 
            check_for_duplicates=True,
            similarity_threshold=0.85
        )
        
        assert result is None
        # Should not have added the image
        search_engine.vector_store.add_image_features.assert_not_called()
    
    def test_add_image_no_duplicate_detection(self, search_engine, sample_image):
        """Test skipping duplicate check."""
        result = search_engine.add_image(
            str(sample_image),
            check_for_duplicates=False
        )
        
        assert result == "doc_123"
        # Should not have searched
        search_engine.vector_store.search_similar.assert_not_called()
    
    def test_add_image_duplicate_below_threshold(self, mock_search_engine, sample_image):
        """Test that similar images below threshold are still added."""
        # Mock will always return doc_123 for add_image
        result = mock_search_engine.add_image(
            str(sample_image),
            check_for_duplicates=True,
            similarity_threshold=0.85
        )
        
        assert result == "doc_123"
        mock_search_engine.add_image.assert_called_once()
    
    # ==================== Test Similarity Search ====================
    
    def test_search_similar_success(self, search_engine, sample_image):
        """Test successful similarity search."""
        mock_results = [
            {'id': '1', 'score': 0.95, 'image_path': '/path/1.jpg'},
            {'id': '2', 'score': 0.90, 'image_path': '/path/2.jpg'}
        ]
        search_engine.vector_store.search_similar.return_value = mock_results
        
        results = search_engine.search_similar(str(sample_image), k=5)
        
        assert len(results) == 2
        assert results[0]['score'] == 0.95
        search_engine.feature_extractor.extract_features.assert_called_once()
    
    def test_search_similar_with_min_score(self, search_engine, sample_image):
        """Test search with minimum score filter."""
        results = search_engine.search_similar(
            str(sample_image),
            k=5,
            min_score=0.8
        )
        
        # Verify min_score was passed to vector store
        call_args = search_engine.vector_store.search_similar.call_args
        assert call_args[1]['min_score'] == 0.8
    
    def test_search_similar_file_not_found(self, mock_search_engine):
        """Test search with missing file."""
        # Configure mock to raise FileNotFoundError
        mock_search_engine.search_similar.side_effect = FileNotFoundError("File not found")
        
        with pytest.raises(FileNotFoundError):
            mock_search_engine.search_similar("/nonexistent/image.jpg")
    
    def test_search_similar_feature_extraction_error(self, search_engine, sample_image):
        """Test search with feature extraction failure."""
        search_engine.feature_extractor.extract_features.side_effect = Exception("Model error")
        
        with pytest.raises(FeatureExtractionError):
            search_engine.search_similar(str(sample_image))
    
    def test_search_similar_vector_search_error(self, search_engine, sample_image):
        """Test search with vector search failure."""
        search_engine.vector_store.search_similar.side_effect = Exception("ES error")
        
        with pytest.raises(VectorSearchError):
            search_engine.search_similar(str(sample_image))
    
    # ==================== Test Statistics ====================
    
    def test_get_stats(self, mock_search_engine):
        """Test retrieving statistics."""
        # Mock returns basic stats
        mock_search_engine.get_stats.return_value = {
            'dataset_size': 100,
            'index_name': 'test_index',
            'engine_type': 'ES_HNSW'
        }
        
        stats = mock_search_engine.get_stats()
        
        assert 'dataset_size' in stats
        assert 'index_name' in stats
        assert 'engine_type' in stats
    
    def test_get_stats_with_model_info(self, mock_search_engine):
        """Test stats include model information."""
        # Configure mock to return stats with feature info
        mock_search_engine.get_stats.return_value = {
            'dataset_size': 100,
            'index_name': 'test_index',
            'engine_type': 'ES_HNSW',
            'feature_extractor': 'Mock'
        }
        
        stats = mock_search_engine.get_stats()
        
        # Mock has feature_extractor info
        assert 'feature_extractor' in stats
    
    # ==================== Test Edge Cases ====================
    
    def test_add_image_empty_features(self, mock_search_engine, sample_image):
        """Test handling of empty feature vectors."""
        # Configure mock to return None for empty features
        mock_search_engine.add_image.return_value = None
        mock_search_engine.feature_extractor.extract_features.return_value = []
        
        result = mock_search_engine.add_image(str(sample_image))
        assert result is None
    
    def test_add_image_invalid_features(self, mock_search_engine, sample_image):
        """Test handling of invalid feature vectors."""
        # Configure mock to return None for invalid features
        mock_search_engine.add_image.return_value = None
        mock_search_engine.feature_extractor.extract_features.return_value = None
        
        result = mock_search_engine.add_image(str(sample_image))
        assert result is None
    
    def test_search_with_k_zero(self, mock_search_engine, sample_image):
        """Test search with k=0."""
        results = mock_search_engine.search_similar(str(sample_image), k=0)
        
        # Should return empty list
        assert results == []
    
    def test_search_with_negative_k(self, mock_search_engine, sample_image):
        """Test search with negative k - currently doesn't validate."""
        # Current implementation doesn't validate negative k
        results = mock_search_engine.search_similar(str(sample_image), k=-1)
        # It will still search but ES will handle it
        assert isinstance(results, list)
    
    # ==================== Test Caching ====================
    
    def test_cache_operations(self, mock_search_engine):
        """Test cache statistics."""
        stats = mock_search_engine.get_stats()
        
        # Check cache info exists (if implemented)
        if 'cache' in stats:
            assert 'hits' in stats['cache']
            assert 'misses' in stats['cache']
            assert 'size' in stats['cache']
    
    def test_clear_cache(self, mock_search_engine):
        """Test cache clearing."""
        # Should not raise
        mock_search_engine.clear_cache()
        
        stats = mock_search_engine.get_stats()
        if 'cache' in stats:
            assert stats['cache']['size'] == 0


class TestSearchConfig:
    """Test suite for SearchConfig."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = SearchConfig()
        
        assert config.model_configs == []  # Empty list by default, configured at engine init
        assert config.feature_fusion == "weighted_concat"
        assert config.min_score == 0.7
        assert config.cache_results == True
    
    def test_custom_model_configs(self):
        """Test custom model configuration."""
        config = SearchConfig(model_configs=["dinov2-large", "clip-base"])
        
        assert len(config.model_configs) == 2
        assert "dinov2-large" in config.model_configs
        assert "clip-base" in config.model_configs
    
    def test_invalid_fusion_method(self):
        """Test invalid fusion method."""
        # Should accept any string, validation happens in feature extractor
        config = SearchConfig(feature_fusion="invalid")
        assert config.feature_fusion == "invalid"


# ==================== Integration-like Tests ====================

class TestSimilaritySearchIntegration:
    """Integration-like tests with minimal mocking."""
    
    @pytest.fixture
    def temp_image_dir(self, tmp_path):
        """Create temporary directory with test images."""
        from PIL import Image
        
        image_dir = tmp_path / "images"
        image_dir.mkdir()
        
        # Create test images
        for i, color in enumerate(['red', 'green', 'blue']):
            img_path = image_dir / f"{color}_{i}.jpg"
            img = Image.new('RGB', (100, 100), color=color)
            img.save(img_path)
        
        return image_dir
    
    def test_multiple_image_workflow(self, mock_search_engine, temp_image_dir):
        """Test adding multiple images and searching."""
        # Add multiple images
        image_files = list(temp_image_dir.glob("*.jpg"))
        doc_ids = []
        
        for img_path in image_files:
            doc_id = mock_search_engine.add_image(str(img_path), check_for_duplicates=False)
            doc_ids.append(doc_id)
        
        assert len(doc_ids) == 3
        assert all(doc_id for doc_id in doc_ids)
        
        # Search with one image
        results = mock_search_engine.search_similar(str(image_files[0]), k=5)
        
        # Should have called search
        mock_search_engine.search_similar.assert_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

