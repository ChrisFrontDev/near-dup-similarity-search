"""
S3 utilities for downloading images and handling S3 paths.
For production use with AWS S3 or S3-compatible storage.
"""

import logging
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# S3 client cache for reuse across requests (supports multiple regions)
_s3_clients = {}

def get_s3_client(
    region: Optional[str] = None, 
    access_key: Optional[str] = None, 
    secret_key: Optional[str] = None,
    connect_timeout: int = 10,
    read_timeout: int = 300,
    max_retries: int = 3
):
    """
    Get or create S3 client with proper configuration and timeout settings.
    
    Args:
        region: AWS region (if None, uses default from settings)
        access_key: AWS access key ID (if None, uses settings)
        secret_key: AWS secret access key (if None, uses settings)
        connect_timeout: Connection timeout in seconds (default: 10)
        read_timeout: Read/download timeout in seconds (default: 300 = 5 min)
        max_retries: Maximum number of retry attempts (default: 3)
        
    Returns:
        Configured boto3 S3 client
        
    Note:
        Credentials are passed directly to boto3, NOT via environment variables.
        This prevents credential leakage and ensures thread safety.
        
        Timeout Configuration:
        - connect_timeout: How long to wait for initial connection
        - read_timeout: How long to wait for data transfer (important for large files)
        - max_retries: Number of retry attempts on transient failures
    """
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        raise ImportError(
            "boto3 is required for S3 support. Install with: pip install boto3"
        )
    
    # Load settings for defaults
    try:
        from .config import settings
        region = region or settings.aws_default_region
        access_key = access_key or settings.aws_access_key_id
        secret_key = secret_key or settings.aws_secret_access_key
        # Try to get timeout settings from config if available
        if hasattr(settings, 's3_download_timeout'):
            read_timeout = settings.s3_download_timeout
        if hasattr(settings, 's3_max_retries'):
            max_retries = settings.s3_max_retries
    except:
        region = region or 'us-east-1'  # Fallback
    
    # Create cache key (don't include credentials in key for security)
    # Include timeout params in cache key to allow different configurations
    cache_key = f"{region or 'default'}_{connect_timeout}_{read_timeout}_{max_retries}"
    
    if cache_key not in _s3_clients:
        # Configure with timeouts and retries
        config = Config(
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
            retries={'max_attempts': max_retries, 'mode': 'adaptive'}
        )
        
        # Create session with explicit credentials (NOT environment variables)
        session = boto3.Session(
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region
        )
        
        _s3_clients[cache_key] = session.client('s3', config=config)
        logger.info(
            "S3 client initialized",
            extra={
                "region": region,
                "credentials_provided": bool(access_key and secret_key),
                "connect_timeout": connect_timeout,
                "read_timeout": read_timeout,
                "max_retries": max_retries
            }
        )
    
    return _s3_clients[cache_key]


def is_s3_url(path: str) -> bool:
    """Check if path is an S3 URL."""
    if not path or not isinstance(path, str):
        return False
    
    # s3:// protocol
    if path.startswith('s3://'):
        return True
    
    # HTTPS S3 URLs
    if path.startswith('https://'):
        # Must contain s3.amazonaws.com or bucket.s3.amazonaws.com or bucket.s3.region.amazonaws.com
        return '.s3.amazonaws.com' in path or '.s3-' in path or '.s3.' in path
    
    return False


def _parse_s3_url(s3_url: str) -> Tuple[str, str]:
    """
    Parse S3 URL into bucket and key components.
    
    Args:
        s3_url: S3 URL in s3:// or https:// format
        
    Returns:
        Tuple of (bucket, key)
        
    Raises:
        ValueError: If URL format is invalid or missing components
        
    Example:
        >>> bucket, key = _parse_s3_url("s3://my-bucket/path/to/file.jpg")
        >>> print(bucket, key)
        'my-bucket' 'path/to/file.jpg'
    """
    parsed = urlparse(s3_url)
    
    if s3_url.startswith('s3://'):
        # s3://bucket/path/to/file
        bucket = parsed.netloc
        key = parsed.path.lstrip('/')
    elif 'amazonaws.com' in parsed.netloc and 's3' in parsed.netloc:
        # HTTPS S3 URLs - various formats:
        # - https://bucket.s3.amazonaws.com/path/to/file
        # - https://bucket.s3.region.amazonaws.com/path/to/file
        # - https://bucket.s3-region.amazonaws.com/path/to/file
        # - https://s3.region.amazonaws.com/bucket/path/to/file
        
        hostname_parts = parsed.netloc.split('.')
        
        # Check if bucket is in hostname (bucket.s3.*.amazonaws.com)
        if hostname_parts[0] != 's3':
            # Bucket is first part of hostname
            bucket = hostname_parts[0]
            key = parsed.path.lstrip('/')
        else:
            # Bucket is in path (s3.region.amazonaws.com/bucket/key)
            path_parts = parsed.path.lstrip('/').split('/', 1)
            bucket = path_parts[0] if len(path_parts) > 0 else ''
            key = path_parts[1] if len(path_parts) > 1 else ''
    else:
        raise ValueError(f"Invalid S3 URL format: {s3_url}")
    
    if not bucket or not key:
        raise ValueError(f"Could not parse bucket and key from S3 URL: {s3_url}")
    
    return bucket, key


