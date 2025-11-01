"""
Input validation utilities for the Chronicler Agent
"""
from typing import Optional, List, Dict, Any
from dataclasses import dataclass
import re
from enum import Enum


class ValidationError(Exception):
    """Custom exception for validation errors"""
    pass


class QueryType(Enum):
    """Types of queries"""
    RULES_QUESTION = "rules_question"
    CHARACTER_CREATION = "character_creation"
    COMBAT_ACTION = "combat_action"
    SURGEBINDING = "surgebinding"
    GM_ASSISTANCE = "gm_assistance"
    GENERAL = "general"


@dataclass
class ValidationResult:
    """Result of query validation"""
    is_valid: bool
    query_type: QueryType
    error_message: Optional[str] = None
    warnings: List[str] = None
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []
        if self.metadata is None:
            self.metadata = {}


class QueryValidator:
    """
    Validates and classifies user queries

    Ensures queries are appropriate and helps with intent detection
    """

    def __init__(self):
        self.max_query_length = 2000
        self.min_query_length = 2
        self.forbidden_patterns = self._compile_forbidden_patterns()
        self.query_patterns = self._compile_query_patterns()

    def _compile_forbidden_patterns(self) -> List[re.Pattern]:
        """Compile patterns for forbidden content"""
        return [
            # Prevent potential prompt injection
            re.compile(r"ignore\s+previous\s+instructions", re.IGNORECASE),
            re.compile(r"disregard\s+all\s+prior", re.IGNORECASE),
            re.compile(r"system\s+prompt", re.IGNORECASE),
            # Prevent non-RPG related queries
            re.compile(r"write\s+(?:a\s+)?(?:story|poem|essay|code)", re.IGNORECASE),
            re.compile(r"(?:translate|convert)\s+to\s+\w+", re.IGNORECASE),
        ]

    def _compile_query_patterns(self) -> Dict[QueryType, List[re.Pattern]]:
        """Compile patterns for query classification"""
        return {
            QueryType.CHARACTER_CREATION: [
                re.compile(r"\b(?:create|build|make)\s+(?:a\s+)?(?:character|PC|hero)", re.IGNORECASE),
                re.compile(r"\bcharacter\s+creation\b", re.IGNORECASE),
                re.compile(r"\b(?:choose|select|pick)\s+(?:an?\s+)?(?:ancestry|path|heritage)", re.IGNORECASE),
                re.compile(r"\bstep\s+\d+\s+(?:of\s+)?character", re.IGNORECASE),
            ],
            QueryType.COMBAT_ACTION: [
                re.compile(r"\b(?:in\s+)?combat\b", re.IGNORECASE),
                re.compile(r"\b(?:attack|strike|hit|damage)", re.IGNORECASE),
                re.compile(r"\b(?:action|reaction|initiative)\b", re.IGNORECASE),
                re.compile(r"\b(?:my|player)\s+turn\b", re.IGNORECASE),
            ],
            QueryType.SURGEBINDING: [
                re.compile(r"\b(?:surge|surgebinding|surgebinder)\b", re.IGNORECASE),
                re.compile(r"\b(?:radiant|knight\s+radiant)\b", re.IGNORECASE),
                re.compile(r"\b(?:stormlight|investiture)\b", re.IGNORECASE),
                re.compile(r"\b(?:windrunner|skybreaker|dustbringer|edgedancer)", re.IGNORECASE),
            ],
            QueryType.GM_ASSISTANCE: [
                re.compile(r"\b(?:GM|game\s+master|as\s+(?:a\s+)?GM)\b", re.IGNORECASE),
                re.compile(r"\b(?:endeavor|event\s+track|plot\s+die)\b", re.IGNORECASE),
                re.compile(r"\b(?:complication|opportunity)\b", re.IGNORECASE),
                re.compile(r"\b(?:set|determine)\s+(?:a\s+)?DC\b", re.IGNORECASE),
            ],
            QueryType.RULES_QUESTION: [
                re.compile(r"\bhow\s+(?:do|does|to)\b", re.IGNORECASE),
                re.compile(r"\bwhat\s+(?:is|are|does)\b", re.IGNORECASE),
                re.compile(r"\b(?:can\s+I|can\s+you|may\s+I)\b", re.IGNORECASE),
                re.compile(r"\b(?:rule|mechanic|system)\s+(?:for|about)\b", re.IGNORECASE),
            ],
        }

    async def validate(self, query: str) -> ValidationResult:
        """
        Validate a user query

        Args:
            query: User's input query

        Returns:
            ValidationResult with validation status and metadata
        """
        # Basic length validation
        if len(query) < self.min_query_length:
            return ValidationResult(
                is_valid=False,
                query_type=QueryType.GENERAL,
                error_message=f"Query too short. Minimum length is {self.min_query_length} characters."
            )

        if len(query) > self.max_query_length:
            return ValidationResult(
                is_valid=False,
                query_type=QueryType.GENERAL,
                error_message=f"Query too long. Maximum length is {self.max_query_length} characters."
            )

        # Check for forbidden patterns
        for pattern in self.forbidden_patterns:
            if pattern.search(query):
                return ValidationResult(
                    is_valid=False,
                    query_type=QueryType.GENERAL,
                    error_message="Query contains inappropriate content for this RPG assistant."
                )

        # Classify query type
        query_type = self._classify_query(query)

        # Check for potential issues
        warnings = self._check_warnings(query, query_type)

        # Extract metadata
        metadata = self._extract_metadata(query, query_type)

        return ValidationResult(
            is_valid=True,
            query_type=query_type,
            warnings=warnings,
            metadata=metadata
        )

    def _classify_query(self, query: str) -> QueryType:
        """Classify the type of query"""
        scores = {}

        for q_type, patterns in self.query_patterns.items():
            score = sum(1 for pattern in patterns if pattern.search(query))
            if score > 0:
                scores[q_type] = score

        if scores:
            # Return the type with the highest score
            return max(scores, key=scores.get)

        return QueryType.GENERAL

    def _check_warnings(self, query: str, query_type: QueryType) -> List[str]:
        """Check for potential issues that should warn but not block"""
        warnings = []

        # Check for Mistborn content (not yet available)
        mistborn_terms = ["allomancy", "feruchemy", "hemalurgy", "mistborn", "metal", "coinshot", "lurcher"]
        if any(term in query.lower() for term in mistborn_terms):
            warnings.append("Mistborn content is not yet available (Coming 2026)")

        # Check for overly complex queries
        if len(query.split()) > 50:
            warnings.append("Query is quite long. Consider breaking it into smaller questions for better results.")

        # Check for multiple questions
        if query.count("?") > 2:
            warnings.append("Multiple questions detected. Consider asking them separately for clearer answers.")

        return warnings

    def _extract_metadata(self, query: str, query_type: QueryType) -> Dict[str, Any]:
        """Extract useful metadata from the query"""
        metadata = {
            "query_type": query_type.value,
            "word_count": len(query.split()),
            "has_numbers": bool(re.search(r'\d', query))
        }

        # Extract character level if mentioned
        level_match = re.search(r"\blevel\s+(\d+)\b", query, re.IGNORECASE)
        if level_match:
            metadata["character_level"] = int(level_match.group(1))

        # Extract dice notation if present
        dice_matches = re.findall(r"\b(d\d+|\d+d\d+)\b", query)
        if dice_matches:
            metadata["dice_notation"] = dice_matches

        # Extract Radiant orders mentioned
        orders = ["windrunner", "skybreaker", "dustbringer", "edgedancer", "truthwatcher",
                  "lightweaver", "elsecaller", "willshaper", "stoneward", "bondsmith"]
        mentioned_orders = [order for order in orders if order in query.lower()]
        if mentioned_orders:
            metadata["radiant_orders"] = mentioned_orders

        # Check if it's a follow-up question
        follow_up_indicators = ["also", "additionally", "furthermore", "what about", "how about"]
        metadata["is_follow_up"] = any(indicator in query.lower() for indicator in follow_up_indicators)

        return metadata


