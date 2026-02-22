"""
Jira Tools Module for DSPy ReAct Agent.

This module provides DSPy Tool wrappers for Jira operations,
enabling the ReAct agent to interact with Jira through natural language.
"""

import json
from typing import List, Dict, Any, Optional

import dspy
import structlog
from pydantic import BaseModel


logger = structlog.get_logger(__name__)


class ToolMetadata(BaseModel):
    name: str
    desc: str


TOOL_METADATA: Dict[str, ToolMetadata] = {
    "retrieve_transcript_context": ToolMetadata(
        name="retrieve_transcript_context",
        desc=(
            "Retrieve relevant context from meeting transcripts by searching for topics or keywords. "
            "Use this BEFORE creating or updating tickets to get background information from meetings. "
            "Returns text context that can be used in ticket descriptions. "
            "Args: query (str), transcript_ids (optional comma-separated IDs), max_chunks (int, default 5)"
        ),
    ),
    "create_jira_ticket": ToolMetadata(
        name="create_jira_ticket",
        desc=(
            "Create a new Jira ticket with the provided title and description. "
            "The description should be detailed and complete - use retrieve_transcript_context FIRST "
            "if you need background information from meetings. Creates in Jira if credentials available, "
            "otherwise creates locally."
        ),
    ),
    "update_jira_ticket": ToolMetadata(
        name="update_jira_ticket",
        desc=(
            "Update an existing Jira ticket with new title and/or description. "
            "The description should be detailed and complete - use retrieve_transcript_context FIRST "
            "if you need to enrich it with meeting context. Works with both Jira IDs (e.g., SS-123) and local UUIDs."
        ),
    ),
    "get_jira_ticket": ToolMetadata(
        name="get_jira_ticket",
        desc=(
            "Get details of tickets by their IDs (Jira IDs like SS-123 or local UUIDs), OR search tickets by "
            "title/description/keywords. Use this when user asks about specific tickets, wants to find tickets by "
            "content, or search for tickets. This tool works WITHOUT Jira credentials by searching local storage."
        ),
    ),
    "search_jira_tickets": ToolMetadata(
        name="search_jira_tickets",
        desc=(
            "Search for Jira tickets by sprint name or in backlog. Falls back to local storage if Jira credentials "
            "not available. Use this ONLY when user specifically asks about sprints or backlog. For general ticket "
            "search, use get_jira_ticket instead."
        ),
    ),
    "get_sprints": ToolMetadata(
        name="get_sprints",
        desc="Get list of available sprints in the project. Use this when user asks about sprints.",
    ),
    "search_meetings": ToolMetadata(
        name="search_meetings",
        desc=(
            "Search meeting transcripts by topic or keywords. Optionally filter by specific transcript IDs. Use this "
            "when user asks about meetings or discussions."
        ),
    ),
    "delete_jira_ticket": ToolMetadata(
        name="delete_jira_ticket",
        desc=(
            "Delete a Jira ticket by its ID (e.g., SS-123, AUTO-456) or a local ticket by its UUID. Use this when "
            "user wants to delete or remove any ticket."
        ),
    ),
    "delete_meeting": ToolMetadata(
        name="delete_meeting",
        desc=(
            "Delete a meeting by its ID. Use this when user wants to delete or remove a meeting. Can optionally delete "
            "associated tickets."
        ),
    ),
    "get_meeting_details": ToolMetadata(
        name="get_meeting_details",
        desc=(
            "Get detailed information about a meeting including participants, topics, and summary. Use this when user "
            "asks about meeting details or participants."
        ),
    ),
    "list_transcripts": ToolMetadata(
        name="list_transcripts",
        desc=(
            "List all available meeting transcripts with their IDs, dates, and summaries. Use this when user wants to "
            "see available meetings or select transcripts."
        ),
    ),
    "create_ticket_from_transcripts": ToolMetadata(
        name="create_ticket_from_transcripts",
        desc=(
            "Create a JIRA ticket from specific meeting transcripts. Use this when user wants to create a ticket based "
            "on selected meetings. Args: topic (str), transcript_ids (comma-separated IDs)"
        ),
    ),
}


