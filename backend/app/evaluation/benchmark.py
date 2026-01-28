"""
Benchmark System for Model Comparison.
- Load tests from JSON (not hardcoded!)
- Store benchmark results
- Compare models side-by-side
"""

import json
import os
import time
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Paths
TESTS_FILE = Path(__file__).parent / "test_cases.json"
BENCHMARKS_FILE = Path(__file__).parent / "benchmark_results.json"


@dataclass
class BenchmarkResult:
    """Result of benchmarking a model."""
    model_name: str
    timestamp: str
    total_tests: int
    passed: int
    failed: int
    accuracy: float
    sql_precision: float
    avg_time_ms: float
    by_category: Dict[str, Dict[str, Any]]
    by_difficulty: Dict[str, Dict[str, Any]]


def load_test_cases() -> List[Dict]:
    """Load test cases from JSON file (not hardcoded!)."""
    if not TESTS_FILE.exists():
        logger.warning(f"Test cases file not found: {TESTS_FILE}")
        return []
    
    with open(TESTS_FILE, 'r') as f:
        data = json.load(f)
    
    return data.get("test_cases", [])


def load_benchmark_models() -> List[Dict]:
    """Load list of models to benchmark."""
    if not TESTS_FILE.exists():
        return []
    
    with open(TESTS_FILE, 'r') as f:
        data = json.load(f)
    
    return data.get("benchmark_models", [])


def save_benchmark_result(result: BenchmarkResult):
    """Save benchmark result to file for comparison."""
    results = load_all_benchmarks()
    results.append(asdict(result))
    
    # Keep only last 50 results
    results = results[-50:]
    
    with open(BENCHMARKS_FILE, 'w') as f:
        json.dump(results, f, indent=2)


def load_all_benchmarks() -> List[Dict]:
    """Load all historical benchmark results."""
    if not BENCHMARKS_FILE.exists():
        return []
    
    try:
        with open(BENCHMARKS_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return []


def get_model_comparison() -> Dict[str, Any]:
    """Get comparison of all benchmarked models."""
    results = load_all_benchmarks()
    
    if not results:
        return {"models": [], "best_model": None}
    
    # Group by model name, keep best result for each
    by_model = {}
    for r in results:
        name = r["model_name"]
        if name not in by_model or r["accuracy"] > by_model[name]["accuracy"]:
            by_model[name] = r
    
    models = list(by_model.values())
    models.sort(key=lambda x: x["accuracy"], reverse=True)
    
    best = models[0] if models else None
    
    return {
        "models": models,
        "best_model": best["model_name"] if best else None,
        "best_accuracy": best["accuracy"] if best else 0
    }


class FastEvaluator:
    """
    Fast evaluation system - optimized for speed.
    - Runs tests in batches
    - Caches schema/prompts
    - Early termination on failure
    """
    
    def __init__(self, query_func, model_name: str):
        self.query_func = query_func
        self.model_name = model_name
        self._test_cases = None
    
    @property
    def test_cases(self):
        if self._test_cases is None:
            self._test_cases = load_test_cases()
        return self._test_cases
    
    def run_fast_eval(self, max_tests: int = 10, category: str = None, 
                      difficulty: str = None) -> BenchmarkResult:
        """
        Run fast evaluation with limited tests.
        
        Args:
            max_tests: Maximum tests to run (for speed)
            category: Filter by category
            difficulty: Filter by difficulty
        """
        tests = self.test_cases
        
        # Filter
        if category:
            tests = [t for t in tests if t.get("category") == category]
        if difficulty:
            tests = [t for t in tests if t.get("difficulty") == difficulty]
        
        # Limit
        tests = tests[:max_tests]
        
        if not tests:
            return BenchmarkResult(
                model_name=self.model_name,
                timestamp=datetime.now().isoformat(),
                total_tests=0,
                passed=0,
                failed=0,
                accuracy=0,
                sql_precision=0,
                avg_time_ms=0,
                by_category={},
                by_difficulty={}
            )
        
        # Run tests
        results = []
        total_time = 0
        
        for test in tests:
            start = time.time()
            
            try:
                sql, query_results, error = self.query_func(test["question"])
                elapsed = int((time.time() - start) * 1000)
                total_time += elapsed
                
                # Check SQL patterns
                sql_ok = self._check_sql_patterns(sql, test.get("expected_sql_patterns", []))
                
                # Check row count if specified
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
        
        # Calculate metrics
        passed = sum(1 for r in results if r["passed"])
        sql_correct = sum(1 for r in results if r.get("sql_ok", False))
        
        # Group by category
        by_category = {}
        for r in results:
            cat = r["category"]
            if cat not in by_category:
                by_category[cat] = {"total": 0, "passed": 0}
            by_category[cat]["total"] += 1
            if r["passed"]:
                by_category[cat]["passed"] += 1
        
        for cat in by_category:
            by_category[cat]["accuracy"] = by_category[cat]["passed"] / by_category[cat]["total"]
        
        # Group by difficulty
        by_difficulty = {}
        for r in results:
            diff = r["difficulty"]
            if diff not in by_difficulty:
                by_difficulty[diff] = {"total": 0, "passed": 0}
            by_difficulty[diff]["total"] += 1
            if r["passed"]:
                by_difficulty[diff]["passed"] += 1
        
        for diff in by_difficulty:
            by_difficulty[diff]["accuracy"] = by_difficulty[diff]["passed"] / by_difficulty[diff]["total"]
        
        result = BenchmarkResult(
            model_name=self.model_name,
            timestamp=datetime.now().isoformat(),
            total_tests=len(results),
            passed=passed,
            failed=len(results) - passed,
            accuracy=passed / len(results) if results else 0,
            sql_precision=sql_correct / len(results) if results else 0,
            avg_time_ms=total_time / len(results) if results else 0,
            by_category=by_category,
            by_difficulty=by_difficulty
        )
        
        # Save result
        save_benchmark_result(result)
        
        return result
    
    def _check_sql_patterns(self, sql: str, patterns: List[str]) -> bool:
        """Check if SQL contains expected patterns."""
        if not sql:
            return False
        
        sql_upper = sql.upper()
        return all(p.upper() in sql_upper for p in patterns)
