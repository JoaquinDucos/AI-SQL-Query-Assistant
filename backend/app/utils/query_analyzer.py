"""
Query Complexity Analyzer.
Determines the complexity of a query to select appropriate model/strategy.
"""

import re
from enum import Enum
from typing import Tuple


class QueryComplexity(Enum):
    """Query complexity levels."""
    SIMPLE = "simple"      # COUNT, SUM, basic WHERE
    MEDIUM = "medium"      # GROUP BY, ORDER BY, HAVING
    COMPLEX = "complex"    # Subqueries, CASE, window functions


# Keywords that indicate different complexity levels
SIMPLE_PATTERNS = [
    r'\bcount\b',
    r'\bsum\b',
    r'\baverage\b',
    r'\btotal\b',
    r'\bhow many\b',
]

MEDIUM_PATTERNS = [
    r'\bmost\b',
    r'\bbest\b',
    r'\btop\b',
    r'\bby\s+\w+\b',  # "by day", "by product"
    r'\bgroup\b',
    r'\beach\b',
    r'\bper\b',
    r'\bcompare\b',
]

COMPLEX_PATTERNS = [
    r'\bif\b.*\bthen\b',
    r'\bwhen\b.*\bthan\b',
    r'\bratio\b',
    r'\bpercentage\b',
    r'\bgrowth\b',
    r'\btrend\b',
    r'\bover time\b',
    r'\bsubquery\b',
    r'\bnested\b',
]


def analyze_query_complexity(query: str) -> Tuple[QueryComplexity, float]:
    """
    Analyze the complexity of a natural language query.
    
    Args:
        query: Natural language query from user
        
    Returns:
        Tuple of (complexity_level, confidence_score)
    """
    query_lower = query.lower()
    
    # Count pattern matches
    simple_matches = sum(1 for p in SIMPLE_PATTERNS if re.search(p, query_lower))
    medium_matches = sum(1 for p in MEDIUM_PATTERNS if re.search(p, query_lower))
    complex_matches = sum(1 for p in COMPLEX_PATTERNS if re.search(p, query_lower))
    
    total_matches = simple_matches + medium_matches + complex_matches
    
    if total_matches == 0:
        # Default to medium for unknown patterns
        return QueryComplexity.MEDIUM, 0.5
    
    # Determine complexity
    if complex_matches > 0:
        confidence = complex_matches / total_matches
        return QueryComplexity.COMPLEX, confidence
    elif medium_matches >= simple_matches:
        confidence = medium_matches / total_matches
        return QueryComplexity.MEDIUM, confidence
    else:
        confidence = simple_matches / total_matches
        return QueryComplexity.SIMPLE, confidence


def estimate_tokens(text: str) -> int:
    """
    Estimate the number of tokens in a text.
    Rough approximation: ~4 characters per token for English.
    """
    return len(text) // 4


def should_use_llm_for_response(results: list, query: str) -> bool:
    """
    Determine if we need LLM for natural language response.
    Simple queries can use rule-based responses.
    """
    # Single result with 1-2 values -> rule-based
    if len(results) == 1 and len(results[0]) <= 2:
        return False
    
    # Top-N queries with clear winner -> rule-based
    query_lower = query.lower()
    if any(word in query_lower for word in ['most', 'top', 'best', 'highest']):
        return False
    
    # Aggregation queries -> rule-based
    if any(word in query_lower for word in ['total', 'sum', 'count', 'average']):
        return False
    
    # Complex queries need LLM
    return True


def truncate_for_context(text: str, max_tokens: int = 1500) -> str:
    """
    Truncate text to fit within token limit.
    """
    estimated = estimate_tokens(text)
    if estimated <= max_tokens:
        return text
    
    # Truncate to ~max_tokens worth of characters
    max_chars = max_tokens * 4
    return text[:max_chars] + "\n... (truncated)"
