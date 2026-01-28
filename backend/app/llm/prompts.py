"""
Prompt Templates for Text-to-SQL and Result-to-Natural Language.
Optimized for SQLCoder and similar code-focused models.
"""

from typing import Dict, List

# ═══════════════════════════════════════════════════════════════════════════════
# TEXT-TO-SQL PROMPT
# Designed for SQLCoder and code-focused LLMs
# ═══════════════════════════════════════════════════════════════════════════════

TEXT_TO_SQL_PROMPT = '''### Task
Generate a SQL query to answer [QUESTION]{question}[/QUESTION]

### Database Schema
The query will run on a database with the following schema:
{schema}

### Sample Data
{sample_data}

### Important Rules
1. Output ONLY the SQL query, no explanations or markdown
2. Use SQLite syntax
3. For "most bought" or "best selling": use SUM(quantity)
4. For "most revenue" or "highest sales": use SUM(total)
5. Always include GROUP BY when using aggregations
6. Use ORDER BY DESC for "most/best/highest" queries
7. Add LIMIT 10 for top-N queries unless specified otherwise
8. week_day is case-sensitive: Monday, Tuesday, Wednesday, Thursday, Friday, Saturday, Sunday
9. Prices are in cents (divide by 100 for display if needed)

### Answer
Given the database schema, here is the SQL query that answers [QUESTION]{question}[/QUESTION]
[SQL]
'''

# ═══════════════════════════════════════════════════════════════════════════════
# RESULT-TO-NATURAL-LANGUAGE PROMPT
# Converts SQL results to human-readable answers
# ═══════════════════════════════════════════════════════════════════════════════

RESULT_TO_NL_PROMPT = '''### Task
Convert SQL results into a clear, concise answer.

### Question: {question}

### Data:
{result}

### Rules
1. Answer in 1-2 sentences MAX
2. Lead with the key finding (name, number)
3. Format numbers: use commas (1,234) and units
4. For money: show as currency with 2 decimal places
5. If multiple results: mention top 1-3 only
6. NO repetition, NO filler words
7. Be direct and confident

### Answer:
'''


# ═══════════════════════════════════════════════════════════════════════════════
# SMART INSIGHT GENERATOR
# Generates additional insights from query results
# ═══════════════════════════════════════════════════════════════════════════════

