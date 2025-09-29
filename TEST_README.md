# 🧪 Testing Framework

All testing files are now organized in the `/test` folder for better project structure.

## 📁 Test Directory Structure

```
test/
├── __init__.py                           # Test package initialization
├── comprehensive_end_to_end_test.py      # Main testing framework
├── run_comprehensive_tests.py            # Automated test runner
├── demo_quick_test.py                    # Quick demo script
├── MODEL_CONSISTENCY_VALIDATION.md       # Model consistency guide
├── README_TESTING.md                     # Quick testing reference
└── TESTING_GUIDE.md                     # Detailed testing guide
```

## 🚀 How to Run Tests

**IMPORTANT**: Always activate the virtual environment first:
```bash
source venv/bin/activate
```

### Option 1: Quick Demo (Recommended First Run)
```bash
source venv/bin/activate
python test/demo_quick_test.py
```

### Option 2: Comprehensive Testing
```bash
source venv/bin/activate
python test/run_comprehensive_tests.py
```

### Option 3: Manual Testing
```bash
# Terminal 1: Start API first
source venv/bin/activate
python run.py

# Terminal 2: Run tests
source venv/bin/activate
python test/comprehensive_end_to_end_test.py [options]
```

## 📖 Documentation

- **`test/README_TESTING.md`** - Quick reference guide
- **`test/TESTING_GUIDE.md`** - Detailed testing documentation  
- **`test/MODEL_CONSISTENCY_VALIDATION.md`** - Model consistency validation guide

## 🎯 What Gets Tested

✅ **All 9 Models**: DINOv2, CLIP, SigLIP, EVA-02 variants  
✅ **Model Consistency**: Same model for upload/search/query  
✅ **Feature Space Validation**: Compatible feature spaces  
✅ **Cross-Contamination Prevention**: No model interference  
✅ **All API Endpoints**: Complete endpoint validation  
✅ **Performance Benchmarks**: Speed and efficiency metrics  

Run `python test/run_comprehensive_tests.py` to validate everything! 🎊
