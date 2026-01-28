"""
SQL Validator.
Validates SQL queries before execution for safety and correctness.
"""

import re
import logging
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

# Valid columns in our schema
VALID_COLUMNS = {
    'id', 'date', 'week_day', 'hour', 'ticket_number', 
    'waiter', 'product_name', 'quantity', 'unitary_price', 'total'
}

# Valid table names
VALID_TABLES = {'sales'}

# Dangerous keywords that should be blocked
BLOCKED_KEYWORDS = {
    'INSERT', 'UPDATE', 'DELETE', 'DROP', 'ALTER', 'CREATE', 'TRUNCATE',
    'EXEC', 'EXECUTE', 'GRANT', 'REVOKE', 'COMMIT', 'ROLLBACK',
    'SAVEPOINT', 'ATTACH', 'DETACH', 'VACUUM', 'REINDEX', 'PRAGMA'
}

# Valid SQL functions
VALID_FUNCTIONS = {
    'COUNT', 'SUM', 'AVG', 'MAX', 'MIN', 'ROUND', 'COALESCE',
    'UPPER', 'LOWER', 'LENGTH', 'SUBSTR', 'TRIM', 'DISTINCT',
    'CAST', 'CASE', 'WHEN', 'THEN', 'ELSE', 'END', 'AS',
    'DATE', 'STRFTIME', 'RANDOM'
}


class SQLValidationError(Exception):
    """Custom exception for SQL validation errors."""
    def __init__(self, message: str, suggestion: Optional[str] = None):
        self.message = message
        self.suggestion = suggestion
        super().__init__(message)


def validate_sql(sql: str) -> Tuple[bool, Optional[str]]:
    """
    Validate SQL query for safety and correctness.
    
    Args:
        sql: SQL query string
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    sql_upper = sql.upper().strip()
    
    # Must start with SELECT
    if not sql_upper.startswith('SELECT'):
        return False, "Query must start with SELECT"
    
    # Check for blocked keywords
    for keyword in BLOCKED_KEYWORDS:
        pattern = rf'\b{keyword}\b'
        if re.search(pattern, sql_upper):
            return False, f"Blocked keyword detected: {keyword}"
    
    # No multiple statements
    if ';' in sql[:-1]:
        return False, "Multiple statements not allowed"
    
    # No SQL comments
    if '--' in sql or '/*' in sql:
        return False, "SQL comments not allowed"
    
    return True, None


def validate_schema_references(sql: str) -> List[str]:
    """
    Check if SQL references valid tables and columns.
    Returns list of issues found.
    """
    issues = []
    sql_upper = sql.upper()
    
    # Check for table reference
    if 'FROM SALES' not in sql_upper and 'FROM SALES' not in sql_upper.replace('\n', ' '):
        # Try to find what table they referenced
        from_match = re.search(r'FROM\s+(\w+)', sql_upper)
        if from_match:
            table = from_match.group(1)
            if table.lower() not in VALID_TABLES:
                issues.append(f"Unknown table '{table}'. Valid tables: {', '.join(VALID_TABLES)}")
    
    # Check for column references (simplified check)
    # Extract potential column names from the query
    # Look for patterns like: column_name, table.column_name
    potential_columns = re.findall(r'\b(\w+)\b\s*(?:=|<|>|LIKE|IN|IS|,|\))', sql, re.IGNORECASE)
    potential_columns += re.findall(r'(?:SELECT|WHERE|GROUP BY|ORDER BY|AND|OR)\s+(\w+)', sql, re.IGNORECASE)
    
    for col in potential_columns:
        col_lower = col.lower()
        # Skip SQL keywords and functions
        if col_lower in {k.lower() for k in VALID_FUNCTIONS}:
            continue
        if col_lower in {'and', 'or', 'not', 'null', 'true', 'false', 'asc', 'desc', 'by', 'from', 'where', 'select', 'as', 'on', 'in', 'is', 'like', 'between', 'limit', 'offset', 'having', 'group', 'order'}:
            continue
        # Skip numbers
        if col.isdigit():
            continue
        # Skip string literals (approximate)
        if col.startswith("'") or col.endswith("'"):
            continue
        
        # Check if it's a valid column
        if col_lower not in VALID_COLUMNS and col_lower not in {'sales'}:
            # Only flag if it looks like a column reference
            if len(col) > 2 and not col.isupper():  # Skip short things and all-caps (likely keywords)
                issues.append(f"Possible invalid column '{col}'. Valid columns: {', '.join(sorted(VALID_COLUMNS))}")
    
    return issues


def fix_common_errors(sql: str) -> str:
    """
    Attempt to fix common SQL errors.
    """
    # Fix week_day case sensitivity
    days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    for day in days:
        # Fix unquoted day names
        sql = re.sub(rf"=\s*{day}\b", f"= '{day}'", sql, flags=re.IGNORECASE)
        # Fix lowercase day names in quotes
        sql = re.sub(rf"'\s*{day.lower()}\s*'", f"'{day}'", sql, flags=re.IGNORECASE)
    
    # Fix double quotes to single quotes for string literals
    sql = re.sub(r'"([^"]+)"', r"'\1'", sql)
    
    # Fix missing space after comma
    sql = re.sub(r',(\w)', r', \1', sql)
    
    return sql.strip()


def generate_error_feedback(sql: str, error: str) -> str:
    """
    Generate feedback for the LLM to fix the SQL error.
    """
    feedback = f"""
The previous SQL query failed:
```sql
{sql}
```

Error: {error}

Please fix the query. Remember:
- Use only these columns: {', '.join(sorted(VALID_COLUMNS))}
- Table name is 'sales'
- week_day values must be capitalized: Monday, Tuesday, etc.
- String values must use single quotes
"""
    return feedback
