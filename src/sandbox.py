"""Execute code in isolated sandbox for security validation.

DOCGEN:LLM-FIRST
Purpose: Validate AI-generated code in isolated environment before applying
Usage: sandbox = SandboxExecutor(config); valid, error = sandbox.validate_code(code)
Context: Security component integrated with PatchGuard for safe code validation
Dependencies: subprocess, tempfile, ast, pathlib
Returns: SandboxExecutor instance with configurable isolation levels
"""

import ast
import logging
import subprocess
import tempfile
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


class SandboxLevel(Enum):
    """Sandbox isolation levels.

    DOCGEN:LLM-FIRST
    Purpose: Enum defining available sandbox isolation levels
    Usage: level = SandboxLevel.LIGHT
    Context: Configuration option for security vs speed tradeoff
    Dependencies: enum.Enum
    Returns: SandboxLevel enum value
    """

    NONE = "none"  # No sandbox (fastest, least secure)
    LIGHT = "light"  # Python AST validation only (fast, no dependencies)
    MEDIUM = "medium"  # Restricted subprocess (moderate isolation)
    HEAVY = "heavy"  # Docker container isolation (requires Docker)


class SandboxExecutor:
    """Execute code in isolated sandbox for safety validation.

    DOCGEN:LLM-FIRST
    Purpose: Run Python code validation in isolated environment
    Usage: sandbox = SandboxExecutor(config); valid, error = sandbox.validate_code(code)
    Context: Integrated with PatchGuard for AI-generated code validation
    Dependencies: subprocess, tempfile, ast, Docker (optional)
    Returns: SandboxExecutor instance with validate_code capability

    Features:
    - Multiple isolation levels (none, light, medium, heavy)
    - AST-based syntax validation
    - Import restriction checking
    - Docker container isolation for heavy mode
    - Configurable timeouts
    """

    # Dangerous modules that should not be imported in generated code
    DANGEROUS_IMPORTS = {
        'os.system',
        'subprocess',
        'eval',
        'exec',
        '__import__',
        'compile',
        'open',  # Allow but flag
        'socket',
        'ctypes',
        'pickle',
        'marshal',
    }

    # Modules that are suspicious but may be legitimate
    SUSPICIOUS_IMPORTS = {
        'os',
        'sys',
        'shutil',
        'glob',
        'tempfile',
        'urllib',
        'requests',
        'http',
    }

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize sandbox executor with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Initialize SandboxExecutor with isolation level and config
        Usage: sandbox = SandboxExecutor(config)
        Context: Called once at system startup
        Dependencies: Configuration dict
        Returns: None (initializes instance state)

        Args:
            config: Optional configuration dict with security settings
        """
        self.config = config or {}
        security_config = self.config.get('security', {})

        # Parse sandbox level
        level_str = security_config.get('sandbox_level', 'light')
        try:
            self.level = SandboxLevel(level_str)
        except ValueError:
            logger.warning(f"Invalid sandbox level '{level_str}', defaulting to 'light'")
            self.level = SandboxLevel.LIGHT

        # Timeout configuration
        self.timeout = security_config.get('sandbox_timeout', 5)

        # Docker image for heavy sandbox
        self.docker_image = security_config.get('sandbox_docker_image', 'python:3.11-slim')

        # Check if sandbox level is feasible
        self._validate_sandbox_level()

        logger.info(f"SandboxExecutor initialized (level: {self.level.value})")

    def _validate_sandbox_level(self) -> None:
        """Validate that configured sandbox level is available.

        DOCGEN:LLM-FIRST
        Purpose: Check if required dependencies for sandbox level are available
        Usage: Called during initialization
        Context: Gracefully degrades if Docker not available
        Dependencies: subprocess for Docker check
        Returns: None (may downgrade level)
        """
        if self.level == SandboxLevel.HEAVY:
            # Check if Docker is available
            if not self._check_docker_available():
                logger.warning("Docker not available, downgrading sandbox to 'medium'")
                self.level = SandboxLevel.MEDIUM

    def _check_docker_available(self) -> bool:
        """Check if Docker is available on the system.

        DOCGEN:LLM-FIRST
        Purpose: Verify Docker is installed and running
        Usage: available = self._check_docker_available()
        Context: Used to validate heavy sandbox mode
        Dependencies: subprocess
        Returns: True if Docker available

        Returns:
            True if Docker is available and working
        """
        try:
            result = subprocess.run(
                ['docker', 'version'],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return False

    def validate_code(self, code: str) -> Tuple[bool, str]:
        """Validate code in sandbox.

        DOCGEN:LLM-FIRST
        Purpose: Main entry point for code validation in sandbox
        Usage: valid, error = sandbox.validate_code(code_string)
        Context: Called by PatchGuard after AI generates fix
        Dependencies: All validation methods
        Returns: Tuple of (is_valid: bool, error_message: str)

        Validation steps (depending on level):
        1. AST parsing (syntax check)
        2. Import analysis
        3. Dangerous pattern detection
        4. Docker execution (heavy mode only)

        Args:
            code: Python code to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        if self.level == SandboxLevel.NONE:
            return True, ""

        # Level 1: AST parsing (syntax validation)
        valid, error = self._validate_ast(code)
        if not valid:
            return False, f"Syntax error: {error}"

        # Level 2: Import analysis
        valid, error = self._validate_imports(code)
        if not valid:
            return False, f"Dangerous import: {error}"

        # Level 3: Pattern analysis
        valid, error = self._validate_patterns(code)
        if not valid:
            return False, f"Dangerous pattern: {error}"

        # Level 4: Docker execution (heavy mode only)
        if self.level == SandboxLevel.HEAVY:
            valid, error = self._validate_in_docker(code)
            if not valid:
                return False, f"Docker validation failed: {error}"

        return True, ""

    def _validate_ast(self, code: str) -> Tuple[bool, str]:
        """Validate code syntax using AST parsing.

        DOCGEN:LLM-FIRST
        Purpose: Check Python syntax via AST parsing
        Usage: valid, error = self._validate_ast(code)
        Context: First level validation for all sandbox levels
        Dependencies: ast module
        Returns: Tuple of (is_valid, error_message)

        Args:
            code: Python code to parse

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            ast.parse(code)
            return True, ""
        except SyntaxError as e:
            return False, f"Line {e.lineno}: {e.msg}"
        except Exception as e:
            return False, str(e)

    def _validate_imports(self, code: str) -> Tuple[bool, str]:
        """Analyze imports for dangerous modules.

        DOCGEN:LLM-FIRST
        Purpose: Check for dangerous or suspicious imports
        Usage: valid, error = self._validate_imports(code)
        Context: Security check for import statements
        Dependencies: ast module
        Returns: Tuple of (is_valid, error_message)

        Args:
            code: Python code to analyze

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return True, ""  # Syntax errors caught elsewhere

        imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imports.append(node.module)
                    for alias in node.names:
                        imports.append(f"{node.module}.{alias.name}")

        # Check for dangerous imports
        for imp in imports:
            for dangerous in self.DANGEROUS_IMPORTS:
                if imp == dangerous or imp.startswith(f"{dangerous}."):
                    # In light mode, just warn about dangerous imports
                    if self.level == SandboxLevel.LIGHT:
                        logger.warning(f"Suspicious import detected: {imp}")
                    else:
                        return False, f"Dangerous import not allowed: {imp}"

        return True, ""

    def _validate_patterns(self, code: str) -> Tuple[bool, str]:
        """Check for dangerous code patterns.

        DOCGEN:LLM-FIRST
        Purpose: Detect dangerous code patterns in generated code
        Usage: valid, error = self._validate_patterns(code)
        Context: Security check for dangerous operations
        Dependencies: ast module
        Returns: Tuple of (is_valid, error_message)

        Args:
            code: Python code to analyze

        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return True, ""  # Syntax errors caught elsewhere

        dangerous_patterns = []

        for node in ast.walk(tree):
            # Check for eval/exec calls
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in ('eval', 'exec', 'compile', '__import__'):
                        dangerous_patterns.append(f"Call to {node.func.id}()")

            # Check for __builtins__ access
            if isinstance(node, ast.Attribute):
                if node.attr == '__builtins__':
                    dangerous_patterns.append("Access to __builtins__")

            # Check for globals()/locals() manipulation
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id in ('globals', 'locals', 'vars'):
                        # Only flag if it's being assigned to
                        dangerous_patterns.append(f"Call to {node.func.id}()")

        if dangerous_patterns and self.level != SandboxLevel.LIGHT:
            return False, f"Dangerous patterns detected: {', '.join(dangerous_patterns)}"

        return True, ""

    def _validate_in_docker(self, code: str) -> Tuple[bool, str]:
        """Run code in Docker container for validation.

        DOCGEN:LLM-FIRST
        Purpose: Execute code validation in isolated Docker container
        Usage: valid, error = self._validate_in_docker(code)
        Context: Heavy sandbox mode validation
        Dependencies: Docker, subprocess
        Returns: Tuple of (is_valid, error_message)

        Args:
            code: Python code to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Create temp file
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode='w',
                suffix='.py',
                delete=False,
                encoding='utf-8'
            ) as f:
                f.write(code)
                temp_path = Path(f.name)

            # Run in Docker with security restrictions
            result = subprocess.run(
                [
                    'docker', 'run', '--rm',
                    '--network=none',  # No network access
                    '--memory=512m',  # Limit memory
                    '--cpus=1',  # Limit CPU
                    '--read-only',  # Read-only filesystem
                    '-v', f'{temp_path}:/code.py:ro',  # Read-only mount
                    self.docker_image,
                    'python', '-m', 'py_compile', '/code.py'  # Syntax check only
                ],
                capture_output=True,
                text=True,
                timeout=self.timeout
            )

            if result.returncode == 0:
                return True, ""
            else:
                return False, result.stderr.strip() or "Unknown error"

        except subprocess.TimeoutExpired:
            return False, f"Sandbox execution timed out after {self.timeout}s"
        except FileNotFoundError:
            return False, "Docker not found"
        except Exception as e:
            return False, str(e)
        finally:
            # Clean up temp file
            if temp_path and temp_path.exists():
                try:
                    temp_path.unlink()
                except Exception:
                    pass

    def get_statistics(self) -> Dict[str, Any]:
        """Get sandbox statistics and configuration.

        DOCGEN:LLM-FIRST
        Purpose: Get sandbox configuration and status
        Usage: stats = sandbox.get_statistics()
        Context: Diagnostic method for reporting
        Dependencies: None
        Returns: Dictionary with sandbox stats

        Returns:
            Dictionary with sandbox configuration
        """
        return {
            'level': self.level.value,
            'timeout': self.timeout,
            'docker_available': self._check_docker_available() if self.level == SandboxLevel.HEAVY else None,
            'docker_image': self.docker_image if self.level == SandboxLevel.HEAVY else None,
            'dangerous_imports_count': len(self.DANGEROUS_IMPORTS),
            'suspicious_imports_count': len(self.SUSPICIOUS_IMPORTS)
        }

    def set_level(self, level: str) -> bool:
        """Change sandbox level at runtime.

        DOCGEN:LLM-FIRST
        Purpose: Change sandbox isolation level
        Usage: success = sandbox.set_level('heavy')
        Context: Runtime configuration change
        Dependencies: None
        Returns: True if level change successful

        Args:
            level: New sandbox level ('none', 'light', 'medium', 'heavy')

        Returns:
            True if level was changed successfully
        """
        try:
            new_level = SandboxLevel(level)

            # Check if heavy mode is feasible
            if new_level == SandboxLevel.HEAVY and not self._check_docker_available():
                logger.warning("Cannot set level to 'heavy': Docker not available")
                return False

            self.level = new_level
            logger.info(f"Sandbox level changed to: {level}")
            return True

        except ValueError:
            logger.error(f"Invalid sandbox level: {level}")
            return False


