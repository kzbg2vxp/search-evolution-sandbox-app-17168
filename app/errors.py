"""Typed errors and small validation helpers for the search service.

The service boundary converts malformed caller input into these errors so
the HTTP layer can answer with a stable status code and the library layer
can raise something more specific than a bare ValueError. Keeping the
hierarchy in one place also gives operators a single vocabulary for log
lines and health reports.
"""


class SearchServiceError(Exception):
    """Base class for every error raised by the service layer."""

    status_code = 500
    code = "search_service_error"

    def payload(self):
        return {"error": self.code, "message": str(self)}


class ValidationError(SearchServiceError):
    """Caller supplied a document, query, or option that is not usable."""

    status_code = 400
    code = "validation_error"


class DocumentNotFoundError(SearchServiceError):
    """A document id was referenced that the catalog does not hold."""

    status_code = 404
    code = "document_not_found"


class StorageError(SearchServiceError):
    """The document store could not complete a read or a write."""

    status_code = 503
    code = "storage_error"


class CacheError(SearchServiceError):
    """The result cache could not complete an operation."""

    status_code = 503
    code = "cache_error"


class ConfigurationError(SearchServiceError):
    """Environment configuration is present but internally inconsistent."""

    status_code = 500
    code = "configuration_error"


def require_mapping(value, label):
    if not isinstance(value, dict):
        raise ValidationError("%s must be an object" % label)
    return value


def require_text(value, label, allow_empty=False):
    if not isinstance(value, str):
        raise ValidationError("%s must be text" % label)
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise ValidationError("%s must not be empty" % label)
    return cleaned


def require_int(value, label, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError("%s must be an integer" % label)
    if minimum is not None and value < minimum:
        raise ValidationError("%s must be at least %d" % (label, minimum))
    if maximum is not None and value > maximum:
        raise ValidationError("%s must be at most %d" % (label, maximum))
    return value


def require_number(value, label, minimum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("%s must be a number" % label)
    number = float(value)
    if minimum is not None and number < minimum:
        raise ValidationError("%s must be at least %s" % (label, minimum))
    return number


def require_list(value, label):
    if not isinstance(value, (list, tuple)):
        raise ValidationError("%s must be a list" % label)
    return list(value)


def error_payload(exc):
    """Render any exception as the JSON shape the HTTP layer returns."""
    if isinstance(exc, SearchServiceError):
        return exc.status_code, exc.payload()
    return 500, {"error": "internal_error", "message": str(exc)}
