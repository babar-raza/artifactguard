"""Extracts broader file context for AI-powered fixes.

Provides comprehensive context including imports, classes, functions,
and reverse dependencies for intelligent fix generation.
"""

import ast
import re
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class FileContext:
    """Broader file context for fix generation.

    DOCGEN:LLM-FIRST
    Purpose: Store comprehensive file context for intelligent fix generation
    Usage: context = FileContext(file_path, imports, classes, functions, module_docstring, related_files, dependents)
    Context: Dataclass used by ContextExtractor for gathering file information
    Dependencies: dataclasses, pathlib.Path, typing
    Returns: FileContext instance with all file metadata

    Contains all necessary information for LLM to understand
    file structure and generate accurate fixes.
    """
    file_path: Path
    imports: List[str]
    classes: List[Dict[str, Any]]  # {name, methods, signatures}
    functions: List[Dict[str, Any]]  # {name, signature, docstring}
    module_docstring: str
    related_files: List[Path]
    dependents: List[Path]  # Files that import this file (WF-3)


class ContextExtractor:
    """Extracts broader context for fix generation.

    DOCGEN:LLM-FIRST
    Purpose: Extract comprehensive file context for AI-powered fix generation
    Usage: extractor = ContextExtractor(project_root); context = extractor.extract_context(file_path)
    Context: Core component for gathering file context in src/context_extractor.py
    Dependencies: ast, re, pathlib.Path, typing
    Returns: ContextExtractor instance with context extraction methods

    Provides:
    - Import statements
    - Class and function definitions
    - Module documentation
    - Related files
    - Reverse dependencies (WF-3)
    """

    def __init__(self, project_root: Optional[Path] = None):
        """Initialize context extractor with project root.

        DOCGEN:LLM-FIRST
        Purpose: Initialize context extractor with project root for file resolution
        Usage: extractor = ContextExtractor(Path("/workspace"))
        Context: Constructor for ContextExtractor in context extraction pipeline
        Dependencies: pathlib.Path
        Returns: ContextExtractor instance

        Args:
            project_root: Root directory of project for file resolution.
                         Defaults to current directory if not provided.
        """
        self.project_root = project_root or Path.cwd()

    def extract_context(self, file_path: Path) -> FileContext:
        """Extract context from Python file.

        DOCGEN:LLM-FIRST
        Purpose: Extract comprehensive context from Python file including structure and dependencies
        Usage: context = extractor.extract_context(Path("src/utils.py"))
        Context: Main entry point for context extraction, used by fix generators
        Dependencies: ast, pathlib.Path
        Returns: FileContext object with all extracted information

        Gathers:
        - Imports
        - Classes with methods
        - Functions with signatures
        - Module docstring
        - Related files
        - Reverse dependencies

        Args:
            file_path: Path to Python file

        Returns:
            FileContext: Comprehensive file context
        """
        try:
            content = file_path.read_text(encoding='utf-8')
            tree = ast.parse(content)
        except Exception as e:
            print(f"  [!]  Failed to parse {file_path.name}: {e}")
            return self._empty_context(file_path)

        return FileContext(
            file_path=file_path,
            imports=self.get_imports(tree),
            classes=self.get_classes(tree),
            functions=self.get_functions(tree),
            module_docstring=ast.get_docstring(tree) or "",
            related_files=self._find_related_files(file_path, tree),
            dependents=self.get_dependents(file_path)
        )

    def get_imports(self, tree: ast.AST) -> List[str]:
        """Extract import statements from AST.

        DOCGEN:LLM-FIRST
        Purpose: Extract all import statements from parsed AST
        Usage: imports = extractor.get_imports(ast_tree)
        Context: Helper method for extracting import dependencies
        Dependencies: ast module
        Returns: List of import statement strings

        Handles:
        - import module
        - from module import name
        - from module import name as alias

        Args:
            tree: Parsed AST tree

        Returns:
            List[str]: Import statements as strings
        """
        imports = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        imports.append(f"import {alias.name} as {alias.asname}")
                    else:
                        imports.append(f"import {alias.name}")

            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                for alias in node.names:
                    if alias.asname:
                        imports.append(
                            f"from {module} import {alias.name} as {alias.asname}"
                        )
                    else:
                        imports.append(f"from {module} import {alias.name}")

        return imports

    def get_functions(self, tree: ast.AST) -> List[Dict[str, Any]]:
        """Extract function definitions from AST.

        DOCGEN:LLM-FIRST
        Purpose: Extract function definitions with signatures and docstrings from AST
        Usage: functions = extractor.get_functions(ast_tree)
        Context: Helper method for extracting function metadata
        Dependencies: ast module
        Returns: List of dicts with name, signature, and docstring

        Extracts:
        - Function name
        - Signature (parameters)
        - Docstring
        - Line numbers

        Args:
            tree: Parsed AST tree

        Returns:
            List[Dict]: Function metadata
        """
        functions = []

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                # Skip methods inside classes (handled by get_classes)
                parent = getattr(node, 'parent', None)
                if isinstance(parent, ast.ClassDef):
                    continue

                functions.append({
                    'name': node.name,
                    'signature': self._get_function_signature(node),
                    'docstring': ast.get_docstring(node) or "",
                    'lineno': node.lineno,
                    'end_lineno': node.end_lineno or node.lineno
                })

        return functions

    def get_classes(self, tree: ast.AST) -> List[Dict[str, Any]]:
        """Extract class definitions from AST.

        DOCGEN:LLM-FIRST
        Purpose: Extract class definitions with methods and signatures from AST
        Usage: classes = extractor.get_classes(ast_tree)
        Context: Helper method for extracting class metadata
        Dependencies: ast module
        Returns: List of dicts with name, methods, and docstrings

        Extracts:
        - Class name
        - Methods with signatures
        - Class docstring
        - Line numbers

        Args:
            tree: Parsed AST tree

        Returns:
            List[Dict]: Class metadata
        """
        classes = []

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                methods = []

                # Extract methods
                for item in node.body:
                    if isinstance(item, ast.FunctionDef):
                        methods.append({
                            'name': item.name,
                            'signature': self._get_function_signature(item)
                        })

                classes.append({
                    'name': node.name,
                    'methods': methods,
                    'docstring': ast.get_docstring(node) or "",
                    'lineno': node.lineno,
                    'end_lineno': node.end_lineno or node.lineno
                })

        return classes

    def get_dependents(self, file_path: Path) -> List[Path]:
        """Find all files that import the modified file (reverse dependencies).

        DOCGEN:LLM-FIRST
        Purpose: Find all files that import the modified file (reverse dependencies)
        Usage: dependents = extractor.get_dependents(Path("src/utils.py"))
        Context: WF-3 implementation for detecting reverse dependencies
        Dependencies: pathlib.Path, re module
        Returns: List of Path objects for files that import this module

        Implements WF-3: Reverse Dependency Search for cross-file context.

        Searches entire project for imports of this module to catch
        breaking changes when function signatures change.

        Args:
            file_path: Path to file being modified

        Returns:
            List[Path]: Files that import this module
        """
        module_name = self._get_module_name(file_path)
        if not module_name:
            return []

        dependent_files = []

        # Search entire codebase for imports of this module
        for py_file in self.project_root.glob('**/*.py'):
            if py_file == file_path:
                continue

            try:
                content = py_file.read_text(encoding='utf-8')

                # Check for various import patterns
                patterns = [
                    rf'from\s+{re.escape(module_name)}\s+import',
                    rf'import\s+{re.escape(module_name)}(?:\s|$)'
                ]

                for pattern in patterns:
                    if re.search(pattern, content):
                        dependent_files.append(py_file)
                        break

            except Exception:
                continue

        return dependent_files

    def format_context_for_llm(self, context: FileContext) -> str:
        """Format context for LLM prompt.

        DOCGEN:LLM-FIRST
        Purpose: Format extracted context into LLM-friendly string representation
        Usage: context_str = extractor.format_context_for_llm(context)
        Context: Used to prepare context for LLM prompts
        Dependencies: FileContext dataclass
        Returns: Formatted string with all context information

        Creates structured representation with:
        - File header
        - Module documentation
        - Imports
        - Classes with methods
        - Functions with signatures
        - Related files

        Args:
            context: Extracted file context

        Returns:
            str: Formatted context for LLM
        """
        output = []

        output.append(f"# File: {context.file_path.name}")
        output.append("")

        if context.module_docstring:
            output.append("## Module Documentation")
            output.append(f'"""{context.module_docstring}"""')
            output.append("")

        if context.imports:
            output.append("## Imports")
            output.extend(context.imports)
            output.append("")

        if context.classes:
            output.append("## Classes")
            for cls in context.classes:
                output.append(f"class {cls['name']}:")
                if cls.get('docstring'):
                    output.append(f'    """{cls["docstring"]}"""')
                for method in cls['methods']:
                    output.append(f"    {method['signature']}")
                output.append("")

        if context.functions:
            output.append("## Functions")
            for func in context.functions:
                output.append(func['signature'])
                if func.get('docstring'):
                    output.append(f'    """{func["docstring"]}"""')
                output.append("")

        if context.related_files:
            output.append("## Related Files")
            for f in context.related_files:
                output.append(f"- {f.name}")
            output.append("")

        if context.dependents:
            output.append("## Dependent Files (Import This Module)")
            for f in context.dependents:
                output.append(f"- {f.name}")
            output.append("")

        return "\n".join(output)

    def _get_module_name(self, file_path: Path) -> str:
        """Convert file path to module name.

        DOCGEN:LLM-FIRST
        Purpose: Convert file path to Python module name for import matching
        Usage: module_name = extractor._get_module_name(Path("src/utils.py"))
        Context: Internal helper for reverse dependency search
        Dependencies: pathlib.Path
        Returns: Module name string or empty string if invalid

        Examples:
        - src/utils.py -> src.utils
        - src/core/config.py -> src.core.config

        Args:
            file_path: Path to Python file

        Returns:
            str: Module name or empty string if not in project
        """
        try:
            # Get relative path from project root
            rel_path = file_path.relative_to(self.project_root)

            # Remove .py extension and convert to module name
            parts = list(rel_path.parts[:-1]) + [rel_path.stem]
            module_name = '.'.join(parts)

            return module_name

        except ValueError:
            # File not in project root
            return ""

    def _get_function_signature(self, node: ast.FunctionDef) -> str:
        """Get function signature from AST node.

        DOCGEN:LLM-FIRST
        Purpose: Get function signature string from AST FunctionDef node
        Usage: signature = extractor._get_function_signature(ast_node)
        Context: Internal helper for extracting function signatures
        Dependencies: ast module
        Returns: Function signature string

        Extracts parameter names and return annotation.

        Args:
            node: AST FunctionDef node

        Returns:
            str: Function signature
        """
        # Build parameter list
        params = []

        # Regular args
        for arg in node.args.args:
            params.append(arg.arg)

        # *args
        if node.args.vararg:
            params.append(f"*{node.args.vararg.arg}")

        # **kwargs
        if node.args.kwarg:
            params.append(f"**{node.args.kwarg.arg}")

        # Build return annotation
        return_str = ""
        if node.returns:
            try:
                return_str = f" -> {ast.unparse(node.returns)}"
            except Exception:
                return_str = " -> ..."

        return f"def {node.name}({', '.join(params)}){return_str}"

    def _find_related_files(self, file_path: Path, tree: ast.AST) -> List[Path]:
        """Find files imported by this file.

        DOCGEN:LLM-FIRST
        Purpose: Find files imported by the target file
        Usage: related = extractor._find_related_files(file_path, ast_tree)
        Context: Internal helper for discovering forward dependencies
        Dependencies: ast, pathlib.Path
        Returns: List of Path objects for imported project files

        Resolves local imports to actual file paths.

        Args:
            file_path: Path to current file
            tree: Parsed AST tree

        Returns:
            List[Path]: Related project files
        """
        related = set()

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.module and node.level == 0:
                    # Absolute import
                    module_path = self._resolve_module_path(node.module)
                    if module_path and module_path.exists():
                        related.add(module_path)

        return list(related)

    def _resolve_module_path(self, module_name: str) -> Optional[Path]:
        """Resolve module name to file path.

        DOCGEN:LLM-FIRST
        Purpose: Resolve module name to actual file path
        Usage: path = extractor._resolve_module_path("src.utils")
        Context: Internal helper for converting module names to file paths
        Dependencies: pathlib.Path
        Returns: Path object or None if not found

        Examples:
        - src.utils -> src/utils.py
        - src.core.config -> src/core/config.py

        Args:
            module_name: Python module name

        Returns:
            Path: File path or None if not found
        """
        # Convert module name to path
        parts = module_name.split('.')
        file_path = self.project_root / '/'.join(parts)

        # Check if it's a file
        if file_path.with_suffix('.py').exists():
            return file_path.with_suffix('.py')

        # Check if it's a package
        if (file_path / '__init__.py').exists():
            return file_path / '__init__.py'

        return None

    def _empty_context(self, file_path: Path) -> FileContext:
        """Create empty context for unparseable files.

        DOCGEN:LLM-FIRST
        Purpose: Create empty context object when parsing fails
        Usage: context = extractor._empty_context(file_path)
        Context: Internal fallback for parse errors
        Dependencies: FileContext dataclass
        Returns: FileContext with empty fields

        Returns minimal context to prevent crashes.

        Args:
            file_path: Path to file

        Returns:
            FileContext: Empty context object
        """
        return FileContext(
            file_path=file_path,
            imports=[],
            classes=[],
            functions=[],
            module_docstring="",
            related_files=[],
            dependents=[]
        )
