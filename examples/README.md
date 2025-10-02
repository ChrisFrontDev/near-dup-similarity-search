# Python Examples

Complete Python examples for using the Near-Duplicate Similarity Search API.

## 📁 Files

- **`s3_indexing_example.py`** - Complete S3 indexing examples with different credential methods

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install requests python-dotenv boto3
```

### 2. Configure AWS Credentials

Choose one of these methods:

#### Method A: .env File (Recommended)

Create a `.env` file in the project root:

```bash
# .env
AWS_ACCESS_KEY_ID=your-access-key-here
AWS_SECRET_ACCESS_KEY=your-secret-key-here
AWS_DEFAULT_REGION=us-east-1
```

Then in your Python code:

```python
from dotenv import load_dotenv
load_dotenv()

# Credentials are now available in environment
import requests

response = requests.post(
    "http://localhost:8001/index-from-s3",
    json={"s3_url": "s3://my-bucket/image.jpg"}
)
print(response.json())
```

#### Method B: Set in Python

```python
import os

os.environ['AWS_ACCESS_KEY_ID'] = 'your-access-key'
os.environ['AWS_SECRET_ACCESS_KEY'] = 'your-secret-key'
os.environ['AWS_DEFAULT_REGION'] = 'us-east-1'

# Now make API calls
import requests
response = requests.post(
    "http://localhost:8001/index-from-s3",
    json={"s3_url": "s3://my-bucket/image.jpg"}
)
```

#### Method C: Use AWS CLI Credentials

If you have AWS CLI configured (`~/.aws/credentials`), no setup needed!

```python
import requests

# boto3 automatically picks up credentials from ~/.aws/credentials
response = requests.post(
    "http://localhost:8001/index-from-s3",
    json={"s3_url": "s3://my-bucket/image.jpg"}
)
```

### 3. Run Examples

```bash
# Start the API server first
cd ..
python run.py

# In another terminal, run examples
cd examples
python s3_indexing_example.py
```

## 📝 Example: Index Single Image

```python
import os
import requests
from dotenv import load_dotenv

# Load credentials
load_dotenv()

# Index from S3
response = requests.post(
    "http://localhost:8001/index-from-s3",
    json={
        "s3_url": "s3://my-bucket/products/shoe1.jpg",
        "category": "shoes",
        "check_for_duplicates": True
    }
)

result = response.json()
print(f"Indexed: {result['image_id']}")
print(f"S3 URL: {result['s3_url']}")
```

## 📝 Example: Index Multiple Images

```python
import requests
from dotenv import load_dotenv

load_dotenv()

s3_urls = [
    "s3://my-bucket/products/shoe1.jpg",
    "s3://my-bucket/products/shoe2.jpg",
    "s3://my-bucket/products/shoe3.jpg",
]

for s3_url in s3_urls:
    response = requests.post(
        "http://localhost:8001/index-from-s3",
        json={
            "s3_url": s3_url,
            "category": "shoes"
        }
    )
    
    if response.status_code == 200:
        result = response.json()
        print(f"✅ Indexed: {result['image_id']}")
    else:
        print(f"❌ Failed: {s3_url}")
```

## 📝 Example: Search for Similar Images

```python
import requests

# Upload a query image and search
with open("query_image.jpg", "rb") as f:
    response = requests.post(
        "http://localhost:8001/search",
        files={"file": f},
        data={"k": 10, "min_score": 0.7}
    )

results = response.json()
print(f"Found {len(results['results'])} similar images")

for result in results["results"]:
    print(f"- {result['s3_url']} (score: {result['score']})")
```

## 🔒 Security Best Practices

### Development

1. **Use .env file** for local development
2. **Add .env to .gitignore** (already done)
3. **Never commit credentials** to version control

### Production

1. **Use Kubernetes Secrets** for credentials
2. **Use IAM roles** on AWS (EC2, EKS)
3. **Rotate credentials** regularly
4. **Use AWS Secrets Manager** for sensitive data

See `../_infra/SECRETS_MANAGEMENT.md` for complete production guide.

## 📖 More Examples

Check the complete examples in `s3_indexing_example.py`:

- ✅ Multiple credential methods
- ✅ Error handling
- ✅ Batch indexing
- ✅ Duplicate detection
- ✅ Complete workflows

## 🔗 Related Documentation

- [Main README](../README.md) - Getting started
- [API Guide](../docs/API_GUIDE.md) - Complete API documentation
- [S3 Indexing Guide](../docs/S3_INDEXING_GUIDE.md) - Detailed S3 workflow
- [Architecture Overview](../docs/ARCHITECTURE.md) - Visual flow diagrams

## 💡 Need Help?

- Check the [API Guide](../docs/API_GUIDE.md) for all endpoints
- See [S3 Indexing Guide](../docs/S3_INDEXING_GUIDE.md) for S3 details
- Visit http://localhost:8001/docs for interactive API documentation

