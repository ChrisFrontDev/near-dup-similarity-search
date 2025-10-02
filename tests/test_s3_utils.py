"""
Unit tests for S3 utilities.
Tests S3 URL validation, parsing, and download functionality.
"""

import pytest
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import tempfile

from src.s3_utils import (
    is_s3_url,
    _parse_s3_url,
    extract_s3_metadata,
    get_s3_client,
    download_from_s3
)


class TestS3URLValidation:
    """Test S3 URL format validation."""
    
    def test_valid_s3_protocol(self):
        """Test valid s3:// protocol URLs."""
        assert is_s3_url("s3://bucket/key.jpg") == True
        assert is_s3_url("s3://my-bucket/path/to/image.png") == True
        assert is_s3_url("s3://bucket-name/deep/nested/path/file.webp") == True
    
    def test_valid_https_url(self):
        """Test valid HTTPS S3 URLs."""
        assert is_s3_url("https://bucket.s3.amazonaws.com/key.jpg") == True
        assert is_s3_url("https://my-bucket.s3.us-west-2.amazonaws.com/file.png") == True
        assert is_s3_url("https://bucket.s3-us-east-1.amazonaws.com/image.jpg") == True
    
    def test_invalid_http_url(self):
        """Test that regular HTTP URLs are rejected."""
        assert is_s3_url("http://example.com/image.jpg") == False
        assert is_s3_url("https://example.com/image.jpg") == False
        assert is_s3_url("https://www.google.com/image.jpg") == False
    
    def test_malicious_url(self):
        """Test that malicious URLs designed to bypass validation are rejected."""
        assert is_s3_url("https://s3.evil.com/key.jpg") == False
        assert is_s3_url("https://evil-s3.amazonaws.com.fake.com/file.jpg") == False
        assert is_s3_url("https://notreallys3.com/file.jpg") == False
    
    def test_empty_and_none(self):
        """Test empty strings and edge cases."""
        assert is_s3_url("") == False
        assert is_s3_url(None) == False
        assert is_s3_url("   ") == False
    
    def test_other_protocols(self):
        """Test that other protocols are rejected."""
        assert is_s3_url("ftp://bucket/key.jpg") == False
        assert is_s3_url("file:///local/path/image.jpg") == False


class TestS3URLParsing:
    """Test S3 URL parsing into bucket and key components."""
    
    def test_parse_s3_protocol_simple(self):
        """Test parsing simple s3:// URLs."""
        bucket, key = _parse_s3_url("s3://my-bucket/file.jpg")
        assert bucket == "my-bucket"
        assert key == "file.jpg"
    
    def test_parse_s3_protocol_nested(self):
        """Test parsing s3:// URLs with nested paths."""
        bucket, key = _parse_s3_url("s3://my-bucket/path/to/file.jpg")
        assert bucket == "my-bucket"
        assert key == "path/to/file.jpg"
    
    def test_parse_https_bucket_subdomain(self):
        """Test parsing HTTPS URLs with bucket as subdomain."""
        bucket, key = _parse_s3_url("https://my-bucket.s3.amazonaws.com/file.jpg")
        assert bucket == "my-bucket"
        assert key == "file.jpg"
    
    def test_parse_https_bucket_subdomain_nested(self):
        """Test parsing HTTPS URLs with nested paths."""
        bucket, key = _parse_s3_url("https://my-bucket.s3.amazonaws.com/path/to/file.jpg")
        assert bucket == "my-bucket"
        assert key == "path/to/file.jpg"
    
    def test_parse_https_with_region(self):
        """Test parsing HTTPS URLs with region specified."""
        bucket, key = _parse_s3_url("https://my-bucket.s3.us-west-2.amazonaws.com/file.jpg")
        assert bucket == "my-bucket"
        assert key == "file.jpg"
    
    def test_parse_invalid_url_raises(self):
        """Test that invalid URLs raise ValueError."""
        with pytest.raises(ValueError, match="Invalid S3 URL format"):
            _parse_s3_url("https://example.com/file.jpg")
        
        # Note: http:// URLs won't even get to _parse_s3_url in practice 
        # because is_s3_url() would reject them first, but we can still test it
        with pytest.raises(ValueError, match="Invalid S3 URL format"):
            _parse_s3_url("http://notans3url.com/file.jpg")
    
    def test_parse_missing_bucket_raises(self):
        """Test that URLs missing bucket/key raise ValueError."""
        with pytest.raises(ValueError, match="Could not parse bucket and key"):
            _parse_s3_url("s3:///file.jpg")  # Missing bucket
    
    def test_parse_missing_key_raises(self):
        """Test that URLs missing key raise ValueError."""
        with pytest.raises(ValueError, match="Could not parse bucket and key"):
            _parse_s3_url("s3://bucket/")  # Missing key


