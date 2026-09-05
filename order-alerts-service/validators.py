import datetime

class ValidationError(Exception):
    """Custom exception raised when payload validation fails."""
    def __init__(self, message: str, field: str = None):
        super().__init__(message)
        self.message = message
        self.field = field

def validate_positive_int(value, field_name: str, required: bool = True, allow_zero: bool = False) -> int:
    """Validate that a value is a positive integer (or optionally zero)."""
    if value is None:
        if required:
            raise ValidationError(f"'{field_name}' is required.", field=field_name)
        return None

    try:
        val = int(value)
    except (ValueError, TypeError):
        raise ValidationError(f"'{field_name}' must be an integer.", field=field_name)

    if allow_zero:
        if val < 0:
            raise ValidationError(f"'{field_name}' must be greater than or equal to 0.", field=field_name)
    else:
        if val <= 0:
            raise ValidationError(f"'{field_name}' must be a positive integer greater than 0.", field=field_name)

    return val

def validate_string(value, field_name: str, min_len: int = 1, max_len: int = 2000, required: bool = True) -> str:
    """Validate that a value is a non-empty string within length bounds."""
    if value is None:
        if required:
            raise ValidationError(f"'{field_name}' is required.", field=field_name)
        return None

    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be a string.", field=field_name)

    stripped = value.strip()
    if required and len(stripped) < min_len:
        raise ValidationError(f"'{field_name}' must contain at least {min_len} character(s).", field=field_name)

    if len(stripped) > max_len:
        raise ValidationError(f"'{field_name}' cannot exceed {max_len} characters (received {len(stripped)}).", field=field_name)

    return stripped

def validate_iso_date(value, field_name: str, required: bool = False) -> str:
    """Validate that a value is an ISO formatted date string (YYYY-MM-DD)."""
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValidationError(f"'{field_name}' is required.", field=field_name)
        return None

    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be a string date formatted as YYYY-MM-DD.", field=field_name)

    date_str = value.strip()
    try:
        datetime.date.fromisoformat(date_str)
        return date_str
    except ValueError:
        raise ValidationError(f"'{field_name}' must be a valid date in YYYY-MM-DD format (received '{value}').", field=field_name)

def validate_iso_datetime(value, field_name: str, required: bool = False) -> str:
    """Validate that a value is an ISO formatted date or timestamp string."""
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValidationError(f"'{field_name}' is required.", field=field_name)
        return None

    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be a string timestamp.", field=field_name)

    time_str = value.strip()
    # Try standard formats
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            datetime.datetime.strptime(time_str, fmt)
            return time_str
        except ValueError:
            pass

    raise ValidationError(f"'{field_name}' must be a valid timestamp in 'YYYY-MM-DD HH:MM:SS' format.", field=field_name)

def validate_status(value, field_name: str, allowed_statuses: tuple, required: bool = True) -> str:
    """Validate that a status matches one of the allowed enumerated values."""
    if value is None:
        if required:
            raise ValidationError(f"'{field_name}' is required.", field=field_name)
        return None

    if not isinstance(value, str):
        raise ValidationError(f"'{field_name}' must be a string.", field=field_name)

    normalized = value.strip().lower()
    allowed_normalized = tuple(s.lower() for s in allowed_statuses)

    if normalized not in allowed_normalized:
        raise ValidationError(
            f"Invalid {field_name} '{value}'. Must be one of: {', '.join(allowed_statuses)}",
            field=field_name
        )

    return normalized