class RetrieveTranscriptContextTool(dspy.Tool):
    """Tool for retrieving context from meeting transcripts - used by ReAct agent for reasoning."""
    metadata = TOOL_METADATA["retrieve_transcript_context"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, retrieval_service, meeting_indexer=None):
        """
        Initialize the tool with retrieval service and meeting indexer.
        
        Args:
            retrieval_service: Retrieval service for searching transcripts
            meeting_indexer: Optional MeetingIndexer for retrieving full meeting content
        """
        self.retrieval_service = retrieval_service
        self.meeting_indexer = meeting_indexer
        super().__init__(func=self._retrieve_context)
    
    def _retrieve_context(self, query: str, transcript_ids: str = "", max_chunks: int = 5) -> str:
        """
        Retrieve relevant context from meeting transcripts.
        
        This is a PURE ACTION tool - no reasoning, just retrieval.
        The ReAct agent decides when and how to use this.
        
        Args:
            query: Search query or topic to find context for
            transcript_ids: Optional comma-separated transcript IDs (meeting IDs) to filter by
            max_chunks: Maximum number of chunks to retrieve (default: 5)
            
        Returns:
            JSON string with retrieved context
        """
        try:
            logger.info("tool_retrieve_context_called",
                       query=query[:50],
                       transcript_ids=transcript_ids,
                       max_chunks=max_chunks)
            
            # Parse transcript IDs if provided
            meeting_ids = []
            if transcript_ids and transcript_ids.strip():
                meeting_ids = [tid.strip() for tid in transcript_ids.split(",") if tid.strip()]
            
            # If specific meeting IDs are provided and we have meeting_indexer, retrieve full meeting content
            if meeting_ids and self.meeting_indexer:
                logger.info("tool_retrieve_full_meetings",
                           meeting_count=len(meeting_ids))
                
                context_parts = []
                for meeting_id in meeting_ids:
                    try:
                        meeting = self.meeting_indexer.get_meeting(meeting_id)
                        if meeting:
                            # Build context from meeting data
                            context_parts.append(f"=== Meeting: {meeting.get('filename', meeting_id)} ===")
                            context_parts.append(f"Date: {meeting.get('date', 'Unknown')}")
                            context_parts.append(f"Summary: {meeting.get('summary', 'No summary')}")
                            
                            if meeting.get('participants'):
                                context_parts.append(f"Participants: {', '.join(meeting['participants'])}")
                            
                            if meeting.get('topics'):
                                context_parts.append(f"Topics: {', '.join(meeting['topics'])}")
                            
                            if meeting.get('full_text'):
                                context_parts.append(f"\nFull Transcript:\n{meeting['full_text']}")
                            
                            context_parts.append("\n")
                        else:
                            logger.warning("tool_retrieve_meeting_not_found", meeting_id=meeting_id)
                    except Exception as meeting_error:
                        logger.error("tool_retrieve_meeting_failed",
                                   meeting_id=meeting_id,
                                   error=str(meeting_error))
                
                if context_parts:
                    context = "\n".join(context_parts)
                    logger.info("tool_retrieve_full_meetings_success",
                               meeting_count=len(meeting_ids),
                               context_length=len(context))
                    
                    return json.dumps({
                        "status": "success",
                        "context": context,
                        "context_length": len(context),
                        "query": query,
                        "meeting_count": len(meeting_ids),
                        "message": f"Retrieved full content from {len(meeting_ids)} meeting(s)"
                    })
                else:
                    logger.warning("tool_retrieve_no_meetings_found",
                                 meeting_ids=meeting_ids)
                    return json.dumps({
                        "status": "no_results",
                        "message": f"No meetings found with IDs: {', '.join(meeting_ids)}",
                        "query": query
                    })
            
            # Otherwise, use semantic search in chunks
            # Retrieve context using the retrieval service
            context = self.retrieval_service.get_chunks_for_ticket_description(
                description=query,
                filenames=meeting_ids,  # Pass as filenames for filtering
                size=max_chunks
            )
            
            if not context or len(context) < 10:
                logger.info("tool_retrieve_context_no_results", query=query[:50])
                return json.dumps({
                    "status": "no_results",
                    "message": f"No relevant context found for: {query}",
                    "query": query
                })
            
            logger.info("tool_retrieve_context_success",
                       query=query[:50],
                       context_length=len(context),
                       transcript_count=len(meeting_ids) if meeting_ids else "all")
            
            return json.dumps({
                "status": "success",
                "context": context,
                "context_length": len(context),
                "query": query,
                "transcript_count": len(meeting_ids) if meeting_ids else "all",
                "message": f"Retrieved {len(context)} characters of context"
            })
            
        except Exception as e:
            logger.error("tool_retrieve_context_failed",
                        query=query[:50],
                        error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to retrieve context: {str(e)}",
                "query": query
            })


