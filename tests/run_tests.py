#!/usr/bin/env python3
"""
tests/run_tests.py — Run all test suites and print a summary.

Usage:
    python tests/run_tests.py
    python tests/run_tests.py --suite crypto
    python tests/run_tests.py --suite core
    python tests/run_tests.py --suite p2p
"""
import sys
import os
import unittest
import argparse
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))


def run_suite(name: str, module_path: str) -> unittest.TestResult:
    print(f"\n{'='*60}")
    print(f"  Running: {name}")
    print(f"{'='*60}")
    loader = unittest.TestLoader()
    suite  = loader.loadTestsFromName(module_path)
    runner = unittest.TextTestRunner(verbosity=2, stream=sys.stdout)
    t0 = time.time()
    result = runner.run(suite)
    elapsed = time.time() - t0
    status = "✅ PASSED" if result.wasSuccessful() else "❌ FAILED"
    print(f"\n{status}  ({elapsed:.2f}s) — "
          f"{result.testsRun} tests, "
          f"{len(result.failures)} failures, "
          f"{len(result.errors)} errors")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--suite",
        choices=["crypto", "core", "p2p", "all"],
        default="all",
        help="Which test suite to run",
    )
    args = parser.parse_args()

    suites = {
        "crypto": ("Crypto (hashing, keys, signatures)", "tests.test_crypto"),
        "core":   ("Core  (transaction, block, chain, state)", "tests.test_core"),
        "p2p":    ("P2P   (node API, propagation, sync)", "tests.test_p2p"),
    }

    if args.suite != "all":
        suites = {args.suite: suites[args.suite]}

    total_tests = 0
    total_fail  = 0
    total_err   = 0
    results = {}

    for key, (name, mod) in suites.items():
        result = run_suite(name, mod)
        results[key] = result
        total_tests += result.testsRun
        total_fail  += len(result.failures)
        total_err   += len(result.errors)

    print(f"\n{'='*60}")
    print(f"  OVERALL SUMMARY")
    print(f"{'='*60}")
    for key, result in results.items():
        icon = "✅" if result.wasSuccessful() else "❌"
        print(f"  {icon} {suites[key][0]}")
    print(f"\n  Total : {total_tests} tests")
    print(f"  Passed: {total_tests - total_fail - total_err}")
    print(f"  Failed: {total_fail}")
    print(f"  Errors: {total_err}")
    print()

    sys.exit(0 if total_fail == 0 and total_err == 0 else 1)


if __name__ == "__main__":
    main()