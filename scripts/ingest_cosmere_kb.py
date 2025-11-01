#!/usr/bin/env python
"""
Specialized ingestion script for the Cosmere RPG knowledge base

This script processes the comprehensive reference document and JSON knowledge base
"""
import asyncio
import json
import sys
from pathlib import Path
from typing import Dict, List, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.knowledge_base.retriever import KnowledgeRetriever
from src.utils.logger import setup_logger

logger = setup_logger("cosmere_ingestion")


class CosmereKnowledgeIngester:
    """
    Specialized ingester for Cosmere RPG knowledge base

    Handles both markdown reference and JSON structured data
    """

    def __init__(self, retriever: KnowledgeRetriever):
        self.retriever = retriever
        self.section_metadata = self._initialize_section_metadata()

    def _initialize_section_metadata(self) -> Dict[str, Dict]:
        """Define metadata for each major section"""
        return {
            "core_mechanics": {
                "category": "rules",
                "importance": "critical",
                "features": ["core_mechanics"]
            },
            "character_creation": {
                "category": "character",
                "importance": "critical",
                "features": ["character_creation"]
            },
            "attributes": {
                "category": "character",
                "importance": "high",
                "features": ["character_creation", "core_mechanics"]
            },
            "combat": {
                "category": "combat",
                "importance": "critical",
                "features": ["combat"]
            },
            "surgebinding": {
                "category": "magic",
                "importance": "high",
                "features": ["surgebinding", "radiant"]
            },
            "equipment": {
                "category": "items",
                "importance": "medium",
                "features": ["equipment", "combat"]
            },
            "gm_guidance": {
                "category": "gm",
                "importance": "high",
                "features": ["gm_tools"]
            }
        }

    async def ingest_markdown_reference(self, file_path: Path) -> int:
        """
        Ingest the markdown reference document with intelligent chunking
        """
        logger.info(f"Ingesting markdown reference: {file_path}")

        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Split by major sections
        sections = content.split('\n## ')
        chunks_created = 0

        for section in sections:
            if not section.strip():
                continue

            # Extract section title
            lines = section.split('\n', 1)
            if len(lines) < 2:
                continue

            section_title = lines[0].replace('#', '').strip()
            section_content = lines[1] if len(lines) > 1 else ""

            # Get metadata for this section
            section_key = section_title.lower().replace(' ', '_')
            metadata = self.section_metadata.get(section_key, {
                "category": "general",
                "importance": "medium",
                "features": ["general"]
            })

            # Create smaller chunks for subsections
            subsections = section_content.split('\n### ')

            for subsection in subsections:
                if not subsection.strip():
                    continue

                # Determine if this needs to be split further
                if len(subsection) > 1500:
                    # Split into smaller chunks
                    sub_chunks = self._smart_split(subsection, 1000)
                    for i, chunk in enumerate(sub_chunks):
                        chunk_metadata = {
                            **metadata,
                            "section": section_title,
                            "subsection_index": i,
                            "source": "markdown_reference"
                        }

                        await self.retriever.ingest_chunk(
                            content=chunk,
                            metadata=chunk_metadata
                        )
                        chunks_created += 1
                else:
                    # Ingest as single chunk
                    chunk_metadata = {
                        **metadata,
                        "section": section_title,
                        "source": "markdown_reference"
                    }

                    await self.retriever.ingest_chunk(
                        content=subsection,
                        metadata=chunk_metadata
                    )
                    chunks_created += 1

        logger.info(f"Created {chunks_created} chunks from markdown reference")
        return chunks_created

    async def ingest_json_knowledge(self, file_path: Path) -> int:
        """
        Ingest the JSON knowledge base with structured metadata
        """
        logger.info(f"Ingesting JSON knowledge base: {file_path}")

        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        chunks_created = 0

        # Process each major category
        for category, content in data.items():
            if category == "metadata":
                continue

            chunks = self._process_json_category(category, content)

            for chunk in chunks:
                await self.retriever.ingest_chunk(
                    content=chunk["content"],
                    metadata=chunk["metadata"]
                )
                chunks_created += 1

        logger.info(f"Created {chunks_created} chunks from JSON knowledge")
        return chunks_created

    def _process_json_category(
        self,
        category: str,
        content: Any,
        parent_path: str = ""
    ) -> List[Dict]:
        """
        Recursively process JSON categories into chunks
        """
        chunks = []
        current_path = f"{parent_path}/{category}" if parent_path else category

        if isinstance(content, dict):
            # Create a summary chunk for the category
            summary = self._create_category_summary(category, content)
            if summary:
                chunks.append({
                    "content": summary,
                    "metadata": {
                        "category": category,
                        "type": "summary",
                        "path": current_path,
                        "source": "json_knowledge"
                    }
                })

            # Process subcategories
            for key, value in content.items():
                sub_chunks = self._process_json_category(key, value, current_path)
                chunks.extend(sub_chunks)

        elif isinstance(content, list):
            # Create a list chunk
            list_content = self._format_list_content(category, content)
            chunks.append({
                "content": list_content,
                "metadata": {
                    "category": category.split('/')[-1],
                    "type": "list",
                    "path": current_path,
                    "source": "json_knowledge"
                }
            })

        else:
            # Simple value
            chunks.append({
                "content": f"{category}: {content}",
                "metadata": {
                    "category": category.split('/')[-1],
                    "type": "value",
                    "path": current_path,
                    "source": "json_knowledge"
                }
            })

        return chunks

    def _create_category_summary(self, category: str, content: Dict) -> str:
        """
        Create a summary for a category based on its content
        """
        title = category.replace('_', ' ').title()
        summary_lines = [f"# {title}"]

        # Add key information
        for key, value in content.items():
            if isinstance(value, (str, int, float)):
                summary_lines.append(f"- {key}: {value}")
            elif isinstance(value, list) and len(value) <= 5:
                summary_lines.append(f"- {key}: {', '.join(str(v) for v in value)}")
            elif isinstance(value, dict) and len(value) <= 3:
                summary_lines.append(f"- {key}: {len(value)} items")

        if len(summary_lines) > 1:
            return '\n'.join(summary_lines)
        return ""

    def _format_list_content(self, category: str, items: List) -> str:
        """
        Format a list into readable content
        """
        title = category.replace('_', ' ').title()
        lines = [f"# {title}"]

        for item in items:
            if isinstance(item, dict):
                # Format dict items
                item_str = self._format_dict_item(item)
                lines.append(f"- {item_str}")
            else:
                lines.append(f"- {item}")

        return '\n'.join(lines)

    def _format_dict_item(self, item: Dict) -> str:
        """
        Format a dictionary item for display
        """
        if "name" in item:
            parts = [item["name"]]
            for key, value in item.items():
                if key != "name" and isinstance(value, (str, int, float)):
                    parts.append(f"{key}: {value}")
            return " | ".join(parts)
        else:
            return " | ".join(f"{k}: {v}" for k, v in item.items()
                            if isinstance(v, (str, int, float)))

    def _smart_split(self, text: str, max_length: int) -> List[str]:
        """
        Split text intelligently at natural break points
        """
        if len(text) <= max_length:
            return [text]

        chunks = []
        current_chunk = []
        current_length = 0

        # Try to split by paragraphs first
        paragraphs = text.split('\n\n')

        for para in paragraphs:
            para_length = len(para)

            if current_length + para_length <= max_length:
                current_chunk.append(para)
                current_length += para_length
            else:
                if current_chunk:
                    chunks.append('\n\n'.join(current_chunk))

                # If paragraph itself is too long, split by sentences
                if para_length > max_length:
                    sentences = para.split('. ')
                    temp_chunk = []
                    temp_length = 0

                    for sentence in sentences:
                        sent_length = len(sentence)
                        if temp_length + sent_length <= max_length:
                            temp_chunk.append(sentence)
                            temp_length += sent_length
                        else:
                            if temp_chunk:
                                chunks.append('. '.join(temp_chunk) + '.')
                            temp_chunk = [sentence]
                            temp_length = sent_length

                    if temp_chunk:
                        current_chunk = temp_chunk
                        current_length = temp_length
                else:
                    current_chunk = [para]
                    current_length = para_length

        # Add remaining chunk
        if current_chunk:
            chunks.append('\n\n'.join(current_chunk) if len(current_chunk) > 1
                         else current_chunk[0])

        return chunks


