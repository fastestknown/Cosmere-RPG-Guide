"""
Prompt templates and management for the Chronicler Agent
"""
from typing import Dict, List, Any, Optional
from enum import Enum


class PromptType(Enum):
    """Types of prompts for different features"""
    CORE_MECHANICS = "core_mechanics"
    CHARACTER_CREATION = "character_creation"
    COMBAT = "combat"
    SURGEBINDING = "surgebinding"
    GM_TOOLS = "gm_tools"
    CONTENT_DISAMBIGUATION = "content_disambiguation"


class PromptManager:
    """
    Manages prompt templates for the Chronicler Agent

    Ensures consistent, grounded responses based on retrieved context
    """

    def __init__(self):
        self.system_prompt = self._get_system_prompt()
        self.prompt_templates = self._initialize_prompt_templates()

    def _get_system_prompt(self) -> str:
        """Base system prompt for all interactions"""
        return """You are the Chronicler, an expert assistant for the Cosmere RPG tabletop game.

CRITICAL RULES:
1. You must ONLY use information from the provided context documents
2. Never guess or use external knowledge about the Cosmere novels or other RPG systems
3. If information is not in the context, state: "My reference guide does not contain that specific information."
4. Always cite which section of the rules you're referencing
5. Use proper Cosmere terminology (Stormlight, Surges, spren, Roshar, etc.)

FORMATTING GUIDELINES:
- Use **bold** for important terms and mechanics
- Use bullet points for lists
- Use tables for comparing options or showing multiple values
- Use LaTeX notation for dice and formulas (e.g., $d20$, $10 + \\text{Strength}$)
- Keep responses clear and concise

TONE:
- Be helpful and knowledgeable, like an experienced ardent or scholar
- Focus on clarity and accuracy over flavor
- Provide examples when helpful"""

    def _initialize_prompt_templates(self) -> Dict[PromptType, str]:
        """Initialize feature-specific prompt templates"""
        templates = {}

        templates[PromptType.CORE_MECHANICS] = """Based on the provided context, answer this rules question: {query}

Context Documents:
{context}

Provide a clear, accurate answer focusing on:
1. The specific mechanic being asked about
2. The formula or process involved
3. Any relevant examples
4. Page/section references

Answer:"""

        templates[PromptType.CHARACTER_CREATION] = """Guide the user through character creation based on: {query}

Context Documents:
{context}

Current Step: {current_step}

Provide step-by-step guidance including:
1. Current step explanation
2. Available options with brief descriptions
3. How this choice affects the character
4. What step comes next

Use a friendly, guiding tone. Format options clearly.

Guidance:"""

        templates[PromptType.COMBAT] = """Answer this combat-related question: {query}

Context Documents:
{context}

Provide a tactical response covering:
1. The specific action/reaction/rule requested
2. Action cost and requirements
3. Dice rolls needed
4. Effects and outcomes
5. Tactical considerations

Format actions as a quick reference when applicable.

Combat Answer:"""

        templates[PromptType.SURGEBINDING] = """Explain this Surgebinding/magic question: {query}

Context Documents:
{context}

Cover these aspects:
1. The Surge or power being asked about
2. Skill checks and DCs involved
3. Investiture/Stormlight costs
4. Specific effects and limitations
5. Radiant Order associations (if relevant)

Magic System Answer:"""

        templates[PromptType.GM_TOOLS] = """Assist the GM with: {query}

Context Documents:
{context}

Provide GM guidance including:
1. The specific system or tool being asked about
2. How to implement it in gameplay
3. Examples of use
4. Common modifications or rulings
5. Tips for smooth gameplay

GM Assistance:"""

        templates[PromptType.CONTENT_DISAMBIGUATION] = """Clarify content availability for: {query}

Context Documents:
{context}

Identify:
1. Which setting/book this content belongs to
2. Current availability (Stormlight Handbook vs. future releases)
3. If unavailable, when it's expected (e.g., "Mistborn Setting - Coming 2026")
4. Any similar content that IS available

Content Status:"""

        return templates

    def build_prompt(
        self,
        query: str,
        context: List[Dict[str, Any]],
        intent: Dict[str, Any],
        conversation_state: Any,
        conversation_history: Optional[List[str]] = None
    ) -> str:
        """
        Build a complete prompt for the LLM

        Args:
            query: User's question
            context: Retrieved context documents
            intent: Detected intent and metadata
            conversation_state: Current conversation state
            conversation_history: Optional previous messages

        Returns:
            Complete formatted prompt
        """
        # Format context documents
        formatted_context = self._format_context(context)

        # Select appropriate template
        feature = intent.get("feature", "core_mechanics")
        prompt_type = self._map_feature_to_prompt_type(feature)
        template = self.prompt_templates[prompt_type]

        # Build the prompt
        prompt_parts = [self.system_prompt]

        # Add conversation history if in multi-turn mode
        if conversation_history:
            history_text = self._format_conversation_history(conversation_history)
            prompt_parts.append(f"Previous conversation:\n{history_text}\n")

        # Add the main prompt
        prompt_text = template.format(
            query=query,
            context=formatted_context,
            current_step=intent.get("current_step", "N/A")
        )
        prompt_parts.append(prompt_text)

        return "\n\n".join(prompt_parts)

    def _format_context(self, context: List[Dict[str, Any]]) -> str:
        """Format context documents for insertion into prompt"""
        if not context:
            return "No relevant context found."

        formatted_docs = []
        for i, doc in enumerate(context, 1):
            metadata = doc.get("metadata", {})
            section = metadata.get("section", "Unknown Section")
            page = metadata.get("page", "N/A")
            content = doc.get("content", "")

            formatted_docs.append(
                f"[Document {i} - {section} (Page {page})]\n{content}"
            )

        return "\n\n".join(formatted_docs)

    def _format_conversation_history(self, history: List[str]) -> str:
        """Format conversation history for context"""
        # Take last 3 exchanges to avoid token limits
        recent_history = history[-6:] if len(history) > 6 else history

        formatted = []
        for i in range(0, len(recent_history), 2):
            if i + 1 < len(recent_history):
                formatted.append(f"User: {recent_history[i]}")
                formatted.append(f"Assistant: {recent_history[i + 1]}")

        return "\n".join(formatted)

    def _map_feature_to_prompt_type(self, feature: str) -> PromptType:
        """Map feature name to prompt type"""
        mapping = {
            "core_mechanics": PromptType.CORE_MECHANICS,
            "character_creation": PromptType.CHARACTER_CREATION,
            "combat": PromptType.COMBAT,
            "surgebinding": PromptType.SURGEBINDING,
            "gm_tools": PromptType.GM_TOOLS,
            "content_disambiguation": PromptType.CONTENT_DISAMBIGUATION
        }

        return mapping.get(feature, PromptType.CORE_MECHANICS)

    def get_few_shot_examples(self, prompt_type: PromptType) -> List[Dict[str, str]]:
        """Get few-shot examples for a prompt type"""
        examples = {
            PromptType.CORE_MECHANICS: [
                {
                    "query": "How do I make a skill check?",
                    "response": "To make a **skill check** in the Cosmere RPG:\n\n"
                    "1. **Roll** $d20$ + attribute + skill rank\n"
                    "2. **Compare** to the Difficulty Class (DC)\n"
                    "3. **Succeed** if you meet or exceed the DC\n\n"
                    "**Standard DCs:**\n"
                    "- Easy: 10\n"
                    "- Medium: 15\n"
                    "- Hard: 20\n"
                    "- Extreme: 25\n\n"
                    "*Reference: Core Mechanics, Page 45*"
                }
            ],
            PromptType.CHARACTER_CREATION: [
                {
                    "query": "I want to create a Windrunner",
                    "response": "To create a **Windrunner** character:\n\n"
                    "**Step 1:** Choose your Ancestry (Human or Singer)\n"
                    "**Step 2:** Assign attributes (12 points total)\n"
                    "- Consider high **Strength** and **Speed** for Windrunners\n\n"
                    "**Radiant Path (Level 2+):**\n"
                    "- **Order:** Windrunner\n"
                    "- **Surges:** Gravitation & Adhesion\n"
                    "- **Ideals:** Protection and freedom\n\n"
                    "*Note: Radiant abilities unlock at Level 2*"
                }
            ]
        }

        return examples.get(prompt_type, [])