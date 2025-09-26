"""Process the dataset for similarity search indexing."""

import os
import logging
import time
from pathlib import Path
from similarity_search import SimilaritySearchEngine

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def process_dataset(dataset_path="dataset", 
                   start_with_subset=True, 
                   subset_size=100,
                   batch_size=20):
    """Process the dataset and index images for similarity search.
    
    Args:
        dataset_path: Path to the dataset directory
        start_with_subset: Whether to start with a small subset for testing
        subset_size: Number of images to use for initial testing
        batch_size: Number of images to process in each batch
    """
    logger.info("=== Processing Dataset for Similarity Search ===")
    
    # Initialize search engine
    logger.info("Initializing similarity search engine...")
    search_engine = SimilaritySearchEngine()
    
    # Get initial stats
    initial_stats = search_engine.get_stats()
    logger.info(f"Current index has {initial_stats['index_info']['document_count']} documents")
    
    dataset_dir = Path(dataset_path)
    
    if start_with_subset:
        logger.info(f"Starting with subset of {subset_size} images for testing...")
        process_subset(search_engine, dataset_dir, subset_size, batch_size)
    else:
        logger.info("Processing entire dataset...")
        process_full_dataset(search_engine, dataset_dir, batch_size)


def process_subset(search_engine, dataset_dir, subset_size, batch_size):
    """Process a small subset first for testing."""
    
    # Get some images from each category
    real_images = list(dataset_dir.glob("real/*.jpg"))[:subset_size//2]
    fake_images = list(dataset_dir.glob("fakes/*.jpg"))[:subset_size//4]
    working_images = list(dataset_dir.glob("working/*.jpg"))[:subset_size//4]
    
    all_images = real_images + fake_images + working_images
    logger.info(f"Selected {len(all_images)} images for subset processing:")
    logger.info(f"  - Real: {len(real_images)}")
    logger.info(f"  - Fakes: {len(fake_images)}")
    logger.info(f"  - Working: {len(working_images)}")
    
    # Process in batches
    start_time = time.time()
    total_added = 0
    
    for i in range(0, len(all_images), batch_size):
        batch = all_images[i:i + batch_size]
        logger.info(f"Processing batch {i//batch_size + 1}/{(len(all_images)-1)//batch_size + 1}")
        
        for image_path in batch:
            try:
                # Determine category
                category = image_path.parent.name
                metadata = {
                    "category": category,
                    "filename": image_path.name,
                    "dataset": "main"
                }
                
                doc_id = search_engine.add_image(
                    str(image_path),
                    metadata=metadata,
                    check_duplicates=True
                )
                
                if doc_id:
                    total_added += 1
                    logger.debug(f"Added {image_path.name} from {category}")
                else:
                    logger.debug(f"Skipped {image_path.name} (duplicate)")
                    
            except Exception as e:
                logger.error(f"Error processing {image_path}: {str(e)}")
    
    elapsed = time.time() - start_time
    logger.info(f"Subset processing complete!")
    logger.info(f"  - Processed: {len(all_images)} images")
    logger.info(f"  - Added: {total_added} images")
    logger.info(f"  - Time: {elapsed:.1f} seconds")
    logger.info(f"  - Rate: {len(all_images)/elapsed:.1f} images/second")
    
    # Test similarity search
    test_similarity_search(search_engine, all_images[:3])


def process_full_dataset(search_engine, dataset_dir, batch_size):
    """Process the entire dataset."""
    
    categories = ["real", "fakes", "working"]
    
    for category in categories:
        category_dir = dataset_dir / category
        if not category_dir.exists():
            logger.warning(f"Category directory not found: {category_dir}")
            continue
            
        logger.info(f"Processing {category} images...")
        
        stats = search_engine.add_images_from_directory(
            str(category_dir),
            recursive=True,
            check_duplicates=True,
            batch_size=batch_size
        )
        
        logger.info(f"{category.upper()} Results:")
        logger.info(f"  - Found: {stats['total_found']}")
        logger.info(f"  - Added: {stats['added']}")
        logger.info(f"  - Duplicates: {stats['duplicates']}")
        logger.info(f"  - Errors: {stats['errors']}")


def test_similarity_search(search_engine, test_images):
    """Test similarity search with some sample images."""
    logger.info("\n=== Testing Similarity Search ===")
    
    for test_image in test_images:
        logger.info(f"\nSearching for images similar to: {test_image.name}")
        
        try:
            results = search_engine.search_similar_to_file(
                str(test_image),
                k=5,
                min_score=0.7
            )
            
            if results:
                logger.info(f"Found {len(results)} similar images:")
                for i, result in enumerate(results, 1):
                    logger.info(f"  {i}. {result['image_name']} (score: {result['score']:.3f})")
                    logger.info(f"     Category: {result['metadata'].get('category', 'unknown')}")
            else:
                logger.info("No similar images found")
                
        except Exception as e:
            logger.error(f"Error searching for {test_image.name}: {str(e)}")


def find_duplicates_in_dataset(search_engine, threshold=0.95):
    """Find potential duplicates in the indexed dataset."""
    logger.info("\n=== Finding Duplicates ===")
    
    duplicates = search_engine.find_duplicates(threshold=threshold)
    
    if duplicates:
        logger.info(f"Found {len(duplicates)} potential duplicate groups:")
        
        for i, group in enumerate(duplicates, 1):
            logger.info(f"\nGroup {i} ({len(group)} images):")
            for item in group:
                # Handle both direct items and search result items
                if 'image_name' in item:
                    name = item['image_name']
                    category = item.get('metadata', {}).get('category', 'unknown')
                    score = item.get('score', 'N/A')
                else:
                    # This is from the _get_all_documents function
                    path = item.get('image_path', 'unknown')
                    name = path.split('/')[-1] if path != 'unknown' else 'unknown'
                    category = item.get('metadata', {}).get('category', 'unknown')
                    score = 'base'
                logger.info(f"  - {name} ({category}) [score: {score}]")
    else:
        logger.info("No duplicate groups found")


def get_dataset_analysis(search_engine):
    """Get analysis of the indexed dataset."""
    logger.info("\n=== Dataset Analysis ===")
    
    stats = search_engine.get_stats()
    logger.info(f"Total indexed images: {stats['index_info']['document_count']}")
    
    # You could add more analysis here like:
    # - Distribution by category
    # - Average similarity scores
    # - Clustering analysis


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Process dataset for similarity search")
    parser.add_argument("--full", action="store_true", help="Process full dataset (default: subset)")
    parser.add_argument("--subset-size", type=int, default=100, help="Size of subset to process")
    parser.add_argument("--batch-size", type=int, default=20, help="Batch size for processing")
    parser.add_argument("--find-duplicates", action="store_true", help="Find duplicates after processing")
    parser.add_argument("--threshold", type=float, default=0.95, help="Similarity threshold for duplicates")
    
    args = parser.parse_args()
    
    # Process dataset
    process_dataset(
        start_with_subset=not args.full,
        subset_size=args.subset_size,
        batch_size=args.batch_size
    )
    
    if args.find_duplicates:
        # Initialize search engine and find duplicates
        search_engine = SimilaritySearchEngine()
        find_duplicates_in_dataset(search_engine, args.threshold)
        get_dataset_analysis(search_engine)