async def main():
    """Main ingestion process"""
    logger.info("Starting Cosmere RPG knowledge base ingestion")

    # Initialize retriever
    retriever = KnowledgeRetriever(
        vector_store_type="chroma",
        embedding_model="text-embedding-ada-002",
        chunk_size=1000,
        chunk_overlap=200
    )

    # Initialize ingester
    ingester = CosmereKnowledgeIngester(retriever)

    # Define file paths
    base_path = Path(__file__).parent.parent / "data" / "raw"
    markdown_file = base_path / "COSMERE_RPG_COMPLETE_REFERENCE.md"
    json_file = base_path / "cosmere_rpg_knowledge_base.json"

    total_chunks = 0

    # Ingest markdown reference
    if markdown_file.exists():
        chunks = await ingester.ingest_markdown_reference(markdown_file)
        total_chunks += chunks
        logger.info(f"✓ Markdown reference ingested: {chunks} chunks")
    else:
        logger.warning(f"Markdown reference not found: {markdown_file}")

    # Ingest JSON knowledge base
    if json_file.exists():
        chunks = await ingester.ingest_json_knowledge(json_file)
        total_chunks += chunks
        logger.info(f"✓ JSON knowledge base ingested: {chunks} chunks")
    else:
        logger.warning(f"JSON knowledge base not found: {json_file}")

    # Verify ingestion
    logger.info(f"\n{'='*50}")
    logger.info(f"Ingestion complete! Total chunks: {total_chunks}")

    # Test retrieval
    logger.info("\nTesting retrieval with sample queries...")

    test_queries = [
        "How does the Plot Die work?",
        "What are the steps for character creation?",
        "Explain Windrunner abilities",
        "What actions can I take in combat?",
        "How do Event Tracks work?"
    ]

    for query in test_queries:
        results = await retriever.retrieve(query, top_k=3)
        if results:
            logger.info(f"✓ '{query[:40]}...' - {len(results)} results found")
        else:
            logger.warning(f"✗ '{query[:40]}...' - No results")

    logger.info("\n✅ Knowledge base ready for use!")


if __name__ == "__main__":
    asyncio.run(main())