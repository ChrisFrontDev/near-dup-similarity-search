"""
Model Factory for creating different vision models based on configuration.
Supports DINOv2 variants, SigLIP, EVA-02, and CLIP models.
"""

import logging
import threading
from dataclasses import dataclass
from typing import Dict, Any, Optional, List, Union
from pathlib import Path

import torch
import numpy as np
from PIL import Image
from transformers import AutoImageProcessor, AutoModel, CLIPProcessor, CLIPVisionModel

logger = logging.getLogger(__name__)

@dataclass
class ModelConfig:
    """Configuration for a specific vision model."""
    model_name: str
    model_type: str  # 'dinov2', 'clip', 'siglip', 'eva02'
    feature_dim: int
    description: str = ""

# Available model configurations
AVAILABLE_MODELS = {
    'dinov2-small': ModelConfig(
        model_name='facebook/dinov2-small',
        model_type='dinov2',
        feature_dim=384,
        description='DINOv2 Small - Fastest'
    ),
    'dinov2-base': ModelConfig(
        model_name='facebook/dinov2-base', 
        model_type='dinov2',
        feature_dim=768,
        description='DINOv2 Base - Balanced'
    ),
    'dinov2-large': ModelConfig(
        model_name='facebook/dinov2-large',
        model_type='dinov2', 
        feature_dim=1024,
        description='DINOv2 Large - Better quality'
    ),
    'dinov2-giant': ModelConfig(
        model_name='facebook/dinov2-giant',
        model_type='dinov2',
        feature_dim=1536,
        description='DINOv2 Giant - Maximum quality'
    ),
    'clip-base': ModelConfig(
        model_name='openai/clip-vit-base-patch32',
        model_type='clip',
        feature_dim=768,
        description='CLIP Base - Good general purpose'
    ),
    'clip-large': ModelConfig(
        model_name='openai/clip-vit-large-patch14',
        model_type='clip',
        feature_dim=768,
        description='CLIP Large - Better quality'
    ),
    'siglip-base': ModelConfig(
        model_name='google/siglip-base-patch16-512',
        model_type='siglip',
        feature_dim=768,
        description='SigLIP Base - Better than CLIP for similarity'
    ),
    'siglip-so400m': ModelConfig(
        model_name='google/siglip-so400m-patch14-384',
        model_type='siglip',
        feature_dim=1152,
        description='SigLIP SO400M - Excellent for fine-grained similarity'
    ),
    'eva02-large': ModelConfig(
        model_name='timm/eva02_large_patch14_448.mim_m38m_ft_in22k_in1k',
        model_type='eva02',
        feature_dim=1024,
        description='EVA-02 Large - State-of-the-art Vision Transformer'
    )
}

