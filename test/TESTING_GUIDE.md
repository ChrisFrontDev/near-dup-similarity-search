# Comprehensive End-to-End Testing Guide

This guide explains how to run comprehensive tests for the Near-Duplicate Similarity Search system across all available models and functionalities.

## Overview

The testing framework provides comprehensive validation of:

### 🤖 All Available Models
- **DINOv2**: small (384D), base (768D), large (1024D), giant (1536D)
- **CLIP**: base (768D), large (768D)  
- **SigLIP**: base (768D), so400m (1152D)
- **EVA-02**: large (1024D)

### 🧪 All Core Functionalities
- Index creation with custom model configurations
- Image upload and processing
- Similarity search with multiple metrics
- Duplicate detection
- Index management (create, switch, delete)
- API endpoints validation
- Performance benchmarking

## Quick Start

### Option 1: Automated Testing (Recommended)

Run everything automatically - the script will start the API server, run tests, and clean up:

```bash
# Full comprehensive testing (all models, all features)
python test/run_comprehensive_tests.py

# Quick testing (fewer models, faster)
python test/run_comprehensive_tests.py --quick

# Skip large models (for faster testing)
python test/run_comprehensive_tests.py --skip-large-models

# API endpoints only (no performance benchmarks)
python test/run_comprehensive_tests.py --api-only
```

### Option 2: Manual Testing

If you prefer to manage the API server manually:

```bash
# 1. Start the API server in one terminal
python run.py

# 2. Run tests in another terminal
python test/comprehensive_end_to_end_test.py [options]
```

## Test Modes

### 🚀 Full Mode (Default)
- Tests all 9 individual models
- Tests multiple ensemble combinations
- Comprehensive performance benchmarks
- Estimated time: 30-60 minutes

```bash
python test/run_comprehensive_tests.py
```

### ⚡ Quick Mode
- Tests key representative models only
- Basic ensemble combinations
- Limited performance tests
- Estimated time: 10-15 minutes

```bash
python test/run_comprehensive_tests.py --quick
```

### 🏃 Fast Mode
- Skips large models (giant, large variants)
- Focuses on smaller, faster models
- Estimated time: 15-25 minutes

```bash
python test/run_comprehensive_tests.py --skip-large-models
```

### 🌐 API-Only Mode
- Tests only API endpoints
- No performance benchmarking
- Fastest option
- Estimated time: 5-10 minutes

```bash
python test/run_comprehensive_tests.py --api-only
```

## What Gets Tested

### 1. Single Model Configurations
For each available model (DINOv2, CLIP, SigLIP, EVA-02):
- ✅ Index creation with correct dimensions
- ✅ Image upload and feature extraction
- ✅ Similarity search functionality
- ✅ Duplicate detection
- ✅ Performance metrics

### 2. Ensemble Combinations
Multiple model ensembles:
- ✅ DINOv2 + CLIP ensemble
- ✅ SigLIP + DINOv2 ensemble  
- ✅ Triple model ensembles
- ✅ Advanced large model ensembles

### 3. API Endpoint Coverage
All API endpoints:
- ✅ `/health` - Health check
- ✅ `/models` - Available models
- ✅ `/indexes/*` - Index management
- ✅ `/upload` - Image upload
- ✅ `/search` - Similarity search
- ✅ `/duplicates` - Duplicate detection
- ✅ `/stats` - System statistics

### 4. Performance Benchmarks
- ⏱️ Upload time per model
- ⏱️ Search time per model
- ⏱️ Memory usage patterns
- ⏱️ Throughput measurements

## Test Results

### Success Metrics
- **🟢 Excellent (90%+)**: All models working perfectly
- **🟡 Good (75-89%)**: Minor issues, mostly functional
- **🟠 Fair (50-74%)**: Significant issues need attention
- **🔴 Poor (<50%)**: Major problems require immediate fix

### Output Files
- **Test logs**: `end_to_end_test_YYYYMMDD_HHMMSS.log`
- **Performance data**: Embedded in test results
- **Error summaries**: Listed in final report

## Prerequisites

### 1. Environment Setup
```bash
# Ensure virtual environment is activated
source venv/bin/activate  # or `. venv/bin/activate`

# Install dependencies
pip install -r requirements.txt
```

### 2. Elasticsearch
Ensure Elasticsearch is running:
```bash
# Check if Elasticsearch is running
curl http://localhost:9200/_cluster/health

# If not running, start it (example with Docker)
docker run -d -p 9200:9200 -e "discovery.type=single-node" elasticsearch:8.12.0
```

### 3. Test Data
The testing framework uses images from `dataset/devtest/`. Ensure you have test images available:
```bash
ls -la dataset/devtest/*.jpg
```

## Troubleshooting

### Common Issues

#### 1. API Server Won't Start
```bash
# Check if port 8001 is available
lsof -i :8001

# Kill existing process if needed
kill $(lsof -t -i:8001)
```

#### 2. Elasticsearch Connection Issues
```bash
# Check Elasticsearch health
curl http://localhost:9200/_cluster/health

# Check configuration
cat src/config.py | grep elasticsearch
```

#### 3. Missing Dependencies
```bash
# Reinstall requirements
pip install -r requirements.txt

# Check specific model libraries
python -c "import torch; print('PyTorch OK')"
python -c "import transformers; print('Transformers OK')"
```

#### 4. CUDA/GPU Issues
```bash
# Force CPU mode if GPU issues
export CUDA_VISIBLE_DEVICES=""
python test/run_comprehensive_tests.py
```

### Test Data Issues
If you see "Test data directory not found":
```bash
# Check test data availability
ls -la dataset/devtest/

# If empty, you may need to add some test images
cp dataset/real/*.jpg dataset/devtest/  # Copy some real images
```

## Performance Expectations

### Typical Performance (CPU)
- **DINOv2 Small**: ~2-3s per upload, ~1s per search
- **DINOv2 Base**: ~3-4s per upload, ~1-2s per search
- **CLIP Base**: ~2-3s per upload, ~1s per search
- **Ensembles**: ~5-8s per upload, ~2-3s per search

### With GPU Acceleration
Expect 3-5x faster performance with compatible GPUs.

## Advanced Usage

### Custom Test Configurations

You can modify the test configurations in `comprehensive_end_to_end_test.py`:

```python
# Add custom model combinations
custom_ensembles = [
    ("my_custom_ensemble", ["dinov2-large", "siglip-so400m", "eva02-large"]),
    ("lightweight_ensemble", ["dinov2-small", "clip-base"])
]
```

### Integration with CI/CD

For automated testing in CI/CD pipelines:

```bash
# Minimal test for CI
python test/run_comprehensive_tests.py --quick --api-only

# Exit code 0 = all tests passed
# Exit code 1 = some tests failed
```

## Support

If you encounter issues:

1. **Check the logs**: Look for detailed error messages in the log files
2. **Run in quick mode first**: `--quick` mode can help isolate issues
3. **Test individual components**: Use API-only mode to test endpoints separately
4. **Check system resources**: Ensure sufficient RAM/disk space for model loading

## Summary

This comprehensive testing framework ensures your similarity search system works correctly across:
- ✅ 9 different AI models
- ✅ Multiple ensemble combinations
- ✅ All core functionalities
- ✅ Performance characteristics
- ✅ API reliability

Run `python test/run_comprehensive_tests.py` to validate everything works perfectly! 🚀
