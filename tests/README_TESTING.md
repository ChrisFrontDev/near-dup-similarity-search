# 🧪 Complete End-to-End Testing Suite

**Test ALL functionalities across ALL available models with one command!**

## ⚡ Quick Start

**IMPORTANT**: Always activate the virtual environment first:
```bash
source venv/bin/activate
```

### Option 1: Quick Demo (Recommended First Run)
```bash
source venv/bin/activate
python test/demo_quick_test.py
```
- Tests core functionality in 8-12 minutes
- Perfect for first-time validation
- Interactive and user-friendly

### Option 2: Comprehensive Testing
```bash
source venv/bin/activate
python test/run_comprehensive_tests.py
```
- Tests everything automatically
- All 9 models + ensemble combinations
- Complete functionality validation
- 30-60 minutes for full suite

### Option 3: Custom Testing
```bash
source venv/bin/activate

# Quick mode (15 mins)
python test/run_comprehensive_tests.py --quick

# Skip large models (faster)
python test/run_comprehensive_tests.py --skip-large-models

# API endpoints only (5 mins)
python test/run_comprehensive_tests.py --api-only
```

## 🎯 What Gets Tested

### 🤖 All Available Models
| Model Type | Variants | Feature Dimensions |
|------------|----------|-------------------|
| **DINOv2** | small, base, large, giant | 384D, 768D, 1024D, 1536D |
| **CLIP** | base, large | 768D |
| **SigLIP** | base, so400m | 768D, 1152D |
| **EVA-02** | large | 1024D |

### 🔧 All Core Functionalities
- ✅ **Index Management**: Create, switch, delete indexes
- ✅ **Image Upload**: Bulk processing with duplicate detection
- ✅ **Similarity Search**: Multiple metrics and algorithms
- ✅ **Duplicate Detection**: Advanced threshold-based finding
- ✅ **MODEL CONSISTENCY**: Ensures same model used for upload/search/query
- ✅ **Feature Space Validation**: Verifies compatible feature spaces
- ✅ **Cross-Contamination Prevention**: Different model indexes don't interfere
- ✅ **API Endpoints**: Complete validation of all endpoints
- ✅ **Performance**: Benchmarking across configurations
- ✅ **Ensemble Models**: Multi-model combinations

## 📊 Test Results

The testing framework provides detailed reports including:
- **Success Rate**: Percentage of tests passed
- **Performance Metrics**: Upload/search times per model
- **Model Comparison**: Relative performance analysis
- **Error Analysis**: Detailed failure diagnostics

## 🛠️ Prerequisites

1. **Environment**:
   ```bash
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Elasticsearch**: Must be running on localhost:9200

3. **Test Data**: Images in `dataset/devtest/` directory

## 📋 Files Created

| File | Purpose |
|------|---------|
| `comprehensive_end_to_end_test.py` | Main testing framework |
| `run_comprehensive_tests.py` | Automated test runner |
| `demo_quick_test.py` | Quick demo script |
| `TESTING_GUIDE.md` | Detailed documentation |
| `README_TESTING.md` | This quick reference |

## 🚀 Ready to Test?

**First time?** Start with the demo:
```bash
source venv/bin/activate
python test/demo_quick_test.py
```

**Need full validation?** Run comprehensive tests:
```bash
source venv/bin/activate
python test/run_comprehensive_tests.py
```

**In a hurry?** Quick mode:
```bash
source venv/bin/activate
python test/run_comprehensive_tests.py --quick
```

That's it! The testing suite will validate your entire similarity search system across all models and functionalities. 🎉
