#!/usr/bin/env python3
"""
Example tests demonstrating Dependency Injection benefits.

Shows how DI makes testing cleaner and easier compared to global state.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock, MagicMock

from src.main import app, get_search_engine, get_index_manager
from src.similarity_search import SimilaritySearchEngine
from src.elasticsearch_index_manager import ESIndexManager


class TestDependencyInjection:
    """Test suite demonstrating DI benefits."""
    
    def setup_method(self):
        """Clean up dependency overrides before each test."""
        app.dependency_overrides.clear()
    
    def teardown_method(self):
        """Clean up dependency overrides after each test."""
        app.dependency_overrides.clear()
    
    def test_search_endpoint_with_mock_engine(self):
        """
        Test /search endpoint with a mock search engine.
        
        Benefits of DI:
        - No global state pollution
        - Easy to inject mocks
        - Test isolation guaranteed
        """
        # Create mock engine
        mock_engine = Mock(spec=SimilaritySearchEngine)
        mock_engine.search_similar.return_value = [
            {
                "id": "test123",
                "image_path": "/test/image.jpg",
                "score": 0.95,
                "metadata": {},
                "image_name": "test.jpg",
                "timestamp": "2024-01-01T00:00:00"
            }
        ]
        
        # Mock vector_store properly
        mock_vector_store = Mock()
        mock_vector_store.index_name = "test_index"
        mock_vector_store.es.ping.return_value = True
        mock_engine.vector_store = mock_vector_store
        
        mock_engine.get_stats.return_value = {"dataset_size": 100}
        
        # Inject mock engine via DI
        app.dependency_overrides[get_search_engine] = lambda: mock_engine
        
        # Test the endpoint
        client = TestClient(app)
        
        # Create test image file
        from io import BytesIO
        from PIL import Image
        
        img = Image.new('RGB', (100, 100), color='red')
        img_bytes = BytesIO()
        img.save(img_bytes, format='JPEG')
        img_bytes.seek(0)
        
        response = client.post(
            "/search",
            files={"file": ("test.jpg", img_bytes, "image/jpeg")},
            data={"k": 5, "min_score": 0.7}
        )
        
        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert "results" in data
        assert data["results_count"] >= 0
        
        # Verify mock was called
        assert mock_engine.search_similar.called
    
    def test_upload_endpoint_with_mock_engine(self):
        """Test /upload endpoint with mock engine."""
        mock_engine = Mock(spec=SimilaritySearchEngine)
        mock_engine.add_image.return_value = "doc_123"  # Simulate successful upload
        
        app.dependency_overrides[get_search_engine] = lambda: mock_engine
        
        client = TestClient(app)
        
        # Create test image
        from io import BytesIO
        from PIL import Image
        
        img = Image.new('RGB', (100, 100), color='blue')
        img_bytes = BytesIO()
        img.save(img_bytes, format='JPEG')
        img_bytes.seek(0)
        
        response = client.post(
            "/upload",
            files={"file": ("test_upload.jpg", img_bytes, "image/jpeg")},
            data={"category": "test", "check_for_duplicates": "false"}
        )
        
        # Verify response
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Image uploaded and indexed successfully"
        assert data["image_id"] == "doc_123"
    
    def test_service_unavailable_when_engine_not_initialized(self):
        """
        Test that endpoints return 503 when engine not initialized.
        
        Benefits of DI:
        - Centralized error handling in get_search_engine()
        - No need to check in every endpoint
        - Consistent error responses
        """
        # Override to simulate uninitialized engine
        def uninitialized_engine():
            from fastapi import HTTPException
            raise HTTPException(status_code=503, detail="Not initialized")
        
        app.dependency_overrides[get_search_engine] = uninitialized_engine
        
        client = TestClient(app)
        
        response = client.get("/stats")
        assert response.status_code == 503
        assert "Not initialized" in response.json()["detail"]
    
    def test_multiple_endpoints_same_mock(self):
        """
        Test multiple endpoints sharing the same mock.
        
        Benefits of DI:
        - One override affects all endpoints
        - Easy to test consistent behavior
        - No need to reset globals between tests
        """
        mock_engine = Mock(spec=SimilaritySearchEngine)
        mock_engine.get_stats.return_value = {
            "engine_type": "ES_HNSW",
            "dataset_size": 500
        }
        mock_engine.clear_cache.return_value = None
        
        app.dependency_overrides[get_search_engine] = lambda: mock_engine
        
        client = TestClient(app)
        
        # Test /stats
        response = client.get("/stats")
        assert response.status_code == 200
        assert response.json()["stats"]["dataset_size"] == 500
        
        # Test /clear-cache
        response = client.post("/clear-cache")
        assert response.status_code == 200
        assert response.json()["status"] == "success"
        
        # Verify both endpoints used the same mock
        assert mock_engine.get_stats.called
        assert mock_engine.clear_cache.called
    
    def test_index_manager_dependency(self):
        """Test index manager dependency injection."""
        mock_manager = Mock(spec=ESIndexManager)
        mock_manager.list_available_indexes.return_value = [
            {"name": "test_index", "document_count": 100}
        ]
        
        app.dependency_overrides[get_index_manager] = lambda: mock_manager
        
        client = TestClient(app)
        
        response = client.get("/indexes")
        assert response.status_code == 200
        data = response.json()
        assert "indexes" in data
        assert len(data["indexes"]) > 0


class TestComparisonWithoutDI:
    """
    Example showing how testing would look WITHOUT DI (for comparison).
    
    This demonstrates why DI is better!
    """
    
    def test_without_di_requires_global_manipulation(self):
        """
        WITHOUT DI: You'd need to manipulate globals.
        
        Problems:
        - Pollutes global state
        - Hard to clean up
        - Tests can interfere with each other
        - Not thread-safe
        """
        # This is what you'd have to do WITHOUT DI:
        # from src import main
        # original_engine = main.search_engine
        # try:
        #     main.search_engine = MockEngine()
        #     # ... run tests ...
        # finally:
        #     main.search_engine = original_engine
        
        # With DI, it's much cleaner:
        mock_engine = Mock(spec=SimilaritySearchEngine)
        mock_engine.get_stats.return_value = {"dataset_size": 100}
        
        app.dependency_overrides[get_search_engine] = lambda: mock_engine
        client = TestClient(app)
        
        response = client.get("/stats")
        assert response.status_code == 200
        
        # Clean up is automatic!
        app.dependency_overrides.clear()


def test_dependency_composition():
    """
    Example of composed dependencies.
    
    Shows how get_healthy_search_engine depends on get_search_engine.
    """
    mock_engine = Mock(spec=SimilaritySearchEngine)
    
    # Mock vector_store properly
    mock_vector_store = Mock()
    mock_vector_store.es.ping.return_value = True
    mock_vector_store.index_name = "test"
    mock_engine.vector_store = mock_vector_store
    
    mock_engine.search_similar.return_value = []
    mock_engine.get_stats.return_value = {"dataset_size": 0}
    
    # Override base dependency
    app.dependency_overrides[get_search_engine] = lambda: mock_engine
    
    # get_healthy_search_engine will use our override
    client = TestClient(app)
    
    from io import BytesIO
    from PIL import Image
    
    img = Image.new('RGB', (50, 50), color='green')
    img_bytes = BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    
    # /search uses get_healthy_search_engine (which depends on get_search_engine)
    response = client.post(
        "/search",
        files={"file": ("test.jpg", img_bytes, "image/jpeg")},
        data={"k": 5}
    )
    
    assert response.status_code == 200
    
    # Clean up
    app.dependency_overrides.clear()


if __name__ == "__main__":
    """
    Run tests with: pytest tests/test_dependency_injection.py -v
    
    Key Takeaways:
    1. DI makes testing 10x easier
    2. No global state manipulation needed
    3. Tests are isolated and thread-safe
    4. Mocks are easy to inject
    5. Cleanup is automatic with app.dependency_overrides.clear()
    """
    pytest.main([__file__, "-v"])