def download_from_s3(
    s3_url: str, 
    local_path: Optional[Path] = None, 
    max_size_mb: Optional[int] = None,
    region: Optional[str] = None,
    validate_content_type: bool = True,
    timeout: int = 300
) -> Path:
    """
    Download image from S3 to local temporary file with timeout protection.
    
    Args:
        s3_url: S3 URL (e.g., s3://bucket/path/to/image.jpg or https://...)
        local_path: Optional local path to save to. If None, uses temp file.
        max_size_mb: Maximum file size in MB (if None, uses settings default)
        region: AWS region (if None, uses settings default)
        validate_content_type: Whether to validate Content-Type from S3 metadata
        timeout: Download timeout in seconds (default: 300 = 5 minutes)
        
    Returns:
        Path to downloaded local file
        
    Raises:
        ValueError: If file is too large, invalid content type, or URL is invalid
        PermissionError: If access is denied to S3 object
        TimeoutError: If download exceeds timeout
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
    
    # Get max size from settings if not provided
    if max_size_mb is None:
        try:
            from .config import settings
            max_size_mb = settings.max_upload_size_mb
        except:
            max_size_mb = 50  # Fallback
    
    # Parse S3 URL using helper function
    bucket, key = _parse_s3_url(s3_url)
    
    # Create local path if not provided
    if local_path is None:
        # Use temp file with same extension
        suffix = Path(key).suffix or '.jpg'
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        local_path = Path(temp_file.name)
        temp_file.close()
    
    # Download from S3 with size validation and timeout
    try:
        s3_client = get_s3_client(region=region, read_timeout=timeout)
        
        # Check file size and content type before downloading
        try:
            head_response = s3_client.head_object(Bucket=bucket, Key=key)
            file_size_bytes = head_response['ContentLength']
            file_size_mb = file_size_bytes / (1024 * 1024)
            content_type = head_response.get('ContentType', '')
            
            # Validate file size
            if file_size_mb > max_size_mb:
                raise ValueError(
                    f"File too large: {file_size_mb:.2f}MB exceeds limit of {max_size_mb}MB"
                )
            
            # Validate content type if requested
            if validate_content_type and content_type:
                valid_types = ['image/jpeg', 'image/png', 'image/bmp', 'image/tiff', 'image/webp', 'image/gif']
                if not any(ct in content_type.lower() for ct in valid_types):
                    logger.warning(
                        f"S3 file has unexpected content type",
                        extra={"bucket": bucket, "key": key, "content_type": content_type}
                    )
                    raise ValueError(
                        f"Invalid content type: {content_type}. Expected image file."
                    )
            
            logger.info(
                f"S3 file validated",
                extra={
                    "bucket": bucket,
                    "key": key,
                    "size_mb": f"{file_size_mb:.2f}",
                    "content_type": content_type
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
        
    Raises:
        ValueError: If URL format is invalid
    """
    # Use helper function for consistent parsing
    bucket, key = _parse_s3_url(s3_url)
    filename = Path(key).name
    
    return {
        "bucket": bucket,
        "key": key,
        "filename": filename,
        "s3_url": s3_url
    }


def generate_presigned_url(
    s3_url: str,
    expiration: int = 3600,
    region: Optional[str] = None
) -> str:
    """
    Generate a pre-signed URL for an S3 object.
    
    Pre-signed URLs grant temporary access to private S3 objects without requiring
    AWS credentials. Perfect for serving images to web frontends.
    
    Args:
        s3_url: S3 URL (e.g., s3://bucket/path/image.jpg)
        expiration: URL expiration time in seconds (default: 3600 = 1 hour)
        region: AWS region (if None, uses default from settings)
        
    Returns:
        Pre-signed HTTP(S) URL that can be used to access the object
        
    Raises:
        ValueError: If S3 URL format is invalid
        Exception: If boto3 is not installed or S3 access fails
        
    Example:
        >>> url = generate_presigned_url('s3://my-bucket/images/photo.jpg', expiration=7200)
        >>> # Returns: https://my-bucket.s3.amazonaws.com/images/photo.jpg?X-Amz-Signature=...
    """
    try:
        import boto3
    except ImportError:
        raise ImportError(
            "boto3 is required for S3 support. Install with: pip install boto3"
        )
    
    from .config import settings
    
    # Parse S3 URL
    bucket, key = _parse_s3_url(s3_url)
    
    # Use provided region or default from settings
    region = region or settings.aws_default_region
    
    # Get S3 client
    s3_client = get_s3_client(region=region)
    
    try:
        # Generate pre-signed URL
        presigned_url = s3_client.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': bucket,
                'Key': key
            },
            ExpiresIn=expiration
        )
        
        logger.debug(
            f"Generated pre-signed URL for {s3_url} (expires in {expiration}s)"
        )
        
        return presigned_url
        
    except Exception as e:
        logger.error(
            f"Failed to generate pre-signed URL for {s3_url}: {e}",
            exc_info=True
        )
        raise Exception(f"Failed to generate pre-signed URL: {str(e)}")

