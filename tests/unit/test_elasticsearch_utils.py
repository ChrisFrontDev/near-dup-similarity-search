#!/usr/bin/env python3
"""
Unit tests for Elasticsearch utilities module.

Tests vector storage operations including:
- Index creation and management
- Feature storage (single and batch)
- Similarity search
- Error handling
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
import numpy as np
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.elasticsearch_utils import ElasticsearchVectorStore, BatchResult
from src.exceptions import VectorStorageError


class TestElasticsearchVectorStore:
    """Test suite for ElasticsearchVectorStore."""
    
    @pytest.fixture
    def mock_es_client(self):
        """Mock Elasticsearch client."""
        es = Mock()
        es.ping.return_value = True
        es.indices.exists.return_value = False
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
        return es
    
    @pytest.fixture
    def vector_store(self, mock_es_client):
        """Create vector store with mocked ES client."""
        with patch('src.elasticsearch_utils.create_elasticsearch_client', return_value=mock_es_client):
            with patch('src.elasticsearch_utils.verify_elasticsearch_connection'):
                store = ElasticsearchVectorStore(index_name="test_index")
                return store
    
    # ==================== Test Index Creation ====================
    
    def test_create_index_new(self, vector_store):
        """Test creating a new index."""
        vector_store.create_index(feature_dimension=768)
        
        vector_store.es.indices.create.assert_called_once()
        call_args = vector_store.es.indices.create.call_args
        
        # Verify mapping includes features field
        mapping = call_args[1]['body']['mappings']
        assert 'features' in mapping['properties']
        assert mapping['properties']['features']['dims'] == 768
        assert mapping['properties']['features']['similarity'] == 'cosine'
    
    def test_create_index_delete_existing(self, vector_store):
        """Test deleting and recreating index."""
        vector_store.es.indices.exists.return_value = True
        vector_store.create_index(feature_dimension=768, delete_if_exists=True)
        
        vector_store.es.indices.delete.assert_called_once()
        vector_store.es.indices.create.assert_called_once()
    
    def test_create_index_with_hnsw_params(self, vector_store):
        """Test index creation includes HNSW parameters."""
        vector_store.create_index(feature_dimension=768)
        
        call_args = vector_store.es.indices.create.call_args
        mapping = call_args[1]['body']['mappings']
        
        # Verify HNSW configuration
        hnsw_opts = mapping['properties']['features']['index_options']
        assert hnsw_opts['type'] == 'hnsw'
        assert 'm' in hnsw_opts
        assert 'ef_construction' in hnsw_opts
    
    # ==================== Test Adding Features ====================
    
    def test_add_image_features_success(self, vector_store):
        """Test successful feature addition."""
        features = np.array([0.1, 0.2, 0.3] * 256)  # 768-dim
        doc_id = vector_store.add_image_features(
            image_path="/test/image.jpg",
            features=features,
            metadata={"category": "test"}
        )
        
        assert doc_id == "doc_123"
        vector_store.es.index.assert_called_once()
        
        # Verify document structure
        call_args = vector_store.es.index.call_args
        doc = call_args[1]['body']
        assert doc['image_path'] == "/test/image.jpg"
        assert doc['image_name'] == "image.jpg"
        assert len(doc['features']) == 768
        assert doc['metadata']['category'] == "test"
    
    def test_add_image_features_with_refresh(self, vector_store):
        """Test adding features with immediate refresh."""
        features = np.array([0.1] * 768)
        vector_store.add_image_features(
            image_path="/test/image.jpg",
            features=features,
            refresh=True
        )
        
        # Verify refresh parameter was passed
        call_args = vector_store.es.index.call_args
        assert call_args[1]['refresh'] is True
    
    def test_add_image_features_numpy_conversion(self, vector_store):
        """Test numpy array is converted to list."""
        features = np.array([0.1, 0.2, 0.3] * 256)
        vector_store.add_image_features(
            image_path="/test/image.jpg",
            features=features
        )
        
        call_args = vector_store.es.index.call_args
        doc = call_args[1]['body']
        
        # Should be a list, not numpy array
        assert isinstance(doc['features'], list)
    
    # ==================== Test Batch Operations ====================
    
    def test_add_batch_features_success(self, vector_store):
        """Test successful batch feature addition."""
        from elasticsearch.helpers import streaming_bulk
        
        # Mock streaming_bulk to return success for all
        mock_bulk_results = [
            (True, {'index': {'_id': f'doc_{i}'}})
            for i in range(3)
        ]
        
        with patch('src.elasticsearch_utils.streaming_bulk', return_value=mock_bulk_results):
            image_data = [
                (f"/test/image_{i}.jpg", np.array([0.1] * 768), {"index": i})
                for i in range(3)
            ]
            
            results = vector_store.add_batch_features(image_data)
            
            assert len(results) == 3
            assert all(r.success for r in results)
            assert all(r.document_id for r in results)
    
    def test_add_batch_features_partial_failure(self, vector_store):
        """Test batch operation with some failures."""
        # Mock mixed success/failure results
        mock_bulk_results = [
            (True, {'index': {'_id': 'doc_0'}}),
            (False, {'index': {'error': {'type': 'mapper_parsing_exception', 'reason': 'Invalid'}}}),
            (True, {'index': {'_id': 'doc_2'}}),
        ]
        
        with patch('src.elasticsearch_utils.streaming_bulk', return_value=mock_bulk_results):
            image_data = [
                (f"/test/image_{i}.jpg", np.array([0.1] * 768), {})
                for i in range(3)
            ]
            
            results = vector_store.add_batch_features(image_data)
            
            assert len(results) == 3
            assert results[0].success is True
            assert results[1].success is False
            assert results[1].error is not None
            assert results[2].success is True
    
    def test_add_batch_features_empty_list(self, vector_store):
        """Test batch operation with empty list."""
        results = vector_store.add_batch_features([])
        assert results == []
    
    def test_add_batch_features_all_failures(self, vector_store):
        """Test batch operation where all items fail."""
        mock_bulk_results = [
            (False, {'index': {'error': 'Connection error'}})
            for _ in range(3)
        ]
        
        with patch('src.elasticsearch_utils.streaming_bulk', return_value=mock_bulk_results):
            image_data = [
                (f"/test/image_{i}.jpg", np.array([0.1] * 768), {})
                for i in range(3)
            ]
            
            results = vector_store.add_batch_features(image_data)
            
            assert len(results) == 3
            assert all(not r.success for r in results)
    
    # ==================== Test Search ====================
    
    def test_search_similar_basic(self, vector_store):
        """Test basic similarity search."""
        query_features = np.array([0.1] * 768)
        results = vector_store.search_similar(query_features, k=5, min_score=0.7)
        
        assert len(results) == 1
        assert results[0]['id'] == '1'
        assert results[0]['score'] == 0.95
        assert results[0]['image_path'] == '/test/image.jpg'
        
        # Verify KNN query structure
        call_args = vector_store.es.search.call_args
        search_body = call_args[1]['body']
        assert 'knn' in search_body
        assert search_body['knn']['k'] == 5
    
    def test_search_similar_with_exclusion(self, vector_store):
        """Test search with path exclusion."""
        query_features = np.array([0.1] * 768)
        vector_store.search_similar(
            query_features,
            k=5,
            exclude_path="/test/exclude.jpg"
        )
        
        # Verify filter was added
        call_args = vector_store.es.search.call_args
        search_body = call_args[1]['body']
        assert 'filter' in search_body['knn']
        assert 'must_not' in search_body['knn']['filter']['bool']
    
    def test_search_similar_min_score_filtering(self, vector_store):
        """Test that results below min_score are filtered."""
        # Mock results with varying scores
        vector_store.es.search.return_value = {
            'hits': {
                'hits': [
                    {'_id': '1', '_score': 0.95, '_source': {'image_path': '/1.jpg', 'image_name': '1.jpg', 'metadata': {}, 'timestamp': '2025-10-02'}},
                    {'_id': '2', '_score': 0.80, '_source': {'image_path': '/2.jpg', 'image_name': '2.jpg', 'metadata': {}, 'timestamp': '2025-10-02'}},
                    {'_id': '3', '_score': 0.65, '_source': {'image_path': '/3.jpg', 'image_name': '3.jpg', 'metadata': {}, 'timestamp': '2025-10-02'}},
                ]
            }
        }
        
        query_features = np.array([0.1] * 768)
        results = vector_store.search_similar(query_features, k=5, min_score=0.75)
        
        # Only scores >= 0.75 should be returned
        assert len(results) == 2
        assert all(r['score'] >= 0.75 for r in results)
    
    def test_search_similar_dynamic_num_candidates(self, vector_store):
        """Test that num_candidates scales with index size."""
        # Test with different index sizes
        test_cases = [
            (500, 10, 200),    # Small index
            (5000, 10, 500),   # Medium index
            (50000, 10, 1000), # Large index
        ]
        
        for doc_count, k, expected_min_candidates in test_cases:
            vector_store.es.count.return_value = {'count': doc_count}
            query_features = np.array([0.1] * 768)
            vector_store.search_similar(query_features, k=k)
            
            call_args = vector_store.es.search.call_args
            search_body = call_args[1]['body']
            num_candidates = search_body['knn']['num_candidates']
            
            # Should be at least k and scale with index size
            assert num_candidates >= k
            assert num_candidates >= expected_min_candidates
    
    # ==================== Test Index Management ====================
    
    def test_get_document_count(self, vector_store):
        """Test getting document count."""
        count = vector_store.get_document_count()
        assert count == 100
        vector_store.es.count.assert_called_once_with(index="test_index")
    
    def test_index_exists_true(self, vector_store):
        """Test index exists check when true."""
        vector_store.es.indices.exists.return_value = True
        assert vector_store.index_exists() is True
    
    def test_index_exists_false(self, vector_store):
        """Test index exists check when false."""
        vector_store.es.indices.exists.return_value = False
        assert vector_store.index_exists() is False
    
    def test_force_refresh(self, vector_store):
        """Test forcing index refresh."""
        vector_store.force_refresh()
        vector_store.es.indices.refresh.assert_called_once_with(index="test_index")
    
    def test_delete_by_path(self, vector_store):
        """Test deleting documents by path."""
        vector_store.es.delete_by_query.return_value = {'deleted': 5}
        
        deleted = vector_store.delete_by_path("/test/image.jpg")
        
        assert deleted == 5
        vector_store.es.delete_by_query.assert_called_once()
        
        # Verify query structure
        call_args = vector_store.es.delete_by_query.call_args
        query = call_args[1]['body']['query']
        assert 'term' in query
        assert query['term']['image_path'] == "/test/image.jpg"
    
    # ==================== Test Error Handling ====================
    
    def test_search_error_logging(self, vector_store):
        """Test that search errors are logged and re-raised."""
        vector_store.es.search.side_effect = Exception("ES connection failed")
        
        query_features = np.array([0.1] * 768)
        with pytest.raises(Exception, match="ES connection failed"):
            vector_store.search_similar(query_features, k=5)
    
    def test_get_index_info_error_handling(self, vector_store):
        """Test graceful error handling in get_index_info."""
        vector_store.es.indices.stats.side_effect = Exception("Stats error")
        
        info = vector_store.get_index_info()
        
        # Should return error dict instead of raising
        assert 'error' in info
        assert info['exists'] is True  # Still marks as exists if index exists check passed
    
    # ==================== Test Performance Metrics ====================
    
    def test_get_performance_metrics(self, vector_store):
        """Test retrieving performance metrics."""
        mock_node_stats = {
            'nodes': {
                'node1': {
                    'jvm': {'mem': {'heap_used_percent': 60, 'heap_used_in_bytes': 1000000, 'heap_max_in_bytes': 2000000}},
                    'indices': {
                        'search': {'query_time_in_millis': 5000, 'query_total': 100},
                        'indexing': {'index_time_in_millis': 3000, 'index_total': 500}
                    },
                    'fs': {'total': {'available_in_bytes': 10000000, 'used_in_bytes': 5000000}}
                }
            }
        }
        
        vector_store.es.nodes.stats.return_value = mock_node_stats
        vector_store.es.cluster.stats.return_value = {}
        vector_store.es.cluster.health.return_value = {'status': 'green'}
        
        metrics = vector_store.get_performance_metrics()
        
        assert 'cluster_health' in metrics
        assert 'memory' in metrics
        assert 'indices' in metrics
        assert 'performance_recommendations' in metrics


class TestBatchResult:
    """Test BatchResult dataclass."""
    
    def test_batch_result_success(self):
        """Test successful batch result."""
        result = BatchResult(
            document_id="doc_123",
            success=True,
            image_path="/test/image.jpg"
        )
        
        assert result.success is True
        assert result.document_id == "doc_123"
        assert result.image_path == "/test/image.jpg"
        assert result.error is None
    
    def test_batch_result_failure(self):
        """Test failed batch result."""
        result = BatchResult(
            document_id=None,
            success=False,
            image_path="/test/image.jpg",
            error="Mapping error",
            error_type="mapper_parsing_exception"
        )
        
        assert result.success is False
        assert result.document_id is None
        assert result.error == "Mapping error"
        assert result.error_type == "mapper_parsing_exception"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

