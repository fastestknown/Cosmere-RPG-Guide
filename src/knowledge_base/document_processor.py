"""
Document processing utilities for the Cosmere RPG knowledge base
"""
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from pathlib import Path
import re
import logging

import pypdf
from pypdf import PdfReader
import pdfplumber

logger = logging.getLogger(__name__)


@dataclass
class DocumentChunk:
    """Represents a chunk of processed document"""
    content: str
    metadata: Dict[str, Any]
    chunk_id: str
    tokens: Optional[int] = None


@dataclass
class ProcessedDocument:
    """Represents a fully processed document"""
    chunks: List[DocumentChunk]
    metadata: Dict[str, Any]
    total_pages: int
    total_chunks: int


class DocumentProcessor:
    """
    Processes Cosmere RPG documents for ingestion into the knowledge base

    Handles PDF extraction, structure detection, and intelligent chunking
    """

    def __init__(self):
        self.section_patterns = self._compile_section_patterns()
        self.special_content_patterns = self._compile_special_patterns()

    def _compile_section_patterns(self) -> Dict[str, re.Pattern]:
        """Compile regex patterns for section detection"""
        return {
            "chapter": re.compile(r"^(Chapter|CHAPTER)\s+\d+:?\s+(.+)$", re.MULTILINE),
            "major_section": re.compile(r"^([A-Z][A-Z\s]+)$", re.MULTILINE),
            "subsection": re.compile(r"^(\w[\w\s]+):$", re.MULTILINE),
            "numbered_item": re.compile(r"^\d+\.\s+(.+)$", re.MULTILINE),
            "step": re.compile(r"^Step\s+\d+:?\s+(.+)$", re.MULTILINE),
            "level": re.compile(r"^Level\s+\d+:?\s+(.+)$", re.MULTILINE)
        }

    def _compile_special_patterns(self) -> Dict[str, re.Pattern]:
        """Compile patterns for special content types"""
        return {
            "table": re.compile(r"\|.*\|.*\|", re.MULTILINE),
            "dice_notation": re.compile(r"(?:d\d+|\d+d\d+)"),
            "dc_value": re.compile(r"DC\s*\d+"),
            "formula": re.compile(r"[\+\-]\s*\w+\s*[\+\-]"),
            "radiant_order": re.compile(r"(?:Windrunner|Skybreaker|Dustbringer|Edgedancer|Truthwatcher|Lightweaver|Elsecaller|Willshaper|Stoneward|Bondsmith)"),
            "surge": re.compile(r"(?:Gravitation|Adhesion|Division|Abrasion|Progression|Illumination|Transformation|Transportation|Cohesion|Tension)")
        }

    async def process_cosmere_rpg(self, file_path: Path) -> ProcessedDocument:
        """
        Process a Cosmere RPG document

        Args:
            file_path: Path to the document

        Returns:
            ProcessedDocument with chunks and metadata
        """
        logger.info(f"Processing document: {file_path}")

        # Extract text and structure
        if file_path.suffix.lower() == ".pdf":
            text, metadata, pages = await self._extract_from_pdf(file_path)
        else:
            text = file_path.read_text(encoding="utf-8")
            metadata = {"source": str(file_path)}
            pages = 1

        # Detect document structure
        structure = self._detect_structure(text)

        # Create intelligent chunks
        chunks = self._create_intelligent_chunks(text, structure, metadata)

        # Add chunk metadata
        processed_chunks = []
        for i, chunk in enumerate(chunks):
            chunk_metadata = {
                **metadata,
                **chunk['metadata'],
                "chunk_index": i,
                "total_chunks": len(chunks)
            }

            processed_chunks.append(DocumentChunk(
                content=chunk['content'],
                metadata=chunk_metadata,
                chunk_id=f"{file_path.stem}_{i}",
                tokens=self._estimate_tokens(chunk['content'])
            ))

        return ProcessedDocument(
            chunks=processed_chunks,
            metadata=metadata,
            total_pages=pages,
            total_chunks=len(processed_chunks)
        )

    async def _extract_from_pdf(self, file_path: Path) -> Tuple[str, Dict, int]:
        """Extract text and metadata from PDF"""
        try:
            # Try pdfplumber first for better table extraction
            with pdfplumber.open(file_path) as pdf:
                text = ""
                metadata = {
                    "source": str(file_path),
                    "pages": len(pdf.pages),
                    "metadata": pdf.metadata
                }

                for page_num, page in enumerate(pdf.pages, 1):
                    page_text = page.extract_text()
                    if page_text:
                        # Add page markers for reference
                        text += f"\n[PAGE {page_num}]\n{page_text}\n"

                    # Extract tables separately
                    tables = page.extract_tables()
                    for table in tables:
                        text += self._format_table(table) + "\n"

                return text, metadata, len(pdf.pages)

        except Exception as e:
            logger.warning(f"pdfplumber failed, falling back to pypdf: {e}")

            # Fallback to pypdf
            reader = PdfReader(file_path)
            text = ""
            for page_num, page in enumerate(reader.pages, 1):
                page_text = page.extract_text()
                text += f"\n[PAGE {page_num}]\n{page_text}\n"

            metadata = {
                "source": str(file_path),
                "pages": len(reader.pages)
            }

            return text, metadata, len(reader.pages)

    def _format_table(self, table: List[List]) -> str:
        """Format extracted table as markdown"""
        if not table or not table[0]:
            return ""

        # Create markdown table
        result = []

        # Header
        result.append("| " + " | ".join(str(cell) if cell else "" for cell in table[0]) + " |")
        result.append("|" + "|".join("---" for _ in table[0]) + "|")

        # Rows
        for row in table[1:]:
            result.append("| " + " | ".join(str(cell) if cell else "" for cell in row) + " |")

        return "\n".join(result)

    def _detect_structure(self, text: str) -> Dict[str, List[Dict]]:
        """Detect document structure (sections, subsections, special content)"""
        structure = {
            "chapters": [],
            "sections": [],
            "subsections": [],
            "tables": [],
            "special_content": []
        }

        lines = text.split("\n")
        current_section = "Introduction"
        current_subsection = ""

        for i, line in enumerate(lines):
            # Detect chapters
            if match := self.section_patterns["chapter"].match(line):
                structure["chapters"].append({
                    "title": match.group(2),
                    "line": i,
                    "text": line
                })
                current_section = match.group(2)

            # Detect major sections
            elif match := self.section_patterns["major_section"].match(line):
                if len(line) > 3 and line.isupper():
                    structure["sections"].append({
                        "title": line,
                        "line": i,
                        "parent": current_section
                    })

            # Detect subsections
            elif match := self.section_patterns["subsection"].match(line):
                structure["subsections"].append({
                    "title": match.group(1),
                    "line": i,
                    "parent": current_section
                })
                current_subsection = match.group(1)

            # Detect tables
            if self.special_content_patterns["table"].search(line):
                # Find table boundaries
                table_start = i
                table_end = i
                for j in range(i + 1, min(i + 50, len(lines))):
                    if not self.special_content_patterns["table"].search(lines[j]):
                        table_end = j
                        break

                if table_end > table_start:
                    structure["tables"].append({
                        "start": table_start,
                        "end": table_end,
                        "section": current_section
                    })

            # Detect special content (Radiant Orders, Surges, etc.)
            for content_type, pattern in self.special_content_patterns.items():
                if pattern.search(line):
                    structure["special_content"].append({
                        "type": content_type,
                        "line": i,
                        "text": line,
                        "section": current_section
                    })

        return structure

    def _create_intelligent_chunks(
        self,
        text: str,
        structure: Dict,
        base_metadata: Dict
    ) -> List[Dict[str, Any]]:
        """
        Create intelligent chunks that preserve context and meaning

        Returns chunks with content and metadata
        """
        chunks = []
        lines = text.split("\n")

        # Track current context
        current_section = "General"
        current_page = 1

        # Process in semantic blocks
        current_chunk = []
        current_chunk_metadata = {"section": current_section, "page": current_page}

        for i, line in enumerate(lines):
            # Update page tracking
            if "[PAGE " in line:
                page_match = re.search(r"\[PAGE (\d+)\]", line)
                if page_match:
                    current_page = int(page_match.group(1))
                    current_chunk_metadata["page"] = current_page
                continue

            # Update section tracking
            for chapter in structure["chapters"]:
                if chapter["line"] == i:
                    # Save current chunk if it has content
                    if current_chunk:
                        chunks.append({
                            "content": "\n".join(current_chunk),
                            "metadata": dict(current_chunk_metadata)
                        })
                        current_chunk = []

                    current_section = chapter["title"]
                    current_chunk_metadata["section"] = current_section

            # Check if we're at a table
            is_in_table = any(
                table["start"] <= i <= table["end"]
                for table in structure["tables"]
            )

            if is_in_table:
                # Keep tables together
                current_chunk.append(line)
            else:
                # Regular text chunking
                current_chunk.append(line)

                # Check if chunk is getting too large
                chunk_text = "\n".join(current_chunk)
                if len(chunk_text) > 800:  # Slightly less than max to leave room
                    # Look for a good break point
                    if self._is_good_break_point(line, lines, i):
                        chunks.append({
                            "content": chunk_text,
                            "metadata": dict(current_chunk_metadata)
                        })
                        current_chunk = []

        # Add final chunk
        if current_chunk:
            chunks.append({
                "content": "\n".join(current_chunk),
                "metadata": dict(current_chunk_metadata)
            })

        # Post-process chunks to ensure completeness
        processed_chunks = []
        for chunk in chunks:
            processed = self._post_process_chunk(chunk, text)
            if processed["content"].strip():  # Only keep non-empty chunks
                processed_chunks.append(processed)

        return processed_chunks

    def _is_good_break_point(self, current_line: str, lines: List[str], index: int) -> bool:
        """Determine if this is a good point to break a chunk"""
        # Good break points:
        # - Empty lines
        # - Before new sections
        # - After complete sentences
        # - Before numbered items

        if not current_line.strip():
            return True

        if index + 1 < len(lines):
            next_line = lines[index + 1]

            # Before section headers
            if any(pattern.match(next_line) for pattern in self.section_patterns.values()):
                return True

            # Before numbered items
            if re.match(r"^\d+\.", next_line):
                return True

        # After complete sentences
        if current_line.rstrip().endswith((".", "!", "?")):
            return True

        return False

    def _post_process_chunk(self, chunk: Dict[str, Any], full_text: str) -> Dict[str, Any]:
        """Post-process chunk to ensure completeness"""
        content = chunk["content"]

        # Check for incomplete numbered sequences
        if "Step " in content or "Level " in content:
            content = self._complete_sequence(content, full_text)

        # Check for incomplete tables
        if "|" in content:
            content = self._complete_table_chunk(content, full_text)

        # Add feature classification
        chunk["metadata"]["features"] = self._classify_features(content)

        return {
            "content": content,
            "metadata": chunk["metadata"]
        }

    def _complete_sequence(self, content: str, full_text: str) -> str:
        """Complete numbered sequences that may be cut off"""
        # This is a simplified implementation
        # In production, would use more sophisticated sequence detection
        return content

    def _complete_table_chunk(self, content: str, full_text: str) -> str:
        """Ensure tables are complete in chunks"""
        # Count table row markers
        lines = content.split("\n")
        table_lines = [l for l in lines if "|" in l]

        if table_lines:
            # Check if table appears complete (has header separator)
            has_separator = any("|---" in line for line in table_lines)
            if not has_separator and len(table_lines) > 0:
                # Table might be incomplete, try to find the header
                # This is simplified - production would be more robust
                pass

        return content

    def _classify_features(self, content: str) -> List[str]:
        """Classify which features this chunk relates to"""
        features = []
        content_lower = content.lower()

        feature_keywords = {
            "character_creation": ["character creation", "ancestry", "heroic path", "attributes", "step 1", "step 2"],
            "combat": ["combat", "initiative", "strike", "attack", "damage", "defense", "reaction"],
            "surgebinding": ["surge", "surgebinding", "radiant", "stormlight", "investiture", "ideal"],
            "gm_tools": ["game master", "gm", "endeavor", "event track", "plot die", "complication"],
            "core_mechanics": ["skill check", "difficulty", "dc", "advantage", "disadvantage", "focus"],
            "equipment": ["weapon", "armor", "equipment", "item", "gear", "cost"]
        }

        for feature, keywords in feature_keywords.items():
            if any(keyword in content_lower for keyword in keywords):
                features.append(feature)

        return features if features else ["general"]

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count for text (rough approximation)"""
        # Rough estimate: 1 token ≈ 4 characters
        return len(text) // 4