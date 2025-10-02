# Health Check Endpoints

This document describes the health check endpoints and their usage for monitoring and Kubernetes deployments.

## Overview

The application provides three health check endpoints designed for different purposes:

| Endpoint | Purpose | Response Time | Dependencies Checked | Use Case |
|----------|---------|---------------|---------------------|----------|
| `/health` | Liveness | < 10ms | None | Kubernetes liveness probe |
| `/health/ready` | Readiness | < 500ms | ES, Models | Kubernetes readiness probe |
| `/health/status` | Detailed metrics | < 2s | All components | Monitoring dashboards |

## Endpoints

### 1. `/health` - Liveness Probe

**Purpose**: Check if the application process is alive and responding.

**Response**: Always returns HTTP 200 if the process can respond.

```bash
curl http://localhost:8000/health
```

**Response**:
```json
{
  "status": "healthy"
}
```

**HTTP Status Codes**:
- `200` - Process is alive

**Use in Kubernetes**:
```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  periodSeconds: 10
  failureThreshold: 3
```

**Important**: This endpoint does NOT check dependencies. If Elasticsearch is down, this will still return healthy. This is intentional - restarting the pod won't fix Elasticsearch!

---

### 2. `/health/ready` - Readiness Probe

**Purpose**: Check if the application can serve traffic.

**Response**: Returns HTTP 200 if ready, HTTP 503 if not ready.

```bash
curl http://localhost:8000/health/ready
```

**Response (Ready)**:
```json
{
  "status": "ready"
}
```

**Response (Not Ready)**:
```json
{
  "status": "not_ready",
  "reason": "elasticsearch_unreachable"
}
```

**HTTP Status Codes**:
- `200` - Ready to serve traffic
- `503` - Not ready (dependencies unavailable)

**Checks Performed**:
1. ✅ Search engine initialized
2. ✅ Index manager initialized
3. ✅ Elasticsearch reachable (quick ping)

**Use in Kubernetes**:
```yaml
readinessProbe:
  httpGet:
    path: /health/ready
    port: 8000
  periodSeconds: 5
  failureThreshold: 2

startupProbe:
  httpGet:
    path: /health/ready
    port: 8000
  periodSeconds: 5
  failureThreshold: 60  # 5 minutes to start
```

**Behavior**:
- During startup: Returns 503 until all components are initialized
- Runtime: Returns 503 if Elasticsearch is unreachable
- Kubernetes will remove the pod from the service but NOT restart it

---

### 3. `/health/status` - Detailed Health Check

**Purpose**: Comprehensive health check with detailed metrics for monitoring.

**Response**: Returns HTTP 200 for healthy/degraded, HTTP 503 for unhealthy.

```bash
curl http://localhost:8000/health/status
```

**Response (Healthy)**:
```json
{
  "status": "healthy",
  "timestamp": 1696234567.89,
  "version": "1.0.0",
  "engine_type": "ES_HNSW",
  "uses_hnsw": true,
  "performance_level": "MAXIMUM",
  "components": {
    "disk": {
      "status": "healthy",
      "total_gb": 500.0,
      "used_gb": 225.0,
      "free_gb": 275.0,
      "percent_used": 45.0
    },
    "memory": {
      "status": "healthy",
      "total_gb": 16.0,
      "available_gb": 8.5,
      "used_gb": 7.5,
      "percent_used": 47.0
    },
    "elasticsearch": {
      "status": "green",
      "cluster_name": "docker-cluster",
      "number_of_nodes": 1,
      "active_shards": 5
    },
    "index": {
      "status": "healthy",
      "exists": true,
      "document_count": 12543,
      "size_bytes": 3458945
    },
    "models": {
      "status": "healthy",
      "models_loaded": ["dinov2-base"],
      "total_dimension": 768,
      "device": "cuda"
    }
  },
  "recommendations": [
    "✅ All systems operating normally."
  ]
}
```

**Response (Degraded)**:
```json
{
  "status": "degraded",
  "components": {
    "disk": {
      "status": "warning",
      "percent_used": 92.0
    },
    "elasticsearch": {
      "status": "yellow"
    }
  },
  "recommendations": [
    "⚠️ Disk space is at 92.0%. Consider freeing up space.",
    "⚠️ Elasticsearch cluster status is yellow."
  ]
}
```

**HTTP Status Codes**:
- `200` - Healthy or degraded (can serve traffic)
- `503` - Unhealthy (cannot serve traffic)

**Status Levels**:
- `healthy` - All components operating normally
- `degraded` - Some non-critical issues (disk space, ES yellow)
- `unhealthy` - Critical components unavailable (ES red, models not loaded)

