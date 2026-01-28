"""
Real Evaluation System - Actual test execution with detailed results.

NO MOCKS - Real SQL generation and verification!
All results stored in SQLite database (not JSON files).
"""

import json
import logging
import time
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Callable, Tuple, Any
from dataclasses import dataclass, asdict, field
from threading import Thread, Event
from enum import Enum

from app.database.evaluation_store import (
    save_evaluation_run as db_save_run,
    save_test_result as db_save_test,
    load_evaluation_run as db_load_run,
    load_all_runs as db_load_all_runs,
    save_status as db_save_status,
    load_status as db_load_status,
    delete_old_runs
)

logger = logging.getLogger(__name__)

# Test cases file (this stays as JSON - it's configuration, not generated data)
TESTS_FILE = Path(__file__).parent / "test_cases.json"


class TestStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"


@dataclass
class TestResult:
    """Result of a single test."""
    test_id: str
    question: str
    category: str
    difficulty: str
    status: TestStatus
    generated_sql: Optional[str]
    expected_patterns: List[str]
    patterns_matched: List[str]
    patterns_missing: List[str]
    execution_success: bool
    execution_error: Optional[str]
    row_count: int
    expected_row_count: Optional[int]
    row_count_match: bool
    execution_time_ms: int
    timestamp: str


@dataclass
class EvaluationRun:
    """Complete evaluation run."""
    run_id: str
    model_name: str
    model_key: str
    started_at: str
    completed_at: Optional[str]
    status: str  # "running", "completed", "cancelled", "error"
    total_tests: int
    completed_tests: int
    passed_tests: int
    failed_tests: int
    error_tests: int
    
    # Metrics
    accuracy: float
    sql_precision: float  # How many SQL patterns matched
    execution_rate: float  # How many SQLs executed successfully
    avg_time_ms: float
    
    # Results by category
    by_category: Dict[str, Dict[str, Any]]
    by_difficulty: Dict[str, Dict[str, Any]]
    
    # Individual test results
    test_results: List[TestResult] = field(default_factory=list)
    
    # Error if any
    error: Optional[str] = None


def load_test_cases() -> List[Dict]:
    """Load test cases from JSON file (configuration, not generated data)."""
    if not TESTS_FILE.exists():
        logger.error(f"Test cases file not found: {TESTS_FILE}")
        return []
    
    with open(TESTS_FILE, 'r') as f:
        data = json.load(f)
    
    return data.get("test_cases", [])


def save_evaluation_run(run: EvaluationRun):
    """Save evaluation run to database."""
    # Convert dataclass to dict, handling nested dataclasses
    run_dict = asdict(run)
    
    # Convert TestResult dataclasses to dicts and handle status enum
    test_results = run_dict.pop('test_results', [])
    for result in test_results:
        if isinstance(result.get('status'), TestStatus):
            result['status'] = result['status'].value
    
    # Convert status enum if needed
    if isinstance(run_dict.get('status'), TestStatus):
        run_dict['status'] = run_dict['status'].value
    
    # Save run to database
    db_save_run(run_dict)
    
    # Save individual test results
    for result in test_results:
        if isinstance(result.get('status'), TestStatus):
            result['status'] = result['status'].value
        db_save_test(run.run_id, result)
    
    # Clean up old runs (keep last 50)
    delete_old_runs(50)


def load_all_runs() -> List[Dict]:
    """Load all evaluation runs from database."""
    return db_load_all_runs(limit=50)


def save_status(status: Dict):
    """Save current evaluation status to database."""
    running = status.get('running', False)
    current_run_id = status.get('run_id') or status.get('current_run_id')
    last_run_id = status.get('last_run_id')
    db_save_status(running, current_run_id, last_run_id)


def load_status() -> Dict:
    """Load current evaluation status from database."""
    return db_load_status()


