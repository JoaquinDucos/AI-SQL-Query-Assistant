"""
Text-to-SQL Evaluation Framework.
Runs test cases and calculates precision, recall, accuracy metrics.
"""

import re
import time
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime

from app.evaluation.test_cases import TestCase, TEST_CASES

logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    """Result of a single test case."""
    test_id: str
    question: str
    passed: bool
    generated_sql: Optional[str]
    execution_time_ms: int
    error: Optional[str] = None
    sql_correct: bool = False
    result_correct: bool = False
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvaluationReport:
    """Complete evaluation report with metrics."""
    timestamp: str
    model_name: str
    total_tests: int
    passed: int
    failed: int
    
    # Metrics
    accuracy: float  # Overall pass rate
    sql_precision: float  # Correct SQL patterns / Total generated
    execution_success_rate: float  # Successfully executed / Total
    
    # By category
    by_category: Dict[str, Dict[str, float]] = field(default_factory=dict)
    
    # By difficulty
    by_difficulty: Dict[str, Dict[str, float]] = field(default_factory=dict)
    
    # Individual results
    results: List[TestResult] = field(default_factory=list)
    
    # Average execution time
    avg_execution_time_ms: float = 0.0


class Evaluator:
    """
    Evaluates text-to-SQL model performance.
    """
    
    def __init__(self, query_func, model_name: str = "unknown"):
        """
        Initialize evaluator.
        
        Args:
            query_func: Function that takes a question and returns (sql, results, error)
            model_name: Name of the model being evaluated
        """
        self.query_func = query_func
        self.model_name = model_name
    
    def run_single_test(self, test_case: TestCase) -> TestResult:
        """
        Run a single test case.
        
        Args:
            test_case: The test case to run
            
        Returns:
            TestResult with pass/fail and details
        """
        start_time = time.time()
        
        try:
            # Execute the query
            sql, results, error = self.query_func(test_case.question)
            
            execution_time = int((time.time() - start_time) * 1000)
            
            if error:
                return TestResult(
                    test_id=test_case.id,
                    question=test_case.question,
                    passed=False,
                    generated_sql=sql,
                    execution_time_ms=execution_time,
                    error=error,
                    sql_correct=False,
                    result_correct=False
                )
            
            # Validate SQL patterns
            sql_correct = self._validate_sql_patterns(sql, test_case)
            
            # Validate results
            result_correct = self._validate_results(results, test_case)
            
            # Overall pass: both SQL structure and results are correct
            passed = sql_correct and result_correct
            
            return TestResult(
                test_id=test_case.id,
                question=test_case.question,
                passed=passed,
                generated_sql=sql,
                execution_time_ms=execution_time,
                sql_correct=sql_correct,
                result_correct=result_correct,
                details={
                    "row_count": len(results) if results else 0,
                    "expected_patterns": test_case.expected_sql_contains,
                    "missing_patterns": self._get_missing_patterns(sql, test_case.expected_sql_contains)
                }
            )
            
        except Exception as e:
            execution_time = int((time.time() - start_time) * 1000)
            return TestResult(
                test_id=test_case.id,
                question=test_case.question,
                passed=False,
                generated_sql=None,
                execution_time_ms=execution_time,
                error=str(e)
            )
    
    def _validate_sql_patterns(self, sql: str, test_case: TestCase) -> bool:
        """Check if SQL contains expected patterns."""
        if not sql:
            return False
        
        sql_upper = sql.upper()
        
        # Check required patterns
        for pattern in test_case.expected_sql_contains:
            if pattern.upper() not in sql_upper:
                return False
        
        # Check forbidden patterns
        if test_case.expected_sql_not_contains:
            for pattern in test_case.expected_sql_not_contains:
                if pattern.upper() in sql_upper:
                    return False
        
        return True
    
    def _validate_results(self, results: List[Dict], test_case: TestCase) -> bool:
        """Validate query results against expected values."""
        if results is None:
            return False
        
        # Check row count if specified
        if test_case.expected_row_count is not None:
            if len(results) != test_case.expected_row_count:
                return False
        
        # Check first value if specified
        if test_case.expected_first_value is not None and results:
            first_values = list(results[0].values())
            if test_case.expected_first_value not in first_values:
                return False
        
        # Run custom validator if provided
        if test_case.result_validator:
            try:
                if not test_case.result_validator(results):
                    return False
            except Exception:
                return False
        
        return True
    
    def _get_missing_patterns(self, sql: str, patterns: List[str]) -> List[str]:
        """Get list of patterns not found in SQL."""
        if not sql:
            return patterns
        
        sql_upper = sql.upper()
        return [p for p in patterns if p.upper() not in sql_upper]
    
    def run_evaluation(self, test_cases: List[TestCase] = None) -> EvaluationReport:
        """
        Run full evaluation on all test cases.
        
        Args:
            test_cases: Optional list of specific test cases. Uses all if None.
            
        Returns:
            EvaluationReport with all metrics
        """
        if test_cases is None:
            test_cases = TEST_CASES
        
        results: List[TestResult] = []
        total_time = 0
        
        logger.info(f"Starting evaluation with {len(test_cases)} test cases...")
        
        for i, tc in enumerate(test_cases):
            logger.info(f"Running test {i+1}/{len(test_cases)}: {tc.id}")
            result = self.run_single_test(tc)
            results.append(result)
            total_time += result.execution_time_ms
            
            status = "PASS" if result.passed else "FAIL"
            logger.info(f"  {status} ({result.execution_time_ms}ms)")
        
        # Calculate metrics
        passed = sum(1 for r in results if r.passed)
        failed = len(results) - passed
        sql_correct = sum(1 for r in results if r.sql_correct)
        executed = sum(1 for r in results if r.generated_sql and not r.error)
        
        accuracy = passed / len(results) if results else 0
        sql_precision = sql_correct / len(results) if results else 0
        execution_rate = executed / len(results) if results else 0
        
        # Group by category
        by_category = {}
        for tc in test_cases:
            cat_results = [r for r in results if any(t.id == r.test_id and t.category == tc.category for t in test_cases)]
            if tc.category not in by_category:
                cat_passed = sum(1 for r in cat_results if r.passed)
                by_category[tc.category] = {
                    "total": len(cat_results),
                    "passed": cat_passed,
                    "accuracy": cat_passed / len(cat_results) if cat_results else 0
                }
        
        # Group by difficulty
        by_difficulty = {}
        for diff in ["easy", "medium", "hard"]:
            diff_cases = [tc for tc in test_cases if tc.difficulty == diff]
            diff_results = [r for r in results if r.test_id in [tc.id for tc in diff_cases]]
            if diff_results:
                diff_passed = sum(1 for r in diff_results if r.passed)
                by_difficulty[diff] = {
                    "total": len(diff_results),
                    "passed": diff_passed,
                    "accuracy": diff_passed / len(diff_results)
                }
        
        return EvaluationReport(
            timestamp=datetime.now().isoformat(),
            model_name=self.model_name,
            total_tests=len(results),
            passed=passed,
            failed=failed,
            accuracy=accuracy,
            sql_precision=sql_precision,
            execution_success_rate=execution_rate,
            by_category=by_category,
            by_difficulty=by_difficulty,
            results=results,
            avg_execution_time_ms=total_time / len(results) if results else 0
        )
    
    def print_report(self, report: EvaluationReport):
        """Print a formatted evaluation report."""
        print("\n" + "=" * 70)
        print(f"EVALUATION REPORT - {report.model_name}")
        print(f"Timestamp: {report.timestamp}")
        print("=" * 70)
        
        print(f"\n📊 OVERALL METRICS")
        print(f"  Total Tests: {report.total_tests}")
        print(f"  Passed: {report.passed} ({report.accuracy:.1%})")
        print(f"  Failed: {report.failed}")
        print(f"  SQL Precision: {report.sql_precision:.1%}")
        print(f"  Execution Success: {report.execution_success_rate:.1%}")
        print(f"  Avg Time: {report.avg_execution_time_ms:.0f}ms")
        
        print(f"\n📁 BY CATEGORY")
        for cat, stats in report.by_category.items():
            print(f"  {cat}: {stats['passed']}/{stats['total']} ({stats['accuracy']:.1%})")
        
        print(f"\n🎯 BY DIFFICULTY")
        for diff, stats in report.by_difficulty.items():
            print(f"  {diff}: {stats['passed']}/{stats['total']} ({stats['accuracy']:.1%})")
        
        print(f"\n❌ FAILED TESTS")
        for result in report.results:
            if not result.passed:
                print(f"  [{result.test_id}] {result.question[:50]}...")
                if result.error:
                    print(f"    Error: {result.error}")
                elif result.details.get("missing_patterns"):
                    print(f"    Missing: {result.details['missing_patterns']}")
        
        print("\n" + "=" * 70)
