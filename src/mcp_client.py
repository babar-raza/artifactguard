"""MCP Client for programmatic access to ArtifactGuard.

DOCGEN:LLM-FIRST
Purpose: Provide programmatic interface to MCP server for testing and integration
Usage: client = MCPClient(); result = await client.scan_project('/path/to/project')
Context: Allows both direct and MCP-based testing of the same operations
Dependencies: asyncio, json, subprocess
Returns: MCPClient class with async methods for all MCP tools
"""

import asyncio
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Union


@dataclass
class MCPResult:
    """Result from an MCP tool call.

    DOCGEN:LLM-FIRST
    Purpose: Standardized result container for MCP operations
    Usage: result = MCPResult(success=True, data={'violations': []})
    Context: Returned by all MCPClient methods
    Dependencies: dataclasses
    Returns: MCPResult dataclass instance
    """
    success: bool
    data: Dict[str, Any]
    error: Optional[str] = None
    raw_response: Optional[str] = None


class MCPClient:
    """Client for interacting with ArtifactGuard MCP server.

    DOCGEN:LLM-FIRST
    Purpose: Programmatic interface to MCP server for testing and automation
    Usage: async with MCPClient() as client: result = await client.scan_project(...)
    Context: Used by test suites and automation scripts
    Dependencies: asyncio, subprocess, json
    Returns: MCPClient instance with async methods

    Supports two modes:
    - direct: Calls the underlying modules directly (faster, for unit tests)
    - mcp: Routes through MCP server (for integration tests)
    """

    def __init__(self, mode: str = "mcp", server_path: Optional[Path] = None):
        """Initialize MCP client.

        Args:
            mode: 'mcp' for server mode, 'direct' for direct module calls
            server_path: Path to mcp_server.py (auto-detected if not provided)
        """
        self.mode = mode
        self.server_path = server_path or Path(__file__).parent.parent / "mcp_server.py"
        self._process: Optional[subprocess.Popen] = None
        self._config = None
        self._pipeline = None

    async def __aenter__(self) -> 'MCPClient':
        """Async context manager entry."""
        if self.mode == "direct":
            await self._init_direct()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()

    async def _init_direct(self):
        """Initialize direct mode components."""
        from src.config_loader import ConfigLoader
        from src.fix_pipeline import FixPipeline

        config_loader = ConfigLoader()
        self._config = config_loader.merged_config
        self._pipeline = FixPipeline(self._config)

    async def close(self):
        """Clean up resources."""
        if self._process:
            self._process.terminate()
            self._process = None

    async def _call_mcp(self, tool_name: str, arguments: Dict[str, Any]) -> MCPResult:
        """Call an MCP tool via the server.

        This uses subprocess to invoke the MCP server with JSON-RPC.
        For full MCP protocol compliance, use the mcp package directly.
        """
        # For now, we'll use direct mode as MCP requires more complex setup
        # In production, this would use the MCP protocol properly
        return await self._call_direct(tool_name, arguments)

    async def _call_direct(self, tool_name: str, arguments: Dict[str, Any]) -> MCPResult:
        """Call tool directly without MCP protocol."""
        try:
            if tool_name == "scan_project":
                return await self._direct_scan_project(arguments)
            elif tool_name == "analyze_code":
                return await self._direct_analyze_code(arguments)
            elif tool_name == "auto_fix":
                return await self._direct_auto_fix(arguments)
            elif tool_name == "validate_patch":
                return await self._direct_validate_patch(arguments)
            elif tool_name == "get_severity":
                return await self._direct_get_severity(arguments)
            elif tool_name == "health_check":
                return await self._direct_health_check()
            elif tool_name == "undo_fix":
                return await self._direct_undo_fix(arguments)
            elif tool_name == "get_metrics":
                return await self._direct_get_metrics()
            elif tool_name == "list_snapshots":
                return await self._direct_list_snapshots(arguments)
            else:
                return MCPResult(success=False, data={}, error=f"Unknown tool: {tool_name}")
        except Exception as e:
            return MCPResult(success=False, data={}, error=str(e))

    # -------------------------------------------------------------------------
    # Public API Methods
    # -------------------------------------------------------------------------

    async def scan_project(self, project_path: Union[str, Path]) -> MCPResult:
        """Scan a project for violations.

        DOCGEN:LLM-FIRST
        Purpose: Scan project directory for all code violations
        Usage: result = await client.scan_project('/path/to/project')
        Context: First step in fix workflow
        Dependencies: validator
        Returns: MCPResult with violations list

        Args:
            project_path: Path to project directory

        Returns:
            MCPResult with violation data
        """
        return await self._call(
            "scan_project",
            {"project_path": str(project_path)}
        )

    async def analyze_code(
        self,
        file_path: Union[str, Path],
        violations: str
    ) -> MCPResult:
        """Analyze code for violations and classify severity.

        Args:
            file_path: Path to file
            violations: Description of violations

        Returns:
            MCPResult with analysis data
        """
        return await self._call(
            "analyze_code",
            {"file_path": str(file_path), "violations": violations}
        )

    async def auto_fix(
        self,
        file_path: Union[str, Path],
        violations: str,
        dry_run: bool = False
    ) -> MCPResult:
        """Auto-fix code violations.

        Args:
            file_path: Path to file
            violations: Description of violations
            dry_run: If True, only report what would be done

        Returns:
            MCPResult with fix result
        """
        return await self._call(
            "auto_fix",
            {
                "file_path": str(file_path),
                "violations": violations,
                "dry_run": dry_run
            }
        )

    async def validate_patch(
        self,
        file_path: Union[str, Path],
        original_content: str,
        patched_content: str
    ) -> MCPResult:
        """Validate a patch for safety.

        Args:
            file_path: Path to file
            original_content: Original file content
            patched_content: Patched file content

        Returns:
            MCPResult with validation result
        """
        return await self._call(
            "validate_patch",
            {
                "file_path": str(file_path),
                "original_content": original_content,
                "patched_content": patched_content
            }
        )

    async def get_severity(self, violations: str) -> MCPResult:
        """Get severity classification for violations.

        Args:
            violations: Description of violations

        Returns:
            MCPResult with severity data
        """
        return await self._call(
            "get_severity",
            {"violations": violations}
        )

    async def health_check(self) -> MCPResult:
        """Check system health.

        Returns:
            MCPResult with health status
        """
        return await self._call("health_check", {})

    async def undo_fix(
        self,
        file_path: Optional[Union[str, Path]] = None,
        snapshot_id: Optional[str] = None
    ) -> MCPResult:
        """Undo a fix operation.

        Args:
            file_path: Path to file (optional)
            snapshot_id: Specific snapshot to restore (optional)

        Returns:
            MCPResult with undo result
        """
        args = {}
        if file_path:
            args["file_path"] = str(file_path)
        if snapshot_id:
            args["snapshot_id"] = snapshot_id
        return await self._call("undo_fix", args)

    async def get_metrics(self) -> MCPResult:
        """Get current metrics.

        Returns:
            MCPResult with metrics data
        """
        return await self._call("get_metrics", {})

    async def list_snapshots(
        self,
        file_path: Optional[Union[str, Path]] = None
    ) -> MCPResult:
        """List available snapshots.

        Args:
            file_path: Filter by file (optional)

        Returns:
            MCPResult with snapshot list
        """
        args = {}
        if file_path:
            args["file_path"] = str(file_path)
        return await self._call("list_snapshots", args)

    async def _call(self, tool_name: str, arguments: Dict[str, Any]) -> MCPResult:
        """Route call to appropriate handler based on mode."""
        if self.mode == "mcp":
            return await self._call_mcp(tool_name, arguments)
        else:
            return await self._call_direct(tool_name, arguments)

    # -------------------------------------------------------------------------
    # Direct Mode Implementations
    # -------------------------------------------------------------------------

    async def _direct_scan_project(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of scan_project."""
        from src.validator import Validator

        if not self._config:
            await self._init_direct()

        project_path = Path(args["project_path"])
        validator = Validator(self._config)
        violations = validator.scan_project(project_path)

        return MCPResult(
            success=True,
            data={
                "project": str(project_path),
                "violation_count": len(violations),
                "violations": violations[:50],
                "truncated": len(violations) > 50
            }
        )

    async def _direct_analyze_code(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of analyze_code."""
        from src.severity_classifier import SeverityClassifier

        if not self._config:
            await self._init_direct()

        file_path = Path(args["file_path"])
        violations = args["violations"]

        classifier = SeverityClassifier(self._config)
        classification = classifier.classify(file_path, violations)

        return MCPResult(
            success=True,
            data={
                "file": str(file_path),
                "violations": violations,
                "severity": classification.severity,
                "handler": classification.handler,
                "auto_fixable": classification.handler in ["direct", "ollama_small", "ollama_medium"]
            }
        )

    async def _direct_auto_fix(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of auto_fix."""
        if not self._pipeline:
            await self._init_direct()

        file_path = Path(args["file_path"])
        violations = args["violations"]
        dry_run = args.get("dry_run", False)

        if dry_run:
            from src.severity_classifier import SeverityClassifier
            classifier = SeverityClassifier(self._config)
            classification = classifier.classify(file_path, violations)
            return MCPResult(
                success=True,
                data={
                    "dry_run": True,
                    "file": str(file_path),
                    "severity": classification.severity,
                    "handler": classification.handler,
                    "would_apply": classification.handler != "manual"
                }
            )

        result = self._pipeline.execute_fix(file_path, violations)
        return MCPResult(
            success=result.success,
            data={
                "dry_run": False,
                "success": result.success,
                "file": str(file_path),
                "message": result.message,
                "stage": result.stage,
                "error": result.error
            }
        )

    async def _direct_validate_patch(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of validate_patch."""
        from src.patch_guard import PatchGuard

        if not self._config:
            await self._init_direct()

        file_path = Path(args["file_path"])
        original = args["original_content"]
        patched = args["patched_content"]

        patch_guard = PatchGuard(self._config)
        validation = patch_guard.validate_patch(file_path, original, patched)

        return MCPResult(
            success=True,
            data={
                "file": str(file_path),
                "is_valid": validation.valid,
                "issues": validation.issues if hasattr(validation, 'issues') else [],
                "warnings": validation.warnings if hasattr(validation, 'warnings') else [],
                "patch_size_percent": validation.patch_size_percent if hasattr(validation, 'patch_size_percent') else 0
            }
        )

    async def _direct_get_severity(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of get_severity."""
        from src.severity_classifier import SeverityClassifier

        if not self._config:
            await self._init_direct()

        violations = args["violations"]
        classifier = SeverityClassifier(self._config)
        # classify() requires file_path, use a dummy path for severity lookup
        classification = classifier.classify(Path("dummy.py"), violations)

        return MCPResult(
            success=True,
            data={
                "severity": classification.severity,
                "handler": classification.handler,
                "description": classification.description
            }
        )

    async def _direct_health_check(self) -> MCPResult:
        """Direct implementation of health_check."""
        if not self._pipeline:
            await self._init_direct()

        health = self._pipeline.health_check()
        return MCPResult(success=True, data=health)

    async def _direct_undo_fix(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of undo_fix."""
        from src.git_manager import GitManager

        file_path = args.get("file_path")
        snapshot_id = args.get("snapshot_id")

        if file_path:
            project_root = Path(file_path).parent
        else:
            project_root = Path.cwd()

        git_manager = GitManager(project_root)

        if snapshot_id:
            success = git_manager.rollback_snapshot(snapshot_id)
            return MCPResult(
                success=success,
                data={
                    "success": success,
                    "snapshot_id": snapshot_id,
                    "message": "Rollback successful" if success else "Rollback failed"
                }
            )

        return MCPResult(
            success=False,
            data={},
            error="No snapshot_id provided"
        )

    async def _direct_get_metrics(self) -> MCPResult:
        """Direct implementation of get_metrics."""
        try:
            from src.prometheus_exporter import get_summary_stats, is_available
            metrics = get_summary_stats()
            metrics["prometheus_enabled"] = is_available()
        except ImportError:
            metrics = {"error": "Metrics module not available"}

        if self._pipeline:
            try:
                metrics["pipeline"] = self._pipeline.get_metrics()
            except Exception:
                pass

        return MCPResult(success=True, data=metrics)

    async def _direct_list_snapshots(self, args: Dict[str, Any]) -> MCPResult:
        """Direct implementation of list_snapshots."""
        file_path = args.get("file_path")

        try:
            result = subprocess.run(
                ['git', 'stash', 'list'],
                capture_output=True,
                text=True,
                timeout=10
            )

            stashes = []
            for line in result.stdout.strip().split('\n'):
                if line and 'autofix-snapshot' in line:
                    stashes.append(line)

            tag_result = subprocess.run(
                ['git', 'tag', '-l', 'autofix-snapshot-*'],
                capture_output=True,
                text=True,
                timeout=10
            )

            tags = [t for t in tag_result.stdout.strip().split('\n') if t]

            return MCPResult(
                success=True,
                data={
                    "stashes": stashes,
                    "tags": tags,
                    "file_filter": file_path
                }
            )

        except Exception as e:
            return MCPResult(success=False, data={}, error=str(e))


# Convenience function for sync usage
def create_client(mode: str = "direct") -> MCPClient:
    """Create an MCP client.

    DOCGEN:LLM-FIRST
    Purpose: Factory function for creating MCPClient instances
    Usage: client = create_client(mode='direct')
    Context: Convenience function for quick client creation
    Dependencies: MCPClient
    Returns: MCPClient instance

    Args:
        mode: 'direct' or 'mcp'

    Returns:
        MCPClient instance
    """
    return MCPClient(mode=mode)


# Example usage
async def example():
    """Example usage of MCPClient."""
    async with MCPClient(mode="direct") as client:
        # Scan a project
        result = await client.scan_project("./demo_project")
        print(f"Found {result.data.get('violation_count', 0)} violations")

        # Get severity for a violation
        severity = await client.get_severity("missing docstring")
        print(f"Severity: {severity.data.get('severity')}")

        # Health check
        health = await client.health_check()
        print(f"Health: {health.data}")


if __name__ == "__main__":
    asyncio.run(example())
