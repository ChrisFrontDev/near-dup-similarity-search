"""
Elasticsearch client factory for consistent client creation.

This module provides a centralized way to create Elasticsearch clients
with consistent configuration across the application.
"""

import logging
from typing import Optional
from elasticsearch import Elasticsearch

from .config import settings

logger = logging.getLogger(__name__)


def create_elasticsearch_client(
    host: Optional[str] = None,
    port: Optional[int] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    max_connections: Optional[int] = None,
    timeout: Optional[int] = None
) -> Elasticsearch:
    """
    Create an Elasticsearch client with consistent configuration.
    
    Args:
        host: Elasticsearch host (defaults to settings)
        port: Elasticsearch port (defaults to settings)
        username: Authentication username (defaults to settings)
        password: Authentication password (defaults to settings)
        max_connections: Max connection pool size (defaults to settings)
        timeout: Request timeout in seconds (defaults to settings)
        
    Returns:
        Configured Elasticsearch client
        
    Raises:
        ConnectionError: If connection to Elasticsearch fails
    """
    # Use provided values or fall back to settings
    es_host = host or settings.elasticsearch_host
    es_port = port or settings.elasticsearch_port
    es_username = username or settings.elasticsearch_username
    es_password = password or settings.elasticsearch_password
    es_max_connections = max_connections or settings.elasticsearch_max_connections
    es_timeout = timeout or settings.elasticsearch_timeout
    
    # Build connection URL WITHOUT credentials (pass separately for security)
    es_url = f"http://{es_host}:{es_port}"
    
    # Create client with optimized settings
    # SECURITY: Pass credentials via basic_auth parameter instead of URL
    # This prevents passwords from appearing in logs, stack traces, etc.
    client = Elasticsearch(
        [es_url],
        basic_auth=(es_username, es_password) if (es_username and es_password) else None,
        verify_certs=False,
        ssl_show_warn=False,
        # Connection pool settings
        maxsize=es_max_connections,
        max_retries=3,
        retry_on_timeout=True,
        timeout=es_timeout,
        # Performance optimizations
        http_compress=True,
        sniff_on_start=False,
        sniff_on_connection_fail=False,
        sniff_timeout=0.1
    )
    
    logger.info(
        "Elasticsearch client created",
        extra={
            "host": es_host,
            "port": es_port,
            "max_connections": es_max_connections,
            "timeout": es_timeout
        }
    )
    
    return client


def verify_elasticsearch_connection(client: Elasticsearch) -> bool:
    """
    Verify that the Elasticsearch client can connect.
    
    Args:
        client: The Elasticsearch client to verify
        
    Returns:
        True if connection is successful
        
    Raises:
        ConnectionError: If connection fails
    """
    try:
        health = client.cluster.health()
        logger.info(
            "Elasticsearch connection verified",
            extra={
                "cluster_status": health.get("status", "unknown"),
                "cluster_name": health.get("cluster_name", "unknown"),
                "number_of_nodes": health.get("number_of_nodes", 0)
            }
        )
        return True
    except Exception as e:
        logger.error(
            "Elasticsearch connection failed",
            extra={"error": str(e)}
        )
        raise ConnectionError(f"Could not connect to Elasticsearch: {str(e)}")


