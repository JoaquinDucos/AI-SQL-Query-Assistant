"""
Async Evaluation System - Non-blocking benchmarks.

Key optimizations:
1. Background execution - don't block API
2. Cached results - reuse previous benchmarks
3. Progress tracking - see status in real-time
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, Callable
from dataclasses import dataclass, asdict
from threading import Thread
import queue

logger = logging.getLogger(__name__)

# Status tracking
EVAL_STATUS_FILE = Path(__file__).parent / "eval_status.json"
EVAL_RESULTS_FILE = Path(__file__).parent / "benchmark_results.json"


@dataclass
class EvalStatus:
    """Current evaluation status."""
    running: bool = False
    model_name: str = ""
    current_test: int = 0
    total_tests: int = 0
    started_at: str = ""
    results: Optional[Dict] = None
    error: Optional[str] = None


def get_eval_status() -> EvalStatus:
    """Get current evaluation status."""
    if not EVAL_STATUS_FILE.exists():
        return EvalStatus()
    
    try:
        with open(EVAL_STATUS_FILE, 'r') as f:
            data = json.load(f)
            return EvalStatus(**data)
    except Exception:
        return EvalStatus()


def save_eval_status(status: EvalStatus):
    """Save evaluation status."""
    with open(EVAL_STATUS_FILE, 'w') as f:
        json.dump(asdict(status), f)


def clear_eval_status():
    """Clear evaluation status (mark as not running)."""
    save_eval_status(EvalStatus())


class AsyncEvaluator:
    """
    Async evaluation that runs in background thread.
    Provides progress updates and doesn't block the API.
    """
    
    _instance = None
    _lock = asyncio.Lock() if hasattr(asyncio, 'Lock') else None
    
    def __init__(self):
        self._thread: Optional[Thread] = None
        self._cancel_flag = False
    
    @classmethod
    def get_instance(cls) -> 'AsyncEvaluator':
        """Singleton instance."""
        if cls._instance is None:
            cls._instance = AsyncEvaluator()
        return cls._instance
    
    def is_running(self) -> bool:
        """Check if evaluation is running."""
        status = get_eval_status()
        return status.running
    
    def start_evaluation(
        self,
        query_func: Callable,
        model_name: str,
        test_cases: list,
        max_tests: int = 5
    ):
        """
        Start background evaluation.
        
        Args:
            query_func: Function to test (question -> sql, results, error)
            model_name: Name of model being tested
            test_cases: List of test cases
            max_tests: Max tests to run
        """
        if self.is_running():
            raise RuntimeError("Evaluation already in progress")
        
        self._cancel_flag = False
        
        # Start in background thread
        self._thread = Thread(
            target=self._run_evaluation,
            args=(query_func, model_name, test_cases[:max_tests]),
            daemon=True
        )
        self._thread.start()
    
    def cancel(self):
        """Cancel running evaluation."""
        self._cancel_flag = True
    
    def _run_evaluation(
        self,
        query_func: Callable,
        model_name: str,
        test_cases: list
    ):
        """Run evaluation in background thread."""
        status = EvalStatus(
            running=True,
            model_name=model_name,
            total_tests=len(test_cases),
            started_at=datetime.now().isoformat()
        )
        save_eval_status(status)
        
        results = []
        total_time = 0
        
        try:
            for i, test in enumerate(test_cases):
                if self._cancel_flag:
                    status.error = "Cancelled by user"
                    break
                
                # Update progress
                status.current_test = i + 1
                save_eval_status(status)
                
                start = time.time()
                
                try:
                    sql, query_results, error = query_func(test["question"])
                    elapsed = int((time.time() - start) * 1000)
                    total_time += elapsed
                    
                    # Check SQL patterns
                    sql_ok = self._check_sql_patterns(sql, test.get("expected_sql_patterns", []))
                    
                    # Check row count
                    rows_ok = True
                    if "expected_row_count" in test and query_results:
                        rows_ok = len(query_results) == test["expected_row_count"]
                    
                    passed = sql_ok and rows_ok and not error
                    
                    results.append({
                        "test_id": test["id"],
                        "passed": passed,
                        "sql_ok": sql_ok,
                        "time_ms": elapsed,
                        "category": test.get("category", "unknown"),
                        "difficulty": test.get("difficulty", "unknown")
                    })
                    
                except Exception as e:
                    elapsed = int((time.time() - start) * 1000)
                    total_time += elapsed
                    results.append({
                        "test_id": test["id"],
                        "passed": False,
                        "sql_ok": False,
                        "time_ms": elapsed,
                        "error": str(e),
                        "category": test.get("category", "unknown"),
                        "difficulty": test.get("difficulty", "unknown")
                    })
            
            # Calculate final metrics
            passed = sum(1 for r in results if r["passed"])
            sql_correct = sum(1 for r in results if r.get("sql_ok", False))
            
            final_result = {
                "model_name": model_name,
                "timestamp": datetime.now().isoformat(),
                "total_tests": len(results),
                "passed": passed,
                "failed": len(results) - passed,
                "accuracy": passed / len(results) if results else 0,
                "sql_precision": sql_correct / len(results) if results else 0,
                "avg_time_ms": total_time / len(results) if results else 0,
                "by_category": self._group_by(results, "category"),
                "by_difficulty": self._group_by(results, "difficulty")
            }
            
            # Save to benchmarks file
            self._save_benchmark(final_result)
            
            status.results = final_result
            
        except Exception as e:
            logger.error(f"Evaluation failed: {e}")
            status.error = str(e)
        
        finally:
            status.running = False
            save_eval_status(status)
    
    def _check_sql_patterns(self, sql: str, patterns: list) -> bool:
        """Check if SQL contains expected patterns."""
        if not sql:
            return False
        sql_upper = sql.upper()
        return all(p.upper() in sql_upper for p in patterns)
    
    def _group_by(self, results: list, key: str) -> Dict:
        """Group results by key and calculate metrics."""
        groups = {}
        for r in results:
            g = r.get(key, "unknown")
            if g not in groups:
                groups[g] = {"total": 0, "passed": 0}
            groups[g]["total"] += 1
            if r["passed"]:
                groups[g]["passed"] += 1
        
        for g in groups:
            groups[g]["accuracy"] = groups[g]["passed"] / groups[g]["total"]
        
        return groups
    
    def _save_benchmark(self, result: Dict):
        """Append benchmark result to file."""
        results = []
        if EVAL_RESULTS_FILE.exists():
            try:
                with open(EVAL_RESULTS_FILE, 'r') as f:
                    results = json.load(f)
            except Exception:
                pass
        
        results.append(result)
        results = results[-50:]  # Keep last 50
        
        with open(EVAL_RESULTS_FILE, 'w') as f:
            json.dump(results, f, indent=2)
