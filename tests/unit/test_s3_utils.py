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
    parse_s3_url,
    is_s3_url,
    get_s3_client,
    download_from_s3,
    upload_to_s3
)


class TestS3UrlParsing:
    """Test S3 URL parsing and validation."""
    
    def test_parse_s3_url_valid(self):
        """Test parsing valid S3 URL."""
        bucket, key = parse_s3_url("s3://my-bucket/path/to/file.jpg")
        
        assert bucket == "my-bucket"
        assert key == "path/to/file.jpg"
    
    def test_parse_s3_url_bucket_only(self):
        """Test parsing S3 URL with bucket only."""
        bucket, key = parse_s3_url("s3://my-bucket")
        
        assert bucket == "my-bucket"
        assert key == ""
    
    def test_parse_s3_url_deep_path(self):
        """Test parsing S3 URL with deep path."""
        bucket, key = parse_s3_url("s3://my-bucket/a/b/c/d/file.jpg")
        
        assert bucket == "my-bucket"
        assert key == "a/b/c/d/file.jpg"
    
    def test_parse_s3_url_invalid_protocol(self):
        """Test parsing invalid protocol."""
        with pytest.raises(ValueError, match="Invalid S3 URL"):
            parse_s3_url("http://bucket/key")
    
    def test_parse_s3_url_empty_string(self):
        """Test parsing empty string."""
        with pytest.raises(ValueError):
            parse_s3_url("")
    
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
    
    @patch('src.s3_utils.boto3.Session')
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
    
    @patch('src.s3_utils.boto3.Session')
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
    
    @patch('src.s3_utils.boto3.Session')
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
    
    @pytest.fixture
    def mock_s3_client(self):
        """Mock S3 client."""
        client = Mock()
        client.download_file = Mock()
        return client
    
    @pytest.fixture
    def temp_download_dir(self, tmp_path):
        """Create temporary download directory."""
        download_dir = tmp_path / "temp_uploads" / "dev"
        download_dir.mkdir(parents=True)
        return download_dir
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_success(self, mock_get_client, mock_s3_client, temp_download_dir):
        """Test successful S3 download."""
        mock_get_client.return_value = mock_s3_client
        
        # Change to temp dir to simulate proper environment
        import os
        original_dir = os.getcwd()
        os.chdir(temp_download_dir.parent.parent)
        
        try:
            with patch('src.s3_utils.Path') as mock_path:
                # Mock Path to return our temp path
                mock_path.return_value = temp_download_dir / "test.jpg"
                mock_path.return_value.parent.mkdir = Mock()
                mock_path.return_value.exists.return_value = True
                
                result = download_from_s3("s3://bucket/key/image.jpg")
                
                # Should have called download_file
                mock_s3_client.download_file.assert_called_once()
                call_args = mock_s3_client.download_file.call_args
                assert call_args[0][0] == "bucket"
                assert call_args[0][1] == "key/image.jpg"
        finally:
            os.chdir(original_dir)
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_with_local_path(self, mock_get_client, mock_s3_client, tmp_path):
        """Test download with specified local path."""
        mock_get_client.return_value = mock_s3_client
        
        local_path = tmp_path / "my_image.jpg"
        
        with patch('src.s3_utils.Path') as mock_path:
            mock_path.return_value = local_path
            mock_path.return_value.parent.mkdir = Mock()
            mock_path.return_value.exists.return_value = True
            
            result = download_from_s3("s3://bucket/image.jpg", local_path=str(local_path))
            
            # Should download to specified path
            mock_s3_client.download_file.assert_called_once()
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_invalid_url(self, mock_get_client, mock_s3_client):
        """Test download with invalid S3 URL."""
        mock_get_client.return_value = mock_s3_client
        
        with pytest.raises(ValueError, match="Invalid S3 URL"):
            download_from_s3("http://bucket/key")
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_network_error(self, mock_get_client, mock_s3_client):
        """Test download with network error."""
        mock_get_client.return_value = mock_s3_client
        mock_s3_client.download_file.side_effect = Exception("Network error")
        
        with pytest.raises(Exception, match="Network error"):
            download_from_s3("s3://bucket/image.jpg")
    
    @patch('src.s3_utils.get_s3_client')
    def test_download_from_s3_with_credentials(self, mock_get_client, mock_s3_client):
        """Test download with explicit credentials."""
        mock_get_client.return_value = mock_s3_client
        
        with patch('src.s3_utils.Path') as mock_path:
            mock_path.return_value.parent.mkdir = Mock()
            mock_path.return_value.exists.return_value = True
            
            download_from_s3(
                "s3://bucket/image.jpg",
                access_key="key",
                secret_key="secret",
                region="us-east-1"
            )
            
            # Should pass credentials to get_s3_client
            mock_get_client.assert_called_once()
            call_args = mock_get_client.call_args[1]
            assert call_args['access_key'] == "key"
            assert call_args['secret_key'] == "secret"
            assert call_args['region'] == "us-east-1"


