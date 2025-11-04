"""
OpenAlex API search tools implementation.
Implements all MCP tools for academic research using OpenAlex.
"""

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from config import settings
from .utils import format_work, format_author, format_concept, format_institution
from .filters import build_filter_string, validate_openalex_id

logger = logging.getLogger(__name__)

# Rate limiter for polite pool (10 requests/second max)
class RateLimiter:
    def __init__(self, max_requests: int = 10, time_window: float = 1.0):
        self.max_requests = max_requests
        self.time_window = time_window
        self.requests = []
        self._lock = asyncio.Lock()

    async def acquire(self):
        """Acquire permission to make a request."""
        async with self._lock:
            now = asyncio.get_event_loop().time()
            # Remove old requests outside the time window
            self.requests = [req_time for req_time in self.requests if now - req_time < self.time_window]

            if len(self.requests) >= self.max_requests:
                # Wait until the oldest request expires
                sleep_time = self.time_window - (now - self.requests[0]) + 0.01
                await asyncio.sleep(sleep_time)
                return await self.acquire()

            self.requests.append(now)

rate_limiter = RateLimiter(max_requests=10, time_window=1.0)


async def make_openalex_request(
    endpoint: str,
    params: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Make a rate-limited request to OpenAlex API.

    Args:
        endpoint: API endpoint (e.g., 'works', 'authors')
        params: Query parameters

    Returns:
        JSON response from OpenAlex
    """
    await rate_limiter.acquire()

    # Add polite pool parameters
    if params is None:
        params = {}

    params['mailto'] = settings.MAILTO_EMAIL

    url = f"{settings.OPENALEX_BASE_URL}/{endpoint}"

    headers = {
        'User-Agent': f'OpenAlexMCPServer/1.0 (mailto:{settings.MAILTO_EMAIL})'
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
            return response.json()

    except httpx.HTTPError as e:
        logger.error(f"HTTP error calling OpenAlex: {e}")
        raise Exception(f"OpenAlex API error: {str(e)}")
    except Exception as e:
        logger.error(f"Error calling OpenAlex: {e}")
        raise


async def search_works(
    query: str,
    publication_year: Optional[str] = None,
    open_access: Optional[bool] = None,
    language: Optional[str] = None,
    limit: int = 25,
    page: int = 1
) -> str:
    """
    Search for academic papers and articles.

    Args:
        query: Search query string
        publication_year: Filter by year (e.g., '2023' or '2020-2023')
        open_access: Filter for open access papers only
        language: Language code (e.g., 'en')
        limit: Maximum number of results (max 200)
        page: Page number for pagination

    Returns:
        Formatted JSON string with search results
    """
    params = {
        'search': query,
        'per-page': min(limit, 200),
        'page': page
    }

    # Build filter string
    filters = []
    if publication_year:
        if '-' in publication_year:
            start, end = publication_year.split('-')
            filters.append(f"publication_year:{start}-{end}")
        else:
            filters.append(f"publication_year:{publication_year}")

    if open_access:
        filters.append("is_oa:true")

    if language:
        filters.append(f"language:{language}")

    if filters:
        params['filter'] = ','.join(filters)

    # Sort by relevance (default) or citation count
    params['sort'] = 'relevance_score:desc'

    data = await make_openalex_request('works', params)

    results = {
        'total_results': data.get('meta', {}).get('count', 0),
        'page': page,
        'per_page': limit,
        'results': [format_work(work) for work in data.get('results', [])]
    }

    return json.dumps(results, indent=2)


async def search_authors(
    name: str,
    institution: Optional[str] = None,
    topic: Optional[str] = None,
    limit: int = 25
) -> str:
    """
    Find researchers and their academic profiles.

    Args:
        name: Author name to search for
        institution: Filter by institution name
        topic: Filter by research topic
        limit: Maximum number of results

    Returns:
        Formatted JSON string with author profiles
    """
    params = {
        'search': name,
        'per-page': min(limit, 200)
    }

    filters = []
    if institution:
        # Search for institution first to get ID
        inst_params = {'search': institution, 'per-page': 1}
        inst_data = await make_openalex_request('institutions', inst_params)
        if inst_data.get('results'):
            inst_id = inst_data['results'][0]['id']
            filters.append(f"last_known_institution.id:{inst_id}")

    if topic:
        # Search for concept/topic
        concept_params = {'search': topic, 'per-page': 1}
        concept_data = await make_openalex_request('concepts', concept_params)
        if concept_data.get('results'):
            concept_id = concept_data['results'][0]['id']
            filters.append(f"x_concepts.id:{concept_id}")

    if filters:
        params['filter'] = ','.join(filters)

    data = await make_openalex_request('authors', params)

    results = {
        'total_results': data.get('meta', {}).get('count', 0),
        'results': [format_author(author) for author in data.get('results', [])]
    }

    return json.dumps(results, indent=2)


async def get_work_details(work_id: str) -> str:
    """
    Get detailed information about a specific work.

    Args:
        work_id: OpenAlex ID (e.g., 'W2741809807') or DOI

    Returns:
        Formatted JSON string with work details
    """
    # Handle DOI
    if work_id.startswith('10.'):
        work_id = f"https://doi.org/{work_id}"

    # Validate and normalize ID
    work_id = validate_openalex_id(work_id, 'works')

    # Get work details
    data = await make_openalex_request(f'works/{work_id}', {})

    result = format_work(data, include_full_abstract=True, include_references=True)

    return json.dumps(result, indent=2)


async def search_concepts(
    query: str,
    level: Optional[int] = None,
    limit: int = 25
) -> str:
    """
    Explore research topics and academic concepts.

    Args:
        query: Concept or topic to search for
        level: Hierarchy level (0-5, where 0 is most general)
        limit: Maximum number of results

    Returns:
        Formatted JSON string with concepts
    """
    params = {
        'search': query,
        'per-page': min(limit, 200)
    }

    if level is not None:
        params['filter'] = f'level:{level}'

    data = await make_openalex_request('concepts', params)

    results = {
        'total_results': data.get('meta', {}).get('count', 0),
        'results': [format_concept(concept) for concept in data.get('results', [])]
    }

    return json.dumps(results, indent=2)


async def search_institutions(
    name: str,
    country: Optional[str] = None,
    type: Optional[str] = None,
    limit: int = 25
) -> str:
    """
    Find academic institutions and their research output.

    Args:
        name: Institution name to search for
        country: Country code (e.g., 'US', 'GB')
        type: Institution type (e.g., 'education', 'healthcare')
        limit: Maximum number of results

    Returns:
        Formatted JSON string with institution details
    """
    params = {
        'search': name,
        'per-page': min(limit, 200)
    }

    filters = []
    if country:
        filters.append(f'country_code:{country.upper()}')

    if type:
        filters.append(f'type:{type}')

    if filters:
        params['filter'] = ','.join(filters)

    data = await make_openalex_request('institutions', params)

    results = {
        'total_results': data.get('meta', {}).get('count', 0),
        'results': [format_institution(inst) for inst in data.get('results', [])]
    }

    return json.dumps(results, indent=2)


async def get_citations(
    work_id: str,
    direction: str = 'citing',
    limit: int = 50
) -> str:
    """
    Get citation network for a work.

    Args:
        work_id: OpenAlex ID of the work
        direction: 'citing' for papers that cite this work, 'cited' for references
        limit: Maximum number of results

    Returns:
        Formatted JSON string with citation network
    """
    # Validate ID
    work_id = validate_openalex_id(work_id, 'works')

    if direction == 'citing':
        # Get papers that cite this work
        params = {
            'filter': f'cites:{work_id}',
            'per-page': min(limit, 200),
            'sort': 'cited_by_count:desc'
        }
    else:
        # Get papers cited by this work (references)
        params = {
            'filter': f'cited_by:{work_id}',
            'per-page': min(limit, 200),
            'sort': 'cited_by_count:desc'
        }

    data = await make_openalex_request('works', params)

    results = {
        'work_id': work_id,
        'direction': direction,
        'total_results': data.get('meta', {}).get('count', 0),
        'results': [format_work(work) for work in data.get('results', [])]
    }

    return json.dumps(results, indent=2)


async def advanced_filter(
    entity_type: str,
    filters: Optional[Dict[str, Any]] = None,
    search: Optional[str] = None,
    sort: Optional[str] = None,
    limit: int = 25
) -> str:
    """
    Perform complex multi-criteria search across OpenAlex entities.

    Args:
        entity_type: Type of entity ('works', 'authors', 'institutions', 'concepts')
        filters: Dictionary of filter criteria (e.g., {'publication_year': '>2020'})
        search: Optional search query
        sort: Sort field (e.g., 'cited_by_count:desc')
        limit: Maximum number of results

    Returns:
        Formatted JSON string with filtered results
    """
    if entity_type not in ['works', 'authors', 'institutions', 'concepts']:
        raise ValueError(f"Invalid entity_type: {entity_type}")

    params = {
        'per-page': min(limit, 200)
    }

    if search:
        params['search'] = search

    if filters:
        filter_string = build_filter_string(filters)
        if filter_string:
            params['filter'] = filter_string

    if sort:
        params['sort'] = sort

    data = await make_openalex_request(entity_type, params)

    # Format results based on entity type
    formatters = {
        'works': format_work,
        'authors': format_author,
        'institutions': format_institution,
        'concepts': format_concept
    }

    formatter = formatters[entity_type]

    results = {
        'entity_type': entity_type,
        'total_results': data.get('meta', {}).get('count', 0),
        'filters_applied': filters or {},
        'results': [formatter(item) for item in data.get('results', [])]
    }

    return json.dumps(results, indent=2)
