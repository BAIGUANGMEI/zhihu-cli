"""Custom exceptions for zhihu-cli."""


class LoginError(Exception):
    """Authentication failure."""


class DataFetchError(Exception):
    """Failed to fetch data from Zhihu."""


class ReadOnlyError(Exception):
    """Blocked a remote write/mutation while in read-only mode."""
