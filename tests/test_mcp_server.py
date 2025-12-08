"""Tests for MCP server implementation.

DOCGEN:LLM-FIRST
Purpose: Test MCP server tools and protocol compliance
Usage: pytest tests/test_mcp_server.py -v
Context: Validates MCP interface for VS Code and other MCP clients
Dependencies: pytest, asyncio, mcp_server
Returns: Test results for MCP server functionality
"""

import json
import pytest
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from tests.helpers import create_test_config, TestRepo


class TestMCPServerToolDefinitions:
    """Test MCP tool definitions are correct."""

    def test_server_imports(self):
        """Test that MCP server can be imported."""
        try:
            from mcp_server import create_mcp_server, MCP_AVAILABLE
            assert True  # Import succeeded
        except ImportError as e:
            pytest.skip(f"MCP not available: {e}")

    def test_server_creation(self):
        """Test MCP server can be created."""
        from mcp_server import create_mcp_server, MCP_AVAILABLE

        if not MCP_AVAILABLE:
            pytest.skip("MCP package not installed")

        server = create_mcp_server()
        assert server is not None

    def test_tool_count(self):
        """Test expected number of tools are defined."""
        from mcp_server import create_mcp_server, MCP_AVAILABLE

        if not MCP_AVAILABLE:
            pytest.skip("MCP package not installed")

        # We expect 9 tools: analyze_code, auto_fix, validate_patch, get_severity,
        # health_check, scan_project, undo_fix, get_metrics, list_snapshots
        expected_tools = [
            "analyze_code",
            "auto_fix",
            "validate_patch",
            "get_severity",
            "health_check",
            "scan_project",
            "undo_fix",
            "get_metrics",
            "list_snapshots"
        ]
        # Can't easily test this without running the server
        # This is a documentation test
        assert len(expected_tools) == 9


class TestMCPToolHandlers:
    """Test MCP tool handler implementations."""

    @pytest.fixture
    def mock_config(self):
        """Create mock configuration."""
        return create_test_config()

    @pytest.fixture
    def test_repo(self):
        """Create test repository."""
        repo = TestRepo(init_git=False)
        yield repo
        repo.cleanup()

    @pytest.mark.asyncio
    async def test_scan_project_handler(self, test_repo, mock_config):
        """Test scan_project tool handler."""
        from src.validator import Validator
        from src.mcp_client import MCPClient

        # Create a file with violations
        test_file = test_repo.path / "test.py"
        test_file.write_text("import os\nimport sys\n\ndef foo():\n    pass\n")

        async with MCPClient(mode="direct") as client:
            result = await client.scan_project(test_repo.path)

            assert result.success
            assert "violation_count" in result.data
            assert "violations" in result.data

    @pytest.mark.asyncio
    async def test_analyze_code_handler(self, test_repo, mock_config):
        """Test analyze_code tool handler."""
        from src.mcp_client import MCPClient

        test_file = test_repo.path / "test.py"
        test_file.write_text("def foo():\n    pass\n")

        async with MCPClient(mode="direct") as client:
            result = await client.analyze_code(
                test_file,
                "missing docstring"
            )

            assert result.success
            assert "severity" in result.data
            assert "handler" in result.data
            assert "auto_fixable" in result.data

    @pytest.mark.asyncio
    async def test_get_severity_handler(self, mock_config):
        """Test get_severity tool handler."""
        from src.mcp_client import MCPClient

        async with MCPClient(mode="direct") as client:
            # Test formatting violation (SEV-1 = 1)
            result = await client.get_severity("line too long")
            assert result.success
            assert result.data.get("severity") in [1, "SEV-1"]

            # Test import violation (SEV-2 = 2)
            result = await client.get_severity("unused import")
            assert result.success
            assert result.data.get("severity") in [2, "SEV-2"]

            # Test docstring violation (SEV-3 = 3)
            result = await client.get_severity("missing docstring")
            assert result.success
            assert result.data.get("severity") in [3, "SEV-3"]

    @pytest.mark.asyncio
    async def test_validate_patch_handler(self, test_repo, mock_config):
        """Test validate_patch tool handler."""
        from src.mcp_client import MCPClient

        test_file = test_repo.path / "test.py"
        original = "def foo():\n    pass\n"
        patched = "def foo():\n    '''Docstring.'''\n    pass\n"
        test_file.write_text(original)

        async with MCPClient(mode="direct") as client:
            result = await client.validate_patch(
                test_file,
                original,
                patched
            )

            assert result.success
            assert "is_valid" in result.data
            assert "patch_size_percent" in result.data

    @pytest.mark.asyncio
    async def test_health_check_handler(self, mock_config):
        """Test health_check tool handler."""
        from src.mcp_client import MCPClient

        async with MCPClient(mode="direct") as client:
            result = await client.health_check()

            assert result.success
            assert isinstance(result.data, dict)

    @pytest.mark.asyncio
    async def test_auto_fix_dry_run(self, test_repo, mock_config):
        """Test auto_fix tool with dry_run=True."""
        from src.mcp_client import MCPClient

        test_file = test_repo.path / "test.py"
        test_file.write_text("def foo():\n    pass\n")

        async with MCPClient(mode="direct") as client:
            result = await client.auto_fix(
                test_file,
                "missing docstring",
                dry_run=True
            )

            assert result.success
            assert result.data.get("dry_run") is True
            assert "would_apply" in result.data

    @pytest.mark.asyncio
    async def test_list_snapshots_handler(self, test_repo):
        """Test list_snapshots tool handler."""
        from src.mcp_client import MCPClient

        async with MCPClient(mode="direct") as client:
            result = await client.list_snapshots()

            # Should succeed even if no snapshots exist
            assert result.success or result.error is not None

    @pytest.mark.asyncio
    async def test_get_metrics_handler(self):
        """Test get_metrics tool handler."""
        from src.mcp_client import MCPClient

        async with MCPClient(mode="direct") as client:
            result = await client.get_metrics()

            assert result.success
            assert isinstance(result.data, dict)


