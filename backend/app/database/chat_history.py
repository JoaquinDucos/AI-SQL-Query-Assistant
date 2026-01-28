"""
Persistent Chat History - Store conversations in SQLite.

Features:
- Store all queries and responses
- Retrieve conversation history
- No re-querying needed when viewing history
"""

import sqlite3
import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path

logger = logging.getLogger(__name__)

# Database path
CHAT_DB_PATH = Path(__file__).parent.parent.parent / "data" / "chat_history.db"


def init_chat_db():
    """Initialize the chat history database."""
    CHAT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            sql_query TEXT,
            results TEXT,
            natural_response TEXT,
            error TEXT,
            execution_time_ms INTEGER,
            query_type TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversations(id)
        )
    """)
    
    # Index for faster queries
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_messages_conversation 
        ON messages(conversation_id)
    """)
    
    conn.commit()
    conn.close()
    
    logger.info("Chat history database initialized")


def create_conversation(session_id: Optional[str] = None) -> int:
    """Create a new conversation and return its id."""
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO conversations (session_id) VALUES (?)",
        (session_id or "default",)
    )
    conversation_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return int(conversation_id)


def get_conversation_messages(conversation_id: int) -> List[Dict]:
    """Get all messages for a conversation in chronological order."""
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT 
            id,
            role,
            content,
            sql_query,
            results,
            natural_response,
            error,
            execution_time_ms,
            query_type,
            created_at
        FROM messages
        WHERE conversation_id = ?
        ORDER BY created_at ASC, id ASC
        """,
        (conversation_id,),
    )
    rows = cursor.fetchall()
    conn.close()

    messages: List[Dict] = []
    for row in rows:
        msg = dict(row)
        if msg.get("results"):
            try:
                msg["results"] = json.loads(msg["results"])
            except Exception:
                msg["results"] = None
        messages.append(msg)
    return messages


def list_conversations(limit: int = 20, session_id: Optional[str] = None) -> List[Dict]:
    """
    List conversations (one row per chat) with metadata.
    Uses last message + count so UI can show a single entry per chat.
    """
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    base = """
        SELECT
            c.id AS conversation_id,
            c.session_id,
            c.created_at AS created_at,
            COUNT(m.id) AS message_count,
            MAX(m.created_at) AS last_message_at,
            (
                SELECT m2.content
                FROM messages m2
                WHERE m2.conversation_id = c.id
                ORDER BY m2.created_at DESC, m2.id DESC
                LIMIT 1
            ) AS last_message
        FROM conversations c
        LEFT JOIN messages m ON m.conversation_id = c.id
    """

    params: List[Any] = []
    if session_id:
        base += " WHERE c.session_id = ?"
        params.append(session_id)

    base += """
        GROUP BY c.id
        ORDER BY COALESCE(last_message_at, c.created_at) DESC
        LIMIT ?
    """
    params.append(limit)

    cursor.execute(base, params)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def save_message(
    role: str,
    content: str,
    sql_query: Optional[str] = None,
    results: Optional[List[Dict]] = None,
    natural_response: Optional[str] = None,
    error: Optional[str] = None,
    execution_time_ms: Optional[int] = None,
    query_type: Optional[str] = None,
    conversation_id: Optional[int] = None,
    session_id: Optional[str] = None
) -> int:
    """
    Save a message to the database.
    
    Returns:
        The message ID
    """
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    cursor = conn.cursor()
    
    # Create conversation if needed (prefer caller to pass conversation_id for multi-turn chats)
    if conversation_id is None:
        cursor.execute(
            "INSERT INTO conversations (session_id) VALUES (?)",
            (session_id or "default",)
        )
        conversation_id = cursor.lastrowid
    
    # Serialize results to JSON
    results_json = json.dumps(results) if results else None
    
    cursor.execute("""
        INSERT INTO messages (
            conversation_id, role, content, sql_query, results, 
            natural_response, error, execution_time_ms, query_type
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        conversation_id, role, content, sql_query, results_json,
        natural_response, error, execution_time_ms, query_type
    ))
    
    message_id = cursor.lastrowid
    conn.commit()
    conn.close()
    
    return message_id


def get_history(limit: int = 50, session_id: Optional[str] = None) -> List[Dict]:
    """
    Get chat history with full message details.
    No re-querying needed!
    """
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    query = """
        SELECT 
            m.id,
            m.role,
            m.content,
            m.sql_query,
            m.results,
            m.natural_response,
            m.error,
            m.execution_time_ms,
            m.query_type,
            m.created_at
        FROM messages m
        JOIN conversations c ON m.conversation_id = c.id
    """
    
    params = []
    if session_id:
        query += " WHERE c.session_id = ?"
        params.append(session_id)
    
    query += " ORDER BY m.created_at DESC LIMIT ?"
    params.append(limit)
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    messages = []
    for row in rows:
        msg = dict(row)
        # Parse results JSON
        if msg["results"]:
            try:
                msg["results"] = json.loads(msg["results"])
            except Exception:
                msg["results"] = None
        messages.append(msg)
    
    return messages[::-1]  # Return in chronological order


def get_message_by_id(message_id: int) -> Optional[Dict]:
    """Get a specific message by ID."""
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT * FROM messages WHERE id = ?
    """, (message_id,))
    
    row = cursor.fetchone()
    conn.close()
    
    if row:
        msg = dict(row)
        if msg["results"]:
            try:
                msg["results"] = json.loads(msg["results"])
            except Exception:
                msg["results"] = None
        return msg
    
    return None


def clear_history(session_id: Optional[str] = None):
    """Clear chat history."""
    conn = sqlite3.connect(str(CHAT_DB_PATH))
    cursor = conn.cursor()
    
    if session_id:
        cursor.execute("""
            DELETE FROM messages WHERE conversation_id IN (
                SELECT id FROM conversations WHERE session_id = ?
            )
        """, (session_id,))
        cursor.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))
    else:
        cursor.execute("DELETE FROM messages")
        cursor.execute("DELETE FROM conversations")
    
    conn.commit()
    conn.close()


# Initialize on import
try:
    init_chat_db()
except Exception as e:
    logger.error(f"Failed to initialize chat DB: {e}")
