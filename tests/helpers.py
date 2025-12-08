"""Test helpers and utilities for integration testing.

Provides TestRepo class for setting up temporary test repositories,
fixture helpers, and common test utilities for the auto-fix system.

DOCGEN:LLM-FIRST
Purpose: Provide test utilities and fixtures for integration and end-to-end testing
Usage: repo = TestRepo(); repo.create_python_file('module.py', code); repo.init_git()
Context: Shared test infrastructure used by test_integration.py and test_fix_pipeline.py
Dependencies: tempfile, pathlib, shutil, subprocess for git operations
Returns: Test helper classes and functions for integration testing
"""

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any, List


class TestRepo:
    """Temporary test repository for integration testing.

    DOCGEN:LLM-FIRST
    Purpose: Create isolated temporary git repositories for testing fix pipeline
    Usage: with TestRepo() as repo: repo.create_python_file('test.py', code); result = pipeline.execute_fix(repo.path / 'test.py', violations)
    Context: Context manager for clean setup/teardown of test environments
    Dependencies: tempfile, pathlib, subprocess for git operations, shutil
    Returns: TestRepo instance with methods for file/git manipulation
    """

    def __init__(self, init_git: bool = True):
        """Initialize temporary test repository.

        DOCGEN:LLM-FIRST
        Purpose: Create temporary directory and optionally initialize git repository
        Usage: repo = TestRepo() or TestRepo(init_git=False)
        Context: Called by test fixtures to create isolated test environments
        Dependencies: tempfile.mkdtemp, subprocess for git init
        Returns: None (initializes instance state and creates temp directory)

        Args:
            init_git: Whether to initialize git repository (default: True)
        """
        self.temp_dir = Path(tempfile.mkdtemp(prefix='autofix_test_'))
        self.path = self.temp_dir
        self.git_initialized = False

        if init_git:
            self.init_git()

    def __enter__(self):
        """Context manager entry.

        DOCGEN:LLM-FIRST
        Purpose: Support context manager protocol for automatic cleanup
        Usage: with TestRepo() as repo: ...
        Context: Enables automatic teardown even on test failures
        Dependencies: None
        Returns: Self for use in with statement

        Returns:
            self
        """
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit with cleanup.

        DOCGEN:LLM-FIRST
        Purpose: Clean up temporary directory on context exit
        Usage: Automatic via with statement
        Context: Ensures no test artifacts left on filesystem
        Dependencies: cleanup method
        Returns: None (performs cleanup)

        Args:
            exc_type: Exception type if raised
            exc_val: Exception value if raised
            exc_tb: Exception traceback if raised
        """
        self.cleanup()

    def init_git(self):
        """Initialize git repository in temp directory.

        DOCGEN:LLM-FIRST
        Purpose: Set up git repository for snapshot/rollback testing
        Usage: repo.init_git()
        Context: Required for testing GitManager integration
        Dependencies: subprocess for git init and config commands
        Returns: None (initializes git in self.path)
        """
        if self.git_initialized:
            return

        try:
            # Initialize git repo
            subprocess.run(
                ['git', 'init'],
                cwd=self.path,
                capture_output=True,
                check=True
            )

            # Configure git user for commits
            subprocess.run(
                ['git', 'config', 'user.name', 'Test User'],
                cwd=self.path,
                capture_output=True,
                check=True
            )
            subprocess.run(
                ['git', 'config', 'user.email', 'test@example.com'],
                cwd=self.path,
                capture_output=True,
                check=True
            )

            # Create initial commit
            gitignore_path = self.path / '.gitignore'
            gitignore_path.write_text('__pycache__/\n*.pyc\n')

            subprocess.run(
                ['git', 'add', '.gitignore'],
                cwd=self.path,
                capture_output=True,
                check=True
            )
            subprocess.run(
                ['git', 'commit', '-m', 'Initial commit'],
                cwd=self.path,
                capture_output=True,
                check=True
            )

            self.git_initialized = True

        except subprocess.CalledProcessError as e:
            print(f"Warning: Git initialization failed: {e}")

    def create_python_file(
        self,
        filename: str,
        content: str,
        subdir: Optional[str] = None
    ) -> Path:
        """Create Python file in test repository.

        DOCGEN:LLM-FIRST
        Purpose: Create test Python files with specified content
        Usage: file_path = repo.create_python_file('module.py', 'def foo(): pass')
        Context: Set up test scenarios with specific code patterns
        Dependencies: pathlib.Path for file operations
        Returns: Path to created file

        Args:
            filename: Name of Python file to create
            content: Content to write to file
            subdir: Optional subdirectory path (e.g., 'src')

        Returns:
            Path to created file
        """
        if subdir:
            target_dir = self.path / subdir
            target_dir.mkdir(parents=True, exist_ok=True)
        else:
            target_dir = self.path

        file_path = target_dir / filename
        file_path.write_text(content, encoding='utf-8')
        return file_path

    def create_test_file(
        self,
        filename: str,
        content: str,
        subdir: str = 'tests'
    ) -> Path:
        """Create test file in tests subdirectory.

        DOCGEN:LLM-FIRST
        Purpose: Create pytest test files for testing TestRunner integration
        Usage: test_path = repo.create_test_file('test_module.py', test_code)
        Context: Set up test files to validate TestRunner behavior
        Dependencies: create_python_file method
        Returns: Path to created test file

        Args:
            filename: Name of test file
            content: Test code content
            subdir: Subdirectory for tests (default: 'tests')

        Returns:
            Path to created test file
        """
        return self.create_python_file(filename, content, subdir=subdir)

    def commit_file(self, file_path: Path, message: str = "Test commit"):
        """Commit a file to git repository.

        DOCGEN:LLM-FIRST
        Purpose: Create git commits for testing snapshot/rollback workflows
        Usage: repo.commit_file(file_path, 'Add feature')
        Context: Set up git history for integration tests
        Dependencies: subprocess for git add and commit
        Returns: None (creates git commit)

        Args:
            file_path: Path to file to commit
            message: Commit message
        """
        if not self.git_initialized:
            self.init_git()

        try:
            # Make path relative to repo root
            rel_path = file_path.relative_to(self.path)

            subprocess.run(
                ['git', 'add', str(rel_path)],
                cwd=self.path,
                capture_output=True,
                check=True
            )
            subprocess.run(
                ['git', 'commit', '-m', message],
                cwd=self.path,
                capture_output=True,
                check=True
            )
        except subprocess.CalledProcessError as e:
            print(f"Warning: Git commit failed: {e}")

    def get_file_content(self, file_path: Path) -> str:
        """Read content of file in repository.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve file content for assertions in tests
        Usage: content = repo.get_file_content(file_path)
        Context: Verify file modifications after pipeline execution
        Dependencies: pathlib.Path.read_text
        Returns: String content of file

        Args:
            file_path: Path to file to read

        Returns:
            File content as string
        """
        return file_path.read_text(encoding='utf-8')

    def file_exists(self, file_path: Path) -> bool:
        """Check if file exists in repository.

        DOCGEN:LLM-FIRST
        Purpose: Verify file existence for test assertions
        Usage: assert repo.file_exists(file_path)
        Context: Test file creation and deletion operations
        Dependencies: pathlib.Path.exists
        Returns: Boolean indicating file existence

        Args:
            file_path: Path to file to check

        Returns:
            True if file exists, False otherwise
        """
        return file_path.exists()

    def get_git_status(self) -> str:
        """Get git status output.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve git status for verifying repository state
        Usage: status = repo.get_git_status()
        Context: Verify clean/dirty state after operations
        Dependencies: subprocess for git status
        Returns: String output from git status --porcelain

        Returns:
            Git status output
        """
        if not self.git_initialized:
            return ""

        try:
            result = subprocess.run(
                ['git', 'status', '--porcelain'],
                cwd=self.path,
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout
        except subprocess.CalledProcessError:
            return ""

    def get_git_log(self, max_count: int = 10) -> List[str]:
        """Get git commit log.

        DOCGEN:LLM-FIRST
        Purpose: Retrieve commit history for verifying git operations
        Usage: commits = repo.get_git_log(max_count=5)
        Context: Verify snapshot commits and history
        Dependencies: subprocess for git log
        Returns: List of commit messages

        Args:
            max_count: Maximum number of commits to return

        Returns:
            List of commit messages
        """
        if not self.git_initialized:
            return []

        try:
            result = subprocess.run(
                ['git', 'log', f'--max-count={max_count}', '--pretty=format:%s'],
                cwd=self.path,
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout.strip().split('\n') if result.stdout else []
        except subprocess.CalledProcessError:
            return []

    def cleanup(self):
        """Remove temporary directory and all contents.

        DOCGEN:LLM-FIRST
        Purpose: Clean up temporary test repository from filesystem
        Usage: repo.cleanup() or automatic via context manager
        Context: Teardown method to prevent test artifact accumulation
        Dependencies: shutil.rmtree
        Returns: None (removes temp directory)
        """
        if self.temp_dir.exists():
            try:
                shutil.rmtree(self.temp_dir)
            except Exception as e:
                print(f"Warning: Failed to cleanup test repo: {e}")


# Common test code patterns for integration tests

PYTHON_CODE_MISSING_DOCSTRING = '''def calculate_sum(a, b):
    return a + b

def calculate_product(a, b):
    return a * b
'''

PYTHON_CODE_WITH_DOCSTRING = '''def calculate_sum(a, b):
    """Calculate sum of two numbers.

    DOCGEN:LLM-FIRST
    Purpose: Add two numbers and return result
    Usage: result = calculate_sum(3, 5)
    Context: Basic arithmetic operation
    Dependencies: None
    Returns: Sum of a and b
    """
    return a + b

def calculate_product(a, b):
    """Calculate product of two numbers.

    DOCGEN:LLM-FIRST
    Purpose: Multiply two numbers and return result
    Usage: result = calculate_product(3, 5)
    Context: Basic arithmetic operation
    Dependencies: None
    Returns: Product of a and b
    """
    return a * b
'''

PYTHON_CODE_FORMATTING_ISSUE = '''def   foo(  x,y  ):
        return x+y

def bar(  ):
         return   42
'''

PYTHON_CODE_IMPORT_ISSUE = '''import os
import sys
import json
import unused_module

def process_data():
    return json.dumps({'key': 'value'})
'''

PYTHON_TEST_CODE = '''import pytest

def test_calculate_sum():
    from module import calculate_sum
    assert calculate_sum(2, 3) == 5
    assert calculate_sum(-1, 1) == 0
    assert calculate_sum(0, 0) == 0

def test_calculate_product():
    from module import calculate_product
    assert calculate_product(2, 3) == 6
    assert calculate_product(-1, 5) == -5
    assert calculate_product(0, 10) == 0
'''


def create_test_config(
    overrides: Optional[Dict[str, Any]] = None,
    project_root: Optional[Path] = None
) -> Dict[str, Any]:
    """Create test configuration with defaults.

    DOCGEN:LLM-FIRST
    Purpose: Generate test-friendly configuration with sensible defaults
    Usage: config = create_test_config({'safety': {'max_patch_size_percent': 50}})
    Context: Provide isolated config for tests without global config file
    Dependencies: Dict merging
    Returns: Configuration dictionary for testing

    Args:
        overrides: Optional dict of config overrides
        project_root: Optional project root path (for temp directory tests)

    Returns:
        Test configuration dictionary
    """
    config = {
        'project_root': str(project_root) if project_root else None,
        'logging': {
            'level': 'WARNING',  # Quiet during tests
            'format': 'text',
            'file': None
        },
        'safety': {
            'max_patch_size_percent': 30,
            'require_test_validation': False,  # Disable for faster tests
            'require_git_snapshot': True,
            'max_concurrent_fixes': 1
        },
        'self_documentation': {
            'require_docstrings': True,
            'min_docstring_length': 10,
            'require_docgen_markers': True,
            'docgen_required_fields': [
                'Purpose:',
                'Usage:',
                'Context:',
                'Dependencies:',
                'Returns:'
            ],
            'enforce_test_updates': False,  # Disable for simpler tests
            'test_update_mode': 'warning',
            'allow_exceptions': ['__init__', '__str__', '__repr__']
        },
        'throttling': {
            'debounce_seconds': 0.1,  # Faster for tests
            'batch_mode': False,
            'batch_wait_seconds': 0.5
        },
        'gpu': {
            'enabled': False,  # Disable GPU for tests
            'device': 'cpu',
            'memory_fraction': 0.5
        },
        'ollama': {
            'enabled': False,  # Disable Ollama for unit tests
            'lazy_load': True,
            'preload_models': [],
            'auto_pull_on_demand': False
        },
        'models': {
            'docstrings': {
                'model': 'qwen2.5-coder:7b',
                'max_tokens': 2048,
                'temperature': 0.3
            },
            'tests': {
                'model': 'deepseek-coder-v2:16b',
                'max_tokens': 4096,
                'temperature': 0.2
            },
            'logic': {
                'model': 'qwen2.5-coder:14b',
                'max_tokens': 3072,
                'temperature': 0.3
            }
        },
        'severity_routing': {
            'SEV-1': 'direct',
            'SEV-2': 'direct',
            'SEV-3': 'ollama_small',
            'SEV-4': 'ollama_large',
            'SEV-5': 'ollama_medium',
            'SEV-6': 'manual'
        },
        'telemetry': {
            'enabled': True,
            'log_dir': str(Path(tempfile.gettempdir()) / 'autofix_test_telemetry'),
            'metrics_retention_days': 1
        },
        'git': {
            'snapshot_strategy': 'lightweight'
        },
        'black_command': 'black',
        'isort_command': 'isort',
        'ruff_command': 'ruff',
        'black_line_length': 88,
        'test_command': 'pytest --maxfail=1 --tb=short',
        'test_timeout_seconds': 30,
        'require_test_validation': False,
        'max_fix_attempts': 3,
        'fix_cooldown_minutes': 0  # Disable cooldown for tests
    }

    # Apply overrides
    if overrides:
        config.update(overrides)

    return config
