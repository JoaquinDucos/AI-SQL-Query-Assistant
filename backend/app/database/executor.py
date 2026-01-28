"""
SQL Query Executor.
Safely executes SQL queries against the SQLite database.
"""

import sqlite3
import re
import logging
from typing import Any, Dict, List, Optional

from app.config import settings

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# SQL Security: Blocked keywords (prevent data modification)
# ─────────────────────────────────────────────────────────────────────────────
BLOCKED_KEYWORDS = {
    'INSERT', 'UPDATE', 'DELETE', 'DROP', 'ALTER', 'CREATE', 'TRUNCATE',
    'EXEC', 'EXECUTE', 'GRANT', 'REVOKE', 'COMMIT', 'ROLLBACK',
    'SAVEPOINT', 'ATTACH', 'DETACH', 'VACUUM', 'REINDEX', 'PRAGMA'
}


class SQLExecutionError(Exception):
    """Custom exception for SQL execution errors."""
    pass


class SQLValidationError(Exception):
    """Custom exception for SQL validation errors."""
    pass


def validate_sql(sql: str) -> bool:
    """
    Validate that SQL is a safe SELECT query.
    
    Args:
        sql: SQL query string
        
    Returns:
        True if valid, raises SQLValidationError otherwise
    """
    sql_upper = sql.upper().strip()
    
    # Must start with SELECT
    if not sql_upper.startswith('SELECT'):
        raise SQLValidationError("Query must start with SELECT")
    
    # Check for blocked keywords
    for keyword in BLOCKED_KEYWORDS:
        # Use word boundary to avoid false positives (e.g., "UPDATED" column name)
        pattern = rf'\b{keyword}\b'
        if re.search(pattern, sql_upper):
            raise SQLValidationError(f"Blocked keyword detected: {keyword}")
    
    # Check for dangerous patterns
    if '--' in sql:
        raise SQLValidationError("SQL comments not allowed")
    
    if ';' in sql[:-1]:  # Allow semicolon at the very end
        raise SQLValidationError("Multiple statements not allowed")
    
    return True


def execute_sql(sql: str, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Execute a SQL query and return results as list of dictionaries.
    
    Args:
        sql: SQL query to execute
        db_path: Path to database (uses settings default if not provided)
        
    Returns:
        List of dictionaries with query results
    """
    if db_path is None:
        db_path = settings.database_path
    
    # Validate SQL first
    validate_sql(sql)
    
    # Clean up SQL
    sql = sql.strip()
    if sql.endswith(';'):
        sql = sql[:-1]
    
    logger.info(f"Executing SQL: {sql[:100]}...")
    
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row  # Enable dict-like access
        cursor = conn.cursor()
        
        # Execute query
        cursor.execute(sql)
        rows = cursor.fetchmany(settings.max_results)
        
        # Convert to list of dicts
        results = [dict(row) for row in rows]
        
        # Check if there are more rows
        more_rows = cursor.fetchone() is not None
        if more_rows:
            logger.warning(f"Results truncated to {settings.max_results} rows")
        
        conn.close()
        
        logger.info(f"Query returned {len(results)} rows")
        return results
        
    except sqlite3.Error as e:
        logger.error(f"SQLite error: {e}")
        raise SQLExecutionError(f"Database error: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise SQLExecutionError(f"Query execution failed: {str(e)}")


def get_row_count(sql: str, db_path: Optional[str] = None) -> int:
    """Get the total row count for a query (without LIMIT)."""
    if db_path is None:
        db_path = settings.database_path
    
    # Wrap query to count total rows
    count_sql = f"SELECT COUNT(*) as cnt FROM ({sql.rstrip(';')})"
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(count_sql)
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else 0
    except Exception:
        return -1  # Unknown count
