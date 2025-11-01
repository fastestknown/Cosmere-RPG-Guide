#!/usr/bin/env python
"""
Knowledge Base Ingestion Script

This script processes the Cosmere RPG reference document and ingests it into the vector database.
"""
import asyncio
import argparse
import logging
from pathlib import Path
import sys
from typing import Optional

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.knowledge_base.retriever import KnowledgeRetriever
from src.knowledge_base.document_processor import DocumentProcessor
from src.utils.logger import setup_logger

# Set up logging
logger = setup_logger("ingest_knowledge")


async def ingest_document(
    file_path: Path,
    vector_store_type: str = "chroma",
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
    clear_existing: bool = False
) -> None:
    """
    Ingest a document into the knowledge base

    Args:
        file_path: Path to the document to ingest
        vector_store_type: Type of vector store to use
        chunk_size: Size of text chunks
        chunk_overlap: Overlap between chunks
        clear_existing: Whether to clear existing data
    """
    logger.info(f"Starting ingestion of {file_path}")

    # Validate file exists
    if not file_path.exists():
        logger.error(f"File not found: {file_path}")
        sys.exit(1)

    # Initialize components
    retriever = KnowledgeRetriever(
        vector_store_type=vector_store_type,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )

    processor = DocumentProcessor()

    # Clear existing data if requested
    if clear_existing:
        logger.info("Clearing existing knowledge base...")
        # Implementation would depend on vector store

    # Process the document
    logger.info("Processing document structure...")
    processed_doc = await processor.process_cosmere_rpg(file_path)

    # Ingest into knowledge base
    logger.info(f"Ingesting {len(processed_doc.chunks)} chunks...")

    for i, chunk in enumerate(processed_doc.chunks):
        if i % 10 == 0:
            logger.info(f"Progress: {i}/{len(processed_doc.chunks)} chunks")

        await retriever.ingest_chunk(
            content=chunk.content,
            metadata=chunk.metadata
        )

    # Verify ingestion
    stats = retriever.get_statistics()
    logger.info(f"Ingestion complete! Statistics:")
    logger.info(f"  Total chunks: {stats['total_chunks']}")
    logger.info(f"  Chunk size: {stats['chunk_size']}")
    logger.info(f"  Embedding model: {stats['embedding_model']}")

    # Test retrieval
    logger.info("Testing retrieval with sample query...")
    test_results = await retriever.retrieve(
        query="How does the Plot Die work?",
        top_k=3
    )

    if test_results:
        logger.info(f"✓ Retrieval test successful! Found {len(test_results)} results")
    else:
        logger.warning("⚠ Retrieval test returned no results")


async def validate_ingestion(
    vector_store_type: str = "chroma"
) -> None:
    """
    Validate that the knowledge base has been properly ingested

    Args:
        vector_store_type: Type of vector store to check
    """
    logger.info("Validating knowledge base...")

    retriever = KnowledgeRetriever(vector_store_type=vector_store_type)
    stats = retriever.get_statistics()

    if stats['total_chunks'] == 0:
        logger.error("Knowledge base is empty!")
        return

    # Test queries for each feature area
    test_queries = [
        ("Core Mechanics", "How do skill checks work?"),
        ("Character Creation", "What are the character creation steps?"),
        ("Combat", "What actions can I take in combat?"),
        ("Surgebinding", "How does Surgebinding work?"),
        ("GM Tools", "What is an Event Track?"),
        ("Content", "What content is available in the Stormlight setting?")
    ]

    logger.info("Running validation queries...")
    passed = 0
    failed = 0

    for feature, query in test_queries:
        results = await retriever.retrieve(query, top_k=3)
        if results and results[0]['score'] > 0.7:
            logger.info(f"✓ {feature}: {query[:30]}... - PASSED")
            passed += 1
        else:
            logger.warning(f"✗ {feature}: {query[:30]}... - FAILED")
            failed += 1

    logger.info(f"\nValidation Results: {passed} passed, {failed} failed")

    if failed == 0:
        logger.info("✅ Knowledge base validation successful!")
    else:
        logger.warning(f"⚠️  Knowledge base may have issues. {failed} test queries failed.")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Ingest Cosmere RPG reference document into knowledge base"
    )

    parser.add_argument(
        "--file",
        type=Path,
        help="Path to the Cosmere RPG reference document (PDF or text)"
    )

    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate existing knowledge base"
    )

    parser.add_argument(
        "--vector-store",
        type=str,
        default="chroma",
        choices=["chroma", "pinecone", "weaviate"],
        help="Vector store type (default: chroma)"
    )

    parser.add_argument(
        "--chunk-size",
        type=int,
        default=1000,
        help="Chunk size for text splitting (default: 1000)"
    )

    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=200,
        help="Overlap between chunks (default: 200)"
    )

    parser.add_argument(
        "--clear",
        action="store_true",
        help="Clear existing knowledge base before ingesting"
    )

    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging"
    )

    args = parser.parse_args()

    # Set logging level
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    # Run appropriate action
    if args.validate:
        asyncio.run(validate_ingestion(args.vector_store))
    elif args.file:
        asyncio.run(ingest_document(
            file_path=args.file,
            vector_store_type=args.vector_store,
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
            clear_existing=args.clear
        ))
    else:
        parser.error("Either --file or --validate must be specified")


if __name__ == "__main__":
    main()