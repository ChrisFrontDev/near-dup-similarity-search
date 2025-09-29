"""Example usage of the similarity search system."""

import os
import logging
from pathlib import Path
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def example_basic_usage():
    """Basic example of using the similarity search engine."""
    logger.info("=== Basic Usage Example ===")
    
    # Initialize the enhanced search engine with configurable models
    search_config = SearchConfig(
        use_configurable_models=True,  # Use new model factory
        use_ensemble=False,  # Disable legacy ensemble
        enable_reranking=True
    )
    search_engine = EnhancedSimilaritySearchEngine(search_config=search_config)
    
    # Get system statistics
    stats = search_engine.get_stats()
    logger.info(f"Search engine initialized:")
    logger.info(f"  Model: {stats['model_name']}")
    logger.info(f"  Device: {stats['device']}")
    logger.info(f"  Feature dimension: {stats['feature_dimension']}")
    logger.info(f"  Index exists: {stats['index_info']['exists']}")
    
    return search_engine


def example_add_single_image(search_engine, image_path):
    """Example of adding a single image to the index."""
    logger.info(f"=== Adding Single Image: {image_path} ===")
    
    if not os.path.exists(image_path):
        logger.error(f"Image not found: {image_path}")
        return None
    
    # Add image with metadata
    metadata = {
        "description": "Example image",
        "category": "sample"
    }
    
    doc_id = search_engine.add_image(
        image_path=image_path,
        metadata=metadata,
        check_duplicates=True
    )
    
    if doc_id:
        logger.info(f"Successfully added image with ID: {doc_id}")
    else:
        logger.info("Image was not added (possibly a duplicate)")
    
    return doc_id


def example_add_directory(search_engine, directory_path):
    """Example of adding all images from a directory."""
    logger.info(f"=== Adding Directory: {directory_path} ===")
    
    if not os.path.exists(directory_path):
        logger.error(f"Directory not found: {directory_path}")
        return None
    
    # Add all images from directory
    stats = search_engine.add_images_from_directory(
        directory_path=directory_path,
        recursive=True,
        check_duplicates=True,
        batch_size=5
    )
    
    logger.info(f"Directory processing results:")
    logger.info(f"  Total found: {stats['total_found']}")
    logger.info(f"  Added: {stats['added']}")
    logger.info(f"  Skipped: {stats['skipped']}")
    logger.info(f"  Duplicates: {stats['duplicates']}")
    logger.info(f"  Errors: {stats['errors']}")
    
    return stats


def example_search_similar(search_engine, query_image_path):
    """Example of searching for similar images."""
    logger.info(f"=== Searching Similar Images to: {query_image_path} ===")
    
    if not os.path.exists(query_image_path):
        logger.error(f"Query image not found: {query_image_path}")
        return []
    
    # Search for similar images
    results = search_engine.search_similar_to_file(
        image_path=query_image_path,
        k=5,
        min_score=0.7
    )
    
    logger.info(f"Found {len(results)} similar images:")
    for i, result in enumerate(results, 1):
        logger.info(f"  {i}. {result['image_name']} (score: {result['score']:.3f})")
        logger.info(f"     Path: {result['image_path']}")
        if result['metadata']:
            logger.info(f"     Metadata: {result['metadata']}")
    
    return results


def example_find_duplicates(search_engine):
    """Example of finding duplicate images."""
    logger.info("=== Finding Duplicate Images ===")
    
    duplicates = search_engine.find_duplicates(
        threshold=0.95,
        batch_size=50
    )
    
    logger.info(f"Found {len(duplicates)} potential duplicate groups:")
    
    for i, group in enumerate(duplicates, 1):
        logger.info(f"  Group {i} ({len(group)} images):")
        for item in group:
            logger.info(f"    - {item['image_name']} (score: {item.get('score', 'N/A')})")
            logger.info(f"      Path: {item['image_path']}")
    
    return duplicates


def create_sample_directory():
    """Create a sample directory with some test images for demonstration."""
    sample_dir = Path("sample_images")
    sample_dir.mkdir(exist_ok=True)
    
    logger.info(f"Created sample directory: {sample_dir}")
    logger.info("Please add some image files to this directory to test the functionality.")
    logger.info(f"Supported formats: {', '.join(['.jpg', '.jpeg', '.png', '.bmp', '.tiff'])}")
    
    return str(sample_dir)


def main():
    """Main example function."""
    logger.info("Starting Near-Duplicate Similarity Search Example")
    
    try:
        # Initialize enhanced search engine
        search_engine = example_basic_usage()
        
        # Create sample directory
        sample_dir = create_sample_directory()
        
        # Check if sample directory has images
        sample_path = Path(sample_dir)
        image_files = []
        for ext in ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']:
            image_files.extend(sample_path.glob(f"*{ext}"))
            image_files.extend(sample_path.glob(f"*{ext.upper()}"))
        
        if image_files:
            logger.info(f"Found {len(image_files)} images in sample directory")
            
            # Add directory to index
            example_add_directory(search_engine, sample_dir)
            
            # Search for similar images using the first image as query
            if image_files:
                query_image = str(image_files[0])
                example_search_similar(search_engine, query_image)
            
            # Find duplicates
            example_find_duplicates(search_engine)
            
            # Show final statistics
            final_stats = search_engine.get_stats()
            logger.info(f"Final index info: {final_stats['index_info']}")
        
        else:
            logger.info("No images found in sample directory.")
            logger.info("Add some images to the 'sample_images' directory and run this script again.")
            
            # Show how to add a single image (hypothetical)
            logger.info("\n=== Example: Adding a single image ===")
            logger.info("# If you had an image at 'path/to/image.jpg', you would do:")
            logger.info("doc_id = search_engine.add_image('path/to/image.jpg')")
            logger.info("\n=== Example: Searching for similar images ===")
            logger.info("# To find similar images:")
            logger.info("results = search_engine.search_similar_to_file('path/to/query.jpg', k=10)")
    
    except Exception as e:
        logger.error(f"Error in example: {str(e)}")
        raise


if __name__ == "__main__":
    main()
