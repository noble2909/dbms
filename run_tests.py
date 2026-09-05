import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def run_service_tests(service_name: str) -> int:
    service_dir = BASE_DIR / service_name
    print(f"\n{'='*70}")
    print(f" RUNNING PYTEST SUITE: {service_name.upper()}")
    print(f"{'='*70}\n")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-v"],
        cwd=str(service_dir)
    )
    return result.returncode

def main():
    services = ["production-service", "order-alerts-service"]
    exit_codes = []

    for s in services:
        code = run_service_tests(s)
        exit_codes.append((s, code))

    print(f"\n{'='*70}")
    print(" ALL TEST SUITES SUMMARY")
    print(f"{'='*70}")
    all_passed = True
    for s, code in exit_codes:
        status = "[PASS] PASSED" if code == 0 else "[FAIL] FAILED"
        if code != 0:
            all_passed = False
        print(f"  {s:<25} : {status}")

    print(f"{'='*70}\n")
    if not all_passed:
        sys.exit(1)
    print("All service test suites passed successfully!\n")

if __name__ == "__main__":
    main()
