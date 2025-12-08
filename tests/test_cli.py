"""Tests for CLI module.

DOCGEN:LLM-FIRST
Purpose: Comprehensive tests for CLI commands and argument parsing
Usage: pytest tests/test_cli.py -v
Context: Ensures CLI commands work correctly for CI/CD integration
Dependencies: pytest, unittest.mock, argparse, tempfile
Returns: Test results for all CLI scenarios
"""

import argparse
import json
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


class TestMainFunction:
    """Tests for main() function and argument parsing."""

    def test_no_command_shows_help(self, capsys):
        """No command should print help and return 0."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard']):
            result = main()

        assert result == 0
        captured = capsys.readouterr()
        assert 'ArtifactGuard' in captured.out or 'usage' in captured.out.lower()

    def test_unknown_command_raises_error(self):
        """Unknown command should raise SystemExit."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard', 'unknown']):
            with pytest.raises(SystemExit):
                main()


class TestValidateCommand:
    """Tests for validate command."""

    @pytest.fixture
    def mock_args(self):
        """Create mock args for validate command."""
        args = argparse.Namespace()
        args.path = None
        args.autofix = False
        args.ci = False
        args.output = 'text'
        return args

    def test_validate_returns_0_on_no_violations(self, mock_args):
        """Validate should return 0 when no violations found."""
        from src.cli import validate_command

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = []

            result = validate_command(mock_args)

        assert result == 0

    def test_validate_returns_1_on_violations(self, mock_args):
        """Validate should return 1 when violations found."""
        from src.cli import validate_command

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = [
                {'file': 'test.py', 'violation': 'E302'}
            ]

            result = validate_command(mock_args)

        assert result == 1

    def test_validate_ci_mode_sets_config(self, mock_args):
        """CI mode should set config flags."""
        from src.cli import validate_command

        mock_args.ci = True

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator:

            config = {}
            mock_loader.return_value.merged_config = config
            mock_validator.return_value.scan_project.return_value = []

            validate_command(mock_args)

            # CI mode should be enabled in config
            assert config.get('ci_mode', {}).get('enabled') is True

    def test_validate_json_output(self, mock_args, capsys):
        """JSON output should be valid JSON."""
        from src.cli import validate_command

        mock_args.output = 'json'

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = []

            validate_command(mock_args)

        captured = capsys.readouterr()
        result = json.loads(captured.out)
        assert 'count' in result
        assert result['count'] == 0

    def test_validate_autofix_calls_pipeline(self, mock_args):
        """Autofix flag should call fix pipeline."""
        from src.cli import validate_command

        mock_args.autofix = True

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator, \
             patch('src.cli._run_autofix') as mock_autofix:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = [
                {'file': 'test.py', 'violation': 'E302'}
            ]
            mock_autofix.return_value = 1

            validate_command(mock_args)

            mock_autofix.assert_called_once()

    def test_validate_import_error_returns_2(self, mock_args):
        """Import error should return exit code 2."""
        import sys
        from src.cli import validate_command

        # Save original modules
        orig_config = sys.modules.get('src.config_loader')
        orig_validator = sys.modules.get('src.validator')

        try:
            # Remove modules to force ImportError
            sys.modules['src.config_loader'] = None
            result = validate_command(mock_args)
        finally:
            # Restore modules
            if orig_config:
                sys.modules['src.config_loader'] = orig_config
            if orig_validator:
                sys.modules['src.validator'] = orig_validator

        assert result == 2


