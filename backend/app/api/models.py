"""
Pydantic models for API request/response validation.
"""

from pydantic import BaseModel, Field
from typing import Optional, Any, Dict, List


# ═══════════════════════════════════════════════════════════════════════════════
# REQUEST MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class QueryRequest(BaseModel):
    """Request model for natural language query."""
    
    query: str = Field(
        ...,
        description="Natural language query",
        min_length=3,
        max_length=1000,
        examples=["What is the most bought product on Fridays?"]
    )
    include_sql: bool = Field(
        default=True,
        description="Include generated SQL in response"
    )
    natural_response: bool = Field(
        default=True,
        description="Include natural language response"
    )
    conversation_id: Optional[int] = Field(
        default=None,
        description="Conversation/session id to append messages into (chat history grouping)"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# RESPONSE MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class QueryResponse(BaseModel):
    """Response model for query results."""
    
    success: bool = Field(..., description="Whether the query was successful")
    sql: Optional[str] = Field(None, description="Generated SQL query")
    results: List[Dict[str, Any]] = Field(default_factory=list, description="Query results")
    natural_response: Optional[str] = Field(None, description="Natural language response")
    row_count: int = Field(default=0, description="Number of rows returned")
    execution_time_ms: int = Field(default=0, description="Execution time in milliseconds")
    error: Optional[str] = Field(None, description="Error message if failed")
    query_type: str = Field(default="database", description="Type of query: database, conversation, off_topic")
    conversation_id: Optional[int] = Field(default=None, description="Conversation id used for this query")


class SchemaResponse(BaseModel):
    """Response model for database schema."""
    
    tables: List[Dict[str, Any]] = Field(..., description="List of tables with schema info")


class HealthResponse(BaseModel):
    """Response model for health check."""
    
    status: str = Field(..., description="Health status")
    database: str = Field(..., description="Database status")
    model: str = Field(..., description="Model status")
    model_info: Optional[Dict[str, Any]] = Field(None, description="Model information")


class ModelInfoResponse(BaseModel):
    """Response model for model information."""
    
    model_name: Optional[str] = Field(None, description="Active model name")
    compression: Optional[str] = Field(None, description="Compression type")
    initialized: bool = Field(..., description="Whether model is initialized")
    device: str = Field(..., description="Device (cpu/cuda)")
    cuda_available: bool = Field(..., description="Whether CUDA is available")
