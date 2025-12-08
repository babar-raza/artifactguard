"""MCP Server for ArtifactGuard Auto-Fix System.

Provides Model Context Protocol interface for VS Code integration,
allowing the auto-fix system to be invoked via MCP tools.

DOCGEN:LLM-FIRST
Purpose: Expose auto-fix system functionality via MCP protocol for IDE integration
Usage: python mcp_server.py (or via MCP configuration in VS Code)
Context: Bridge between VS Code MCP client and the fix pipeline
Dependencies: mcp, src.fix_pipeline, src.severity_classifier, src.patch_guard
Returns: MCP server with tools for code analysis and auto-fixing
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

try:
    from mcp.server import Server
    from mcp.server.stdio import stdio_server
    from mcp.types import Tool, TextContent
    MCP_AVAILABLE = True
except ImportError:
    MCP_AVAILABLE = False
    print("MCP not installed. Install with: pip install mcp", file=sys.stderr)

from src.fix_pipeline import FixPipeline, execute_fix_pipeline
from src.severity_classifier import SeverityClassifier
from src.patch_guard import PatchGuard
from src.config_loader import ConfigLoader


def create_mcp_server() -> Optional[Any]:
    """Create and configure the MCP server.

    DOCGEN:LLM-FIRST
    Purpose: Initialize MCP server with auto-fix tools
    Usage: server = create_mcp_server(); asyncio.run(server.run())
    Context: Called at module startup to create server instance
    Dependencies: mcp.server.Server, fix_pipeline, severity_classifier
    Returns: Configured MCP Server instance or None if MCP not available
    """
    if not MCP_AVAILABLE:
        return None

    server = Server("artifactguard")
    config_loader = ConfigLoader()
    config = config_loader.merged_config
    pipeline = FixPipeline(config)
    classifier = SeverityClassifier(config)
    patch_guard = PatchGuard(config)

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        """List available MCP tools.

        DOCGEN:LLM-FIRST
        Purpose: Return list of available tools for MCP client discovery
        Usage: Called by MCP client during handshake
        Context: MCP protocol requirement for tool enumeration
        Dependencies: mcp.types.Tool
        Returns: List of Tool definitions with schemas
        """
        return [
            Tool(
                name="analyze_code",
                description="Analyze Python code for violations and classify severity",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the Python file to analyze"
                        },
                        "violations": {
                            "type": "string",
                            "description": "Description of code violations (from linter output)"
                        }
                    },
                    "required": ["file_path", "violations"]
                }
            ),
            Tool(
                name="auto_fix",
                description="Automatically fix code violations with safety validation",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the Python file to fix"
                        },
                        "violations": {
                            "type": "string",
                            "description": "Description of code violations to fix"
                        },
                        "dry_run": {
                            "type": "boolean",
                            "description": "If true, only report what would be done",
                            "default": False
                        }
                    },
                    "required": ["file_path", "violations"]
                }
            ),
            Tool(
                name="validate_patch",
                description="Validate a code patch for safety before applying",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the file being patched"
                        },
                        "original_content": {
                            "type": "string",
                            "description": "Original file content"
                        },
                        "patched_content": {
                            "type": "string",
                            "description": "Patched file content"
                        }
                    },
                    "required": ["file_path", "original_content", "patched_content"]
                }
            ),
            Tool(
                name="get_severity",
                description="Classify the severity of code violations (SEV-1 to SEV-6)",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "violations": {
                            "type": "string",
                            "description": "Description of code violations"
                        }
                    },
                    "required": ["violations"]
                }
            ),
            Tool(
                name="health_check",
                description="Check the health status of the auto-fix system",
                inputSchema={
                    "type": "object",
                    "properties": {}
                }
            ),
            Tool(
                name="scan_project",
                description="Scan a project directory for all code violations",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "project_path": {
                            "type": "string",
                            "description": "Path to the project directory to scan"
                        }
                    },
                    "required": ["project_path"]
                }
            ),
            Tool(
                name="undo_fix",
                description="Undo the last auto-fix operation using git snapshot",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Path to the file to undo (optional - undoes last if not specified)"
                        },
                        "snapshot_id": {
                            "type": "string",
                            "description": "Specific snapshot ID to restore (optional)"
                        }
                    }
                }
            ),
            Tool(
                name="get_metrics",
                description="Get current fix metrics and statistics",
                inputSchema={
                    "type": "object",
                    "properties": {}
                }
            ),
            Tool(
                name="list_snapshots",
                description="List available git snapshots for undo operations",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "file_path": {
                            "type": "string",
                            "description": "Filter snapshots for specific file (optional)"
                        }
                    }
                }
            )
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: Dict[str, Any]) -> list[TextContent]:
        """Handle MCP tool calls.

        DOCGEN:LLM-FIRST
        Purpose: Route MCP tool calls to appropriate handlers
        Usage: Called by MCP client when invoking tools
        Context: Main entry point for tool execution
        Dependencies: fix_pipeline, severity_classifier, patch_guard
        Returns: List of TextContent with tool results
        """
        try:
            if name == "analyze_code":
                return await handle_analyze_code(arguments)
            elif name == "auto_fix":
                return await handle_auto_fix(arguments)
            elif name == "validate_patch":
                return await handle_validate_patch(arguments)
            elif name == "get_severity":
                return await handle_get_severity(arguments)
            elif name == "health_check":
                return await handle_health_check()
            elif name == "scan_project":
                return await handle_scan_project(arguments)
            elif name == "undo_fix":
                return await handle_undo_fix(arguments)
            elif name == "get_metrics":
                return await handle_get_metrics()
            elif name == "list_snapshots":
                return await handle_list_snapshots(arguments)
            else:
                return [TextContent(type="text", text=f"Unknown tool: {name}")]
        except Exception as e:
            return [TextContent(type="text", text=f"Error: {str(e)}")]

    async def handle_analyze_code(args: Dict[str, Any]) -> list[TextContent]:
        """Analyze code for violations.

        DOCGEN:LLM-FIRST
        Purpose: Classify violations and provide analysis summary
        Usage: Called via MCP analyze_code tool
        Context: First step in fix workflow - understand what's wrong
        Dependencies: severity_classifier
        Returns: TextContent with severity and recommendations
        """
        file_path = Path(args["file_path"])
        violations = args["violations"]

        severity = classifier.classify(violations)
        handler = classifier.get_handler(severity)

        result = {
            "file": str(file_path),
            "violations": violations,
            "severity": severity,
            "handler": handler,
            "auto_fixable": handler in ["direct", "ollama_small", "ollama_medium"],
            "recommendation": get_recommendation(severity, handler)
        }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    async def handle_auto_fix(args: Dict[str, Any]) -> list[TextContent]:
        """Execute auto-fix on file.

        DOCGEN:LLM-FIRST
        Purpose: Run full fix pipeline on specified file
        Usage: Called via MCP auto_fix tool
        Context: Main entry point for automated fixes
        Dependencies: fix_pipeline
        Returns: TextContent with fix result details
        """
        file_path = Path(args["file_path"])
        violations = args["violations"]
        dry_run = args.get("dry_run", False)

        if dry_run:
            # Analyze without applying
            severity = classifier.classify(violations)
            handler = classifier.get_handler(severity)
            result = {
                "dry_run": True,
                "file": str(file_path),
                "violations": violations,
                "severity": severity,
                "handler": handler,
                "would_apply": handler != "manual"
            }
        else:
            # Execute fix
            fix_result = pipeline.execute_fix(file_path, violations)
            result = {
                "dry_run": False,
                "success": fix_result.success,
                "file": str(file_path),
                "message": fix_result.message,
                "stage": fix_result.stage,
                "error": fix_result.error
            }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    async def handle_validate_patch(args: Dict[str, Any]) -> list[TextContent]:
        """Validate a patch for safety.

        DOCGEN:LLM-FIRST
        Purpose: Check if patch is safe to apply
        Usage: Called via MCP validate_patch tool
        Context: Safety check before manual patch application
        Dependencies: patch_guard
        Returns: TextContent with validation result
        """
        file_path = Path(args["file_path"])
        original = args["original_content"]
        patched = args["patched_content"]

        validation = patch_guard.validate(file_path, original, patched)

        result = {
            "file": str(file_path),
            "is_valid": validation.is_valid,
            "issues": validation.issues,
            "warnings": validation.warnings,
            "patch_size_percent": validation.patch_size_percent
        }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    async def handle_get_severity(args: Dict[str, Any]) -> list[TextContent]:
        """Get severity classification for violations.

        DOCGEN:LLM-FIRST
        Purpose: Classify violation severity without fixing
        Usage: Called via MCP get_severity tool
        Context: Quick severity lookup for UI display
        Dependencies: severity_classifier
        Returns: TextContent with severity details
        """
        violations = args["violations"]
        severity = classifier.classify(violations)
        handler = classifier.get_handler(severity)

        result = {
            "severity": severity,
            "handler": handler,
            "description": get_severity_description(severity)
        }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    async def handle_health_check() -> list[TextContent]:
        """Check system health.

        DOCGEN:LLM-FIRST
        Purpose: Verify all components are operational
        Usage: Called via MCP health_check tool
        Context: Diagnostic tool for troubleshooting
        Dependencies: fix_pipeline health check
        Returns: TextContent with component status
        """
        health = pipeline.health_check()
        return [TextContent(type="text", text=json.dumps(health, indent=2))]

    async def handle_scan_project(args: Dict[str, Any]) -> list[TextContent]:
        """Scan project for violations.

        DOCGEN:LLM-FIRST
        Purpose: Run validator on entire project directory
        Usage: Called via MCP scan_project tool
        Context: Initial step to discover all violations
        Dependencies: validator
        Returns: TextContent with all violations found
        """
        from src.validator import Validator
        project_path = Path(args["project_path"])
        validator = Validator(config)
        violations = validator.scan_project(project_path)

        result = {
            "project": str(project_path),
            "violation_count": len(violations),
            "violations": violations[:50],  # Limit to first 50 for response size
            "truncated": len(violations) > 50
        }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    async def handle_undo_fix(args: Dict[str, Any]) -> list[TextContent]:
        """Undo a fix using git snapshot.

        DOCGEN:LLM-FIRST
        Purpose: Rollback fixes using git manager
        Usage: Called via MCP undo_fix tool
        Context: Safety mechanism to revert unwanted fixes
        Dependencies: git_manager
        Returns: TextContent with undo result
        """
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
        else:
            # Try to find and rollback the last snapshot
            result = {
                "success": False,
                "message": "No snapshot_id provided and automatic detection not yet implemented"
            }
            return [TextContent(type="text", text=json.dumps(result, indent=2))]

        result = {
            "success": success,
            "snapshot_id": snapshot_id,
            "message": "Rollback successful" if success else "Rollback failed"
        }

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    async def handle_get_metrics() -> list[TextContent]:
        """Get current metrics.

        DOCGEN:LLM-FIRST
        Purpose: Return current fix metrics and statistics
        Usage: Called via MCP get_metrics tool
        Context: Dashboard and monitoring integration
        Dependencies: prometheus_exporter, telemetry
        Returns: TextContent with metrics summary
        """
        try:
            from src.prometheus_exporter import get_summary_stats, is_available
            metrics = get_summary_stats()
            metrics["prometheus_enabled"] = is_available()
        except ImportError:
            metrics = {"error": "Metrics module not available"}

        # Add telemetry stats
        try:
            telemetry_stats = pipeline.get_metrics()
            metrics["pipeline"] = telemetry_stats
        except Exception:
            pass

        return [TextContent(type="text", text=json.dumps(metrics, indent=2))]

    async def handle_list_snapshots(args: Dict[str, Any]) -> list[TextContent]:
        """List available snapshots.

        DOCGEN:LLM-FIRST
        Purpose: List git snapshots for potential undo operations
        Usage: Called via MCP list_snapshots tool
        Context: Help users identify which snapshots are available
        Dependencies: git, subprocess
        Returns: TextContent with list of snapshots
        """
        import subprocess
        file_path = args.get("file_path")

        try:
            # Get git stash list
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

            # Get autofix tags
            tag_result = subprocess.run(
                ['git', 'tag', '-l', 'autofix-snapshot-*'],
                capture_output=True,
                text=True,
                timeout=10
            )

            tags = [t for t in tag_result.stdout.strip().split('\n') if t]

            result = {
                "stashes": stashes,
                "tags": tags,
                "file_filter": file_path
            }

        except Exception as e:
            result = {"error": str(e)}

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    def get_recommendation(severity: str, handler: str) -> str:
        """Get fix recommendation based on severity.

        DOCGEN:LLM-FIRST
        Purpose: Provide human-readable recommendation
        Usage: Called by analyze_code handler
        Context: Help users understand what to do
        Dependencies: None
        Returns: Recommendation string
        """
        recommendations = {
            "SEV-1": "Auto-fixable with Black formatter. Safe to apply automatically.",
            "SEV-2": "Auto-fixable with isort. Safe to apply automatically.",
            "SEV-3": "Auto-fixable with AI (small model). Review recommended.",
            "SEV-4": "Auto-fixable with AI (medium model). Review recommended.",
            "SEV-5": "Requires human review. Complex logic or type issues.",
            "SEV-6": "Requires human review. Architecture or security concerns."
        }
        return recommendations.get(severity, "Unknown severity level")

    def get_severity_description(severity: str) -> str:
        """Get severity level description.

        DOCGEN:LLM-FIRST
        Purpose: Provide severity level explanation
        Usage: Called by get_severity handler
        Context: Help users understand severity levels
        Dependencies: None
        Returns: Description string
        """
        descriptions = {
            "SEV-1": "Formatting issues (whitespace, line length, style)",
            "SEV-2": "Import issues (order, unused imports)",
            "SEV-3": "Documentation issues (missing docstrings, DOCGEN markers)",
            "SEV-4": "Test coverage issues (missing tests)",
            "SEV-5": "Logic/Type issues (complex fixes needed)",
            "SEV-6": "Architecture/Security issues (manual review required)"
        }
        return descriptions.get(severity, "Unknown severity level")

    return server


async def main():
    """Run the MCP server.

    DOCGEN:LLM-FIRST
    Purpose: Entry point for MCP server startup
    Usage: python mcp_server.py
    Context: Called when running as main module
    Dependencies: create_mcp_server, mcp.server.stdio
    Returns: None (runs server until terminated)
    """
    if not MCP_AVAILABLE:
        print("Error: MCP package not installed. Install with: pip install mcp")
        sys.exit(1)

    server = create_mcp_server()
    if server:
        async with stdio_server() as (read_stream, write_stream):
            await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