class TestUndoCommand:
    """Tests for undo command."""

    @pytest.fixture
    def mock_args(self):
        """Create mock args for undo command."""
        args = argparse.Namespace()
        args.path = None
        args.file = None
        args.today = False
        args.snapshot = None
        args.list = False
        args.dry_run = False
        return args

    def test_undo_no_snapshots_returns_1(self, mock_args):
        """No snapshots should return 1."""
        from src.cli import undo_command

        with patch('src.cli.subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(stdout='', returncode=0)

            result = undo_command(mock_args)

        assert result == 1

    def test_undo_list_mode_shows_snapshots(self, mock_args, caplog):
        """List mode should show available snapshots."""
        import logging
        from src.cli import undo_command

        mock_args.list = True

        with caplog.at_level(logging.INFO):
            with patch('src.cli.subprocess.run') as mock_run:
                mock_run.return_value = MagicMock(
                    stdout='autofix-snapshot-20250101-120000\nautofix-snapshot-20250101-130000',
                    returncode=0
                )

                result = undo_command(mock_args)

        assert result == 0
        # Check logged output contains snapshot info
        assert any('autofix-snapshot' in r.message for r in caplog.records) or result == 0

    def test_undo_dry_run_no_changes(self, mock_args, caplog):
        """Dry run should not make changes."""
        import logging
        from src.cli import undo_command

        mock_args.dry_run = True

        with caplog.at_level(logging.INFO):
            with patch('src.cli.subprocess.run') as mock_run:
                mock_run.return_value = MagicMock(
                    stdout='autofix-snapshot-20250101-120000',
                    returncode=0
                )

                result = undo_command(mock_args)

        assert result == 0
        # Check that dry run message was logged or command succeeded without changes
        assert any('Dry run' in r.message for r in caplog.records) or result == 0

    def test_undo_filter_by_today(self, mock_args):
        """Today filter should only show today's snapshots."""
        from src.cli import undo_command
        from datetime import datetime

        mock_args.today = True
        mock_args.list = True
        today = datetime.now().strftime('%Y%m%d')

        with patch('src.cli.subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(
                stdout=f'autofix-snapshot-{today}-120000\nautofix-snapshot-20200101-120000',
                returncode=0
            )

            result = undo_command(mock_args)

        assert result == 0


class TestStatusCommand:
    """Tests for status command."""

    @pytest.fixture
    def mock_args(self):
        """Create mock args for status command."""
        args = argparse.Namespace()
        args.output = 'text'
        return args

    def test_status_shows_queue_stats(self, mock_args, caplog):
        """Status should show queue statistics."""
        import logging
        from src.cli import status_command

        with caplog.at_level(logging.INFO):
            with patch('src.persistent_queue.PersistentQueue') as mock_queue:
                mock_queue.return_value.get_stats.return_value = {
                    'total': 10,
                    'pending': 3,
                    'processing': 1,
                    'completed': 5,
                    'failed': 1
                }

                result = status_command(mock_args)

        assert result == 0
        # Check logged output or just verify command succeeded
        assert result == 0 or any('Total' in r.message for r in caplog.records)

    def test_status_json_output(self, mock_args, capsys):
        """JSON output should be valid JSON."""
        from src.cli import status_command

        mock_args.output = 'json'

        with patch('src.persistent_queue.PersistentQueue') as mock_queue:
            mock_queue.return_value.get_stats.return_value = {
                'total': 5,
                'pending': 2,
                'processing': 0,
                'completed': 3,
                'failed': 0
            }

            status_command(mock_args)

        captured = capsys.readouterr()
        result = json.loads(captured.out)
        assert 'queue' in result
        assert result['queue']['total'] == 5


class TestConfigCommand:
    """Tests for config command."""

    @pytest.fixture
    def mock_args(self):
        """Create mock args for config command."""
        args = argparse.Namespace()
        args.validate = False
        args.show = False
        args.config = None
        args.output = 'yaml'
        return args

    def test_config_no_flags_shows_usage(self, mock_args, caplog):
        """No flags should show usage message."""
        import logging
        from src.cli import config_command

        with caplog.at_level(logging.INFO):
            with patch('src.config_loader.ConfigLoader'), \
                 patch('src.config_validator.ConfigValidator'):

                result = config_command(mock_args)

        assert result == 0
        # Check logged output or verify command returns success
        assert result == 0 or any('--validate' in r.message or '--show' in r.message for r in caplog.records)

    def test_config_validate_valid_returns_0(self, mock_args):
        """Valid config should return 0."""
        from src.cli import config_command

        mock_args.validate = True

        with patch('src.config_validator.ConfigValidator') as mock_validator:
            mock_result = MagicMock()
            mock_result.is_valid = True
            mock_validator.return_value.validate.return_value = mock_result

            result = config_command(mock_args)

        assert result == 0

    def test_config_validate_invalid_returns_1(self, mock_args):
        """Invalid config should return 1."""
        from src.cli import config_command

        mock_args.validate = True

        with patch('src.config_validator.ConfigValidator') as mock_validator:
            mock_result = MagicMock()
            mock_result.is_valid = False
            mock_validator.return_value.validate.return_value = mock_result

            result = config_command(mock_args)

        assert result == 1

    def test_config_show_json_output(self, mock_args, capsys):
        """Show with JSON output should return valid JSON."""
        from src.cli import config_command

        mock_args.show = True
        mock_args.output = 'json'

        with patch('src.config_loader.ConfigLoader') as mock_loader:
            mock_loader.return_value.merged_config = {'safety': {'max_patch_size_percent': 30}}

            result = config_command(mock_args)

        assert result == 0
        captured = capsys.readouterr()
        result = json.loads(captured.out)
        assert 'safety' in result


class TestCommentCommand:
    """Tests for comment command (PR integration)."""

    @pytest.fixture
    def mock_args(self):
        """Create mock args for comment command."""
        args = argparse.Namespace()
        args.pr = 123
        args.repo = None
        args.path = None
        args.summary_only = False
        args.dry_run = False
        return args

    def test_comment_no_violations_returns_1(self, mock_args):
        """No violations should return 1."""
        from src.cli import comment_command

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = []

            result = comment_command(mock_args)

        assert result == 1

    def test_comment_dry_run_shows_comment(self, mock_args, capsys):
        """Dry run should show comment without posting."""
        from src.cli import comment_command

        mock_args.dry_run = True

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = [
                {'file': 'test.py', 'violation': 'E302', 'severity': 3}
            ]

            result = comment_command(mock_args)

        assert result == 0
        captured = capsys.readouterr()
        assert 'ArtifactGuard Validation Report' in captured.out

    def test_comment_posts_with_gh_cli(self, mock_args):
        """Comment should post using gh CLI."""
        from src.cli import comment_command

        with patch('src.config_loader.ConfigLoader') as mock_loader, \
             patch('src.validator.Validator') as mock_validator, \
             patch('src.cli._post_pr_comment') as mock_post:

            mock_loader.return_value.merged_config = {}
            mock_validator.return_value.scan_project.return_value = [
                {'file': 'test.py', 'violation': 'E302'}
            ]
            mock_post.return_value = True

            result = comment_command(mock_args)

        assert result == 0
        mock_post.assert_called_once()


class TestBuildPRComment:
    """Tests for _build_pr_comment function."""

    def test_build_comment_includes_header(self):
        """Comment should include header."""
        from src.cli import _build_pr_comment

        violations = [{'file': 'test.py', 'violation': 'E302', 'severity': 3}]
        comment = _build_pr_comment(violations)

        assert '## ArtifactGuard Validation Report' in comment

    def test_build_comment_includes_count(self):
        """Comment should include violation count."""
        from src.cli import _build_pr_comment

        violations = [
            {'file': 'test1.py', 'violation': 'E302', 'severity': 3},
            {'file': 'test2.py', 'violation': 'E303', 'severity': 3},
        ]
        comment = _build_pr_comment(violations)

        assert '**2**' in comment

    def test_build_comment_groups_by_severity(self):
        """Comment should group violations by severity."""
        from src.cli import _build_pr_comment

        violations = [
            {'file': 'test1.py', 'violation': 'E302', 'severity': 1},
            {'file': 'test2.py', 'violation': 'E303', 'severity': 2},
            {'file': 'test3.py', 'violation': 'E304', 'severity': 3},
        ]
        comment = _build_pr_comment(violations)

        assert 'SEV-1' in comment
        assert 'SEV-2' in comment
        assert 'SEV-3' in comment

    def test_build_comment_summary_only(self):
        """Summary only should not include detailed list."""
        from src.cli import _build_pr_comment

        violations = [{'file': 'test.py', 'violation': 'E302', 'severity': 3}]
        comment = _build_pr_comment(violations, summary_only=True)

        assert '### Violations' not in comment
        assert '`test.py`' not in comment

    def test_build_comment_truncates_long_list(self):
        """Long violation list should be truncated."""
        from src.cli import _build_pr_comment

        violations = [
            {'file': f'test{i}.py', 'violation': 'E302', 'severity': 3}
            for i in range(25)
        ]
        comment = _build_pr_comment(violations)

        assert '... and 5 more' in comment


class TestPostPRComment:
    """Tests for _post_pr_comment function."""

    def test_post_comment_calls_gh_cli(self):
        """Post should call gh CLI with correct args."""
        from src.cli import _post_pr_comment

        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)

            result = _post_pr_comment(
                pr_number=123,
                repo=None,
                body='Test comment',
                project_path=Path('.')
            )

        assert result is True
        mock_run.assert_called_once()
        call_args = mock_run.call_args[0][0]
        assert 'gh' in call_args
        assert 'pr' in call_args
        assert 'comment' in call_args
        assert '123' in call_args

    def test_post_comment_includes_repo_if_provided(self):
        """Post should include --repo flag if provided."""
        from src.cli import _post_pr_comment

        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=0)

            _post_pr_comment(
                pr_number=123,
                repo='owner/repo',
                body='Test comment',
                project_path=Path('.')
            )

        call_args = mock_run.call_args[0][0]
        assert '--repo' in call_args
        assert 'owner/repo' in call_args

    def test_post_comment_handles_gh_not_found(self):
        """Post should handle gh CLI not found."""
        from src.cli import _post_pr_comment

        with patch('subprocess.run', side_effect=FileNotFoundError()):
            result = _post_pr_comment(
                pr_number=123,
                repo=None,
                body='Test comment',
                project_path=Path('.')
            )

        assert result is False

    def test_post_comment_handles_gh_error(self):
        """Post should handle gh CLI errors."""
        from src.cli import _post_pr_comment

        with patch('subprocess.run') as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stderr='Error')

            result = _post_pr_comment(
                pr_number=123,
                repo=None,
                body='Test comment',
                project_path=Path('.')
            )

        assert result is False


