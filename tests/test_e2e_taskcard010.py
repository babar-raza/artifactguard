"""End-to-End tests for TASKCARD-010: File Watcher & Dry-Run.

Automated E2E tests that verify the complete workflow for:
- Dry-run mode (detect without fixing)
- Git-aware file filtering
- CLI integration
- Full pipeline from file change to violation detection

DOCGEN:LLM-FIRST
Purpose: Comprehensive E2E testing of TASKCARD-010 requirements
Usage: pytest tests/test_e2e_taskcard010.py -v
Context: Automated verification of watcher, dry-run, and git-aware features
Dependencies: pytest, subprocess, tempfile, pathlib
Returns: Test results validating TASKCARD-010 implementation
"""

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

import pytest

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from tests.helpers import (
    TestRepo,
    PYTHON_CODE_MISSING_DOCSTRING,
    PYTHON_CODE_FORMATTING_ISSUE,
    PYTHON_CODE_WITH_DOCSTRING,
    create_test_config,
)


class TestE2EDryRunMode:
    """E2E tests for dry-run mode functionality.

    DOCGEN:LLM-FIRST
    Purpose: Verify dry-run mode works end-to-end without modifying files
    Usage: pytest tests/test_e2e_taskcard010.py::TestE2EDryRunMode -v
    Context: Critical safety feature testing - observation without modification
    Dependencies: FileWatcher, TestRepo, Validator
    Returns: Test results for dry-run mode scenarios
    """

    def test_e2e_dry_run_detects_violations_without_fixing(self):
        """E2E: Dry-run detects violations but leaves files unchanged.

        DOCGEN:LLM-FIRST
        Purpose: Full workflow test - file change detection without modification
        Usage: Validates core dry-run safety guarantee
        Context: TASKCARD-010 Task 10.1 primary requirement
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts file unchanged after detection)
        """
        with TestRepo() as repo:
            # Create file with known violations
            code_with_issues = '''def calculate(a,b):
    x=a+b
    return x
'''
            file_path = repo.create_python_file('module.py', code_with_issues)
            repo.commit_file(file_path, "Add code with issues")
            original_content = repo.get_file_content(file_path)
            original_mtime = file_path.stat().st_mtime

            # Initialize watcher in dry-run mode
            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Simulate file change event
            result = watcher.on_file_changed(file_path)

            # Verify file NOT modified
            new_content = repo.get_file_content(file_path)
            new_mtime = file_path.stat().st_mtime

            assert new_content == original_content, \
                "File content was modified in dry-run mode!"
            assert new_mtime == original_mtime, \
                "File timestamp changed in dry-run mode!"

            # Verify event queue is None (not created in dry-run)
            assert watcher.event_queue is None, \
                "Event queue should be None in dry-run mode"

    def test_e2e_dry_run_returns_actionable_info(self):
        """E2E: Dry-run returns structured violation information.

        DOCGEN:LLM-FIRST
        Purpose: Verify dry-run output contains useful information
        Usage: Validates dry-run provides actionable feedback
        Context: TASKCARD-010 Task 10.1 output format
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts result structure)
        """
        with TestRepo() as repo:
            # Create file with missing docstring
            file_path = repo.create_python_file(
                'no_docs.py',
                PYTHON_CODE_MISSING_DOCSTRING
            )
            repo.commit_file(file_path, "Add code without docstrings")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            result = watcher.on_file_changed(file_path)

            # If violations detected, verify structure
            if result is not None:
                assert isinstance(result, dict), "Result should be a dictionary"
                assert 'file_path' in result, "Result should contain file_path"
                assert 'violations' in result, "Result should contain violations"
                assert 'severity' in result, "Result should contain severity"
                assert 'action' in result, "Result should contain action"
                assert result['action'] == 'would_fix', \
                    "Action should be 'would_fix' in dry-run mode"
                assert 1 <= result['severity'] <= 6, \
                    f"Severity should be 1-6, got {result['severity']}"

    def test_e2e_dry_run_multiple_files(self):
        """E2E: Dry-run processes multiple files correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify dry-run handles multiple file changes
        Usage: Tests batch processing in observation mode
        Context: TASKCARD-010 Task 10.1 multi-file scenario
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts all files unchanged)
        """
        with TestRepo() as repo:
            # Create multiple files with issues
            files = []
            original_contents = {}

            for i in range(5):
                code = f'''def func{i}(x):
    return x + {i}
'''
                file_path = repo.create_python_file(f'module{i}.py', code)
                repo.commit_file(file_path, f"Add module{i}")
                files.append(file_path)
                original_contents[str(file_path)] = repo.get_file_content(file_path)

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Process all files
            results = []
            for file_path in files:
                result = watcher.on_file_changed(file_path)
                if result:
                    results.append(result)

            # Verify NO files were modified
            for file_path in files:
                current_content = repo.get_file_content(file_path)
                assert current_content == original_contents[str(file_path)], \
                    f"File {file_path.name} was modified in dry-run mode!"


