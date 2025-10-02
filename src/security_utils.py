"""
Security utilities for file validation and sanitization.
Handles filename sanitization, path validation, and file upload validation.
"""

import logging
import re
import secrets
import os
from pathlib import Path
from typing import Dict, Any

from fastapi import UploadFile, HTTPException

from .config import settings

logger = logging.getLogger(__name__)


async def validate_uploaded_file(file: UploadFile, purpose: str = "upload") -> bytes:
    """
    Validate uploaded file for size and type.
    
    Args:
        file: The uploaded file
        purpose: Purpose of the upload (for error messages)
        
    Returns:
        File content as bytes
        
    Raises:
        HTTPException: If validation fails
    """
    # Read file content
    file_content = await file.read()
    file_size = len(file_content)
    
    # Validate file size
    max_size = settings.max_upload_size_bytes
    if file_size > max_size:
        raise HTTPException(
            status_code=413, 
            detail=f"File too large. Maximum size is {settings.max_upload_size_mb}MB, got {file_size / (1024*1024):.1f}MB"
        )
    
    if file_size == 0:
        raise HTTPException(status_code=400, detail="Empty file uploaded")
    
    # Validate file type by extension
    file_ext = Path(file.filename).suffix.lower()
    allowed_extensions = set(settings.allowed_extensions)
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid file type. Allowed types: {', '.join(settings.allowed_extensions)}"
        )
    
    logger.debug(f"Validated {purpose} file: {file.filename} ({file_size} bytes)")
    return file_content


def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename to prevent directory traversal attacks.
    Uses hybrid approach: preserves original name when possible, adds random suffix only when needed.
    
    Args:
        filename: Original filename from user input
        
    Returns:
        Safe filename without path components
    """
    # Remove any directory components (handles both / and \)
    filename = os.path.basename(filename)
    
    # Remove path traversal attempts
    filename = filename.replace('..', '').replace('/', '').replace('\\', '')
    
    # Remove potentially dangerous characters, keep only alphanumeric, dots, dashes, underscores
    filename = re.sub(r'[^a-zA-Z0-9._-]', '_', filename)
    
    # Extract name and extension
    name_without_ext = filename.rsplit('.', 1)[0] if '.' in filename else filename
    ext = filename.rsplit('.', 1)[1] if '.' in filename else 'jpg'
    
    # Check for Windows reserved names (case-insensitive)
    windows_reserved = ['CON', 'PRN', 'AUX', 'NUL', 'COM1', 'COM2', 'COM3', 'COM4', 
                       'COM5', 'COM6', 'COM7', 'COM8', 'COM9', 'LPT1', 'LPT2', 
                       'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9']
    
    if name_without_ext.upper() in windows_reserved:
        # Preserve original name with random suffix to avoid Windows reserved names
        random_suffix = secrets.token_hex(4)
        filename = f"{name_without_ext}_{random_suffix}.{ext}"
        logger.debug(f"Windows reserved name detected, renamed to: {filename}")
    
    # Ensure filename is not empty and doesn't start with a dot (hidden files)
    if not filename or filename.startswith('.') or len(name_without_ext) < 1:
        # Generate a secure random filename with preserved extension
        random_token = secrets.token_hex(8)
        filename = f"upload_{random_token}.{ext}"
        logger.debug(f"Invalid filename, generated random: {filename}")
    
    # Limit filename length to prevent issues (255 chars is typical filesystem limit)
    if len(filename) > 255:
        # Keep extension, truncate name, add random suffix to prevent collisions
        random_suffix = secrets.token_hex(4)
        name_parts = filename.rsplit('.', 1)
        if len(name_parts) == 2:
            max_name_len = 255 - len(name_parts[1]) - len(random_suffix) - 2  # Account for dots and underscore
            filename = name_parts[0][:max_name_len] + '_' + random_suffix + '.' + name_parts[1]
            logger.debug(f"Filename too long, truncated to: {filename}")
        else:
            filename = filename[:255]
    
    logger.debug(f"Sanitized filename: {filename}")
    return filename


def safe_static_url(image_path) -> str:
    """
    Generate safe static URL with path validation.
    Ensures paths are within allowed directories before exposing.
    
    For S3 URLs, generates pre-signed URLs that grant temporary access.
    
    Args:
        image_path: Path to the image file or S3 URL (can be str or Path)
        
    Returns:
        Safe static URL, pre-signed S3 URL, or error path
    """
    try:
        # Convert to string for checking (handles both str and Path inputs)
        image_path_str = str(image_path)
        if image_path_str.startswith('s3://'):
            # Generate pre-signed URL for S3 objects (1 hour expiration)
            try:
                from .s3_utils import generate_presigned_url
                presigned_url = generate_presigned_url(
                    s3_url=image_path_str,
                    expiration=3600  # 1 hour
                )
                logger.debug(f"Generated pre-signed URL for {image_path_str}")
                return presigned_url
            except Exception as e:
                logger.error(f"Failed to generate pre-signed URL for {image_path_str}: {e}")
                # Fallback to error marker if pre-signed URL generation fails
                return f"/error/s3_access_failed"
        
        # Define allowed directories (resolved to absolute paths)
        allowed_dirs = {
            'dataset': Path('dataset').resolve(),
            'temp_uploads': Path('temp_uploads').resolve()
        }
        
        # Resolve the image path to absolute path
        try:
            resolved_path = Path(image_path).resolve()
        except Exception as e:
            logger.warning(f"Could not resolve path {image_path}: {e}")
            return f"/error/invalid_path"
        
        # Check if resolved path is within any allowed directory
        for dir_name, allowed_dir in allowed_dirs.items():
            try:
                # This will raise ValueError if path is not relative to allowed_dir
                relative = resolved_path.relative_to(allowed_dir)
                
                # Path is within allowed directory - generate safe URL
                # Use path relative to project root
                try:
                    rel_to_cwd = resolved_path.relative_to(Path.cwd())
                    return f"/{rel_to_cwd}"
                except ValueError:
                    # Fallback to just filename
                    return f"/dataset/{resolved_path.name}"
                        
            except ValueError:
                # Path is not relative to this allowed directory, try next
                continue
        
        # Path not in any allowed directory - security issue!
        logger.warning(f"Security: Path outside allowed directories: {image_path}")
        return f"/error/unauthorized_path"
        
    except Exception as e:
        logger.error(f"Error generating safe static URL for {image_path}: {e}")
        return f"/error/path_error"


def extract_image_metadata(file_path: Path) -> Dict[str, Any]:
    """
    Extract metadata from image file for quality scoring.
    
    Args:
        file_path: Path to the image file
        
    Returns:
        Dictionary with image metadata
    """
    metadata = {}
    
    try:
        # Get file size
        metadata['file_size'] = os.path.getsize(file_path)
        
        # Get file format from extension
        metadata['format'] = file_path.suffix.lower().replace('.', '')
        
        # Get image dimensions if Pillow is available
        try:
            from PIL import Image
            
            with Image.open(file_path) as img:
                metadata['width'] = img.width
                metadata['height'] = img.height
                
                # Get additional image metadata
                if hasattr(img, 'format'):
                    metadata['format'] = img.format.lower()
                
                # Calculate aspect ratio
                if img.width and img.height:
                    metadata['aspect_ratio'] = round(img.width / img.height, 2)
                    
        except ImportError:
            logger.debug("Pillow not available, skipping image dimensions extraction")
        except Exception as e:
            logger.warning(f"Could not extract image dimensions: {e}")
    
    except Exception as e:
        logger.warning(f"Could not extract file metadata: {e}")
    
    return metadata

