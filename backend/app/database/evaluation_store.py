"""
Database storage for evaluation results.
Replaces JSON file storage with SQLite persistence.
"""

import json
import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from contextlib import contextmanager

logger = logging.getLogger(__name__)

# Database path (same directory as chat history)
DB_PATH = Path(__file__).parent.parent.parent / "data" / "evaluation.db"


def _ensure_db_dir():
    """Ensure database directory exists."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection():
    """Get database connection with context manager."""
    _ensure_db_dir()
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_evaluation_db():
    """Initialize evaluation database tables."""
    _ensure_db_dir()
    
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Evaluation runs table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS evaluation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT UNIQUE NOT NULL,
                model_name TEXT NOT NULL,
                model_key TEXT NOT NULL,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                status TEXT NOT NULL DEFAULT 'running',
                total_tests INTEGER DEFAULT 0,
                completed_tests INTEGER DEFAULT 0,
                passed_tests INTEGER DEFAULT 0,
                failed_tests INTEGER DEFAULT 0,
                error_tests INTEGER DEFAULT 0,
                accuracy REAL DEFAULT 0,
                sql_precision REAL DEFAULT 0,
                execution_rate REAL DEFAULT 0,
                avg_time_ms REAL DEFAULT 0,
                by_category TEXT,
                by_difficulty TEXT,
                error TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Individual test results table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS test_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                test_id TEXT NOT NULL,
                question TEXT NOT NULL,
                category TEXT,
                difficulty TEXT,
                status TEXT NOT NULL,
                generated_sql TEXT,
                expected_patterns TEXT,
                patterns_matched TEXT,
                patterns_missing TEXT,
                execution_success INTEGER DEFAULT 0,
                execution_error TEXT,
                row_count INTEGER DEFAULT 0,
                expected_row_count INTEGER,
                row_count_match INTEGER DEFAULT 0,
                execution_time_ms INTEGER DEFAULT 0,
                timestamp TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (run_id) REFERENCES evaluation_runs(run_id)
            )
        ''')
        
        # Current status table (singleton)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS evaluation_status (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                running INTEGER DEFAULT 0,
                current_run_id TEXT,
                last_run_id TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Initialize status row if not exists
        cursor.execute('''
            INSERT OR IGNORE INTO evaluation_status (id, running) VALUES (1, 0)
        ''')
        
        # Indexes for performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_runs_status ON evaluation_runs(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_runs_model ON evaluation_runs(model_key)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_results_run ON test_results(run_id)')
        
        conn.commit()
        logger.info("Evaluation database initialized")


# ═══════════════════════════════════════════════════════════════════════════════
# EVALUATION RUN OPERATIONS
# ═══════════════════════════════════════════════════════════════════════════════

def save_evaluation_run(run_data: Dict) -> None:
    """Save or update an evaluation run."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Check if exists
        cursor.execute('SELECT id FROM evaluation_runs WHERE run_id = ?', (run_data['run_id'],))
        exists = cursor.fetchone()
        
        # Serialize JSON fields
        by_category = json.dumps(run_data.get('by_category', {}))
        by_difficulty = json.dumps(run_data.get('by_difficulty', {}))
        
        if exists:
            cursor.execute('''
                UPDATE evaluation_runs SET
                    status = ?, completed_at = ?, completed_tests = ?,
                    passed_tests = ?, failed_tests = ?, error_tests = ?,
                    accuracy = ?, sql_precision = ?, execution_rate = ?,
                    avg_time_ms = ?, by_category = ?, by_difficulty = ?, error = ?
                WHERE run_id = ?
            ''', (
                run_data['status'], run_data.get('completed_at'),
                run_data['completed_tests'], run_data['passed_tests'],
                run_data['failed_tests'], run_data['error_tests'],
                run_data['accuracy'], run_data['sql_precision'],
                run_data['execution_rate'], run_data['avg_time_ms'],
                by_category, by_difficulty, run_data.get('error'),
                run_data['run_id']
            ))
        else:
            cursor.execute('''
                INSERT INTO evaluation_runs (
                    run_id, model_name, model_key, started_at, status,
                    total_tests, completed_tests, passed_tests, failed_tests,
                    error_tests, accuracy, sql_precision, execution_rate,
                    avg_time_ms, by_category, by_difficulty
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                run_data['run_id'], run_data['model_name'], run_data['model_key'],
                run_data['started_at'], run_data['status'], run_data['total_tests'],
                run_data['completed_tests'], run_data['passed_tests'],
                run_data['failed_tests'], run_data['error_tests'],
                run_data['accuracy'], run_data['sql_precision'],
                run_data['execution_rate'], run_data['avg_time_ms'],
                by_category, by_difficulty
            ))


def save_test_result(run_id: str, result_data: Dict) -> None:
    """Save a single test result."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO test_results (
                run_id, test_id, question, category, difficulty, status,
                generated_sql, expected_patterns, patterns_matched, patterns_missing,
                execution_success, execution_error, row_count, expected_row_count,
                row_count_match, execution_time_ms, timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            run_id, result_data['test_id'], result_data['question'],
            result_data.get('category'), result_data.get('difficulty'),
            result_data['status'], result_data.get('generated_sql'),
            json.dumps(result_data.get('expected_patterns', [])),
            json.dumps(result_data.get('patterns_matched', [])),
            json.dumps(result_data.get('patterns_missing', [])),
            1 if result_data.get('execution_success') else 0,
            result_data.get('execution_error'),
            result_data.get('row_count', 0),
            result_data.get('expected_row_count'),
            1 if result_data.get('row_count_match') else 0,
            result_data.get('execution_time_ms', 0),
            result_data.get('timestamp')
        ))


def load_evaluation_run(run_id: str) -> Optional[Dict]:
    """Load a single evaluation run with its test results."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM evaluation_runs WHERE run_id = ?', (run_id,))
        row = cursor.fetchone()
        
        if not row:
            return None
        
        run = dict(row)
        run['by_category'] = json.loads(run['by_category'] or '{}')
        run['by_difficulty'] = json.loads(run['by_difficulty'] or '{}')
        
        # Load test results
        cursor.execute('''
            SELECT * FROM test_results WHERE run_id = ? ORDER BY id
        ''', (run_id,))
        
        results = []
        for r in cursor.fetchall():
            result = dict(r)
            result['expected_patterns'] = json.loads(result['expected_patterns'] or '[]')
            result['patterns_matched'] = json.loads(result['patterns_matched'] or '[]')
            result['patterns_missing'] = json.loads(result['patterns_missing'] or '[]')
            result['execution_success'] = bool(result['execution_success'])
            result['row_count_match'] = bool(result['row_count_match'])
            results.append(result)
        
        run['test_results'] = results
        return run


def load_all_runs(limit: int = 50) -> List[Dict]:
    """Load all evaluation runs (without detailed test results)."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM evaluation_runs 
            ORDER BY created_at DESC 
            LIMIT ?
        ''', (limit,))
        
        runs = []
        for row in cursor.fetchall():
            run = dict(row)
            run['by_category'] = json.loads(run['by_category'] or '{}')
            run['by_difficulty'] = json.loads(run['by_difficulty'] or '{}')
            runs.append(run)
        
        return runs


