"""Search and recommendation sandbox package.

The public surface is app.searchsvc for ranking, app.http_service for
the HTTP front end, and app.cli for terminal use. Supporting modules
hold configuration, text normalization, indexing, persistence, and
reporting so each concern can be read and tested on its own.
"""

__all__ = ["searchsvc", "http_service", "cli"]
__version__ = "3.0.0"
