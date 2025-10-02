#!/usr/bin/env python3
"""
Unit tests for S3 utilities module.

Tests S3 operations including:
- URL parsing and validation
- S3 client creation
- File downloads
- Error handling
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.s3_utils import (
    _parse_s3_url,
    is_s3_url,
    get_s3_client,
    download_from_s3
)


class TestS3UrlParsing:
    """Test S3 URL parsing and validation."""
    
    def test__parse_s3_url_valid(self):
        """Test parsing valid S3 URL."""
        bucket, key = _parse_s3_url("s3://my-bucket/path/to/file.jpg")
        
        assert bucket == "my-bucket"
        assert key == "path/to/file.jpg"
    
    def test__parse_s3_url_bucket_only(self):
        """Test parsing S3 URL with bucket only - should raise ValueError."""
        with pytest.raises(ValueError, match="Could not parse bucket and key"):
            _parse_s3_url("s3://my-bucket")
    
    def test__parse_s3_url_deep_path(self):
        """Test parsing S3 URL with deep path."""
        bucket, key = _parse_s3_url("s3://my-bucket/a/b/c/d/file.jpg")
        
        assert bucket == "my-bucket"
        assert key == "a/b/c/d/file.jpg"
    
    def test__parse_s3_url_invalid_protocol(self):
        """Test parsing invalid protocol."""
        with pytest.raises(ValueError, match="Invalid S3 URL"):
            _parse_s3_url("http://bucket/key")
    
    def test__parse_s3_url_empty_string(self):
        """Test parsing empty string."""
        with pytest.raises(ValueError):
            _parse_s3_url("")
    
    def test_is_s3_url_valid(self):
        """Test validating valid S3 URLs."""
        assert is_s3_url("s3://bucket/key") is True
        assert is_s3_url("s3://my-bucket-123/path/file.jpg") is True
    
    def test_is_s3_url_invalid(self):
        """Test validating invalid URLs."""
        assert is_s3_url("http://bucket/key") is False
        assert is_s3_url("/local/path") is False
        assert is_s3_url("bucket/key") is False
        assert is_s3_url("") is False


class TestS3Client:
    """Test S3 client creation."""
    
    @patch('boto3.Session')
    def test_get_s3_client_default(self, mock_session):
        """Test getting S3 client with defaults."""
        mock_client = Mock()
        mock_session.return_value.client.return_value = mock_client
        
        from src.config import settings
        with patch.object(settings, 'aws_access_key_id', 'test_key'):
            with patch.object(settings, 'aws_secret_access_key', 'test_secret'):
                client = get_s3_client()
        
        # Should create session with credentials
        mock_session.assert_called_once()
        assert client == mock_client
    
    @patch('boto3.Session')
    def test_get_s3_client_with_credentials(self, mock_session):
        """Test getting S3 client with explicit credentials."""
        mock_client = Mock()
        mock_session.return_value.client.return_value = mock_client
        
        client = get_s3_client(
            access_key="custom_key",
            secret_key="custom_secret",
            region="us-west-2"
        )
        
        # Should use provided credentials
        session_call_args = mock_session.call_args
        assert session_call_args[1]['aws_access_key_id'] == "custom_key"
        assert session_call_args[1]['aws_secret_access_key'] == "custom_secret"
        assert session_call_args[1]['region_name'] == "us-west-2"
    
    @patch('boto3.Session')
    def test_get_s3_client_region_override(self, mock_session):
        """Test S3 client with region override."""
        mock_client = Mock()
        mock_session.return_value.client.return_value = mock_client
        
        from src.config import settings
        with patch.object(settings, 'aws_access_key_id', 'test_key'):
            with patch.object(settings, 'aws_secret_access_key', 'test_secret'):
                client = get_s3_client(region="eu-west-1")
        
        # Should use specified region
        session_call_args = mock_session.call_args
        assert session_call_args[1]['region_name'] == "eu-west-1"


class TestS3Download:
    """Test S3 download functionality."""
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_success(self, mock_get_client, tmp_path):
        """Test successful S3 download."""
        mock_s3_client = Mock()
        mock_get_client.return_value = mock_s3_client
        
        # Mock head_object response
        mock_s3_client.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'image/jpeg'
        }
        
        # Use real file for local_path
        local_path = tmp_path / "downloaded_image.jpg"
        
        # Mock download_file to create the file
        def create_file(bucket, key, path):
            Path(path).write_bytes(b"x" * 1024)
        mock_s3_client.download_file.side_effect = create_file
        
        result = download_from_s3("s3://bucket/key/image.jpg", local_path=local_path)
        
        # Should have called download_file
        mock_s3_client.download_file.assert_called_once()
        call_args = mock_s3_client.download_file.call_args[0]
        assert call_args[0] == "bucket"
        assert call_args[1] == "key/image.jpg"
        assert result.exists()
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_with_local_path(self, mock_get_client, tmp_path):
        """Test download with specified local path."""
        mock_s3_client = Mock()
        mock_get_client.return_value = mock_s3_client
        
        # Mock head_object response
        mock_s3_client.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'image/jpeg'
        }
        
        local_path = tmp_path / "my_image.jpg"
        
        # Mock download_file to create the file
        def create_file(*args):
            local_path.write_bytes(b"x" * 1024)
        mock_s3_client.download_file.side_effect = create_file
        
        result = download_from_s3("s3://bucket/image.jpg", local_path=local_path)
        
        # Should download to specified path
        mock_s3_client.download_file.assert_called_once()
        assert result == local_path
        assert local_path.exists()
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_invalid_url(self, mock_get_client):
        """Test download with invalid S3 URL."""
        mock_s3_client = Mock()
        mock_get_client.return_value = mock_s3_client
        
        with pytest.raises(ValueError, match="Invalid S3 URL"):
            download_from_s3("http://bucket/key")
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_network_error(self, mock_get_client):
        """Test download with network error."""
        mock_s3_client = Mock()
        mock_get_client.return_value = mock_s3_client
        
        # Mock head_object to succeed but download_file to fail
        mock_s3_client.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'image/jpeg'
        }
        mock_s3_client.download_file.side_effect = Exception("Network error")
        
        with pytest.raises(Exception):
            download_from_s3("s3://bucket/image.jpg")
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_with_timeout_config(self, mock_get_client, tmp_path):
        """Test download passes timeout configuration."""
        mock_s3_client = Mock()
        mock_get_client.return_value = mock_s3_client
        
        # Mock head_object response
        mock_s3_client.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'image/jpeg'
        }
        
        # Use real file for local_path
        local_path = tmp_path / "timeout_test.jpg"
        
        # Mock download_file to create the file
        def create_file(bucket, key, path):
            Path(path).write_bytes(b"x" * 1024)
        mock_s3_client.download_file.side_effect = create_file
        
        download_from_s3("s3://bucket/image.jpg", local_path=local_path, timeout=600)
        
        # Should pass timeout to get_s3_client
        mock_get_client.assert_called_once()
        call_kwargs = mock_get_client.call_args[1]
        assert call_kwargs.get('read_timeout') == 600


class TestS3Integration:
    """Integration-like tests for S3 utilities."""
    
    def test_parse_and_validate_cycle(self):
        """Test URL parsing and validation."""
        # Parse URL
        s3_url = "s3://test-bucket/path/to/image.jpg"
        bucket, key = _parse_s3_url(s3_url)
        
        assert bucket == "test-bucket"
        assert key == "path/to/image.jpg"
        
        # Verify URL validation
        assert is_s3_url(s3_url)
        assert not is_s3_url("/local/path")
    
    def test_url_parsing_edge_cases(self):
        """Test edge cases in URL parsing."""
        # Valid cases
        valid_cases = [
            ("s3://bucket/file.jpg", ("bucket", "file.jpg")),
            ("s3://bucket/a/b/c.jpg", ("bucket", "a/b/c.jpg")),
        ]
        
        for url, expected in valid_cases:
            result = _parse_s3_url(url)
            assert result == expected, f"Failed for {url}"
        
        # Invalid cases (missing key)
        invalid_cases = [
            "s3://my-bucket-123",
            "s3://bucket/",
        ]
        
        for url in invalid_cases:
            with pytest.raises(ValueError, match="Could not parse bucket and key"):
                _parse_s3_url(url)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

