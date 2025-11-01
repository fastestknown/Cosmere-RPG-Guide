"""
FastAPI application for the Cosmere RPG Chronicler Agent
"""
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
import os
from pathlib import Path
import asyncio
from datetime import datetime
import uuid

from ..agent.core import ChroniclerAgent, AgentResponse
from ..knowledge_base.retriever import KnowledgeRetriever
from ..utils.logger import setup_logger

# Set up logging
logger = setup_logger("api")

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="Cosmere RPG Chronicler Agent",
    description="AI-powered assistant for the Cosmere RPG tabletop game",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configure CORS
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global agent instance (initialized on startup)
agent: Optional[ChroniclerAgent] = None
retriever: Optional[KnowledgeRetriever] = None

# Session storage (in production, use Redis or similar)
sessions: Dict[str, Dict] = {}


# Request/Response models
class QueryRequest(BaseModel):
    """Request model for queries"""
    question: str = Field(..., description="The user's question about the Cosmere RPG")
    session_id: Optional[str] = Field(None, description="Session ID for conversation continuity")
    format_type: Optional[str] = Field("markdown", description="Response format type")

    class Config:
        schema_extra = {
            "example": {
                "question": "How does the Plot Die work?",
                "session_id": "user123",
                "format_type": "markdown"
            }
        }


class QueryResponse(BaseModel):
    """Response model for queries"""
    answer: str = Field(..., description="The agent's response")
    sources: List[Dict[str, Any]] = Field(..., description="Source documents used")
    confidence: float = Field(..., description="Confidence score (0-1)")
    feature_used: str = Field(..., description="Which feature module was used")
    session_id: str = Field(..., description="Session ID for follow-up questions")
    warnings: Optional[List[str]] = Field(None, description="Any warnings or notes")

    class Config:
        schema_extra = {
            "example": {
                "answer": "The Plot Die is a special d6 rolled by the GM...",
                "sources": [{"section": "Core Mechanics", "page": 45, "relevance_score": 0.95}],
                "confidence": 0.92,
                "feature_used": "core_mechanics",
                "session_id": "session_abc123",
                "warnings": None
            }
        }


class CharacterCreationRequest(BaseModel):
    """Request for character creation guidance"""
    current_step: Optional[int] = Field(1, description="Current step in character creation (1-10)")
    choices_made: Optional[Dict[str, Any]] = Field({}, description="Choices made so far")
    session_id: Optional[str] = Field(None, description="Session ID")

    class Config:
        schema_extra = {
            "example": {
                "current_step": 1,
                "choices_made": {},
                "session_id": "user123"
            }
        }


class HealthCheckResponse(BaseModel):
    """Health check response"""
    status: str
    timestamp: str
    knowledge_base_status: str
    total_chunks: int


# API Endpoints
@app.on_event("startup")
async def startup_event():
    """Initialize the agent on startup"""
    global agent, retriever

    logger.info("Initializing Cosmere RPG Chronicler Agent...")

    try:
        # Initialize retriever
        retriever = KnowledgeRetriever(
            vector_store_type=os.getenv("VECTOR_DB_TYPE", "chroma"),
            embedding_model=os.getenv("EMBEDDING_MODEL", "text-embedding-ada-002"),
            chunk_size=int(os.getenv("CHUNK_SIZE", "1000")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "200"))
        )

        # Initialize agent
        agent = ChroniclerAgent(
            knowledge_retriever=retriever,
            llm_provider=os.getenv("LLM_PROVIDER", "openai"),
            model_name=os.getenv("LLM_MODEL", "gpt-4-turbo-preview"),
            temperature=float(os.getenv("LLM_TEMPERATURE", "0.1"))
        )

        # Verify knowledge base
        stats = retriever.get_statistics()
        if stats["total_chunks"] == 0:
            logger.warning("Knowledge base is empty! Please run ingestion script.")

        logger.info(f"Agent initialized successfully. Knowledge base has {stats['total_chunks']} chunks.")

    except Exception as e:
        logger.error(f"Failed to initialize agent: {str(e)}")
        raise


