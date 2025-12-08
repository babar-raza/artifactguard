"""CLI for ArtifactGuard validation and CI/CD integration.

Provides command-line interface for running validation, auto-fix,
and integration with pre-commit hooks and CI systems.

DOCGEN:LLM-FIRST
Purpose: CLI for validation, auto-fix, undo, and status commands
Usage: python -m src.cli validate [--autofix] [--ci] [--output json]
Context: Main entry point for pre-commit hooks and CI/CD pipelines
Dependencies: argparse, pathlib, json, subprocess, sys
Returns: Exit code 0=success, 1=violations found, 2=error
"""

import argparse
import json
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(message)s'
)
logger = logging.getLogger(__name__)


def validate_command(args: argparse.Namespace) -> int:
    """Run validation on current project.

    DOCGEN:LLM-FIRST
    Purpose: Scan project for violations and optionally auto-fix
    Usage: python -m src.cli validate [--autofix] [--ci]
    Context: Main validation command for pre-commit and CI
    Dependencies: Validator, ConfigLoader, FixPipeline
    Returns: Exit code 0=clean, 1=violations, 2=error

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code (0=success, 1=violations, 2=error)
    """
    try:
        from src.config_loader import ConfigLoader
        from src.validator import Validator
    except ImportError as e:
        logger.error(f"[-] Import error: {e}")
        logger.info("[*] Ensure you're running from project root")
        return 2

    try:
        # Load configuration
        config_loader = ConfigLoader()
        config = config_loader.merged_config

        # Apply CI mode overrides
        if args.ci:
            config['ci_mode'] = config.get('ci_mode', {})
            config['ci_mode']['enabled'] = True
            if not args.autofix:
                config['ci_mode']['skip_ai_fixes'] = True

        # Initialize validator
        validator = Validator(config)

        # Scan project
        project_path = Path(args.path or '.').resolve()
        logger.info(f"[*] Scanning: {project_path}")

        violations = validator.scan_project(project_path)

        # Build result
        result = {
            'project': str(project_path),
            'timestamp': datetime.now().isoformat(),
            'count': len(violations),
            'violations': violations,
            'exit_code': 0 if len(violations) == 0 else 1
        }

        # Output results
        if args.output == 'json':
            print(json.dumps(result, indent=2, default=str))
        else:
            if violations:
                logger.info(f"[-] Found {len(violations)} violation(s):")
                for v in violations[:10]:
                    file_path = v.get('file', 'unknown')
                    violation = v.get('violation', 'unknown')
                    logger.info(f"    - {file_path}: {violation}")

                if len(violations) > 10:
                    logger.info(f"    ... and {len(violations) - 10} more")

                # Auto-fix if requested
                if args.autofix:
                    logger.info("")
                    logger.info("[*] Running auto-fix...")
                    fixed = _run_autofix(violations, config, args.ci)
                    logger.info(f"[+] Fixed {fixed} violation(s)")
                    result['fixed'] = fixed

                return 1
            else:
                logger.info("[+] No violations found")
                return 0

    except Exception as e:
        logger.error(f"[-] Validation error: {e}")
        if args.output == 'json':
            print(json.dumps({'error': str(e), 'exit_code': 2}))
        return 2

    return result.get('exit_code', 0)


def _run_autofix(
    violations: List[Dict[str, Any]],
    config: Dict[str, Any],
    ci_mode: bool = False
) -> int:
    """Run auto-fix on violations.

    Args:
        violations: List of violation dicts
        config: Configuration dict
        ci_mode: Whether running in CI mode

    Returns:
        Number of violations fixed
    """
    try:
        from src.fix_pipeline import FixPipeline

        pipeline = FixPipeline(config)
        fixed_count = 0

        for v in violations:
            file_path = Path(v.get('file', ''))
            violation = v.get('violation', '')

            if not file_path.exists():
                continue

            try:
                result = pipeline.execute_fix(file_path, violation)
                if result and result.success:
                    fixed_count += 1
            except Exception as e:
                logger.warning(f"[!] Failed to fix {file_path}: {e}")

        return fixed_count

    except ImportError:
        logger.warning("[!] FixPipeline not available - skipping auto-fix")
        return 0


