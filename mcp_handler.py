"""
MCP Protocol Handler - Implements Model Context Protocol message handling.
Handles JSON-RPC 2.0 messages and routes to appropriate tools.
"""

import logging
from typing import Any, Dict, List, Optional

from tools.search import (
    search_works,
    search_authors,
    get_work_details,
    search_concepts,
    search_institutions,
    get_citations,
    advanced_filter
)

logger = logging.getLogger(__name__)


class MCPHandler:
    """Handles MCP protocol messages and tool execution."""

    def __init__(self):
        """Initialize MCP handler with available tools."""
        self.tools = {
            "search_works": search_works,
            "search_authors": search_authors,
            "get_work_details": get_work_details,
            "search_concepts": search_concepts,
            "search_institutions": search_institutions,
            "get_citations": get_citations,
            "advanced_filter": advanced_filter,
        }

        self.server_info = {
            "name": "openalex-mcp-server",
            "version": "1.0.0",
            "protocolVersion": "2025-03-26"
        }

        self.capabilities = {
            "tools": {
                tool_name: self._get_tool_schema(tool_name)
                for tool_name in self.tools.keys()
            }
        }

    def _get_tool_schema(self, tool_name: str) -> Dict[str, Any]:
        """Get JSON schema for a tool."""
        schemas = {
            "search_works": {
                "description": "Search for academic papers and articles in OpenAlex",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query string"
                        },
                        "publication_year": {
                            "type": "string",
                            "description": "Filter by publication year (e.g., '2023' or '2020-2023')"
                        },
                        "open_access": {
                            "type": "boolean",
                            "description": "Filter for open access papers only"
                        },
                        "language": {
                            "type": "string",
                            "description": "Filter by language code (e.g., 'en')"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results (default: 25, max: 200)",
                            "default": 25
                        },
                        "page": {
                            "type": "integer",
                            "description": "Page number for pagination (default: 1)",
                            "default": 1
                        }
                    },
                    "required": ["query"]
                }
            },
            "search_authors": {
                "description": "Find researchers and their academic profiles",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Author name to search for"
                        },
                        "institution": {
                            "type": "string",
                            "description": "Filter by institution name"
                        },
                        "topic": {
                            "type": "string",
                            "description": "Filter by research topic"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results (default: 25)",
                            "default": 25
                        }
                    },
                    "required": ["name"]
                }
            },
            "get_work_details": {
                "description": "Get detailed information about a specific academic work",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "work_id": {
                            "type": "string",
                            "description": "OpenAlex ID (e.g., 'W2741809807') or DOI"
                        }
                    },
                    "required": ["work_id"]
                }
            },
            "search_concepts": {
                "description": "Explore research topics and academic concepts",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Concept or topic to search for"
                        },
                        "level": {
                            "type": "integer",
                            "description": "Hierarchy level (0-5, where 0 is most general)"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results (default: 25)",
                            "default": 25
                        }
                    },
                    "required": ["query"]
                }
            },
            "search_institutions": {
                "description": "Find academic institutions and their research output",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Institution name to search for"
                        },
                        "country": {
                            "type": "string",
                            "description": "Filter by country code (e.g., 'US', 'GB')"
                        },
                        "type": {
                            "type": "string",
                            "description": "Institution type (e.g., 'education', 'healthcare')"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results (default: 25)",
                            "default": 25
                        }
                    },
                    "required": ["name"]
                }
            },
            "get_citations": {
                "description": "Get citation network for a work (citing or cited papers)",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "work_id": {
                            "type": "string",
                            "description": "OpenAlex ID of the work"
                        },
                        "direction": {
                            "type": "string",
                            "enum": ["citing", "cited"],
                            "description": "Get papers that cite this work or papers cited by this work",
                            "default": "citing"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results (default: 50)",
                            "default": 50
                        }
                    },
                    "required": ["work_id"]
                }
            },
            "advanced_filter": {
                "description": "Perform complex multi-criteria search across OpenAlex entities",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "entity_type": {
                            "type": "string",
                            "enum": ["works", "authors", "institutions", "concepts"],
                            "description": "Type of entity to search"
                        },
                        "filters": {
                            "type": "object",
                            "description": "OpenAlex filter criteria (e.g., {'publication_year': '>2020', 'cited_by_count': '>100'})"
                        },
                        "search": {
                            "type": "string",
                            "description": "Optional search query"
                        },
                        "sort": {
                            "type": "string",
                            "description": "Sort field (e.g., 'cited_by_count:desc', 'publication_date:desc')"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of results (default: 25)",
                            "default": 25
                        }
                    },
                    "required": ["entity_type"]
                }
            }
        }
        return schemas.get(tool_name, {})

    async def handle_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle incoming JSON-RPC message.

        Args:
            message: JSON-RPC 2.0 message

        Returns:
            JSON-RPC 2.0 response
        """
        method = message.get("method")
        params = message.get("params", {})
        msg_id = message.get("id")

        try:
            # Handle initialization
            if method == "initialize":
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "protocolVersion": "2025-03-26",
                        "serverInfo": self.server_info,
                        "capabilities": {
                            "tools": {}  # Will be populated by tools/list
                        }
                    }
                }

            # Handle tools list request
            elif method == "tools/list":
                tools_list = []
                for tool_name, schema in self.capabilities["tools"].items():
                    tools_list.append({
                        "name": tool_name,
                        "description": schema.get("description", ""),
                        "inputSchema": schema.get("inputSchema", {})
                    })

                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "tools": tools_list
                    }
                }

            # Handle tool execution
            elif method == "tools/call":
                tool_name = params.get("name")
                tool_params = params.get("arguments", {})

                if tool_name not in self.tools:
                    return {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {
                            "code": -32601,
                            "message": f"Tool not found: {tool_name}"
                        }
                    }

                # Execute the tool
                logger.info(f"Executing tool: {tool_name} with params: {tool_params}")
                result = await self.tools[tool_name](**tool_params)

                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": result
                            }
                        ]
                    }
                }

            # Handle ping
            elif method == "ping":
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {}
                }

            # Unknown method
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {
                        "code": -32601,
                        "message": f"Method not found: {method}"
                    }
                }

        except Exception as e:
            logger.error(f"Error handling message: {e}", exc_info=True)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {
                    "code": -32603,
                    "message": "Internal error",
                    "data": str(e)
                }
            }