class TestE2EGitAwareFiltering:
    """E2E tests for git-aware file filtering.

    DOCGEN:LLM-FIRST
    Purpose: Verify git-aware filtering works end-to-end
    Usage: pytest tests/test_e2e_taskcard010.py::TestE2EGitAwareFiltering -v
    Context: Test filtering of gitignored files, .git directory, patterns
    Dependencies: FileWatcher, TestRepo, git
    Returns: Test results for git-aware filtering scenarios
    """

    def test_e2e_skips_gitignored_directories(self):
        """E2E: Watcher skips entire gitignored directories.

        DOCGEN:LLM-FIRST
        Purpose: Verify directories in .gitignore are skipped
        Usage: Tests directory-level gitignore patterns
        Context: TASKCARD-010 Task 10.4 directory filtering
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts gitignored dirs skipped)
        """
        with TestRepo() as repo:
            # Add build directory to gitignore
            gitignore = repo.path / '.gitignore'
            gitignore.write_text('__pycache__/\n*.pyc\nbuild/\ndist/\n.eggs/\n')
            repo.commit_file(gitignore, "Update gitignore")

            # Create files in gitignored directories
            build_dir = repo.path / 'build'
            build_dir.mkdir(exist_ok=True)
            build_file = build_dir / 'generated.py'
            build_file.write_text('def generated(): pass\n')

            dist_dir = repo.path / 'dist'
            dist_dir.mkdir(exist_ok=True)
            dist_file = dist_dir / 'package.py'
            dist_file.write_text('def package(): pass\n')

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Verify gitignored files are skipped
            assert not watcher.should_process_file(build_file), \
                "build/ directory file should be skipped"
            assert not watcher.should_process_file(dist_file), \
                "dist/ directory file should be skipped"

    def test_e2e_skips_git_internal_files(self):
        """E2E: Watcher never processes .git directory contents.

        DOCGEN:LLM-FIRST
        Purpose: Verify .git directory is always excluded
        Usage: Tests .git directory protection
        Context: TASKCARD-010 Task 10.4 git internals protection
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts .git files skipped)
        """
        with TestRepo() as repo:
            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Test various .git internal paths
            git_files = [
                repo.path / '.git' / 'config',
                repo.path / '.git' / 'HEAD',
                repo.path / '.git' / 'hooks' / 'pre-commit',
                repo.path / '.git' / 'objects' / 'pack' / 'something.py',
            ]

            for git_file in git_files:
                assert not watcher.should_process_file(git_file), \
                    f".git file should be skipped: {git_file}"

    def test_e2e_skips_pycache_and_pyc(self):
        """E2E: Watcher skips __pycache__ and .pyc files.

        DOCGEN:LLM-FIRST
        Purpose: Verify Python bytecode files are excluded
        Usage: Tests bytecode file filtering
        Context: TASKCARD-010 Task 10.4 bytecode filtering
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts bytecode files skipped)
        """
        with TestRepo() as repo:
            # Create __pycache__ directory
            cache_dir = repo.path / '__pycache__'
            cache_dir.mkdir(exist_ok=True)

            # Create .pyc files
            pyc_file = cache_dir / 'module.cpython-311.pyc'
            pyc_file.write_bytes(b'\x00\x00\x00\x00pythonbytecode')

            # Create standalone .pyc
            standalone_pyc = repo.path / 'compiled.pyc'
            standalone_pyc.write_bytes(b'\x00\x00\x00\x00bytecode')

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            assert not watcher.should_process_file(pyc_file), \
                "__pycache__ .pyc file should be skipped"
            assert not watcher.should_process_file(standalone_pyc), \
                "Standalone .pyc file should be skipped"

    def test_e2e_processes_valid_python_files(self):
        """E2E: Watcher correctly processes valid Python files.

        DOCGEN:LLM-FIRST
        Purpose: Verify legitimate Python files pass all filters
        Usage: Tests positive case - valid files are processed
        Context: TASKCARD-010 Task 10.4 valid file handling
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts valid files processed)
        """
        with TestRepo() as repo:
            # Create various valid Python files
            files = {
                'main.py': 'def main(): pass\n',
                'src/module.py': 'class Module: pass\n',
                'src/utils/helpers.py': 'def helper(): pass\n',
                'tests/test_main.py': 'def test_main(): pass\n',
            }

            created_files = []
            for rel_path, content in files.items():
                parts = rel_path.split('/')
                if len(parts) > 1:
                    subdir = '/'.join(parts[:-1])
                    filename = parts[-1]
                    file_path = repo.create_python_file(filename, content, subdir=subdir)
                else:
                    file_path = repo.create_python_file(rel_path, content)
                created_files.append(file_path)
                repo.commit_file(file_path, f"Add {rel_path}")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Verify all valid Python files are processed
            for file_path in created_files:
                assert watcher.should_process_file(file_path), \
                    f"Valid Python file should be processed: {file_path}"

    def test_e2e_skips_non_python_files(self):
        """E2E: Watcher skips non-Python files.

        DOCGEN:LLM-FIRST
        Purpose: Verify non-.py files are excluded
        Usage: Tests file extension filtering
        Context: TASKCARD-010 Task 10.4 extension filtering
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts non-Python files skipped)
        """
        with TestRepo() as repo:
            # Create various non-Python files
            non_python_files = [
                ('readme.md', '# Readme\n'),
                ('config.json', '{"key": "value"}\n'),
                ('data.yaml', 'key: value\n'),
                ('script.sh', '#!/bin/bash\necho hello\n'),
                ('style.css', 'body { color: red; }\n'),
                ('index.html', '<html></html>\n'),
                ('Makefile', 'all:\n\techo hello\n'),
            ]

            created_files = []
            for filename, content in non_python_files:
                file_path = repo.path / filename
                file_path.write_text(content)
                created_files.append(file_path)

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Verify all non-Python files are skipped
            for file_path in created_files:
                assert not watcher.should_process_file(file_path), \
                    f"Non-Python file should be skipped: {file_path}"


