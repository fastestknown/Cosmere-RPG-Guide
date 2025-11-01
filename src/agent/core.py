"""
Core Chronicler Agent implementation
"""
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
import logging
from enum import Enum

from langchain.memory import ConversationBufferMemory
from langchain.schema import BaseMessage

from ..knowledge_base.retriever import KnowledgeRetriever
from ..utils.validators import QueryValidator
from .prompts import PromptManager
from .response_formatter import ResponseFormatter

logger = logging.getLogger(__name__)


class ConversationState(Enum):
    """Conversation state tracking"""
    IDLE = "idle"
    CHARACTER_CREATION = "character_creation"
    COMBAT = "combat"
    RULES_QUERY = "rules_query"
    GM_TOOLS = "gm_tools"


@dataclass
class AgentResponse:
    """Structured response from the agent"""
    content: str
    sources: List[Dict[str, Any]]
    confidence: float
    feature_used: str
    conversation_state: ConversationState
    metadata: Dict[str, Any]


class ChroniclerAgent:
    """
    Main agent class for the Cosmere RPG Chronicler

    This agent provides conversational assistance for the Cosmere RPG,
    including rules clarification, character creation guidance, and GM support.
    """

    def __init__(
        self,
        knowledge_retriever: KnowledgeRetriever,
        llm_provider: str = "openai",
        model_name: str = "gpt-4-turbo-preview",
        temperature: float = 0.1
    ):
        """
        Initialize the Chronicler Agent

        Args:
            knowledge_retriever: RAG retrieval system
            llm_provider: LLM provider (openai, anthropic)
            model_name: Specific model to use
            temperature: LLM temperature for response generation
        """
        self.retriever = knowledge_retriever
        self.llm_provider = llm_provider
        self.model_name = model_name
        self.temperature = temperature

        # Initialize components
        self.memory = ConversationBufferMemory(
            memory_key="chat_history",
            return_messages=True
        )
        self.prompt_manager = PromptManager()
        self.formatter = ResponseFormatter()
        self.validator = QueryValidator()

        # State tracking
        self.conversation_state = ConversationState.IDLE
        self.current_context = {}

        # Initialize LLM
        self._initialize_llm()

        logger.info(f"Chronicler Agent initialized with {llm_provider}/{model_name}")

    def _initialize_llm(self):
        """Initialize the LLM based on provider"""
        if self.llm_provider == "openai":
            from langchain_openai import ChatOpenAI
            self.llm = ChatOpenAI(
                model=self.model_name,
                temperature=self.temperature,
                max_tokens=2000
            )
        elif self.llm_provider == "anthropic":
            from langchain_anthropic import ChatAnthropic
            self.llm = ChatAnthropic(
                model=self.model_name,
                temperature=self.temperature,
                max_tokens=2000
            )
        else:
            raise ValueError(f"Unsupported LLM provider: {self.llm_provider}")

    async def process_query(self, query: str, session_id: str) -> AgentResponse:
        """
        Process a user query and generate a response

        Args:
            query: User's question or request
            session_id: Session identifier for conversation tracking

        Returns:
            AgentResponse with formatted answer and metadata
        """
        try:
            # Validate query
            validation_result = await self.validator.validate(query)
            if not validation_result.is_valid:
                return self._create_error_response(validation_result.error_message)

            # Detect intent and update state
            intent = await self._detect_intent(query)
            self._update_conversation_state(intent)

            # Retrieve relevant context
            context_docs = await self.retriever.retrieve(
                query=query,
                filter_by=intent.get("filter"),
                top_k=5
            )

            # Generate response
            response = await self._generate_response(
                query=query,
                context=context_docs,
                intent=intent
            )

            # Format response
            formatted_response = self.formatter.format(
                response=response,
                format_type=intent.get("format_type", "markdown")
            )

            # Update memory
            self.memory.save_context(
                {"input": query},
                {"output": formatted_response}
            )

            return AgentResponse(
                content=formatted_response,
                sources=self._extract_sources(context_docs),
                confidence=self._calculate_confidence(context_docs),
                feature_used=intent.get("feature", "general"),
                conversation_state=self.conversation_state,
                metadata={
                    "session_id": session_id,
                    "intent": intent,
                    "retrieval_count": len(context_docs)
                }
            )

        except Exception as e:
            logger.error(f"Error processing query: {str(e)}")
            return self._create_error_response(str(e))

    async def _detect_intent(self, query: str) -> Dict[str, Any]:
        """
        Detect user intent from query

        Returns dict with:
        - feature: Which feature module to use
        - filter: Document filter for retrieval
        - format_type: Response formatting preference
        """
        query_lower = query.lower()

        # Character creation detection
        if any(keyword in query_lower for keyword in ["character", "create", "build", "ancestry", "path"]):
            return {
                "feature": "character_creation",
                "filter": "character_creation",
                "format_type": "step_by_step"
            }

        # Combat detection
        if any(keyword in query_lower for keyword in ["combat", "attack", "strike", "action", "reaction", "initiative"]):
            return {
                "feature": "combat",
                "filter": "combat",
                "format_type": "table"
            }

        # Surgebinding/magic detection
        if any(keyword in query_lower for keyword in ["surge", "radiant", "stormlight", "investiture", "fabrial"]):
            return {
                "feature": "surgebinding",
                "filter": "magic",
                "format_type": "markdown"
            }

        # GM tools detection
        if any(keyword in query_lower for keyword in ["gm", "game master", "endeavor", "conversation", "event track", "plot die"]):
            return {
                "feature": "gm_tools",
                "filter": "gm",
                "format_type": "markdown"
            }

        # Default to general rules query
        return {
            "feature": "core_mechanics",
            "filter": None,
            "format_type": "markdown"
        }

    def _update_conversation_state(self, intent: Dict[str, Any]):
        """Update conversation state based on intent"""
        feature_to_state = {
            "character_creation": ConversationState.CHARACTER_CREATION,
            "combat": ConversationState.COMBAT,
            "gm_tools": ConversationState.GM_TOOLS,
            "core_mechanics": ConversationState.RULES_QUERY,
            "surgebinding": ConversationState.RULES_QUERY
        }

        self.conversation_state = feature_to_state.get(
            intent.get("feature"),
            ConversationState.IDLE
        )

    async def _generate_response(
        self,
        query: str,
        context: List[Dict],
        intent: Dict[str, Any]
    ) -> str:
        """Generate response using LLM with retrieved context"""
        # Build prompt
        prompt = self.prompt_manager.build_prompt(
            query=query,
            context=context,
            intent=intent,
            conversation_state=self.conversation_state
        )

        # Generate response
        response = await self.llm.ainvoke(prompt)

        return response.content

    def _extract_sources(self, context_docs: List[Dict]) -> List[Dict[str, Any]]:
        """Extract source citations from retrieved documents"""
        sources = []
        for doc in context_docs:
            sources.append({
                "section": doc.get("metadata", {}).get("section", "Unknown"),
                "page": doc.get("metadata", {}).get("page", "N/A"),
                "relevance_score": doc.get("score", 0.0)
            })
        return sources

    def _calculate_confidence(self, context_docs: List[Dict]) -> float:
        """Calculate confidence score based on retrieval quality"""
        if not context_docs:
            return 0.0

        # Average relevance score of top documents
        scores = [doc.get("score", 0.0) for doc in context_docs[:3]]
        return sum(scores) / len(scores) if scores else 0.0

    def _create_error_response(self, error_message: str) -> AgentResponse:
        """Create an error response"""
        return AgentResponse(
            content=f"I apologize, but I encountered an issue: {error_message}",
            sources=[],
            confidence=0.0,
            feature_used="error",
            conversation_state=self.conversation_state,
            metadata={"error": error_message}
        )

    def clear_conversation(self, session_id: str):
        """Clear conversation history for a session"""
        self.memory.clear()
        self.conversation_state = ConversationState.IDLE
        self.current_context = {}
        logger.info(f"Conversation cleared for session {session_id}")

    def get_conversation_history(self, session_id: str) -> List[BaseMessage]:
        """Get conversation history for a session"""
        return self.memory.chat_memory.messages