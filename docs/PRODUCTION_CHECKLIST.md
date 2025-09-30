# Production Readiness Checklist

## 🚨 Critical Security Fixes (MUST DO)

### [ ] 1. Fix CORS Configuration
```python
# In main.py - Replace wide-open CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://yourdomain.com"],  # Your actual domain(s)
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],  # Only needed methods
    allow_headers=["Content-Type", "Authorization"],  # Only needed headers
)
```

### [ ] 2. Add File Upload Security
```python
import secrets
from werkzeug.utils import secure_filename

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}
ALLOWED_MIME_TYPES = {'image/jpeg', 'image/png', 'image/bmp', 'image/tiff'}

async def validate_and_save_file(file: UploadFile) -> Path:
    # Size check
    if file.size and file.size > MAX_FILE_SIZE:
        raise HTTPException(400, "File too large")
    
    # Type validation
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(400, "Invalid file type")
    
    # Extension check
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, "Invalid file extension")
    
    # Generate safe filename
    safe_name = f"{secrets.token_urlsafe(16)}{ext}"
    file_path = upload_dir / safe_name
    
    # Save file
    with open(file_path, "wb") as buffer:
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(400, "File too large")
        buffer.write(content)
    
    return file_path
```

### [ ] 3. Add Rate Limiting
```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

@app.post("/upload")
@limiter.limit("10/minute")  # 10 uploads per minute per IP
async def upload_image_enhanced(request: Request, ...):
    # existing code
```

### [ ] 4. Add Authentication
```python
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import Depends
import jwt

security = HTTPBearer()

async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=["HS256"])
        return payload
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")

@app.post("/upload")
async def upload_image_enhanced(
    user=Depends(verify_token),  # Add to all protected endpoints
    ...
):
```

### [ ] 5. Secure Elasticsearch
```yaml
# docker-compose.yml
environment:
  - xpack.security.enabled=true
  - ELASTIC_PASSWORD=your_strong_password
  - xpack.security.http.ssl.enabled=true
```

## ⚠️ Important Improvements

### [ ] 6. Add Environment-based Configuration
```python
# Create separate config files
class ProductionSettings(Settings):
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug: bool = False
    log_level: str = "WARNING"
    elasticsearch_ssl: bool = True

class DevelopmentSettings(Settings):
    debug: bool = True
    log_level: str = "DEBUG"
    elasticsearch_ssl: bool = False

def get_settings():
    env = os.getenv("ENVIRONMENT", "development")
    if env == "production":
        return ProductionSettings()
    return DevelopmentSettings()
```

### [ ] 7. Add Resource Limits
```python
# Add to main.py
import asyncio
from contextlib import asynccontextmanager

# Limit concurrent requests
semaphore = asyncio.Semaphore(10)  # Max 10 concurrent requests

@asynccontextmanager
async def limit_concurrency():
    async with semaphore:
        yield

@app.post("/search")
async def search_similar_images_enhanced(...):
    async with limit_concurrency():
        # existing search logic
```

### [ ] 8. Improve Error Handling
```python
# Custom exception handler
@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}  # Generic message
    )
```

### [ ] 9. Add Health Checks
```python
@app.get("/health/ready")
async def readiness_check():
    """Check if service is ready to receive traffic."""
    try:
        # Check elasticsearch
        if not enhanced_search_engine.vector_store.es.ping():
            raise HTTPException(503, "Elasticsearch unavailable")
        
        # Check model loading
        stats = enhanced_search_engine.get_stats()
        if not stats.get('model_loaded', False):
            raise HTTPException(503, "Models not loaded")
            
        return {"status": "ready"}
    except Exception as e:
        logger.error(f"Readiness check failed: {e}")
        raise HTTPException(503, "Service not ready")

@app.get("/health/live")
async def liveness_check():
    """Check if service is alive."""
    return {"status": "alive"}
```

### [ ] 10. Add Request Logging
```python
import time
from fastapi import Request

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    
    logger.info(
        f"{request.method} {request.url.path} "
        f"completed in {process_time:.3f}s "
        f"with status {response.status_code}"
    )
    return response
```

## 🔧 Infrastructure & Deployment

