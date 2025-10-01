#!/usr/bin/env python3
"""
Test script to verify security fixes are working correctly.
Tests filename sanitization, path validation, and endpoint functionality.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import os
import tempfile
import shutil
from src.main import sanitize_filename, safe_static_url


class Colors:
    """ANSI color codes for terminal output."""
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'


def print_test(message, status="info"):
    """Print formatted test message."""
    if status == "pass":
        print(f"{Colors.GREEN}✅ PASS:{Colors.END} {message}")
    elif status == "fail":
        print(f"{Colors.RED}❌ FAIL:{Colors.END} {message}")
    elif status == "info":
        print(f"{Colors.BLUE}ℹ️  INFO:{Colors.END} {message}")
    elif status == "section":
        print(f"\n{Colors.BOLD}{Colors.YELLOW}{'='*60}{Colors.END}")
        print(f"{Colors.BOLD}{Colors.YELLOW}{message}{Colors.END}")
        print(f"{Colors.BOLD}{Colors.YELLOW}{'='*60}{Colors.END}")


def test_sanitize_filename():
    """Test filename sanitization function."""
    print_test("TESTING FILENAME SANITIZATION", "section")
    
    tests = [
        # (input, should_be_safe, description)
        ("../../etc/passwd", True, "Directory traversal attack"),
        ("../../../root/.bashrc", True, "Multiple directory traversal"),
        ("normal_image.jpg", True, "Normal filename"),
        (".htaccess", True, "Hidden file attempt"),
        ("image<script>.jpg", True, "XSS attempt in filename"),
        ("very/long/path/image.jpg", True, "Path in filename"),
        ("image.jpg\x00.exe", True, "Null byte injection"),
        ("CON.jpg", True, "Windows reserved name"),
        ("my-image_123.png", True, "Valid filename with special chars"),
        ("", True, "Empty filename"),
        ("a" * 300 + ".jpg", True, "Extremely long filename"),
    ]
    
    passed = 0
    failed = 0
    
    for input_name, should_be_safe, description in tests:
        try:
            result = sanitize_filename(input_name)
            
            # Check safety criteria
            is_safe = (
                '..' not in result and
                '/' not in result and
                '\\' not in result and
                not result.startswith('.') and
                len(result) <= 255 and
                result != input_name or input_name in ["normal_image.jpg", "my-image_123.png"]
            )
            
            if should_be_safe and is_safe:
                print_test(f"{description}: '{input_name}' → '{result}'", "pass")
                passed += 1
            elif should_be_safe and not is_safe:
                print_test(f"{description}: '{input_name}' → '{result}' (NOT SAFE!)", "fail")
                failed += 1
            else:
                print_test(f"{description}: '{input_name}' → '{result}'", "pass")
                passed += 1
                
        except Exception as e:
            print_test(f"{description}: Exception - {e}", "fail")
            failed += 1
    
    print(f"\n{Colors.BOLD}Filename Sanitization: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_safe_static_url():
    """Test safe static URL generation."""
    print_test("TESTING SAFE STATIC URL GENERATION", "section")
    
    # Create temporary test directories
    uploads_dir = Path("uploads").resolve()
    dataset_dir = Path("dataset").resolve()
    
    # Ensure directories exist for testing
    uploads_dir.mkdir(exist_ok=True)
    dataset_dir.mkdir(exist_ok=True)
    
    # Create test files
    test_upload_file = uploads_dir / "test_upload.jpg"
    test_dataset_file = dataset_dir / "test_dataset.jpg"
    
    test_upload_file.touch()
    test_dataset_file.touch()
    
    tests = [
        # (input_path, should_pass, description)
        (test_upload_file, True, "Valid uploads file"),
        (test_dataset_file, True, "Valid dataset file"),
        (Path("/etc/passwd"), False, "System file"),
        (Path("../../../sensitive.jpg"), False, "Directory traversal"),
        (uploads_dir / "new_file.jpg", True, "New file in uploads"),
    ]
    
    passed = 0
    failed = 0
    
    for input_path, should_pass, description in tests:
        try:
            result = safe_static_url(input_path)
            
            # Check if result is a valid URL or error
            is_valid_url = result.startswith('/') and not result.startswith('/error/')
            is_error_url = result.startswith('/error/')
            
            if should_pass and is_valid_url:
                print_test(f"{description}: {input_path} → {result}", "pass")
                passed += 1
            elif not should_pass and is_error_url:
                print_test(f"{description}: {input_path} → {result} (correctly blocked)", "pass")
                passed += 1
            else:
                print_test(f"{description}: {input_path} → {result} (unexpected)", "fail")
                failed += 1
                
        except Exception as e:
            if not should_pass:
                print_test(f"{description}: Exception (expected) - {e}", "pass")
                passed += 1
            else:
                print_test(f"{description}: Exception - {e}", "fail")
                failed += 1
    
    # Cleanup
    test_upload_file.unlink(missing_ok=True)
    test_dataset_file.unlink(missing_ok=True)
    
    print(f"\n{Colors.BOLD}Safe Static URL: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_imports():
    """Test that all imports work correctly."""
    print_test("TESTING IMPORTS", "section")
    
    try:
        from src.main import app, search_engine, index_manager
        print_test("FastAPI app imports successfully", "pass")
        
        from src.similarity_search import CleanSimilaritySearchEngine
        print_test("CleanSimilaritySearchEngine imports successfully", "pass")
        
        from src.elasticsearch_utils import ElasticsearchVectorStore
        print_test("ElasticsearchVectorStore imports successfully", "pass")
        
        from src.model_factory import ConfigurableFeatureExtractor
        print_test("ConfigurableFeatureExtractor imports successfully", "pass")
        
        from src.lsh_duplicate_detector import LSHDuplicateDetector
        print_test("LSHDuplicateDetector imports successfully", "pass")
        
        print(f"\n{Colors.BOLD}All imports successful{Colors.END}")
        return True
        
    except Exception as e:
        print_test(f"Import failed: {e}", "fail")
        import traceback
        traceback.print_exc()
        return False


def test_api_structure():
    """Test that API structure is intact."""
    print_test("TESTING API STRUCTURE", "section")
    
    try:
        from src.main import app
        
        # Get all routes
        routes = [route.path for route in app.routes]
        
        expected_routes = [
            "/",
            "/health",
            "/health/status",
            "/upload",
            "/search",
            "/duplicates",
            "/stats",
            "/models",
            "/indexes",
        ]
        
        passed = 0
        failed = 0
        
        for route in expected_routes:
            if route in routes:
                print_test(f"Route '{route}' exists", "pass")
                passed += 1
            else:
                print_test(f"Route '{route}' missing", "fail")
                failed += 1
        
        print(f"\n{Colors.BOLD}API Structure: {passed} passed, {failed} failed{Colors.END}")
        return failed == 0
        
    except Exception as e:
        print_test(f"API structure check failed: {e}", "fail")
        import traceback
        traceback.print_exc()
        return False


def test_configuration():
    """Test that configuration is valid."""
    print_test("TESTING CONFIGURATION", "section")
    
    try:
        from src.config import settings
        import json
        from pathlib import Path
        
        # Check index manager config (the actual index config, not settings default)
        index_config_file = Path("config/index_config.json")
        index_manager_configured = False
        current_index = None
        
        if index_config_file.exists():
            with open(index_config_file, 'r') as f:
                config_data = json.load(f)
                current_index = config_data.get('current_index')
                index_manager_configured = current_index is not None and current_index != ""
        
        tests = [
            (hasattr(settings, 'elasticsearch_host'), "Elasticsearch host configured"),
            (hasattr(settings, 'elasticsearch_port'), "Elasticsearch port configured"),
            (not hasattr(settings, 'elasticsearch_index'), "Index correctly moved to IndexManager (not in settings)"),
            (index_manager_configured, f"Index Manager configured: {current_index}"),
        ]
        
        passed = 0
        failed = 0
        
        for condition, description in tests:
            if condition:
                print_test(description, "pass")
                passed += 1
            else:
                print_test(description, "fail")
                failed += 1
        
        print(f"\n{Colors.BOLD}Configuration: {passed} passed, {failed} failed{Colors.END}")
        return failed == 0
        
    except Exception as e:
        print_test(f"Configuration check failed: {e}", "fail")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}  SECURITY FIXES VERIFICATION TEST SUITE{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}\n")
    
    results = []
    
    # Run all tests
    results.append(("Imports", test_imports()))
    results.append(("Configuration", test_configuration()))
    results.append(("Filename Sanitization", test_sanitize_filename()))
    results.append(("Safe Static URLs", test_safe_static_url()))
    results.append(("API Structure", test_api_structure()))
    
    # Summary
    print(f"\n{Colors.BOLD}{Colors.YELLOW}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.YELLOW}  TEST SUMMARY{Colors.END}")
    print(f"{Colors.BOLD}{Colors.YELLOW}{'='*60}{Colors.END}\n")
    
    passed = sum(1 for _, result in results if result)
    failed = sum(1 for _, result in results if not result)
    
    for test_name, result in results:
        status = "pass" if result else "fail"
        print_test(f"{test_name}: {'PASSED' if result else 'FAILED'}", status)
    
    print(f"\n{Colors.BOLD}Total: {passed}/{len(results)} test suites passed{Colors.END}")
    
    if failed == 0:
        print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 ALL TESTS PASSED! Your application is ready.{Colors.END}\n")
        return 0
    else:
        print(f"\n{Colors.RED}{Colors.BOLD}⚠️  {failed} test suite(s) failed. Please review the output above.{Colors.END}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())

