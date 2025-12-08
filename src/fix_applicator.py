"""Applies fixes to single or multiple files atomically.

Ensures multi-file refactors are applied together or rolled back.
Implements temp file strategy for atomic writes and full rollback on failure.
"""

import shutil
import tempfile
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass


@dataclass
class FilePatch:
    """Represents a patch for a single file.

    DOCGEN:LLM-FIRST
    Purpose: Store file patch information for atomic application
    Usage: patch = FilePatch(file_path, old_content, new_content)
    Context: Dataclass used by FixApplicator for multi-file operations
    Dependencies: dataclasses, pathlib.Path
    Returns: FilePatch instance with file path and content changes

    Contains original and modified content for atomic application.
    Used by FixApplicator for multi-file atomic operations.
    """
    file_path: Path
    old_content: str
    new_content: str


class FixApplicator:
    """Applies fixes atomically with validation and rollback capabilities.

    DOCGEN:LLM-FIRST
    Purpose: Provide atomic fix application with validation and rollback
    Usage: applicator = FixApplicator(git_manager); applicator.apply_multi_file(patches)
    Context: Core component of fix application pipeline in src/fix_applicator.py
    Dependencies: FilePatch, PatchGuard, GitManager, tempfile, shutil
    Returns: FixApplicator instance with atomic application methods

    Supports single and multi-file patches with:
    - Pre-validation of all patches
    - Atomic application using temp files
    - Full rollback on any failure
    - Integration with git snapshots
    """

    def __init__(self, git_manager):
        """Initialize applicator with git manager for snapshots.

        DOCGEN:LLM-FIRST
        Purpose: Initialize fix applicator with git integration for snapshots
        Usage: applicator = FixApplicator(git_manager)
        Context: Constructor for FixApplicator in fix application pipeline
        Dependencies: git_manager from src.git_manager
        Returns: FixApplicator instance

        Args:
            git_manager: GitManager instance for creating snapshots
        """
        self.git_manager = git_manager

    def apply_single_file(
        self,
        file_path: Path,
        old_content: str,
        new_content: str
    ) -> bool:
        """Apply fix to a single file atomically.

        DOCGEN:LLM-FIRST
        Purpose: Apply fix to single file with atomic write and validation
        Usage: success = applicator.apply_single_file(file_path, old_content, new_content)
        Context: Used for single-file fixes in the fix pipeline
        Dependencies: pathlib.Path, tempfile, shutil, FilePatch
        Returns: bool indicating success or failure

        Uses temp file strategy:
        1. Create git snapshot
        2. Validate patch
        3. Write to temp file
        4. Atomic rename
        5. Rollback on failure

        Args:
            file_path: Path to file to fix
            old_content: Original file content
            new_content: Fixed file content

        Returns:
            bool: True if fix applied successfully, False otherwise
        """
        patch = FilePatch(
            file_path=file_path,
            old_content=old_content,
            new_content=new_content
        )
        return self.apply_multi_file([patch])

    def apply_multi_file(self, patches: List[FilePatch]) -> bool:
        """Apply multiple patches atomically.

        DOCGEN:LLM-FIRST
        Purpose: Apply multiple patches atomically with all-or-nothing guarantee
        Usage: success = applicator.apply_multi_file([patch1, patch2, patch3])
        Context: Used for multi-file refactoring operations
        Dependencies: FilePatch dataclass, PatchGuard, GitManager
        Returns: bool indicating success (all applied) or failure (all rolled back)

        All-or-nothing guarantee:
        - All patches validated before any are applied
        - All applied together or all rolled back
        - Uses temp files + rename for atomicity

        Args:
            patches: List of FilePatch objects to apply

        Returns:
            bool: True if all patches applied successfully, False otherwise
        """
        if not patches:
            return True

        # Step 1: Create git snapshots for all files
        snapshot_ids = []
        for patch in patches:
            snapshot_id = self.git_manager.create_snapshot(
                patch.file_path,
                reason=f"Multi-file fix ({len(patches)} files)"
            )
            snapshot_ids.append((snapshot_id, patch.file_path))

        # Step 2: Validate all patches before applying any
        if not self.validate_patches(patches):
            # Rollback all snapshots
            self.rollback_changes(snapshot_ids)
            return False

        # Step 3: Apply all patches atomically
        temp_files = []
        try:
            # Write all to temp files
            for patch in patches:
                temp_path = self._atomic_write(patch)
                temp_files.append((temp_path, patch.file_path))

            # Atomic rename all at once
            for temp_path, target_path in temp_files:
                shutil.move(str(temp_path), str(target_path))
                print(f"  [+] Applied: {target_path.name}")

            return True

        except Exception as e:
            print(f"  [-] Application failed: {e}")
            # Rollback all snapshots
            self.rollback_changes(snapshot_ids)
            return False

        finally:
            # Cleanup temp files
            for temp_path, _ in temp_files:
                if temp_path.exists():
                    temp_path.unlink()

    def rollback_changes(self, snapshot_ids: List[tuple]) -> None:
        """Revert failed fixes using git snapshots.

        DOCGEN:LLM-FIRST
        Purpose: Rollback failed fixes by restoring git snapshots
        Usage: applicator.rollback_changes(snapshot_ids)
        Context: Called when patch application fails to restore original state
        Dependencies: GitManager for snapshot restoration
        Returns: None (prints rollback status)

        Restores all files to their state before fix attempt.

        Args:
            snapshot_ids: List of (snapshot_id, file_path) tuples to rollback
        """
        print(f"  [~] Rolling back {len(snapshot_ids)} snapshots...")
        for snapshot_id, file_path in snapshot_ids:
            try:
                self.git_manager.rollback_snapshot(snapshot_id)
                print(f"  ↩️  Rolled back: {file_path.name}")
            except Exception as e:
                print(f"  [!]  Rollback failed for {file_path.name}: {e}")

    def validate_patches(self, patches: List[FilePatch]) -> bool:
        """Pre-check all patches before application.

        DOCGEN:LLM-FIRST
        Purpose: Pre-validate all patches before applying any changes
        Usage: is_valid = applicator.validate_patches(patches)
        Context: Called before atomic application to catch issues early
        Dependencies: PatchGuard for validation logic
        Returns: bool indicating if all patches are valid

        Validates:
        - Patch size limits
        - Syntax correctness
        - Import preservation
        - Docstring requirements

        Args:
            patches: List of FilePatch objects to validate

        Returns:
            bool: True if all patches valid, False if any invalid
        """
        from src.patch_guard import PatchGuard

        guard = PatchGuard({})

        for patch in patches:
            validation = guard.validate_patch(
                patch.file_path,
                patch.old_content,
                patch.new_content
            )
            if not validation.valid:
                print(
                    f"  [STOP] Patch validation failed for {patch.file_path.name}: "
                    f"{validation.reason}"
                )
                return False

        return True

    def _atomic_write(self, patch: FilePatch) -> Path:
        """Write content to temp file for atomic operation.

        DOCGEN:LLM-FIRST
        Purpose: Write content to temp file for atomic rename strategy
        Usage: temp_path = applicator._atomic_write(patch)
        Context: Internal method for atomic file operations
        Dependencies: tempfile, pathlib.Path, os
        Returns: Path object pointing to temp file

        Creates temp file with same extension as target.
        Enables atomic rename for safe application.

        Args:
            patch: FilePatch with new content to write

        Returns:
            Path: Path to temp file
        """
        # Create temp file with same extension
        temp_fd, temp_path_str = tempfile.mkstemp(
            suffix=patch.file_path.suffix,
            prefix=f"{patch.file_path.stem}_"
        )

        # Close the file descriptor first (Windows requirement)
        import os
        os.close(temp_fd)

        # Write new content
        with open(temp_path_str, 'w', encoding='utf-8') as f:
            f.write(patch.new_content)

        return Path(temp_path_str)