### [ ] 11. Production Docker Setup
```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser
RUN chown -R appuser:appuser /app
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/health/live || exit 1

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### [ ] 12. Add Production Dependencies
```txt
# Add to requirements.txt
slowapi>=0.1.5              # Rate limiting
PyJWT>=2.8.0                # Authentication
python-multipart>=0.0.6     # File uploads
gunicorn>=21.2.0            # Production WSGI server
prometheus-client>=0.17.0    # Metrics
structlog>=23.1.0           # Structured logging
```

### [ ] 13. Environment Variables
```bash
# .env.production
ENVIRONMENT=production
SECRET_KEY=your-super-secret-key-here
ELASTICSEARCH_HOST=es.yourdomain.com
ELASTICSEARCH_USERNAME=elastic
ELASTICSEARCH_PASSWORD=strong-password
ELASTICSEARCH_SSL=true
API_HOST=0.0.0.0
API_PORT=8000
LOG_LEVEL=WARNING
CORS_ORIGINS=https://yourdomain.com,https://app.yourdomain.com
```

### [ ] 14. Reverse Proxy Configuration
```nginx
# nginx.conf
server {
    listen 80;
    server_name api.yourdomain.com;
    
    # Security headers
    add_header X-Content-Type-Options nosniff;
    add_header X-Frame-Options DENY;
    add_header X-XSS-Protection "1; mode=block";
    
    # Rate limiting
    limit_req_zone $binary_remote_addr zone=api:10m rate=10r/m;
    
    location / {
        limit_req zone=api burst=20 nodelay;
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        
        # File upload size limit
        client_max_body_size 10M;
    }
}
```

## 📊 Monitoring & Observability

### [ ] 15. Add Metrics
```python
from prometheus_client import Counter, Histogram, generate_latest
import time

# Metrics
REQUEST_COUNT = Counter('http_requests_total', 'Total HTTP requests', ['method', 'endpoint'])
REQUEST_DURATION = Histogram('http_request_duration_seconds', 'HTTP request duration')
UPLOAD_COUNT = Counter('uploads_total', 'Total uploads', ['status'])

@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")
```

### [ ] 16. Structured Logging
```python
import structlog

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()
```

## 🧪 Testing

### [ ] 17. Add Unit Tests
```python
# tests/test_main.py
import pytest
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}

def test_upload_security():
    # Test file size limit
    large_file = {"file": ("test.jpg", b"x" * (11 * 1024 * 1024), "image/jpeg")}
    response = client.post("/upload", files=large_file)
    assert response.status_code == 400
```

### [ ] 18. Load Testing
```python
# load_test.py
import asyncio
import aiohttp
import time

async def upload_test_file(session, file_data):
    async with session.post("http://localhost:8000/upload", data=file_data) as response:
        return response.status

async def load_test():
    # Test with 50 concurrent uploads
    async with aiohttp.ClientSession() as session:
        tasks = []
        for i in range(50):
            file_data = {"file": f"test_{i}.jpg"}
            tasks.append(upload_test_file(session, file_data))
        
        start_time = time.time()
        results = await asyncio.gather(*tasks)
        duration = time.time() - start_time
        
        print(f"Completed {len(results)} requests in {duration:.2f}s")
        print(f"Success rate: {results.count(200)/len(results)*100:.1f}%")
```

## 🚀 Deployment Checklist

### [ ] 19. Pre-deployment Verification
- [ ] All secrets stored securely (not in code)
- [ ] HTTPS/TLS certificates configured
- [ ] Database backups configured
- [ ] Log aggregation setup (ELK, Fluentd, etc.)
- [ ] Monitoring alerts configured
- [ ] Disaster recovery plan documented

### [ ] 20. Go-Live Checklist
- [ ] Load balancer configured
- [ ] Auto-scaling configured
- [ ] Backup and restore tested
- [ ] Monitoring dashboards created
- [ ] Incident response procedures documented
- [ ] Performance benchmarks established

## 📚 Documentation Updates Needed

### [ ] 21. Update README
- [ ] Production deployment instructions
- [ ] Security considerations
- [ ] Environment variable documentation
- [ ] Scaling recommendations

### [ ] 22. API Documentation
- [ ] Rate limiting details
- [ ] Authentication requirements
- [ ] Error response formats
- [ ] File upload restrictions

---

## Priority Order for Implementation

**Phase 1 - Critical Security (Week 1)**
1. Fix CORS configuration
2. Add file upload validation
3. Implement authentication
4. Add rate limiting

**Phase 2 - Stability (Week 2)**  
5. Resource limits and error handling
6. Health checks and monitoring
7. Proper logging configuration

**Phase 3 - Production Infrastructure (Week 3)**
8. Docker containerization
9. Reverse proxy setup
10. CI/CD pipeline

**Phase 4 - Observability (Week 4)**
11. Metrics and alerting
12. Load testing
13. Documentation updates