def undo_command(args: argparse.Namespace) -> int:
    """Undo auto-fix operations.

    DOCGEN:LLM-FIRST
    Purpose: Rollback auto-fix changes using git snapshots
    Usage: python -m src.cli undo [--file <path>] [--today]
    Context: Safety mechanism to revert unwanted fixes
    Dependencies: git, subprocess
    Returns: Exit code 0=success, 1=no snapshots, 2=error

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code
    """
    try:
        # Find autofix snapshot tags
        result = subprocess.run(
            ['git', 'tag', '-l', 'autofix-snapshot-*'],
            capture_output=True,
            text=True,
            cwd=args.path or '.'
        )

        snapshots = result.stdout.strip().split('\n') if result.stdout.strip() else []

        if not snapshots or snapshots == ['']:
            logger.info("[-] No autofix snapshots found")
            return 1

        # Filter by criteria
        filtered_snapshots = snapshots

        if args.file:
            # Find snapshots for specific file
            file_snapshots = []
            for tag in snapshots:
                files_result = subprocess.run(
                    ['git', 'diff-tree', '--no-commit-id', '--name-only', '-r', tag],
                    capture_output=True,
                    text=True,
                    cwd=args.path or '.'
                )
                if args.file in files_result.stdout:
                    file_snapshots.append(tag)
            filtered_snapshots = file_snapshots

        if args.today:
            # Only snapshots from today
            today = datetime.now().strftime('%Y%m%d')
            filtered_snapshots = [s for s in filtered_snapshots if today in s]

        if not filtered_snapshots:
            logger.info("[-] No matching snapshots found")
            return 1

        # Sort by timestamp (newest first)
        filtered_snapshots.sort(reverse=True)

        if args.list:
            # List mode
            logger.info("[*] Available snapshots:")
            for snap in filtered_snapshots[:20]:
                logger.info(f"    {snap}")
            return 0

        # Select snapshot
        if args.snapshot:
            target = args.snapshot
        else:
            target = filtered_snapshots[0]  # Most recent

        logger.info(f"[*] Rolling back to: {target}")

        if args.dry_run:
            logger.info("[*] Dry run - no changes made")
            return 0

        # Perform rollback
        subprocess.run(
            ['git', 'checkout', target, '--', '.'],
            cwd=args.path or '.',
            check=True
        )

        logger.info(f"[+] Rolled back to snapshot: {target}")
        return 0

    except subprocess.CalledProcessError as e:
        logger.error(f"[-] Git error: {e}")
        return 2
    except Exception as e:
        logger.error(f"[-] Undo error: {e}")
        return 2


def status_command(args: argparse.Namespace) -> int:
    """Show queue status and system info.

    DOCGEN:LLM-FIRST
    Purpose: Display queue statistics and system status
    Usage: python -m src.cli status [--json]
    Context: Monitoring command for queue health
    Dependencies: PersistentQueue
    Returns: Exit code 0=success, 2=error

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code
    """
    try:
        from src.persistent_queue import PersistentQueue

        queue = PersistentQueue()
        stats = queue.get_stats()

        result = {
            'queue': stats,
            'timestamp': datetime.now().isoformat()
        }

        if args.output == 'json':
            print(json.dumps(result, indent=2))
        else:
            logger.info("[*] Queue Status:")
            logger.info(f"    Total:      {stats['total']}")
            logger.info(f"    Pending:    {stats['pending']}")
            logger.info(f"    Processing: {stats['processing']}")
            logger.info(f"    Completed:  {stats['completed']}")
            logger.info(f"    Failed:     {stats['failed']}")

        return 0

    except ImportError:
        logger.warning("[!] PersistentQueue not available")
        return 0
    except Exception as e:
        logger.error(f"[-] Status error: {e}")
        return 2


def config_command(args: argparse.Namespace) -> int:
    """Validate or show configuration.

    DOCGEN:LLM-FIRST
    Purpose: Validate config or show current settings
    Usage: python -m src.cli config [--validate] [--show]
    Context: Configuration management and debugging
    Dependencies: ConfigValidator, ConfigLoader
    Returns: Exit code 0=valid, 1=invalid, 2=error

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code
    """
    try:
        from src.config_loader import ConfigLoader
        from src.config_validator import ConfigValidator

        if args.validate:
            validator = ConfigValidator()
            config_path = Path(args.config) if args.config else None
            result = validator.validate(
                config_path or Path.home() / '.autofix' / 'global.yaml'
            )

            print(result)
            return 0 if result.is_valid else 1

        elif args.show:
            loader = ConfigLoader()
            if args.output == 'json':
                print(json.dumps(loader.merged_config, indent=2, default=str))
            else:
                import yaml
                print(yaml.dump(loader.merged_config, default_flow_style=False))
            return 0

        else:
            logger.info("[*] Use --validate or --show")
            return 0

    except ImportError as e:
        logger.error(f"[-] Import error: {e}")
        return 2
    except Exception as e:
        logger.error(f"[-] Config error: {e}")
        return 2


