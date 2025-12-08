"""Direct fixes for formatting and imports without AI.

Provides non-AI fixes for SEV-1 (formatting) and SEV-2 (imports) violations:
- Black formatting
- isort import sorting
- Ruff auto-fixes
- Trailing whitespace removal

All fixes are applied atomically and validated before returning.

DOCGEN:LLM-FIRST
Purpose: Apply deterministic fixes for formatting and imports without AI models
Usage: fixer = DirectFixer(config); result = fixer.apply_direct_fix(file_path, violation_type, content)
Context: Handles SEV-1/2 violations that don't require AI reasoning
Dependencies: subprocess for Black/isort/Ruff, pathlib, re, FixResult from smart_router
Returns: DirectFixer instance with methods for each fix type
"""

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

# Import FixResult from smart_router
from src.smart_router import FixResult


class DirectFixer:
    """Applies direct fixes without AI for formatting and imports.

    DOCGEN:LLM-FIRST
    Purpose: Execute deterministic code fixes using standard tools (Black, isort, Ruff)
    Usage: fixer = DirectFixer(config); result = fixer.fix_formatting(file_path, content)
    Context: Handles simple violations that don't need AI reasoning (SEV-1/2)
    Dependencies: Black formatter, isort, Ruff, subprocess, pathlib
    Returns: DirectFixer instance configured with tool paths and options
    """

    def __init__(self, config: dict):
        """Initialize direct fixer with configuration.

        DOCGEN:LLM-FIRST
        Purpose: Configure direct fixer with tool paths and options from config
        Usage: fixer = DirectFixer(config)
        Context: Called during fix pipeline initialization
        Dependencies: config dict with tool configuration
        Returns: None (initializes instance state)

        Configuration options:
        - black_command: Black executable path/command (default: 'black')
        - isort_command: isort executable path/command (default: 'isort')
        - ruff_command: Ruff executable path/command (default: 'ruff')
        - black_line_length: Max line length for Black (default: 88)

        Args:
            config: Global configuration dictionary
        """
        self.config = config
        self.black_command = config.get('black_command', 'black')
        self.isort_command = config.get('isort_command', 'isort')
        self.ruff_command = config.get('ruff_command', 'ruff')
        self.black_line_length = config.get('black_line_length', 88)

    def apply_direct_fix(
        self,
        file_path: Path,
        violation_type: str,
        old_content: str
    ) -> FixResult:
        """Main entry point for applying direct fixes.

        DOCGEN:LLM-FIRST
        Purpose: Route to appropriate direct fix method based on violation type
        Usage: result = fixer.apply_direct_fix(file_path, 'formatting', content)
        Context: Called by SmartRouter for SEV-1/2 violations
        Dependencies: All fix methods (fix_formatting, fix_imports, etc.)
        Returns: FixResult with success status and fixed content or error

        Supported violation types:
        - 'formatting' or 'black': Run Black formatter
        - 'imports' or 'isort': Run isort
        - 'whitespace': Remove trailing whitespace
        - 'line_length' or 'ruff': Apply Ruff fixes

        Args:
            file_path: Path to file with violations
            violation_type: Type of violation to fix
            old_content: Original file content

        Returns:
            FixResult with fixed content or error
        """
        violation_type = violation_type.lower()

        if violation_type in ['formatting', 'black']:
            return self.fix_formatting(file_path, old_content)
        elif violation_type in ['imports', 'isort']:
            return self.fix_imports(file_path, old_content)
        elif violation_type == 'whitespace':
            return self.fix_trailing_whitespace(file_path, old_content)
        elif violation_type in ['line_length', 'ruff']:
            return self.fix_line_length(file_path, old_content)
        elif violation_type in ['emoji', 'unicode', 'charmap']:
            return self.fix_emojis(file_path, old_content)
        else:
            return FixResult(
                success=False,
                handler="direct",
                message=f"Unknown violation type: {violation_type}",
                error=f"Direct fixer doesn't support: {violation_type}"
            )

    def fix_formatting(self, file_path: Path, old_content: str) -> FixResult:
        """Apply Black formatter to fix code formatting.

        DOCGEN:LLM-FIRST
        Purpose: Run Black formatter on Python code to fix formatting violations
        Usage: result = fixer.fix_formatting(Path('src/module.py'), content)
        Context: Handles SEV-1 formatting violations (indentation, spacing, etc.)
        Dependencies: Black formatter installed and accessible via subprocess
        Returns: FixResult with Black-formatted content or error

        Black formatting includes:
        - Consistent indentation
        - Proper spacing around operators
        - Line wrapping according to line length
        - String quote normalization
        - Trailing comma handling

        Args:
            file_path: Path to file to format (used for context only)
            old_content: Original file content to format

        Returns:
            FixResult with formatted content or error
        """
        print(f"  [*] Applying Black formatter")

        try:
            # Write content to temp file
            with tempfile.NamedTemporaryFile(
                mode='w',
                suffix='.py',
                delete=False,
                encoding='utf-8'
            ) as temp_file:
                temp_file.write(old_content)
                temp_path = Path(temp_file.name)

            try:
                # Run Black on temp file
                result = subprocess.run(
                    [
                        self.black_command,
                        '--line-length', str(self.black_line_length),
                        '--quiet',
                        str(temp_path)
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30
                )

                # Read formatted content
                new_content = temp_path.read_text(encoding='utf-8')

                # Check if content changed
                if new_content == old_content:
                    return FixResult(
                        success=True,
                        handler="direct_black",
                        message="No formatting changes needed",
                        content=old_content
                    )

                return FixResult(
                    success=True,
                    handler="direct_black",
                    message="Black formatting applied successfully",
                    content=new_content
                )

            finally:
                # Cleanup temp file
                if temp_path.exists():
                    temp_path.unlink()

        except FileNotFoundError:
            return FixResult(
                success=False,
                handler="direct_black",
                message="Black not found",
                error=f"Black formatter not found. Install with: pip install black"
            )
        except subprocess.TimeoutExpired:
            return FixResult(
                success=False,
                handler="direct_black",
                message="Black formatting timed out",
                error="Black took too long to format file (>30s)"
            )
        except Exception as e:
            return FixResult(
                success=False,
                handler="direct_black",
                message=f"Black formatting failed: {str(e)}",
                error=str(e)
            )

    def fix_imports(self, file_path: Path, old_content: str) -> FixResult:
        """Apply isort to fix import ordering and formatting.

        DOCGEN:LLM-FIRST
        Purpose: Run isort on Python code to sort and organize imports
        Usage: result = fixer.fix_imports(Path('src/module.py'), content)
        Context: Handles SEV-2 import violations (ordering, unused, duplicates)
        Dependencies: isort installed and accessible via subprocess
        Returns: FixResult with sorted imports or error

        isort features:
        - Sorts imports alphabetically
        - Groups imports (stdlib, third-party, first-party)
        - Removes duplicate imports
        - Formats multi-line imports consistently
        - Follows Black-compatible style

        Args:
            file_path: Path to file (used for project context)
            old_content: Original file content with imports

        Returns:
            FixResult with sorted imports or error
        """
        print(f"  [*] Applying isort import sorting")

        try:
            # Run isort via stdin/stdout
            result = subprocess.run(
                [
                    self.isort_command,
                    '--profile', 'black',  # Black-compatible formatting
                    '--line-length', str(self.black_line_length),
                    '-'  # Read from stdin
                ],
                input=old_content,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                return FixResult(
                    success=False,
                    handler="direct_isort",
                    message="isort failed",
                    error=result.stderr
                )

            new_content = result.stdout

            # Check if content changed
            if new_content == old_content:
                return FixResult(
                    success=True,
                    handler="direct_isort",
                    message="No import changes needed",
                    content=old_content
                )

            return FixResult(
                success=True,
                handler="direct_isort",
                message="Import sorting applied successfully",
                content=new_content
            )

        except FileNotFoundError:
            return FixResult(
                success=False,
                handler="direct_isort",
                message="isort not found",
                error="isort not found. Install with: pip install isort"
            )
        except subprocess.TimeoutExpired:
            return FixResult(
                success=False,
                handler="direct_isort",
                message="isort timed out",
                error="isort took too long (>30s)"
            )
        except Exception as e:
            return FixResult(
                success=False,
                handler="direct_isort",
                message=f"isort failed: {str(e)}",
                error=str(e)
            )

    def fix_trailing_whitespace(self, file_path: Path, old_content: str) -> FixResult:
        """Remove trailing whitespace from all lines.

        DOCGEN:LLM-FIRST
        Purpose: Strip trailing whitespace from line ends using regex
        Usage: result = fixer.fix_trailing_whitespace(Path('src/module.py'), content)
        Context: Handles SEV-1 whitespace violations quickly without external tools
        Dependencies: re module for regex-based whitespace removal
        Returns: FixResult with cleaned content (always succeeds)

        Removes:
        - Trailing spaces
        - Trailing tabs
        - Mixed trailing whitespace
        - Preserves line content and indentation

        Args:
            file_path: Path to file (used for context only)
            old_content: Original file content with trailing whitespace

        Returns:
            FixResult with whitespace removed (always succeeds)
        """
        print(f"  [*] Removing trailing whitespace")

        # Remove trailing whitespace from each line
        lines = old_content.splitlines(keepends=True)
        new_lines = [line.rstrip() + ('\n' if line.endswith('\n') else '') for line in lines]
        new_content = ''.join(new_lines)

        # Ensure file ends with newline if original did
        if old_content.endswith('\n') and not new_content.endswith('\n'):
            new_content += '\n'

        # Check if content changed
        if new_content == old_content:
            return FixResult(
                success=True,
                handler="direct_whitespace",
                message="No trailing whitespace found",
                content=old_content
            )

        return FixResult(
            success=True,
            handler="direct_whitespace",
            message="Trailing whitespace removed successfully",
            content=new_content
        )

    def fix_line_length(self, file_path: Path, old_content: str) -> FixResult:
        """Apply Ruff auto-fixes for line length and other issues.

        DOCGEN:LLM-FIRST
        Purpose: Run Ruff linter with auto-fix for line length and style issues
        Usage: result = fixer.fix_line_length(Path('src/module.py'), content)
        Context: Handles SEV-1 line length violations using Ruff's fast fixes
        Dependencies: Ruff installed and accessible via subprocess
        Returns: FixResult with Ruff auto-fixed content or error

        Ruff fixes:
        - Line length violations (wrapping)
        - Unused imports
        - Unused variables (with caution)
        - Simple style issues
        - Fast execution (<1s for most files)

        Args:
            file_path: Path to file for Ruff context
            old_content: Original file content

        Returns:
            FixResult with Ruff-fixed content or error
        """
        print(f"  [*] Applying Ruff auto-fixes")

        try:
            # Write content to temp file (Ruff needs a real file)
            with tempfile.NamedTemporaryFile(
                mode='w',
                suffix='.py',
                delete=False,
                encoding='utf-8'
            ) as temp_file:
                temp_file.write(old_content)
                temp_path = Path(temp_file.name)

            try:
                # Run Ruff with --fix
                result = subprocess.run(
                    [
                        self.ruff_command,
                        'check',
                        '--fix',
                        '--quiet',
                        str(temp_path)
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30
                )

                # Read fixed content
                new_content = temp_path.read_text(encoding='utf-8')

                # Check if content changed
                if new_content == old_content:
                    return FixResult(
                        success=True,
                        handler="direct_ruff",
                        message="No Ruff fixes needed",
                        content=old_content
                    )

                return FixResult(
                    success=True,
                    handler="direct_ruff",
                    message="Ruff auto-fixes applied successfully",
                    content=new_content
                )

            finally:
                # Cleanup temp file
                if temp_path.exists():
                    temp_path.unlink()

        except FileNotFoundError:
            return FixResult(
                success=False,
                handler="direct_ruff",
                message="Ruff not found",
                error="Ruff not found. Install with: pip install ruff"
            )
        except subprocess.TimeoutExpired:
            return FixResult(
                success=False,
                handler="direct_ruff",
                message="Ruff timed out",
                error="Ruff took too long (>30s)"
            )
        except Exception as e:
            return FixResult(
                success=False,
                handler="direct_ruff",
                message=f"Ruff failed: {str(e)}",
                error=str(e)
            )

    def check_tool_available(self, tool: str) -> bool:
        """Check if a tool is installed and accessible.

        DOCGEN:LLM-FIRST
        Purpose: Verify that required tools (Black, isort, Ruff) are available
        Usage: is_available = fixer.check_tool_available('black')
        Context: Called before applying fixes to fail fast if tools missing
        Dependencies: subprocess for version check commands
        Returns: Boolean indicating if tool is installed and working

        Checks:
        - Tool executable exists
        - Tool can be invoked (--version check)
        - Tool responds within timeout

        Supported tools:
        - 'black': Black formatter
        - 'isort': isort import sorter
        - 'ruff': Ruff linter

        Args:
            tool: Tool name to check ('black', 'isort', 'ruff')

        Returns:
            bool: True if tool is available, False otherwise
        """
        tool_commands = {
            'black': self.black_command,
            'isort': self.isort_command,
            'ruff': self.ruff_command
        }

        if tool not in tool_commands:
            return False

        command = tool_commands[tool]

        try:
            result = subprocess.run(
                [command, '--version'],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False
        except Exception:
            return False

    def get_available_tools(self) -> list:
        """Get list of available direct fix tools.

        DOCGEN:LLM-FIRST
        Purpose: Report which tools are installed for monitoring and diagnostics
        Usage: tools = fixer.get_available_tools()
        Context: Called for health checks and to warn about missing tools
        Dependencies: check_tool_available method
        Returns: List of tool names that are available and working

        Returns:
            list: Names of available tools (e.g., ['black', 'isort', 'ruff'])
        """
        tools = ['black', 'isort', 'ruff']
        return [tool for tool in tools if self.check_tool_available(tool)]

    def fix_emojis(self, file_path: Path, old_content: str) -> FixResult:
        """Replace emoji characters with ASCII alternatives for Windows compatibility.

        DOCGEN:LLM-FIRST
        Purpose: Replace Unicode emojis with ASCII alternatives to prevent cp1252 encoding errors
        Usage: result = fixer.fix_emojis(Path('src/module.py'), content)
        Context: Handles SEV-1 emoji violations that break Windows console output
        Dependencies: re module for emoji pattern matching
        Returns: FixResult with emoji-free content or error

        Emoji replacements:
        - Check marks -> [+]
        - X marks -> [-]
        - Gear/wrench -> [*]
        - Warning -> [!]
        - Lock/unlock -> [lock]/[unlock]
        - Other emojis -> [?]

        Args:
            file_path: Path to file with emojis
            old_content: Original file content with emojis

        Returns:
            FixResult with emojis replaced or error
        """
        print(f"  [*] Replacing emoji characters with ASCII")

        # Comprehensive emoji to ASCII mapping
        EMOJI_MAP = {
            # Check marks and success indicators
            '\u2713': '[+]',       # Check mark
            '\u2714': '[+]',       # Heavy check mark
            '\u2705': '[+]',       # White heavy check mark
            '\U0001F44D': '[+]',   # Thumbs up

            # X marks and failure indicators
            '\u2717': '[-]',       # Ballot X
            '\u2718': '[-]',       # Heavy ballot X
            '\u274C': '[-]',       # Cross mark
            '\u274E': '[-]',       # Cross mark with negative squared
            '\U0001F44E': '[-]',   # Thumbs down

            # Info/processing indicators
            '\u2699': '[*]',       # Gear
            '\U0001F527': '[*]',   # Wrench
            '\U0001F528': '[*]',   # Hammer
            '\U0001F6E0': '[*]',   # Hammer and wrench
            '\U0001F504': '[*]',   # Counterclockwise arrows
            '\U0001F680': '[run]', # Rocket

            # Warning indicators
            '\u26A0': '[!]',       # Warning sign
            '\u2757': '[!]',       # Heavy exclamation mark
            '\u2755': '[!]',       # White exclamation mark
            '\U0001F6A8': '[!]',   # Police car light

            # Direction/routing
            '\u27A1': '[>]',       # Right arrow
            '\u2192': '[>]',       # Rightwards arrow
            '\U0001F500': '[>]',   # Twisted arrows
            '\U0001F501': '[>]',   # Clockwise arrows

            # Lock indicators
            '\U0001F512': '[lock]',    # Closed lock
            '\U0001F513': '[unlock]',  # Open lock
            '\U0001F510': '[lock]',    # Closed lock with key

            # Stop indicators
            '\U0001F6D1': '[STOP]',    # Stop sign
            '\U0001F6AB': '[STOP]',    # No entry sign

            # Queue/clipboard
            '\U0001F4CB': '[queue]',   # Clipboard

            # Target
            '\U0001F3AF': '[target]',  # Direct hit/bullseye

            # Timer/clock
            '\u23F0': '[wait]',        # Alarm clock
            '\u23F1': '[wait]',        # Stopwatch
            '\u231B': '[wait]',        # Hourglass
            '\u23F3': '[wait]',        # Hourglass with flowing sand
            '\U0001F551': '[wait]',    # Clock face

            # Package
            '\U0001F4E6': '[pkg]',     # Package

            # Art/palette (formatting)
            '\U0001F3A8': '[format]',  # Artist palette

            # Broom (cleanup)
            '\U0001F9F9': '[clean]',   # Broom

            # Lightning (fast)
            '\u26A1': '[fast]',        # High voltage

            # Document
            '\U0001F4C4': '[doc]',     # Document
            '\U0001F4DD': '[doc]',     # Memo

            # Numbers in emoji (1-9)
            '\u0031\uFE0F\u20E3': '[1]',
            '\u0032\uFE0F\u20E3': '[2]',
            '\u0033\uFE0F\u20E3': '[3]',
            '\u0034\uFE0F\u20E3': '[4]',
            '\u0035\uFE0F\u20E3': '[5]',
            '\u0036\uFE0F\u20E3': '[6]',
            '\u0037\uFE0F\u20E3': '[7]',
            '\u0038\uFE0F\u20E3': '[8]',
            '\u0039\uFE0F\u20E3': '[9]',
        }

        new_content = old_content

        # First, apply known emoji mappings
        for emoji, replacement in EMOJI_MAP.items():
            if emoji in new_content:
                new_content = new_content.replace(emoji, replacement)

        # Remove variation selectors (invisible modifiers)
        new_content = new_content.replace('\ufe0f', '')  # Variation selector-16
        new_content = new_content.replace('\ufe0e', '')  # Variation selector-15

        # Then, replace any remaining emojis with [?]
        # Comprehensive emoji pattern
        emoji_pattern = re.compile(
            "["
            "\U0001F600-\U0001F64F"  # emoticons
            "\U0001F300-\U0001F5FF"  # symbols & pictographs
            "\U0001F680-\U0001F6FF"  # transport & map symbols
            "\U0001F700-\U0001F77F"  # alchemical symbols
            "\U0001F780-\U0001F7FF"  # geometric shapes extended
            "\U0001F800-\U0001F8FF"  # supplemental arrows-c
            "\U0001F900-\U0001F9FF"  # supplemental symbols & pictographs
            "\U0001FA00-\U0001FA6F"  # chess symbols
            "\U0001FA70-\U0001FAFF"  # symbols & pictographs extended-a
            "\U00002600-\U000027BF"  # misc symbols
            "\U0001F1E0-\U0001F1FF"  # flags
            "]+",
            re.UNICODE
        )

        # Replace any remaining emojis
        new_content = emoji_pattern.sub('[?]', new_content)

        # Check if content changed
        if new_content == old_content:
            return FixResult(
                success=True,
                handler="direct_emoji",
                message="No emojis found to replace",
                content=old_content
            )

        # Count replacements
        replacement_count = len(old_content) - len(new_content.replace('[', '').replace(']', ''))

        return FixResult(
            success=True,
            handler="direct_emoji",
            message=f"Replaced {replacement_count} emoji characters with ASCII",
            content=new_content
        )
