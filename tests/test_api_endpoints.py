#!/usr/bin/env python3
"""
Comprehensive API Endpoint Testing
Tests all FastAPI endpoints to ensure they work correctly after security fixes.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import time
import requests
from io import BytesIO
from PIL import Image
import tempfile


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


def create_test_image(filename="test.jpg", size=(100, 100), color=(255, 0, 0)):
    """Create a simple test image."""
    img = Image.new('RGB', size, color=color)
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=f"_{filename}")
    img.save(temp_file.name, 'JPEG')
    return temp_file.name


def test_server_running(base_url):
    """Test if server is running."""
    print_test("TESTING SERVER CONNECTION", "section")
    
    try:
        response = requests.get(f"{base_url}/health", timeout=5)
        if response.status_code == 200:
            print_test(f"Server is running at {base_url}", "pass")
            return True
        else:
            print_test(f"Server returned status {response.status_code}", "fail")
            return False
    except requests.exceptions.ConnectionError:
        print_test(f"Cannot connect to server at {base_url}", "fail")
        print_test("Please start the server first: uvicorn src.main:app --reload", "info")
        return False
    except Exception as e:
        print_test(f"Error connecting to server: {e}", "fail")
        return False


def test_health_endpoints(base_url):
    """Test health check endpoints."""
    print_test("TESTING HEALTH ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Test /health
    try:
        response = requests.get(f"{base_url}/health")
        if response.status_code == 200:
            print_test("GET /health - Basic health check", "pass")
            passed += 1
        else:
            print_test(f"GET /health - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /health - Error: {e}", "fail")
        failed += 1
    
    # Test /health/status
    try:
        response = requests.get(f"{base_url}/health/status")
        if response.status_code == 200:
            data = response.json()
            if data.get('status') == 'healthy':
                print_test("GET /health/status - Detailed health check", "pass")
                print_test(f"  Engine type: {data.get('engine_type')}", "info")
                print_test(f"  Current index: {data.get('current_index')}", "info")
                passed += 1
            else:
                print_test(f"GET /health/status - Unhealthy: {data.get('status')}", "fail")
                failed += 1
        else:
            print_test(f"GET /health/status - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /health/status - Error: {e}", "fail")
        failed += 1
    
    print(f"\n{Colors.BOLD}Health Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_model_endpoints(base_url):
    """Test model-related endpoints."""
    print_test("TESTING MODEL ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Test /models
    try:
        response = requests.get(f"{base_url}/models")
        if response.status_code == 200:
            data = response.json()
            total_models = data.get('total_models', 0)
            print_test(f"GET /models - List available models ({total_models} models)", "pass")
            passed += 1
        else:
            print_test(f"GET /models - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /models - Error: {e}", "fail")
        failed += 1
    
    # Test /models/preview
    try:
        response = requests.get(f"{base_url}/models/preview", params={"index_name": "test_dinov2_large"})
        if response.status_code == 200:
            data = response.json()
            print_test(f"GET /models/preview - Model preview (dimension: {data.get('total_dimension')})", "pass")
            passed += 1
        elif response.status_code == 400:
            # Expected if pattern doesn't match
            print_test("GET /models/preview - Correctly validates index name", "pass")
            passed += 1
        else:
            print_test(f"GET /models/preview - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /models/preview - Error: {e}", "fail")
        failed += 1
    
    print(f"\n{Colors.BOLD}Model Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_index_endpoints(base_url):
    """Test index management endpoints."""
    print_test("TESTING INDEX MANAGEMENT ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Test /indexes - List indexes
    try:
        response = requests.get(f"{base_url}/indexes")
        if response.status_code == 200:
            data = response.json()
            indexes = data.get('indexes', [])
            print_test(f"GET /indexes - List indexes ({len(indexes)} indexes)", "pass")
            if indexes:
                print_test(f"  First index: {indexes[0].get('name')}", "info")
            passed += 1
        else:
            print_test(f"GET /indexes - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /indexes - Error: {e}", "fail")
        failed += 1
    
    # Test /indexes/info - Get current index info
    try:
        response = requests.get(f"{base_url}/indexes/info")
        if response.status_code == 200:
            data = response.json()
            print_test(f"GET /indexes/info - Current index info", "pass")
            print_test(f"  Document count: {data.get('document_count', 0)}", "info")
            passed += 1
        else:
            print_test(f"GET /indexes/info - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /indexes/info - Error: {e}", "fail")
        failed += 1
    
    print(f"\n{Colors.BOLD}Index Management Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_stats_endpoints(base_url):
    """Test statistics endpoints."""
    print_test("TESTING STATISTICS ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Test /stats
    try:
        response = requests.get(f"{base_url}/stats")
        if response.status_code == 200:
            data = response.json()
            stats = data.get('stats', {})
            print_test("GET /stats - Engine statistics", "pass")
            print_test(f"  Engine type: {stats.get('engine_type')}", "info")
            print_test(f"  Dataset size: {stats.get('dataset_size')}", "info")
            passed += 1
        else:
            print_test(f"GET /stats - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /stats - Error: {e}", "fail")
        failed += 1
    
    # Test /performance-guide
    try:
        response = requests.get(f"{base_url}/performance-guide")
        if response.status_code == 200:
            data = response.json()
            print_test("GET /performance-guide - Performance recommendations", "pass")
            print_test(f"  Performance level: {data.get('performance_level')}", "info")
            passed += 1
        else:
            print_test(f"GET /performance-guide - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /performance-guide - Error: {e}", "fail")
        failed += 1
    
    print(f"\n{Colors.BOLD}Statistics Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_search_endpoints(base_url):
    """Test search-related endpoints (requires test images)."""
    print_test("TESTING SEARCH ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Create test images
    print_test("Creating test images...", "info")
    test_image_1 = create_test_image("test1.jpg", (100, 100), (255, 0, 0))
    test_image_2 = create_test_image("test2.jpg", (100, 100), (0, 255, 0))
    
    # Test /upload
    try:
        with open(test_image_1, 'rb') as f:
            files = {'file': ('test1.jpg', f, 'image/jpeg')}
            data = {'check_for_duplicates': 'false', 'similarity_threshold': '0.85'}
            response = requests.post(f"{base_url}/upload", files=files, data=data)
            
        if response.status_code == 200:
            result = response.json()
            print_test(f"POST /upload - Upload image", "pass")
            print_test(f"  Message: {result.get('message')}", "info")
            passed += 1
        else:
            print_test(f"POST /upload - Status {response.status_code}: {response.text[:100]}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"POST /upload - Error: {e}", "fail")
        failed += 1
    
    # Test /search
    try:
        with open(test_image_2, 'rb') as f:
            files = {'file': ('test2.jpg', f, 'image/jpeg')}
            data = {'k': '5', 'min_score': '0.5'}
            response = requests.post(f"{base_url}/search", files=files, data=data)
            
        if response.status_code == 200:
            result = response.json()
            results_count = result.get('results_count', 0)
            print_test(f"POST /search - Search similar images ({results_count} results)", "pass")
            print_test(f"  Search method: {result.get('search_method')}", "info")
            passed += 1
        else:
            print_test(f"POST /search - Status {response.status_code}: {response.text[:100]}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"POST /search - Error: {e}", "fail")
        failed += 1
    
    # Cleanup test images
    import os
    try:
        os.unlink(test_image_1)
        os.unlink(test_image_2)
    except:
        pass
    
    print(f"\n{Colors.BOLD}Search Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_duplicate_endpoints(base_url):
    """Test duplicate detection endpoints."""
    print_test("TESTING DUPLICATE DETECTION ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Test /duplicates
    try:
        params = {'threshold': '0.95', 'batch_size': '100', 'max_results': '10'}
        response = requests.get(f"{base_url}/duplicates", params=params)
        
        if response.status_code == 200:
            result = response.json()
            groups = result.get('duplicate_groups', 0)
            print_test(f"GET /duplicates - Find duplicate groups ({groups} groups)", "pass")
            print_test(f"  Search method: {result.get('search_method')}", "info")
            passed += 1
        else:
            print_test(f"GET /duplicates - Status {response.status_code}: {response.text[:100]}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"GET /duplicates - Error: {e}", "fail")
        failed += 1
    
    print(f"\n{Colors.BOLD}Duplicate Detection Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def test_cache_endpoints(base_url):
    """Test cache management endpoints."""
    print_test("TESTING CACHE MANAGEMENT ENDPOINTS", "section")
    
    passed = 0
    failed = 0
    
    # Test /clear-cache
    try:
        response = requests.post(f"{base_url}/clear-cache")
        if response.status_code == 200:
            result = response.json()
            print_test("POST /clear-cache - Clear search cache", "pass")
            print_test(f"  Message: {result.get('message')}", "info")
            passed += 1
        else:
            print_test(f"POST /clear-cache - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"POST /clear-cache - Error: {e}", "fail")
        failed += 1
    
    # Test /rebuild-indexes
    try:
        response = requests.post(f"{base_url}/rebuild-indexes")
        if response.status_code == 200:
            result = response.json()
            print_test("POST /rebuild-indexes - Rebuild LSH indexes", "pass")
            passed += 1
        else:
            print_test(f"POST /rebuild-indexes - Status {response.status_code}", "fail")
            failed += 1
    except Exception as e:
        print_test(f"POST /rebuild-indexes - Error: {e}", "fail")
        failed += 1
    
    print(f"\n{Colors.BOLD}Cache Management Endpoints: {passed} passed, {failed} failed{Colors.END}")
    return failed == 0


def main():
    """Run all endpoint tests."""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}  API ENDPOINT TESTING SUITE{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}\n")
    
    base_url = "http://localhost:8000"
    
    # Check if server is running
    if not test_server_running(base_url):
        print(f"\n{Colors.RED}{Colors.BOLD}⚠️  Server not running. Please start it first:{Colors.END}")
        print(f"{Colors.YELLOW}   uvicorn src.main:app --reload{Colors.END}\n")
        return 1
    
    # Run all tests
    results = []
    
    results.append(("Health Endpoints", test_health_endpoints(base_url)))
    results.append(("Model Endpoints", test_model_endpoints(base_url)))
    results.append(("Index Management", test_index_endpoints(base_url)))
    results.append(("Statistics", test_stats_endpoints(base_url)))
    results.append(("Search Operations", test_search_endpoints(base_url)))
    results.append(("Duplicate Detection", test_duplicate_endpoints(base_url)))
    results.append(("Cache Management", test_cache_endpoints(base_url)))
    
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
        print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 ALL API ENDPOINTS WORKING! Your application is ready.{Colors.END}\n")
        return 0
    else:
        print(f"\n{Colors.RED}{Colors.BOLD}⚠️  {failed} test suite(s) failed. Please review the output above.{Colors.END}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())