def delete_old_runs(keep_count: int = 50) -> int:
    """Delete old evaluation runs, keeping the most recent ones."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Get run IDs to delete
        cursor.execute('''
            SELECT run_id FROM evaluation_runs 
            ORDER BY created_at DESC 
            LIMIT -1 OFFSET ?
        ''', (keep_count,))
        
        old_run_ids = [row['run_id'] for row in cursor.fetchall()]
        
        if not old_run_ids:
            return 0
        
        # Delete test results first
        placeholders = ','.join(['?' for _ in old_run_ids])
        cursor.execute(f'DELETE FROM test_results WHERE run_id IN ({placeholders})', old_run_ids)
        
        # Delete runs
        cursor.execute(f'DELETE FROM evaluation_runs WHERE run_id IN ({placeholders})', old_run_ids)
        
        return len(old_run_ids)


# ═══════════════════════════════════════════════════════════════════════════════
# STATUS OPERATIONS
# ═══════════════════════════════════════════════════════════════════════════════

def save_status(running: bool, current_run_id: Optional[str] = None, last_run_id: Optional[str] = None) -> None:
    """Save current evaluation status."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE evaluation_status SET
                running = ?,
                current_run_id = COALESCE(?, current_run_id),
                last_run_id = COALESCE(?, last_run_id),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
        ''', (1 if running else 0, current_run_id, last_run_id))


def load_status() -> Dict:
    """Load current evaluation status."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM evaluation_status WHERE id = 1')
        row = cursor.fetchone()
        
        if not row:
            return {"running": False}
        
        return {
            "running": bool(row['running']),
            "current_run_id": row['current_run_id'],
            "last_run_id": row['last_run_id']
        }


# Initialize on import
init_evaluation_db()
