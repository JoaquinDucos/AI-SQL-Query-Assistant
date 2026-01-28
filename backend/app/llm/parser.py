"""
SQL Parser and Extractor.
Extracts and validates SQL from LLM output.
"""

import re
import logging

logger = logging.getLogger(__name__)


class SQLParseError(Exception):
    """Custom exception for SQL parsing errors."""
    pass


def extract_sql(llm_output: str) -> str:
    """
    Extract SQL query from LLM output.
    Handles various output formats including markdown code blocks.
    
    Args:
        llm_output: Raw output from the LLM
        
    Returns:
        Cleaned SQL query string
    """
    if not llm_output:
        raise SQLParseError("Empty LLM output")
    
    text = llm_output.strip()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Try to extract from [SQL] tags (SQLCoder format)
    # ─────────────────────────────────────────────────────────────────────────
    sql_tag_match = re.search(r'\[SQL\](.*?)(?:\[/SQL\]|$)', text, re.DOTALL | re.IGNORECASE)
    if sql_tag_match:
        text = sql_tag_match.group(1).strip()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Try to extract from markdown code blocks
    # ─────────────────────────────────────────────────────────────────────────
    code_block_match = re.search(r'```(?:sql)?\s*(.*?)\s*```', text, re.DOTALL | re.IGNORECASE)
    if code_block_match:
        text = code_block_match.group(1).strip()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Find SELECT statement
    # ─────────────────────────────────────────────────────────────────────────
    # Look for SELECT ... ; pattern
    select_match = re.search(r'(SELECT\s+.*?)(?:;|$)', text, re.DOTALL | re.IGNORECASE)
    if select_match:
        text = select_match.group(1).strip()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Clean up the SQL
    # ─────────────────────────────────────────────────────────────────────────
    # Remove any leading/trailing non-SQL text
    lines = text.split('\n')
    sql_lines = []
    in_sql = False
    
    for line in lines:
        line_stripped = line.strip()
        
        # Start capturing when we see SELECT
        if line_stripped.upper().startswith('SELECT'):
            in_sql = True
        
        if in_sql:
            # Stop at certain patterns that indicate end of SQL
            if line_stripped.startswith('#') or line_stripped.startswith('--') and not line_stripped.startswith('--'):
                continue
            if line_stripped.lower().startswith('note:') or line_stripped.lower().startswith('explanation:'):
                break
            
            sql_lines.append(line)
    
    if sql_lines:
        text = '\n'.join(sql_lines).strip()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Final validation
    # ─────────────────────────────────────────────────────────────────────────
    if not text.upper().startswith('SELECT'):
        raise SQLParseError(f"Could not extract valid SQL. Output started with: {text[:100]}")
    
    # Remove trailing semicolon for consistency
    if text.endswith(';'):
        text = text[:-1]
    
    logger.debug(f"Extracted SQL: {text}")
    return text


def validate_sql_structure(sql: str) -> list[str]:
    """
    Validate SQL structure and return list of issues.
    
    Args:
        sql: SQL query string
        
    Returns:
        List of validation issues (empty if valid)
    """
    issues = []
    sql_upper = sql.upper()
    
    # Check for SELECT
    if 'SELECT' not in sql_upper:
        issues.append("Query does not contain SELECT")
    
    # Check for FROM
    if 'FROM' not in sql_upper:
        issues.append("Query does not contain FROM")
    
    # Check for sales table reference
    if 'SALES' not in sql_upper:
        issues.append("Query does not reference 'sales' table")
    
    # Check for unbalanced parentheses
    if sql.count('(') != sql.count(')'):
        issues.append("Unbalanced parentheses")
    
    # Check for GROUP BY with aggregations
    aggregations = ['SUM(', 'COUNT(', 'AVG(', 'MAX(', 'MIN(']
    has_aggregation = any(agg in sql_upper for agg in aggregations)
    has_group_by = 'GROUP BY' in sql_upper
    
    # If there's an aggregation and non-aggregated columns, GROUP BY is needed
    # (This is a simplified check)
    
    return issues


def fix_common_sql_issues(sql: str) -> str:
    """
    Attempt to fix common SQL issues.
    
    Args:
        sql: SQL query string
        
    Returns:
        Fixed SQL query string
    """
    # Ensure proper spacing around keywords
    sql = re.sub(r'\s+', ' ', sql)
    
    # Fix common typos
    sql = re.sub(r'\bFROM\s+sales\b', 'FROM sales', sql, flags=re.IGNORECASE)
    
    # Ensure week_day values are properly quoted
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    for day in days:
        # Replace unquoted day names with quoted ones
        sql = re.sub(rf"=\s*{day}\b", f"= '{day}'", sql, flags=re.IGNORECASE)
        # Fix already quoted but wrong case
        sql = re.sub(rf"'\s*{day}\s*'", f"'{day}'", sql, flags=re.IGNORECASE)
    
    return sql.strip()
