"""
Enhanced multi-model ensemble feature extractor for improved similarity search quality.
Combines DINOv2, CLIP, and ResNet features with advanced fusion techniques.
"""

import logging
import numpy as np
import torch
import torch.nn.functional as F
from pathlib import Path
from typing import Union, List, Dict, Tuple, Optional
from PIL import Image
import torchvision.transforms as transforms
from torchvision import models

# Model imports
from transformers import AutoImageProcessor, AutoModel, CLIPProcessor, CLIPVisionModel
import timm

from config import settings

logger = logging.getLogger(__name__)

class EnsembleFeatureExtractor:
    """
    Advanced ensemble feature extractor combining multiple vision models
    for superior similarity search quality.
    """
    
    def __init__(self, 
                 device: str = settings.device,
                 enable_dinov2: bool = True,
                 enable_clip: bool = True, 
                 enable_resnet: bool = True,
                 feature_fusion: str = "weighted_concat"):
        """
        Initialize the ensemble feature extractor.
        
        Args:
            device: Device to run models on ('cuda' or 'cpu')
            enable_dinov2: Whether to include DINOv2 features
            enable_clip: Whether to include CLIP features  
            enable_resnet: Whether to include ResNet features
            feature_fusion: Method for combining features ('concat', 'weighted_concat', 'attention')
        """
        self.device = torch.device(device)
        self.feature_fusion = feature_fusion
        self.models = {}
        self.processors = {}
        self.feature_dims = {}
        
        logger.info(f"Initializing ensemble feature extractor on {self.device}")
        
        # Initialize DINOv2
        if enable_dinov2:
            logger.info("Loading DINOv2 model...")
            self.processors['dinov2'] = AutoImageProcessor.from_pretrained("facebook/dinov2-base")
            self.models['dinov2'] = AutoModel.from_pretrained("facebook/dinov2-base").to(self.device)
            self.models['dinov2'].eval()
            self.feature_dims['dinov2'] = 768
            
        # Initialize CLIP
        if enable_clip:
            logger.info("Loading CLIP model...")
            self.processors['clip'] = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
            self.models['clip'] = CLIPVisionModel.from_pretrained("openai/clip-vit-base-patch32").to(self.device)
            self.models['clip'].eval()
            self.feature_dims['clip'] = 768  # CLIP ViT-Base produces 768D features
            
        # Initialize ResNet (via timm for better performance)
        if enable_resnet:
            logger.info("Loading ResNet model...")
            self.models['resnet'] = timm.create_model('resnet50', pretrained=True, num_classes=0).to(self.device)
            self.models['resnet'].eval()
            self.feature_dims['resnet'] = 2048
            
            # ResNet preprocessing
            self.processors['resnet'] = transforms.Compose([
                transforms.Resize(256),
                transforms.CenterCrop(224),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
            ])
        
        # Calculate total feature dimension
        self.total_feature_dim = sum(self.feature_dims.values())
        logger.info(f"Total feature dimension: {self.total_feature_dim}")
        
        # Initialize fusion weights (learnable or fixed)
        if feature_fusion == "weighted_concat":
            self.fusion_weights = {
                'dinov2': 0.4,  # Strong semantic features
                'clip': 0.35,   # Good for objects and scenes  
                'resnet': 0.25  # Low-level visual features
            }
        
        logger.info("Ensemble feature extractor initialized successfully")

    def _extract_dinov2_features(self, image: Image.Image) -> np.ndarray:
        """Extract DINOv2 features from image."""
        inputs = self.processors['dinov2'](images=image, return_tensors="pt")
        pixel_values = inputs['pixel_values'].to(self.device)
        
        with torch.no_grad():
            outputs = self.models['dinov2'](pixel_values)
            # Use CLS token embedding
            features = outputs.last_hidden_state[:, 0, :].squeeze().cpu().numpy()
        
        return features

    def _extract_clip_features(self, image: Image.Image) -> np.ndarray:
        """Extract CLIP vision features from image."""
        inputs = self.processors['clip'](images=image, return_tensors="pt")
        pixel_values = inputs['pixel_values'].to(self.device)
        
        with torch.no_grad():
            outputs = self.models['clip'](pixel_values)
            features = outputs.pooler_output.squeeze().cpu().numpy()
        
        return features

    def _extract_resnet_features(self, image: Image.Image) -> np.ndarray:
        """Extract ResNet features from image."""
        # Convert PIL to tensor
        tensor = self.processors['resnet'](image).unsqueeze(0).to(self.device)
        
        with torch.no_grad():
            features = self.models['resnet'](tensor).squeeze().cpu().numpy()
        
        return features

    def _fuse_features(self, feature_dict: Dict[str, np.ndarray]) -> np.ndarray:
        """
        Fuse features from multiple models using the specified fusion strategy.
        """
        if self.feature_fusion == "concat":
            # Simple concatenation
            features = []
            for model_name in ['dinov2', 'clip', 'resnet']:
                if model_name in feature_dict:
                    features.append(feature_dict[model_name])
            return np.concatenate(features)
            
        elif self.feature_fusion == "weighted_concat":
            # Weighted concatenation with L2 normalization
            features = []
            for model_name in ['dinov2', 'clip', 'resnet']:
                if model_name in feature_dict:
                    feat = feature_dict[model_name]
                    # L2 normalize individual features
                    feat = feat / (np.linalg.norm(feat) + 1e-8)
                    # Apply weight
                    weight = self.fusion_weights.get(model_name, 1.0)
                    feat = feat * weight
                    features.append(feat)
            
            fused = np.concatenate(features)
            # Final L2 normalization
            return fused / (np.linalg.norm(fused) + 1e-8)
        
        else:
            raise ValueError(f"Unknown fusion method: {self.feature_fusion}")

    @torch.no_grad()
    def extract_features(self, image: Union[str, Path, Image.Image]) -> List[float]:
        """
        Extract ensemble features from an image.
        
        Args:
            image: Path to image file or PIL Image object
            
        Returns:
            List of floats representing the fused feature vector
        """
        # Load and preprocess image
        if isinstance(image, (str, Path)):
            image_path = Path(image)
            if not image_path.is_file():
                raise FileNotFoundError(f"Image file not found: {image_path}")
            img = Image.open(image_path).convert("RGB")
        elif isinstance(image, Image.Image):
            img = image.convert("RGB")
        else:
            raise TypeError("Image must be a file path or PIL Image object")
        
        # Extract features from each model
        feature_dict = {}
        
        if 'dinov2' in self.models:
            feature_dict['dinov2'] = self._extract_dinov2_features(img)
            
        if 'clip' in self.models:
            feature_dict['clip'] = self._extract_clip_features(img)
            
        if 'resnet' in self.models:
            feature_dict['resnet'] = self._extract_resnet_features(img)
        
        # Fuse features
        fused_features = self._fuse_features(feature_dict)
        
        return fused_features.tolist()

    def get_feature_dimension(self) -> int:
        """Return the total feature dimension."""
        return self.total_feature_dim

    def get_model_info(self) -> Dict[str, any]:
        """Return information about loaded models."""
        return {
            "models": list(self.models.keys()),
            "feature_dimensions": self.feature_dims,
            "total_dimension": self.total_feature_dim,
            "fusion_method": self.feature_fusion,
            "device": str(self.device)
        }


