# Cosmere RPG Chronicler Agent - Quick Start Guide

## Prerequisites

- Python 3.11 or higher
- Git
- OpenAI API key (or Anthropic API key)
- The Cosmere RPG reference document (PDF)

## Installation

### 1. Clone the Repository

```bash
git clone https://github.com/fastestknown/Cosmere-RPG-Guide.git
cd Cosmere-RPG-Guide
```

### 2. Set Up Virtual Environment

```bash
python -m venv venv

# On macOS/Linux:
source venv/bin/activate

# On Windows:
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment

```bash
cp .env.example .env
```

Edit `.env` and add your API keys:
- `OPENAI_API_KEY` - Your OpenAI API key
- Choose and configure your vector database (Chroma is default)

### 5. Prepare Knowledge Base

Place your Cosmere RPG reference document in the `data/raw/` directory:

```bash
cp /path/to/cosmere_rpg_reference.pdf data/raw/
```

### 6. Ingest Knowledge Base

```bash
python scripts/ingest_knowledge.py --file data/raw/cosmere_rpg_reference.pdf
```

## Usage

### Starting the API Server

```bash
uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

### API Documentation

Once running, visit:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### Example Queries

```python
import requests

# Ask a rules question
response = requests.post(
    "http://localhost:8000/query",
    json={
        "question": "How does the Plot Die work?",
        "session_id": "user123"
    }
)
print(response.json())

# Character creation help
response = requests.post(
    "http://localhost:8000/query",
    json={
        "question": "Help me create a Windrunner character",
        "session_id": "user123"
    }
)
print(response.json())
```

## Development

### Running Tests

```bash
pytest tests/
```

### Code Formatting

```bash
black src/
flake8 src/
```

### Type Checking

```bash
mypy src/
```

## Project Structure

```
cosmere-rpg-guide/
├── src/                    # Source code
│   ├── agent/             # Core agent logic
│   ├── knowledge_base/    # RAG system
│   ├── features/          # Feature modules
│   └── api/               # API endpoints
├── data/                  # Knowledge base storage
├── tests/                 # Test suites
└── deployment/            # Deployment configs
```

## Common Issues

### Issue: "No module named 'chromadb'"
**Solution:** Install ChromaDB: `pip install chromadb`

### Issue: Low retrieval accuracy
**Solution:** Adjust chunk size and overlap in `.env`:
- Increase `CHUNK_SIZE` for more context
- Increase `CHUNK_OVERLAP` for better continuity

### Issue: Slow response times
**Solution:**
- Enable caching: `CACHE_ENABLED=true`
- Reduce `MAX_RETRIEVAL_RESULTS`
- Use a faster model (e.g., gpt-3.5-turbo)

## Next Steps

1. **Fine-tune retrieval**: Adjust chunking parameters for your document
2. **Add monitoring**: Set up logging and metrics dashboards
3. **Expand features**: Implement additional feature modules
4. **Deploy**: Use Docker for production deployment

## Support

For issues or questions:
- GitHub Issues: [https://github.com/fastestknown/Cosmere-RPG-Guide/issues](https://github.com/fastestknown/Cosmere-RPG-Guide/issues)
- Documentation: See `/docs` directory

## License

[Your License Here]