class ResponseValidator:
    """
    Validates agent responses before sending to users

    Ensures responses are grounded and appropriate
    """

    def __init__(self):
        self.max_response_length = 3000
        self.hallucination_patterns = self._compile_hallucination_patterns()

    def _compile_hallucination_patterns(self) -> List[re.Pattern]:
        """Patterns that might indicate hallucination"""
        return [
            # References to things definitely not in Cosmere RPG
            re.compile(r"\b(?:D&D|Dungeons\s+&\s+Dragons|5e|5th\s+edition)\b", re.IGNORECASE),
            re.compile(r"\b(?:Pathfinder|GURPS|Savage\s+Worlds)\b", re.IGNORECASE),
            # Overly specific numbers without context
            re.compile(r"exactly\s+\d{3,}"),  # "exactly 1234"
            # Made-up page numbers
            re.compile(r"page\s+[4-9]\d{2,}"),  # Pages > 400 (book is 392 pages)
        ]

    def validate_response(
        self,
        response: str,
        sources: List[Dict[str, Any]]
    ) -> ValidationResult:
        """
        Validate an agent response

        Args:
            response: Generated response text
            sources: Source documents used

        Returns:
            ValidationResult
        """
        # Check length
        if len(response) > self.max_response_length:
            return ValidationResult(
                is_valid=False,
                query_type=QueryType.GENERAL,
                error_message="Response too long"
            )

        # Check for potential hallucinations
        for pattern in self.hallucination_patterns:
            if pattern.search(response):
                return ValidationResult(
                    is_valid=False,
                    query_type=QueryType.GENERAL,
                    error_message="Response may contain inaccurate information",
                    warnings=["Potential hallucination detected"]
                )

        # Check if response claims no information when sources exist
        no_info_phrases = [
            "don't have information",
            "cannot find",
            "not in my reference",
            "no information available"
        ]

        if sources and any(phrase in response.lower() for phrase in no_info_phrases):
            return ValidationResult(
                is_valid=True,
                query_type=QueryType.GENERAL,
                warnings=["Response claims no information despite having sources"]
            )

        # Check source quality
        if sources:
            avg_score = sum(s.get("relevance_score", 0) for s in sources) / len(sources)
            if avg_score < 0.5:
                return ValidationResult(
                    is_valid=True,
                    query_type=QueryType.GENERAL,
                    warnings=["Low confidence in source relevance"]
                )

        return ValidationResult(
            is_valid=True,
            query_type=QueryType.GENERAL
        )