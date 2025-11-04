"""
Utility functions for formatting OpenAlex API responses.
"""

from typing import Any, Dict, List, Optional


def format_work(
    work: Dict[str, Any],
    include_full_abstract: bool = False,
    include_references: bool = False
) -> Dict[str, Any]:
    """
    Format a work (paper/article) from OpenAlex API.

    Args:
        work: Raw work data from OpenAlex
        include_full_abstract: Include full abstract (for detailed views)
        include_references: Include referenced works

    Returns:
        Formatted work dictionary
    """
    # Extract basic information
    result = {
        'id': work.get('id', ''),
        'doi': work.get('doi', ''),
        'title': work.get('title', 'No title'),
        'publication_year': work.get('publication_year'),
        'publication_date': work.get('publication_date'),
        'type': work.get('type', 'unknown'),
        'cited_by_count': work.get('cited_by_count', 0),
        'is_retracted': work.get('is_retracted', False),
        'is_paratext': work.get('is_paratext', False)
    }

    # Authors
    authorships = work.get('authorships') or []
    result['authors'] = []
    for authorship in authorships[:10]:  # Limit to first 10 authors
        author = authorship.get('author') or {}
        institutions = [inst.get('display_name', '') for inst in (authorship.get('institutions') or [])]
        result['authors'].append({
            'name': author.get('display_name', 'Unknown'),
            'id': author.get('id', ''),
            'institutions': institutions
        })

    if len(authorships) > 10:
        result['authors'].append({'name': f'... and {len(authorships) - 10} more authors'})

    # Abstract
    abstract_inverted_index = work.get('abstract_inverted_index')
    if abstract_inverted_index and include_full_abstract:
        # Reconstruct abstract from inverted index
        abstract = reconstruct_abstract(abstract_inverted_index)
        result['abstract'] = abstract
    elif abstract_inverted_index:
        result['abstract'] = 'Available (use get_work_details for full text)'
    else:
        result['abstract'] = None

    # Open access
    open_access = work.get('open_access') or {}
    result['open_access'] = {
        'is_oa': open_access.get('is_oa', False),
        'oa_status': open_access.get('oa_status', 'closed'),
        'oa_url': open_access.get('oa_url')
    }

    # Venue (journal, conference, etc.)
    primary_location = work.get('primary_location') or {}
    if primary_location:
        source = primary_location.get('source') or {}
        result['venue'] = {
            'name': source.get('display_name', 'Unknown'),
            'type': source.get('type'),
            'issn': source.get('issn_l')
        }

    # Concepts (topics)
    concepts = work.get('concepts') or []
    result['concepts'] = [
        {
            'name': concept.get('display_name'),
            'level': concept.get('level'),
            'score': round(concept.get('score', 0), 3)
        }
        for concept in concepts[:5]  # Top 5 concepts
    ]

    # References (if requested)
    if include_references:
        referenced_works = work.get('referenced_works') or []
        result['referenced_works_count'] = len(referenced_works)
        result['referenced_works'] = referenced_works[:20]  # First 20 references

    # Related works
    related_works = work.get('related_works') or []
    if related_works:
        result['related_works'] = related_works[:5]  # First 5 related works

    # URLs
    result['openalex_url'] = work.get('id', '')
    result['pdf_url'] = (work.get('primary_location') or {}).get('pdf_url')

    return result


