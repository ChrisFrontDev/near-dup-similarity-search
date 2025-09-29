"""
Test and compare similarity search quality improvements.
Compare original DINOv2 vs enhanced ensemble approach.
"""

import logging
import time
import json
from pathlib import Path
from typing import List, Dict, Any
import argparse

from dinov2_extractor import DINOv2FeatureExtractor
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
# Legacy import - now using enhanced engine as default
# from similarity_search import SimilaritySearchEngine
from config import settings

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SimilarityQualityTester:
    """
    Compare and test different similarity search approaches for quality improvements.
    """
    
    def __init__(self):
        self.original_engine = None
        self.enhanced_engine = None
        self.test_results = {}
    
    def initialize_engines(self, device: str = 'cpu'):
        """Initialize both original and enhanced search engines."""
        logger.info("Initializing search engines for comparison...")
        
        # Original engine (DINOv2 only)
        logger.info("Loading original DINOv2 engine...")
        self.original_engine = SimilaritySearchEngine(device=device)
        
        # Enhanced engine (New Model Factory)
        logger.info("Loading enhanced configurable model engine...")
        config = SearchConfig(
            use_configurable_models=True,  # Use new model factory
            model_configs=['dinov2-base', 'clip-base'],  # Equivalent to old ensemble
            use_ensemble=False,  # Disable legacy ensemble
            similarity_metric='weighted',
            enable_category_boost=True,
            enable_reranking=True,
            feature_fusion='weighted_concat'
        )
        
        self.enhanced_engine = EnhancedSimilaritySearchEngine(
            search_config=config,
            device=device
        )
        
        logger.info("Both engines initialized successfully")
    
    def compare_feature_extraction_speed(self, test_images: List[Path], iterations: int = 3):
        """Compare feature extraction speed between approaches."""
        logger.info("Comparing feature extraction speed...")
        
        results = {
            'original': {'times': [], 'avg_time': 0},
            'enhanced': {'times': [], 'avg_time': 0}
        }
        
        for iteration in range(iterations):
            logger.info(f"Speed test iteration {iteration + 1}/{iterations}")
            
            # Test original extractor
            original_times = []
            for img_path in test_images:
                start_time = time.time()
                try:
                    features = self.original_engine.feature_extractor.extract_features(img_path)
                    extract_time = time.time() - start_time
                    original_times.append(extract_time)
                except Exception as e:
                    logger.warning(f"Original extraction failed for {img_path}: {e}")
            
            results['original']['times'].extend(original_times)
            
            # Test enhanced extractor  
            enhanced_times = []
            for img_path in test_images:
                start_time = time.time()
                try:
                    features = self.enhanced_engine.feature_extractor.extract_features(img_path)
                    extract_time = time.time() - start_time
                    enhanced_times.append(extract_time)
                except Exception as e:
                    logger.warning(f"Enhanced extraction failed for {img_path}: {e}")
            
            results['enhanced']['times'].extend(enhanced_times)
        
        # Calculate averages
        results['original']['avg_time'] = sum(results['original']['times']) / len(results['original']['times']) if results['original']['times'] else 0
        results['enhanced']['avg_time'] = sum(results['enhanced']['times']) / len(results['enhanced']['times']) if results['enhanced']['times'] else 0
        
        logger.info(f"Speed comparison results:")
        logger.info(f"  Original (DINOv2): {results['original']['avg_time']:.3f}s avg")
        logger.info(f"  Enhanced (Ensemble): {results['enhanced']['avg_time']:.3f}s avg")
        logger.info(f"  Slowdown factor: {results['enhanced']['avg_time'] / max(results['original']['avg_time'], 0.001):.2f}x")
        
        return results
    
    def compare_search_quality(self, test_queries: List[Path], k: int = 10):
        """Compare search quality between original and enhanced approaches."""
        logger.info("Comparing search quality...")
        
        quality_results = {
            'original': [],
            'enhanced': []
        }
        
        for query_img in test_queries:
            logger.info(f"Testing query: {query_img.name}")
            
            try:
                # Original search
                original_results = self.original_engine.search_similar_to_file(
                    query_img, k=k, min_score=0.5
                )
                
                # Enhanced search  
                enhanced_results = self.enhanced_engine.search_similar_enhanced(
                    query_img, k=k, min_score=0.5
                )
                
                # Analyze results quality
                original_analysis = self._analyze_search_results(original_results, query_img)
                enhanced_analysis = self._analyze_search_results(enhanced_results, query_img)
                
                quality_results['original'].append(original_analysis)
                quality_results['enhanced'].append(enhanced_analysis)
                
                logger.info(f"  Original: {len(original_results)} results, avg score: {original_analysis['avg_score']:.3f}")
                logger.info(f"  Enhanced: {len(enhanced_results)} results, avg score: {enhanced_analysis['avg_score']:.3f}")
                
            except Exception as e:
                logger.error(f"Error testing {query_img}: {e}")
        
        return quality_results
    
    def _analyze_search_results(self, results: List[Dict], query_img: Path) -> Dict[str, Any]:
        """Analyze search results for quality metrics."""
        if not results:
            return {
                'count': 0,
                'avg_score': 0,
                'score_std': 0,
                'category_consistency': 0,
                'has_cross_category': False
            }
        
        scores = [r.get('enhanced_score', r.get('score', 0)) for r in results]
        query_category = self._infer_category(query_img)
        
        # Category analysis
        result_categories = [
            r.get('metadata', {}).get('category', 'unknown') 
            for r in results
        ]
        
        same_category_count = sum(1 for cat in result_categories if cat == query_category)
        category_consistency = same_category_count / len(results) if results else 0
        
        # Cross-category detection (real vs fake matches)
        has_cross_category = any(
            (query_category == 'real' and cat == 'fakes') or 
            (query_category == 'fakes' and cat == 'real')
            for cat in result_categories
        )
        
        return {
            'count': len(results),
            'avg_score': sum(scores) / len(scores),
            'score_std': np.std(scores) if len(scores) > 1 else 0,
            'min_score': min(scores),
            'max_score': max(scores),
            'category_consistency': category_consistency,
            'has_cross_category': has_cross_category,
            'categories': result_categories
        }
    
    def _infer_category(self, image_path: Path) -> str:
        """Infer category from image path."""
        path_str = str(image_path).lower()
        if 'real' in path_str:
            return 'real'
        elif 'fake' in path_str:
            return 'fakes'
        elif 'working' in path_str:
            return 'working'
        return 'unknown'
    
    def run_comprehensive_test(self, dataset_path: str = "dataset", max_test_images: int = 20):
        """Run comprehensive quality comparison test."""
        dataset_root = Path(dataset_path)
        if not dataset_root.exists():
            logger.error(f"Dataset path not found: {dataset_root}")
            return None
        
        # Find test images from different categories
        test_images = []
        
        # Get samples from each category
        for category in ['real', 'fakes', 'working']:
            category_path = dataset_root / category
            if category_path.exists():
                category_images = list(category_path.glob('*.jpg'))[:max_test_images//3]
                test_images.extend(category_images)
        
        if not test_images:
            logger.error("No test images found in dataset")
            return None
        
        test_images = test_images[:max_test_images]
        logger.info(f"Found {len(test_images)} test images")
        
        # Initialize engines
        self.initialize_engines(device='cpu')  # Use CPU for testing
        
        # Run tests
        results = {}
        
        # 1. Speed comparison
        logger.info("\n=== SPEED COMPARISON ===")
        speed_results = self.compare_feature_extraction_speed(test_images[:5], iterations=2)
        results['speed'] = speed_results
        
        # 2. Quality comparison
        logger.info("\n=== QUALITY COMPARISON ===")
        quality_results = self.compare_search_quality(test_images[:5])
        results['quality'] = quality_results
        
        # 3. Summary
        self._print_summary(results)
        
        return results
    
    def _print_summary(self, results: Dict):
        """Print comprehensive test summary."""
        print("\n" + "="*60)
        print("SIMILARITY SEARCH QUALITY COMPARISON SUMMARY")
        print("="*60)
        
        # Speed summary
        if 'speed' in results:
            speed = results['speed']
            print(f"\n📊 PERFORMANCE:")
            print(f"  Original (DINOv2):    {speed['original']['avg_time']:.3f}s per image")
            print(f"  Enhanced (Ensemble):  {speed['enhanced']['avg_time']:.3f}s per image")
            
            slowdown = speed['enhanced']['avg_time'] / max(speed['original']['avg_time'], 0.001)
            print(f"  Slowdown factor:      {slowdown:.2f}x")
            
            if slowdown < 3:
                print("  ✅ Acceptable performance impact")
            else:
                print("  ⚠️  Significant performance impact")
        
        # Quality summary
        if 'quality' in results:
            quality = results['quality']
            
            # Calculate average improvements
            original_scores = [q['avg_score'] for q in quality['original'] if q['count'] > 0]
            enhanced_scores = [q['avg_score'] for q in quality['enhanced'] if q['count'] > 0]
            
            if original_scores and enhanced_scores:
                orig_avg = sum(original_scores) / len(original_scores)
                enhanced_avg = sum(enhanced_scores) / len(enhanced_scores)
                improvement = ((enhanced_avg - orig_avg) / orig_avg * 100) if orig_avg > 0 else 0
                
                print(f"\n🎯 SEARCH QUALITY:")
                print(f"  Original avg score:   {orig_avg:.3f}")
                print(f"  Enhanced avg score:   {enhanced_avg:.3f}")
                print(f"  Quality improvement:  {improvement:+.1f}%")
                
                if improvement > 5:
                    print("  ✅ Significant quality improvement!")
                elif improvement > 0:
                    print("  ✅ Modest quality improvement")
                else:
                    print("  ⚠️  No significant improvement")
            
            # Category consistency
            orig_consistency = [q['category_consistency'] for q in quality['original'] if q['count'] > 0]
            enhanced_consistency = [q['category_consistency'] for q in quality['enhanced'] if q['count'] > 0]
            
            if orig_consistency and enhanced_consistency:
                orig_cat_avg = sum(orig_consistency) / len(orig_consistency)
                enhanced_cat_avg = sum(enhanced_consistency) / len(enhanced_consistency)
                
                print(f"\n🏷️  CATEGORY AWARENESS:")
                print(f"  Original consistency: {orig_cat_avg:.1%}")
                print(f"  Enhanced consistency: {enhanced_cat_avg:.1%}")
                
                if enhanced_cat_avg > orig_cat_avg:
                    print("  ✅ Better category-aware search")
        
        print("\n" + "="*60)


def main():
    parser = argparse.ArgumentParser(description="Test similarity search quality improvements")
    parser.add_argument("--dataset", default="dataset", help="Path to dataset directory")
    parser.add_argument("--max-images", type=int, default=20, help="Maximum test images")
    parser.add_argument("--output", help="Save results to JSON file")
    
    args = parser.parse_args()
    
    # Run comprehensive test
    tester = SimilarityQualityTester()
    results = tester.run_comprehensive_test(
        dataset_path=args.dataset,
        max_test_images=args.max_images
    )
    
    if results and args.output:
        # Save results to file
        output_path = Path(args.output)
        with open(output_path, 'w') as f:
            # Convert numpy arrays to lists for JSON serialization
            import json
            json.dump(results, f, indent=2, default=str)
        logger.info(f"Results saved to {output_path}")


if __name__ == "__main__":
    import numpy as np
    main()