**Use for Monitoring**:
```bash
# Prometheus
http_probe{target="http://localhost:8000/health/status"}

# Datadog
- url: http://localhost:8000/health/status
  method: GET
  
# Simple monitoring script
*/5 * * * * curl http://localhost:8000/health/status | jq '.status'
```

---

## Kubernetes Best Practices

### Complete Probe Configuration

```yaml
containers:
- name: api
  image: similarity-search:latest
  
  # Startup Probe - Wait for initialization
  startupProbe:
    httpGet:
      path: /health/ready
      port: 8000
    initialDelaySeconds: 10
    periodSeconds: 5
    failureThreshold: 60     # 5 minutes max startup time
  
  # Liveness Probe - Restart if dead
  livenessProbe:
    httpGet:
      path: /health
      port: 8000
    periodSeconds: 10
    timeoutSeconds: 2
    failureThreshold: 3      # Restart after 30s
  
  # Readiness Probe - Remove from service
  readinessProbe:
    httpGet:
      path: /health/ready
      port: 8000
    periodSeconds: 5
    timeoutSeconds: 3
    failureThreshold: 2      # Remove after 10s
```

### Why Three Probes?

**Startup Probe**:
- Gives the app time to initialize (loading models, connecting to ES)
- Prevents liveness probe from killing the pod during startup
- Once successful, startup probe stops and liveness probe takes over

**Liveness Probe**:
- Detects if the app is deadlocked or crashed
- Triggers pod restart
- Should be simple and fast (no dependency checks!)

**Readiness Probe**:
- Detects if the app can serve traffic
- Removes pod from service endpoint (doesn't restart)
- Should check critical dependencies

### Common Mistakes to Avoid

❌ **Don't check dependencies in liveness probe**:
```yaml
# BAD - Will cause restart loops if ES is down
livenessProbe:
  httpGet:
    path: /health/status  # Checks Elasticsearch!
```

✅ **Do use simple liveness check**:
```yaml
# GOOD - Only checks if process responds
livenessProbe:
  httpGet:
    path: /health
```

❌ **Don't use same endpoint for everything**:
```yaml
# BAD - Liveness checking dependencies
livenessProbe:
  httpGet:
    path: /health/ready
```

✅ **Do use appropriate endpoints**:
```yaml
# GOOD - Each probe has its purpose
livenessProbe:
  httpGet:
    path: /health
readinessProbe:
  httpGet:
    path: /health/ready
```

---

## Testing Health Checks

### Test Liveness (Should Always Succeed)
```bash
curl -v http://localhost:8000/health
# Expected: HTTP 200, {"status": "healthy"}
```

### Test Readiness (May Fail During Startup)
```bash
curl -v http://localhost:8000/health/ready

# Ready:
# HTTP 200, {"status": "ready"}

# Not Ready:
# HTTP 503, {"status": "not_ready", "reason": "..."}
```

### Test Detailed Status
```bash
curl -s http://localhost:8000/health/status | jq .

# Check specific component
curl -s http://localhost:8000/health/status | jq '.components.elasticsearch'
```

### Simulate Failure
```bash
# Stop Elasticsearch
docker-compose stop elasticsearch

# Check each endpoint
curl -v http://localhost:8000/health         # Still returns 200 ✅
curl -v http://localhost:8000/health/ready   # Returns 503 ✅
curl -v http://localhost:8000/health/status  # Returns 503 ✅
```

---

## Monitoring Integration

### Prometheus

```yaml
- job_name: 'similarity-search'
  metrics_path: '/metrics'
  static_configs:
  - targets: ['similarity-search:8000']
  
  # Health check as a metric
  scrape_configs:
  - job_name: 'similarity-health'
    http_sd_configs:
    - url: 'http://similarity-search:8000/health/status'
```

### Datadog

```yaml
init_config:

instances:
  - url: http://similarity-search:8000/health/status
    method: GET
    timeout: 5
    http_response_status_code: 200
    tags:
      - service:similarity-search
      - env:production
```

### Custom Alerting

```bash
#!/bin/bash
# health_check_alert.sh

STATUS=$(curl -s http://localhost:8000/health/status | jq -r '.status')

if [ "$STATUS" != "healthy" ]; then
  # Send alert
  echo "ALERT: Service is $STATUS"
  # slack_notify.sh "Service unhealthy: $STATUS"
fi
```

---

## Summary

✅ **Use `/health` for**: Kubernetes liveness probes (restart logic)
✅ **Use `/health/ready` for**: Kubernetes readiness/startup probes (traffic routing)
✅ **Use `/health/status` for**: Monitoring dashboards and diagnostics

**Remember**: Liveness probes should be simple and fast. Save dependency checks for readiness probes!

