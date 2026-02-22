"""
Chat Agent Module using DSPy ReAct for intelligent conversational interface.

This module provides a DSPy ReAct-based chat agent that can:
- Answer questions about meetings and JIRA tickets
- Create and update tickets through natural language using tools
- Search and retrieve information from meetings and Jira
- Maintain conversation context across sessions
"""

import dspy
import structlog
import logging
import warnings
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
from fastapi import HTTPException
from .models import ChatResponse, ChatMessage
from .jira_tools import create_jira_tools
from .jira_tools import SearchJiraTicketsTool

warnings.filterwarnings("ignore", message=".*__annotations__.*")

# Suppress LiteLLM Python 3.13 compatibility warnings
# Set to CRITICAL to suppress ERROR logs from LiteLLM's caching layer
logging.getLogger("litellm").setLevel(logging.CRITICAL)
logging.getLogger("LiteLLM").setLevel(logging.CRITICAL)
warnings.filterwarnings("ignore", message=".*__annotations__.*")


class ReactSignature(dspy.Signature):
    """Signature for ReAct agent reasoning and action."""
    question = dspy.InputField(desc="User's question or request")
    context = dspy.InputField(desc="Conversation history and available context")
    answer = dspy.OutputField(desc="Final answer to the user's question")


class ChatSession:
    """Manages a single chat conversation session."""
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.history: List[Dict[str, Any]] = []
        self.created_at = datetime.now()
        self.last_activity = datetime.now()
    
    def add_exchange(self, user_msg: str, agent_response: ChatResponse):
        """Add a message exchange to the session history."""
        self.history.append({
            "timestamp": datetime.now().isoformat(),
            "user": user_msg,
            "agent": agent_response.response,
            "action": agent_response.action,
            "citations": agent_response.citations
        })
        self.last_activity = datetime.now()
    
    def get_history_text(self, limit: int = 10) -> str:
        """Get formatted history text for context."""
        recent = self.history[-limit:] if len(self.history) > limit else self.history
        history_lines = []
        for exchange in recent:
            history_lines.append(f"User: {exchange['user']}")
            history_lines.append(f"Agent: {exchange['agent']}")
        return "\n".join(history_lines)


