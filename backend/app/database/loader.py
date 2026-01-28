"""
CSV to SQLite Database Loader.
Loads the sales data CSV into a SQLite database with proper schema.
"""

import csv
import sqlite3
import os
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def check_database_exists(db_path: str) -> bool:
    """Check if database file exists and has data."""
    if not os.path.exists(db_path):
        return False
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM sales")
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0
    except Exception:
        return False


def load_csv_to_sqlite(csv_path: str, db_path: str) -> int:
    """
    Load CSV data into SQLite database.
    
    Args:
        csv_path: Path to the CSV file
        db_path: Path to the SQLite database file
        
    Returns:
        Number of rows loaded
    """
    # Ensure directory exists
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    
    # Connect to database
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # ─────────────────────────────────────────────────────────────────────────
    # Create table schema
    # ─────────────────────────────────────────────────────────────────────────
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date DATE NOT NULL,
            week_day TEXT NOT NULL,
            hour TEXT NOT NULL,
            ticket_number TEXT NOT NULL,
            waiter INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            unitary_price INTEGER NOT NULL,
            total INTEGER NOT NULL
        )
    ''')
    
    # ─────────────────────────────────────────────────────────────────────────
    # Create indexes for common query patterns
    # ─────────────────────────────────────────────────────────────────────────
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sales_week_day ON sales(week_day)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sales_product_name ON sales(product_name)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(date)')
    cursor.execute('CREATE INDEX IF NOT EXISTS idx_sales_waiter ON sales(waiter)')
    
    # ─────────────────────────────────────────────────────────────────────────
    # Load data from CSV
    # ─────────────────────────────────────────────────────────────────────────
    row_count = 0
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        for row in reader:
            try:
                # Parse date from MM/DD/YYYY to YYYY-MM-DD (ISO format)
                date_parts = row['date'].split('/')
                if len(date_parts) == 3:
                    iso_date = f"{date_parts[2]}-{date_parts[0].zfill(2)}-{date_parts[1].zfill(2)}"
                else:
                    iso_date = row['date']  # Keep as-is if format is different
                
                cursor.execute('''
                    INSERT INTO sales (
                        date, week_day, hour, ticket_number, waiter,
                        product_name, quantity, unitary_price, total
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    iso_date,
                    row['week_day'],
                    row['hour'],
                    row['ticket_number'],
                    int(row['waiter']),
                    row['product_name'],
                    int(row['quantity']),
                    int(row['unitary_price']),
                    int(row['total'])
                ))
                row_count += 1
                
            except Exception as e:
                logger.warning(f"Skipping row due to error: {e}")
                continue
    
    conn.commit()
    conn.close()
    
    logger.info(f"Successfully loaded {row_count:,} rows into database")
    return row_count
