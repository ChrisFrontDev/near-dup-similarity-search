#!/usr/bin/env python3
"""
Index images from S3 bucket into Elasticsearch

Usage:
    python scripts/index_from_s3.py --bucket my-bucket --prefix images/
    python scripts/index_from_s3.py --bucket my-bucket --category products
    python scripts/index_from_s3.py --file s3_urls.txt
"""

import argparse
import boto3
import requests
from tqdm import tqdm
from pathlib import Path
import sys

# Default configuration
API_URL = "http://localhost:8000/index-from-s3"
DEFAULT_CATEGORY = "s3_indexed"

def list_s3_images(bucket, prefix="", region=None):
    """List all images in S3 bucket with given prefix"""
    try:
        s3 = boto3.client('s3', region_name=region) if region else boto3.client('s3')
        paginator = s3.get_paginator('list_objects_v2')
        
        page_iterator = paginator.paginate(
            Bucket=bucket,
            Prefix=prefix
        )
        
        images = []
        image_extensions = ('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.gif', '.webp')
        
        print(f"📦 Scanning s3://{bucket}/{prefix}...")
        
        for page in page_iterator:
            if 'Contents' in page:
                for obj in page['Contents']:
                    key = obj['Key']
                    if key.lower().endswith(image_extensions):
                        images.append({
                            'url': f"s3://{bucket}/{key}",
                            'key': key,
                            'size': obj['Size']
                        })
        
        return images
    
    except Exception as e:
        print(f"❌ Error listing S3 bucket: {e}")
        sys.exit(1)


def index_image(s3_url, category=DEFAULT_CATEGORY, check_duplicates=True, api_url=API_URL):
    """Index a single image from S3"""
    try:
        response = requests.post(
            api_url,
            data={
                "s3_url": s3_url,
                "category": category,
                "check_for_duplicates": check_duplicates,
                "similarity_threshold": 0.85
            },
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            return {"success": True, "result": result}
        else:
            return {"success": False, "error": response.text}
    
    except Exception as e:
        return {"success": False, "error": str(e)}


def read_urls_from_file(filepath):
    """Read S3 URLs from a text file (one per line)"""
    urls = []
    with open(filepath, 'r') as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith('#'):
                urls.append(line)
    return urls


def main():
    parser = argparse.ArgumentParser(
        description="Index images from S3 into Elasticsearch",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Index all images from a bucket
  python scripts/index_from_s3.py --bucket my-bucket
  
  # Index images with specific prefix
  python scripts/index_from_s3.py --bucket my-bucket --prefix products/
  
  # Index with custom category
  python scripts/index_from_s3.py --bucket my-bucket --category products
  
  # Index from a file with S3 URLs
  python scripts/index_from_s3.py --file s3_urls.txt
  
  # Skip duplicate checking (faster)
  python scripts/index_from_s3.py --bucket my-bucket --no-duplicates-check
        """
    )
    
    # Input options
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument('--bucket', help='S3 bucket name')
    input_group.add_argument('--file', help='File with S3 URLs (one per line)')
    
    # S3 options
    parser.add_argument('--prefix', default='', help='S3 prefix/folder (e.g., images/)')
    parser.add_argument('--region', help='AWS region (default: from credentials)')
    
    # Indexing options
    parser.add_argument('--category', default=DEFAULT_CATEGORY, help=f'Category for images (default: {DEFAULT_CATEGORY})')
    parser.add_argument('--no-duplicates-check', action='store_true', help='Skip duplicate checking (faster)')
    parser.add_argument('--api-url', default=API_URL, help=f'API endpoint URL (default: {API_URL})')
    parser.add_argument('--limit', type=int, help='Limit number of images to index')
    
    args = parser.parse_args()
    
    # Collect S3 URLs
    if args.bucket:
        print(f"🔍 Scanning S3 bucket: s3://{args.bucket}/{args.prefix}")
        images = list_s3_images(args.bucket, args.prefix, args.region)
        s3_urls = [img['url'] for img in images]
        
        # Show size statistics
        total_size = sum(img['size'] for img in images)
        print(f"📊 Found {len(s3_urls)} images ({total_size / (1024**2):.1f} MB total)")
    else:
        print(f"📄 Reading URLs from: {args.file}")
        s3_urls = read_urls_from_file(args.file)
        print(f"📊 Found {len(s3_urls)} URLs")
    
    if not s3_urls:
        print("❌ No images found!")
        sys.exit(1)
    
    # Apply limit if specified
    if args.limit:
        s3_urls = s3_urls[:args.limit]
        print(f"⚠️  Limited to {args.limit} images")
    
    # Index images
    print(f"\n🚀 Indexing {len(s3_urls)} images...")
    print(f"   Category: {args.category}")
    print(f"   Duplicate check: {'No' if args.no_duplicates_check else 'Yes'}")
    print(f"   API URL: {args.api_url}\n")
    
    stats = {
        'success': 0,
        'duplicate': 0,
        'error': 0
    }
    
    with tqdm(total=len(s3_urls), desc="Indexing", unit="img") as pbar:
        for s3_url in s3_urls:
            result = index_image(
                s3_url,
                category=args.category,
                check_duplicates=not args.no_duplicates_check,
                api_url=args.api_url
            )
            
            if result['success']:
                if result['result'].get('duplicate_found'):
                    stats['duplicate'] += 1
                    tqdm.write(f"⏭️  Duplicate: {s3_url}")
                else:
                    stats['success'] += 1
                    tqdm.write(f"✅ Indexed: {s3_url}")
            else:
                stats['error'] += 1
                tqdm.write(f"❌ Error: {s3_url} - {result['error']}")
            
            pbar.update(1)
    
    # Final summary
    print("\n" + "="*60)
    print("📊 Indexing Summary")
    print("="*60)
    print(f"✅ Successfully indexed: {stats['success']}")
    print(f"⏭️  Skipped (duplicates): {stats['duplicate']}")
    print(f"❌ Errors: {stats['error']}")
    print(f"📈 Total processed: {len(s3_urls)}")
    print("="*60)
    
    if stats['error'] > 0:
        print("\n⚠️  Some images failed to index. Check the logs above.")
        sys.exit(1)
    else:
        print("\n✨ All images indexed successfully!")
        sys.exit(0)


if __name__ == '__main__':
    main()

