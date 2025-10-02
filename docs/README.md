# 📚 Technical Documentation

This directory contains detailed technical documentation for the Near-Duplicate Similarity Search project.

## 📋 Documentation Index

### 🚀 Quick Start & API
- **[API Guide](API_GUIDE.md)** - Complete guide for every API endpoint
- **[API Endpoints Reference](API_ENDPOINTS.md)** - Quick reference table
- **[Architecture Overview](ARCHITECTURE.md)** - Visual diagrams & flow explanations for each endpoint
- **[S3 Indexing Guide](S3_INDEXING_GUIDE.md)** - Detailed guide for S3 integration

### 🔍 Search & Duplicate Detection
- **[1-to-N vs N-to-N Guide](1_TO_N_VS_N_TO_N.md)** - Understanding similarity search vs duplicate detection ⭐
- **[Duplicate Filtering Guide](DUPLICATE_FILTERING_GUIDE.md)** - Time & metadata filtering for faster duplicate detection 🎯

### 🏗️ Infrastructure & Deployment
- **[Kubernetes Deployment](KUBERNETES.md)** - Kubernetes deployment guide
- **[Kubernetes Summary](KUBERNETES_DEPLOYMENT_SUMMARY.md)** - Deployment summary
- **[Infrastructure Migration](INFRASTRUCTURE_MIGRATION.md)** - Migration to `_infra/` directory
- **[Secrets Management](_infra/../_infra/SECRETS_MANAGEMENT.md)** - Secure credential management
- **[Quick Reference](QUICK_REFERENCE.md)** - Quick commands & references

### 📊 Production & Deployment
- **[Production Checklist](PRODUCTION_CHECKLIST.md)** - Complete checklist for production deployment
- **[Production Summary](PRODUCTION_READY_SUMMARY.md)** - Overview of production-ready features
- **[S3 Improvements Summary](S3_IMPROVEMENTS_SUMMARY.md)** - S3 integration enhancements
- **[Code Review S3](CODE_REVIEW_S3.md)** - S3 integration review

### ⚕️ Health & Monitoring
- **[Health Checks](HEALTH_CHECKS.md)** - Health check system documentation
- **[Helm Deployment](HELM_DEPLOYMENT.md)** - Helm deployment details

## 🔗 Quick Links

- **Main README**: [../README.md](../README.md) - Getting started guide
- **API Documentation**: Available at `/docs` when server is running
- **Tests**: [../tests/](../tests/) - Test files and testing guides

## 📖 How to Use This Documentation

1. **Getting Started**: Start with the main [README.md](../README.md)
2. **Understanding the System**: Read the [Architecture Overview](ARCHITECTURE.md) for visual flow diagrams
3. **Search Modes**: Learn the difference between [1-to-N vs N-to-N](1_TO_N_VS_N_TO_N.md) search modes
4. **Using the API**: Check the [API Guide](API_GUIDE.md) and [API Endpoints Reference](API_ENDPOINTS.md)
5. **Production**: Review the [Kubernetes Deployment](KUBERNETES.md) and production checklist
6. **S3 Integration**: Follow the [S3 Indexing Guide](S3_INDEXING_GUIDE.md) for cloud storage

## 💡 Need Help?

- **Visual Learner?** Start with [ARCHITECTURE.md](ARCHITECTURE.md) for flow diagrams
- **Search vs Duplicates?** Read [1_TO_N_VS_N_TO_N.md](1_TO_N_VS_N_TO_N.md) to understand the difference ⭐
- **Filtering Duplicates?** Check [DUPLICATE_FILTERING_GUIDE.md](DUPLICATE_FILTERING_GUIDE.md) for time & metadata filters
- **API User?** Check [API_GUIDE.md](API_GUIDE.md) for complete endpoint documentation
- **Deploying?** Follow [KUBERNETES.md](KUBERNETES.md) or `../_infra/README.md`
- **Interactive Docs**: Start the server and visit `/docs` for Swagger UI
- **Quick Commands**: See [QUICK_REFERENCE.md](QUICK_REFERENCE.md)