class ModelMappingManager:
    """
    Thread-safe singleton manager for model mappings to ensure consistency across all module instances.
    This fixes the synchronization issue where different imports had stale global data.
    
    Thread safety features:
    - Double-checked locking for singleton initialization
    - Lock-protected read/write operations on mappings dictionary
    - Atomic file operations with proper error handling
    """
    _instance = None
    _lock = threading.Lock()  # Class-level lock for singleton creation
    
    def __new__(cls):
        # Double-checked locking pattern for thread-safe singleton
        if cls._instance is None:
            with cls._lock:
                # Check again inside lock to prevent race condition
                if cls._instance is None:
                    cls._instance = super(ModelMappingManager, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        # Only initialize once, protected by the class lock
        if not getattr(self, '_initialized', False):
            with self._lock:
                # Double-check inside lock
                if not getattr(self, '_initialized', False):
                    self._mappings = {}
                    self._data_lock = threading.RLock()  # Instance-level lock for data operations (reentrant)
                    self._load_mappings()
                    self._initialized = True
                    logger.info(
                        "ModelMappingManager singleton initialized",
                        extra={"mapping_count": len(self._mappings)}
                    )
    
    def _load_mappings(self):
        """Load index model mappings from JSON file (thread-safe)."""
        import json
        from pathlib import Path
        
        mapping_file = Path("config/index_model_mappings.json")
        
        # No lock needed here as this is only called during initialization
        if mapping_file.exists():
            try:
                with open(mapping_file, 'r') as f:
                    loaded_mappings = json.load(f)
                
                # Validate loaded data
                if not isinstance(loaded_mappings, dict):
                    logger.error("[ModelMappingManager] Invalid mapping file format, expected dict")
                    self._mappings = {}
                    return
                
                self._mappings = loaded_mappings
                logger.info(
                    "Model mappings loaded from file",
                    extra={
                        "mapping_file": str(mapping_file),
                        "index_count": len(self._mappings),
                        "indexes": list(self._mappings.keys())
                    }
                )
            except json.JSONDecodeError as e:
                logger.error(
                    "Failed to parse model mappings JSON",
                    extra={"error": str(e), "file": str(mapping_file)}
                )
                self._mappings = {}
            except Exception as e:
                logger.error(
                    "Failed to load model mappings",
                    extra={"error": str(e), "error_type": type(e).__name__}
                )
                self._mappings = {}
        else:
            logger.warning(
                "Model mappings file not found, starting with empty mappings",
                extra={"expected_path": str(mapping_file)}
            )
            self._mappings = {}
    
    def _save_mappings(self):
        """Save index model mappings to file for persistence (thread-safe)."""
        import json
        from pathlib import Path
        
        mappings_file = Path('config/index_model_mappings.json')
        
        # Ensure config directory exists
        mappings_file.parent.mkdir(parents=True, exist_ok=True)
        
        try:
            # Create a copy to avoid holding lock during I/O
            with self._data_lock:
                mappings_copy = self._mappings.copy()
            
            # Atomic write: write to temp file then rename
            temp_file = mappings_file.with_suffix('.json.tmp')
            with open(temp_file, 'w') as f:
                json.dump(mappings_copy, f, indent=2, sort_keys=True)
            
            # Atomic rename (POSIX guarantees atomicity)
            temp_file.replace(mappings_file)
            
            logger.info(
                "Model mappings saved to file",
                extra={
                    "file": str(mappings_file),
                    "mapping_count": len(mappings_copy)
                }
            )
        except Exception as e:
            logger.error(
                "Failed to save model mappings",
                extra={
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "file": str(mappings_file)
                }
            )
    
    def get_mapping(self, index_name: str) -> List[str]:
        """Get model configuration for an index (thread-safe)."""
        with self._data_lock:
            return self._mappings.get(index_name, ["MISSING_CONFIG"])
    
    def has_mapping(self, index_name: str) -> bool:
        """Check if an index has a mapping (thread-safe)."""
        with self._data_lock:
            return index_name in self._mappings
    
    def store_mapping(self, index_name: str, model_configs: List[str]):
        """Store model configuration mapping for an index (thread-safe)."""
        with self._data_lock:
            self._mappings[index_name] = model_configs
            self._save_mappings()  # Save inside lock to ensure consistency
            logger.info(
                "Model mapping stored",
                extra={
                    "index_name": index_name,
                    "model_configs": model_configs,
                    "total_mappings": len(self._mappings)
                }
            )
    
    def remove_mapping(self, index_name: str):
        """Remove model configuration mapping for an index (thread-safe)."""
        with self._data_lock:
            if index_name in self._mappings:
                removed_config = self._mappings.pop(index_name)
                self._save_mappings()  # Save inside lock to ensure consistency
                logger.info(
                    "Model mapping removed",
                    extra={
                        "index_name": index_name,
                        "removed_config": removed_config,
                        "remaining_mappings": len(self._mappings)
                    }
                )
            else:
                logger.warning(
                    "Attempted to remove non-existent mapping",
                    extra={"index_name": index_name}
                )
    
    def get_all_mappings(self) -> Dict[str, List[str]]:
        """Get a copy of all model mappings (thread-safe)."""
        with self._data_lock:
            return self._mappings.copy()
    
    def reload_from_file(self):
        """Reload mappings from file (thread-safe, for manual refresh)."""
        with self._data_lock:
            logger.info("Reloading model mappings from file")
            old_count = len(self._mappings)
            self._load_mappings()
            new_count = len(self._mappings)
            logger.info(
                "Model mappings reloaded",
                extra={
                    "old_count": old_count,
                    "new_count": new_count,
                    "changed": old_count != new_count
                }
            )

# Global instance - but now it's properly synchronized
_mapping_manager = ModelMappingManager()

def load_index_model_mappings():
    """Legacy function for backwards compatibility."""
    _mapping_manager.reload_from_file()
    return True

# For backwards compatibility
index_model_mapping = _mapping_manager.get_all_mappings()

class ConfigurableFeatureExtractor:
    """
    Configurable feature extractor that can use different models
    based on the specified configuration.
    """
    
    def __init__(self, model_configs: List[str], device: str = 'cpu', feature_fusion: str = 'weighted_concat'):
        """
        Initialize with configurable models.
        
        Args:
            model_configs: List of model config keys (e.g., ['dinov2-large', 'clip-base'])
            device: Device to run models on
            feature_fusion: Method for combining features
        """
        self.device = torch.device(device)
        self.feature_fusion = feature_fusion
        self.models = {}
        self.processors = {}
        self.model_configs = {}
        self._optimal_batch_size = None  # Cache for calculated batch size
        
        logger.info(
            "Initializing configurable feature extractor",
            extra={
                "device": str(self.device),
                "device_type": self.device.type,
                "model_count": len(model_configs),
                "models": model_configs,
                "feature_fusion": feature_fusion
            }
        )
        
        # Load each specified model - NO SILENT SKIPS!
        failed_models = []
        unknown_models = []
        
        for model_key in model_configs:
            if model_key not in AVAILABLE_MODELS:
                unknown_models.append(model_key)
                continue
                
            config = AVAILABLE_MODELS[model_key]
            self.model_configs[model_key] = config
            
            logger.info(f"Loading {config.description}...")
            
            try:
                if config.model_type == 'dinov2':
                    self._load_dinov2_model(model_key, config)
                elif config.model_type == 'clip':
                    self._load_clip_model(model_key, config)
                elif config.model_type == 'siglip':
                    self._load_siglip_model(model_key, config)
                elif config.model_type == 'eva02':
                    self._load_eva02_model(model_key, config)
                else:
                    error_msg = f"Unsupported model type: {config.model_type}"
                    logger.error(error_msg)
                    failed_models.append(model_key)
                    
            except Exception as e:
                logger.error(f"Failed to load {model_key}: {e}")
                failed_models.append(model_key)
        
        # STRICT VALIDATION - NO SILENT FAILURES!
        if unknown_models:
            error_msg = f"❌ CRITICAL: Unknown model configurations: {unknown_models}. Available models: {list(AVAILABLE_MODELS.keys())}"
            logger.error(error_msg)
            raise ValueError(error_msg)
            
        if failed_models:
            error_msg = f"❌ CRITICAL: Failed to load models: {failed_models}. All models must load successfully."
            logger.error(error_msg)
            raise RuntimeError(error_msg)
            
        if not self.model_configs:
            error_msg = f"❌ CRITICAL: No models were successfully loaded from {model_configs}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        
        # Calculate total feature dimension
        self.total_feature_dim = sum(config.feature_dim for config in self.model_configs.values())
        
        # Initialize fusion weights
        if feature_fusion == "weighted_concat" and len(self.model_configs) > 1:
            # Equal weights for simplicity, can be optimized later
            weight_per_model = 1.0 / len(self.model_configs)
            self.fusion_weights = {key: weight_per_model for key in self.model_configs.keys()}
        
        logger.info(
            "Feature extractor initialized successfully",
            extra={
                "loaded_models": list(self.model_configs.keys()),
                "total_feature_dimension": self.total_feature_dim,
                "fusion_weights": getattr(self, 'fusion_weights', None)
            }
        )
    
    def _calculate_optimal_batch_size(self) -> int:
        """Calculate optimal batch size based on available hardware resources.
        
        Returns:
            Recommended batch size for feature extraction
        """
        if self._optimal_batch_size is not None:
            return self._optimal_batch_size
        
        try:
            if self.device.type == 'cuda':
                # Calculate based on GPU memory
                import torch
                if torch.cuda.is_available():
                    # Get GPU memory in GB
                    gpu_memory_gb = torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)
                    
                    # Estimate based on GPU memory and model size
                    # Conservative estimates:
                    # - Small models (< 500D): 32 batch size per 8GB
                    # - Medium models (500-1000D): 16 batch size per 8GB
                    # - Large models (> 1000D): 8 batch size per 8GB
                    
                    if self.total_feature_dim < 500:
                        base_batch = 32
                    elif self.total_feature_dim < 1000:
                        base_batch = 16
                    else:
                        base_batch = 8
                    
                    # Scale with available memory
                    memory_scale = max(1, int(gpu_memory_gb / 8))
                    optimal_batch = base_batch * memory_scale
                    
                    # Clamp to reasonable range
                    optimal_batch = min(64, max(4, optimal_batch))
                    
                    logger.info(
                        "Calculated optimal GPU batch size",
                        extra={
                            "gpu_memory_gb": f"{gpu_memory_gb:.1f}",
                            "total_feature_dim": self.total_feature_dim,
                            "optimal_batch_size": optimal_batch
                        }
                    )
                    self._optimal_batch_size = optimal_batch
                    return optimal_batch
                    
            # CPU or fallback
            # Conservative batch size for CPU
            if self.total_feature_dim < 500:
                cpu_batch = 8
            elif self.total_feature_dim < 1000:
                cpu_batch = 4
            else:
                cpu_batch = 2
            
            logger.info(
                "Using CPU batch size",
                extra={
                    "total_feature_dim": self.total_feature_dim,
                    "optimal_batch_size": cpu_batch
                }
            )
            self._optimal_batch_size = cpu_batch
            return cpu_batch
            
        except Exception as e:
            logger.warning(
                "Failed to calculate optimal batch size, using default",
                extra={"error": str(e), "default_batch_size": 8}
            )
            self._optimal_batch_size = 8
            return 8
    
    def _load_dinov2_model(self, model_key: str, config: ModelConfig):
        """Load a DINOv2 model variant."""
        logger.info(f"Loading DINOv2 model: {config.model_name}")
        self.processors[model_key] = AutoImageProcessor.from_pretrained(config.model_name)
        self.models[model_key] = AutoModel.from_pretrained(config.model_name).to(self.device)
        self.models[model_key].eval()
        logger.info(f"✓ DINOv2 model loaded: {model_key}")
    
    def _load_clip_model(self, model_key: str, config: ModelConfig):
        """Load a CLIP model variant."""
        logger.info(f"Loading CLIP model: {config.model_name}")
        self.processors[model_key] = CLIPProcessor.from_pretrained(config.model_name)
        self.models[model_key] = CLIPVisionModel.from_pretrained(config.model_name).to(self.device)
        self.models[model_key].eval()
        logger.info(f"✓ CLIP model loaded: {model_key}")
    
    def _load_siglip_model(self, model_key: str, config: ModelConfig):
        """Load a SigLIP model."""
        logger.info(f"Loading SigLIP model: {config.model_name}")
        # SigLIP uses the same interface as CLIP in transformers
        try:
            from transformers import SiglipVisionModel, SiglipProcessor
            self.processors[model_key] = SiglipProcessor.from_pretrained(config.model_name)
            self.models[model_key] = SiglipVisionModel.from_pretrained(config.model_name).to(self.device)
            self.models[model_key].eval()
            logger.info(f"✓ SigLIP model loaded: {model_key}")
        except ImportError:
            logger.warning("SigLIP not available in this transformers version, falling back to CLIP interface")
            # Fallback to CLIP interface if SigLIP classes not available
            self.processors[model_key] = CLIPProcessor.from_pretrained(config.model_name)
            self.models[model_key] = CLIPVisionModel.from_pretrained(config.model_name).to(self.device)
            self.models[model_key].eval()
            logger.info(f"✓ SigLIP model loaded (via CLIP interface): {model_key}")
    
    def _load_eva02_model(self, model_key: str, config: ModelConfig):
        """Load an EVA-02 model."""
        logger.info(f"Loading EVA-02 model: {config.model_name}")
        # EVA-02 through timm - requires special handling
        try:
            import timm
            self.models[model_key] = timm.create_model(
                config.model_name.replace('timm/', ''), 
                pretrained=True,
                num_classes=0  # Remove classification head
            ).to(self.device)
            self.models[model_key].eval()
            # EVA-02 doesn't need a separate processor, we'll handle preprocessing manually
            self.processors[model_key] = None
            logger.info(f"✓ EVA-02 model loaded: {model_key}")
        except ImportError:
            logger.error("timm library required for EVA-02 models")
            raise
    
    def _extract_features_from_model(self, model_key: str, image: Image.Image) -> np.ndarray:
        """Extract features from a specific model."""
        config = self.model_configs[model_key]
        
        if config.model_type == 'dinov2':
            return self._extract_dinov2_features(model_key, image)
        elif config.model_type in ['clip', 'siglip']:
            return self._extract_clip_like_features(model_key, image)
        elif config.model_type == 'eva02':
            return self._extract_eva02_features(model_key, image)
        else:
            raise ValueError(f"Unknown model type: {config.model_type}")
    
    def _extract_dinov2_features(self, model_key: str, image: Image.Image) -> np.ndarray:
        """Extract DINOv2 features."""
        inputs = self.processors[model_key](images=image, return_tensors="pt")
        pixel_values = inputs['pixel_values'].to(self.device)
        
        with torch.no_grad():
            outputs = self.models[model_key](pixel_values)
            # Use CLS token embedding
            features = outputs.last_hidden_state[:, 0, :].squeeze().cpu().numpy()
        
        return features
    
    def _extract_clip_like_features(self, model_key: str, image: Image.Image) -> np.ndarray:
        """Extract CLIP/SigLIP features."""
        inputs = self.processors[model_key](images=image, return_tensors="pt")
        pixel_values = inputs['pixel_values'].to(self.device)
        
        with torch.no_grad():
            outputs = self.models[model_key](pixel_values)
            features = outputs.pooler_output.squeeze().cpu().numpy()
        
        return features
    
    def _extract_eva02_features(self, model_key: str, image: Image.Image) -> np.ndarray:
        """Extract EVA-02 features."""
        import torchvision.transforms as transforms
        
        # EVA-02 preprocessing
        transform = transforms.Compose([
            transforms.Resize((448, 448)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])
        
        input_tensor = transform(image).unsqueeze(0).to(self.device)
        
        with torch.no_grad():
            features = self.models[model_key](input_tensor).squeeze().cpu().numpy()
        
        return features
    
    @torch.no_grad()
    def extract_features(self, image) -> List[float]:
        """
        Extract features using all configured models and fuse them.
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
        
        # Extract features from each model - NO SILENT FAILURES!
        feature_dict = {}
        failed_models = []
        
        for model_key in self.model_configs.keys():
            try:
                features = self._extract_features_from_model(model_key, img)
                feature_dict[model_key] = features
            except Exception as e:
                logger.error(f"Failed to extract features from {model_key}: {e}")
                failed_models.append(model_key)
        
        # STRICT VALIDATION - ALL MODELS MUST SUCCEED!
        if failed_models:
            error_msg = f"❌ CRITICAL: Feature extraction failed for models: {failed_models}. All configured models must work."
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        
        if len(feature_dict) == 0:
            error_msg = f"❌ CRITICAL: No features extracted from any of the {len(self.model_configs)} configured models"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
            
        # Validate we got features from ALL configured models
        expected_models = set(self.model_configs.keys())
        actual_models = set(feature_dict.keys())
        if expected_models != actual_models:
            missing = expected_models - actual_models
            error_msg = f"❌ CRITICAL: Missing features from models: {missing}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)
        
        # Fuse features
        if len(feature_dict) == 1:
            # Single model - no fusion needed
            fused_features = list(feature_dict.values())[0]
        else:
            # Multiple models - apply fusion
            fused_features = self._fuse_features(feature_dict)
        
        return fused_features.tolist()
    
    @torch.no_grad()
    def extract_features_batch(self, images: List[Union[str, Path, Image.Image]], 
                              max_batch_size: int = None) -> List[List[float]]:
        """
        Extract features from a batch of images for better performance.
        
        Args:
            images: List of image paths or PIL Images
            max_batch_size: Maximum number of images to process at once (auto-calculated if None)
            
        Returns:
            List of feature vectors for each image
        """
        if not images:
            return []
        
        # Auto-calculate optimal batch size if not provided
        if max_batch_size is None:
            max_batch_size = self._calculate_optimal_batch_size()
        
        results = []
        total_batches = (len(images) + max_batch_size - 1) // max_batch_size
        
        logger.info(
            "Starting batch feature extraction",
            extra={
                "total_images": len(images),
                "batch_size": max_batch_size,
                "total_batches": total_batches,
                "device": str(self.device)
            }
        )
        
        for batch_idx in range(total_batches):
            start_idx = batch_idx * max_batch_size
            end_idx = min((batch_idx + 1) * max_batch_size, len(images))
            batch_images = images[start_idx:end_idx]
            
            # Load and preprocess batch of images
            batch_pil_images = []
            for image in batch_images:
                try:
                    if isinstance(image, (str, Path)):
                        image_path = Path(image)
                        if not image_path.is_file():
                            logger.error(f"Image file not found: {image_path}")
                            results.append(None)
                            continue
                        img = Image.open(image_path).convert("RGB")
                    elif isinstance(image, Image.Image):
                        img = image.convert("RGB")
                    else:
                        logger.error(f"Invalid image type: {type(image)}")
                        results.append(None)
                        continue
                    
                    batch_pil_images.append(img)
                    
                except Exception as e:
                    logger.error(f"Error loading image {image}: {e}")
                    results.append(None)
                    continue
            
            if not batch_pil_images:
                # All images in batch failed to load
                continue
            
            # Extract features for each model in batch
            batch_feature_dicts = [{} for _ in range(len(batch_pil_images))]
            
            for model_key in self.model_configs.keys():
                try:
                    # Process batch of images through this model
                    batch_features = self._extract_features_batch_from_model(model_key, batch_pil_images)
                    
                    for i, features in enumerate(batch_features):
                        if features is not None:
                            batch_feature_dicts[i][model_key] = features
                            
                except Exception as e:
                    logger.error(f"Failed to extract batch features from {model_key}: {e}")
            
            # Fuse features for each image in batch
            for feature_dict in batch_feature_dicts:
                try:
                    if len(feature_dict) == 0:
                        # No successful feature extractions
                        results.append(None)
                    elif len(feature_dict) == 1:
                        # Single model - no fusion needed
                        fused_features = list(feature_dict.values())[0]
                        results.append(fused_features.tolist())
                    else:
                        # Multiple models - apply fusion
                        fused_features = self._fuse_features(feature_dict)
                        results.append(fused_features.tolist())
                        
                except Exception as e:
                    logger.error(f"Error fusing features: {e}")
                    results.append(None)
        
        return results
    
    def _extract_features_batch_from_model(self, model_key: str, images: List[Image.Image]) -> List[Optional[np.ndarray]]:
        """Extract features from a batch of images using a specific model."""
        if not images:
            return []
        
        try:
            # Preprocess batch of images based on model type
            if model_key.startswith('clip'):
                # CLIP models use processor for batch processing
                inputs = self.processors[model_key](images=images, return_tensors="pt").to(self.device)
                with torch.no_grad():
                    batch_features = self.models[model_key](**inputs).last_hidden_state.mean(dim=1).cpu().numpy()
            elif model_key.startswith('eva02'):
                # EVA-02 models need manual preprocessing (no processor)
                import torchvision.transforms as transforms
                transform = transforms.Compose([
                    transforms.Resize((448, 448)),
                    transforms.ToTensor(),
                    transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
                ])
                
                batch_tensors = []
                for img in images:
                    input_tensor = transform(img).unsqueeze(0).to(self.device)
                    batch_tensors.append(input_tensor)
                
                # Stack tensors for batch processing
                batch_tensor = torch.cat(batch_tensors, dim=0)
                
                with torch.no_grad():
                    batch_features = self.models[model_key](batch_tensor).squeeze().cpu().numpy()
                    
                    # Ensure 2D array (batch_size, feature_dim)
                    if batch_features.ndim == 1 and len(images) == 1:
                        batch_features = batch_features.reshape(1, -1)
            else:
                # Other models (DINOv2, SigLIP) that have processors
                batch_tensors = []
                for img in images:
                    input_tensor = self.processors[model_key](images=img, return_tensors="pt")["pixel_values"].to(self.device)
                    batch_tensors.append(input_tensor)
                
                # Stack tensors for batch processing
                batch_tensor = torch.cat(batch_tensors, dim=0)
                
                with torch.no_grad():
                    batch_features = self.models[model_key](batch_tensor).squeeze().cpu().numpy()
                    
                    # Ensure 2D array (batch_size, feature_dim)
                    if batch_features.ndim == 1 and len(images) == 1:
                        batch_features = batch_features.reshape(1, -1)
            
            # Split batch results into individual feature vectors
            return [batch_features[i] for i in range(len(images))]
            
        except Exception as e:
            logger.error(f"Batch feature extraction failed for {model_key}: {e}")
            # Fallback to individual processing
            results = []
            for img in images:
                try:
                    features = self._extract_features_from_model(model_key, img)
                    results.append(features)
                except Exception as e2:
                    logger.error(f"Individual fallback also failed for {model_key}: {e2}")
                    results.append(None)
            return results
    
    def _fuse_features(self, feature_dict: Dict[str, np.ndarray]) -> np.ndarray:
        """Fuse features from multiple models."""
        if len(feature_dict) == 0:
            raise ValueError("Cannot fuse features from empty feature dictionary")
            
        if self.feature_fusion == "concat":
            # Simple concatenation
            features = [feature_dict[key] for key in sorted(feature_dict.keys())]
            return np.concatenate(features)
            
        elif self.feature_fusion == "weighted_concat":
            # Weighted concatenation with L2 normalization
            features = []
            for key in sorted(feature_dict.keys()):
                feat = feature_dict[key]
                # L2 normalize individual features
                feat = feat / (np.linalg.norm(feat) + 1e-8)
                # Apply weight
                weight = self.fusion_weights.get(key, 1.0)
                feat = feat * weight
                features.append(feat)
            
            fused = np.concatenate(features)
            # Final L2 normalization
            return fused / (np.linalg.norm(fused) + 1e-8)
        
        else:
            raise ValueError(f"Unknown fusion method: {self.feature_fusion}")
    
    def get_feature_dimension(self) -> int:
        """Return the total feature dimension."""
        return self.total_feature_dim
    
    def get_model_info(self) -> Dict[str, Any]:
        """Return information about loaded models."""
        return {
            "models": list(self.model_configs.keys()),
            "model_configs": {k: {
                "name": v.model_name,
                "type": v.model_type, 
                "feature_dim": v.feature_dim,
                "description": v.description
            } for k, v in self.model_configs.items()},
            "total_dimension": self.total_feature_dim,
            "fusion_method": self.feature_fusion,
            "device": str(self.device)
        }


def create_feature_extractor_for_index(index_name: str, device: str = 'cpu') -> ConfigurableFeatureExtractor:
    """
    Create a feature extractor based on index name.
    Maps index names to appropriate model configurations.
    """
    # Use singleton manager instead of global variable
    if _mapping_manager.has_mapping(index_name):
        model_configs = _mapping_manager.get_mapping(index_name)
        logger.info(f"Creating feature extractor for index '{index_name}' with saved models: {model_configs}")
    else:
        # NO MORE GUESSING! Require explicit model configuration
        error_msg = f"Index '{index_name}' has no saved model configuration. Please create the index properly with explicit model_configs."
        logger.error(error_msg)
        raise ValueError(error_msg)
    
    return ConfigurableFeatureExtractor(
        model_configs=model_configs,
        device=device,
        feature_fusion='weighted_concat'
    )


def list_available_models() -> Dict[str, ModelConfig]:
    """Return all available model configurations."""
    return AVAILABLE_MODELS.copy()


def calculate_feature_dimension(model_configs: List[str]) -> int:
    """
    Calculate the total feature dimension for a list of model configurations.
    
    Args:
        model_configs: List of model configuration keys
        
    Returns:
        Total feature dimension (sum of all model dimensions)
    """
    total_dim = 0
    for model_key in model_configs:
        if model_key in AVAILABLE_MODELS:
            total_dim += AVAILABLE_MODELS[model_key].feature_dim
        else:
            raise ValueError(f"Unknown model configuration: {model_key}")
    
    return total_dim


# DELETED: No more stupid model name guessing!


def store_index_model_mapping(index_name: str, model_configs: List[str]):
    """
    Store the model configuration mapping for an index.
    Uses the singleton manager to ensure consistency across all module instances.
    
    Args:
        index_name: Name of the index
        model_configs: List of model configuration keys
    """
    _mapping_manager.store_mapping(index_name, model_configs)


def remove_index_model_mapping(index_name: str):
    """
    Remove model configuration mapping for a deleted index.
    
    Args:
        index_name: Name of the index to remove
    """
    _mapping_manager.remove_mapping(index_name)


# Legacy functions for backwards compatibility
def _save_index_mappings():
    """Legacy function - now handled by ModelMappingManager."""
    pass  # Functionality moved to ModelMappingManager._save_mappings()


def _load_index_mappings():
    """Legacy function - now handled by ModelMappingManager."""
    pass  # Functionality moved to ModelMappingManager._load_mappings()


if __name__ == "__main__":
    # Test the model factory
    print("🔧 Available Models:")
    for key, config in AVAILABLE_MODELS.items():
        print(f"  {key}: {config.description} ({config.feature_dim}D)")
    
    print("\n🧪 Testing feature extractor creation...")
    try:
        extractor = create_feature_extractor_for_index('dinov2_large_test', 'cpu')
        print(f"✅ Created extractor: {extractor.get_model_info()}")
    except Exception as e:
        print(f"❌ Error: {e}")

