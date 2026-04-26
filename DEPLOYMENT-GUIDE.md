# TravelBot Deployment Guide

This guide covers deploying the TravelBot application to various cloud platforms with optimized configurations for production use.

## Quick Start

### Prerequisites

- **Python 3.11** (matching the production Dockerfile)
- Git
- pip (Python package installer)

### 1. Environment Setup

Create a `.env` file with your API keys:

```bash
# Required
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL_NAME=gpt-4o-mini

# Optional - for enhanced features
RAPIDAPI_KEY=your_rapidapi_key_here
FLIGHTAPI_API_KEY=your_flightapi_key_here
OPENWEATHER_API_KEY=your_openweather_key_here
EXCHANGERATE_API_KEY=your_exchangerate_key_here

# Memory optimization settings
CHROMA_DB_PATH=./chroma_db
CHROMA_CACHE_SIZE=50
MAX_SESSION_MESSAGES=50
PORT=8000
```

### 2. Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Start the development server
python main.py
```

Visit http://localhost:8000 to access the chat interface.

## Cloud Deployment

### Google Cloud Run (Recommended)

#### Option 1: Using gcloud CLI

```bash
# Build and deploy
gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/travelbot
gcloud run deploy travelbot --image gcr.io/YOUR_PROJECT_ID/travelbot --platform managed --region asia-southeast1 --allow-unauthenticated
```

#### Option 2: Using Docker (Fixed)

The Dockerfile has been updated to fix the shell parameter expansion issue:

```dockerfile
# Fixed CMD instruction
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --limit-concurrency 100"]
```

Build and push:
```bash
docker build -t gcr.io/YOUR_PROJECT_ID/travelbot .
docker push gcr.io/YOUR_PROJECT_ID/travelbot
```

#### Google Cloud Environment Variables

Set these in your Cloud Run service configuration:

- `OPENAI_API_KEY`: Your OpenAI API key
- `OPENAI_MODEL_NAME`: `gpt-4o-mini` (recommended)
- `PORT`: `8080` (Cloud Run default)
- `CHROMA_DB_PATH`: `/tmp/chroma_db` (ephemeral storage)
- `MAX_SESSION_MESSAGES`: `50`
- `CHROMA_CACHE_SIZE`: `50`

#### Google Cloud Secrets Manager Integration

For production, store sensitive data in Google Cloud Secrets Manager:

```bash
# Create secrets
gcloud secrets create openai-api-key --data-file=- <<< "your-api-key"
gcloud secrets create rapidapi-key --data-file=- <<< "your-rapidapi-key"

# Grant Cloud Run access
gcloud secrets add-iam-policy-binding openai-api-key \
  --member="serviceAccount:YOUR_SERVICE_ACCOUNT" \
  --role="roles/secretmanager.secretAccessor"
```

### AWS Lambda + API Gateway

#### Using AWS SAM

1. Install AWS SAM CLI
2. Create `template.yaml`:

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Transform: AWS::Serverless-2016-10-31

Resources:
  TravelBotFunction:
    Type: AWS::Serverless::Function
    Properties:
      CodeUri: .
      Handler: main.handler
      Runtime: python3.11
      Environment:
        Variables:
          OPENAI_API_KEY: !Sub "{{resolve:secretsmanager:${OpenAISecret}}}"
          OPENAI_MODEL_NAME: gpt-4o-mini
      Events:
        HttpApi:
          Type: HttpApi
          Properties:
            Path: /{proxy+}
            Method: ANY
```

3. Deploy:
```bash
sam build
sam deploy --guided
```

### Azure Functions

1. Install Azure Functions Core Tools
2. Create `function.json`:

```json
{
  "bindings": [
    {
      "authLevel": "anonymous",
      "type": "httpTrigger",
      "direction": "in",
      "name": "req",
      "methods": ["get", "post"]
    },
    {
      "type": "http",
      "direction": "out",
      "name": "$return"
    }
  ]
}
```

3. Deploy:
```bash
func azure functionapp publish YOUR_FUNCTION_APP
```

### Heroku

1. Create `Procfile`:

```
web: uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1 --limit-concurrency 100
```

2. Deploy:
```bash
heroku create your-travelbot-app
git push heroku main
heroku config:set OPENAI_API_KEY=your-key
```

## Memory Optimization

### Production Settings

The application includes several memory optimization features:

1. **ChromaDB Cache Limit**: Set `CHROMA_CACHE_SIZE=50` to limit vector cache
2. **Session Message Limit**: Set `MAX_SESSION_MESSAGES=50` to prevent memory bloat
3. **Worker Limit**: Use `--workers 1` for single-worker deployment
4. **Concurrency Limit**: Use `--limit-concurrency 100` to control concurrent requests

### Monitoring Memory Usage

Use the `/api/stats` endpoint to monitor memory usage:

```bash
curl https://your-app.com/api/stats
```

Response includes:
- Total conversations
- Unique users
- Active sessions
- Memory usage statistics
- TTS availability

### Manual Cleanup

Trigger manual memory cleanup:

```bash
curl -X POST https://your-app.com/api/cleanup
```

## Performance Optimization

### Database Persistence

For production deployments with persistent storage:

```bash
# Use external database for ChromaDB
CHROMA_DB_PATH=/persistent/storage/chroma_db
```

### Caching Strategy

1. **Vector Cache**: Limited to 50 items by default
2. **Session Cache**: Limited to 50 messages per session
3. **Active Sessions**: Limited to 100 concurrent sessions

### Scaling Considerations

- **CPU**: Application is CPU-intensive due to LLM processing
- **Memory**: Monitor memory usage with `/api/stats`
- **Network**: API calls to external services (OpenAI, weather, etc.)

## Troubleshooting

### Common Issues

1. **Port Binding Error**: Ensure `PORT` environment variable is set
2. **Memory Issues**: Monitor with `/api/stats` and adjust limits
3. **API Key Errors**: Verify all required API keys are configured
4. **Docker Build Issues**: Use the fixed Dockerfile with shell parameter expansion

### Health Checks

Use the `/health` endpoint for health monitoring:

```bash
curl https://your-app.com/health
```

### Logs and Monitoring

Enable structured logging for production:

```python
import logging
logging.basicConfig(level=logging.INFO)
```

## Security Considerations

1. **API Keys**: Never commit API keys to version control
2. **Environment Variables**: Use environment variables or secrets management
3. **HTTPS**: Always use HTTPS in production
4. **Rate Limiting**: Consider implementing rate limiting for API endpoints
5. **Input Validation**: The application validates all user inputs

## Cost Optimization

1. **Model Selection**: Use `gpt-4o-mini` for cost-effective performance
2. **Caching**: Leverage vector caching to reduce API calls
3. **Session Management**: Limit session history to reduce memory usage
4. **Resource Monitoring**: Monitor usage with `/api/stats`

## Support

For issues or questions:

1. Check the `/health` endpoint
2. Monitor memory usage with `/api/stats`
3. Review application logs
4. Check API key configurations
5. Verify environment variables

## Next Steps

1. Set up monitoring and alerting
2. Configure backup strategies for persistent data
3. Implement CI/CD pipeline
4. Set up load testing
5. Configure auto-scaling rules