class CreateJiraTicketTool(dspy.Tool):
    """Simple tool for creating Jira tickets - NO reasoning, just action."""
    metadata = TOOL_METADATA["create_jira_ticket"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service, local_storage_service=None):
        """
        Initialize the tool with Jira service and local storage.
        
        Args:
            jira_service: JiraService instance for API calls
            local_storage_service: LocalTicketStorage instance for local tickets
        """
        self.jira_service = jira_service
        self.local_storage_service = local_storage_service
        super().__init__(func=self._create_ticket)
    
    def _create_ticket(self, title: str, description: str) -> str:
        """
        Create a ticket with the provided title and description.
        
        This is a PURE ACTION tool - no reasoning, no context retrieval, no DSPy.
        The ReAct agent should provide a complete, detailed description.
        
        Tries to create in Jira first. If credentials are not available or
        authentication fails, creates a local ticket instead.
        
        Args:
            title: Ticket title (should be provided by agent)
            description: Ticket description (should be complete and detailed, provided by agent)
            
        Returns:
            JSON string with ticket details or error message
        """
        try:
            logger.info("tool_create_ticket_called", 
                       title=title[:50],
                       description_length=len(description))
            
            # Just create the ticket - NO reasoning, NO context retrieval
            try:
                result = self.jira_service.create_ticket({
                    "title": title,
                    "description": description
                })
                
                logger.info("tool_create_ticket_jira_success", 
                           ticket_id=result.get("ticketId"))
                
                return json.dumps({
                    "status": "success",
                    "ticket_id": result.get("ticketId"),
                    "title": result.get("title"),
                    "source": "jira",
                    "message": f"Successfully created Jira ticket {result.get('ticketId')}"
                })
            
            except Exception as jira_error:
                # Check if it's an auth error or no credentials
                error_str = str(jira_error).lower()
                is_auth_error = any(word in error_str for word in ['unauthorized', '401', 'authentication', 'credentials'])
                
                if is_auth_error and self.local_storage_service:
                    # Create locally instead
                    logger.info("tool_create_ticket_jira_failed_creating_local",
                               error=str(jira_error),
                               title=title[:50])
                    
                    local_ticket = self.local_storage_service.create_ticket(
                        title=title,
                        description=description
                    )
                    
                    logger.info("tool_create_ticket_local_success",
                               local_id=local_ticket["local_id"])
                    
                    return json.dumps({
                        "status": "success",
                        "ticket_id": local_ticket["local_id"],
                        "title": local_ticket["title"],
                        "source": "local",
                        "message": f"Created local ticket {local_ticket['local_id']} (Jira credentials not available). "
                                   f"Ticket will be synced to Jira when credentials are configured."
                    })
                else:
                    # Re-raise if not an auth error or no local storage
                    raise jira_error
        
        except Exception as e:
            logger.error("tool_create_ticket_failed", error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to create ticket: {str(e)}"
            })


class UpdateJiraTicketTool(dspy.Tool):
    """Simple tool for updating Jira tickets - NO reasoning, just action."""
    metadata = TOOL_METADATA["update_jira_ticket"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service, local_storage_service=None):
        """
        Initialize the tool with Jira service and local storage.
        
        Args:
            jira_service: JiraService instance for API calls
            local_storage_service: LocalTicketStorage instance for local tickets
        """
        self.jira_service = jira_service
        self.local_storage_service = local_storage_service
        super().__init__(func=self._update_ticket)
    
    def _update_ticket(self, ticket_id: str, title: str, description: str) -> str:
        """
        Update a ticket with new title and description.
        
        This is a PURE ACTION tool - no reasoning, no context retrieval, no DSPy.
        The ReAct agent should provide complete title and description.
        
        Args:
            ticket_id: Ticket ID (Jira ID like SS-123 or local UUID)
            title: New ticket title (should be provided by agent)
            description: New ticket description (should be complete and detailed, provided by agent)
            
        Returns:
            JSON string with update result or error message
        """
        try:
            logger.info("tool_update_ticket_called", 
                       ticket_id=ticket_id,
                       title_length=len(title),
                       description_length=len(description))
            
            # Check if it's a Jira ID or local ID
            import re
            is_jira_id = bool(re.match(r'^[A-Z]+-\d+$', ticket_id))
            
            # Just update the ticket - NO reasoning, NO context retrieval
            if is_jira_id:
                # Update Jira ticket
                result = self.jira_service.update_ticket(
                    ticket_data={
                        "title": title,
                        "description": description
                    },
                    ticket_id=ticket_id
                )
                
                logger.info("tool_update_ticket_jira_success", ticket_id=ticket_id)
                
                return json.dumps({
                    "status": "success",
                    "ticket_id": result.get("ticketId"),
                    "title": result.get("title"),
                    "source": "jira",
                    "message": f"Successfully updated Jira ticket {ticket_id}"
                })
            else:
                # Update local ticket
                if self.local_storage_service:
                    success = self.local_storage_service.update_ticket(
                        local_id=ticket_id,
                        title=title,
                        description=description
                    )
                    
                    if success:
                        logger.info("tool_update_ticket_local_success", ticket_id=ticket_id)
                        
                        return json.dumps({
                            "status": "success",
                            "ticket_id": ticket_id,
                            "title": title,
                            "source": "local",
                            "message": f"Successfully updated local ticket {ticket_id}"
                        })
                    else:
                        return json.dumps({
                            "status": "not_found",
                            "message": f"Local ticket {ticket_id} not found"
                        })
                else:
                    return json.dumps({
                        "status": "error",
                        "message": f"Local ticket storage not available"
                    })
        
        except Exception as e:
            logger.error("tool_update_ticket_failed", ticket_id=ticket_id, error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to update ticket {ticket_id}: {str(e)}"
            })


