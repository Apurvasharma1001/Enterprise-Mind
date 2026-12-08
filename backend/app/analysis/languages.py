"""Name the language of a file from its name, using the names GitHub gives languages (FR-14)."""

from pathlib import PurePosixPath

LANGUAGE_OF_FILE_NAME = {
    "Dockerfile": "Dockerfile",
    "Makefile": "Makefile",
    "CMakeLists.txt": "CMake",
    "Gemfile": "Ruby",
    "Rakefile": "Ruby",
    "Jenkinsfile": "Groovy",
}

LANGUAGE_OF_EXTENSION = {
    ".py": "Python",
    ".pyi": "Python",
    ".ipynb": "Jupyter Notebook",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".groovy": "Groovy",
    ".go": "Go",
    ".rs": "Rust",
    ".c": "C",
    ".h": "C",
    ".cc": "C++",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cs": "C#",
    ".swift": "Swift",
    ".rb": "Ruby",
    ".php": "PHP",
    ".r": "R",
    ".jl": "Julia",
    ".dart": "Dart",
    ".lua": "Lua",
    ".sh": "Shell",
    ".bash": "Shell",
    ".ps1": "PowerShell",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".md": "Markdown",
    ".rst": "reStructuredText",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".xml": "XML",
    ".dockerfile": "Dockerfile",
}


def detect_language(path: str) -> str | None:
    """Name the language of a file from its name or extension, or return None if unknown."""
    file_name = PurePosixPath(path).name
    if file_name in LANGUAGE_OF_FILE_NAME:
        return LANGUAGE_OF_FILE_NAME[file_name]
    # Variants such as Dockerfile.prod hold Docker instructions too.
    if file_name.startswith("Dockerfile."):
        return "Dockerfile"
    return LANGUAGE_OF_EXTENSION.get(PurePosixPath(file_name).suffix.lower())
