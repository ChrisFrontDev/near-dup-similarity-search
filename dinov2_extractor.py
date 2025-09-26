"""DINOv2 feature extraction module for image embeddings."""

import torch
import torch.nn.functional as F
from transformers import AutoImageProcessor, AutoModel
from PIL import Image
import numpy as np
from typing import Union, List
import logging

from config import settings

logger = logging.getLogger(__name__)


class DINOv2FeatureExtractor:
    """DINOv2 model wrapper for extracting image features."""
    
    def __init__(self, model_name: str = None, device: str = None):
        """Initialize the DINOv2 feature extractor.
        
        Args:
            model_name: HuggingFace model name (e.g., 'facebook/dinov2-base')
            device: Device to run the model on ('cpu', 'cuda', or 'auto')
        """
        self.model_name = model_name or settings.dinov2_model
        
        # Auto-detect device if not specified
        if device is None or device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
        else:
            self.device = device
            
        logger.info(f"Initializing DINOv2 model: {self.model_name} on {self.device}")
        
        # Load processor and model
        self.processor = AutoImageProcessor.from_pretrained(self.model_name)
        self.model = AutoModel.from_pretrained(self.model_name)
        self.model.to(self.device)
        self.model.eval()
        
        logger.info("DINOv2 model loaded successfully")
    
    def preprocess_image(self, image: Union[str, Image.Image, np.ndarray]) -> Image.Image:
        """Preprocess image for DINOv2 model.
        
        Args:
            image: Input image (file path, PIL Image, or numpy array)
            
        Returns:
            Preprocessed PIL Image
        """
        if isinstance(image, str):
            # Load from file path
            image = Image.open(image).convert('RGB')
        elif isinstance(image, np.ndarray):
            # Convert numpy array to PIL Image
            image = Image.fromarray(image).convert('RGB')
        elif not isinstance(image, Image.Image):
            raise ValueError(f"Unsupported image type: {type(image)}")
        
        # Resize if too large
        if max(image.size) > settings.max_image_size:
            ratio = settings.max_image_size / max(image.size)
            new_size = tuple(int(dim * ratio) for dim in image.size)
            image = image.resize(new_size, Image.Resampling.LANCZOS)
        
        return image
    
    def extract_features(self, image: Union[str, Image.Image, np.ndarray]) -> np.ndarray:
        """Extract features from a single image.
        
        Args:
            image: Input image (file path, PIL Image, or numpy array)
            
        Returns:
            Feature vector as numpy array
        """
        # Preprocess image
        pil_image = self.preprocess_image(image)
        
        # Process image for model
        inputs = self.processor(images=pil_image, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        # Extract features
        with torch.no_grad():
            outputs = self.model(**inputs)
            # Use the CLS token (first token) as the image representation
            features = outputs.last_hidden_state[:, 0, :]  # Shape: (1, hidden_size)
            
            # Normalize features for better similarity computation
            features = F.normalize(features, p=2, dim=1)
            
        return features.cpu().numpy().flatten()
    
    def extract_features_batch(self, images: List[Union[str, Image.Image, np.ndarray]]) -> np.ndarray:
        """Extract features from multiple images in batch.
        
        Args:
            images: List of input images
            
        Returns:
            Feature matrix as numpy array (n_images, feature_dim)
        """
        # Preprocess all images
        pil_images = [self.preprocess_image(img) for img in images]
        
        # Process images for model
        inputs = self.processor(images=pil_images, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        # Extract features
        with torch.no_grad():
            outputs = self.model(**inputs)
            # Use the CLS token (first token) as the image representation
            features = outputs.last_hidden_state[:, 0, :]  # Shape: (batch_size, hidden_size)
            
            # Normalize features for better similarity computation
            features = F.normalize(features, p=2, dim=1)
            
        return features.cpu().numpy()
    
    def compute_similarity(self, features1: np.ndarray, features2: np.ndarray) -> float:
        """Compute cosine similarity between two feature vectors.
        
        Args:
            features1: First feature vector
            features2: Second feature vector
            
        Returns:
            Cosine similarity score (0-1)
        """
        # Ensure features are normalized
        features1 = features1 / np.linalg.norm(features1)
        features2 = features2 / np.linalg.norm(features2)
        
        return float(np.dot(features1, features2))
    
    def get_feature_dimension(self) -> int:
        """Get the dimension of the feature vectors."""
        # This is model-dependent, but we can get it from the model config
        return self.model.config.hidden_size
