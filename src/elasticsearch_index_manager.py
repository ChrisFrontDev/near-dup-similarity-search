"""
Elasticsearch Index Management System for managing multiple Elasticsearch indexes.

This module is ELASTICSEARCH-SPECIFIC and would need to be replaced if switching to another vector DB.
"""

import logging
from typing import List, Dict, Any, Optional
from pathlib import Path
import json
from datetime import datetime

from .elasticsearch_utils import ElasticsearchVectorStore
from .config import settings

logger = logging.getLogger(__name__)

class ESIndexManager:
    """
    Elasticsearch-specific manager for switching between and managing multiple indexes.
    
    Note: This class is tightly coupled to Elasticsearch's API and would need to be
    rewritten for other vector databases (Pinecone, Weaviate, Milvus, etc.)
    """
    
    def __init__(self, 
                 host: str = None,
                 port: int = None,
                 username: str = None,
                 password: str = None):
        """Initialize index manager."""
        self.host = host or settings.elasticsearch_host
        self.port = port or settings.elasticsearch_port
        self.username = username or settings.elasticsearch_username
        self.password = password or settings.elasticsearch_password
        
        # Create Elasticsearch client for cluster-wide management operations
        self.es = self._create_es_client()
        
        self.current_index = None
        self.config_file = Path("config/index_config.json")
        self.load_config()
    
    def _create_es_client(self):
        """Create and return Elasticsearch client."""
        from elasticsearch import Elasticsearch
        
        # Build connection URL
        if self.username and self.password:
            es_url = f"http://{self.username}:{self.password}@{self.host}:{self.port}"
        else:
            es_url = f"http://{self.host}:{self.port}"
        
        es = Elasticsearch(
            [es_url],
            verify_certs=False,
            ssl_show_warn=False,
            maxsize=50,
            max_retries=3,
            retry_on_timeout=True,
            timeout=45
        )
        
        logger.info(f"Connected to Elasticsearch at {self.host}:{self.port}")
        return es
    
    def load_config(self):
        """Load index configuration from file."""
        if self.config_file.exists():
            with open(self.config_file, 'r') as f:
                config = json.load(f)
                self.current_index = config.get('current_index')
                logger.info(f"Loaded config: current index = {self.current_index}")
        else:
            logger.info("No config file found, will create new one")
    
    def save_config(self):
        """Save current configuration to file."""
        config = {
            'current_index': self.current_index,
            'last_updated': datetime.now().isoformat()
        }
        with open(self.config_file, 'w') as f:
            json.dump(config, f, indent=2)
        logger.info(f"Saved config with current index: {self.current_index}")
    
    def list_available_indexes(self, pattern: str = "*") -> List[Dict[str, Any]]:
        """
        List all available indexes matching pattern.
        
        Args:
            pattern: Elasticsearch index pattern (default: * for all indexes)
            
        Returns:
            List of index information dictionaries (excludes system indexes starting with '.')
        """
        try:
            # Get all indexes matching pattern
            indexes_response = self.es.cat.indices(
                index=pattern, 
                format="json",
                h="index,docs.count,store.size,health,status"
            )
            
            if not indexes_response:
                logger.info("No indexes found matching pattern")
                return []
            
            # Get detailed info for each index
            detailed_indexes = []
            for idx_info in indexes_response:
                index_name = idx_info['index']
                
                # Skip system indexes (starting with '.')
                if index_name.startswith('.'):
                    continue
                
                try:
                    # Get mapping info to determine feature dimension
                    mapping = self.es.indices.get_mapping(index=index_name)
                    features_mapping = mapping[index_name]['mappings']['properties'].get('features', {})
                    feature_dim = features_mapping.get('dims', 'unknown')
                    
                    # Get index settings
                    settings_response = self.es.indices.get_settings(index=index_name)
                    creation_date = settings_response[index_name]['settings']['index'].get('creation_date')
                    
                    detailed_info = {
                        'name': index_name,
                        'document_count': int(idx_info['docs.count']) if idx_info['docs.count'] else 0,
                        'size': idx_info['store.size'],
                        'health': idx_info['health'],
                        'status': idx_info['status'],
                        'feature_dimension': feature_dim,
                        'creation_date': creation_date,
                        'is_current': index_name == self.current_index
                    }
                    detailed_indexes.append(detailed_info)
                    
                except Exception as e:
                    logger.warning(f"Could not get details for index {index_name}: {e}")
                    # Add basic info even if detailed info fails
                    detailed_indexes.append({
                        'name': index_name,
                        'document_count': int(idx_info['docs.count']) if idx_info['docs.count'] else 0,
                        'size': idx_info['store.size'],
                        'health': idx_info['health'],
                        'status': idx_info['status'],
                        'feature_dimension': 'unknown',
                        'creation_date': None,
                        'is_current': index_name == self.current_index
                    })
            
            # Sort by name
            detailed_indexes.sort(key=lambda x: x['name'])
            return detailed_indexes
            
        except Exception as e:
            logger.error(f"Error listing indexes: {e}")
            return []
    
    def switch_to_index(self, index_name: str) -> bool:
        """
        Switch to using the specified index.
        
        Args:
            index_name: Name of the index to switch to
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Check if index exists
            if not self.es.indices.exists(index=index_name):
                logger.error(f"Index {index_name} does not exist")
                return False
            
            # Update current index
            old_index = self.current_index
            self.current_index = index_name
            self.save_config()
            
            logger.info(f"Switched from '{old_index}' to '{index_name}'")
            return True
            
        except Exception as e:
            logger.error(f"Error switching to index {index_name}: {e}")
            return False
    
    def create_new_index(self, 
                        index_name: str, 
                        feature_dimension: int,
                        description: str = None,
                        delete_if_exists: bool = False) -> bool:
        """
        Create a new index with specified configuration.
        
        Args:
            index_name: Name for the new index
            feature_dimension: Dimension of feature vectors
            description: Optional description for the index
            delete_if_exists: Whether to delete if already exists
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Create vector store with new index name
            new_store = ElasticsearchVectorStore(
                index_name=index_name,
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password
            )
            
            # Create the index
            new_store.create_index(
                feature_dimension=feature_dimension,
                delete_if_exists=delete_if_exists
            )
            
            # Add metadata about the index
            if description:
                # Store description in a special document
                metadata_doc = {
                    "type": "index_metadata",
                    "description": description,
                    "feature_dimension": feature_dimension,
                    "created_at": datetime.now().isoformat()
                }
                new_store.es.index(
                    index=index_name,
                    id="metadata",
                    body=metadata_doc
                )
            
            logger.info(f"Created new index: {index_name} (dim: {feature_dimension})")
            return True
            
        except Exception as e:
            logger.error(f"Error creating index {index_name}: {e}")
            return False
    
    def get_current_vector_store(self) -> Optional[ElasticsearchVectorStore]:
        """
        Get a vector store instance for the current index.
        
        Returns:
            ElasticsearchVectorStore instance or None if no current index
        """
        if not self.current_index:
            logger.warning("No current index set")
            return None
        
        return ElasticsearchVectorStore(
            index_name=self.current_index,
            host=self.host,
            port=self.port,
            username=self.username,
            password=self.password
        )
    
    def delete_index(self, index_name: str, confirm: bool = False) -> bool:
        """
        Delete an index (with confirmation).
        
        Args:
            index_name: Name of index to delete
            confirm: Must be True to actually delete
            
        Returns:
            True if successful, False otherwise
        """
        if not confirm:
            logger.warning("delete_index called without confirmation")
            return False
        
        try:
            if not self.es.indices.exists(index=index_name):
                logger.error(f"Index {index_name} does not exist")
                return False
            
            self.es.indices.delete(index=index_name)
            
            # If we deleted the current index, clear it
            if self.current_index == index_name:
                self.current_index = None
                self.save_config()
            
            logger.info(f"Deleted index: {index_name}")
            return True
            
        except Exception as e:
            logger.error(f"Error deleting index {index_name}: {e}")
            return False
    
    def get_index_info(self, index_name: str = None) -> Dict[str, Any]:
        """
        Get detailed information about an index.
        
        Args:
            index_name: Index name (defaults to current index)
            
        Returns:
            Dictionary with index information
        """
        target_index = index_name or self.current_index
        if not target_index:
            return {"error": "No index specified and no current index set"}
        
        try:
            temp_store = ElasticsearchVectorStore(
                index_name=target_index,
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password
            )
            
            info = temp_store.get_index_info()
            info['name'] = target_index
            info['is_current'] = target_index == self.current_index
            
            return info
            
        except Exception as e:
            return {"error": f"Failed to get info for {target_index}: {e}"}
    
    def clone_index(self, 
                   source_index: str, 
                   target_index: str, 
                   copy_data: bool = False) -> bool:
        """
        Clone an index (structure and optionally data).
        
        Args:
            source_index: Source index to clone from
            target_index: Target index name
            copy_data: Whether to copy data (False = structure only)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Get source mapping and settings
            mapping = self.es.indices.get_mapping(index=source_index)
            settings = self.es.indices.get_settings(index=source_index)
            
            # Extract feature dimension
            features_mapping = mapping[source_index]['mappings']['properties'].get('features', {})
            feature_dim = features_mapping.get('dims')
            
            if not feature_dim:
                logger.error("Could not determine feature dimension from source index")
                return False
            
            # Create new index
            if not self.create_new_index(target_index, feature_dim, 
                                       description=f"Clone of {source_index}"):
                return False
            
            # Copy data if requested
            if copy_data:
                logger.info(f"Copying data from {source_index} to {target_index}...")
                
                # Use scroll to copy all documents
                source_store = ElasticsearchVectorStore(
                    index_name=source_index,
                    host=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password
                )
                
                target_store = ElasticsearchVectorStore(
                    index_name=target_index,
                    host=self.host,
                    port=self.port,
                    username=self.username,
                    password=self.password
                )
                
                scroll_id = None
                docs_copied = 0
                
                try:
                    # Scroll through all documents
                    response = source_store.es.search(
                        index=source_index,
                        body={"query": {"match_all": {}}},
                        size=100,
                        scroll='2m'
                    )
                    
                    scroll_id = response['_scroll_id']
                    
                    while len(response['hits']['hits']) > 0:
                        # Prepare bulk operations
                        actions = []
                        for hit in response['hits']['hits']:
                            doc = hit['_source']
                            actions.append({
                                "_index": target_index,
                                "_source": doc
                            })
                        
                        # Bulk insert
                        from elasticsearch.helpers import bulk
                        bulk(target_store.es, actions)
                        docs_copied += len(actions)
                        
                        # Continue scrolling
                        response = source_store.es.scroll(
                            scroll_id=scroll_id,
                            scroll='2m'
                        )
                    
                    logger.info(f"Copied {docs_copied} documents")
                    
                finally:
                    # Always clear scroll context to free resources
                    if scroll_id:
                        try:
                            source_store.es.clear_scroll(scroll_id=scroll_id)
                            logger.debug(f"Cleared scroll context: {scroll_id}")
                        except Exception as scroll_error:
                            logger.warning(f"Failed to clear scroll context: {scroll_error}")
            
            logger.info(f"Successfully cloned {source_index} to {target_index}")
            return True
            
        except Exception as e:
            logger.error(f"Error cloning index: {e}")
            return False
    
    def print_status(self):
        """Print current status and available indexes."""
        print("\n" + "="*60)
        print("INDEX MANAGER STATUS")
        print("="*60)
        
        print(f"Current Index: {self.current_index or 'None'}")
        print(f"Elasticsearch: {self.host}:{self.port}")
        
        indexes = self.list_available_indexes()
        if indexes:
            print(f"\nAvailable Indexes ({len(indexes)}):")
            print("-" * 60)
            for idx in indexes:
                current_marker = " [CURRENT]" if idx['is_current'] else ""
                print(f"  📁 {idx['name']}{current_marker}")
                print(f"     Documents: {idx['document_count']:,}")
                print(f"     Size: {idx['size']}")
                print(f"     Feature Dim: {idx['feature_dimension']}")
                print(f"     Health: {idx['health']}")
                print()
        else:
            print("\nNo indexes found matching 'image_*' pattern")
        
        print("="*60)


# CLI Interface
def main():
    """Simple CLI for Elasticsearch index management."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Elasticsearch Index Manager (ES-specific)")
    parser.add_argument("command", choices=[
        "list", "switch", "create", "delete", "info", "status", "clone"
    ], help="Command to execute")
    
    parser.add_argument("--index", help="Index name")
    parser.add_argument("--target", help="Target index name (for clone)")
    parser.add_argument("--dimension", type=int, help="Feature dimension (for create)")
    parser.add_argument("--description", help="Index description (for create)")
    parser.add_argument("--copy-data", action="store_true", help="Copy data when cloning")
    parser.add_argument("--confirm", action="store_true", help="Confirm destructive operations")
    
    args = parser.parse_args()
    
    # Initialize manager
    manager = ESIndexManager()
    
    if args.command == "list":
        indexes = manager.list_available_indexes()
        if indexes:
            for idx in indexes:
                current = " [CURRENT]" if idx['is_current'] else ""
                print(f"{idx['name']}{current} - {idx['document_count']} docs - {idx['size']}")
        else:
            print("No indexes found")
    
    elif args.command == "switch":
        if not args.index:
            print("Error: --index required for switch command")
            return
        if manager.switch_to_index(args.index):
            print(f"Switched to index: {args.index}")
        else:
            print(f"Failed to switch to index: {args.index}")
    
    elif args.command == "create":
        if not args.index or not args.dimension:
            print("Error: --index and --dimension required for create command")
            return
        if manager.create_new_index(args.index, args.dimension, args.description):
            print(f"Created index: {args.index}")
        else:
            print(f"Failed to create index: {args.index}")
    
    elif args.command == "delete":
        if not args.index:
            print("Error: --index required for delete command")
            return
        if manager.delete_index(args.index, args.confirm):
            print(f"Deleted index: {args.index}")
        else:
            print(f"Failed to delete index: {args.index}")
    
    elif args.command == "info":
        info = manager.get_index_info(args.index)
        print(json.dumps(info, indent=2))
    
    elif args.command == "status":
        manager.print_status()
    
    elif args.command == "clone":
        if not args.index or not args.target:
            print("Error: --index and --target required for clone command")
            return
        if manager.clone_index(args.index, args.target, args.copy_data):
            print(f"Cloned {args.index} to {args.target}")
        else:
            print(f"Failed to clone {args.index} to {args.target}")


if __name__ == "__main__":
    main()