@app.get("/", response_model=HealthCheckResponse)
async def root():
    """Health check endpoint"""
    stats = retriever.get_statistics() if retriever else {"total_chunks": 0}

    return HealthCheckResponse(
        status="healthy" if agent else "initializing",
        timestamp=datetime.utcnow().isoformat(),
        knowledge_base_status="ready" if stats["total_chunks"] > 0 else "empty",
        total_chunks=stats["total_chunks"]
    )


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest):
    """
    Process a query about the Cosmere RPG

    This endpoint handles all types of questions about rules, character creation,
    combat, surgebinding, and GM tools.
    """
    if not agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    try:
        # Get or create session
        session_id = request.session_id or str(uuid.uuid4())

        if session_id not in sessions:
            sessions[session_id] = {
                "created_at": datetime.utcnow(),
                "messages": []
            }

        # Process query
        logger.info(f"Processing query: {request.question[:50]}... (session: {session_id})")

        response: AgentResponse = await agent.process_query(
            query=request.question,
            session_id=session_id
        )

        # Store in session
        sessions[session_id]["messages"].append({
            "question": request.question,
            "answer": response.content,
            "timestamp": datetime.utcnow().isoformat()
        })

        # Check for warnings
        warnings = []
        if response.metadata.get("validation_warnings"):
            warnings.extend(response.metadata["validation_warnings"])

        return QueryResponse(
            answer=response.content,
            sources=response.sources,
            confidence=response.confidence,
            feature_used=response.feature_used,
            session_id=session_id,
            warnings=warnings if warnings else None
        )

    except Exception as e:
        logger.error(f"Error processing query: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process query: {str(e)}")


@app.post("/character-creation", response_model=QueryResponse)
async def character_creation(request: CharacterCreationRequest):
    """
    Guided character creation endpoint

    Provides step-by-step guidance through the 10-step character creation process.
    """
    if not agent:
        raise HTTPException(status_code=503, detail="Agent not initialized")

    try:
        # Build query based on current step
        step_queries = {
            1: "Help me choose an ancestry for my character",
            2: "Guide me through assigning attributes",
            3: "Help me choose skills for my character",
            4: "Guide me through choosing a Heroic Path",
            5: "Help me select talents",
            6: "Guide me through equipment selection",
            7: "Help me calculate derived statistics",
            8: "Guide me through choosing connections",
            9: "Help me with character personality and goals",
            10: "Help me finalize my character"
        }

        query = step_queries.get(
            request.current_step,
            f"Help me with step {request.current_step} of character creation"
        )

        # Add context from choices made
        if request.choices_made:
            context = "\n".join([f"{k}: {v}" for k, v in request.choices_made.items()])
            query += f"\n\nChoices made so far:\n{context}"

        # Process as regular query
        session_id = request.session_id or str(uuid.uuid4())

        response: AgentResponse = await agent.process_query(
            query=query,
            session_id=session_id
        )

        return QueryResponse(
            answer=response.content,
            sources=response.sources,
            confidence=response.confidence,
            feature_used="character_creation",
            session_id=session_id,
            warnings=None
        )

    except Exception as e:
        logger.error(f"Error in character creation: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process character creation: {str(e)}")


@app.delete("/session/{session_id}")
async def clear_session(session_id: str):
    """Clear a conversation session"""
    if session_id in sessions:
        del sessions[session_id]

    if agent:
        agent.clear_conversation(session_id)

    return {"message": f"Session {session_id} cleared"}


@app.get("/session/{session_id}/history")
async def get_session_history(session_id: str):
    """Get conversation history for a session"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")

    return {
        "session_id": session_id,
        "history": sessions[session_id]["messages"],
        "created_at": sessions[session_id]["created_at"].isoformat()
    }


@app.post("/test-retrieval")
async def test_retrieval(query: str):
    """Test endpoint for retrieval system (development only)"""
    if not retriever:
        raise HTTPException(status_code=503, detail="Retriever not initialized")

    try:
        results = await retriever.retrieve(query, top_k=5)

        return {
            "query": query,
            "results": results,
            "count": len(results)
        }

    except Exception as e:
        logger.error(f"Retrieval test failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Retrieval failed: {str(e)}")


# Error handlers
@app.exception_handler(404)
async def not_found_handler(request, exc):
    return JSONResponse(
        status_code=404,
        content={"detail": "Resource not found"}
    )


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    logger.error(f"Internal server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=os.getenv("API_HOST", "0.0.0.0"),
        port=int(os.getenv("API_PORT", "8000")),
        reload=os.getenv("RELOAD", "false").lower() == "true"
    )