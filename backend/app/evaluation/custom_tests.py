"""
Custom Test Management - Allow users to add their own test cases.
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

CUSTOM_TESTS_FILE = Path(__file__).parent / "custom_test_cases.json"


def load_custom_tests() -> List[Dict]:
    """Load user-added custom test cases."""
    if not CUSTOM_TESTS_FILE.exists():
        return []
    
    try:
        with open(CUSTOM_TESTS_FILE, 'r') as f:
            data = json.load(f)
            return data.get("custom_tests", [])
    except Exception as e:
        logger.error(f"Failed to load custom tests: {e}")
        return []


def save_custom_test(
    question: str,
    expected_sql_patterns: List[str],
    expected_row_count: Optional[int] = None,
    category: str = "custom",
    difficulty: str = "medium",
    description: str = ""
) -> Dict:
    """
    Add a new custom test case.
    
    Returns:
        The created test case
    """
    tests = load_custom_tests()
    
    # Generate unique ID
    test_id = f"custom_{len(tests) + 1:03d}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
    
    new_test = {
        "id": test_id,
        "question": question,
        "expected_sql_patterns": expected_sql_patterns,
        "category": category,
        "difficulty": difficulty,
        "description": description or f"Custom test: {question[:50]}...",
        "created_at": datetime.now().isoformat(),
        "is_custom": True
    }
    
    if expected_row_count is not None:
        new_test["expected_row_count"] = expected_row_count
    
    tests.append(new_test)
    
    # Save
    with open(CUSTOM_TESTS_FILE, 'w') as f:
        json.dump({"custom_tests": tests}, f, indent=2)
    
    logger.info(f"Added custom test: {test_id}")
    return new_test


def delete_custom_test(test_id: str) -> bool:
    """Delete a custom test case."""
    tests = load_custom_tests()
    
    original_count = len(tests)
    tests = [t for t in tests if t["id"] != test_id]
    
    if len(tests) == original_count:
        return False
    
    with open(CUSTOM_TESTS_FILE, 'w') as f:
        json.dump({"custom_tests": tests}, f, indent=2)
    
    logger.info(f"Deleted custom test: {test_id}")
    return True


def update_custom_test(test_id: str, updates: Dict) -> Optional[Dict]:
    """Update a custom test case."""
    tests = load_custom_tests()
    
    for i, test in enumerate(tests):
        if test["id"] == test_id:
            # Apply updates
            for key, value in updates.items():
                if key not in ["id", "created_at", "is_custom"]:
                    tests[i][key] = value
            
            tests[i]["updated_at"] = datetime.now().isoformat()
            
            with open(CUSTOM_TESTS_FILE, 'w') as f:
                json.dump({"custom_tests": tests}, f, indent=2)
            
            return tests[i]
    
    return None
