# Duplicate Detection Filtering Guide

## 🎯 **Overview**

Your duplicate detection now supports **flexible filtering** by:
- ⏰ **Time** (hours, days, date ranges)
- 🏷️ **Category** (metadata fields)
- 🔀 **Combined filters** (time + category + threshold)

---

## 📚 **Table of Contents**

1. [Time-Based Filtering](#time-based-filtering)
2. [Category/Metadata Filtering](#categorymetadata-filtering)
3. [Combined Filters](#combined-filters)
4. [API Examples](#api-examples)
5. [Python Examples](#python-examples)
6. [Use Cases](#use-cases)

---

## ⏰ **Time-Based Filtering**

### **Last N Hours**

```bash
# Find duplicates uploaded in last 24 hours
GET /duplicates?hours=24

# Last 6 hours
GET /duplicates?hours=6

# Last hour
GET /duplicates?hours=1
```

```python
# Python
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"hours": 24}
)
```

### **Last N Days**

```bash
# Find duplicates uploaded in last 7 days
GET /duplicates?days=7

# Last 30 days
GET /duplicates?days=30

# Yesterday only
GET /duplicates?days=1
```

```python
# Python
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"days": 7}
)
```

### **Date Range**

```bash
# Specific date range
GET /duplicates?start_date=2024-01-01&end_date=2024-12-31

# From specific date onwards
GET /duplicates?start_date=2024-10-01

# Up to specific date
GET /duplicates?end_date=2024-10-31
```

```python
# Python
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={
        "start": "2024-01-01",
        "end": "2024-12-31"
    }
)
```

---

## 🏷️ **Category/Metadata Filtering**

### **Single Category**

```bash
# Find duplicates in "product" category
GET /duplicates?category=product

# Fashion category
GET /duplicates?category=fashion

# Electronics category
GET /duplicates?category=electronics
```

```python
# Python
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    metadata_filters={"category": "product"}
)
```

### **Multiple Metadata Fields**

```python
# Python only - advanced filtering
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    metadata_filters={
        "category": "fashion",
        "brand": "nike",
        "status": "active"
    }
)
```

### **Array/Tag Filtering**

```python
# Python - filter by tags
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    metadata_filters={
        "tags": ["summer", "sale", "clearance"]
    }
)
# Finds images with ANY of these tags
```

---

## 🔀 **Combined Filters**

### **Time + Category**

```bash
# Duplicates in "product" category from last 7 days
GET /duplicates?days=7&category=product

# Last 24 hours, fashion category
GET /duplicates?hours=24&category=fashion
```

```python
# Python
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"days": 7},
    metadata_filters={"category": "product"}
)
```

### **Time + Category + Custom Threshold**

```bash
# Very similar (90%+) fashion items from last 24 hours
GET /duplicates?hours=24&category=fashion&threshold=0.90

# Near-exact (98%+) product images from last week
GET /duplicates?days=7&category=product&threshold=0.98
```

```python
# Python
duplicates = search_engine.find_duplicates(
    threshold=0.90,
    time_filter={"hours": 24},
    metadata_filters={"category": "fashion"}
)
```

### **Date Range + Category + Multiple Filters**

```python
# Python - complex filtering
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={
        "start": "2024-10-01",
        "end": "2024-10-31"
    },
    metadata_filters={
        "category": "product",
        "brand": "nike",
        "status": "published"
    }
)
```

---

## 📡 **API Examples**

### **Basic API Calls**

```bash
# 1. No filters (all duplicates)
curl -X GET "http://localhost:8000/duplicates"

# 2. Last 24 hours
curl -X GET "http://localhost:8000/duplicates?hours=24"

# 3. Last 7 days, product category
curl -X GET "http://localhost:8000/duplicates?days=7&category=product"

# 4. Custom threshold + filters
curl -X GET "http://localhost:8000/duplicates?threshold=0.90&days=7&category=fashion"

# 5. Date range
curl -X GET "http://localhost:8000/duplicates?start_date=2024-01-01&end_date=2024-12-31"
```

### **API Response**

```json
{
  "threshold": 0.95,
  "duplicate_groups": 15,
  "total_images_in_groups": 42,
  "duplicates": [
    [
      {
        "id": "abc123",
        "image_path": "/path/to/image1.jpg",
        "image_name": "image1.jpg",
        "score": 0.98,
        "metadata": {
          "category": "product",
          "timestamp": "2024-10-02T10:30:00"
        },
        "static_url": "/static/image1.jpg"
      },
      {
        "id": "def456",
        "image_path": "/path/to/image2.jpg",
        "image_name": "image2.jpg",
        "score": 0.96,
        "metadata": {
          "category": "product",
          "timestamp": "2024-10-02T11:15:00"
        },
        "static_url": "/static/image2.jpg"
      }
    ]
  ],
  "filters_applied": {
    "time_filter": {"days": 7},
    "category": "product",
    "metadata_filters": {"category": "product"}
  },
  "method_used": "clustering",
  "batch_size": 1000,
  "performance_level": "OPTIMIZED"
}
```

---

## 🐍 **Python Examples**

### **Example 1: Daily Duplicate Check**

```python
from src.similarity_search import SimilaritySearchEngine

# Initialize engine
search_engine = SimilaritySearchEngine(...)

# Find duplicates from last 24 hours
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"hours": 24}
)

print(f"Found {len(duplicates)} duplicate groups in last 24 hours")

for i, group in enumerate(duplicates, 1):
    print(f"\nGroup {i}: {len(group)} images")
    for img in group:
        print(f"  - {img['image_name']} (score: {img['score']:.2f})")
```

### **Example 2: Category-Specific Cleanup**

```python
# Find exact duplicates in product category
duplicates = search_engine.find_duplicates(
    threshold=0.98,  # Very strict
    metadata_filters={"category": "product"}
)

# Remove duplicates (keep first, delete rest)
for group in duplicates:
    keep = group[0]  # Keep first image
    remove = group[1:]  # Delete rest
    
    print(f"Keeping: {keep['image_name']}")
    for img in remove:
        print(f"  Removing: {img['image_name']}")
        # Delete logic here
```

### **Example 3: Weekly Report**

```python
# Generate weekly duplicate report
duplicates = search_engine.find_duplicates(
    threshold=0.90,
    time_filter={"days": 7}
)

# Group by category
by_category = {}
for group in duplicates:
    for img in group:
        cat = img.get('metadata', {}).get('category', 'uncategorized')
        if cat not in by_category:
            by_category[cat] = 0
        by_category[cat] += 1

print("Weekly Duplicate Report:")
for category, count in by_category.items():
    print(f"  {category}: {count} duplicates")
```

### **Example 4: Advanced Filtering**

```python
# Find similar fashion items uploaded this month
import datetime

start_of_month = datetime.datetime(2024, 10, 1).isoformat()
end_of_month = datetime.datetime(2024, 10, 31).isoformat()

duplicates = search_engine.find_duplicates(
    threshold=0.88,  # Loosely similar
    time_filter={
        "start": start_of_month,
        "end": end_of_month
    },
    metadata_filters={
        "category": "fashion",
        "status": "active"
    }
)

print(f"Found {len(duplicates)} fashion duplicate groups in October")
```

---

## 💡 **Use Cases**

### **1. Daily Maintenance**

```bash
# Check for duplicates uploaded today
GET /duplicates?hours=24&threshold=0.98
```

**Use Case**: Remove exact duplicates uploaded in last 24 hours

---

### **2. Quality Control**

```bash
# Find near-duplicates in product catalog
GET /duplicates?category=product&threshold=0.95
```

**Use Case**: Identify similar product images for quality review

---

### **3. Content Moderation**

```bash
# Check recent uploads for similar content
GET /duplicates?hours=6&threshold=0.90
```

**Use Case**: Catch similar/duplicate content in recent uploads

---

### **4. Storage Optimization**

```bash
# Find exact duplicates across entire database
GET /duplicates?threshold=0.99
```

**Use Case**: Free up storage by removing identical files

---

### **5. Campaign Deduplication**

```bash
# Find duplicates in specific date range
GET /duplicates?start_date=2024-01-01&end_date=2024-01-31&category=campaign
```

**Use Case**: Clean up duplicates from a specific campaign period

---

### **6. Category Cleanup**

```python
# Python - clean up specific category
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    metadata_filters={
        "category": "fashion",
        "season": "summer"
    }
)
```

**Use Case**: Remove duplicates from specific product category and season

---

## 🎛️ **Filter Priority**

When multiple time filters are provided, the priority is:

1. **`hours`** (highest priority)
2. **`days`**
3. **`start_date` / `end_date`** (lowest priority)

```bash
# This uses hours=24 (days=7 is ignored)
GET /duplicates?hours=24&days=7

# This uses days=7
GET /duplicates?days=7&start_date=2024-01-01
```

---

## 📊 **Performance Tips**

### **1. Use Time Filters for Large Datasets**

```python
# BAD: Scan entire database daily
duplicates = search_engine.find_duplicates(threshold=0.95)  # Slow for 100k+ images

# GOOD: Only check recent uploads
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"hours": 24}  # Fast!
)
```

### **2. Combine Filters to Reduce Scope**

```python
# Narrow down search with multiple filters
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"days": 7},
    metadata_filters={"category": "product"}
)
# Much faster than scanning everything!
```

### **3. Adjust Threshold Based on Use Case**

| Threshold | Use Case | Speed |
|-----------|----------|-------|
| 0.99 | Exact duplicates only | Fastest |
| 0.95 | Near duplicates (default) | Fast |
| 0.90 | Similar images | Medium |
| 0.85 | Loosely similar | Slower |

---

## 🔧 **Implementation Details**

### **How Filters Work**

1. **Elasticsearch Query**: Filters are applied at the **query level** using Elasticsearch's `bool` query
2. **Early Filtering**: Only matching documents are fetched (not filtered in memory)
3. **Performance**: Filters significantly reduce data volume and processing time

### **Elasticsearch Query Structure**

```json
{
  "query": {
    "bool": {
      "must": [
        {
          "range": {
            "timestamp": {
              "gte": "2024-10-01T00:00:00"
            }
          }
        },
        {
          "term": {
            "metadata.category.keyword": "product"
          }
        }
      ]
    }
  }
}
```

---

## 📚 **Additional Examples**

### **E-commerce: Product Deduplication**

```python
# Find duplicate product images from last month
duplicates = search_engine.find_duplicates(
    threshold=0.95,
    time_filter={"days": 30},
    metadata_filters={
        "category": "product",
        "status": "active"
    }
)
```

### **Social Media: Content Moderation**

```python
# Find similar content uploaded in last hour
duplicates = search_engine.find_duplicates(
    threshold=0.88,
    time_filter={"hours": 1},
    use_clustering=False  # Force ES queries for small dataset
)
```

### **Photography: Archive Management**

```python
# Find duplicates from specific photo shoot
duplicates = search_engine.find_duplicates(
    threshold=0.92,
    time_filter={
        "start": "2024-09-15",
        "end": "2024-09-15"
    },
    metadata_filters={
        "shoot_id": "wedding_001",
        "photographer": "john_doe"
    }
)
```

---

## 🎯 **Summary**

### **Key Features**:

| Feature | Description | Example |
|---------|-------------|---------|
| **Time Filters** | Filter by hours, days, or date range | `{"hours": 24}` |
| **Metadata Filters** | Filter by category or custom fields | `{"category": "product"}` |
| **Combined Filters** | Mix multiple filters | Time + category + threshold |
| **Flexible Thresholds** | Adjust similarity level | 0.80 - 0.99 |
| **Auto-Optimization** | Automatically uses clustering for large datasets | >= 5,000 images |

### **Common Use Cases**:

✅ Daily duplicate removal  
✅ Category-specific cleanup  
✅ Recent upload monitoring  
✅ Campaign deduplication  
✅ Storage optimization  
✅ Quality control  

---

**Ready to use?** Your API and Python code are fully updated with filtering support! 🚀