class GetJiraTicketTool(dspy.Tool):
    """Tool for retrieving Jira or local ticket details, with semantic search fallback."""
    metadata = TOOL_METADATA["get_jira_ticket"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service, local_storage_service=None):
        """
        Initialize the tool with Jira service and local storage.
        
        Args:
            jira_service: JiraService instance for API calls
            local_storage_service: Optional LocalTicketStorage instance for local tickets
        """
        self.jira_service = jira_service
        self.local_storage_service = local_storage_service
        super().__init__(func=self._get_ticket)
    
    def _get_ticket(self, ticket_ids: str) -> str:
        """
        Get ticket details from Jira or local storage, with semantic search fallback.
        
        Args:
            ticket_ids: Comma-separated ticket IDs (e.g., "SS-123,SS-124" or UUIDs), or search keywords
            
        Returns:
            JSON string with ticket details or error message
        """
        try:
            # Parse comma-separated IDs
            ids_list = [tid.strip() for tid in ticket_ids.split(",")]
            logger.info("tool_get_ticket_called", ticket_ids=ids_list)
            
            # Check if this looks like a search query (contains spaces or is not a valid ID format)
            import re
            is_search_query = any(' ' in tid or not re.match(r'^([A-Z]+-\d+|[a-f0-9-]{36})$', tid) for tid in ids_list)
            
            if is_search_query and self.local_storage_service:
                # Treat as semantic search
                logger.info("tool_get_ticket_semantic_search", query=ticket_ids)
                return self._search_tickets_semantic(ticket_ids)
            
            # Try to get from Jira first
            try:
                tickets = self.jira_service.get_tickets(ticket_ids=ids_list)
                
                if tickets:
                    logger.info("tool_get_ticket_jira_success", count=len(tickets))
                    
                    return json.dumps({
                        "status": "success",
                        "tickets": tickets,
                        "count": len(tickets),
                        "source": "jira"
                    })
            except Exception as jira_error:
                # Check if it's an auth error
                error_str = str(jira_error).lower()
                is_auth_error = any(word in error_str for word in ['unauthorized', '401', 'authentication', 'credentials'])
                
                if not is_auth_error:
                    # Re-raise if not an auth error
                    raise jira_error
                
                logger.info("tool_get_ticket_jira_auth_failed", 
                           error=str(jira_error),
                           trying_local=True)
            
            # Fall back to local storage if Jira fails or no credentials
            if self.local_storage_service:
                local_tickets = []
                for ticket_id in ids_list:
                    ticket = self.local_storage_service.get_ticket(ticket_id)
                    if ticket:
                        local_tickets.append({
                            "ticketId": ticket["local_id"],
                            "title": ticket["title"],
                            "description": ticket["description"],
                            "status": ticket["status"],
                            "created_at": ticket["created_at"],
                            "jira_id": ticket.get("jira_id")
                        })
                
                if local_tickets:
                    logger.info("tool_get_ticket_local_success", count=len(local_tickets))
                    
                    return json.dumps({
                        "status": "success",
                        "tickets": local_tickets,
                        "count": len(local_tickets),
                        "source": "local",
                        "message": "Retrieved from local storage (Jira credentials not available)"
                    })
                
                # If no tickets found by ID, try semantic search as fallback
                logger.info("tool_get_ticket_id_not_found_trying_search", query=ticket_ids)
                return self._search_tickets_semantic(ticket_ids)
            
            # No tickets found anywhere
            return json.dumps({
                "status": "not_found",
                "message": f"No tickets found for IDs: {ticket_ids}",
                "suggestion": "Try searching by title or content instead"
            })
        
        except Exception as e:
            logger.error("tool_get_ticket_failed", ticket_ids=ticket_ids, error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to get tickets: {str(e)}"
            })
    
    def _search_tickets_semantic(self, query: str, max_results: int = 10) -> str:
        """
        Search tickets by content using semantic search.
        
        Args:
            query: Search query (title, description, or keywords)
            max_results: Maximum number of results to return
            
        Returns:
            JSON string with search results or error message
        """
        try:
            logger.info("tool_search_tickets_semantic", query=query[:50])
            
            # Use OpenSearch to search tickets
            search_body = {
                "query": {
                    "multi_match": {
                        "query": query,
                        "fields": ["title^2", "description"],
                        "type": "best_fields",
                        "fuzziness": "AUTO"
                    }
                },
                "size": max_results
            }
            
            result = self.local_storage_service.client.search(
                index=self.local_storage_service.index_name,
                body=search_body
            )
            
            tickets = []
            for hit in result["hits"]["hits"]:
                source = hit["_source"]
                tickets.append({
                    "ticketId": source["local_id"],
                    "title": source["title"],
                    "description": source["description"],
                    "status": source["status"],
                    "jira_id": source.get("jira_id"),
                    "score": hit["_score"]
                })
            
            if not tickets:
                return json.dumps({
                    "status": "not_found",
                    "message": f"No tickets found matching: {query}",
                    "suggestion": "Try different keywords or check the tickets tab"
                })
            
            logger.info("tool_search_tickets_semantic_success", count=len(tickets))
            
            return json.dumps({
                "status": "success",
                "tickets": tickets,
                "count": len(tickets),
                "query": query,
                "source": "search"
            })
        
        except Exception as e:
            logger.error("tool_search_tickets_semantic_failed", query=query, error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to search tickets: {str(e)}"
            })


