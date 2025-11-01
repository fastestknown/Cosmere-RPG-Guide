"""
Updated retriever methods for the Cosmere knowledge base
Add these methods to the existing KnowledgeRetriever class
"""

async def ingest_chunk(
    self,
    content: str,
    metadata: Dict[str, Any]
) -> str:
    """
    Ingest a single chunk with metadata

    Args:
        content: Text content of the chunk
        metadata: Associated metadata

    Returns:
        Chunk ID
    """
    try:
        # Generate unique chunk ID
        import hashlib
        chunk_id = hashlib.md5(content.encode()).hexdigest()[:12]
        metadata["chunk_id"] = chunk_id

        # Add to vector store
        self.vector_store.add_texts(
            texts=[content],
            metadatas=[metadata],
            ids=[chunk_id]
        )

        return chunk_id

    except Exception as e:
        logger.error(f"Error ingesting chunk: {str(e)}")
        raise


async def semantic_search(
    self,
    query: str,
    filters: Optional[Dict[str, Any]] = None,
    top_k: int = 5
) -> List[Dict[str, Any]]:
    """
    Perform semantic search with optional filtering

    Args:
        query: Search query
        filters: Metadata filters to apply
        top_k: Number of results

    Returns:
        List of matching chunks with scores
    """
    try:
        # Build filter query for ChromaDB
        where_clause = None
        if filters:
            where_clause = {"$and": []}
            for key, value in filters.items():
                if isinstance(value, list):
                    where_clause["$and"].append({key: {"$in": value}})
                else:
                    where_clause["$and"].append({key: {"$eq": value}})

        # Perform search
        results = self.vector_store.similarity_search_with_relevance_scores(
            query=query,
            k=top_k,
            filter=where_clause
        )

        # Format results
        formatted = []
        for doc, score in results:
            formatted.append({
                "content": doc.page_content,
                "metadata": doc.metadata,
                "score": score,
                "chunk_id": doc.metadata.get("chunk_id", "unknown")
            })

        return formatted

    except Exception as e:
        logger.error(f"Semantic search error: {str(e)}")
        return []


async def get_by_feature(
    self,
    feature: str,
    query: Optional[str] = None,
    top_k: int = 10
) -> List[Dict[str, Any]]:
    """
    Retrieve chunks by feature type

    Args:
        feature: Feature category (e.g., "combat", "character_creation")
        query: Optional query for ranking within feature
        top_k: Number of results

    Returns:
        Chunks related to the feature
    """
    filters = {"features": [feature]}

    if query:
        return await self.semantic_search(query, filters, top_k)
    else:
        # Return all chunks for this feature
        # This is a simplified version - in production, implement proper filtering
        return await self.semantic_search(f"{feature} rules", filters, top_k)


async def get_reference_section(
    self,
    section: str,
    subsection: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Get all chunks from a specific reference section

    Args:
        section: Main section name
        subsection: Optional subsection

    Returns:
        All chunks from that section
    """
    filters = {"section": section}
    if subsection:
        filters["subsection"] = subsection

    # Use a generic query to get all relevant chunks
    query = f"{section} {subsection if subsection else ''}"
    return await self.semantic_search(query, filters, top_k=20)