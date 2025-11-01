"""
Response formatting utilities for the Chronicler Agent
"""
from typing import Dict, List, Any, Optional
from enum import Enum
import re
import json


class FormatType(Enum):
    """Types of response formatting"""
    MARKDOWN = "markdown"
    PLAIN_TEXT = "plain"
    TABLE = "table"
    STEP_BY_STEP = "step_by_step"
    JSON = "json"


class ResponseFormatter:
    """
    Formats agent responses for optimal readability

    Handles markdown, tables, step-by-step guides, and special notations
    """

    def __init__(self):
        self.dice_pattern = re.compile(r'\b(d\d+|\d+d\d+)\b')
        self.formula_pattern = re.compile(r'(\d+\s*\+\s*[\w\s]+(?:\s*\+\s*[\w\s]+)*)')
        self.dc_pattern = re.compile(r'\b(DC\s*\d+)\b')

    def format(
        self,
        response: str,
        format_type: FormatType = FormatType.MARKDOWN,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Format a response based on the specified type

        Args:
            response: Raw response text
            format_type: Type of formatting to apply
            metadata: Optional metadata for enhanced formatting

        Returns:
            Formatted response string
        """
        # Clean up basic formatting
        response = self._clean_response(response)

        # Apply format-specific transformations
        if format_type == FormatType.MARKDOWN:
            return self._format_markdown(response, metadata)
        elif format_type == FormatType.TABLE:
            return self._format_as_table(response, metadata)
        elif format_type == FormatType.STEP_BY_STEP:
            return self._format_step_by_step(response, metadata)
        elif format_type == FormatType.JSON:
            return self._format_as_json(response, metadata)
        else:
            return self._format_plain_text(response)

    def _clean_response(self, response: str) -> str:
        """Clean up basic formatting issues"""
        # Remove excessive whitespace
        response = re.sub(r'\n{3,}', '\n\n', response)
        response = re.sub(r' {2,}', ' ', response)

        # Ensure proper spacing around headers
        response = re.sub(r'(\n)(#+\s)', r'\n\n\2', response)

        return response.strip()

    def _format_markdown(self, response: str, metadata: Optional[Dict] = None) -> str:
        """Format response as enhanced markdown"""
        # Format dice notation
        response = self._format_dice_notation(response)

        # Format formulas
        response = self._format_formulas(response)

        # Format DC values
        response = self._format_dc_values(response)

        # Enhance lists
        response = self._enhance_lists(response)

        # Format tables if present
        response = self._format_tables_in_text(response)

        # Add source citations if available
        if metadata and "sources" in metadata:
            response = self._add_source_citations(response, metadata["sources"])

        return response

    def _format_dice_notation(self, text: str) -> str:
        """Format dice notation with LaTeX"""
        def replace_dice(match):
            dice = match.group(1)
            return f"${dice}$"

        return self.dice_pattern.sub(replace_dice, text)

    def _format_formulas(self, text: str) -> str:
        """Format mathematical formulas with LaTeX"""
        # Look for patterns like "10 + Strength + Speed"
        def replace_formula(match):
            formula = match.group(1)
            # Convert to LaTeX format
            formula = formula.replace("+", " + ")
            formula = formula.replace("-", " - ")
            # Wrap attributes in \text{}
            words = re.findall(r'[A-Za-z]+', formula)
            for word in words:
                if word not in ["d", "D"]:  # Don't wrap dice notation
                    formula = formula.replace(word, f"\\text{{{word}}}")
            return f"${formula}$"

        # Only format formulas that look mathematical
        math_context = re.compile(r'((?:roll|Roll|modifier|bonus|total|Total|equals|=)\s*:?\s*)(' + self.formula_pattern.pattern + ')')

        def replace_in_context(match):
            prefix = match.group(1)
            formula = match.group(2)
            return prefix + replace_formula(re.match(self.formula_pattern, formula))

        return math_context.sub(replace_in_context, text)

    def _format_dc_values(self, text: str) -> str:
        """Format DC values consistently"""
        def replace_dc(match):
            dc = match.group(1)
            dc = re.sub(r'\s+', ' ', dc)  # Normalize spacing
            return f"**{dc}**"

        return self.dc_pattern.sub(replace_dc, text)

    def _enhance_lists(self, text: str) -> str:
        """Enhance list formatting"""
        lines = text.split('\n')
        enhanced = []
        in_list = False

        for line in lines:
            # Numbered list
            if re.match(r'^\d+\.?\s+', line):
                if not in_list:
                    enhanced.append("")  # Add space before list
                    in_list = True
                # Ensure consistent formatting
                line = re.sub(r'^(\d+)\.?\s+', r'\1. ', line)
                enhanced.append(line)
            # Bullet list
            elif re.match(r'^[\*\-\+]\s+', line):
                if not in_list:
                    enhanced.append("")  # Add space before list
                    in_list = True
                # Convert to consistent bullet style
                line = re.sub(r'^[\*\-\+]\s+', '• ', line)
                enhanced.append(line)
            else:
                if in_list and line.strip():
                    enhanced.append("")  # Add space after list
                    in_list = False
                enhanced.append(line)

        return '\n'.join(enhanced)

    def _format_tables_in_text(self, text: str) -> str:
        """Format tables found in text"""
        lines = text.split('\n')
        formatted = []
        in_table = False
        table_lines = []

        for line in lines:
            if '|' in line:
                if not in_table:
                    in_table = True
                    if formatted and formatted[-1].strip():
                        formatted.append("")  # Add space before table
                table_lines.append(line)
            else:
                if in_table:
                    # Process accumulated table
                    formatted_table = self._format_table(table_lines)
                    formatted.extend(formatted_table)
                    if line.strip():
                        formatted.append("")  # Add space after table
                    in_table = False
                    table_lines = []
                formatted.append(line)

        # Handle table at end of text
        if in_table and table_lines:
            formatted_table = self._format_table(table_lines)
            formatted.extend(formatted_table)

        return '\n'.join(formatted)

    def _format_table(self, table_lines: List[str]) -> List[str]:
        """Format a table for better readability"""
        if not table_lines:
            return []

        # Parse table cells
        rows = []
        for line in table_lines:
            if '|' in line:
                cells = [cell.strip() for cell in line.split('|')]
                # Remove empty cells at start/end
                if cells and not cells[0]:
                    cells = cells[1:]
                if cells and not cells[-1]:
                    cells = cells[:-1]
                if cells:
                    rows.append(cells)

        if not rows:
            return table_lines

        # Calculate column widths
        col_widths = []
        for col_idx in range(len(rows[0])):
            max_width = max(len(row[col_idx]) if col_idx < len(row) else 0 for row in rows)
            col_widths.append(max(max_width, 3))  # Minimum width of 3

        # Format table
        formatted = []

        # Header
        if rows:
            header = "| " + " | ".join(cell.ljust(width) for cell, width in zip(rows[0], col_widths)) + " |"
            formatted.append(header)

            # Separator
            separator = "|" + "|".join("-" * (width + 2) for width in col_widths) + "|"
            formatted.append(separator)

            # Data rows
            for row in rows[1:]:
                padded_cells = []
                for i, width in enumerate(col_widths):
                    cell = row[i] if i < len(row) else ""
                    padded_cells.append(cell.ljust(width))
                formatted.append("| " + " | ".join(padded_cells) + " |")

        return formatted

    def _format_step_by_step(self, response: str, metadata: Optional[Dict] = None) -> str:
        """Format response as a step-by-step guide"""
        lines = response.split('\n')
        formatted = []
        step_number = 1
        current_step = []

        for line in lines:
            # Detect step markers
            if re.match(r'^(Step\s+\d+|Phase\s+\d+|\d+\.)', line, re.IGNORECASE):
                # Save previous step
                if current_step:
                    formatted.append(self._format_single_step(step_number, current_step))
                    step_number += 1
                    current_step = []

                # Start new step
                # Remove the step marker from the line
                line = re.sub(r'^(Step\s+\d+:?\s*|Phase\s+\d+:?\s*|\d+\.\s*)', '', line, flags=re.IGNORECASE)
                current_step = [line] if line else []
            else:
                if line.strip():
                    current_step.append(line)

        # Add final step
        if current_step:
            formatted.append(self._format_single_step(step_number, current_step))

        # If no steps were detected, create steps from paragraphs
        if not formatted:
            paragraphs = response.split('\n\n')
            for i, para in enumerate(paragraphs, 1):
                if para.strip():
                    formatted.append(self._format_single_step(i, [para]))

        return '\n\n'.join(formatted)

    def _format_single_step(self, number: int, content: List[str]) -> str:
        """Format a single step"""
        step_text = '\n'.join(content).strip()

        # Add emoji indicators for common step types
        emoji = "📝"  # Default
        step_lower = step_text.lower()

        if any(word in step_lower for word in ["choose", "select", "pick"]):
            emoji = "🎯"
        elif any(word in step_lower for word in ["roll", "dice"]):
            emoji = "🎲"
        elif any(word in step_lower for word in ["calculate", "add", "compute"]):
            emoji = "🧮"
        elif any(word in step_lower for word in ["final", "complete", "finish"]):
            emoji = "✅"

        return f"### {emoji} Step {number}\n{step_text}"

    def _format_as_table(self, response: str, metadata: Optional[Dict] = None) -> str:
        """Convert response data into table format"""
        # Try to extract tabular data from the response
        lines = response.split('\n')

        # Look for patterns that suggest tabular data
        # For example: "Name: Value" patterns
        data_rows = []
        for line in lines:
            if ':' in line:
                parts = line.split(':', 1)
                if len(parts) == 2:
                    data_rows.append([parts[0].strip(), parts[1].strip()])

        if data_rows:
            # Create table
            table = ["| Property | Value |", "|----------|-------|"]
            for row in data_rows:
                table.append(f"| {row[0]} | {row[1]} |")
            return '\n'.join(table)

        # If no table data found, return as formatted markdown
        return self._format_markdown(response, metadata)

    def _format_as_json(self, response: str, metadata: Optional[Dict] = None) -> str:
        """Format response as JSON structure"""
        try:
            # Try to extract structured data from response
            data = {
                "response": response,
                "formatted": True
            }

            if metadata:
                data["metadata"] = metadata

            # Extract any structured information
            # Look for lists
            if bullets := re.findall(r'^[\•\-\*]\s+(.+)$', response, re.MULTILINE):
                data["items"] = bullets

            # Look for numbered items
            if numbered := re.findall(r'^\d+\.\s+(.+)$', response, re.MULTILINE):
                data["steps"] = numbered

            return json.dumps(data, indent=2, ensure_ascii=False)

        except Exception:
            # If formatting fails, return plain response
            return response

    def _format_plain_text(self, response: str) -> str:
        """Format as plain text with minimal formatting"""
        # Remove markdown formatting
        response = re.sub(r'\*\*(.*?)\*\*', r'\1', response)  # Bold
        response = re.sub(r'\*(.*?)\*', r'\1', response)  # Italic
        response = re.sub(r'#{1,6}\s+', '', response)  # Headers
        response = re.sub(r'`(.*?)`', r'\1', response)  # Code

        # Clean up spacing
        response = re.sub(r'\n{3,}', '\n\n', response)

        return response

    def _add_source_citations(self, response: str, sources: List[Dict]) -> str:
        """Add source citations to response"""
        if not sources:
            return response

        citations = ["\n\n---\n**Sources:**"]
        for i, source in enumerate(sources, 1):
            section = source.get("section", "Unknown")
            page = source.get("page", "N/A")
            score = source.get("relevance_score", 0)

            citations.append(f"{i}. {section} (Page {page}) - Relevance: {score:.2f}")

        return response + '\n'.join(citations)