class SearchJiraTicketsTool(dspy.Tool):
    """Tool for searching Jira tickets by sprint or backlog, with local storage fallback."""
    metadata = TOOL_METADATA["search_jira_tickets"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service, local_storage_service=None):
        """
        Initialize the tool with Jira service and local storage.
        
        Args:
            jira_service: JiraService instance for API calls
            local_storage_service: Optional LocalTicketStorage instance for local tickets
        """
        self.jira_service = jira_service
        self.local_storage_service = local_storage_service
        super().__init__(func=self._search_tickets)
    
    def _search_tickets(self, sprint_names: Optional[str] = None, backlog: bool = False) -> str:
        """
        Search Jira tickets with local storage fallback.
        
        Args:
            sprint_names: Optional comma-separated sprint names (e.g., "Sprint 1,Sprint 2")
            backlog: Whether to search in backlog
            
        Returns:
            JSON string with search results or error message
        """
        try:
            sprint_ids = None
            if sprint_names:
                sprint_ids = [name.strip() for name in sprint_names.split(",")]
            
            logger.info("tool_search_tickets_called", 
                       sprint_ids=sprint_ids, 
                       backlog=backlog)
            
            # Try Jira first
            try:
                tickets = self.jira_service.get_tickets(
                    sprint_ids=sprint_ids,
                    backlog=backlog
                )
                
                logger.info("tool_search_tickets_success", count=len(tickets))
                
                return json.dumps({
                    "status": "success",
                    "tickets": tickets,
                    "count": len(tickets),
                    "sprint_names": sprint_ids,
                    "backlog": backlog,
                    "source": "jira"
                })
            
            except Exception as jira_error:
                # Check if it's an auth error
                error_str = str(jira_error).lower()
                is_auth_error = any(word in error_str for word in ['unauthorized', '401', 'authentication', 'credentials'])
                
                if not is_auth_error:
                    # Re-raise if not an auth error
                    raise jira_error
                
                # Fall back to local storage
                if self.local_storage_service:
                    logger.info("tool_search_tickets_jira_auth_failed_using_local")
                    
                    # Get all local tickets (we don't have sprint filtering in local storage)
                    local_tickets = self.local_storage_service.get_all_tickets()
                    
                    formatted_tickets = [{
                        "ticketId": ticket["local_id"],
                        "title": ticket["title"],
                        "description": ticket["description"],
                        "status": ticket["status"],
                        "created_at": ticket["created_at"],
                        "jira_id": ticket.get("jira_id")
                    } for ticket in local_tickets]
                    
                    logger.info("tool_search_tickets_local_success", count=len(formatted_tickets))
                    
                    return json.dumps({
                        "status": "success",
                        "tickets": formatted_tickets,
                        "count": len(formatted_tickets),
                        "source": "local",
                        "message": "Retrieved from local storage (Jira credentials not available)"
                    })
                else:
                    # No local storage available
                    raise jira_error
        
        except Exception as e:
            logger.error("tool_search_tickets_failed", error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to search tickets: {str(e)}. Jira credentials may not be configured."
            })


class GetSprintsTool(dspy.Tool):
    """Tool for retrieving available sprints."""
    metadata = TOOL_METADATA["get_sprints"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service):
        """
        Initialize the tool with Jira service.
        
        Args:
            jira_service: JiraService instance for API calls
        """
        self.jira_service = jira_service
        super().__init__(func=self._get_sprints)
    
    def _get_sprints(self, board_id: int = 34) -> str:
        """
        Get available sprints.
        
        Args:
            board_id: Jira board ID (default: 34)
            
        Returns:
            JSON string with sprint list or error message
        """
        try:
            logger.info("tool_get_sprints_called", board_id=board_id)
            
            sprints = self.jira_service.get_all_sprints(board_id=board_id)
            
            logger.info("tool_get_sprints_success", count=len(sprints))
            
            return json.dumps({
                "status": "success",
                "sprints": sprints,
                "count": len(sprints)
            })
        
        except Exception as e:
            logger.error("tool_get_sprints_failed", error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to get sprints: {str(e)}"
            })