def format_author(author: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format an author from OpenAlex API.

    Args:
        author: Raw author data from OpenAlex

    Returns:
        Formatted author dictionary
    """
    result = {
        'id': author.get('id', ''),
        'name': author.get('display_name', 'Unknown'),
        'orcid': author.get('orcid'),
        'works_count': author.get('works_count', 0),
        'cited_by_count': author.get('cited_by_count', 0),
        'h_index': author.get('summary_stats', {}).get('h_index', 0),
        'i10_index': author.get('summary_stats', {}).get('i10_index', 0)
    }

    # Last known institution
    last_known_institution = author.get('last_known_institution')
    if last_known_institution:
        result['institution'] = {
            'name': last_known_institution.get('display_name', 'Unknown'),
            'id': last_known_institution.get('id', ''),
            'country': last_known_institution.get('country_code', '')
        }

    # Research topics
    x_concepts = author.get('x_concepts') or []
    result['research_topics'] = [
        {
            'name': concept.get('display_name'),
            'level': concept.get('level'),
            'score': round(concept.get('score', 0), 3)
        }
        for concept in x_concepts[:5]
    ]

    # Recent works
    # Note: This would require a separate API call; we'll just note the count
    result['recent_works_info'] = f"Use search_works with author filter to see recent publications"

    return result


def format_concept(concept: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format a concept from OpenAlex API.

    Args:
        concept: Raw concept data from OpenAlex

    Returns:
        Formatted concept dictionary
    """
    result = {
        'id': concept.get('id', ''),
        'name': concept.get('display_name', 'Unknown'),
        'description': concept.get('description', ''),
        'level': concept.get('level', 0),
        'works_count': concept.get('works_count', 0),
        'cited_by_count': concept.get('cited_by_count', 0),
        'wikidata_url': concept.get('wikidata'),
        'wikipedia_url': concept.get('wikipedia')
    }

    # Ancestor concepts (broader topics)
    ancestors = concept.get('ancestors') or []
    result['broader_concepts'] = [
        {
            'name': anc.get('display_name'),
            'level': anc.get('level'),
            'id': anc.get('id')
        }
        for anc in ancestors[:5]
    ]

    # Related concepts
    related_concepts = concept.get('related_concepts') or []
    result['related_concepts'] = [
        {
            'name': rel.get('display_name'),
            'level': rel.get('level'),
            'score': round(rel.get('score', 0), 3)
        }
        for rel in related_concepts[:5]
    ]

    # Counts by year (recent trends)
    counts_by_year = concept.get('counts_by_year') or []
    if counts_by_year:
        result['recent_activity'] = [
            {
                'year': entry.get('year'),
                'works_count': entry.get('works_count')
            }
            for entry in counts_by_year[:5]
        ]

    return result


def format_institution(institution: Dict[str, Any]) -> Dict[str, Any]:
    """
    Format an institution from OpenAlex API.

    Args:
        institution: Raw institution data from OpenAlex

    Returns:
        Formatted institution dictionary
    """
    result = {
        'id': institution.get('id', ''),
        'name': institution.get('display_name', 'Unknown'),
        'ror': institution.get('ror'),
        'country': institution.get('country_code', ''),
        'type': institution.get('type', 'unknown'),
        'works_count': institution.get('works_count', 0),
        'cited_by_count': institution.get('cited_by_count', 0),
        'homepage_url': institution.get('homepage_url')
    }

    # Geographic information
    geo = institution.get('geo') or {}
    if geo:
        result['location'] = {
            'city': geo.get('city'),
            'region': geo.get('region'),
            'country': geo.get('country')
        }

    # Associated institutions
    associated_institutions = institution.get('associated_institutions') or []
    result['associated_institutions'] = [
        {
            'name': assoc.get('display_name'),
            'relationship': assoc.get('relationship'),
            'id': assoc.get('id')
        }
        for assoc in associated_institutions[:5]
    ]

    # Research topics
    x_concepts = institution.get('x_concepts') or []
    result['research_areas'] = [
        {
            'name': concept.get('display_name'),
            'level': concept.get('level'),
            'score': round(concept.get('score', 0), 3)
        }
        for concept in x_concepts[:5]
    ]

    # Publication trends
    counts_by_year = institution.get('counts_by_year') or []
    if counts_by_year:
        result['publication_trends'] = [
            {
                'year': entry.get('year'),
                'works_count': entry.get('works_count')
            }
            for entry in counts_by_year[:5]
        ]

    return result


def reconstruct_abstract(inverted_index: Dict[str, List[int]]) -> str:
    """
    Reconstruct abstract text from OpenAlex inverted index.

    Args:
        inverted_index: Dictionary mapping words to position lists

    Returns:
        Reconstructed abstract text
    """
    # Create a list to hold words in their positions
    max_position = max(max(positions) for positions in inverted_index.values())
    words = [''] * (max_position + 1)

    # Place each word at its positions
    for word, positions in inverted_index.items():
        for pos in positions:
            words[pos] = word

    # Join words into text
    abstract = ' '.join(words)
    return abstract