def generate_smart_response(question: str, results: List[Dict], sql: str) -> str:
    """
    Generate a smart, concise response without LLM.
    Uses pattern matching and data analysis.
    Shows ALL results when user asks for a specific number (e.g., "top 5").
    """
    import re
    
    def _infer_subject_from_sql(sql_text: str) -> str:
        """
        Infer the "entity" being returned from SQL, without guessing from user phrasing.
        Uses selected columns / FROM table hints.
        """
        if not sql_text:
            return "record"
        sql_upper = sql_text.upper()
        if "PRODUCT_NAME" in sql_upper:
            return "product"
        if "WAITER" in sql_upper:
            return "waiter"
        if "TICKET_NUMBER" in sql_upper:
            return "ticket"
        return "record"
    
    def _extract_requested_count(q: str) -> int:
        """Extract the number of items requested (e.g., 'top 5' -> 5)"""
        patterns = [
            r'\btop\s+(\d+)\b',
            r'\b(\d+)\s+(?:best|top|highest|lowest|most|least)\b',
            r'\bfirst\s+(\d+)\b',
            r'\blast\s+(\d+)\b',
        ]
        for pattern in patterns:
            match = re.search(pattern, q.lower())
            if match:
                return int(match.group(1))
        return 0  # No specific count requested

    if not results:
        subject = _infer_subject_from_sql(sql or "")
        if subject == "record":
            return "I ran the query and it returned **0 rows** — there are **no matches in this dataset** for that filter."
        return f"I ran the query and it returned **0 rows** — **no {subject}s in this dataset** match that condition."

    first_row = results[0]
    columns = list(first_row.keys())
    
    # Determine how many items the user requested
    requested_count = _extract_requested_count(question)
    
    def fmt_num(val):
        if isinstance(val, (int, float)):
            if val >= 1000:
                return f"{val:,.0f}"
            return str(val)
        return str(val)
    
    def fmt_money(val):
        """Format monetary value as currency (data is already in full units, not cents)"""
        if isinstance(val, (int, float)):
            return f"${val:,.2f}"
        return str(val)
    
    # Single result queries (aggregations)
    if len(results) == 1:
        row = results[0]
        
        # COUNT query
        if any(c.lower() in ['count', 'cnt', 'total_count'] for c in columns):
            count_col = next((c for c in columns if c.lower() in ['count', 'cnt', 'total_count']), columns[-1])
            return f"Total: **{fmt_num(row[count_col])}**"
        
        # AVG query
        if any('avg' in c.lower() or 'average' in c.lower() for c in columns):
            avg_col = next((c for c in columns if 'avg' in c.lower()), columns[-1])
            val = row[avg_col]
            if 'price' in avg_col.lower() or 'total' in avg_col.lower():
                return f"Average: **{fmt_money(val)}**"
            return f"Average: **{fmt_num(val)}**"
        
        # SUM query
        if any('sum' in c.lower() or 'total' in c.lower() for c in columns):
            sum_col = next((c for c in columns if 'sum' in c.lower() or 'total' == c.lower()), columns[-1])
            val = row[sum_col]
            if 'price' in sum_col.lower() or 'revenue' in sum_col.lower() or 'total' in sum_col.lower():
                return f"Total: **{fmt_money(val)}**"
            return f"Total: **{fmt_num(val)}**"
    
    # Determine label and value columns
    label_candidates = [c for c in columns if any(k in c.lower() for k in ["name", "product", "waiter", "day"])]
    name_col = label_candidates[0] if label_candidates else columns[0]
    value_col = columns[-1] if len(columns) > 1 else columns[0]
    is_money = any(k in value_col.lower() for k in ["price", "revenue", "total", "amount"])
    
    # Show ALL results if user asked for a specific number and we have that many (or fewer)
    num_results = len(results)
    show_count = num_results if (requested_count > 0 and num_results <= 10) else min(num_results, 5)
    
    # Format helper
    def format_item(i: int, row: Dict) -> str:
        name = row.get(name_col, list(row.values())[0])
        val = row.get(value_col, list(row.values())[-1])
        if is_money and isinstance(val, (int, float)):
            return f"{i+1}. **{name}** — {fmt_money(val)}"
        return f"{i+1}. **{name}** — {fmt_num(val)}"
    
    # Single result that's not an aggregation
    if num_results == 1:
        row = results[0]
        name = row.get(name_col, list(row.values())[0])
        val = row.get(value_col, list(row.values())[-1])
        if is_money and isinstance(val, (int, float)):
            return f"**{name}** with {fmt_money(val)}."
        if isinstance(val, (int, float)):
            return f"**{name}** with {fmt_num(val)}."
        return f"**{name}**"
    
    # Multiple results - show them all or summarize
    items = [format_item(i, row) for i, row in enumerate(results[:show_count])]
    header = f"Here are the top {show_count} results:" if num_results > 1 else "Result:"
    
    # If we're not showing all results, note that
    if num_results > show_count:
        footer = f"\n\n*Showing {show_count} of {num_results} results. See the full table below for all data.*"
    else:
        footer = ""
    
    return f"{header}\n" + "\n".join(items) + footer


def build_text_to_sql_prompt(question: str, schema: str, sample_data: str) -> str:
    """
    Build a text-to-SQL prompt with the question, schema, and sample data.
    
    Args:
        question: Natural language question from user
        schema: Database schema as CREATE TABLE statement
        sample_data: Sample data as markdown table
        
    Returns:
        Formatted prompt string
    """
    return TEXT_TO_SQL_PROMPT.format(
        question=question,
        schema=schema,
        sample_data=sample_data
    )


def build_result_to_nl_prompt(question: str, sql: str, result: str) -> str:
    """
    Build a result-to-natural-language prompt.
    
    Args:
        question: Original user question
        sql: Generated SQL query
        result: Query results as formatted string
        
    Returns:
        Formatted prompt string
    """
    return RESULT_TO_NL_PROMPT.format(
        question=question,
        sql=sql,
        result=result
    )


def format_results_for_prompt(results: List[Dict], max_rows: int = 10) -> str:
    """
    Format query results for inclusion in a prompt.
    
    Args:
        results: List of dictionaries from query execution
        max_rows: Maximum rows to include
        
    Returns:
        Formatted string representation of results
    """
    if not results:
        return "No results found."
    
    # Limit rows
    display_results = results[:max_rows]
    
    # Get column names from first row
    columns = list(display_results[0].keys())
    
    # Build markdown table
    lines = []
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    
    for row in display_results:
        values = [str(row.get(col, ""))[:50] for col in columns]  # Truncate long values
        lines.append("| " + " | ".join(values) + " |")
    
    if len(results) > max_rows:
        lines.append(f"\n... and {len(results) - max_rows} more rows")
    
    return "\n".join(lines)
