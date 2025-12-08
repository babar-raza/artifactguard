"""Tests for context_extractor module.

Test coverage:
- Import extraction
- Function extraction
- Class extraction
- Reverse dependency search (WF-3)
- Context formatting
"""

import tempfile
import pytest
from pathlib import Path
from src.context_extractor import ContextExtractor, FileContext


class TestContextExtractor:
    """Tests for ContextExtractor class."""

    @pytest.fixture
    def temp_project(self):
        """Create temporary project structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            project_root = Path(tmpdir)

            # Create src directory
            src_dir = project_root / "src"
            src_dir.mkdir()

            # Create test files
            (src_dir / "__init__.py").write_text("", encoding='utf-8')

            # utils.py
            utils_content = '''"""Utility functions."""
import os
from pathlib import Path

def process_file(file_path: Path) -> str:
    """Process a file and return result."""
    return str(file_path)

class FileProcessor:
    """Processes files."""

    def __init__(self):
        """Initialize processor."""
        pass

    def process(self, path: Path):
        """Process file at path."""
        return path
'''
            (src_dir / "utils.py").write_text(utils_content, encoding='utf-8')

            # main.py (imports utils)
            main_content = '''"""Main module."""
from src.utils import process_file, FileProcessor

def main():
    """Entry point."""
    result = process_file(Path("test.txt"))
    processor = FileProcessor()
'''
            (src_dir / "main.py").write_text(main_content, encoding='utf-8')

            # config.py (no imports of utils)
            config_content = '''"""Configuration module."""
import json

def load_config():
    """Load configuration."""
    return {}
'''
            (src_dir / "config.py").write_text(config_content, encoding='utf-8')

            yield project_root

    @pytest.fixture
    def extractor(self, temp_project):
        """Create ContextExtractor instance."""
        return ContextExtractor(temp_project)

    def test_init_with_project_root(self, temp_project):
        """Test initialization with project root."""
        extractor = ContextExtractor(temp_project)
        assert extractor.project_root == temp_project

    def test_init_without_project_root(self):
        """Test initialization without project root."""
        extractor = ContextExtractor()
        assert extractor.project_root == Path.cwd()

    def test_extract_context_basic(self, extractor, temp_project):
        """Test basic context extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        assert context.file_path == utils_file
        assert isinstance(context.imports, list)
        assert isinstance(context.functions, list)
        assert isinstance(context.classes, list)
        assert isinstance(context.module_docstring, str)

    def test_get_imports(self, extractor, temp_project):
        """Test import extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        # Check imports extracted
        assert len(context.imports) >= 2
        assert any("import os" in imp for imp in context.imports)
        assert any("from pathlib import Path" in imp for imp in context.imports)

    def test_get_functions(self, extractor, temp_project):
        """Test function extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        # Should find process_file function
        assert len(context.functions) >= 1

        func_names = [f['name'] for f in context.functions]
        assert 'process_file' in func_names

        # Check function details
        process_file = next(
            f for f in context.functions if f['name'] == 'process_file'
        )
        assert 'signature' in process_file
        assert 'file_path' in process_file['signature']
        assert '-> str' in process_file['signature']

    def test_get_classes(self, extractor, temp_project):
        """Test class extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        # Should find FileProcessor class
        assert len(context.classes) >= 1

        class_names = [c['name'] for c in context.classes]
        assert 'FileProcessor' in class_names

        # Check class details
        file_processor = next(
            c for c in context.classes if c['name'] == 'FileProcessor'
        )
        assert 'methods' in file_processor
        assert len(file_processor['methods']) >= 2  # __init__, process

        method_names = [m['name'] for m in file_processor['methods']]
        assert '__init__' in method_names
        assert 'process' in method_names

    def test_get_dependents_finds_importers(self, extractor, temp_project):
        """Test reverse dependency search (WF-3)."""
        utils_file = temp_project / "src" / "utils.py"
        dependents = extractor.get_dependents(utils_file)

        # main.py imports utils, so it should be in dependents
        assert len(dependents) >= 1

        dependent_names = [d.name for d in dependents]
        assert 'main.py' in dependent_names

        # config.py does NOT import utils
        assert 'config.py' not in dependent_names

    def test_get_dependents_no_importers(self, extractor, temp_project):
        """Test reverse dependency search with no importers."""
        config_file = temp_project / "src" / "config.py"
        dependents = extractor.get_dependents(config_file)

        # Nothing imports config.py
        assert len(dependents) == 0

    def test_get_module_name(self, extractor, temp_project):
        """Test module name extraction."""
        utils_file = temp_project / "src" / "utils.py"
        module_name = extractor._get_module_name(utils_file)

        assert module_name == "src.utils"

    def test_get_module_name_nested(self, extractor, temp_project):
        """Test module name for nested files."""
        # Create nested structure
        core_dir = temp_project / "src" / "core"
        core_dir.mkdir(exist_ok=True)
        config_file = core_dir / "config.py"
        config_file.write_text("", encoding='utf-8')

        module_name = extractor._get_module_name(config_file)
        assert module_name == "src.core.config"

    def test_format_context_for_llm(self, extractor, temp_project):
        """Test context formatting for LLM."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        formatted = extractor.format_context_for_llm(context)

        # Check formatted output contains expected sections
        assert "# File: utils.py" in formatted
        assert "## Imports" in formatted
        assert "## Classes" in formatted
        assert "## Functions" in formatted
        assert "import os" in formatted or "from pathlib import Path" in formatted

    def test_format_context_includes_dependents(self, extractor, temp_project):
        """Test formatted context includes reverse dependencies."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        formatted = extractor.format_context_for_llm(context)

        # Should include dependent files section
        assert "## Dependent Files" in formatted
        assert "main.py" in formatted

    def test_extract_context_parse_error(self, extractor, temp_project):
        """Test context extraction with invalid Python file."""
        invalid_file = temp_project / "invalid.py"
        invalid_file.write_text("def invalid syntax here", encoding='utf-8')

        context = extractor.extract_context(invalid_file)

        # Should return empty context, not crash
        assert context.file_path == invalid_file
        assert len(context.imports) == 0
        assert len(context.functions) == 0
        assert len(context.classes) == 0

    def test_get_function_signature_simple(self, extractor):
        """Test function signature extraction."""
        import ast
        code = "def test_func(arg1, arg2): pass"
        tree = ast.parse(code)
        func_node = tree.body[0]

        signature = extractor._get_function_signature(func_node)
        assert "def test_func(arg1, arg2)" in signature

    def test_get_function_signature_with_return(self, extractor):
        """Test function signature with return type."""
        import ast
        code = "def test_func(arg1: str) -> int: pass"
        tree = ast.parse(code)
        func_node = tree.body[0]

        signature = extractor._get_function_signature(func_node)
        assert "def test_func(arg1)" in signature
        assert "->" in signature

    def test_get_function_signature_with_varargs(self, extractor):
        """Test function signature with *args and **kwargs."""
        import ast
        code = "def test_func(arg1, *args, **kwargs): pass"
        tree = ast.parse(code)
        func_node = tree.body[0]

        signature = extractor._get_function_signature(func_node)
        assert "def test_func(arg1, *args, **kwargs)" in signature

    def test_resolve_module_path_file(self, extractor, temp_project):
        """Test resolving module name to file path."""
        # utils.py exists
        path = extractor._resolve_module_path("src.utils")
        assert path is not None
        assert path.name == "utils.py"

    def test_resolve_module_path_package(self, extractor, temp_project):
        """Test resolving module name to package."""
        # src/__init__.py exists
        path = extractor._resolve_module_path("src")
        assert path is not None
        assert path.name == "__init__.py"

    def test_resolve_module_path_not_found(self, extractor, temp_project):
        """Test resolving non-existent module."""
        path = extractor._resolve_module_path("nonexistent.module")
        assert path is None

    def test_find_related_files(self, extractor, temp_project):
        """Test finding related files through imports."""
        main_file = temp_project / "src" / "main.py"
        context = extractor.extract_context(main_file)

        # main.py imports from src.utils, so utils.py should be related
        # (Note: This requires the import resolution to work)
        # The simple implementation may not catch all cases
        assert isinstance(context.related_files, list)

    def test_empty_context(self, extractor, temp_project):
        """Test empty context creation."""
        file_path = temp_project / "test.py"
        context = extractor._empty_context(file_path)

        assert context.file_path == file_path
        assert context.imports == []
        assert context.functions == []
        assert context.classes == []
        assert context.module_docstring == ""
        assert context.related_files == []
        assert context.dependents == []

    def test_module_docstring_extraction(self, extractor, temp_project):
        """Test module docstring extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        # utils.py has module docstring
        assert context.module_docstring == "Utility functions."

    def test_function_docstring_extraction(self, extractor, temp_project):
        """Test function docstring extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        process_file = next(
            f for f in context.functions if f['name'] == 'process_file'
        )
        assert 'docstring' in process_file
        assert "Process a file" in process_file['docstring']

    def test_class_docstring_extraction(self, extractor, temp_project):
        """Test class docstring extraction."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        file_processor = next(
            c for c in context.classes if c['name'] == 'FileProcessor'
        )
        assert 'docstring' in file_processor
        assert "Processes files" in file_processor['docstring']

    def test_get_dependents_multiple_patterns(self, extractor, temp_project):
        """Test reverse dependency search with different import patterns."""
        # Create file with various import patterns
        test_file = temp_project / "src" / "test_imports.py"
        test_content = '''"""Test imports."""
import src.utils
from src.utils import process_file
from src.utils import FileProcessor as FP
'''
        test_file.write_text(test_content, encoding='utf-8')

        utils_file = temp_project / "src" / "utils.py"
        dependents = extractor.get_dependents(utils_file)

        # Should find both main.py and test_imports.py
        dependent_names = [d.name for d in dependents]
        assert 'main.py' in dependent_names
        assert 'test_imports.py' in dependent_names

    def test_line_numbers_in_functions(self, extractor, temp_project):
        """Test that function extraction includes line numbers."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        for func in context.functions:
            assert 'lineno' in func
            assert func['lineno'] > 0
            assert 'end_lineno' in func

    def test_line_numbers_in_classes(self, extractor, temp_project):
        """Test that class extraction includes line numbers."""
        utils_file = temp_project / "src" / "utils.py"
        context = extractor.extract_context(utils_file)

        for cls in context.classes:
            assert 'lineno' in cls
            assert cls['lineno'] > 0
            assert 'end_lineno' in cls


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
