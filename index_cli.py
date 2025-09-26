#!/usr/bin/env python3
"""
Simple CLI for managing Elasticsearch indexes.
"""

import sys
from index_manager import IndexManager

def print_help():
    """Print help information."""
    print("""
Index Management CLI

Usage:
    python index_cli.py <command> [options]

Commands:
    list                    - List all available indexes
    status                  - Show current status and all indexes
    switch <index_name>     - Switch to specified index
    create <name> <dim>     - Create new index with specified dimension
    info [index_name]       - Show detailed info about index
    delete <index_name>     - Delete index (with confirmation)
    clone <source> <target> - Clone an index

Examples:
    python index_cli.py list
    python index_cli.py switch image_embeddings_enhanced
    python index_cli.py create test_index 1536
    python index_cli.py info 
    python index_cli.py delete old_index
    python index_cli.py clone source_index backup_index
""")

def main():
    if len(sys.argv) < 2:
        print_help()
        return
    
    command = sys.argv[1].lower()
    manager = IndexManager()
    
    if command == "help" or command == "-h" or command == "--help":
        print_help()
        
    elif command == "list":
        print("📁 Available Indexes:")
        indexes = manager.list_available_indexes()
        if not indexes:
            print("   No indexes found matching 'image_*' pattern")
            return
        
        for idx in indexes:
            current_marker = " [CURRENT]" if idx['is_current'] else ""
            print(f"   {idx['name']}{current_marker}")
            print(f"      📊 {idx['document_count']:,} documents")
            print(f"      💾 {idx['size']}")
            print(f"      🔧 {idx['feature_dimension']}D features")
            print(f"      ❤️  {idx['health']}")
            print()
    
    elif command == "status":
        manager.print_status()
    
    elif command == "switch":
        if len(sys.argv) < 3:
            print("❌ Error: Index name required")
            print("   Usage: python index_cli.py switch <index_name>")
            return
        
        index_name = sys.argv[2]
        if manager.switch_to_index(index_name):
            print(f"✅ Switched to index: {index_name}")
        else:
            print(f"❌ Failed to switch to index: {index_name}")
    
    elif command == "create":
        if len(sys.argv) < 4:
            print("❌ Error: Index name and dimension required")
            print("   Usage: python index_cli.py create <name> <dimension>")
            return
        
        index_name = sys.argv[2]
        try:
            dimension = int(sys.argv[3])
        except ValueError:
            print("❌ Error: Dimension must be a number")
            return
        
        description = sys.argv[4] if len(sys.argv) > 4 else None
        
        if manager.create_new_index(index_name, dimension, description):
            print(f"✅ Created index: {index_name} (dimension: {dimension})")
        else:
            print(f"❌ Failed to create index: {index_name}")
    
    elif command == "info":
        index_name = sys.argv[2] if len(sys.argv) > 2 else None
        info = manager.get_index_info(index_name)
        
        if "error" in info:
            print(f"❌ Error: {info['error']}")
            return
        
        target_name = index_name or manager.current_index or "Unknown"
        print(f"📋 Index Information: {target_name}")
        print(f"   Exists: {'✅ Yes' if info.get('exists', False) else '❌ No'}")
        
        if info.get('exists'):
            print(f"   📊 Documents: {info.get('document_count', 'Unknown'):,}")
            print(f"   💾 Size: {info.get('size_in_bytes', 'Unknown')} bytes")
            
            # Feature dimension from mapping
            features_props = info.get('mapping', {}).get('properties', {}).get('features', {})
            feature_dim = features_props.get('dims', 'Unknown')
            print(f"   🔧 Feature Dimension: {feature_dim}")
            
            print(f"   🎯 Current Index: {'✅ Yes' if info.get('is_current') else '❌ No'}")
    
    elif command == "delete":
        if len(sys.argv) < 3:
            print("❌ Error: Index name required")
            print("   Usage: python index_cli.py delete <index_name>")
            return
        
        index_name = sys.argv[2]
        
        # Safety confirmation
        response = input(f"⚠️  Are you sure you want to delete '{index_name}'? (yes/no): ")
        if response.lower() not in ['yes', 'y']:
            print("❌ Deletion cancelled")
            return
        
        if manager.delete_index(index_name, confirm=True):
            print(f"✅ Deleted index: {index_name}")
        else:
            print(f"❌ Failed to delete index: {index_name}")
    
    elif command == "clone":
        if len(sys.argv) < 4:
            print("❌ Error: Source and target index names required")
            print("   Usage: python index_cli.py clone <source> <target>")
            return
        
        source_index = sys.argv[2]
        target_index = sys.argv[3]
        
        # Ask about copying data
        copy_data = input("📋 Copy data as well? (y/n, default: no): ").lower() in ['y', 'yes']
        
        print(f"🔄 Cloning {source_index} to {target_index}...")
        if copy_data:
            print("   (This may take a while for large indexes)")
        
        if manager.clone_index(source_index, target_index, copy_data):
            print(f"✅ Successfully cloned {source_index} to {target_index}")
        else:
            print(f"❌ Failed to clone {source_index} to {target_index}")
    
    else:
        print(f"❌ Unknown command: {command}")
        print_help()

if __name__ == "__main__":
    main()
