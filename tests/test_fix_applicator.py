"""Tests for fix_applicator module.

Test coverage:
- Single file application
- Multi-file atomic application
- Rollback on failure
- Validation before apply
- Atomic write operations
"""

import tempfile
import pytest
from pathlib import Path
from unittest.mock import Mock, MagicMock, patch, call
from src.fix_applicator import FixApplicator, FilePatch


class TestFilePatch:
    """Tests for FilePatch dataclass."""

    def test_file_patch_creation(self):
        """Test FilePatch instantiation."""
        patch = FilePatch(
            file_path=Path("test.py"),
            old_content="old",
            new_content="new"
        )
        assert patch.file_path == Path("test.py")
        assert patch.old_content == "old"
        assert patch.new_content == "new"


class TestFixApplicator:
    """Tests for FixApplicator class."""

    @pytest.fixture
    def mock_git_manager(self):
        """Create mock GitManager."""
        mock = Mock()
        mock.create_snapshot = Mock(return_value="snapshot_123")
        mock.rollback_snapshot = Mock()
        return mock

    @pytest.fixture
    def applicator(self, mock_git_manager):
        """Create FixApplicator instance."""
        return FixApplicator(mock_git_manager)

    @pytest.fixture
    def temp_file(self):
        """Create temporary test file."""
        with tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.py',
            delete=False,
            encoding='utf-8'
        ) as f:
            f.write("original content\n")
            temp_path = Path(f.name)

        yield temp_path

        # Cleanup
        if temp_path.exists():
            temp_path.unlink()

    def test_init(self, mock_git_manager):
        """Test FixApplicator initialization."""
        applicator = FixApplicator(mock_git_manager)
        assert applicator.git_manager == mock_git_manager

    def test_apply_single_file_success(self, applicator, temp_file, mock_git_manager):
        """Test successful single file application."""
        old_content = temp_file.read_text()
        new_content = "fixed content\n"

        with patch('src.patch_guard.PatchGuard') as mock_guard_class:
            # Mock validation to succeed
            mock_guard = MagicMock()
            mock_validation = MagicMock()
            mock_validation.valid = True
            mock_guard.validate_patch.return_value = mock_validation
            mock_guard_class.return_value = mock_guard

            success = applicator.apply_single_file(
                temp_file,
                old_content,
                new_content
            )

        assert success is True
        assert temp_file.read_text() == new_content
        mock_git_manager.create_snapshot.assert_called_once()

    def test_apply_single_file_validation_failure(
        self,
        applicator,
        temp_file,
        mock_git_manager
    ):
        """Test single file application with validation failure."""
        old_content = temp_file.read_text()
        new_content = "invalid content\n"

        with patch('src.patch_guard.PatchGuard') as mock_guard_class:
            # Mock validation to fail
            mock_guard = MagicMock()
            mock_validation = MagicMock()
            mock_validation.valid = False
            mock_validation.reason = "Syntax error"
            mock_guard.validate_patch.return_value = mock_validation
            mock_guard_class.return_value = mock_guard

            success = applicator.apply_single_file(
                temp_file,
                old_content,
                new_content
            )

        assert success is False
        # Original content should be preserved
        assert temp_file.read_text() == old_content
        mock_git_manager.rollback_snapshot.assert_called_once()

    def test_apply_multi_file_success(self, applicator, mock_git_manager):
        """Test successful multi-file atomic application."""
        # Create multiple temp files
        temp_files = []
        patches = []

        try:
            for i in range(3):
                with tempfile.NamedTemporaryFile(
                    mode='w',
                    suffix='.py',
                    delete=False,
                    encoding='utf-8'
                ) as f:
                    f.write(f"original {i}\n")
                    temp_path = Path(f.name)
                    temp_files.append(temp_path)

                    patches.append(FilePatch(
                        file_path=temp_path,
                        old_content=f"original {i}\n",
                        new_content=f"fixed {i}\n"
                    ))

            with patch('src.patch_guard.PatchGuard') as mock_guard_class:
                # Mock validation to succeed
                mock_guard = MagicMock()
                mock_validation = MagicMock()
                mock_validation.valid = True
                mock_guard.validate_patch.return_value = mock_validation
                mock_guard_class.return_value = mock_guard

                success = applicator.apply_multi_file(patches)

            assert success is True

            # Verify all files updated
            for i, temp_file in enumerate(temp_files):
                assert temp_file.read_text() == f"fixed {i}\n"

            # Verify snapshots created
            assert mock_git_manager.create_snapshot.call_count == 3

        finally:
            # Cleanup
            for temp_file in temp_files:
                if temp_file.exists():
                    temp_file.unlink()

    def test_apply_multi_file_rollback_on_failure(
        self,
        applicator,
        mock_git_manager
    ):
        """Test multi-file rollback when one patch fails validation."""
        # Create multiple temp files
        temp_files = []
        patches = []

        try:
            for i in range(3):
                with tempfile.NamedTemporaryFile(
                    mode='w',
                    suffix='.py',
                    delete=False,
                    encoding='utf-8'
                ) as f:
                    original_content = f"original {i}\n"
                    f.write(original_content)
                    temp_path = Path(f.name)
                    temp_files.append(temp_path)

                    patches.append(FilePatch(
                        file_path=temp_path,
                        old_content=original_content,
                        new_content=f"fixed {i}\n"
                    ))

            with patch('src.patch_guard.PatchGuard') as mock_guard_class:
                # Mock validation: first succeeds, second fails
                mock_guard = MagicMock()

                def validate_side_effect(file_path, old_content, new_content):
                    mock_validation = MagicMock()
                    # Second patch fails
                    if "original 1" in old_content:
                        mock_validation.valid = False
                        mock_validation.reason = "Validation error"
                    else:
                        mock_validation.valid = True
                    return mock_validation

                mock_guard.validate_patch.side_effect = validate_side_effect
                mock_guard_class.return_value = mock_guard

                success = applicator.apply_multi_file(patches)

            assert success is False

            # Verify all files preserved (rollback)
            for i, temp_file in enumerate(temp_files):
                assert temp_file.read_text() == f"original {i}\n"

            # Verify rollback called for all snapshots
            assert mock_git_manager.rollback_snapshot.call_count == 3

        finally:
            # Cleanup
            for temp_file in temp_files:
                if temp_file.exists():
                    temp_file.unlink()

    def test_apply_multi_file_empty_list(self, applicator):
        """Test applying empty patch list."""
        success = applicator.apply_multi_file([])
        assert success is True

    def test_validate_patches_all_valid(self, applicator):
        """Test patch validation with all valid patches."""
        patches = [
            FilePatch(
                file_path=Path("test1.py"),
                old_content="old1",
                new_content="new1"
            ),
            FilePatch(
                file_path=Path("test2.py"),
                old_content="old2",
                new_content="new2"
            )
        ]

        with patch('src.patch_guard.PatchGuard') as mock_guard_class:
            mock_guard = MagicMock()
            mock_validation = MagicMock()
            mock_validation.valid = True
            mock_guard.validate_patch.return_value = mock_validation
            mock_guard_class.return_value = mock_guard

            result = applicator.validate_patches(patches)

        assert result is True
        assert mock_guard.validate_patch.call_count == 2

    def test_validate_patches_one_invalid(self, applicator):
        """Test patch validation with one invalid patch."""
        patches = [
            FilePatch(
                file_path=Path("test1.py"),
                old_content="old1",
                new_content="new1"
            ),
            FilePatch(
                file_path=Path("test2.py"),
                old_content="old2",
                new_content="invalid"
            )
        ]

        with patch('src.patch_guard.PatchGuard') as mock_guard_class:
            mock_guard = MagicMock()

            def validate_side_effect(file_path, old_content, new_content):
                mock_validation = MagicMock()
                if new_content == "invalid":
                    mock_validation.valid = False
                    mock_validation.reason = "Syntax error"
                else:
                    mock_validation.valid = True
                return mock_validation

            mock_guard.validate_patch.side_effect = validate_side_effect
            mock_guard_class.return_value = mock_guard

            result = applicator.validate_patches(patches)

        assert result is False

    def test_rollback_changes(self, applicator, mock_git_manager):
        """Test rollback of multiple snapshots."""
        snapshot_ids = [
            ("snapshot_1", Path("file1.py")),
            ("snapshot_2", Path("file2.py")),
            ("snapshot_3", Path("file3.py"))
        ]

        applicator.rollback_changes(snapshot_ids)

        assert mock_git_manager.rollback_snapshot.call_count == 3
        mock_git_manager.rollback_snapshot.assert_has_calls([
            call("snapshot_1"),
            call("snapshot_2"),
            call("snapshot_3")
        ])

    def test_rollback_changes_with_error(self, applicator, mock_git_manager):
        """Test rollback continues even if one rollback fails."""
        snapshot_ids = [
            ("snapshot_1", Path("file1.py")),
            ("snapshot_2", Path("file2.py")),
            ("snapshot_3", Path("file3.py"))
        ]

        # Second rollback fails
        def rollback_side_effect(snapshot_id):
            if snapshot_id == "snapshot_2":
                raise Exception("Rollback failed")

        mock_git_manager.rollback_snapshot.side_effect = rollback_side_effect

        # Should not raise exception
        applicator.rollback_changes(snapshot_ids)

        # All rollbacks attempted
        assert mock_git_manager.rollback_snapshot.call_count == 3

    def test_atomic_write(self, applicator):
        """Test atomic write creates temp file."""
        patch = FilePatch(
            file_path=Path("test.py"),
            old_content="old",
            new_content="new content\n"
        )

        temp_path = applicator._atomic_write(patch)

        try:
            assert temp_path.exists()
            assert temp_path.suffix == ".py"
            assert temp_path.read_text() == "new content\n"
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def test_atomic_write_preserves_extension(self, applicator):
        """Test atomic write preserves file extension."""
        patch = FilePatch(
            file_path=Path("config.yaml"),
            old_content="old",
            new_content="new: value\n"
        )

        temp_path = applicator._atomic_write(patch)

        try:
            assert temp_path.suffix == ".yaml"
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def test_apply_multi_file_atomicity(self, applicator, mock_git_manager):
        """Test that multi-file application is atomic (all-or-nothing)."""
        temp_files = []
        patches = []

        try:
            # Create 3 temp files
            for i in range(3):
                with tempfile.NamedTemporaryFile(
                    mode='w',
                    suffix='.py',
                    delete=False,
                    encoding='utf-8'
                ) as f:
                    original = f"original {i}\n"
                    f.write(original)
                    temp_path = Path(f.name)
                    temp_files.append(temp_path)

                    patches.append(FilePatch(
                        file_path=temp_path,
                        old_content=original,
                        new_content=f"fixed {i}\n"
                    ))

            with patch('src.patch_guard.PatchGuard') as mock_guard_class:
                mock_guard = MagicMock()
                mock_validation = MagicMock()
                mock_validation.valid = True
                mock_guard.validate_patch.return_value = mock_validation
                mock_guard_class.return_value = mock_guard

                # Simulate failure during application
                original_move = __import__('shutil').move
                call_count = [0]

                def failing_move(src, dst):
                    call_count[0] += 1
                    # Fail on third move
                    if call_count[0] == 3:
                        raise IOError("Simulated disk error")
                    return original_move(src, dst)

                with patch('shutil.move', side_effect=failing_move):
                    success = applicator.apply_multi_file(patches)

            assert success is False

            # Verify rollback was called for all snapshots
            assert mock_git_manager.rollback_snapshot.call_count == 3

        finally:
            # Cleanup
            for temp_file in temp_files:
                if temp_file.exists():
                    temp_file.unlink()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
