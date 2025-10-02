"""
S3 utilities for downloading images and handling S3 paths.
For production use with AWS S3 or S3-compatible storage.
"""

import logging
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# S3 client singleton for reuse across requests
_s3_client = None

def get_s3_client():
    """Get or create S3 client with proper configuration."""
    global _s3_client
    if _s3_client is None:
        try:
            import boto3
            from botocore.config import Config
            
            # Configure with timeouts and retries
            config = Config(
                connect_timeout=10,
                read_timeout=30,
                retries={'max_attempts': 3, 'mode': 'standard'}
            )
            _s3_client = boto3.client('s3', config=config)
            logger.info("S3 client initialized with timeout config")
        except ImportError:
            raise ImportError(
                "boto3 is required for S3 support. Install with: pip install boto3"
            )
    return _s3_client


def is_s3_url(path: str) -> bool:
    """Check if path is an S3 URL."""
    if not path:
        return False
    
    # s3:// protocol
    if path.startswith('s3://'):
        return True
    
    # HTTPS S3 URLs
    if path.startswith('https://'):
        # Must contain s3.amazonaws.com or bucket.s3.amazonaws.com
        return '.s3.amazonaws.com' in path or '.s3-' in path
    
    return False


def download_from_s3(s3_url: str, local_path: Optional[Path] = None, max_size_mb: int = 50) -> Path:
    """
    Download image from S3 to local temporary file.
    
    Args:
        s3_url: S3 URL (e.g., s3://bucket/path/to/image.jpg or https://...)
        local_path: Optional local path to save to. If None, uses temp file.
        max_size_mb: Maximum file size in MB (default: 50MB)
        
    Returns:
        Path to downloaded local file
        
    Raises:
        ValueError: If file is too large or URL is invalid
        Exception: If download fails
        
    Example:
        >>> local_file = download_from_s3("s3://my-bucket/images/photo.jpg")
        >>> # Use local_file for feature extraction
        >>> local_file.unlink()  # Clean up when done
    """
    try:
        from botocore.exceptions import ClientError
    except ImportError:
        raise ImportError(
            "boto3 is required for S3 support. Install with: pip install boto3"
        )
    
    # Parse S3 URL
    if s3_url.startswith('s3://'):
        # s3://bucket/path/to/file
        parsed = urlparse(s3_url)
        bucket = parsed.netloc
        key = parsed.path.lstrip('/')
    elif 's3.amazonaws.com' in s3_url or 's3.' in s3_url:
        # https://bucket.s3.amazonaws.com/path/to/file
        # or https://s3.region.amazonaws.com/bucket/path/to/file
        parsed = urlparse(s3_url)
        path_parts = parsed.path.lstrip('/').split('/', 1)
        
        if 's3.amazonaws.com' in parsed.netloc:
            # bucket.s3.amazonaws.com format
            bucket = parsed.netloc.split('.')[0]
            key = parsed.path.lstrip('/')
        else:
            # s3.region.amazonaws.com/bucket/key format
            bucket = path_parts[0] if len(path_parts) > 0 else ''
            key = path_parts[1] if len(path_parts) > 1 else ''
    else:
        raise ValueError(f"Invalid S3 URL format: {s3_url}")
    
    if not bucket or not key:
        raise ValueError(f"Could not parse bucket and key from S3 URL: {s3_url}")
    
    # Create local path if not provided
    if local_path is None:
        # Use temp file with same extension
        suffix = Path(key).suffix or '.jpg'
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        local_path = Path(temp_file.name)
        temp_file.close()
    
    # Download from S3 with size validation
    try:
        s3_client = get_s3_client()
        
        # Check file size before downloading
        try:
            head_response = s3_client.head_object(Bucket=bucket, Key=key)
            file_size_bytes = head_response['ContentLength']
            file_size_mb = file_size_bytes / (1024 * 1024)
            
            if file_size_mb > max_size_mb:
                raise ValueError(
                    f"File too large: {file_size_mb:.2f}MB exceeds limit of {max_size_mb}MB"
                )
            
            logger.info(
                f"S3 file size validated",
                extra={
                    "bucket": bucket,
                    "key": key,
                    "size_mb": f"{file_size_mb:.2f}"
                }
            )
        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                raise ValueError(f"S3 object not found: {s3_url}")
            raise
        
        logger.info(
            f"Downloading from S3",
            extra={
                "bucket": bucket,
                "key": key,
                "local_path": str(local_path),
                "size_mb": f"{file_size_mb:.2f}"
            }
        )
        
        s3_client.download_file(bucket, key, str(local_path))
        
        # Validate downloaded file
        actual_size = local_path.stat().st_size
        if actual_size == 0:
            raise ValueError("Downloaded file is empty")
        
        logger.info(
            f"Successfully downloaded from S3",
            extra={
                "s3_url": s3_url,
                "local_path": str(local_path),
                "size_bytes": actual_size
            }
        )
        
        return local_path
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        logger.error(
            f"S3 download failed",
            extra={
                "s3_url": s3_url,
                "error_code": error_code,
                "error": str(e)
            }
        )
        
        if error_code == '403':
            raise PermissionError(f"Access denied to S3 object: {s3_url}")
        elif error_code == 'NoSuchBucket':
            raise ValueError(f"S3 bucket does not exist: {bucket}")
        else:
            raise Exception(f"S3 download failed ({error_code}): {e}")
    except ValueError:
        raise  # Re-raise validation errors
    except Exception as e:
        logger.error(
            f"Unexpected error during S3 download",
            extra={
                "s3_url": s3_url,
                "error": str(e)
            }
        )
        raise


def extract_s3_metadata(s3_url: str) -> dict:
    """
    Extract metadata from S3 URL.
    
    Args:
        s3_url: S3 URL
        
    Returns:
        Dictionary with bucket, key, filename
    """
    parsed = urlparse(s3_url)
    
    if s3_url.startswith('s3://'):
        bucket = parsed.netloc
        key = parsed.path.lstrip('/')
    else:
        # HTTPS URL
        bucket = parsed.netloc.split('.')[0]
        key = parsed.path.lstrip('/')
    
    filename = Path(key).name
    
    return {
        "bucket": bucket,
        "key": key,
        "filename": filename,
        "s3_url": s3_url
    }

