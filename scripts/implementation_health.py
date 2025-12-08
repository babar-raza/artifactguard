"""Track implementation code quality metrics.

DOCGEN:LLM-FIRST
Purpose: Monitor self-documentation compliance during implementation
Usage: python scripts/implementation_health.py
Context: Run daily during implementation phase
Dependencies: subprocess, json, pathlib
Returns: JSON health report
"""

import subprocess
import json
import sys
from pathlib import Path


def get_health_metrics():
    """Collect all validation metrics."""
    metrics = {}

    # DOCGEN marker coverage
    result = subprocess.run(
        [sys.executable, 'scripts/validate_docgen_markers.py', 'src/'],
        capture_output=True,
        text=True
    )
    metrics['docgen_valid'] = result.returncode == 0
    metrics['docgen_output'] = result.stdout if result.returncode != 0 else "All valid"

    # Docstring coverage
    result = subprocess.run(
        [sys.executable, 'scripts/validate_docstrings.py', 'src/'],
        capture_output=True,
        text=True
    )
    metrics['docstrings_valid'] = result.returncode == 0
    metrics['docstrings_output'] = result.stdout if result.returncode != 0 else "All valid"

    # Test coverage
    if Path('tests').exists():
        result = subprocess.run(
            ['pytest', '--cov=src', '--cov-report=json', '--cov-fail-under=0'],
            capture_output=True,
            text=True,
            timeout=60
        )
        if Path('coverage.json').exists():
            try:
                cov_data = json.loads(Path('coverage.json').read_text())
                metrics['test_coverage'] = cov_data['totals']['percent_covered']
            except:
                metrics['test_coverage'] = 0
        else:
            metrics['test_coverage'] = 0
    else:
        metrics['test_coverage'] = 0

    # Type check
    if Path('src').exists():
        result = subprocess.run(
            ['mypy', 'src/', '--strict', '--ignore-missing-imports'],
            capture_output=True,
            text=True,
            timeout=60
        )
        metrics['type_check_valid'] = result.returncode == 0
        metrics['type_check_output'] = result.stdout if result.returncode != 0 else "All valid"
    else:
        metrics['type_check_valid'] = True
        metrics['type_check_output'] = "No src/ directory"

    # Overall health
    metrics['overall_health'] = (
        metrics['docgen_valid'] and
        metrics['docstrings_valid'] and
        metrics['test_coverage'] >= 80 and
        metrics['type_check_valid']
    )

    return metrics


def print_dashboard(metrics):
    """Print health dashboard."""
    print("=" * 60)
    print("IMPLEMENTATION HEALTH DASHBOARD")
    print("=" * 60)
    print(f"DOCGEN Markers:   {'✅ PASS' if metrics['docgen_valid'] else '❌ FAIL'}")
    print(f"Docstrings:       {'✅ PASS' if metrics['docstrings_valid'] else '❌ FAIL'}")
    print(f"Test Coverage:    {metrics['test_coverage']:.1f}% {'✅' if metrics['test_coverage'] >= 80 else '❌'}")
    print(f"Type Checking:    {'✅ PASS' if metrics['type_check_valid'] else '❌ FAIL'}")
    print("=" * 60)
    print(f"Overall Health:   {'✅ HEALTHY' if metrics['overall_health'] else '❌ UNHEALTHY'}")
    print("=" * 60)

    if not metrics['overall_health']:
        print("\nDetails of failures:")
        if not metrics['docgen_valid']:
            print(f"\nDOCGEN Issues:\n{metrics['docgen_output']}")
        if not metrics['docstrings_valid']:
            print(f"\nDocstring Issues:\n{metrics['docstrings_output']}")
        if metrics['test_coverage'] < 80:
            print(f"\nCoverage: {metrics['test_coverage']:.1f}% (need 80%)")
        if not metrics['type_check_valid']:
            print(f"\nType Check Issues:\n{metrics['type_check_output']}")


if __name__ == "__main__":
    try:
        metrics = get_health_metrics()
        print_dashboard(metrics)

        # Save to file
        Path('health_metrics.json').write_text(json.dumps(metrics, indent=2))
        print(f"\nMetrics saved to: health_metrics.json")

        sys.exit(0 if metrics['overall_health'] else 1)
    except Exception as e:
        print(f"❌ Error running health check: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
