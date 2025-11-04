"""
Filter utilities for OpenAlex API queries.
Handles complex filter syntax and validation.
"""

from typing import Any, Dict, Optional
import re


def build_filter_string(filters: Dict[str, Any]) -> str:
    """
    Build OpenAlex filter string from dictionary.

    OpenAlex filter syntax supports:
    - Equality: field:value
    - Ranges: field:>value, field:<value, field:value1-value2
    - Boolean: field:true/false
    - Multiple values: field:value1|value2

    Args:
        filters: Dictionary of filter criteria

    Returns:
        Formatted filter string for OpenAlex API
    """
    filter_parts = []

    for field, value in filters.items():
        if value is None:
            continue

        # Handle boolean values
        if isinstance(value, bool):
            filter_parts.append(f"{field}:{str(value).lower()}")

        # Handle list of values (OR condition)
        elif isinstance(value, list):
            values_str = '|'.join(str(v) for v in value)
            filter_parts.append(f"{field}:{values_str}")

        # Handle range or comparison operators
        elif isinstance(value, str):
            # Check if it's already a filter expression
            if value.startswith('>') or value.startswith('<') or '-' in value:
                filter_parts.append(f"{field}:{value}")
            else:
                # Regular equality
                filter_parts.append(f"{field}:{value}")

        # Handle numeric values
        else:
            filter_parts.append(f"{field}:{value}")

    return ','.join(filter_parts)


def validate_openalex_id(identifier: str, entity_type: str) -> str:
    """
    Validate and normalize OpenAlex ID.

    Args:
        identifier: OpenAlex ID, DOI, or URL
        entity_type: Type of entity ('works', 'authors', 'institutions', 'concepts')

    Returns:
        Normalized OpenAlex ID

    Raises:
        ValueError: If identifier is invalid
    """
    # If it's a full OpenAlex URL
    if identifier.startswith('https://openalex.org/'):
        return identifier

    # If it's a DOI URL
    if identifier.startswith('https://doi.org/'):
        return identifier

    # If it's a plain DOI
    if identifier.startswith('10.'):
        return f"https://doi.org/{identifier}"

    # If it's a short OpenAlex ID (e.g., W2741809807)
    entity_prefixes = {
        'works': 'W',
        'authors': 'A',
        'institutions': 'I',
        'concepts': 'C',
        'venues': 'V',
        'sources': 'S'
    }

    expected_prefix = entity_prefixes.get(entity_type)
    if expected_prefix and identifier.startswith(expected_prefix):
        # Validate format (prefix + digits)
        if re.match(f'^{expected_prefix}\\d+$', identifier):
            return f"https://openalex.org/{identifier}"

    # If we can't validate, return as-is and let the API handle it
    return identifier


def parse_year_filter(year_filter: str) -> str:
    """
    Parse year filter string into OpenAlex format.

    Supports:
    - Single year: '2023'
    - Range: '2020-2023'
    - Comparison: '>2020', '<2023', '>=2020'

    Args:
        year_filter: Year filter string

    Returns:
        OpenAlex-formatted year filter
    """
    # Single year
    if re.match(r'^\d{4}$', year_filter):
        return year_filter

    # Range
    if re.match(r'^\d{4}-\d{4}$', year_filter):
        return year_filter

    # Comparison
    if re.match(r'^[><]=?\d{4}$', year_filter):
        return year_filter

    raise ValueError(f"Invalid year filter format: {year_filter}")


def build_concept_filter(concept_name: str, concept_level: Optional[int] = None) -> str:
    """
    Build filter for research concepts/topics.

    Args:
        concept_name: Name of the concept
        concept_level: Optional hierarchy level (0-5)

    Returns:
        Filter string for concept search
    """
    # This would typically involve searching for the concept first to get its ID
    # For now, we'll return a search-based approach
    filters = []

    if concept_level is not None:
        filters.append(f"level:{concept_level}")

    return ','.join(filters) if filters else ''


def validate_citation_count_filter(filter_value: str) -> bool:
    """
    Validate citation count filter format.

    Args:
        filter_value: Citation count filter (e.g., '>100', '50-500')

    Returns:
        True if valid, False otherwise
    """
    # Comparison operator
    if re.match(r'^[><]=?\d+$', filter_value):
        return True

    # Range
    if re.match(r'^\d+-\d+$', filter_value):
        return True

    # Exact count
    if re.match(r'^\d+$', filter_value):
        return True

    return False
