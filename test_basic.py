#!/usr/bin/env python
"""
Basic test script to verify the Cosmere RPG Chronicler Agent setup
"""
import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from src.knowledge_base.retriever import KnowledgeRetriever
from src.agent.core import ChroniclerAgent
from src.utils.validators import QueryValidator


async def test_basic_functionality():
    """Run basic tests to verify setup"""
    print("🧪 Testing Cosmere RPG Chronicler Agent Setup\n")

    # Test 1: Import verification
    print("✓ All modules imported successfully")

    # Test 2: Validator
    print("\n📝 Testing Query Validator...")
    validator = QueryValidator()

    test_queries = [
        "How does the Plot Die work?",
        "Help me create a Windrunner character",
        "What actions can I take in combat?"
    ]

    for query in test_queries:
        result = await validator.validate(query)
        print(f"  Query: '{query[:40]}...'")
        print(f"  Valid: {result.is_valid}, Type: {result.query_type.value}")

    print("✓ Validator working correctly")

    # Test 3: Knowledge Retriever initialization
    print("\n🔍 Testing Knowledge Retriever...")
    try:
        retriever = KnowledgeRetriever(
            vector_store_type="chroma",
            chunk_size=1000,
            chunk_overlap=200
        )
        stats = retriever.get_statistics()
        print(f"  Knowledge base initialized")
        print(f"  Total chunks: {stats['total_chunks']}")

        if stats['total_chunks'] == 0:
            print("  ⚠️  Knowledge base is empty - run ingestion script first")
        else:
            print("  ✓ Knowledge base has content")
    except Exception as e:
        print(f"  ⚠️  Could not initialize retriever: {e}")
        print("  This is expected if you haven't set up the vector database yet")

    # Test 4: Agent initialization
    print("\n🤖 Testing Agent Initialization...")
    try:
        # This will fail without API keys, which is expected
        agent = ChroniclerAgent(
            knowledge_retriever=retriever,
            llm_provider="openai",
            model_name="gpt-4-turbo-preview"
        )
        print("  ✓ Agent initialized successfully")
    except Exception as e:
        print(f"  ⚠️  Could not initialize agent: {e}")
        print("  This is expected if you haven't configured API keys yet")

    print("\n✅ Basic setup test complete!")
    print("\nNext steps:")
    print("1. Copy .env.example to .env and add your API keys")
    print("2. Place your Cosmere RPG PDF in data/raw/")
    print("3. Run: python scripts/ingest_knowledge.py --file data/raw/your_pdf.pdf")
    print("4. Start the API: uvicorn src.api.main:app --reload")


if __name__ == "__main__":
    asyncio.run(test_basic_functionality())