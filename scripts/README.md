# Scripts

Utility scripts for managing and indexing images.

## 📁 Available Scripts

### `index_from_s3.py`

Index images from S3 bucket into Elasticsearch.

**Prerequisites:**
```bash
pip install boto3 requests tqdm
```

**Configure AWS Credentials:**
```bash
export AWS_ACCESS_KEY_ID="Myacesskey"
export AWS_SECRET_ACCESS_KEY="mysecret"
export AWS_DEFAULT_REGION="us-east-1"
```

**Usage Examples:**

```bash
# Index all images from a bucket
python scripts/index_from_s3.py --bucket my-bucket

# Index images from specific folder
python scripts/index_from_s3.py --bucket my-bucket --prefix products/

# Index with custom category
python scripts/index_from_s3.py --bucket my-bucket --category products

# Skip duplicate checking (faster)
python scripts/index_from_s3.py --bucket my-bucket --no-duplicates-check

# Limit number of images
python scripts/index_from_s3.py --bucket my-bucket --limit 100

# From a file with S3 URLs
python scripts/index_from_s3.py --file s3_urls.txt
```

**File Format for `--file` option:**
```text
# s3_urls.txt
s3://my-bucket/images/image1.jpg
s3://my-bucket/images/image2.jpg
s3://my-bucket/products/product1.jpg
# Lines starting with # are ignored
```

## 🔧 Common Workflows

### 1. Initial Bulk Index

Index all existing images from your S3 bucket:

```bash
# 1. Make sure API is running
kubectl port-forward -n similarity-search svc/similarity-search 8000:80

# 2. Index all images
python scripts/index_from_s3.py \
  --bucket your-bucket-name \
  --category initial_load \
  --no-duplicates-check
```

### 2. Incremental Updates

Index only new images (with duplicate checking):

```bash
python scripts/index_from_s3.py \
  --bucket your-bucket-name \
  --prefix new-uploads/ \
  --category uploads
```

### 3. Re-index Specific Category

```bash
# Create file with URLs to re-index
aws s3 ls s3://your-bucket/products/ --recursive | \
  awk '{print "s3://your-bucket/" $4}' > products.txt

# Index them
python scripts/index_from_s3.py \
  --file products.txt \
  --category products
```

## 📊 Performance Tips

1. **Skip Duplicate Check** for initial bulk loading:
   ```bash
   --no-duplicates-check
   ```
   This can be 2-3x faster for large datasets.

2. **Use Prefix** to index specific folders only:
   ```bash
   --prefix images/2024/
   ```

3. **Batch Processing** for very large buckets:
   ```bash
   # Process in chunks
   python scripts/index_from_s3.py --bucket my-bucket --limit 1000
   # Repeat with different prefixes
   ```

## 🚀 Quick Start

```bash
# 1. Set AWS credentials
export AWS_ACCESS_KEY_ID="your-key"
export AWS_SECRET_ACCESS_KEY="your-secret"
export AWS_DEFAULT_REGION="us-east-1"

# 2. Install dependencies
pip install boto3 requests tqdm

# 3. Run the script
python scripts/index_from_s3.py --bucket your-bucket --category products
```

## 📝 Notes

- Script requires the API to be running (`localhost:8000`)
- AWS credentials must have S3 read access
- Progress bar shows real-time indexing status
- Duplicates are automatically skipped (unless `--no-duplicates-check`)
- Failed images are logged and counted

## 🔗 Related Documentation

- [S3 Indexing Guide](../docs/S3_INDEXING_GUIDE.md)
- [Secrets Management](../_infra/SECRETS_MANAGEMENT.md)
- [API Documentation](../docs/README.md)

