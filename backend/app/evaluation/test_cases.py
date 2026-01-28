"""
Test Cases for Text-to-SQL Evaluation.
Each test case has:
- Natural language question
- Expected SQL (or key components)
- Expected result verification function
"""

from typing import Callable, Optional, List, Dict, Any
from dataclasses import dataclass


@dataclass
class TestCase:
    """A single test case for evaluation."""
    id: str
    question: str
    expected_sql_contains: List[str]  # SQL must contain these patterns
    expected_sql_not_contains: List[str] = None  # SQL must NOT contain these
    result_validator: Optional[Callable[[List[Dict]], bool]] = None  # Custom validation
    expected_row_count: Optional[int] = None  # Expected number of rows
    expected_first_value: Optional[Any] = None  # Expected value in first row
    category: str = "general"
    difficulty: str = "easy"  # easy, medium, hard


# ═══════════════════════════════════════════════════════════════════════════════
# TEST CASES - Organized by Category
# ═══════════════════════════════════════════════════════════════════════════════

TEST_CASES: List[TestCase] = [
    # ─────────────────────────────────────────────────────────────────────────────
    # CATEGORY: Aggregations (COUNT, SUM, AVG)
    # ─────────────────────────────────────────────────────────────────────────────
    TestCase(
        id="agg_001",
        question="How many transactions are there?",
        expected_sql_contains=["SELECT", "COUNT", "FROM sales"],
        expected_row_count=1,
        category="aggregation",
        difficulty="easy"
    ),
    TestCase(
        id="agg_002",
        question="What is the total revenue?",
        expected_sql_contains=["SELECT", "SUM", "total", "FROM sales"],
        expected_row_count=1,
        category="aggregation",
        difficulty="easy"
    ),
    TestCase(
        id="agg_003",
        question="What is the average transaction value?",
        expected_sql_contains=["SELECT", "AVG", "FROM sales"],
        expected_row_count=1,
        category="aggregation",
        difficulty="easy"
    ),
    TestCase(
        id="agg_004",
        question="How many unique products are there?",
        expected_sql_contains=["SELECT", "COUNT", "DISTINCT", "product_name"],
        expected_row_count=1,
        category="aggregation",
        difficulty="easy"
    ),
    
    # ─────────────────────────────────────────────────────────────────────────────
    # CATEGORY: Top-N Queries
    # ─────────────────────────────────────────────────────────────────────────────
    TestCase(
        id="top_001",
        question="What is the most bought product?",
        expected_sql_contains=["SELECT", "product_name", "SUM", "quantity", "GROUP BY", "ORDER BY", "DESC"],
        result_validator=lambda r: len(r) >= 1 and "product_name" in r[0],
        category="top_n",
        difficulty="medium"
    ),
    TestCase(
        id="top_002",
        question="What are the top 5 products by revenue?",
        expected_sql_contains=["SELECT", "product_name", "SUM", "total", "GROUP BY", "ORDER BY", "DESC", "LIMIT"],
        expected_row_count=5,
        category="top_n",
        difficulty="medium"
    ),
    TestCase(
        id="top_003",
        question="Which waiter has the highest sales?",
        expected_sql_contains=["SELECT", "waiter", "SUM", "GROUP BY", "ORDER BY", "DESC"],
        result_validator=lambda r: len(r) >= 1 and "waiter" in r[0],
        category="top_n",
        difficulty="medium"
    ),
    TestCase(
        id="top_004",
        question="What is the least bought product?",
        expected_sql_contains=["SELECT", "product_name", "SUM", "quantity", "GROUP BY", "ORDER BY", "ASC"],
        category="top_n",
        difficulty="medium"
    ),
    
    # ─────────────────────────────────────────────────────────────────────────────
    # CATEGORY: Filtering (WHERE clauses)
    # ─────────────────────────────────────────────────────────────────────────────
    TestCase(
        id="filter_001",
        question="What is the most bought product on Fridays?",
        expected_sql_contains=["SELECT", "product_name", "WHERE", "Friday", "GROUP BY", "ORDER BY", "DESC"],
        category="filtering",
        difficulty="medium"
    ),
    TestCase(
        id="filter_002",
        question="How many sales happened on Monday?",
        expected_sql_contains=["SELECT", "COUNT", "WHERE", "Monday"],
        expected_row_count=1,
        category="filtering",
        difficulty="easy"
    ),
    TestCase(
        id="filter_003",
        question="What is the total revenue from waiter 1?",
        expected_sql_contains=["SELECT", "SUM", "total", "WHERE", "waiter", "1"],
        expected_row_count=1,
        category="filtering",
        difficulty="medium"
    ),
    TestCase(
        id="filter_004",
        question="Which products were sold on weekends?",
        expected_sql_contains=["SELECT", "product_name", "WHERE"],
        expected_sql_not_contains=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
        category="filtering",
        difficulty="hard"
    ),
    
    # ─────────────────────────────────────────────────────────────────────────────
    # CATEGORY: Time-based Analysis
    # ─────────────────────────────────────────────────────────────────────────────
    TestCase(
        id="time_001",
        question="Which day of the week has the most sales?",
        expected_sql_contains=["SELECT", "week_day", "COUNT", "GROUP BY", "ORDER BY", "DESC"],
        result_validator=lambda r: len(r) >= 1 and r[0].get("week_day") in 
            ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        category="time",
        difficulty="medium"
    ),
    TestCase(
        id="time_002",
        question="What are the busiest hours?",
        expected_sql_contains=["SELECT", "hour", "COUNT", "GROUP BY", "ORDER BY", "DESC"],
        category="time",
        difficulty="medium"
    ),
    TestCase(
        id="time_003",
        question="What is the total sales for each day of the week?",
        expected_sql_contains=["SELECT", "week_day", "SUM", "GROUP BY"],
        expected_row_count=7,  # 7 days
        category="time",
        difficulty="medium"
    ),
    
    # ─────────────────────────────────────────────────────────────────────────────
    # CATEGORY: Complex Queries
    # ─────────────────────────────────────────────────────────────────────────────
    TestCase(
        id="complex_001",
        question="What is the average quantity per transaction?",
        expected_sql_contains=["SELECT", "AVG", "quantity"],
        expected_row_count=1,
        category="complex",
        difficulty="medium"
    ),
    TestCase(
        id="complex_002",
        question="Compare sales between Friday and Monday",
        expected_sql_contains=["SELECT", "week_day", "SUM", "GROUP BY"],
        result_validator=lambda r: len(r) >= 2,
        category="complex",
        difficulty="hard"
    ),
    TestCase(
        id="complex_003",
        question="What percentage of sales happen on weekends?",
        expected_sql_contains=["SELECT"],
        # This is a hard query - model may use subquery or CASE
        category="complex",
        difficulty="hard"
    ),
]


def get_test_cases_by_category(category: str) -> List[TestCase]:
    """Get all test cases for a specific category."""
    return [tc for tc in TEST_CASES if tc.category == category]


def get_test_cases_by_difficulty(difficulty: str) -> List[TestCase]:
    """Get all test cases for a specific difficulty level."""
    return [tc for tc in TEST_CASES if tc.difficulty == difficulty]


def get_all_categories() -> List[str]:
    """Get all unique categories."""
    return list(set(tc.category for tc in TEST_CASES))