class SearchMeetingsTool(dspy.Tool):
    """Tool for searching meeting transcripts."""
    metadata = TOOL_METADATA["search_meetings"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, search_service):
        """
        Initialize the tool with search service.
        
        Args:
            search_service: SearchService instance for semantic search
        """
        self.search_service = search_service
        super().__init__(func=self._search_meetings)
    
    async def _search_meetings(
        self, 
        query: str = "", 
        transcript_ids: str = "", 
        ticket_ids: str = "",
        date_from: str = "",
        date_to: str = "",
        max_results: int = 10,
        use_hybrid: bool = False
    ) -> str:
        """
        Search meeting transcripts using semantic search with multiple filter options.
        
        Args:
            query: Search query/topic (optional if using filters)
            transcript_ids: Optional comma-separated transcript IDs to filter by
            ticket_ids: Optional comma-separated ticket IDs to filter by
            date_from: Optional start date for filtering (ISO format: YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)
            date_to: Optional end date for filtering (ISO format: YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)
            max_results: Maximum number of results to return (default: 10, max: 100)
            use_hybrid: Whether to use hybrid search combining semantic and keyword search (default: False)
            
        Returns:
            JSON string with search results or error message
        """
        try:
            logger.info("tool_search_meetings_called", 
                       query=query[:50] if query else None,
                       transcript_ids=transcript_ids,
                       ticket_ids=ticket_ids,
                       date_from=date_from,
                       date_to=date_to,
                       max_results=max_results,
                       use_hybrid=use_hybrid)
            
            # Parse comma-separated IDs
            trans_ids = [tid.strip() for tid in transcript_ids.split(",")] if transcript_ids else None
            ticket_ids_list = [tid.strip() for tid in ticket_ids.split(",")] if ticket_ids else None
            
            # Call the async search_transcripts method
            search_response = await self.search_service.search_transcripts(
                query=query if query else None,
                trans_ids=trans_ids,
                ticket_ids=ticket_ids_list,
                date_from=date_from if date_from else None,
                date_to=date_to if date_to else None,
                size=max_results,
                use_hybrid=use_hybrid
            )
            
            # Check if any results were found
            if not search_response.hits or len(search_response.hits) == 0:
                filters = []
                if transcript_ids:
                    filters.append(f"transcripts: {transcript_ids}")
                if ticket_ids:
                    filters.append(f"tickets: {ticket_ids}")
                if date_from or date_to:
                    filters.append(f"dates: {date_from or 'start'} to {date_to or 'end'}")
                filter_msg = f" with filters ({', '.join(filters)})" if filters else ""
                
                return json.dumps({
                    "status": "not_found",
                    "message": f"No meeting discussions found for: {query or 'your criteria'}{filter_msg}",
                    "suggestion": "Try different keywords, adjust filters, or check the meetings tab"
                })
            
            # Convert SearchHit objects to dict format
            results = [
                {
                    "transId": hit.transId,
                    "chunkText": hit.chunkText,
                    "score": hit.score,
                    "ticketIds": hit.ticketIds,
                    "metadata": hit.metadata
                }
                for hit in search_response.hits
            ]
            
            logger.info("tool_search_meetings_success", 
                       hits_returned=len(results),
                       total_matches=search_response.total,
                       has_filters=bool(trans_ids or ticket_ids_list or date_from or date_to))
            
            return json.dumps({
                "status": "success",
                "results": results,
                "total": search_response.total,
                "query": search_response.query,
                "filters": {
                    "transcript_ids": trans_ids,
                    "ticket_ids": ticket_ids_list,
                    "date_from": date_from if date_from else None,
                    "date_to": date_to if date_to else None,
                    "use_hybrid": use_hybrid
                }
            })
        
        except Exception as e:
            logger.error("tool_search_meetings_failed", query=query, error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to search meetings: {str(e)}"
            })


class DeleteJiraTicketTool(dspy.Tool):
    """Tool for deleting a Jira ticket or local ticket."""
    metadata = TOOL_METADATA["delete_jira_ticket"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service, local_storage_service=None):
        """
        Initialize the tool with Jira service and local storage.
        
        Args:
            jira_service: JiraService instance for API calls
            local_storage_service: LocalTicketStorage instance for local tickets
        """
        self.jira_service = jira_service
        self.local_storage_service = local_storage_service
        super().__init__(func=self._delete_ticket)
    
    def _delete_ticket(self, ticket_id: str) -> str:
        """
        Delete a Jira ticket.
        
        Args:
            ticket_id: Jira ticket ID (e.g., SS-123) or local ID (UUID)
            
        Returns:
            JSON string with deletion result or error message
        """
        try:
            logger.info("tool_delete_ticket_called", ticket_id=ticket_id)
            
            # Check if it's a Jira ticket ID (format: PROJECT-123) or local ID (UUID)
            import re
            is_jira_id = bool(re.match(r'^[A-Z]+-\d+$', ticket_id))
            
            if is_jira_id:
                # Delete from Jira
                base_url, auth, headers, _ = self.jira_service._get_auth_headers()
                url = f"{base_url}/rest/api/2/issue/{ticket_id}"
                
                import requests
                response = requests.delete(url, auth=auth, headers=headers)
                response.raise_for_status()
                
                logger.info("tool_delete_ticket_success", ticket_id=ticket_id, source="jira")
                
                return json.dumps({
                    "status": "success",
                    "ticket_id": ticket_id,
                    "source": "jira",
                    "message": f"Successfully deleted Jira ticket {ticket_id}"
                })
            else:
                # Local ticket (UUID format) - delete from OpenSearch storage
                if self.local_storage_service:
                    logger.info("tool_delete_local_ticket_attempt", ticket_id=ticket_id)
                    
                    success = self.local_storage_service.delete_ticket(ticket_id)
                    
                    if success:
                        logger.info("tool_delete_local_ticket_success", ticket_id=ticket_id)
                        
                        return json.dumps({
                            "status": "success",
                            "ticket_id": ticket_id,
                            "source": "local",
                            "message": f"Successfully deleted local ticket {ticket_id}"
                        })
                    else:
                        logger.warning("tool_delete_local_ticket_not_found", ticket_id=ticket_id)
                        
                        return json.dumps({
                            "status": "not_found",
                            "ticket_id": ticket_id,
                            "message": f"Local ticket {ticket_id} not found"
                        })
                else:
                    logger.error("tool_delete_local_ticket_no_storage", ticket_id=ticket_id)
                    
                    return json.dumps({
                        "status": "error",
                        "message": f"Local ticket storage not available. Cannot delete {ticket_id}"
                    })
        
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                logger.warning("tool_delete_ticket_not_found", ticket_id=ticket_id)
                return json.dumps({
                    "status": "not_found",
                    "message": f"Ticket {ticket_id} not found in Jira"
                })
            else:
                logger.error("tool_delete_ticket_failed", ticket_id=ticket_id, error_msg=str(e))
                return json.dumps({
                    "status": "error",
                    "message": f"Failed to delete ticket {ticket_id}: {str(e)}"
                })
        
        except Exception as e:
            logger.error("tool_delete_ticket_failed", ticket_id=ticket_id, error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to delete ticket {ticket_id}: {str(e)}"
            })