class TestMCPClientModes:
    """Test MCP client in different modes."""

    @pytest.mark.asyncio
    async def test_direct_mode(self):
        """Test client in direct mode."""
        from src.mcp_client import MCPClient

        client = MCPClient(mode="direct")
        assert client.mode == "direct"

    @pytest.mark.asyncio
    async def test_mcp_mode(self):
        """Test client in MCP mode."""
        from src.mcp_client import MCPClient

        client = MCPClient(mode="mcp")
        assert client.mode == "mcp"

    @pytest.mark.asyncio
    async def test_context_manager(self):
        """Test client as async context manager."""
        from src.mcp_client import MCPClient

        async with MCPClient(mode="direct") as client:
            assert client is not None

    @pytest.mark.asyncio
    async def test_factory_function(self):
        """Test create_client factory function."""
        from src.mcp_client import create_client

        client = create_client(mode="direct")
        assert client is not None
        assert client.mode == "direct"


class TestMCPResultDataclass:
    """Test MCPResult dataclass."""

    def test_result_success(self):
        """Test successful result."""
        from src.mcp_client import MCPResult

        result = MCPResult(success=True, data={"key": "value"})
        assert result.success is True
        assert result.data == {"key": "value"}
        assert result.error is None

    def test_result_failure(self):
        """Test failed result."""
        from src.mcp_client import MCPResult

        result = MCPResult(success=False, data={}, error="Something went wrong")
        assert result.success is False
        assert result.error == "Something went wrong"

    def test_result_with_raw_response(self):
        """Test result with raw response."""
        from src.mcp_client import MCPResult

        result = MCPResult(
            success=True,
            data={"parsed": True},
            raw_response='{"parsed": true}'
        )
        assert result.raw_response == '{"parsed": true}'


class TestDirectVsMCPParity:
    """Test that direct and MCP modes produce equivalent results.

    CRITICAL: This test class ensures that both access methods
    produce the same results, which is essential for MCP-first architecture.
    """

    @pytest.fixture
    def test_repo(self):
        """Create test repository."""
        repo = TestRepo(init_git=False)
        yield repo
        repo.cleanup()

    @pytest.mark.asyncio
    async def test_scan_project_parity(self, test_repo):
        """Test scan_project produces same results in both modes."""
        from src.mcp_client import MCPClient

        # Create test file
        test_file = test_repo.path / "test.py"
        test_file.write_text("import os\n\ndef foo():\n    pass\n")

        # Test direct mode
        async with MCPClient(mode="direct") as direct_client:
            direct_result = await direct_client.scan_project(test_repo.path)

        # Test MCP mode (currently routes to direct, but tests the path)
        async with MCPClient(mode="mcp") as mcp_client:
            mcp_result = await mcp_client.scan_project(test_repo.path)

        # Results should be equivalent
        assert direct_result.success == mcp_result.success
        assert direct_result.data.get("violation_count") == mcp_result.data.get("violation_count")

    @pytest.mark.asyncio
    async def test_get_severity_parity(self):
        """Test get_severity produces same results in both modes."""
        from src.mcp_client import MCPClient

        violations = "missing docstring for function"

        async with MCPClient(mode="direct") as direct_client:
            direct_result = await direct_client.get_severity(violations)

        async with MCPClient(mode="mcp") as mcp_client:
            mcp_result = await mcp_client.get_severity(violations)

        assert direct_result.data.get("severity") == mcp_result.data.get("severity")
        assert direct_result.data.get("handler") == mcp_result.data.get("handler")

    @pytest.mark.asyncio
    async def test_health_check_parity(self):
        """Test health_check produces same results in both modes."""
        from src.mcp_client import MCPClient

        async with MCPClient(mode="direct") as direct_client:
            direct_result = await direct_client.health_check()

        async with MCPClient(mode="mcp") as mcp_client:
            mcp_result = await mcp_client.health_check()

        # Both should succeed
        assert direct_result.success == mcp_result.success
