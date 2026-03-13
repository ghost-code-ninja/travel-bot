# Makefile for TravelBot AI Assistant

.PHONY: help install run clean test lint format check dev-setup validate info

# Default target
help:
	@echo "TravelBot AI Assistant - Available Commands:"
	@echo ""
	@echo "Setup and Installation:"
	@echo "  install   - Install Python dependencies"
	@echo "  dev-setup - Setup development environment with additional tools"
	@echo ""
	@echo "Execution:"
	@echo "  run       - Run the TravelBot application"
	@echo "  docker    - Run with Docker Compose"
	@echo ""
	@echo "Development:"
	@echo "  lint      - Run code linting with flake8"
	@echo "  format    - Format code with black"
	@echo "  check     - Run all code quality checks"
	@echo "  test      - Run unit tests"
	@echo ""
	@echo "Maintenance:"
	@echo "  clean     - Clean up generated files and cache"
	@echo "  reset-db  - Reset ChromaDB database"
	@echo "  env-check - Check environment variable configuration"
	@echo ""

# Install dependencies
install:
	@echo "Installing Python dependencies..."
	pip install -r requirements.txt
	@echo "✅ Dependencies installed successfully!"

# Run the main application
run:
	@echo "🤖 Starting TravelBot AI Assistant..."
	python main.py

# Run with Docker
docker:
	@echo "🐳 Starting TravelBot with Docker Compose..."
	docker-compose up --build

# Environment variable check
env-check:
	@echo "Checking environment configuration..."
	@python -c "import os; from dotenv import load_dotenv; load_dotenv(); \
	vars_to_check = ['OPENAI_API_KEY']; \
	missing = [v for v in vars_to_check if not os.getenv(v)]; \
	print('✅ All required environment variables are set!') if not missing else print(f'❌ Missing variables: {missing}')"

# Code quality checks
lint:
	@echo "Running code linting..."
	@pip list | grep -q flake8 || pip install flake8
	flake8 main.py --max-line-length=120 --ignore=E501,W503

format:
	@echo "Formatting code..."
	@pip list | grep -q black || pip install black
	black main.py --line-length=120

check: lint
	@echo "Running all code quality checks..."
	@python -m py_compile main.py
	@echo "✅ All checks passed!"

# Test runner
test:
	@echo "Running tests..."
	@python -c "import main; print('✅ Module imports successfully')"
	@python -c "import fastapi, langchain, chromadb; print('✅ All dependencies available')"
	@echo "✅ Basic smoke tests passed!"

# Clean up generated files
clean:
	@echo "Cleaning up generated files..."
	rm -rf __pycache__ .pytest_cache
	find . -name "*.pyc" -delete
	find . -name "*.pyo" -delete
	find . -name ".DS_Store" -delete
	@echo "✅ Cleanup completed!"

# Reset ChromaDB database
reset-db:
	@echo "Resetting ChromaDB database..."
	rm -rf chroma_data chroma_db
	@echo "✅ Database reset completed!"

# Development setup with additional tools
dev-setup: install
	@echo "Setting up development environment..."
	pip install black flake8 pytest
	@echo "✅ Development environment ready!"

# Quick validation of the setup
validate: env-check
	@echo "Validating project setup..."
	@python -c "import openai, dotenv, fastapi, langchain, chromadb; print('✅ All imports successful')"
	@echo "✅ Project validation completed!"

# Show project information
info:
	@echo "🤖 TravelBot AI Assistant"
	@echo "========================="
	@echo "Purpose: AI-powered travel assistant with real-time chat"
	@echo "Technology: LangChain + OpenAI + FastAPI + ChromaDB"
	@echo "Features: Hotel search, flight booking, weather, activities"
	@echo "Architecture: WebSocket chat with vector memory"
	@echo ""
	@echo "Project Structure:"
	@find . -maxdepth 2 -name "*.py" -o -name "*.md" -o -name "*.yml" -o -name "Dockerfile" | head -15
	@echo ""
	@echo "Usage: make run (after configuring .env file)"

# Docker operations
docker-build:
	@echo "Building Docker image..."
	docker build -t travelbot .

docker-logs:
	@echo "Viewing Docker logs..."
	docker-compose logs -f

docker-stop:
	@echo "Stopping Docker containers..."
	docker-compose down

docker-clean:
	@echo "Cleaning Docker resources..."
	docker-compose down --volumes --rmi all