class TestExtractS3Metadata:
    """Test S3 metadata extraction."""
    
    def test_extract_metadata_s3_protocol(self):
        """Test metadata extraction from s3:// URLs."""
        metadata = extract_s3_metadata("s3://my-bucket/path/to/image.jpg")
        
        assert metadata["bucket"] == "my-bucket"
        assert metadata["key"] == "path/to/image.jpg"
        assert metadata["filename"] == "image.jpg"
        assert metadata["s3_url"] == "s3://my-bucket/path/to/image.jpg"
    
    def test_extract_metadata_https(self):
        """Test metadata extraction from HTTPS URLs."""
        metadata = extract_s3_metadata("https://my-bucket.s3.amazonaws.com/image.png")
        
        assert metadata["bucket"] == "my-bucket"
        assert metadata["key"] == "image.png"
        assert metadata["filename"] == "image.png"
        assert metadata["s3_url"] == "https://my-bucket.s3.amazonaws.com/image.png"
    
    def test_extract_metadata_nested_path(self):
        """Test metadata extraction with deeply nested paths."""
        metadata = extract_s3_metadata("s3://bucket/a/b/c/d/file.webp")
        
        assert metadata["bucket"] == "bucket"
        assert metadata["key"] == "a/b/c/d/file.webp"
        assert metadata["filename"] == "file.webp"


class TestS3ClientCreation:
    """Test S3 client initialization and caching."""
    
    def test_get_s3_client_creates_client(self):
        """Test that get_s3_client creates a boto3 client."""
        # Reset the cache
        from src import s3_utils
        s3_utils._s3_clients = {}
        
        with patch('boto3.client') as mock_client:
            mock_s3 = Mock()
            mock_client.return_value = mock_s3
            
            client = get_s3_client()
            
            assert mock_client.called
            assert client == mock_s3
    
    def test_get_s3_client_caches_by_region(self):
        """Test that clients are cached per region."""
        # Reset the cache
        from src import s3_utils
        s3_utils._s3_clients = {}
        
        with patch('boto3.client') as mock_client:
            mock_s3_1 = Mock()
            mock_s3_2 = Mock()
            mock_client.side_effect = [mock_s3_1, mock_s3_2]
            
            # First call for us-east-1
            client1 = get_s3_client(region='us-east-1')
            # Second call for us-east-1 (should use cache)
            client1_cached = get_s3_client(region='us-east-1')
            # Third call for us-west-2 (should create new client)
            client2 = get_s3_client(region='us-west-2')
            
            assert client1 == client1_cached  # Same client from cache
            assert client1 != client2  # Different client for different region
            assert mock_client.call_count == 2  # Only 2 clients created


