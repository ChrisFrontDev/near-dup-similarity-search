#!/usr/bin/env python3
"""
Enhanced Dataset Processing Script
Processes large datasets with ensemble features (DINOv2 + CLIP) using bulk operations
"""

import logging
import argparse
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any
import time
import numpy as np
from tqdm import tqdm

from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
from config import settings

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def collect_image_paths(dataset_path: Path) -> List[Path]:
    """Collect all image paths from dataset directory."""
    supported_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']
    image_paths = []
    
    for ext in supported_extensions:
        image_paths.extend(list(dataset_path.rglob(f"*{ext}")))
        image_paths.extend(list(dataset_path.rglob(f"*{ext.upper()}")))
    
    return sorted(image_paths)

def process_images_in_batches(enhanced_engine: EnhancedSimilaritySearchEngine,
                            image_paths: List[Path],
                            batch_size: int = 50,
                            check_duplicates: bool = True) -> Dict[str, int]:
    """Process images in batches for better performance."""
    
    total_images = len(image_paths)
    processed = 0
    skipped = 0
    errors = 0
    
    logger.info(f"Processing {total_images} images in batches of {batch_size}")
    
    # Process in batches
    for i in tqdm(range(0, total_images, batch_size), desc="Processing batches"):
        batch_paths = image_paths[i:i + batch_size]
        batch_start_time = time.time()
        
        # Extract features for entire batch
        batch_data = []
        batch_processed = 0
        batch_skipped = 0
        batch_errors = 0
        
        for image_path in batch_paths:
            try:
                # Check if image already exists (simple duplicate check)
                if check_duplicates:
                    # Quick check: search for exact path match
                    existing = enhanced_engine.vector_store.es.search(
                        index=enhanced_engine.vector_store.index_name,
                        body={
                            "query": {"term": {"image_path": str(image_path)}},
                            "size": 1
                        }
                    )
                    if existing['hits']['total']['value'] > 0:
                        batch_skipped += 1
                        continue
                
                # Extract enhanced features
                features = enhanced_engine.feature_extractor.extract_features(image_path)
                
                # Prepare metadata
                metadata = {
                    'category': image_path.parent.name,
                    'source_directory': str(image_path.parent),
                    'filename': image_path.name,
                    'extractor_type': 'ensemble',
                    'feature_dimension': len(features)
                }
                
                batch_data.append((str(image_path), features, metadata))
                batch_processed += 1
                
            except Exception as e:
                logger.error(f"Error processing {image_path}: {e}")
                batch_errors += 1
        
        # Bulk index the batch
        if batch_data:
            try:
                enhanced_engine.vector_store.add_batch_features(batch_data)
                processed += batch_processed
                logger.info(f"Batch {i//batch_size + 1}: Processed {batch_processed}, "
                          f"Skipped {batch_skipped}, Errors {batch_errors}")
            except Exception as e:
                logger.error(f"Error bulk indexing batch: {e}")
                errors += batch_errors
        
        skipped += batch_skipped
        errors += batch_errors
        
        batch_time = time.time() - batch_start_time
        if batch_processed > 0:
            avg_time = batch_time / batch_processed
            logger.info(f"Batch avg time: {avg_time:.2f}s per image")
    
    return {
        'processed': processed,
        'skipped': skipped,
        'errors': errors,
        'total': total_images
    }

def main():
    parser = argparse.ArgumentParser(description="Process dataset with enhanced features")
    parser.add_argument("--dataset-path", type=str, default="dataset",
                       help="Path to dataset directory")
    parser.add_argument("--batch-size", type=int, default=50,
                       help="Number of images to process in each batch")
    parser.add_argument("--no-duplicates-check", action="store_true",
                       help="Skip duplicate checking for faster processing")
    parser.add_argument("--ensemble-models", nargs="+", default=["dinov2", "clip"],
                       choices=["dinov2", "clip"],
                       help="Models to use in ensemble")
    
    args = parser.parse_args()
    
    dataset_path = Path(args.dataset_path)
    if not dataset_path.is_dir():
        logger.error(f"Dataset directory not found: {dataset_path}")
        return
    
    # Initialize enhanced search engine with new model factory
    logger.info("Initializing enhanced search engine...")
    config = SearchConfig(
        use_configurable_models=True,  # Use new model factory
        use_ensemble=False,  # Disable legacy ensemble
        similarity_metric="weighted",
        enable_category_boost=True
    )
    
    enhanced_engine = EnhancedSimilaritySearchEngine(
        search_config=config,
        device=settings.device,
        es_index="teste_woman_only10k"
    )
    
    # Collect all image paths
    logger.info(f"Scanning dataset directory: {dataset_path}")
    image_paths = collect_image_paths(dataset_path)
    
    if not image_paths:
        logger.error("No images found in dataset directory")
        return
    
    logger.info(f"Found {len(image_paths)} images")
    
    # Show categories
    categories = {}
    for img_path in image_paths:
        category = img_path.parent.name
        categories[category] = categories.get(category, 0) + 1
    
    logger.info("Dataset breakdown:")
    for category, count in categories.items():
        logger.info(f"  {category}: {count} images")
    
    # Start processing
    start_time = time.time()
    
    results = process_images_in_batches(
        enhanced_engine,
        image_paths,
        batch_size=args.batch_size,
        check_duplicates=not args.no_duplicates_check
    )
    
    total_time = time.time() - start_time
    
    # Final report
    logger.info("\n" + "="*50)
    logger.info("ENHANCED DATASET PROCESSING COMPLETE!")
    logger.info("="*50)
    logger.info(f"📊 Total images: {results['total']}")
    logger.info(f"✅ Processed: {results['processed']}")
    logger.info(f"⏭️  Skipped: {results['skipped']}")
    logger.info(f"❌ Errors: {results['errors']}")
    logger.info(f"⏱️  Total time: {total_time/60:.1f} minutes")
    if results['processed'] > 0:
        logger.info(f"⚡ Avg time: {total_time/results['processed']:.2f}s per image")
    
    # Get final index stats
    try:
        stats = enhanced_engine.get_enhanced_stats()
        logger.info(f"📈 Final index size: {stats.get('document_count', 0)} documents")
        logger.info(f"🧠 Feature dimension: {stats.get('enhanced_features', {}).get('model_info', {}).get('total_dimension', 'unknown')}D")
    except Exception as e:
        logger.error(f"Error getting final stats: {e}")

if __name__ == "__main__":
    main()
