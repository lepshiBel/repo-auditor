"""Custom exception classes for the RepoAuditor application."""


class RepoAuditorError(Exception):
    """Base exception for all application-specific errors."""


class InvalidRepoPathError(RepoAuditorError):
    """Raised when the provided repository path does not exist or is not a directory."""


class EmptyRepoError(RepoAuditorError):
    """Raised when no scannable source files are found in the target directory."""


class ConfigFormatError(RepoAuditorError):
    """Raised when a custom ignore configuration file cannot be read or is invalid."""