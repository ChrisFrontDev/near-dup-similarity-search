"""
Shared pytest fixtures for all tests.

This module provides common test fixtures used across multiple test files.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, MagicMock
import numpy as np


# ==================== Image Fixtures ====================

@pytest.fixture
def sample_image(tmp_path):
    """
    Create a sample test image file.
    
    Returns:
        Path to a temporary 100x100 red JPG image
    """
    from PIL import Image
    img_path = tmp_path / "test_image.jpg"
    img = Image.new('RGB', (100, 100), color='red')
    img.save(img_path)
    return img_path


@pytest.fixture
def sample_images(tmp_path):
    """
    Create multiple sample test images.
    
    Returns:
        List of paths to temporary test images (red, green, blue)
    """
    from PIL import Image
    
    images = []
    for i, color in enumerate(['red', 'green', 'blue']):
        img_path = tmp_path / f"{color}_{i}.jpg"
        img = Image.new('RGB', (100, 100), color=color)
        img.save(img_path)
        images.append(img_path)
    
    return images


@pytest.fixture
def temp_upload_dir(tmp_path):
    """
    Create temporary upload directory structure.
    
    Returns:
        Path to temp_uploads/dev directory
    """
    upload_dir = tmp_path / "temp_uploads" / "dev"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


# ==================== Mock Service Fixtures ====================

@pytest.fixture
def mock_feature_extractor():
    """
    Mock ConfigurableFeatureExtractor.
    
    Returns:
        Mock feature extractor with standard 768-dim features
    """
    extractor = Mock()
    extractor.extract_features.return_value = [0.1] * 768
    extractor.get_feature_dimension.return_value = 768
    extractor.get_model_info.return_value = {
        "models": ["dinov2-base"],
        "total_dimension": 768,
        "device": "cpu"
    }
    return extractor


@pytest.fixture
def mock_vector_store():
    """
    Mock ElasticsearchVectorStore.
    
    Returns:
        Mock vector store with standard responses
    """
    store = Mock()
    store.index_name = "test_index"
    store.add_image_features.return_value = "doc_123"
    store.search_similar.return_value = []
    store.get_document_count.return_value = 100
    store.index_exists.return_value = True
    store.es.ping.return_value = True
    return store


@pytest.fixture
def mock_search_engine(mock_feature_extractor, mock_vector_store):
    """
    Mock SimilaritySearchEngine with all dependencies.
    
    Returns:
        Mock search engine instance
    """
    engine = Mock()
    engine.feature_extractor = mock_feature_extractor
    engine.vector_store = mock_vector_store
    engine.add_image.return_value = "doc_123"
    engine.search_similar.return_value = []
    engine.get_stats.return_value = {
        "dataset_size": 100,
        "index_name": "test_index"
    }
    return engine


@pytest.fixture
def mock_index_manager():
    """
    Mock ESIndexManager.
    
    Returns:
        Mock index manager instance
    """
    manager = Mock()
    manager.current_index = "test_index"
    manager.list_available_indexes.return_value = [
        {
            "name": "test_index",
            "document_count": 100,
            "is_current": True
        }
    ]
    manager.get_index_info.return_value = {
        "exists": True,
        "document_count": 100
    }
    return manager


@pytest.fixture
def mock_s3_client():
    """
    Mock boto3 S3 client.
    
    Returns:
        Mock S3 client with standard methods
    """
    client = Mock()
    client.download_file = Mock()
    client.upload_file = Mock()
    client.list_objects_v2 = Mock(return_value={
        'Contents': [
            {'Key': 'image1.jpg', 'Size': 1024},
            {'Key': 'image2.jpg', 'Size': 2048}
        ]
    })
    return client


@pytest.fixture
def mock_es_client():
    """
    Mock Elasticsearch client.
    
    Returns:
        Mock ES client with standard responses
    """
    es = Mock()
    es.ping.return_value = True
    es.indices.exists.return_value = True
    es.indices.create.return_value = {'acknowledged': True}
    es.index.return_value = {'_id': 'doc_123', 'result': 'created'}
    es.search.return_value = {
        'hits': {
            'hits': [
                {
                    '_id': '1',
                    '_score': 0.95,
                    '_source': {
                        'image_path': '/test/image.jpg',
                        'image_name': 'image.jpg',
                        'metadata': {},
                        'timestamp': '2025-10-02T10:00:00'
                    }
                }
            ]
        }
    }
    es.count.return_value = {'count': 100}
    es.cluster.health.return_value = {'status': 'green'}
    return es


# ==================== Data Fixtures ====================

@pytest.fixture
def sample_features():
    """
    Generate sample feature vectors.
    
    Returns:
        numpy array of 768-dimensional features
    """
    return np.array([0.1, 0.2, 0.3] * 256)  # 768 dims


@pytest.fixture
def sample_metadata():
    """
    Generate sample metadata dictionary.
    
    Returns:
        Dictionary with common metadata fields
    """
    return {
        "category": "test",
        "source": "unittest",
        "quality_score": 0.95
    }


# ==================== FastAPI Test Client Fixtures ====================

@pytest.fixture
def test_client():
    """
    Create FastAPI test client.
    
    Returns:
        TestClient instance for API testing
    """
    from fastapi.testclient import TestClient
    from src.main import app
    return TestClient(app)


# ==================== Cleanup Fixtures ====================

@pytest.fixture(autouse=True)
def cleanup_temp_files(tmp_path):
    """
    Auto-cleanup fixture that runs after each test.
    
    Ensures temporary files are cleaned up after tests.
    """
    yield
    # Cleanup happens automatically with tmp_path, but we can add custom cleanup here if needed


# ==================== Configuration Fixtures ====================

@pytest.fixture
def mock_settings():
    """
    Mock application settings.
    
    Returns:
        Mock Settings object with test values
    """
    settings = Mock()
    settings.elasticsearch_host = "localhost"
    settings.elasticsearch_port = 9200
    settings.elasticsearch_username = "elastic"
    settings.elasticsearch_password = "test_password"
    settings.device = "cpu"
    settings.similarity_threshold = 0.85
    settings.max_results = 10
    settings.allowed_extensions = ['.jpg', '.jpeg', '.png']
    settings.max_upload_size_mb = 10
    settings.max_upload_size_bytes = 10 * 1024 * 1024
    return settings


# ==================== Parametrized Test Data ====================

@pytest.fixture(params=[
    (100, 100, 'red'),
    (200, 200, 'green'),
    (50, 50, 'blue'),
])
def various_images(request, tmp_path):
    """
    Parametrized fixture for testing with different image sizes and colors.
    
    Returns:
        Tuple of (image_path, width, height, color)
    """
    from PIL import Image
    
    width, height, color = request.param
    img_path = tmp_path / f"{color}_{width}x{height}.jpg"
    img = Image.new('RGB', (width, height), color=color)
    img.save(img_path)
    
    return img_path, width, height, color