class AdvancedSimilarityMetrics:
    """
    Advanced similarity metrics beyond simple cosine similarity.
    """
    
    @staticmethod
    def cosine_similarity(feat1: np.ndarray, feat2: np.ndarray) -> float:
        """Standard cosine similarity."""
        return np.dot(feat1, feat2) / (np.linalg.norm(feat1) * np.linalg.norm(feat2) + 1e-8)
    
    @staticmethod
    def euclidean_similarity(feat1: np.ndarray, feat2: np.ndarray) -> float:
        """Euclidean distance converted to similarity (0-1 range)."""
        distance = np.linalg.norm(feat1 - feat2)
        return 1.0 / (1.0 + distance)
    
    @staticmethod
    def manhattan_similarity(feat1: np.ndarray, feat2: np.ndarray) -> float:
        """Manhattan distance converted to similarity.""" 
        distance = np.sum(np.abs(feat1 - feat2))
        return 1.0 / (1.0 + distance)
    
    @staticmethod
    def pearson_similarity(feat1: np.ndarray, feat2: np.ndarray) -> float:
        """Pearson correlation coefficient."""
        return float(np.corrcoef(feat1, feat2)[0, 1])
    
    @staticmethod
    def weighted_similarity(feat1: np.ndarray, feat2: np.ndarray, 
                          weights: Dict[str, float] = None) -> float:
        """
        Weighted combination of multiple similarity metrics.
        """
        if weights is None:
            weights = {
                'cosine': 0.5,
                'euclidean': 0.3,
                'pearson': 0.2
            }
        
        similarities = {
            'cosine': AdvancedSimilarityMetrics.cosine_similarity(feat1, feat2),
            'euclidean': AdvancedSimilarityMetrics.euclidean_similarity(feat1, feat2),
            'pearson': AdvancedSimilarityMetrics.pearson_similarity(feat1, feat2)
        }
        
        weighted_sim = sum(similarities[metric] * weight 
                          for metric, weight in weights.items() 
                          if metric in similarities)
        
        return weighted_sim


class CategoryAwareSearch:
    """
    Category-aware similarity search with smart filtering and re-ranking.
    """
    
    def __init__(self, boost_same_category: float = 1.2, 
                 penalize_different_category: float = 0.8):
        self.boost_same_category = boost_same_category
        self.penalize_different_category = penalize_different_category
    
    def adjust_similarity_by_category(self, similarity: float, 
                                    query_category: str, 
                                    result_category: str) -> float:
        """
        Adjust similarity score based on category matching.
        """
        if query_category == result_category:
            return min(1.0, similarity * self.boost_same_category)
        else:
            return similarity * self.penalize_different_category
    
    def rerank_results(self, results: List[Dict], 
                      query_category: str = None) -> List[Dict]:
        """
        Re-rank search results using advanced criteria.
        """
        if not query_category:
            return results
        
        # Adjust scores based on category
        for result in results:
            result_category = result.get('metadata', {}).get('category', 'unknown')
            original_score = result['score']
            adjusted_score = self.adjust_similarity_by_category(
                original_score, query_category, result_category
            )
            result['adjusted_score'] = adjusted_score
            result['category_match'] = (query_category == result_category)
        
        # Sort by adjusted score
        results.sort(key=lambda x: x.get('adjusted_score', x['score']), reverse=True)
        
        return results


# Example usage and testing
if __name__ == "__main__":
    # Test the ensemble extractor
    extractor = EnsembleFeatureExtractor(
        device='cpu',  # Use CPU for testing
        enable_dinov2=True,
        enable_clip=True,
        enable_resnet=False  # Disable ResNet for faster testing
    )
    
    print("Model info:", extractor.get_model_info())
    
    # Test with a sample image if available
    sample_images = Path("sample_images")
    if sample_images.exists():
        sample_imgs = list(sample_images.glob("*.jpg"))[:1]
        if sample_imgs:
            features = extractor.extract_features(sample_imgs[0])
            print(f"Extracted {len(features)} features from {sample_imgs[0].name}")
    
    print("Ensemble feature extractor test completed!")
