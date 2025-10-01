#!/usr/bin/env python3
"""
CLEAN Dataset Processing Script
Processes large datasets with configurable models using optimized bulk operations.
"""

import logging
import argparse
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Any, Union
import time
import numpy as np
from tqdm import tqdm
import gc
import torch

from .similarity_search import CleanSimilaritySearchEngine, SearchConfig
from .config import settings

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

def batch_check_existing_images(clean_engine, image_paths: List[Path]) -> set:
    """Check which images already exist in the index using a single batch query."""
    if not image_paths:
        return set()
    
    try:
        # Create batch query for all paths at once
        path_strings = [str(path) for path in image_paths]
        response = clean_engine.vector_store.es.search(
            index=clean_engine.vector_store.index_name,
            body={
                "query": {
                    "terms": {"image_path": path_strings}
                },
                "_source": ["image_path"],
                "size": len(path_strings)
            }
        )
        
        existing_paths = set()
        for hit in response['hits']['hits']:
            existing_paths.add(hit['_source']['image_path'])
        
        logger.info(f"Found {len(existing_paths)} existing images out of {len(image_paths)} checked")
        return existing_paths
        
    except Exception as e:
        logger.error(f"Error batch checking existing images: {e}")
        return set()  # If check fails, process all images


def process_images_in_batches(clean_engine: CleanSimilaritySearchEngine,
                            image_paths: List[Path],
                            batch_size: int = 200,  # Increased for better throughput
                            check_duplicates: bool = True,
                            num_workers: int = None,
                            feature_batch_size: int = 32,  # Larger feature batch size
                            memory_efficient: bool = False) -> Dict[str, int]:
    """Process images in batches with optimized duplicate checking and batch feature extraction."""
    
    total_images = len(image_paths)
    processed = 0
    skipped = 0
    errors = 0
    
    logger.info(f"Processing {total_images} images in batches of {batch_size}")
    
    # Auto-detect number of workers if not specified
    if num_workers is None:
        import multiprocessing
        num_workers = min(4, multiprocessing.cpu_count())
    logger.info(f"Using {num_workers} workers for parallel processing")
    
    # Process in batches
    for i in tqdm(range(0, total_images, batch_size), desc="Processing batches"):
        batch_paths = image_paths[i:i + batch_size]
        batch_start_time = time.time()
        
        # Optimized duplicate check - only check every few batches for better performance  
        existing_paths = set()
        if check_duplicates and (i // batch_size) % 5 == 0:  # Check every 5th batch only
            existing_paths = batch_check_existing_images(clean_engine, batch_paths)
            logger.debug(f"Duplicate check: Found {len(existing_paths)} existing images")
        
        # Filter out existing images
        new_images = [path for path in batch_paths if str(path) not in existing_paths]
        batch_skipped = len(batch_paths) - len(new_images)
        
        if not new_images:
            skipped += batch_skipped
            logger.info(f"Batch {i//batch_size + 1}: All {batch_skipped} images already exist, skipping")
            continue
        
        # Process new images with optimized batch feature extraction
        batch_data = []
        batch_processed = 0
        batch_errors = 0
        
        # Use batch feature extraction for better performance
        try:
            # Extract features for all images in the batch at once
            effective_batch_size = feature_batch_size
            if memory_efficient and len(new_images) > feature_batch_size:
                # For memory efficiency, use smaller batches
                effective_batch_size = min(8, feature_batch_size)
            
            batch_features = clean_engine.feature_extractor.extract_features_batch(
                new_images, max_batch_size=min(effective_batch_size, len(new_images))
            )
            
            # Process results
            for image_path, features in zip(new_images, batch_features):
                if features is not None:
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
                else:
                    logger.error(f"Failed to extract features for {image_path}")
                    batch_errors += 1
                    
        except Exception as e:
            logger.error(f"Batch feature extraction failed, falling back to individual processing: {e}")
            
            # Fallback to individual processing if batch fails
            for image_path in new_images:
                try:
                    # Extract features
                    features = clean_engine.feature_extractor.extract_features(image_path)
                    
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
                    
                except Exception as e2:
                    logger.error(f"Error processing {image_path}: {e2}")
                    batch_errors += 1
        
        # Bulk index the batch
        if batch_data:
            try:
                clean_engine.vector_store.add_batch_features(batch_data)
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
            images_per_sec = batch_processed / batch_time if batch_time > 0 else 0
            logger.info(f"Batch avg time: {avg_time:.2f}s per image ({images_per_sec:.1f} imgs/sec)")
        
        # Memory cleanup for large datasets
        if memory_efficient:
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
    
    return {
        'processed': processed,
        'skipped': skipped,
        'errors': errors,
        'total': total_images
    }

def main():
    parser = argparse.ArgumentParser(description="Process dataset with CLEAN optimized processing")
    parser.add_argument("--dataset-path", type=str, default="dataset",
                       help="Path to dataset directory")
    parser.add_argument("--target-index", type=str, default=None,
                       help="Target Elasticsearch index (if not specified, uses current index from config)")
    parser.add_argument("--batch-size", type=int, default=50,
                       help="Number of images to process in each batch")
    parser.add_argument("--no-duplicates-check", action="store_true",
                       help="Skip duplicate checking for faster processing")
    parser.add_argument("--feature-batch-size", type=int, default=16,
                       help="Batch size for feature extraction (affects GPU memory usage)")
    parser.add_argument("--num-workers", type=int, default=None,
                       help="Number of parallel workers (default: auto-detect)")
    parser.add_argument("--memory-efficient", action="store_true",
                       help="Use memory-efficient processing for large datasets")
    
    args = parser.parse_args()
    
    dataset_path = Path(args.dataset_path)
    if not dataset_path.is_dir():
        logger.error(f"Dataset directory not found: {dataset_path}")
        return
    
    # Initialize CLEAN search engine with correct model configuration
    logger.info("Initializing CLEAN search engine...")
    
    # Load current index configuration
    from .model_factory import _mapping_manager
    _mapping_manager.reload_from_file()  # Refresh mappings
    
    # Determine the index to use - NO FALLBACKS!
    if args.target_index:
        target_index = args.target_index
        logger.info(f"Using target index from command line: {target_index}")
    else:
        # Load current index from config file
        import json
        config_file = Path("config/index_config.json")
        if config_file.exists():
            with open(config_file, 'r') as f:
                config = json.load(f)
                target_index = config.get('current_index')
                if target_index:
                    logger.info(f"Using current index from config: {target_index}")
                else:
                    logger.error("❌ No 'current_index' found in config/index_config.json")
                    logger.info("💡 Please specify --target-index parameter or fix your config file")
                    return
        else:
            logger.error("❌ No target index specified and no config/index_config.json found")
            logger.info("💡 Please specify --target-index parameter")
            logger.info("💡 Available indexes: python -c \"import json; print(list(json.load(open('config/index_model_mappings.json')).keys()))\"")
            return
    
    # Get model configuration for this index
    if _mapping_manager.has_mapping(target_index):
        model_configs = _mapping_manager.get_mapping(target_index)
        logger.info(f"✅ Found model configuration for index '{target_index}': {model_configs}")
        
        # Validate that all model configs exist
        from .model_factory import AVAILABLE_MODELS
        missing_models = [m for m in model_configs if m not in AVAILABLE_MODELS]
        if missing_models:
            logger.error(f"❌ Missing model configurations: {missing_models}")
            return
            
    else:
        logger.error(f"❌ No model configuration found for index '{target_index}'")
        logger.info(f"📋 Available indexes: {list(_mapping_manager.get_all_mappings().keys())}")
        return
    
    config = SearchConfig(
        use_configurable_models=True,  # Use new model factory
        model_configs=model_configs,   # Use correct models from index config
        similarity_metric="weighted",
        enable_category_boost=True,
        enable_reranking=True
    )
    
    clean_engine = CleanSimilaritySearchEngine(
        search_config=config,
        device=settings.device,
        es_index=target_index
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
        clean_engine,
        image_paths,
        batch_size=args.batch_size,
        check_duplicates=not args.no_duplicates_check,
        num_workers=args.num_workers,
        feature_batch_size=args.feature_batch_size,
        memory_efficient=args.memory_efficient
    )
    
    total_time = time.time() - start_time
    
    # Final report
    logger.info("\n" + "="*50)
    logger.info("CLEAN DATASET PROCESSING COMPLETE!")
    logger.info("="*50)
    logger.info(f"📊 Total images: {results['total']}")
    logger.info(f"✅ Processed: {results['processed']}")
    logger.info(f"⏭️  Skipped: {results['skipped']}")
    logger.info(f"❌ Errors: {results['errors']}")
    logger.info(f"⏱️  Total time: {total_time/60:.1f} minutes")
    if results['processed'] > 0:
        logger.info(f"⚡ Avg time: {total_time/results['processed']:.2f}s per image")
    
    # Force refresh index to make all documents immediately searchable
    logger.info("🔄 Refreshing index for immediate search availability...")
    clean_engine.vector_store.force_refresh()
    
    # Get final index stats
    try:
        stats = clean_engine.get_stats()
        logger.info(f"📈 Final index size: {stats.get('document_count', 0)} documents")
        logger.info(f"🧠 Feature dimension: {stats.get('features', {}).get('model_info', {}).get('total_dimension', 'unknown')}D")
    except Exception as e:
        logger.error(f"Error getting final stats: {e}")

if __name__ == "__main__":
    main()