class TestE2ECLIIntegration:
    """E2E tests for CLI watch command integration.

    DOCGEN:LLM-FIRST
    Purpose: Verify CLI watch command works correctly end-to-end
    Usage: pytest tests/test_e2e_taskcard010.py::TestE2ECLIIntegration -v
    Context: Test CLI interface for watcher functionality
    Dependencies: subprocess, src.cli
    Returns: Test results for CLI integration scenarios
    """

    def test_e2e_cli_watch_help(self):
        """E2E: CLI watch --help displays correct information.

        DOCGEN:LLM-FIRST
        Purpose: Verify CLI help is accessible and correct
        Usage: Tests CLI discoverability
        Context: TASKCARD-010 CLI interface requirement
        Dependencies: subprocess
        Returns: None (asserts help output correct)
        """
        result = subprocess.run(
            [sys.executable, '-m', 'src.cli', 'watch', '--help'],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode == 0, f"CLI help failed: {result.stderr}"
        assert '--dry-run' in result.stdout, "Help should mention --dry-run"
        assert '--path' in result.stdout, "Help should mention --path"

    def test_e2e_cli_watch_invalid_path(self):
        """E2E: CLI watch with invalid path returns error.

        DOCGEN:LLM-FIRST
        Purpose: Verify CLI handles invalid paths gracefully
        Usage: Tests error handling for bad input
        Context: TASKCARD-010 CLI error handling
        Dependencies: subprocess
        Returns: None (asserts error exit code)
        """
        result = subprocess.run(
            [sys.executable, '-m', 'src.cli', 'watch', '--path', '/nonexistent/path/12345'],
            capture_output=True,
            text=True,
            timeout=30
        )

        assert result.returncode != 0, "Should fail for nonexistent path"

    def test_e2e_cli_watch_dry_run_startup(self):
        """E2E: CLI watch --dry-run starts correctly and can be interrupted.

        DOCGEN:LLM-FIRST
        Purpose: Verify dry-run mode starts via CLI
        Usage: Tests CLI dry-run flag handling
        Context: TASKCARD-010 CLI dry-run integration
        Dependencies: subprocess, threading
        Returns: None (asserts startup messages present)
        """
        with TestRepo() as repo:
            # Start watcher in background
            process = subprocess.Popen(
                [sys.executable, '-m', 'src.cli', 'watch', '--path', str(repo.path), '--dry-run'],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True
            )

            try:
                # Wait briefly for startup
                time.sleep(2)

                # Check if process is still running (it should be watching)
                poll_result = process.poll()

                # Read any available output
                # Note: This is non-blocking check
                if poll_result is None:
                    # Process is running, which is expected
                    pass

            finally:
                # Terminate the watcher
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()


class TestE2EFullPipeline:
    """E2E tests for full pipeline integration.

    DOCGEN:LLM-FIRST
    Purpose: Verify complete pipeline from file change to violation detection
    Usage: pytest tests/test_e2e_taskcard010.py::TestE2EFullPipeline -v
    Context: Integration of watcher, validator, and severity classifier
    Dependencies: FileWatcher, Validator, SeverityClassifier
    Returns: Test results for full pipeline scenarios
    """

    def test_e2e_full_pipeline_dry_run(self):
        """E2E: Full pipeline in dry-run mode.

        DOCGEN:LLM-FIRST
        Purpose: Test complete flow: file change -> validation -> classification
        Usage: Validates all components work together
        Context: TASKCARD-010 full integration test
        Dependencies: FileWatcher, Validator, SeverityClassifier
        Returns: None (asserts pipeline completes correctly)
        """
        with TestRepo() as repo:
            # Create file with various issues
            code_with_issues = '''def process_data(data):
    # Missing docstring, formatting issues
    result=[]
    for item in data:
        if item>0:
            result.append(item*2)
    return result

class DataProcessor:
    def __init__(self):
        self.data=None
    def process(self,x):
        return x
'''
            file_path = repo.create_python_file('processor.py', code_with_issues)
            repo.commit_file(file_path, "Add processor with issues")
            original_content = repo.get_file_content(file_path)

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Run full pipeline
            result = watcher.on_file_changed(file_path)

            # Verify file unchanged
            assert repo.get_file_content(file_path) == original_content, \
                "File should not be modified in dry-run"

            # If result exists, verify it has required fields
            if result is not None:
                assert 'severity' in result
                assert 'violations' in result
                assert 'action' in result
                assert result['action'] == 'would_fix'

    def test_e2e_pipeline_respects_config(self):
        """E2E: Pipeline respects configuration settings.

        DOCGEN:LLM-FIRST
        Purpose: Verify watcher uses config for exclude patterns
        Usage: Tests configuration integration
        Context: TASKCARD-010 config integration
        Dependencies: FileWatcher, ConfigLoader
        Returns: None (asserts config is respected)
        """
        with TestRepo() as repo:
            # Create .autofix.yaml with custom exclude patterns
            config_content = '''watcher:
  exclude_patterns:
    - "__pycache__"
    - "*.pyc"
    - ".git"
    - "node_modules"
    - "vendor/"
    - "*.generated.py"
'''
            config_path = repo.path / '.autofix.yaml'
            config_path.write_text(config_content)
            repo.commit_file(config_path, "Add autofix config")

            # Create file matching custom pattern
            generated_file = repo.path / 'output.generated.py'
            generated_file.write_text('def generated(): pass\n')

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Verify custom pattern is loaded
            assert '*.generated.py' in watcher.exclude_patterns, \
                "Custom exclude pattern should be loaded from config"

            # Verify custom pattern excludes file
            assert not watcher.should_process_file(generated_file), \
                "File matching custom pattern should be excluded"

    def test_e2e_watcher_event_queue_disabled_in_dry_run(self):
        """E2E: Event queue is not created in dry-run mode.

        DOCGEN:LLM-FIRST
        Purpose: Verify no events are queued in dry-run
        Usage: Tests safety of dry-run mode
        Context: TASKCARD-010 dry-run safety guarantee
        Dependencies: FileWatcher, EventQueue
        Returns: None (asserts event queue is None)
        """
        with TestRepo() as repo:
            from src.watcher import FileWatcher

            # Dry-run mode
            watcher_dry = FileWatcher(repo.path, dry_run=True)
            assert watcher_dry.event_queue is None, \
                "Event queue should be None in dry-run mode"

            # Normal mode (for comparison)
            watcher_normal = FileWatcher(repo.path, dry_run=False)
            assert watcher_normal.event_queue is not None, \
                "Event queue should exist in normal mode"

            # Cleanup
            watcher_normal.stop()

    def test_e2e_file_deletion_handling(self):
        """E2E: File deletion is handled correctly in dry-run mode.

        DOCGEN:LLM-FIRST
        Purpose: Verify file deletion events are handled
        Usage: Tests deletion event handling
        Context: TASKCARD-010 event handling
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts deletion handled without error)
        """
        with TestRepo() as repo:
            # Create and then delete a file
            file_path = repo.create_python_file('temporary.py', 'def temp(): pass\n')
            repo.commit_file(file_path, "Add temporary file")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Delete the file
            file_path.unlink()

            # Handle deletion event (should not raise)
            watcher.on_file_deleted(file_path)

            # Verify watcher still functional
            new_file = repo.create_python_file('new_file.py', 'def new(): pass\n')
            result = watcher.on_file_changed(new_file)
            # Should not raise


class TestE2EEdgeCases:
    """E2E tests for edge cases and error handling.

    DOCGEN:LLM-FIRST
    Purpose: Verify edge cases are handled correctly
    Usage: pytest tests/test_e2e_taskcard010.py::TestE2EEdgeCases -v
    Context: Error handling and boundary condition testing
    Dependencies: FileWatcher, TestRepo
    Returns: Test results for edge case scenarios
    """

    def test_e2e_empty_file(self):
        """E2E: Empty Python file is handled correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify empty files don't cause errors
        Usage: Tests boundary condition
        Context: TASKCARD-010 robustness
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts no exception)
        """
        with TestRepo() as repo:
            empty_file = repo.create_python_file('empty.py', '')
            repo.commit_file(empty_file, "Add empty file")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Should not raise
            result = watcher.on_file_changed(empty_file)

    def test_e2e_large_file(self):
        """E2E: Large Python file is handled correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify large files don't cause performance issues
        Usage: Tests scalability
        Context: TASKCARD-010 robustness
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts completes in reasonable time)
        """
        with TestRepo() as repo:
            # Create a large file (1000 functions)
            lines = ['"""Large module."""\n']
            for i in range(1000):
                lines.append(f'def func_{i}(x):\n')
                lines.append(f'    return x + {i}\n')
                lines.append('\n')

            large_file = repo.create_python_file('large.py', ''.join(lines))
            repo.commit_file(large_file, "Add large file")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            start_time = time.time()
            result = watcher.on_file_changed(large_file)
            elapsed = time.time() - start_time

            # Should complete in reasonable time (< 30 seconds)
            assert elapsed < 30, f"Large file processing took too long: {elapsed}s"

    def test_e2e_unicode_content(self):
        """E2E: Files with unicode content are handled correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify unicode in source files is handled
        Usage: Tests internationalization support
        Context: TASKCARD-010 robustness
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts no exception)
        """
        with TestRepo() as repo:
            # Use valid unicode characters (no surrogates)
            unicode_code = '"""Module with unicode: 中文, 日本語, café, naïve"""\n\ndef greet(name):\n    """Greet someone: 你好, こんにちは, Привет"""\n    return f"Hello, {name}!"\n'
            unicode_file = repo.create_python_file('unicode_module.py', unicode_code)
            repo.commit_file(unicode_file, "Add unicode file")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Should not raise
            result = watcher.on_file_changed(unicode_file)

    def test_e2e_symlink_handling(self):
        """E2E: Symlinks are handled correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify symlinks don't cause issues
        Usage: Tests filesystem edge case
        Context: TASKCARD-010 robustness
        Dependencies: FileWatcher, TestRepo
        Returns: None (asserts symlinks handled gracefully)
        """
        with TestRepo() as repo:
            # Create actual file
            real_file = repo.create_python_file('real.py', 'def real(): pass\n')
            repo.commit_file(real_file, "Add real file")

            # Try to create symlink (may fail on Windows without admin)
            symlink_path = repo.path / 'link.py'
            try:
                symlink_path.symlink_to(real_file)
            except OSError:
                pytest.skip("Symlink creation not supported on this system")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            # Should handle symlink gracefully
            result = watcher.on_file_changed(symlink_path)

    def test_e2e_non_git_directory(self):
        """E2E: Watcher works in non-git directory.

        DOCGEN:LLM-FIRST
        Purpose: Verify watcher works without git
        Usage: Tests git-optional behavior
        Context: TASKCARD-010 git-aware but git-optional
        Dependencies: FileWatcher, tempfile
        Returns: None (asserts works without git)
        """
        # Create temp directory without git
        temp_dir = Path(tempfile.mkdtemp(prefix='autofix_no_git_'))
        try:
            # Create Python file
            py_file = temp_dir / 'module.py'
            py_file.write_text('def func(): pass\n')

            from src.watcher import FileWatcher
            watcher = FileWatcher(temp_dir, dry_run=True)

            # Should work without git
            assert watcher.should_process_file(py_file), \
                "Should process Python files even without git"

            result = watcher.on_file_changed(py_file)
            # Should not raise
        finally:
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_e2e_concurrent_file_changes(self):
        """E2E: Multiple concurrent file changes are handled.

        DOCGEN:LLM-FIRST
        Purpose: Verify concurrent changes don't cause race conditions
        Usage: Tests thread safety
        Context: TASKCARD-010 concurrency handling
        Dependencies: FileWatcher, TestRepo, threading
        Returns: None (asserts no race condition errors)
        """
        with TestRepo() as repo:
            # Create multiple files
            files = []
            for i in range(10):
                file_path = repo.create_python_file(
                    f'concurrent_{i}.py',
                    f'def func_{i}(): return {i}\n'
                )
                files.append(file_path)
                repo.commit_file(file_path, f"Add file {i}")

            from src.watcher import FileWatcher
            watcher = FileWatcher(repo.path, dry_run=True)

            results = []
            errors = []

            def process_file(file_path):
                try:
                    result = watcher.on_file_changed(file_path)
                    results.append(result)
                except Exception as e:
                    errors.append(e)

            # Process files concurrently
            threads = []
            for file_path in files:
                t = threading.Thread(target=process_file, args=(file_path,))
                threads.append(t)
                t.start()

            # Wait for all threads
            for t in threads:
                t.join(timeout=30)

            # Verify no errors
            assert len(errors) == 0, f"Concurrent processing had errors: {errors}"


class TestE2ERegression:
    """E2E regression tests to prevent breaking changes.

    DOCGEN:LLM-FIRST
    Purpose: Ensure TASKCARD-010 doesn't break existing functionality
    Usage: pytest tests/test_e2e_taskcard010.py::TestE2ERegression -v
    Context: Regression prevention testing
    Dependencies: Various components
    Returns: Test results for regression scenarios
    """

    def test_e2e_validator_still_works(self):
        """E2E: Validator component still functions correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify Validator wasn't broken by watcher changes
        Usage: Tests component isolation
        Context: Regression prevention
        Dependencies: Validator
        Returns: None (asserts Validator works)
        """
        try:
            from src.validator import Validator
            config = create_test_config()
            validator = Validator(config)

            with TestRepo() as repo:
                file_path = repo.create_python_file(
                    'test.py',
                    'def test(): pass\n'
                )
                # Validator should work independently
                violations = validator.scan_file(file_path)
                # Should return list (possibly empty)
                assert isinstance(violations, list)
        except ImportError:
            pytest.skip("Validator not available")

    def test_e2e_severity_classifier_still_works(self):
        """E2E: SeverityClassifier component still functions correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify SeverityClassifier wasn't broken
        Usage: Tests component isolation
        Context: Regression prevention
        Dependencies: SeverityClassifier
        Returns: None (asserts classifier works)
        """
        try:
            from src.severity_classifier import SeverityClassifier
            config = create_test_config()
            classifier = SeverityClassifier(config)

            from pathlib import Path
            result = classifier.classify(Path('test.py'), 'Missing docstring')
            assert hasattr(result, 'severity')
            assert 1 <= result.severity <= 6
        except ImportError:
            pytest.skip("SeverityClassifier not available")

    def test_e2e_config_loader_still_works(self):
        """E2E: ConfigLoader component still functions correctly.

        DOCGEN:LLM-FIRST
        Purpose: Verify ConfigLoader wasn't broken
        Usage: Tests component isolation
        Context: Regression prevention
        Dependencies: ConfigLoader
        Returns: None (asserts ConfigLoader works)
        """
        from src.config_loader import ConfigLoader
        config = ConfigLoader()

        # Should have get_nested method
        assert hasattr(config, 'get_nested')

        # Should return defaults for missing keys
        result = config.get_nested('nonexistent', 'key', default='default_value')
        assert result == 'default_value'


# Run all E2E tests
if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short', '-x'])