class DeleteMeetingTool(dspy.Tool):
    """Tool for deleting a meeting."""
    metadata = TOOL_METADATA["delete_meeting"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, meeting_indexer):
        """
        Initialize the tool with meeting indexer.
        
        Args:
            meeting_indexer: MeetingIndexer instance for meeting operations
        """
        self.meeting_indexer = meeting_indexer
        super().__init__(func=self._delete_meeting)
    
    def _delete_meeting(self, meeting_id: str, delete_tickets: bool = False) -> str:
        """
        Delete a meeting.
        
        Args:
            meeting_id: Meeting document ID
            delete_tickets: Whether to delete associated tickets (default: False)
            
        Returns:
            JSON string with deletion result or error message
        """
        try:
            logger.info("tool_delete_meeting_called", 
                       meeting_id=meeting_id, 
                       delete_tickets=delete_tickets)
            
            # Delete meeting using meeting indexer
            result = self.meeting_indexer.delete_meeting(
                meeting_id=meeting_id,
                delete_tickets=delete_tickets
            )
            
            logger.info("tool_delete_meeting_success", 
                       meeting_id=meeting_id,
                       tickets_deleted=result.get("tickets_deleted", 0))
            
            return json.dumps({
                "status": "success",
                "meeting_id": meeting_id,
                "tickets_deleted": result.get("tickets_deleted", 0),
                "ticket_ids": result.get("ticket_ids", []),
                "message": f"Successfully deleted meeting {meeting_id}"
            })
        
        except Exception as e:
            logger.error("tool_delete_meeting_failed", 
                        meeting_id=meeting_id, 
                        error=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to delete meeting {meeting_id}: {str(e)}"
            })


class GetMeetingDetailsTool(dspy.Tool):
    """Tool for getting detailed meeting information including participants."""
    metadata = TOOL_METADATA["get_meeting_details"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, meeting_indexer):
        """
        Initialize the tool with meeting indexer.
        
        Args:
            meeting_indexer: MeetingIndexer instance for meeting operations
        """
        self.meeting_indexer = meeting_indexer
        super().__init__(func=self._get_meeting_details)
    
    def _get_meeting_details(self, meeting_id: str) -> str:
        """
        Get meeting details.
        
        Args:
            meeting_id: Meeting document ID
            
        Returns:
            JSON string with meeting details or error message
        """
        try:
            logger.info("tool_get_meeting_details_called", meeting_id=meeting_id)
            
            # Get meeting from indexer
            meeting = self.meeting_indexer.get_meeting(meeting_id)
            
            if not meeting:
                return json.dumps({
                    "status": "not_found",
                    "message": f"Meeting {meeting_id} not found"
                })
            
            logger.info("tool_get_meeting_details_success", 
                       meeting_id=meeting_id,
                       participants_count=len(meeting.get("participants", [])))
            
            return json.dumps({
                "status": "success",
                "meeting_id": meeting.get("id"),
                "filename": meeting.get("filename"),
                "date": meeting.get("date"),
                "participants": meeting.get("participants", []),
                "topics": meeting.get("topics", []),
                "summary": meeting.get("summary", ""),
                "ticket_count": len(meeting.get("tickets", []))
            })
        
        except Exception as e:
            logger.error("tool_get_meeting_details_failed", 
                        meeting_id=meeting_id, 
                        error=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to get meeting details: {str(e)}"
            })


class ListTranscriptsTool(dspy.Tool):
    """Tool for listing available meeting transcripts."""
    metadata = TOOL_METADATA["list_transcripts"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, meeting_indexer):
        """
        Initialize the tool with meeting indexer.
        
        Args:
            meeting_indexer: MeetingIndexer instance for meeting operations
        """
        self.meeting_indexer = meeting_indexer
        super().__init__(func=self._list_transcripts)
    
    def _list_transcripts(self, limit: int = 100) -> str:
        """
        List available transcripts.
        
        Args:
            limit: Maximum number of transcripts to return (default: 100)
            
        Returns:
            JSON string with transcript list or error message
        """
        try:
            logger.info("tool_list_transcripts_called", limit=limit)
            
            meetings = self.meeting_indexer.list_recent_meetings(limit=limit)
            
            transcripts = [
                {
                    "id": m["id"],
                    "filename": m["filename"],
                    "date": m["date"],
                    "summary": m["summary"][:100] + "..." if len(m["summary"]) > 100 else m["summary"],
                    "participants": m.get("participants", []),
                    "topics": m.get("topics", [])
                }
                for m in meetings
            ]
            
            logger.info("tool_list_transcripts_success", count=len(transcripts))
            
            return json.dumps({
                "status": "success",
                "transcripts": transcripts,
                "count": len(transcripts)
            })
        
        except Exception as e:
            logger.error("tool_list_transcripts_failed", error_msg=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to list transcripts: {str(e)}"
            })