@patch('src.s3_utils.get_s3_client')
class TestS3Download:
    """Test S3 download functionality with mocked boto3."""
    
    def test_download_success(self, mock_get_client):
        """Test successful S3 download."""
        # Setup mock S3 client
        mock_s3 = Mock()
        mock_s3.head_object.return_value = {
            'ContentLength': 1024 * 1024,  # 1MB
            'ContentType': 'image/jpeg'
        }
        mock_get_client.return_value = mock_s3
        
        # Create a temporary file that will be "downloaded"
        with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp:
            tmp.write(b'fake image data')
            temp_path = Path(tmp.name)
        
        try:
            # Mock the download_file to actually create the file
            def mock_download(bucket, key, local_path):
                with open(local_path, 'wb') as f:
                    f.write(b'fake image data')
            
            mock_s3.download_file.side_effect = mock_download
            
            # Test download
            result_path = download_from_s3("s3://bucket/image.jpg", local_path=temp_path)
            
            assert result_path.exists()
            assert result_path.stat().st_size > 0
            assert mock_s3.head_object.called
            assert mock_s3.download_file.called
        finally:
            # Cleanup
            if temp_path.exists():
                temp_path.unlink()
    
    def test_file_too_large(self, mock_get_client):
        """Test that files exceeding size limit are rejected."""
        mock_s3 = Mock()
        mock_s3.head_object.return_value = {
            'ContentLength': 100 * 1024 * 1024,  # 100MB
            'ContentType': 'image/jpeg'
        }
        mock_get_client.return_value = mock_s3
        
        with pytest.raises(ValueError, match="File too large"):
            download_from_s3("s3://bucket/large.jpg", max_size_mb=50)
    
    def test_invalid_content_type(self, mock_get_client):
        """Test that non-image content types are rejected."""
        mock_s3 = Mock()
        mock_s3.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'application/pdf'  # Not an image!
        }
        mock_get_client.return_value = mock_s3
        
        with pytest.raises(ValueError, match="Invalid content type"):
            download_from_s3("s3://bucket/document.pdf", validate_content_type=True)
    
    def test_content_type_validation_skippable(self, mock_get_client):
        """Test that content type validation can be disabled."""
        mock_s3 = Mock()
        mock_s3.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'application/pdf'
        }
        mock_get_client.return_value = mock_s3
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
            temp_path = Path(tmp.name)
        
        try:
            def mock_download(bucket, key, local_path):
                with open(local_path, 'wb') as f:
                    f.write(b'fake pdf data')
            
            mock_s3.download_file.side_effect = mock_download
            
            # Should not raise when validation is disabled
            result_path = download_from_s3(
                "s3://bucket/document.pdf",
                local_path=temp_path,
                validate_content_type=False
            )
            
            assert result_path.exists()
        finally:
            if temp_path.exists():
                temp_path.unlink()
    
    def test_file_not_found(self, mock_get_client):
        """Test handling of non-existent S3 objects."""
        from botocore.exceptions import ClientError
        
        mock_s3 = Mock()
        mock_s3.head_object.side_effect = ClientError(
            {'Error': {'Code': '404', 'Message': 'Not Found'}},
            'HeadObject'
        )
        mock_get_client.return_value = mock_s3
        
        with pytest.raises(ValueError, match="S3 object not found"):
            download_from_s3("s3://bucket/missing.jpg")
    
    def test_permission_denied(self, mock_get_client):
        """Test handling of S3 permission errors."""
        from botocore.exceptions import ClientError
        
        mock_s3 = Mock()
        mock_s3.head_object.return_value = {
            'ContentLength': 1024,
            'ContentType': 'image/jpeg'
        }
        mock_s3.download_file.side_effect = ClientError(
            {'Error': {'Code': '403', 'Message': 'Forbidden'}},
            'GetObject'
        )
        mock_get_client.return_value = mock_s3
        
        with pytest.raises(PermissionError, match="Access denied"):
            download_from_s3("s3://bucket/forbidden.jpg")
    
    def test_uses_settings_for_max_size(self, mock_get_client):
        """Test that max size defaults to settings value."""
        mock_s3 = Mock()
        mock_s3.head_object.return_value = {
            'ContentLength': 15 * 1024 * 1024,  # 15MB
            'ContentType': 'image/jpeg'
        }
        mock_get_client.return_value = mock_s3
        
        # Should fail if settings default is 10MB
        with pytest.raises(ValueError, match="File too large"):
            # Not specifying max_size_mb, so it should use settings (10MB default)
            download_from_s3("s3://bucket/medium.jpg")


class TestS3Integration:
    """Integration-style tests for S3 utilities."""
    
    def test_parse_and_extract_consistency(self):
        """Test that parsing and metadata extraction are consistent."""
        test_url = "s3://my-bucket/path/to/file.jpg"
        
        bucket, key = _parse_s3_url(test_url)
        metadata = extract_s3_metadata(test_url)
        
        assert bucket == metadata["bucket"]
        assert key == metadata["key"]
    
    def test_various_url_formats(self):
        """Test that various valid URL formats work correctly."""
        test_cases = [
            ("s3://bucket/file.jpg", "bucket", "file.jpg"),
            ("s3://bucket-name/path/file.png", "bucket-name", "path/file.png"),
            ("https://bucket.s3.amazonaws.com/file.jpg", "bucket", "file.jpg"),
            ("https://bucket.s3.us-west-2.amazonaws.com/path/file.jpg", "bucket", "path/file.jpg"),
        ]
        
        for url, expected_bucket, expected_key in test_cases:
            bucket, key = _parse_s3_url(url)
            assert bucket == expected_bucket, f"Failed for URL: {url}"
            assert key == expected_key, f"Failed for URL: {url}"


if __name__ == '__main__':
    pytest.main([__file__, '-v'])

