"""
Knowledge Base Retrieval System using RAG
"""
from typing import List, Dict, Optional, Any
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from langchain.embeddings.base import Embeddings
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings

logger = logging.getLogger(__name__)


@dataclass
class RetrievalResult:
    """Structure for retrieval results"""
    content: str
    metadata: Dict[str, Any]
    score: float
    chunk_id: str


class KnowledgeRetriever:
    """
    RAG-based retrieval system for the Cosmere RPG knowledge base

    Handles document ingestion, embedding generation, and semantic retrieval
    """

    def __init__(
        self,
        vector_store_type: str = "chroma",
        embedding_model: str = "text-embedding-ada-002",
        chunk_size: int = 1000,
        chunk_overlap: int = 200
    ):
        """
        Initialize the Knowledge Retriever

        Args:
            vector_store_type: Type of vector database (chroma, pinecone, weaviate)
            embedding_model: Model for generating embeddings
            chunk_size: Size of text chunks
            chunk_overlap: Overlap between chunks
        """
        self.vector_store_type = vector_store_type
        self.embedding_model = embedding_model
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        # Initialize components
        self.embeddings = self._initialize_embeddings()
        self.vector_store = self._initialize_vector_store()
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", ". ", " ", ""],
            length_function=len
        )

        logger.info(f"Knowledge Retriever initialized with {vector_store_type}")

    def _initialize_embeddings(self) -> Embeddings:
        """Initialize embedding model"""
        if "ada" in self.embedding_model or "openai" in self.embedding_model:
            return OpenAIEmbeddings(model=self.embedding_model)
        else:
            # Add support for other embedding models here
            raise ValueError(f"Unsupported embedding model: {self.embedding_model}")

    def _initialize_vector_store(self):
        """Initialize vector database"""
        if self.vector_store_type == "chroma":
            import chromadb
            from langchain_community.vectorstores import Chroma

            # Set up Chroma client
            client = chromadb.PersistentClient(path="./chroma_db")

            return Chroma(
                client=client,
                collection_name="cosmere_rpg",
                embedding_function=self.embeddings
            )

        elif self.vector_store_type == "pinecone":
            # Pinecone implementation
            raise NotImplementedError("Pinecone support coming soon")

        elif self.vector_store_type == "weaviate":
            # Weaviate implementation
            raise NotImplementedError("Weaviate support coming soon")

        else:
            raise ValueError(f"Unsupported vector store: {self.vector_store_type}")

    async def ingest_document(
        self,
        file_path: Path,
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Ingest a document into the knowledge base

        Args:
            file_path: Path to the document
            metadata: Optional metadata to attach

        Returns:
            Number of chunks created
        """
        try:
            # Load document
            content = await self._load_document(file_path)

            # Extract structure and metadata
            doc_metadata = await self._extract_metadata(content, file_path)
            if metadata:
                doc_metadata.update(metadata)

            # Split into chunks
            chunks = self._smart_chunk_document(content, doc_metadata)

            # Generate embeddings and store
            chunk_ids = []
            for i, chunk in enumerate(chunks):
                chunk_metadata = {
                    **doc_metadata,
                    "chunk_index": i,
                    "chunk_id": f"{file_path.stem}_{i}"
                }

                # Add to vector store
                self.vector_store.add_texts(
                    texts=[chunk],
                    metadatas=[chunk_metadata]
                )
                chunk_ids.append(chunk_metadata["chunk_id"])

            logger.info(f"Ingested {len(chunks)} chunks from {file_path}")
            return len(chunks)

        except Exception as e:
            logger.error(f"Error ingesting document {file_path}: {str(e)}")
            raise

    async def _load_document(self, file_path: Path) -> str:
        """Load document content based on file type"""
        if file_path.suffix == ".pdf":
            import pypdf
            reader = pypdf.PdfReader(file_path)
            content = ""
            for page in reader.pages:
                content += page.extract_text() + "\n"
            return content

        elif file_path.suffix in [".txt", ".md"]:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()

        else:
            raise ValueError(f"Unsupported file type: {file_path.suffix}")

    async def _extract_metadata(self, content: str, file_path: Path) -> Dict[str, Any]:
        """Extract metadata from document content"""
        metadata = {
            "source": str(file_path),
            "filename": file_path.name
        }

        # Extract sections and structure
        lines = content.split("\n")
        current_section = "General"
        current_subsection = ""

        for line in lines[:100]:  # Check first 100 lines for structure
            if line.startswith("# "):
                current_section = line.strip("# ").strip()
            elif line.startswith("## "):
                current_subsection = line.strip("## ").strip()

        metadata["section"] = current_section
        metadata["subsection"] = current_subsection

        return metadata

    def _smart_chunk_document(
        self,
        content: str,
        metadata: Dict[str, Any]
    ) -> List[str]:
        """
        Smart chunking that preserves context boundaries

        Attempts to keep related content together (e.g., rules, tables)
        """
        # First, try to split by major sections
        sections = content.split("\n# ")

        chunks = []
        for section in sections:
            if len(section) <= self.chunk_size:
                chunks.append(section)
            else:
                # Further split large sections
                sub_chunks = self.text_splitter.split_text(section)
                chunks.extend(sub_chunks)

        # Post-process to ensure no broken tables or rules
        processed_chunks = []
        for chunk in chunks:
            # Check for incomplete tables (starts with | but doesn't end properly)
            if "|" in chunk:
                # Try to complete the table
                chunk = self._complete_table(chunk, content)

            # Check for incomplete rules (e.g., "Step 1:" without completion)
            if "Step " in chunk or "Level " in chunk:
                chunk = self._complete_rule_sequence(chunk, content)

            processed_chunks.append(chunk)

        return processed_chunks

    def _complete_table(self, chunk: str, full_content: str) -> str:
        """Attempt to complete a partial table in a chunk"""
        # This is a simplified implementation
        # In production, would use more sophisticated table detection
        return chunk

    def _complete_rule_sequence(self, chunk: str, full_content: str) -> str:
        """Attempt to complete a partial rule sequence"""
        # This is a simplified implementation
        # In production, would detect and complete numbered sequences
        return chunk

    async def retrieve(
        self,
        query: str,
        filter_by: Optional[str] = None,
        top_k: int = 5,
        threshold: float = 0.75
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant documents for a query

        Args:
            query: User query
            filter_by: Optional metadata filter
            top_k: Number of results to return
            threshold: Minimum relevance threshold

        Returns:
            List of relevant document chunks with metadata
        """
        try:
            # Build filter
            filter_dict = {}
            if filter_by:
                filter_dict["category"] = filter_by

            # Perform similarity search
            results = self.vector_store.similarity_search_with_relevance_scores(
                query=query,
                k=top_k * 2,  # Get more to filter by threshold
                filter=filter_dict if filter_dict else None
            )

            # Filter by threshold and format results
            formatted_results = []
            for doc, score in results:
                if score >= threshold:
                    formatted_results.append({
                        "content": doc.page_content,
                        "metadata": doc.metadata,
                        "score": score
                    })

                if len(formatted_results) >= top_k:
                    break

            # If no results meet threshold, return top results anyway
            if not formatted_results and results:
                for doc, score in results[:top_k]:
                    formatted_results.append({
                        "content": doc.page_content,
                        "metadata": doc.metadata,
                        "score": score
                    })

            logger.info(f"Retrieved {len(formatted_results)} results for query: {query[:50]}...")
            return formatted_results

        except Exception as e:
            logger.error(f"Error retrieving documents: {str(e)}")
            return []

    async def update_chunk(
        self,
        chunk_id: str,
        new_content: Optional[str] = None,
        new_metadata: Optional[Dict[str, Any]] = None
    ):
        """Update a specific chunk in the knowledge base"""
        # Implementation depends on vector store capabilities
        raise NotImplementedError("Chunk updates not yet implemented")

    async def delete_document(self, source: str):
        """Delete all chunks from a specific document"""
        # Implementation depends on vector store capabilities
        raise NotImplementedError("Document deletion not yet implemented")

    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about the knowledge base"""
        # This would query the vector store for stats
        return {
            "total_chunks": 0,  # Would query vector store
            "total_documents": 0,
            "embedding_model": self.embedding_model,
            "chunk_size": self.chunk_size
        }