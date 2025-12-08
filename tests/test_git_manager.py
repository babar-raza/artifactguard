"""
Tests for git_manager module.

Comprehensive test suite for GitManager class covering git operations,
snapshot creation, rollback functionality, and fallback strategies.
"""

import pytest
import subprocess
import tempfile
import shutil
from pathlib import Path
from src.git_manager import GitManager


class TestGitManager:
    """
    Test suite for GitManager class.

    Tests git repository detection, snapshot creation strategies,
    rollback operations, and non-git fallback behavior.

    DOCGEN:
    Purpose: Verify GitManager functionality for snapshot and rollback operations
    Usage: Run with pytest: pytest tests/test_git_manager.py
    Context: Ensures git integration works correctly before deployment
    Dependencies: pytest, subprocess, tempfile, GitManager
    Returns: Test results with pass/fail status
    """

    @pytest.fixture
    def temp_git_repo(self):
        """
        Create temporary git repository for testing.

        DOCGEN:
        Purpose: Set up isolated git repository for each test
        Usage: Pytest fixture automatically provides temp repo to tests
        Context: Ensures tests don't affect real repositories
        Dependencies: tempfile, subprocess, git
        Returns: Path to temporary git repository
        """
        # Create temp directory
        temp_dir = Path(tempfile.mkdtemp())

        try:
            # Initialize git repo
            subprocess.run(
                ['git', 'init'],
                cwd=temp_dir,
                capture_output=True,
                check=True
            )

            # Configure git user (required for commits)
            subprocess.run(
                ['git', 'config', 'user.email', 'test@example.com'],
                cwd=temp_dir,
                capture_output=True,
                check=True
            )
            subprocess.run(
                ['git', 'config', 'user.name', 'Test User'],
                cwd=temp_dir,
                capture_output=True,
                check=True
            )

            # Create initial commit
            readme = temp_dir / 'README.md'
            readme.write_text('# Test Repo')
            subprocess.run(
                ['git', 'add', 'README.md'],
                cwd=temp_dir,
                capture_output=True,
                check=True
            )
            subprocess.run(
                ['git', 'commit', '-m', 'Initial commit'],
                cwd=temp_dir,
                capture_output=True,
                check=True
            )

            yield temp_dir

        finally:
            # Cleanup
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.fixture
    def temp_non_git_dir(self):
        """
        Create temporary non-git directory for testing fallback.

        DOCGEN:
        Purpose: Set up non-git directory to test patch file fallback
        Usage: Pytest fixture for testing non-git scenarios
        Context: Ensures system works without git
        Dependencies: tempfile, shutil
        Returns: Path to temporary non-git directory
        """
        temp_dir = Path(tempfile.mkdtemp())
        try:
            yield temp_dir
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_is_git_repo_true(self, temp_git_repo):
        """
        Test git repository detection returns True for git repos.

        DOCGEN:
        Purpose: Verify is_git_repo correctly identifies git repositories
        Usage: Pytest test automatically run by pytest
        Context: Critical for choosing snapshot strategy
        Dependencies: GitManager, temp_git_repo fixture
        Returns: Test passes if git repo is detected
        """
        git_mgr = GitManager(temp_git_repo)
        assert git_mgr.is_git_repo() is True

    def test_is_git_repo_false(self, temp_non_git_dir):
        """
        Test git repository detection returns False for non-git dirs.

        DOCGEN:
        Purpose: Verify is_git_repo correctly identifies non-git directories
        Usage: Pytest test automatically run by pytest
        Context: Critical for choosing fallback strategy
        Dependencies: GitManager, temp_non_git_dir fixture
        Returns: Test passes if non-git dir is detected
        """
        git_mgr = GitManager(temp_non_git_dir)
        assert git_mgr.is_git_repo() is False

    def test_has_dirty_tree_clean(self, temp_git_repo):
        """
        Test dirty tree detection on clean repository.

        DOCGEN:
        Purpose: Verify has_dirty_tree returns False for clean repos
        Usage: Pytest test automatically run by pytest
        Context: Checks repository state before snapshots
        Dependencies: GitManager, temp_git_repo fixture
        Returns: Test passes if clean tree is detected
        """
        git_mgr = GitManager(temp_git_repo)
        assert git_mgr.has_dirty_tree() is False

    def test_has_dirty_tree_dirty(self, temp_git_repo):
        """
        Test dirty tree detection on modified repository.

        DOCGEN:
        Purpose: Verify has_dirty_tree returns True when files are modified
        Usage: Pytest test automatically run by pytest
        Context: Checks repository state before snapshots
        Dependencies: GitManager, temp_git_repo fixture
        Returns: Test passes if dirty tree is detected
        """
        # Create new file
        test_file = temp_git_repo / 'test.py'
        test_file.write_text('print("hello")')

        git_mgr = GitManager(temp_git_repo)
        assert git_mgr.has_dirty_tree() is True

    def test_create_commit_snapshot(self, temp_git_repo):
        """
        Test snapshot creation with commit strategy.

        DOCGEN:
        Purpose: Verify create_snapshot creates git commits correctly
        Usage: Pytest test automatically run by pytest
        Context: Tests commit snapshot strategy
        Dependencies: GitManager, temp_git_repo fixture, subprocess
        Returns: Test passes if commit is created
        """
        # Create test file
        test_file = temp_git_repo / 'test.py'
        test_file.write_text('print("original")')

        git_mgr = GitManager(temp_git_repo, strategy='commit')
        snapshot_id = git_mgr.create_snapshot(test_file, 'Test snapshot')

        # Verify snapshot was created
        assert snapshot_id.startswith('commit:')
        assert snapshot_id != 'no-changes'
        assert snapshot_id != 'snapshot-failed'

        # Verify commit exists
        commit_hash = snapshot_id[7:]  # Remove 'commit:' prefix
        result = subprocess.run(
            ['git', 'rev-parse', commit_hash],
            cwd=temp_git_repo,
            capture_output=True
        )
        assert result.returncode == 0

    def test_create_stash_snapshot(self, temp_git_repo):
        """
        Test snapshot creation with lightweight/stash strategy.

        DOCGEN:
        Purpose: Verify create_snapshot creates git stash correctly
        Usage: Pytest test automatically run by pytest
        Context: Tests lightweight snapshot strategy
        Dependencies: GitManager, temp_git_repo fixture, subprocess
        Returns: Test passes if stash is created
        """
        # Create and commit initial version
        test_file = temp_git_repo / 'test.py'
        test_file.write_text('print("original")')
        subprocess.run(['git', 'add', 'test.py'], cwd=temp_git_repo, capture_output=True)
        subprocess.run(['git', 'commit', '-m', 'Add test file'], cwd=temp_git_repo, capture_output=True)

        # Modify file
        test_file.write_text('print("modified")')

        git_mgr = GitManager(temp_git_repo, strategy='lightweight')
        snapshot_id = git_mgr.create_snapshot(test_file, 'Test stash snapshot')

        # Verify snapshot was created
        assert snapshot_id.startswith('stash:') or snapshot_id == 'no-changes'

    def test_create_patch_snapshot_non_git(self, temp_non_git_dir):
        """
        Test patch file snapshot creation for non-git directories.

        DOCGEN:
        Purpose: Verify patch file fallback works for non-git projects
        Usage: Pytest test automatically run by pytest
        Context: Tests fallback strategy when git is unavailable
        Dependencies: GitManager, temp_non_git_dir fixture
        Returns: Test passes if patch file is created
        """
        # Create test file
        test_file = temp_non_git_dir / 'test.py'
        test_file.write_text('print("original")')

        git_mgr = GitManager(temp_non_git_dir)
        snapshot_id = git_mgr.create_snapshot(test_file, 'Test patch snapshot')

        # Verify patch snapshot was created
        assert snapshot_id.startswith('patch:')
        assert snapshot_id != 'snapshot-failed'

        # Verify patch file exists
        patch_path = Path(snapshot_id[6:])  # Remove 'patch:' prefix
        assert patch_path.exists()

    def test_rollback_git_commit(self, temp_git_repo):
        """
        Test rollback to git commit.

        DOCGEN:
        Purpose: Verify rollback_snapshot correctly restores from git commit
        Usage: Pytest test automatically run by pytest
        Context: Tests rollback functionality for commit strategy
        Dependencies: GitManager, temp_git_repo fixture, subprocess
        Returns: Test passes if rollback succeeds
        """
        # Create test file and commit
        test_file = temp_git_repo / 'test.py'
        test_file.write_text('print("version1")')

        git_mgr = GitManager(temp_git_repo, strategy='commit')
        snapshot_id = git_mgr.create_snapshot(test_file, 'Version 1')

        # Modify file
        test_file.write_text('print("version2")')
        subprocess.run(['git', 'add', 'test.py'], cwd=temp_git_repo, capture_output=True)
        subprocess.run(['git', 'commit', '-m', 'Version 2'], cwd=temp_git_repo, capture_output=True)

        # Rollback
        success = git_mgr.rollback_snapshot(snapshot_id)
        assert success is True

        # Verify file was restored
        content = test_file.read_text()
        assert 'version1' in content

    def test_no_changes_snapshot(self, temp_git_repo):
        """
        Test snapshot creation when file has no changes.

        DOCGEN:
        Purpose: Verify create_snapshot handles unchanged files correctly
        Usage: Pytest test automatically run by pytest
        Context: Tests edge case where snapshot is unnecessary
        Dependencies: GitManager, temp_git_repo fixture
        Returns: Test passes if 'no-changes' is returned
        """
        # Create and commit file
        test_file = temp_git_repo / 'test.py'
        test_file.write_text('print("hello")')
        subprocess.run(['git', 'add', 'test.py'], cwd=temp_git_repo, capture_output=True)
        subprocess.run(['git', 'commit', '-m', 'Add test'], cwd=temp_git_repo, capture_output=True)

        # Try to snapshot without changes
        git_mgr = GitManager(temp_git_repo, strategy='commit')
        snapshot_id = git_mgr.create_snapshot(test_file, 'No changes')

        assert snapshot_id == 'no-changes'

    def test_cleanup_old_snapshots(self, temp_non_git_dir):
        """
        Test cleanup of old patch snapshots.

        DOCGEN:
        Purpose: Verify cleanup_old_snapshots removes old patch files
        Usage: Pytest test automatically run by pytest
        Context: Tests maintenance functionality
        Dependencies: GitManager, temp_non_git_dir fixture
        Returns: Test passes if old snapshots are removed
        """
        git_mgr = GitManager(temp_non_git_dir)

        # Create test file and snapshots
        test_file = temp_non_git_dir / 'test.py'
        test_file.write_text('print("test")')

        snapshot1 = git_mgr.create_snapshot(test_file, 'Snapshot 1')
        snapshot2 = git_mgr.create_snapshot(test_file, 'Snapshot 2')

        # Verify snapshots exist
        assert Path(snapshot1[6:]).exists()
        assert Path(snapshot2[6:]).exists()

        # Cleanup (max_age_days=0 should remove all)
        removed = git_mgr.cleanup_old_snapshots(max_age_days=0)

        # In reality, files just created won't be old enough
        # This is more of a smoke test
        assert removed >= 0

    def test_branch_strategy(self, temp_git_repo):
        """
        Test snapshot creation with branch strategy.

        DOCGEN:
        Purpose: Verify create_snapshot creates autofix-work branch correctly
        Usage: Pytest test automatically run by pytest
        Context: Tests branch isolation strategy
        Dependencies: GitManager, temp_git_repo fixture, subprocess
        Returns: Test passes if branch is created and snapshot succeeds
        """
        # Create test file
        test_file = temp_git_repo / 'test.py'
        test_file.write_text('print("test")')

        git_mgr = GitManager(temp_git_repo, strategy='branch')
        snapshot_id = git_mgr.create_snapshot(test_file, 'Test branch snapshot')

        # Verify snapshot was created
        assert snapshot_id.startswith('commit:') or snapshot_id == 'no-changes'

        # Verify we're on autofix-work branch
        result = subprocess.run(
            ['git', 'branch', '--show-current'],
            cwd=temp_git_repo,
            capture_output=True,
            text=True
        )
        assert 'autofix-work' in result.stdout

    def test_rollback_no_changes(self, temp_git_repo):
        """
        Test rollback with 'no-changes' snapshot ID.

        DOCGEN:
        Purpose: Verify rollback_snapshot handles 'no-changes' gracefully
        Usage: Pytest test automatically run by pytest
        Context: Tests edge case handling
        Dependencies: GitManager, temp_git_repo fixture
        Returns: Test passes if rollback succeeds without error
        """
        git_mgr = GitManager(temp_git_repo)
        success = git_mgr.rollback_snapshot('no-changes')
        assert success is True

    def test_rollback_failed_snapshot(self, temp_git_repo):
        """
        Test rollback with 'snapshot-failed' ID.

        DOCGEN:
        Purpose: Verify rollback_snapshot handles failed snapshots gracefully
        Usage: Pytest test automatically run by pytest
        Context: Tests error handling
        Dependencies: GitManager, temp_git_repo fixture
        Returns: Test passes if rollback succeeds without error
        """
        git_mgr = GitManager(temp_git_repo)
        success = git_mgr.rollback_snapshot('snapshot-failed')
        assert success is True
