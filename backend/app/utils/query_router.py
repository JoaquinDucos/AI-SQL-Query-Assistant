"""
Query Router / Intent Classifier.
Determines if a query is database-related or conversational BEFORE running expensive SQL pipeline.

This is a critical optimization:
- DB queries → Run full SQL generation pipeline
- Conversational → Direct response (no SQL needed)
- Ambiguous → Ask for clarification or attempt SQL with fallback
"""

import re
from enum import Enum
from typing import Tuple, Optional
from dataclasses import dataclass


class QueryIntent(Enum):
    """Types of user intents."""
    DATABASE = "database"        # Query about the data (run SQL)
    CONVERSATION = "conversation"  # General chat (respond directly)
    CLARIFICATION = "clarification"  # Need more info
    OFF_TOPIC = "off_topic"      # Not related to our domain


@dataclass
class RouterResult:
    """Result from the query router."""
    intent: QueryIntent
    confidence: float
    reason: str
    suggested_response: Optional[str] = None  # For non-DB queries


# ═══════════════════════════════════════════════════════════════════════════════
# KEYWORD PATTERNS
# ═══════════════════════════════════════════════════════════════════════════════

# Keywords that strongly indicate a DATABASE query
DB_KEYWORDS = [
    # Aggregations
    r'\b(how many|count|total|sum|average|avg|mean)\b',
    r'\b(most|least|highest|lowest|best|worst|top|bottom)\b',
    r'\b(maximum|minimum|max|min)\b',
    
    # Data entities (from our schema)
    r'\b(product|products|item|items)\b',
    r'\b(waiter|waiters|server|servers)\b',
    r'\b(sale|sales|transaction|transactions|order|orders)\b',
    r'\b(revenue|income|earnings|money)\b',
    r'\b(quantity|quantities|amount|amounts)\b',
    r'\b(price|prices|cost|costs)\b',
    
    # Time references
    r'\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b',
    r'\b(weekday|weekend|day|days|week|weeks)\b',
    r'\b(hour|hours|time|morning|afternoon|evening|night)\b',
    r'\b(date|dates|when)\b',
    
    # Comparison/Analysis
    r'\b(compare|comparison|versus|vs|difference|between)\b',
    r'\b(trend|trends|pattern|patterns|over time)\b',
    r'\b(group|grouped|per|each|every)\b',
    r'\b(rank|ranking|sorted|order by)\b',
    
    # Question patterns
    r'\b(what is|what are|what was|what were)\b',
    r'\b(which|who|where)\b',
    r'\b(show me|list|find|get|give me)\b',
]

# Keywords that indicate CONVERSATIONAL/OFF-TOPIC queries
CONVERSATION_KEYWORDS = [
    r'\b(hello|hi|hey|greetings|good morning|good afternoon|good evening)\b',
    r'\b(how are you|what\'s up|whats up)\b',
    r'\b(thank you|thanks|thx|appreciate)\b',
    r'\b(bye|goodbye|see you|later)\b',
    r'\b(help|assist|support)\b',
    r'\b(what can you do|capabilities|features)\b',
    r'\b(who are you|what are you|your name)\b',
]

# Keywords that indicate OFF-TOPIC queries (not related to our domain)
OFF_TOPIC_KEYWORDS = [
    r'\b(weather|temperature|forecast|rain|sunny|cloudy)\b',
    r'\b(news|politics|sports|entertainment)\b',
    r'\b(recipe|cook|food|restaurant)\b',  # Unless asking about our products
    r'\b(movie|music|song|book|game)\b',
    r'\b(stock|crypto|bitcoin|investment)\b',
    r'\b(travel|flight|hotel|vacation)\b',
    r'\b(code|program|python|javascript)\b',
    r'\b(medical|health|doctor|symptom)\b',
    r'\b(calculate|math|equation)\b',
]

# ═══════════════════════════════════════════════════════════════════════════════
# CONVERSATIONAL RESPONSES
# ═══════════════════════════════════════════════════════════════════════════════

CONVERSATIONAL_RESPONSES = {
    "greeting": "Hello! I'm your SQL Query Assistant. I can help you analyze sales data. Try asking questions like 'What is the most bought product?' or 'Which day has the highest sales?'",
    
    "thanks": "You're welcome! Feel free to ask more questions about the sales data.",
    
    "help": """I can help you query the sales database! Here's what I can do:

• **Top/Most/Best queries**: "What is the most bought product?"
• **Aggregations**: "What is the total revenue?"
• **Filtering**: "How many sales on Fridays?"
• **Time analysis**: "Which hour has the most transactions?"
• **Comparisons**: "Compare Monday and Friday sales"

Just ask in plain English and I'll generate the SQL for you!""",
    
    "capabilities": """I'm a Text-to-SQL assistant. I can:

✓ Translate natural language to SQL queries
✓ Execute queries on the sales database
✓ Explain results in plain English
✓ Show data visualizations

The database contains **24,000+ sales transactions** with products, waiters, dates, and revenue data.""",
    
    "who_are_you": "I'm an AI-powered SQL Query Assistant. I translate your questions about sales data into SQL queries and give you answers. Ask me anything about the sales database!",
    
    "goodbye": "Goodbye! Come back anytime you need to analyze the sales data.",
    
    "off_topic": "I'm specialized in querying the sales database. I can help you analyze products, revenue, waiters, and sales patterns. Could you rephrase your question to be about the sales data?",
}