class CreateTicketWithTranscriptsTool(dspy.Tool):
    """Tool for creating a ticket from specific transcripts."""
    metadata = TOOL_METADATA["create_ticket_from_transcripts"]
    name = metadata.name
    desc = metadata.desc
    
    def __init__(self, jira_service, retrieval_service, scrum_service, local_storage_service=None):
        """
        Initialize the tool with services.
        
        Args:
            jira_service: JiraService instance
            retrieval_service: Retrieval service instance
            scrum_service: ScrumService instance
            local_storage_service: Optional LocalTicketStorage instance
        """
        self.jira_service = jira_service
        self.retrieval_service = retrieval_service
        self.scrum_service = scrum_service
        self.local_storage_service = local_storage_service
        super().__init__(func=self._create_ticket_with_transcripts)
    
    def _create_ticket_with_transcripts(self, topic: str, transcript_ids: str = "") -> str:
        """
        Create a ticket from specific transcripts.
        
        Args:
            topic: Ticket topic/title
            transcript_ids: Comma-separated transcript IDs (optional)
            
        Returns:
            JSON string with ticket creation result or error message
        """
        try:
            logger.info("tool_create_ticket_with_transcripts_called", 
                       topic=topic[:50],
                       transcript_ids=transcript_ids)
            
            # Parse transcript IDs
            trans_ids = [tid.strip() for tid in transcript_ids.split(",")] if transcript_ids else []
            
            # Note: create_jira_tickets is async, but DSPy tools are sync
            # When called from within an async context (FastAPI), we can't use run_until_complete
            # So we'll fall back to using the simple create_ticket method
            import asyncio
            
            # Check if event loop is already running
            try:
                loop = asyncio.get_running_loop()
                # Loop is running, can't use run_until_complete
                # Fall back to simple ticket creation
                logger.warning("tool_create_ticket_with_transcripts_fallback",
                             reason="event_loop_running",
                             topic=topic)
                raise RuntimeError("Event loop already running, using fallback")
            except RuntimeError as e:
                if "no running event loop" in str(e).lower():
                    # No loop running, we can create one
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    
                    # Run the async method
                    result = loop.run_until_complete(
                        self.scrum_service.create_jira_tickets([topic], trans_ids)
                    )
                    loop.close()
                else:
                    # Event loop is running, re-raise to use fallback
                    raise
            
            if result and result.tickets:
                ticket = result.tickets[0]
                
                logger.info("tool_create_ticket_with_transcripts_success",
                           ticket_id=ticket.ticketId)
                
                return json.dumps({
                    "status": "success",
                    "ticket": {
                        "ticketId": ticket.ticketId,
                        "title": ticket.title,
                        "description": ticket.description,
                        "transcripts_used": trans_ids
                    }
                })
            else:
                return json.dumps({
                    "status": "error",
                    "message": "Failed to create ticket - no result returned"
                })
        
        except Exception as e:
            logger.error("tool_create_ticket_with_transcripts_failed", 
                        topic=topic,
                        error=str(e))
            return json.dumps({
                "status": "error",
                "message": f"Failed to create ticket from transcripts: {str(e)}"
            })


def create_jira_tools(jira_service, retrieval_service, meeting_indexer=None, local_storage_service=None, scrum_service=None, search_service=None) -> List[dspy.Tool]:
    """
    Create all Jira tools for the ReAct agent.
    
    Args:
        jira_service: JiraService instance
        retrieval_service: Retrieval service instance
        meeting_indexer: Optional MeetingIndexer instance for meeting operations
        local_storage_service: Optional service for local ticket storage
        scrum_service: Optional ScrumService instance for ticket creation
        search_service: SearchService instance for semantic search (required for SearchMeetingsTool)
        
    Returns:
        List of DSPy Tool instances
    """
    tools = [
        # Retrieval tool - for agent to get context BEFORE creating/updating tickets
        RetrieveTranscriptContextTool(retrieval_service, meeting_indexer),
        # Simple action tools - no reasoning, just execute
        CreateJiraTicketTool(jira_service, local_storage_service),
        UpdateJiraTicketTool(jira_service, local_storage_service),
        GetJiraTicketTool(jira_service, local_storage_service),
        SearchJiraTicketsTool(jira_service, local_storage_service),
        GetSprintsTool(jira_service),
        SearchMeetingsTool(search_service),
        DeleteJiraTicketTool(jira_service, local_storage_service)
    ]
    
    # Add meeting tools if meeting indexer is available
    if meeting_indexer:
        tools.append(DeleteMeetingTool(meeting_indexer))
        tools.append(GetMeetingDetailsTool(meeting_indexer))
        tools.append(ListTranscriptsTool(meeting_indexer))
        
        # Add transcript-based ticket creation if scrum service is available
        if scrum_service:
            tools.append(CreateTicketWithTranscriptsTool(
                jira_service, 
                retrieval_service, 
                scrum_service, 
                local_storage_service
            ))
    
    logger.info("jira_tools_created", tool_count=len(tools))
    return tools