class RealEvaluator:
    """
    Real evaluation system - actually runs queries and verifies results.
    """
    
    _instance = None
    _lock = None
    
    def __init__(self):
        self._current_run: Optional[EvaluationRun] = None
        self._thread: Optional[Thread] = None
        self._cancel_event = Event()
    
    @classmethod
    def get_instance(cls) -> 'RealEvaluator':
        if cls._instance is None:
            cls._instance = RealEvaluator()
        return cls._instance
    
    def is_running(self) -> bool:
        """Check if evaluation is running."""
        return self._current_run is not None and self._current_run.status == "running"
    
    def get_current_run(self) -> Optional[EvaluationRun]:
        """Get current evaluation run."""
        return self._current_run
    
    def get_status(self) -> Dict:
        """Get detailed current status."""
        if not self._current_run:
            status = load_status()
            return status
        
        run = self._current_run
        
        # Get last test result if available
        last_test = None
        if run.test_results:
            from dataclasses import asdict
            last_test = asdict(run.test_results[-1])
        
        return {
            "running": run.status == "running",
            "run_id": run.run_id,
            "model_name": run.model_name,
            "model_key": run.model_key,
            "progress": f"{run.completed_tests}/{run.total_tests}",
            "completed_tests": run.completed_tests,
            "total_tests": run.total_tests,
            "passed": run.passed_tests,
            "failed": run.failed_tests,
            "errors": run.error_tests,
            "accuracy": run.accuracy,
            "sql_precision": run.sql_precision,
            "execution_rate": run.execution_rate,
            "avg_time_ms": run.avg_time_ms,
            "started_at": run.started_at,
            "completed_at": run.completed_at,
            "status": run.status,
            "current_test": last_test,
            "by_category": run.by_category,
            "by_difficulty": run.by_difficulty,
            "error": run.error
        }
    
    def start_evaluation(
        self,
        query_func: Callable[[str], Tuple[Optional[str], Optional[List], Optional[str]]],
        model_name: str,
        model_key: str,
        test_ids: Optional[List[str]] = None,
        categories: Optional[List[str]] = None,
        difficulties: Optional[List[str]] = None,
        max_tests: Optional[int] = None
    ) -> str:
        """
        Start a new evaluation run.
        
        Args:
            query_func: Function that takes a question and returns (sql, results, error)
            model_name: Display name of the model
            model_key: Internal key of the model
            test_ids: Optional specific test IDs to run
            categories: Optional filter by categories
            difficulties: Optional filter by difficulties
            max_tests: Optional max number of tests
            
        Returns:
            run_id of the new evaluation
        """
        if self.is_running():
            raise RuntimeError("Evaluation already in progress")
        
        # Load and filter test cases
        all_tests = load_test_cases()
        
        if test_ids:
            all_tests = [t for t in all_tests if t["id"] in test_ids]
        if categories:
            all_tests = [t for t in all_tests if t.get("category") in categories]
        if difficulties:
            all_tests = [t for t in all_tests if t.get("difficulty") in difficulties]
        if max_tests:
            all_tests = all_tests[:max_tests]
        
        if not all_tests:
            raise ValueError("No test cases match the criteria")
        
        # Create new run
        run_id = f"eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{model_key}"
        
        self._current_run = EvaluationRun(
            run_id=run_id,
            model_name=model_name,
            model_key=model_key,
            started_at=datetime.now().isoformat(),
            completed_at=None,
            status="running",
            total_tests=len(all_tests),
            completed_tests=0,
            passed_tests=0,
            failed_tests=0,
            error_tests=0,
            accuracy=0,
            sql_precision=0,
            execution_rate=0,
            avg_time_ms=0,
            by_category={},
            by_difficulty={},
            test_results=[]
        )
        
        self._cancel_event.clear()
        
        # Start evaluation thread
        self._thread = Thread(
            target=self._run_evaluation,
            args=(query_func, all_tests),
            daemon=True
        )
        self._thread.start()
        
        return run_id
    
    def cancel(self):
        """Cancel current evaluation."""
        self._cancel_event.set()
        if self._current_run:
            self._current_run.status = "cancelled"
            save_evaluation_run(self._current_run)
    
    def _run_evaluation(
        self,
        query_func: Callable,
        test_cases: List[Dict]
    ):
        """Run evaluation in background thread."""
        run = self._current_run
        total_time = 0
        total_patterns = 0
        matched_patterns = 0
        successful_executions = 0
        
        logger.info(f"Starting evaluation with {len(test_cases)} tests for model {run.model_name}")
        
        try:
            for i, test in enumerate(test_cases):
                if self._cancel_event.is_set():
                    logger.info("Evaluation cancelled by user")
                    break
                
                logger.info(f"Running test {i+1}/{len(test_cases)}: {test['id']} - {test['question'][:50]}...")
                
                # Run single test
                result = self._run_single_test(query_func, test)
                run.test_results.append(result)
                
                logger.info(f"Test {test['id']} completed: {result.status.value} in {result.execution_time_ms}ms")
                run.completed_tests += 1
                
                # Update counters
                if result.status == TestStatus.PASSED:
                    run.passed_tests += 1
                elif result.status == TestStatus.FAILED:
                    run.failed_tests += 1
                else:
                    run.error_tests += 1
                
                total_time += result.execution_time_ms
                total_patterns += len(result.expected_patterns)
                matched_patterns += len(result.patterns_matched)
                if result.execution_success:
                    successful_executions += 1
                
                # Update metrics
                run.accuracy = run.passed_tests / run.completed_tests if run.completed_tests > 0 else 0
                run.sql_precision = matched_patterns / total_patterns if total_patterns > 0 else 0
                run.execution_rate = successful_executions / run.completed_tests if run.completed_tests > 0 else 0
                run.avg_time_ms = total_time / run.completed_tests if run.completed_tests > 0 else 0
                
                # Update category/difficulty stats
                self._update_category_stats(run, result)
                
                # Save progress
                save_status(self.get_status())
                save_evaluation_run(run)
            
            # Complete
            run.status = "completed" if not self._cancel_event.is_set() else "cancelled"
            run.completed_at = datetime.now().isoformat()
            
        except Exception as e:
            logger.error(f"Evaluation error: {e}")
            run.status = "error"
            run.error = str(e)
        
        finally:
            save_evaluation_run(run)
            save_status({"running": False, "last_run_id": run.run_id})
    
    def _run_single_test(self, query_func: Callable, test: Dict) -> TestResult:
        """Run a single test case."""
        test_id = test["id"]
        question = test["question"]
        expected_patterns = test.get("expected_sql_patterns", [])
        expected_row_count = test.get("expected_row_count")
        
        start_time = time.time()
        
        try:
            # Call the query function
            sql, results, error = query_func(question)
            
            execution_time = int((time.time() - start_time) * 1000)
            
            # Check SQL patterns
            patterns_matched = []
            patterns_missing = []
            
            if sql:
                sql_upper = sql.upper()
                for pattern in expected_patterns:
                    if pattern.upper() in sql_upper:
                        patterns_matched.append(pattern)
                    else:
                        patterns_missing.append(pattern)
            else:
                patterns_missing = expected_patterns
            
            # Check execution
            execution_success = error is None and results is not None
            row_count = len(results) if results else 0
            row_count_match = True
            if expected_row_count is not None:
                row_count_match = row_count == expected_row_count
            
            # Determine status
            if error:
                status = TestStatus.ERROR
            elif not sql:
                status = TestStatus.FAILED
            elif patterns_missing:
                # Partial match - still might be correct
                if execution_success and row_count_match:
                    status = TestStatus.PASSED  # SQL works, just different approach
                else:
                    status = TestStatus.FAILED
            elif not execution_success:
                status = TestStatus.FAILED
            elif not row_count_match:
                status = TestStatus.FAILED
            else:
                status = TestStatus.PASSED
            
            return TestResult(
                test_id=test_id,
                question=question,
                category=test.get("category", "unknown"),
                difficulty=test.get("difficulty", "unknown"),
                status=status,
                generated_sql=sql,
                expected_patterns=expected_patterns,
                patterns_matched=patterns_matched,
                patterns_missing=patterns_missing,
                execution_success=execution_success,
                execution_error=error,
                row_count=row_count,
                expected_row_count=expected_row_count,
                row_count_match=row_count_match,
                execution_time_ms=execution_time,
                timestamp=datetime.now().isoformat()
            )
            
        except Exception as e:
            execution_time = int((time.time() - start_time) * 1000)
            return TestResult(
                test_id=test_id,
                question=question,
                category=test.get("category", "unknown"),
                difficulty=test.get("difficulty", "unknown"),
                status=TestStatus.ERROR,
                generated_sql=None,
                expected_patterns=expected_patterns,
                patterns_matched=[],
                patterns_missing=expected_patterns,
                execution_success=False,
                execution_error=str(e),
                row_count=0,
                expected_row_count=expected_row_count,
                row_count_match=False,
                execution_time_ms=execution_time,
                timestamp=datetime.now().isoformat()
            )
    
    def _update_category_stats(self, run: EvaluationRun, result: TestResult):
        """Update category and difficulty statistics."""
        # Category stats
        cat = result.category
        if cat not in run.by_category:
            run.by_category[cat] = {"total": 0, "passed": 0, "failed": 0, "errors": 0}
        run.by_category[cat]["total"] += 1
        if result.status == TestStatus.PASSED:
            run.by_category[cat]["passed"] += 1
        elif result.status == TestStatus.FAILED:
            run.by_category[cat]["failed"] += 1
        else:
            run.by_category[cat]["errors"] += 1
        run.by_category[cat]["accuracy"] = run.by_category[cat]["passed"] / run.by_category[cat]["total"]
        
        # Difficulty stats
        diff = result.difficulty
        if diff not in run.by_difficulty:
            run.by_difficulty[diff] = {"total": 0, "passed": 0, "failed": 0, "errors": 0}
        run.by_difficulty[diff]["total"] += 1
        if result.status == TestStatus.PASSED:
            run.by_difficulty[diff]["passed"] += 1
        elif result.status == TestStatus.FAILED:
            run.by_difficulty[diff]["failed"] += 1
        else:
            run.by_difficulty[diff]["errors"] += 1
        run.by_difficulty[diff]["accuracy"] = run.by_difficulty[diff]["passed"] / run.by_difficulty[diff]["total"]


# Singleton
real_evaluator = RealEvaluator.get_instance()