def route_query(query: str) -> RouterResult:
    """
    Route a query to the appropriate handler.
    
    This is a FAST check that runs BEFORE the expensive SQL pipeline.
    
    Args:
        query: User's natural language query
        
    Returns:
        RouterResult with intent, confidence, and optional response
    """
    query_lower = query.lower().strip()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 1: Check for greetings/conversation (fast path)
    # ─────────────────────────────────────────────────────────────────────────
    
    # Greeting detection
    if re.search(r'^(hi|hello|hey|greetings|good\s+(morning|afternoon|evening))[\s\!\?\.\,]*$', query_lower):
        return RouterResult(
            intent=QueryIntent.CONVERSATION,
            confidence=0.95,
            reason="Greeting detected",
            suggested_response=CONVERSATIONAL_RESPONSES["greeting"]
        )
    
    # Thanks detection
    if re.search(r'^(thanks?|thank\s*you|thx|appreciate)[\s\!\.\,]*', query_lower):
        return RouterResult(
            intent=QueryIntent.CONVERSATION,
            confidence=0.95,
            reason="Thanks detected",
            suggested_response=CONVERSATIONAL_RESPONSES["thanks"]
        )
    
    # Goodbye detection
    if re.search(r'^(bye|goodbye|see\s*you|later|exit|quit)[\s\!\.\,]*$', query_lower):
        return RouterResult(
            intent=QueryIntent.CONVERSATION,
            confidence=0.95,
            reason="Goodbye detected",
            suggested_response=CONVERSATIONAL_RESPONSES["goodbye"]
        )
    
    # Help/capabilities detection
    if re.search(r'\b(help|what can you do|capabilities|features|how.*work)\b', query_lower):
        return RouterResult(
            intent=QueryIntent.CONVERSATION,
            confidence=0.9,
            reason="Help request detected",
            suggested_response=CONVERSATIONAL_RESPONSES["help"]
        )
    
    # Identity question
    if re.search(r'\b(who are you|what are you|your name)\b', query_lower):
        return RouterResult(
            intent=QueryIntent.CONVERSATION,
            confidence=0.9,
            reason="Identity question detected",
            suggested_response=CONVERSATIONAL_RESPONSES["who_are_you"]
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 2: Check for off-topic queries
    # ─────────────────────────────────────────────────────────────────────────
    
    off_topic_score = sum(1 for pattern in OFF_TOPIC_KEYWORDS if re.search(pattern, query_lower))
    db_score = sum(1 for pattern in DB_KEYWORDS if re.search(pattern, query_lower))
    
    # Strong off-topic signal with no DB keywords
    if off_topic_score >= 2 and db_score == 0:
        return RouterResult(
            intent=QueryIntent.OFF_TOPIC,
            confidence=0.85,
            reason=f"Off-topic keywords detected ({off_topic_score} matches)",
            suggested_response=CONVERSATIONAL_RESPONSES["off_topic"]
        )
    
    # Single off-topic keyword, no DB context
    if off_topic_score == 1 and db_score == 0 and len(query_lower.split()) < 6:
        return RouterResult(
            intent=QueryIntent.OFF_TOPIC,
            confidence=0.7,
            reason="Likely off-topic query",
            suggested_response=CONVERSATIONAL_RESPONSES["off_topic"]
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 3: Check for database queries
    # ─────────────────────────────────────────────────────────────────────────
    
    if db_score >= 2:
        return RouterResult(
            intent=QueryIntent.DATABASE,
            confidence=0.95,
            reason=f"Strong DB indicators ({db_score} matches)"
        )
    
    if db_score == 1:
        return RouterResult(
            intent=QueryIntent.DATABASE,
            confidence=0.75,
            reason="DB keyword detected"
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 4: Check query structure for implicit DB intent
    # ─────────────────────────────────────────────────────────────────────────
    
    # Questions starting with What/Which/How many/Who are likely DB queries
    if re.search(r'^(what|which|how many|who|where|when)\b', query_lower):
        return RouterResult(
            intent=QueryIntent.DATABASE,
            confidence=0.7,
            reason="Question structure suggests DB query"
        )
    
    # Imperative queries (show, list, find, get)
    if re.search(r'^(show|list|find|get|give|tell)\b', query_lower):
        return RouterResult(
            intent=QueryIntent.DATABASE,
            confidence=0.7,
            reason="Imperative structure suggests DB query"
        )
    
    # ─────────────────────────────────────────────────────────────────────────
    # Step 5: Ambiguous - default to attempting DB query
    # ─────────────────────────────────────────────────────────────────────────
    
    # If the query is very short, might need clarification
    if len(query_lower.split()) <= 2:
        return RouterResult(
            intent=QueryIntent.CLARIFICATION,
            confidence=0.5,
            reason="Query too short",
            suggested_response="Could you provide more details? For example, try asking 'What is the most bought product?' or 'Show me top 5 products by revenue'."
        )
    
    # Default: attempt as DB query (will fail gracefully if not)
    return RouterResult(
        intent=QueryIntent.DATABASE,
        confidence=0.5,
        reason="No strong signals, attempting as DB query"
    )


def is_database_query(query: str) -> Tuple[bool, Optional[str]]:
    """
    Simple helper to check if query should go to SQL pipeline.
    
    Returns:
        Tuple of (is_db_query, response_if_not)
    """
    result = route_query(query)
    
    if result.intent == QueryIntent.DATABASE:
        return True, None
    else:
        return False, result.suggested_response