def watch_command(args: argparse.Namespace) -> int:
    """Start file watcher for automatic fixing.

    DOCGEN:LLM-FIRST
    Purpose: Start file watcher to monitor project and auto-fix violations
    Usage: python -m src.cli watch [--dry-run] [--path /project]
    Context: Long-running daemon for automated code quality fixing
    Dependencies: FileWatcher
    Returns: Exit code 0=normal exit, 1=error, 130=interrupted

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code
    """
    try:
        from src.watcher import FileWatcher
    except ImportError as e:
        logger.error(f"[-] Import error: {e}")
        return 2

    try:
        project_path = Path(args.path or '.').resolve()

        if args.dry_run:
            logger.info("[*] DRY-RUN MODE: Violations will be detected but not fixed")

        logger.info(f"[*] Starting file watcher for: {project_path}")

        watcher = FileWatcher(project_path, dry_run=args.dry_run)
        watcher.watch()

        return 0

    except KeyboardInterrupt:
        logger.info("[*] Watcher stopped by user")
        return 130  # Standard exit code for SIGINT
    except ValueError as e:
        logger.error(f"[-] Configuration error: {e}")
        return 1
    except Exception as e:
        logger.error(f"[-] Watcher error: {e}")
        return 2


def comment_command(args: argparse.Namespace) -> int:
    """Post PR comment with validation results.

    DOCGEN:LLM-FIRST
    Purpose: Post violation summary as GitHub PR comment
    Usage: python -m src.cli comment --pr <number> [--repo owner/repo]
    Context: CI integration for automated PR feedback
    Dependencies: subprocess (gh CLI), json
    Returns: Exit code 0=success, 1=no violations, 2=error

    Args:
        args: Parsed command line arguments

    Returns:
        Exit code
    """
    try:
        from src.config_loader import ConfigLoader
        from src.validator import Validator
    except ImportError as e:
        logger.error(f"[-] Import error: {e}")
        return 2

    try:
        # Load configuration
        config_loader = ConfigLoader()
        config = config_loader.merged_config

        # Initialize validator
        validator = Validator(config)

        # Scan project
        project_path = Path(args.path or '.').resolve()
        violations = validator.scan_project(project_path)

        if not violations:
            logger.info("[+] No violations to report")
            return 1

        # Build comment body
        comment_body = _build_pr_comment(violations, args.summary_only)

        # Post comment
        if args.dry_run:
            logger.info("[*] Dry run - comment would be:")
            print(comment_body)
            return 0

        result = _post_pr_comment(
            pr_number=args.pr,
            repo=args.repo,
            body=comment_body,
            project_path=project_path
        )

        if result:
            logger.info(f"[+] Posted comment to PR #{args.pr}")
            return 0
        else:
            logger.error("[-] Failed to post comment")
            return 2

    except Exception as e:
        logger.error(f"[-] Comment error: {e}")
        return 2


def _build_pr_comment(
    violations: List[Dict[str, Any]],
    summary_only: bool = False
) -> str:
    """Build PR comment body from violations.

    Args:
        violations: List of violation dicts
        summary_only: Only include summary, not full list

    Returns:
        Markdown formatted comment body
    """
    lines = [
        "## ArtifactGuard Validation Report",
        "",
        f"Found **{len(violations)}** violation(s)",
        "",
    ]

    # Group by severity
    by_severity: Dict[int, List[Dict[str, Any]]] = {}
    for v in violations:
        sev = v.get('severity', 3)
        if sev not in by_severity:
            by_severity[sev] = []
        by_severity[sev].append(v)

    # Summary table
    lines.append("| Severity | Count |")
    lines.append("|----------|-------|")
    for sev in sorted(by_severity.keys()):
        count = len(by_severity[sev])
        sev_name = {1: "SEV-1 (Critical)", 2: "SEV-2 (High)", 3: "SEV-3 (Medium)"}.get(sev, f"SEV-{sev}")
        lines.append(f"| {sev_name} | {count} |")
    lines.append("")

    if not summary_only:
        # Detailed list (max 20)
        lines.append("### Violations")
        lines.append("")
        for i, v in enumerate(violations[:20]):
            file_path = v.get('file', 'unknown')
            violation = v.get('violation', 'unknown')
            lines.append(f"- `{file_path}`: {violation}")

        if len(violations) > 20:
            lines.append(f"- ... and {len(violations) - 20} more")

    lines.append("")
    lines.append("---")
    lines.append("*Generated by ArtifactGuard*")

    return "\n".join(lines)


