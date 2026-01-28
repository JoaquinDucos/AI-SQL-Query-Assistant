"""
Database Schema Introspection.
Provides schema information for LLM prompt injection.
"""

import sqlite3
import logging
from typing import Any, Dict, Optional

from app.config import settings

logger = logging.getLogger(__name__)


def get_schema(db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Get database schema information for prompt injection.
    
    Returns:
        Dictionary with table schema and sample data
    """
    if db_path is None:
        db_path = settings.database_path
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Get table info
        cursor.execute("PRAGMA table_info(sales)")
        columns = cursor.fetchall()
        
        column_info = []
        for col in columns:
            column_info.append({
                "name": col[1],
                "type": col[2],
                "nullable": not col[3],
                "primary_key": bool(col[5])
            })
        
        # Get sample data (3 diverse rows)
        cursor.execute("""
            SELECT * FROM sales 
            WHERE total > 0 
            ORDER BY RANDOM() 
            LIMIT 5
        """)
        sample_rows = cursor.fetchall()
        
        # Get column names
        col_names = [desc[1] for desc in cursor.execute("PRAGMA table_info(sales)").fetchall()]
        
        sample_data = []
        for row in sample_rows:
            sample_data.append(dict(zip(col_names, row)))
        
        # Get distinct values for categorical columns
        cursor.execute("SELECT DISTINCT week_day FROM sales")
        week_days = [row[0] for row in cursor.fetchall()]
        
        cursor.execute("SELECT DISTINCT waiter FROM sales ORDER BY waiter LIMIT 10")
        waiters = [row[0] for row in cursor.fetchall()]
        
        cursor.execute("SELECT COUNT(*) FROM sales")
        total_rows = cursor.fetchone()[0]
        
        conn.close()
        
        return {
            "tables": [{
                "name": "sales",
                "columns": column_info,
                "sample_data": sample_data,
                "total_rows": total_rows,
                "metadata": {
                    "week_days": week_days,
                    "sample_waiters": waiters
                }
            }]
        }
        
    except Exception as e:
        logger.error(f"Error getting schema: {e}")
        return {"tables": [], "error": str(e)}


def get_schema_as_sql() -> str:
    """
    Get the CREATE TABLE statement for the sales table.
    Used for prompt injection.
    """
    return """CREATE TABLE sales (
    id INTEGER PRIMARY KEY,
    date DATE,           -- Format: YYYY-MM-DD
    week_day TEXT,       -- Values: Monday, Tuesday, Wednesday, Thursday, Friday, Saturday, Sunday
    hour TEXT,           -- Format: HH:MM (24-hour)
    ticket_number TEXT,  -- Unique transaction ID
    waiter INTEGER,      -- Waiter identifier
    product_name TEXT,   -- Product description (e.g., "Alfajor Super DDL x un")
    quantity INTEGER,    -- Number of items purchased
    unitary_price INTEGER, -- Price per unit in cents
    total INTEGER        -- Total price in cents
);"""


def get_sample_data_as_table() -> str:
    """
    Get sample data formatted as a markdown table.
    Used for prompt injection.
    """
    schema = get_schema()
    if not schema.get("tables"):
        return "No sample data available."
    
    samples = schema["tables"][0].get("sample_data", [])[:3]
    if not samples:
        return "No sample data available."
    
    # Build markdown table
    headers = ["date", "week_day", "hour", "product_name", "quantity", "total"]
    
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    
    for row in samples:
        values = [str(row.get(h, ""))[:30] for h in headers]  # Truncate long values
        lines.append("| " + " | ".join(values) + " |")
    
    return "\n".join(lines)