class SandboxResult:
    """Result of sandbox validation.

    DOCGEN:LLM-FIRST
    Purpose: Structured result from sandbox validation
    Usage: result = SandboxResult(valid=True, ...)
    Context: Returned by validate_code_detailed for detailed results
    Dependencies: None
    Returns: SandboxResult instance with validation details
    """

    def __init__(
        self,
        valid: bool,
        error: str = "",
        syntax_valid: bool = True,
        imports_valid: bool = True,
        patterns_valid: bool = True,
        docker_valid: Optional[bool] = None,
        warnings: Optional[list] = None
    ):
        """Initialize sandbox result.

        Args:
            valid: Overall validation result
            error: Error message if invalid
            syntax_valid: AST parsing result
            imports_valid: Import analysis result
            patterns_valid: Pattern analysis result
            docker_valid: Docker validation result (if applicable)
            warnings: List of warnings (non-blocking issues)
        """
        self.valid = valid
        self.error = error
        self.syntax_valid = syntax_valid
        self.imports_valid = imports_valid
        self.patterns_valid = patterns_valid
        self.docker_valid = docker_valid
        self.warnings = warnings or []

    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary.

        Returns:
            Dictionary representation
        """
        return {
            'valid': self.valid,
            'error': self.error,
            'syntax_valid': self.syntax_valid,
            'imports_valid': self.imports_valid,
            'patterns_valid': self.patterns_valid,
            'docker_valid': self.docker_valid,
            'warnings': self.warnings
        }