def _post_pr_comment(
    pr_number: int,
    repo: Optional[str],
    body: str,
    project_path: Path
) -> bool:
    """Post comment to GitHub PR using gh CLI.

    Args:
        pr_number: PR number
        repo: Repository in owner/repo format (optional)
        body: Comment body markdown
        project_path: Project path for gh CLI context

    Returns:
        True if successful
    """
    try:
        cmd = ['gh', 'pr', 'comment', str(pr_number), '--body', body]

        if repo:
            cmd.extend(['--repo', repo])

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=project_path
        )

        if result.returncode != 0:
            logger.error(f"[-] gh error: {result.stderr}")
            return False

        return True

    except FileNotFoundError:
        logger.error("[-] GitHub CLI (gh) not found. Install from https://cli.github.com/")
        return False
    except Exception as e:
        logger.error(f"[-] Failed to post comment: {e}")
        return False


def main():
    """Main entry point for CLI.

    DOCGEN:LLM-FIRST
    Purpose: Parse arguments and dispatch to subcommands
    Usage: python -m src.cli <command> [options]
    Context: Entry point called by __main__.py
    Dependencies: argparse
    Returns: Exit code from subcommand
    """
    parser = argparse.ArgumentParser(
        prog='artifactguard',
        description='ArtifactGuard - Autonomous Code Quality Auto-Fix System'
    )

    subparsers = parser.add_subparsers(dest='command', help='Commands')

    # Validate command
    validate_parser = subparsers.add_parser(
        'validate',
        help='Validate code for violations'
    )
    validate_parser.add_argument(
        '--path', '-p',
        help='Project path (default: current directory)'
    )
    validate_parser.add_argument(
        '--autofix', '-f',
        action='store_true',
        help='Auto-fix violations'
    )
    validate_parser.add_argument(
        '--ci',
        action='store_true',
        help='CI mode (faster, no AI fixes by default)'
    )
    validate_parser.add_argument(
        '--output', '-o',
        choices=['text', 'json'],
        default='text',
        help='Output format'
    )

    # Undo command
    undo_parser = subparsers.add_parser(
        'undo',
        help='Undo auto-fix operations'
    )
    undo_parser.add_argument(
        '--path', '-p',
        help='Project path'
    )
    undo_parser.add_argument(
        '--file', '-f',
        help='Undo changes to specific file'
    )
    undo_parser.add_argument(
        '--today', '-t',
        action='store_true',
        help='Only today\'s snapshots'
    )
    undo_parser.add_argument(
        '--snapshot', '-s',
        help='Specific snapshot tag to restore'
    )
    undo_parser.add_argument(
        '--list', '-l',
        action='store_true',
        help='List available snapshots'
    )
    undo_parser.add_argument(
        '--dry-run', '-n',
        action='store_true',
        help='Show what would be done'
    )

    # Status command
    status_parser = subparsers.add_parser(
        'status',
        help='Show queue status'
    )
    status_parser.add_argument(
        '--output', '-o',
        choices=['text', 'json'],
        default='text',
        help='Output format'
    )

    # Config command
    config_parser = subparsers.add_parser(
        'config',
        help='Configuration management'
    )
    config_parser.add_argument(
        '--validate', '-v',
        action='store_true',
        help='Validate configuration'
    )
    config_parser.add_argument(
        '--show', '-s',
        action='store_true',
        help='Show current configuration'
    )
    config_parser.add_argument(
        '--config', '-c',
        help='Config file path'
    )
    config_parser.add_argument(
        '--output', '-o',
        choices=['text', 'json', 'yaml'],
        default='yaml',
        help='Output format'
    )

    # Watch command
    watch_parser = subparsers.add_parser(
        'watch',
        help='Start file watcher for automatic fixing'
    )
    watch_parser.add_argument(
        '--path', '-p',
        help='Project path to watch (default: current directory)'
    )
    watch_parser.add_argument(
        '--dry-run', '-n',
        action='store_true',
        help='Detect violations but do not apply fixes'
    )

    # Comment command (PR integration)
    comment_parser = subparsers.add_parser(
        'comment',
        help='Post validation results as PR comment'
    )
    comment_parser.add_argument(
        '--pr', '-p',
        type=int,
        required=True,
        help='PR number to comment on'
    )
    comment_parser.add_argument(
        '--repo', '-r',
        help='Repository in owner/repo format (optional)'
    )
    comment_parser.add_argument(
        '--path',
        help='Project path (default: current directory)'
    )
    comment_parser.add_argument(
        '--summary-only',
        action='store_true',
        help='Only include summary table, not full violation list'
    )
    comment_parser.add_argument(
        '--dry-run', '-n',
        action='store_true',
        help='Show comment without posting'
    )

    # Parse args
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 0

    # Dispatch to command
    commands = {
        'validate': validate_command,
        'undo': undo_command,
        'status': status_command,
        'config': config_command,
        'watch': watch_command,
        'comment': comment_command,
    }

    handler = commands.get(args.command)
    if handler:
        return handler(args)
    else:
        parser.print_help()
        return 0


if __name__ == '__main__':
    sys.exit(main())