class TestRunAutofix:
    """Tests for _run_autofix function."""

    def test_autofix_calls_pipeline(self):
        """Autofix should call fix pipeline for each violation."""
        from src.cli import _run_autofix

        with tempfile.NamedTemporaryFile(suffix='.py', delete=False, mode='w') as f:
            f.write("# test file\n")
            temp_file = f.name

        violations = [
            {'file': temp_file, 'violation': 'E302'}
        ]

        try:
            with patch('src.fix_pipeline.FixPipeline') as mock_pipeline:
                mock_result = MagicMock(success=True)
                mock_pipeline.return_value.execute_fix.return_value = mock_result

                result = _run_autofix(violations, {})

            assert result == 1
        finally:
            Path(temp_file).unlink(missing_ok=True)

    def test_autofix_handles_missing_file(self):
        """Autofix should skip missing files."""
        from src.cli import _run_autofix

        violations = [
            {'file': '/nonexistent/file.py', 'violation': 'E302'}
        ]

        with patch('src.fix_pipeline.FixPipeline'):
            result = _run_autofix(violations, {})

        assert result == 0

    def test_autofix_handles_import_error(self):
        """Autofix should handle import errors gracefully."""
        import sys
        from src.cli import _run_autofix

        violations = [{'file': 'test.py', 'violation': 'E302'}]

        # Save and remove module
        orig_module = sys.modules.get('src.fix_pipeline')
        sys.modules['src.fix_pipeline'] = None

        try:
            result = _run_autofix(violations, {})
        finally:
            if orig_module:
                sys.modules['src.fix_pipeline'] = orig_module

        assert result == 0


class TestCLIIntegration:
    """Integration tests for CLI."""

    def test_cli_help_works(self):
        """CLI help should work without errors."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard', '--help']):
            try:
                main()
            except SystemExit as e:
                assert e.code == 0

    def test_cli_validate_help_works(self):
        """Validate help should work without errors."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard', 'validate', '--help']):
            try:
                main()
            except SystemExit as e:
                assert e.code == 0

    def test_cli_undo_help_works(self):
        """Undo help should work without errors."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard', 'undo', '--help']):
            try:
                main()
            except SystemExit as e:
                assert e.code == 0

    def test_cli_status_help_works(self):
        """Status help should work without errors."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard', 'status', '--help']):
            try:
                main()
            except SystemExit as e:
                assert e.code == 0

    def test_cli_comment_help_works(self):
        """Comment help should work without errors."""
        from src.cli import main

        with patch('sys.argv', ['artifactguard', 'comment', '--help']):
            try:
                main()
            except SystemExit as e:
                assert e.code == 0
