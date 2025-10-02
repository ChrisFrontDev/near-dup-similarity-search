"""
Custom exception hierarchy for the similarity search application.

This module defines domain-specific exceptions that provide better error handling
and clearer error messages for different failure scenarios.
"""


class SimilaritySearchError(Exception):
    """Base exception for all similarity search errors."""
    
    def __init__(self, message: str, details: dict = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


class ConfigurationError(SimilaritySearchError):
    """Raised when there's a configuration problem."""
    pass


class IndexError(SimilaritySearchError):
    """Base exception for index-related errors."""
    pass


class IndexNotFoundError(IndexError):
    """Raised when the requested index doesn't exist."""
    pass


class IndexCreationError(IndexError):
    """Raised when index creation fails."""
    pass


class IndexSwitchError(IndexError):
    """Raised when switching indexes fails."""
    pass


class ModelError(SimilaritySearchError):
    """Base exception for model-related errors."""
    pass


class ModelLoadError(ModelError):
    """Raised when a model fails to load."""
    pass


class FeatureExtractionError(ModelError):
    """Raised when feature extraction fails."""
    pass


class SearchError(SimilaritySearchError):
    """Base exception for search-related errors."""
    pass


class VectorSearchError(SearchError):
    """Raised when vector search operation fails."""
    pass


class DuplicateDetectionError(SearchError):
    """Raised when duplicate detection fails."""
    pass


class StorageError(SimilaritySearchError):
    """Base exception for storage-related errors."""
    pass


class ImageStorageError(StorageError):
    """Raised when image storage fails."""
    pass


class VectorStorageError(StorageError):
    """Raised when storing vectors to database fails."""
    pass


class ValidationError(SimilaritySearchError):
    """Base exception for validation errors."""
    pass


class FileValidationError(ValidationError):
    """Raised when file validation fails."""
    pass


class PathValidationError(ValidationError):
    """Raised when path validation fails."""
    pass


class DatabaseError(SimilaritySearchError):
    """Base exception for database-related errors."""
    pass


class ConnectionError(DatabaseError):
    """Raised when database connection fails."""
    pass


class QueryError(DatabaseError):
    """Raised when a database query fails."""
    pass


# Error code mappings for API responses
ERROR_CODES = {
    ConfigurationError: 500,
    IndexNotFoundError: 404,
    IndexCreationError: 500,
    IndexSwitchError: 500,
    ModelLoadError: 503,
    FeatureExtractionError: 422,
    VectorSearchError: 500,
    DuplicateDetectionError: 500,
    ImageStorageError: 500,
    VectorStorageError: 500,
    FileValidationError: 400,
    PathValidationError: 400,
    ConnectionError: 503,
    QueryError: 500,
}


def get_http_status_code(exception: Exception) -> int:
    """
    Get the appropriate HTTP status code for an exception.
    
    Args:
        exception: The exception to map
        
    Returns:
        HTTP status code (default: 500)
    """
    return ERROR_CODES.get(type(exception), 500)


