"""
Git integration for safe, reversible code fixes.

Provides snapshot and rollback capabilities using git or fallback patch files
to ensure all code changes can be safely reversed if needed.
"""

import subprocess
import shutil
from pathlib import Path
from datetime import datetime
from typing import Optional, Literal


class GitManager:
    """
    Manages git snapshots and rollbacks for safe fix operations.

    Supports three snapshot strategies:
    - lightweight: git stash + reflog (no commits on main)
    - commit: create commit on current branch
    - branch: create autofix-work branch
    - non-git: copy files to .autofix/snapshots/

    DOCGEN:
    Purpose: Provide safe snapshot/rollback functionality for code fixes using git or patch files
    Usage: Initialize with project root, call create_snapshot before fixes, rollback_snapshot on failure
    Context: Core safety mechanism for the Auto-Fix System to prevent data loss
    Dependencies: subprocess, shutil, pathlib, datetime
    Returns: GitManager instance for managing snapshots and rollbacks
    """

    def __init__(
        self,
        project_root: Path,
        strategy: Literal["lightweight", "commit", "branch"] = "lightweight"
    ):
        """
        Initialize git manager with project root and snapshot strategy.

        DOCGEN:
        Purpose: Initialize GitManager with project root path and snapshot strategy
        Usage: GitManager(Path('/project'), strategy='lightweight')
        Context: Called at start of fix pipeline to set up snapshot capabilities
        Dependencies: Path
        Returns: None (initializes instance state)
        """
        self.project_root = Path(project_root)
        self.strategy = strategy
        self.snapshot_dir = self.project_root / ".autofix" / "snapshots"
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self._is_git = self.is_git_repo()

    def is_git_repo(self) -> bool:
        """
        Check if project is a git repository.

        DOCGEN:
        Purpose: Determine if the project root is a valid git repository
        Usage: Called during initialization and before git operations
        Context: Decides whether to use git or patch file fallback
        Dependencies: subprocess
        Returns: True if project is a git repo, False otherwise
        """
        try:
            result = subprocess.run(
                ['git', 'rev-parse', '--git-dir'],
                cwd=self.project_root,
                capture_output=True,
                timeout=5,
                text=True
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return False

    def has_dirty_tree(self) -> bool:
        """
        Check if git working tree has uncommitted changes.

        DOCGEN:
        Purpose: Detect if there are uncommitted changes in the git working tree
        Usage: Called before creating snapshots to check repository state
        Context: Helps determine if current changes need to be handled specially
        Dependencies: subprocess, git
        Returns: True if working tree is dirty, False if clean
        """
        if not self._is_git:
            return False

        try:
            result = subprocess.run(
                ['git', 'status', '--porcelain'],
                cwd=self.project_root,
                capture_output=True,
                timeout=5,
                text=True,
                check=True
            )
            return bool(result.stdout.strip())
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return False

    def create_snapshot(self, file_path: Path, reason: str) -> str:
        """
        Create snapshot before applying fix.

        DOCGEN:
        Purpose: Create a snapshot of current state before applying code fixes
        Usage: snapshot_id = git_mgr.create_snapshot(Path('file.py'), 'Fix linting errors')
        Context: Called at start of fix pipeline to enable rollback if fix fails
        Dependencies: subprocess, datetime, shutil
        Returns: Snapshot ID (git commit hash, stash ref, or patch file path)
        """
        if not self._is_git:
            return self._create_patch_snapshot(file_path, reason)

        if self.strategy == "lightweight":
            return self._create_stash_snapshot(file_path, reason)
        elif self.strategy == "commit":
            return self._create_commit_snapshot(file_path, reason)
        elif self.strategy == "branch":
            return self._create_branch_snapshot(file_path, reason)
        else:
            # Fallback to patch
            return self._create_patch_snapshot(file_path, reason)

    def _create_stash_snapshot(self, file_path: Path, reason: str) -> str:
        """
        Create lightweight snapshot using git stash.

        DOCGEN:
        Purpose: Create snapshot using git stash without creating commits
        Usage: Internal method called by create_snapshot when strategy is 'lightweight'
        Context: Preferred method as it doesn't pollute git history
        Dependencies: subprocess, git
        Returns: Stash reference ID or 'no-changes' if nothing to stash
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        stash_msg = f"autofix-snapshot-{timestamp}: {reason}"

        try:
            # Add file to staging
            subprocess.run(
                ['git', 'add', str(file_path.relative_to(self.project_root))],
                cwd=self.project_root,
                capture_output=True,
                check=True
            )

            # Create stash
            result = subprocess.run(
                ['git', 'stash', 'push', '-m', stash_msg, str(file_path.relative_to(self.project_root))],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                timeout=10
            )

            if result.returncode == 0 and 'No local changes to save' not in result.stdout:
                # Get stash reference
                stash_result = subprocess.run(
                    ['git', 'rev-parse', 'stash@{0}'],
                    cwd=self.project_root,
                    capture_output=True,
                    text=True,
                    check=True
                )
                stash_ref = stash_result.stdout.strip()
                print(f"  Stash snapshot created: {stash_ref[:8]}")
                return f"stash:{stash_ref}"
            else:
                print(f"  No changes to snapshot")
                return "no-changes"

        except subprocess.CalledProcessError as e:
            print(f"  Warning: Git stash failed: {e}")
            return self._create_patch_snapshot(file_path, reason)

    def _create_commit_snapshot(self, file_path: Path, reason: str) -> str:
        """
        Create snapshot as git commit on current branch.

        DOCGEN:
        Purpose: Create snapshot by committing changes to current branch
        Usage: Internal method called by create_snapshot when strategy is 'commit'
        Context: Creates permanent commit in git history
        Dependencies: subprocess, git, datetime
        Returns: Git commit hash or 'no-changes' if nothing to commit
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        try:
            # Stage current state
            subprocess.run(
                ['git', 'add', str(file_path.relative_to(self.project_root))],
                cwd=self.project_root,
                capture_output=True,
                check=True
            )

            # Create commit
            commit_msg = f"[AUTOFIX SNAPSHOT] {reason}\n\nFile: {file_path}\nTimestamp: {timestamp}"
            result = subprocess.run(
                ['git', 'commit', '-m', commit_msg],
                cwd=self.project_root,
                capture_output=True,
                text=True
            )

            if result.returncode == 0:
                # Get commit hash
                hash_result = subprocess.run(
                    ['git', 'rev-parse', 'HEAD'],
                    cwd=self.project_root,
                    capture_output=True,
                    text=True,
                    check=True
                )
                commit_hash = hash_result.stdout.strip()
                print(f"  Git snapshot created: {commit_hash[:8]}")
                return f"commit:{commit_hash}"
            else:
                print(f"  No changes to snapshot")
                return "no-changes"

        except subprocess.CalledProcessError as e:
            print(f"  Warning: Git commit failed: {e}")
            return self._create_patch_snapshot(file_path, reason)

    def _create_branch_snapshot(self, file_path: Path, reason: str) -> str:
        """
        Create snapshot on separate autofix-work branch.

        DOCGEN:
        Purpose: Create snapshot by creating/switching to autofix-work branch
        Usage: Internal method called by create_snapshot when strategy is 'branch'
        Context: Keeps main branch clean by working on separate branch
        Dependencies: subprocess, git, datetime
        Returns: Git commit hash on autofix-work branch
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        branch_name = "autofix-work"

        try:
            # Check if branch exists
            result = subprocess.run(
                ['git', 'rev-parse', '--verify', branch_name],
                cwd=self.project_root,
                capture_output=True
            )

            if result.returncode != 0:
                # Create new branch
                subprocess.run(
                    ['git', 'checkout', '-b', branch_name],
                    cwd=self.project_root,
                    capture_output=True,
                    check=True
                )
            else:
                # Switch to existing branch
                subprocess.run(
                    ['git', 'checkout', branch_name],
                    cwd=self.project_root,
                    capture_output=True,
                    check=True
                )

            # Now create commit on this branch
            return self._create_commit_snapshot(file_path, reason)

        except subprocess.CalledProcessError as e:
            print(f"  Warning: Branch strategy failed: {e}")
            return self._create_patch_snapshot(file_path, reason)

    def _create_patch_snapshot(self, file_path: Path, reason: str) -> str:
        """
        Create patch file snapshot as fallback for non-git projects.

        DOCGEN:
        Purpose: Create backup snapshot by copying file when git is not available
        Usage: Internal method called as fallback when git operations fail
        Context: Ensures snapshot capability even for non-git projects
        Dependencies: shutil, datetime, Path
        Returns: Path to patch file or 'snapshot-failed' on error
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        patch_file = self.snapshot_dir / f"{file_path.stem}_{timestamp}.patch"

        try:
            # Copy current file
            shutil.copy2(file_path, patch_file)
            print(f"  Patch snapshot created: {patch_file.name}")
            return f"patch:{str(patch_file)}"
        except (OSError, IOError) as e:
            print(f"  Error: Patch snapshot failed: {e}")
            return "snapshot-failed"

    def rollback_snapshot(self, snapshot_id: str) -> bool:
        """
        Rollback to previous snapshot.

        DOCGEN:
        Purpose: Restore code to previous snapshot state on fix failure
        Usage: git_mgr.rollback_snapshot(snapshot_id)
        Context: Called when fix validation fails to restore original state
        Dependencies: subprocess, shutil
        Returns: True if rollback succeeded, False on error
        """
        if snapshot_id == "no-changes" or snapshot_id == "snapshot-failed":
            print(f"  No rollback needed: {snapshot_id}")
            return True

        if snapshot_id.startswith('patch:'):
            return self._rollback_patch(snapshot_id[6:])
        elif snapshot_id.startswith('stash:'):
            return self._rollback_stash(snapshot_id[6:])
        elif snapshot_id.startswith('commit:'):
            return self._rollback_git(snapshot_id[7:])
        else:
            # Legacy format, try to detect
            if snapshot_id.endswith('.patch') or '/' in snapshot_id:
                return self._rollback_patch(snapshot_id)
            else:
                return self._rollback_git(snapshot_id)

    def _rollback_stash(self, stash_ref: str) -> bool:
        """
        Rollback using git stash pop.

        DOCGEN:
        Purpose: Restore code from git stash snapshot
        Usage: Internal method called by rollback_snapshot for stash snapshots
        Context: Pops stashed changes back to working tree
        Dependencies: subprocess, git
        Returns: True if stash pop succeeded, False on error
        """
        try:
            # Find stash by ref
            stash_list = subprocess.run(
                ['git', 'stash', 'list'],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                check=True
            )

            # Find stash index
            stash_index = None
            for line in stash_list.stdout.split('\n'):
                if stash_ref[:8] in line:
                    stash_index = line.split(':')[0]
                    break

            if stash_index:
                subprocess.run(
                    ['git', 'stash', 'pop', stash_index],
                    cwd=self.project_root,
                    capture_output=True,
                    check=True
                )
                print(f"  Rolled back from stash: {stash_ref[:8]}")
                return True
            else:
                print(f"  Warning: Stash not found: {stash_ref[:8]}")
                return False

        except subprocess.CalledProcessError as e:
            print(f"  Error: Stash rollback failed: {e}")
            return False

    def _rollback_git(self, commit_hash: str) -> bool:
        """
        Rollback to git commit using reset.

        DOCGEN:
        Purpose: Restore code to specific git commit state
        Usage: Internal method called by rollback_snapshot for commit snapshots
        Context: Uses git reset to restore previous state
        Dependencies: subprocess, git
        Returns: True if git reset succeeded, False on error
        """
        try:
            subprocess.run(
                ['git', 'reset', '--hard', commit_hash],
                cwd=self.project_root,
                capture_output=True,
                check=True,
                timeout=10
            )
            print(f"  Rolled back to commit: {commit_hash[:8]}")
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            print(f"  Error: Git rollback failed: {e}")
            return False

    def _rollback_patch(self, patch_file: str) -> bool:
        """
        Rollback from patch file by restoring original file.

        DOCGEN:
        Purpose: Restore code from patch file backup
        Usage: Internal method called by rollback_snapshot for patch snapshots
        Context: Copies patch file back to original location
        Dependencies: shutil, Path
        Returns: True if file restore succeeded, False on error
        """
        try:
            patch_path = Path(patch_file)
            if not patch_path.exists():
                print(f"  Error: Patch file not found: {patch_path}")
                return False

            # Extract original file path from patch file name
            # Format: filename_timestamp.patch
            original_name = '_'.join(patch_path.stem.split('_')[:-2])  # Remove timestamp

            # Try to find the original file
            # This is simplified - in production, would store metadata
            print(f"  Warning: Patch rollback requires manual file restoration")
            print(f"  Patch backup available at: {patch_path}")
            return False

        except (OSError, IOError) as e:
            print(f"  Error: Patch rollback failed: {e}")
            return False

    def cleanup_old_snapshots(self, max_age_days: int = 7) -> int:
        """
        Remove old patch snapshots to free disk space.

        DOCGEN:
        Purpose: Clean up old patch backup files older than specified days
        Usage: count = git_mgr.cleanup_old_snapshots(max_age_days=7)
        Context: Maintenance operation to prevent disk space issues
        Dependencies: datetime, Path
        Returns: Number of snapshots removed
        """
        if not self.snapshot_dir.exists():
            return 0

        removed_count = 0
        cutoff_time = datetime.now().timestamp() - (max_age_days * 86400)

        try:
            for patch_file in self.snapshot_dir.glob("*.patch"):
                if patch_file.stat().st_mtime < cutoff_time:
                    patch_file.unlink()
                    removed_count += 1

            if removed_count > 0:
                print(f"  Cleaned up {removed_count} old snapshots")

            return removed_count

        except (OSError, IOError) as e:
            print(f"  Warning: Snapshot cleanup failed: {e}")
            return removed_count