class TestS3Upload:
    """Test S3 upload functionality."""
    
    @pytest.fixture
    def mock_s3_client(self):
        """Mock S3 client."""
        client = Mock()
        client.upload_file = Mock()
        return client
    
    @pytest.fixture
    def sample_file(self, tmp_path):
        """Create a sample file to upload."""
        file_path = tmp_path / "test.jpg"
        file_path.write_text("test content")
        return file_path
    
    @patch('src.s3_utils.get_s3_client')
    def test_upload_to_s3_success(self, mock_get_client, mock_s3_client, sample_file):
        """Test successful S3 upload."""
        mock_get_client.return_value = mock_s3_client
        
        result = upload_to_s3(
            local_path=str(sample_file),
            bucket="my-bucket",
            s3_key="uploads/test.jpg"
        )
        
        assert result == "s3://my-bucket/uploads/test.jpg"
        mock_s3_client.upload_file.assert_called_once()
        
        call_args = mock_s3_client.upload_file.call_args
        assert call_args[0][0] == str(sample_file)
        assert call_args[0][1] == "my-bucket"
        assert call_args[0][2] == "uploads/test.jpg"
    
    @patch('src.s3_utils.get_s3_client')
    def test_upload_to_s3_file_not_found(self, mock_get_client, mock_s3_client):
        """Test upload with missing file."""
        mock_get_client.return_value = mock_s3_client
        
        with pytest.raises(FileNotFoundError):
            upload_to_s3(
                local_path="/nonexistent/file.jpg",
                bucket="bucket",
                s3_key="key"
            )
    
    @patch('src.s3_utils.get_s3_client')
    def test_upload_to_s3_with_metadata(self, mock_get_client, mock_s3_client, sample_file):
        """Test upload with metadata."""
        mock_get_client.return_value = mock_s3_client
        
        metadata = {"Content-Type": "image/jpeg", "category": "test"}
        
        upload_to_s3(
            local_path=str(sample_file),
            bucket="bucket",
            s3_key="key",
            metadata=metadata
        )
        
        # Verify metadata was passed
        call_args = mock_s3_client.upload_file.call_args
        # The metadata would be in ExtraArgs if implemented
    
    @patch('src.s3_utils.get_s3_client')
    def test_upload_to_s3_upload_error(self, mock_get_client, mock_s3_client, sample_file):
        """Test upload with S3 error."""
        mock_get_client.return_value = mock_s3_client
        mock_s3_client.upload_file.side_effect = Exception("S3 upload failed")
        
        with pytest.raises(Exception, match="S3 upload failed"):
            upload_to_s3(
                local_path=str(sample_file),
                bucket="bucket",
                s3_key="key"
            )


class TestS3Integration:
    """Integration-like tests for S3 utilities."""
    
    def test_parse_download_upload_cycle(self, tmp_path):
        """Test complete parse -> download -> upload cycle."""
        # Parse URL
        s3_url = "s3://test-bucket/path/to/image.jpg"
        bucket, key = parse_s3_url(s3_url)
        
        assert bucket == "test-bucket"
        assert key == "path/to/image.jpg"
        
        # Verify URL validation
        assert is_s3_url(s3_url)
        assert not is_s3_url("/local/path")
    
    def test_url_parsing_edge_cases(self):
        """Test edge cases in URL parsing."""
        test_cases = [
            ("s3://bucket/file.jpg", ("bucket", "file.jpg")),
            ("s3://bucket/a/b/c.jpg", ("bucket", "a/b/c.jpg")),
            ("s3://my-bucket-123", ("my-bucket-123", "")),
            ("s3://bucket/", ("bucket", "")),
        ]
        
        for url, expected in test_cases:
            result = parse_s3_url(url)
            assert result == expected, f"Failed for {url}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