class ChatAgent:
    """
    DSPy ReAct-based chat agent for intelligent conversation handling.
    
    The agent uses ReAct (Reasoning + Acting) pattern with tools to:
    - Answer questions about meetings and JIRA tickets
    - Create, update, and search tickets through natural language
    - Search meeting transcripts and retrieve context
    - Execute actions using Jira tools
    """
    
    def __init__(self, retrieval, jira_service, mcp_tools=None, meeting_indexer=None, local_ticket_storage=None, scrum_service=None, search_service=None, preview_service=None):
        """
        Initialize the chat agent with ReAct capabilities.
        
        Args:
            retrieval: Retrieval service for context gathering
            jira_service: JIRA service for ticket operations
            mcp_tools: Optional MCP tools client for JIRA operations (with fallback to direct service)
            meeting_indexer: Optional MeetingIndexer for meeting operations
            local_ticket_storage: Optional LocalTicketStorage for local ticket operations
            scrum_service: Optional ScrumService for ticket creation with transcripts
            search_service: Optional SearchService for semantic search
        """
        import structlog
        import os
        
        self.retrieval = retrieval
        self.jira_service = jira_service
        self.mcp_tools = mcp_tools
        self.meeting_indexer = meeting_indexer
        self.local_ticket_storage = local_ticket_storage
        self.scrum_service = scrum_service
        self.search_service = search_service
        self.sessions: Dict[str, ChatSession] = {}
        self.logger = structlog.get_logger(__name__)
        
        # Log MCP tools availability
        if self.mcp_tools:
            self.logger.info("chat_agent_initialized", mcp_tools_enabled=True)
        else:
            self.logger.info("chat_agent_initialized", mcp_tools_enabled=False, 
                           note="Will use direct JIRA service calls")
        
        # DSPy is configured globally in main.py, no local configuration needed
        self.logger.info("chat_agent_using_global_dspy_config")
        
        # Create Jira tools for ReAct agent
        self.tools = create_jira_tools(jira_service, retrieval, meeting_indexer, local_ticket_storage, scrum_service, search_service)
        self.logger.info("jira_tools_initialized", tool_count=len(self.tools))
        
        # Initialize DSPy ReAct module with tools
        self.react_agent = dspy.ReAct(ReactSignature, tools=self.tools, max_iters=5)
        self.logger.info("react_agent_initialized", max_iters=5)
    
    def _get_session(self, session_id: str) -> ChatSession:
        """
        Get or create a chat session.
        
        Also performs cleanup of expired sessions (older than 1 hour).
        
        Args:
            session_id: Session identifier
            
        Returns:
            ChatSession object
        """
        logger = structlog.get_logger(__name__)
        
        # Clean up expired sessions (older than 1 hour)
        current_time = datetime.now()
        expired_sessions = []
        
        for sid, session in self.sessions.items():
            time_since_activity = current_time - session.last_activity
            if time_since_activity > timedelta(hours=1):
                expired_sessions.append(sid)
        
        if expired_sessions:
            logger.info("session_cleanup", 
                       expired_count=len(expired_sessions),
                       session_ids=expired_sessions)
            for sid in expired_sessions:
                del self.sessions[sid]
        
        # Get or create the requested session
        if session_id not in self.sessions:
            logger.info("session_created", session_id=session_id)
            self.sessions[session_id] = ChatSession(session_id)
        else:
            logger.debug("session_retrieved", session_id=session_id)
        
        return self.sessions[session_id]
    
    async def process_message(
        self, 
        message: str, 
        session_id: str,
        selected_transcripts: Optional[List[str]] = None
    ) -> ChatResponse:
        """
        Process a user message through the DSPy ReAct pipeline.
        
        Uses ReAct (Reasoning + Acting) pattern to:
        1. Get or create session (with cleanup of expired sessions)
        2. Build context from conversation history and selected transcripts
        3. Use ReAct agent to reason and execute tools as needed
        4. Extract citations and action results from tool calls
        5. Update session history
        
        Args:
            message: User's message
            session_id: Session identifier
            selected_transcripts: Optional list of transcript IDs to focus on
            
        Returns:
            ChatResponse with agent's response and any actions taken
        """
        logger = structlog.get_logger(__name__)
        
        logger.info("chat_process_message_start",
                   session_id=session_id,
                   message_preview=message[:100])
        
        try:
            # Validate inputs
            if not message or not message.strip():
                logger.warning("chat_validation_failed", 
                             session_id=session_id,
                             reason="empty_message")
                raise HTTPException(status_code=400, detail="Message cannot be empty")
            
            if not session_id or not session_id.strip():
                logger.warning("chat_validation_failed", reason="empty_session_id")
                raise HTTPException(status_code=400, detail="Session ID is required")
            
            # 1. Get or create session (includes cleanup of expired sessions)
            try:
                session = self._get_session(session_id)
            except Exception as session_error:
                logger.error("chat_session_retrieval_failed",
                           session_id=session_id,
                           error=str(session_error),
                           exc_info=True)
                raise HTTPException(
                    status_code=500,
                    detail=f"Failed to retrieve session: {str(session_error)}"
                )
            
            # 2. Build context from conversation history and selected transcripts
            history_text = session.get_history_text()
            context = f"Conversation History:\n{history_text}\n\n" if history_text else ""
            
            # Add selected transcripts context if provided
            if selected_transcripts and len(selected_transcripts) > 0:
                transcript_ids_str = ','.join(selected_transcripts)
                context += f"SELECTED TRANSCRIPTS: The user has selected {len(selected_transcripts)} specific transcript(s) to focus on.\n"
                context += f"Transcript IDs: {transcript_ids_str}\n"
                context += f"CRITICAL: When using retrieve_transcript_context, ALWAYS pass these transcript IDs: transcript_ids=\"{transcript_ids_str}\"\n"
                context += "When searching meetings or creating tickets, prioritize these transcripts.\n"
                context += "Use the create_ticket_from_transcripts tool with these transcript IDs.\n\n"
            
            context += "Available Tools:\n"
            context += "- retrieve_transcript_context: Get context from meeting transcripts (USE THIS FIRST before creating/updating tickets)\n"
            context += "- create_jira_ticket: Create new Jira tickets (provide complete title and description)\n"
            context += "- update_jira_ticket: Update existing tickets (provide complete title and description)\n"
            context += "- delete_jira_ticket: Delete tickets (by Jira ID like AUTO-123 or local ID)\n"
            context += "- get_jira_ticket: Get ticket details by ID OR search by keywords/content\n"
            context += "- search_jira_tickets: Search tickets by sprint or backlog\n"
            context += "- get_sprints: List available sprints\n"
            context += "- search_meetings: Search meeting transcripts\n"
            if self.meeting_indexer:
                context += "- delete_meeting: Delete meetings by ID\n"
                context += "- get_meeting_details: Get meeting details including participants and topics\n"
                context += "- list_transcripts: List all available meeting transcripts\n"
                context += "- create_ticket_from_transcripts: Create tickets from specific transcript IDs\n"
            context += "\nIMPORTANT WORKFLOW:\n"
            context += "1. To create/update tickets: FIRST use retrieve_transcript_context to get meeting context\n"
            context += "2. Then use the context to write a detailed description\n"
            context += "3. Finally call create_jira_ticket or update_jira_ticket with the complete description\n"
            if selected_transcripts and len(selected_transcripts) > 0:
                context += f"\nCRITICAL: User has selected specific transcripts ({', '.join(selected_transcripts)}). Use retrieve_transcript_context with these IDs.\n"
            context += "\nIf tickets or meetings are found, suggest the user can view them in the Tickets or Meetings tab.\n"
            
            logger.info("chat_context_built",
                       session_id=session_id,
                       context_length=len(context))
            
            # 3. Use ReAct agent to process the message
            try:
                logger.info("react_agent_processing",
                           session_id=session_id,
                           message=message[:100])
                
                result = self.react_agent(question=message, context=context)
                
                # Extract answer from result
                answer = str(result.answer) if hasattr(result, 'answer') else "I'm not sure how to respond to that."
                
                # Debug: Log the actual answer content
                logger.info("react_agent_completed",
                           session_id=session_id,
                           answer_length=len(answer),
                           answer_preview=answer[:200] if answer else "EMPTY")
                
            except Exception as react_error:
                logger.error("react_agent_failed",
                           session_id=session_id,
                           error=str(react_error),
                           exc_info=True)
                # Return error response
                error_response = ChatResponse(
                    response=f"I encountered an error processing your request: {str(react_error)}",
                    sessionId=session_id,
                    citations=[],
                    action="none",
                    actionResult={"status": "error", "message": str(react_error)}
                )
                session.add_exchange(message, error_response)
                return error_response
            
            # 4. Extract citations and action results from tool calls
            citations = []
            action = "none"
            action_result = None
            navigation_hint = None
            
            # Check if tools were called by examining the result
            # DSPy ReAct stores tool traces in the result
            if hasattr(result, 'traces') and result.traces:
                logger.info("react_tools_called",
                           session_id=session_id,
                           trace_count=len(result.traces))
                
                # Extract information from traces
                for trace in result.traces:
                    # Each trace has tool_name and tool_output
                    tool_name = trace.get('tool_name', '') if isinstance(trace, dict) else getattr(trace, 'tool_name', '')
                    tool_output = trace.get('tool_output', '') if isinstance(trace, dict) else getattr(trace, 'tool_output', '')
                    
                    logger.info("react_tool_trace",
                               session_id=session_id,
                               tool_name=tool_name,
                               output_preview=str(tool_output)[:100])
                    
                    # Determine action type
                    if 'create_jira_ticket' in tool_name or 'create_ticket' in tool_name:
                        action = "create_ticket"
                        navigation_hint = "tickets"
                    elif 'update_jira_ticket' in tool_name or 'update_ticket' in tool_name:
                        action = "update_ticket"
                        navigation_hint = "tickets"
                    elif 'delete_jira_ticket' in tool_name or 'delete_ticket' in tool_name:
                        action = "delete_ticket"
                        navigation_hint = "tickets"
                    elif 'delete_meeting' in tool_name:
                        action = "delete_meeting"
                        navigation_hint = "meetings"
                    elif 'get_jira_ticket' in tool_name or 'search_tickets' in tool_name:
                        action = "query"
                        navigation_hint = "tickets"
                    elif 'search_meetings' in tool_name or 'get_meeting_details' in tool_name:
                        action = "query"
                        navigation_hint = "meetings"
                    
                    # Try to parse tool output for citations
                    try:
                        import json
                        output_data = json.loads(tool_output) if isinstance(tool_output, str) else tool_output
                        
                        # Extract ticket IDs as citations
                        if 'ticket_id' in output_data:
                            citations.append(output_data['ticket_id'])
                        elif 'tickets' in output_data:
                            for ticket in output_data['tickets']:
                                if 'ticketId' in ticket:
                                    citations.append(ticket['ticketId'])
                        
                        # Store action result
                        if not action_result:
                            action_result = output_data
                            # Add navigation hint to result
                            if navigation_hint:
                                action_result['navigation_hint'] = navigation_hint
                    except Exception as parse_error:
                        logger.warning("react_tool_output_parse_failed",
                                     session_id=session_id,
                                     error=str(parse_error))
                        pass
            
            # 5. Create final response
            chat_response = ChatResponse(
                response=answer,
                sessionId=session_id,
                citations=list(set(citations)),  # Remove duplicates
                action=action,
                actionResult=action_result
            )
            
            # 6. Update session history
            try:
                session.add_exchange(message, chat_response)
            except Exception as history_error:
                logger.warning("chat_history_update_failed",
                             session_id=session_id,
                             error=str(history_error))
                # Continue even if history update fails
            
            logger.info("chat_process_message_complete",
                       session_id=session_id,
                       action=chat_response.action,
                       citations_count=len(chat_response.citations))
            
            return chat_response
            
        except HTTPException:
            # Re-raise HTTP exceptions
            raise
        except Exception as e:
            logger.error("chat_process_message_failed",
                        session_id=session_id,
                        error=str(e),
                        exc_info=True)
            # Return error response instead of raising
            error_response = ChatResponse(
                response=f"I encountered an unexpected error: {str(e)}",
                sessionId=session_id,
                citations=[],
                action="none",
                actionResult={"status": "error", "message": str(e)}
            )
            return error_response
    
    def get_session_history(self, session_id: str, limit: int = 50) -> List[ChatMessage]:
        """
        Get conversation history for a session.
        
        Args:
            session_id: Session identifier
            limit: Maximum number of messages to return
            
        Returns:
            List of ChatMessage objects in chronological order
        """
        logger = structlog.get_logger(__name__)
        
        if session_id not in self.sessions:
            logger.warning("session_history_not_found", session_id=session_id)
            return []
        
        session = self.sessions[session_id]
        recent_history = session.history[-limit:] if len(session.history) > limit else session.history
        
        messages = []
        for exchange in recent_history:
            # Add user message
            messages.append(ChatMessage(
                role="user",
                content=exchange["user"],
                timestamp=exchange["timestamp"],
                citations=None,
                action=None
            ))
            
            # Add agent message
            messages.append(ChatMessage(
                role="agent",
                content=exchange["agent"],
                timestamp=exchange["timestamp"],
                citations=exchange.get("citations", []),
                action=exchange.get("action", "none")
            ))
        
        logger.info("session_history_retrieved",
                   session_id=session_id,
                   message_count=len(messages))
        
        return messages
