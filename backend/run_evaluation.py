#!/usr/bin/env python3
"""
Run Text-to-SQL Evaluation.
Usage: python run_evaluation.py [--model MODEL_NAME] [--category CATEGORY] [--difficulty DIFFICULTY]
"""

import argparse
import json
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.config import settings
from app.database.executor import execute_sql, SQLExecutionError
from app.database.schema import get_schema_as_sql, get_sample_data_as_table
from app.llm.client import LLMClient
from app.llm.prompts import build_text_to_sql_prompt
from app.llm.parser import extract_sql, fix_common_sql_issues
from app.evaluation.evaluator import Evaluator, EvaluationReport
from app.evaluation.test_cases import (
    TEST_CASES, 
    get_test_cases_by_category, 
    get_test_cases_by_difficulty,
    get_all_categories
)


def create_query_function(llm_client):
    """Create a query function for the evaluator."""
    
    def query_func(question: str):
        """Execute a query and return (sql, results, error)."""
        schema_sql = get_schema_as_sql()
        sample_data = get_sample_data_as_table()
        
        prompt = build_text_to_sql_prompt(
            question=question,
            schema=schema_sql,
            sample_data=sample_data
        )
        
        try:
            # Generate SQL
            llm_output = llm_client.generate(
                prompt,
                max_new_tokens=settings.max_new_tokens,
                temperature=0.0
            )
            
            # Extract and fix SQL
            sql = extract_sql(llm_output)
            sql = fix_common_sql_issues(sql)
            
            # Execute
            results = execute_sql(sql)
            
            return sql, results, None
            
        except Exception as e:
            return None, None, str(e)
    
    return query_func


def main():
    parser = argparse.ArgumentParser(description="Run Text-to-SQL Evaluation")
    parser.add_argument("--model", type=str, default=None, help="Model name to use")
    parser.add_argument("--category", type=str, default=None, 
                        help=f"Filter by category: {get_all_categories()}")
    parser.add_argument("--difficulty", type=str, choices=["easy", "medium", "hard"],
                        help="Filter by difficulty")
    parser.add_argument("--output", type=str, default=None, help="Output file for JSON report")
    parser.add_argument("--quick", action="store_true", help="Run only easy tests (quick check)")
    
    args = parser.parse_args()
    
    # Override model if specified
    model_name = args.model or settings.model_name
    
    print(f"🚀 Initializing LLM: {model_name}")
    
    # Initialize LLM
    llm_client = LLMClient(
        model_name=model_name,
        fallback_model=settings.fallback_model,
        compression=settings.model_compression,
    )
    llm_client.initialize()
    
    print(f"✓ Model loaded: {llm_client.active_model}")
    
    # Create evaluator
    query_func = create_query_function(llm_client)
    evaluator = Evaluator(query_func, model_name=llm_client.active_model)
    
    # Select test cases
    if args.quick:
        test_cases = get_test_cases_by_difficulty("easy")
        print(f"📝 Running quick evaluation: {len(test_cases)} easy tests")
    elif args.category:
        test_cases = get_test_cases_by_category(args.category)
        print(f"📝 Running {args.category} tests: {len(test_cases)} tests")
    elif args.difficulty:
        test_cases = get_test_cases_by_difficulty(args.difficulty)
        print(f"📝 Running {args.difficulty} tests: {len(test_cases)} tests")
    else:
        test_cases = TEST_CASES
        print(f"📝 Running full evaluation: {len(test_cases)} tests")
    
    # Run evaluation
    report = evaluator.run_evaluation(test_cases)
    
    # Print report
    evaluator.print_report(report)
    
    # Save to file if requested
    if args.output:
        report_dict = {
            "timestamp": report.timestamp,
            "model_name": report.model_name,
            "total_tests": report.total_tests,
            "passed": report.passed,
            "failed": report.failed,
            "accuracy": report.accuracy,
            "sql_precision": report.sql_precision,
            "execution_success_rate": report.execution_success_rate,
            "avg_execution_time_ms": report.avg_execution_time_ms,
            "by_category": report.by_category,
            "by_difficulty": report.by_difficulty,
            "results": [
                {
                    "test_id": r.test_id,
                    "question": r.question,
                    "passed": r.passed,
                    "sql": r.generated_sql,
                    "time_ms": r.execution_time_ms,
                    "error": r.error
                }
                for r in report.results
            ]
        }
        
        with open(args.output, "w") as f:
            json.dump(report_dict, f, indent=2)
        print(f"\n📄 Report saved to: {args.output}")
    
    # Return exit code based on accuracy threshold
    if report.accuracy >= 0.7:
        print("\n✅ EVALUATION PASSED (≥70% accuracy)")
        return 0
    else:
        print("\n❌ EVALUATION FAILED (<70% accuracy)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
