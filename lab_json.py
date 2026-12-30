"""Read settings and grading fixtures without silently resolving ambiguous JSON."""

import json
import math
from pathlib import Path


def canonical(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    except RecursionError as exc:
        raise ValueError("The JSON value is nested too deeply to record or compare.") from exc


def unique_keys(pairs: list) -> dict:
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError(f"Duplicate JSON key: {key}")
        values[key] = value
    return values


def reject_constant(token: str):
    raise ValueError(f"{token} is not a JSON number.")


def finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError(f"{token} is outside the supported numeric range.")
    return value


def decode_json(data, name):
    if isinstance(data, str):
        data = data.removeprefix("\ufeff")
    try:
        return json.loads(data, object_pairs_hook=unique_keys, parse_constant=reject_constant, parse_float=finite_float)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in {name} at line {exc.lineno}, column {exc.colno}. "
            "Check for missing double quotes, commas, or closing brackets, then try again."
        ) from exc
    except UnicodeDecodeError as exc:
        raise ValueError(f"Save {name} as UTF-8 or UTF-16 text and try again.") from exc
    except RecursionError as exc:
        raise ValueError(f"The JSON in {name} is nested too deeply. Check the file structure.") from exc
    except ValueError as exc:
        raise ValueError(f"Invalid JSON in {name}: {exc}") from exc


def read_json(path: Path):
    # Bytes let the decoder detect UTF-8, UTF-16 and UTF-32 BOMs.
    return decode_json(path.read_bytes(), path.name)
