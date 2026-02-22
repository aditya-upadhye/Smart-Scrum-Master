"""
PreviewService module for generating ticket previews without JIRA side effects.

This service uses DSPy modules for ticket creation and update previews
but skips the actual JIRA API calls, allowing users to preview generated content
before committing changes.
"""

import dspy
import os
import structlog
from typing import List
from fastapi import HTTPException
from smart_scrum_master.models import TicketDetail

logger = structlog.get_logger(__name__)


class TicketCreationSignature(dspy.Signature):
    """Signature for creating new JIRA tickets from meeting discussions."""
    discussion = dspy.InputField(desc="Meeting discussion context")
    short_description = dspy.InputField(desc="Short ticket description/topic")
    title = dspy.OutputField(desc="Concise JIRA ticket title")
    description = dspy.OutputField(desc="Detailed ticket description with background, requirements, and acceptance criteria")


class TicketUpdateSignature(dspy.Signature):
    """Signature for updating existing JIRA tickets with new discussion context."""
    discussion = dspy.InputField(desc="Meeting discussion context")
    existing_title = dspy.InputField(desc="Current ticket title")
    existing_description = dspy.InputField(desc="Current ticket description")
    title = dspy.OutputField(desc="Updated JIRA ticket title")
    description = dspy.OutputField(desc="Revised detailed ticket description with new requirements and changes")


class TicketCreator(dspy.Module):
    """DSPy Module for creating new tickets from discussions."""
    
    def __init__(self):
        super().__init__()
        # DSPy is configured globally in main.py, no local configuration needed
        logger.info("TicketCreator using global DSPy configuration")
        self.creator = dspy.ChainOfThought(TicketCreationSignature)
    
    def forward(self, discussion: str, short_description: str):
        """
        Create a new ticket from discussion and topic.
        
        Args:
            discussion: Meeting discussion context
            short_description: Short ticket description/topic
            
        Returns:
            Result with title and description fields
        """
        result = self.creator(
            discussion=discussion,
            short_description=short_description
        )
        return result


class TicketUpdater(dspy.Module):
    """DSPy Module for updating existing tickets with new discussion context."""
    
    def __init__(self):
        super().__init__()
        # DSPy is configured globally in main.py, no local configuration needed
        logger.info("TicketUpdater using global DSPy configuration")
        self.updater = dspy.ChainOfThought(TicketUpdateSignature)
    
    def forward(self, discussion: str, existing_title: str, existing_description: str):
        """
        Update an existing ticket with new discussion context.
        
        Args:
            discussion: Meeting discussion context
            existing_title: Current ticket title
            existing_description: Current ticket description
            
        Returns:
            Result with updated title and description fields
        """
        result = self.updater(
            discussion=discussion,
            existing_title=existing_title,
            existing_description=existing_description
        )
        return result


class PreviewService:
    """
    Service for generating ticket previews without creating/updating actual JIRA tickets.
    
    This service uses DSPy modules for ticket creation and update previews
    but skips the JIRA API calls.
    """
    
    def __init__(self, retrieval):
        """
        Initialize PreviewService with required dependencies.
        
        Args:
            retrieval: Retrieval service for fetching relevant context
        """
        self.retrieval = retrieval
        
        # Initialize DSPy modules for ticket operations
        self.ticket_creator = TicketCreator()
        self.ticket_updater = TicketUpdater()
        
        logger.info("preview_service_initialized", 
                   has_retrieval=retrieval is not None,
                   has_ticket_creator=True,
                   has_ticket_updater=True)
    
    async def preview_create_tickets(
        self, 
        topics: List[str], 
        trans_ids: List[str]
    ) -> List[TicketDetail]:
        """
        Generate preview for ticket creation without creating actual JIRA tickets.
        
        This method uses DSPy modules to generate ticket content based on
        meeting discussions and topics but skips the jira_service.create_ticket call.
        Processes tickets in parallel for better performance.
        
        Args:
            topics: List of topics/contexts for ticket creation
            trans_ids: List of transcript IDs to use for context retrieval
            
        Returns:
            List[TicketDetail]: List of preview tickets with ticketId set to None
            
        Raises:
            HTTPException: With appropriate status codes (400, 503, 504)
        """
        import asyncio
        from concurrent.futures import ThreadPoolExecutor
        
        logger.info("preview_create_tickets_start", 
                   topic_count=len(topics), 
                   transcript_count=len(trans_ids))
        
        # Validate inputs
        if not topics:
            logger.warning("preview_create_tickets_validation_failed", reason="empty_topics")
            raise HTTPException(status_code=400, detail="At least one topic is required")
        
        if not trans_ids:
            logger.warning("preview_create_tickets_validation_failed", reason="empty_trans_ids")
            raise HTTPException(status_code=400, detail="At least one transcript ID is required")
        
        def process_single_ticket(idx: int, context: str) -> TicketDetail:
            """Process a single ticket synchronously."""
            try:
                logger.info("preview_create_ticket_processing", 
                           topic_index=idx, 
                           topic_preview=context[:50])
                
                # Retrieve relevant context from transcripts
                try:
                    collated_hit = self.retrieval.get_chunks_for_ticket_description(
                        context, 
                        trans_ids
                    )
                except Exception as retrieval_error:
                    logger.error("preview_create_retrieval_failed",
                               topic_index=idx,
                               error=str(retrieval_error),
                               exc_info=True)
                    raise HTTPException(
                        status_code=503,
                        detail=f"Failed to retrieve context for topic '{context[:30]}...': {str(retrieval_error)}"
                    )
                
                # Generate ticket content using DSPy module
                try:
                    response = self.ticket_creator.forward(
                        discussion=collated_hit,
                        short_description=context
                    )
                except TimeoutError as timeout_error:
                    logger.error("preview_create_dspy_timeout",
                               topic_index=idx,
                               error=str(timeout_error))
                    raise HTTPException(
                        status_code=504,
                        detail=f"DSPy request timed out for topic '{context[:30]}...'"
                    )
                except Exception as dspy_error:
                    logger.error("preview_create_dspy_failed",
                               topic_index=idx,
                               error=str(dspy_error),
                               exc_info=True)
                    error_msg = str(dspy_error).lower()
                    if "connection" in error_msg or "unavailable" in error_msg:
                        raise HTTPException(
                            status_code=503,
                            detail=f"DSPy service unavailable: {str(dspy_error)}"
                        )
                    raise HTTPException(
                        status_code=400,
                        detail=f"Failed to generate content: {str(dspy_error)}"
                    )
                
                # Extract title and description from DSPy response
                jira_info = {
                    'title': response.title,
                    'description': response.description
                }
                
                # Create preview ticket (no JIRA call)
                preview_ticket = TicketDetail(
                    ticketId=None,
                    title=jira_info.get('title', ''),
                    description=jira_info.get('description', '')
                )
                
                logger.info("preview_create_ticket_success", 
                           topic_index=idx,
                           title_preview=preview_ticket.title[:50] if preview_ticket.title else "")
                
                return preview_ticket
                
            except HTTPException:
                # Re-raise HTTP exceptions
                raise
            except Exception as e:
                logger.error("preview_create_ticket_failed",
                           topic_index=idx,
                           topic=context[:50],
                           error=str(e),
                           exc_info=True)
                # Return error ticket to maintain order
                return TicketDetail(
                    ticketId=None,
                    title=f"Error: {context[:50]}",
                    description=f"Failed to generate preview: {str(e)}"
                )
        
        try:
            # Process tickets in parallel using ThreadPoolExecutor
            loop = asyncio.get_event_loop()
            with ThreadPoolExecutor(max_workers=min(len(topics), 5)) as executor:
                # Create tasks for all topics
                tasks = [
                    loop.run_in_executor(executor, process_single_ticket, idx, topic)
                    for idx, topic in enumerate(topics)
                ]
                
                # Wait for all tasks to complete
                tickets = await asyncio.gather(*tasks, return_exceptions=True)
                
                # Handle any exceptions that occurred
                processed_tickets = []
                successful_count = 0
                failed_count = 0
                
                for idx, result in enumerate(tickets):
                    if isinstance(result, Exception):
                        failed_count += 1
                        logger.error("preview_create_ticket_exception",
                                   topic_index=idx,
                                   error=str(result))
                        processed_tickets.append(TicketDetail(
                            ticketId=None,
                            title=f"Error: {topics[idx][:50]}",
                            description=f"Failed to generate preview: {str(result)}"
                        ))
                    else:
                        successful_count += 1
                        processed_tickets.append(result)
            
            logger.info("preview_create_tickets_complete", 
                       total_tickets=len(processed_tickets),
                       successful=successful_count,
                       failed=failed_count)
            return processed_tickets
            
        except HTTPException:
            # Re-raise HTTP exceptions
            raise
        except Exception as e:
            logger.error("preview_create_tickets_failed", 
                        error=str(e),
                        exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Unexpected error during preview generation: {str(e)}"
            )

    async def preview_update_tickets(
        self, 
        ticket_ids: List[str], 
        trans_ids: List[str]
    ) -> List[TicketDetail]:
        """
        Generate preview for ticket updates without modifying actual JIRA tickets.
        
        This method uses DSPy modules to generate updated ticket content based on
        meeting discussions and existing ticket data but skips the jira_service.update_ticket call.
        It requires access to JIRA to fetch current ticket information but does not modify tickets.
        
        Args:
            ticket_ids: List of JIRA ticket IDs to preview updates for
            trans_ids: List of transcript IDs to use for context retrieval
            
        Returns:
            List[TicketDetail]: List of preview tickets with updated content
            
        Raises:
            HTTPException: With appropriate status codes (400, 404, 503, 504)
        """
        logger.info("preview_update_tickets_start",
                   ticket_count=len(ticket_ids),
                   transcript_count=len(trans_ids))
        
        # Validate inputs
        if not ticket_ids:
            logger.warning("preview_update_tickets_validation_failed", reason="empty_ticket_ids")
            raise HTTPException(status_code=400, detail="At least one ticket ID is required")
        
        if not trans_ids:
            logger.warning("preview_update_tickets_validation_failed", reason="empty_trans_ids")
            raise HTTPException(status_code=400, detail="At least one transcript ID is required")
        
        tickets = []
        successful_count = 0
        failed_count = 0
        
        # Note: We need jira_service to fetch current ticket data
        # This is a read-only operation and doesn't modify JIRA
        # Use the jira_service from scrum_service which has credentials configured
        from smart_scrum_master.main import scrum_service
        jira_service = scrum_service.jira_service
        
        try:
            for idx, ticket_id in enumerate(ticket_ids):
                try:
                    logger.info("preview_update_ticket_processing",
                               ticket_index=idx,
                               ticket_id=ticket_id)
                    
                    # Fetch current ticket information from JIRA (read-only)
                    try:
                        current_title, current_description, jira_url = jira_service.fetch_ticket(ticket_id)
                    except Exception as jira_error:
                        error_msg = str(jira_error).lower()
                        logger.error("preview_update_jira_fetch_failed",
                                   ticket_id=ticket_id,
                                   error=str(jira_error),
                                   exc_info=True)
                        
                        if "not found" in error_msg or "does not exist" in error_msg:
                            raise HTTPException(
                                status_code=404,
                                detail=f"Ticket {ticket_id} not found in JIRA"
                            )
                        elif "connection" in error_msg or "unavailable" in error_msg:
                            raise HTTPException(
                                status_code=503,
                                detail=f"JIRA service unavailable: {str(jira_error)}"
                            )
                        else:
                            raise HTTPException(
                                status_code=400,
                                detail=f"Failed to fetch ticket {ticket_id}: {str(jira_error)}"
                            )
                    
                    # Retrieve relevant context from transcripts
                    try:
                        collated_hit = self.retrieval.get_chunks_for_update_ticket(
                            ticket_id, 
                            current_title, 
                            trans_ids
                        )
                    except Exception as retrieval_error:
                        logger.error("preview_update_retrieval_failed",
                                   ticket_id=ticket_id,
                                   error=str(retrieval_error),
                                   exc_info=True)
                        raise HTTPException(
                            status_code=503,
                            detail=f"Failed to retrieve context for ticket {ticket_id}: {str(retrieval_error)}"
                        )
                    
                    # Generate updated ticket content using DSPy module
                    try:
                        response = self.ticket_updater.forward(
                            discussion=collated_hit,
                            existing_title=current_title,
                            existing_description=current_description
                        )
                    except TimeoutError as timeout_error:
                        logger.error("preview_update_dspy_timeout",
                                   ticket_id=ticket_id,
                                   error=str(timeout_error))
                        raise HTTPException(
                            status_code=504,
                            detail=f"DSPy request timed out for ticket {ticket_id}"
                        )
                    except Exception as dspy_error:
                        logger.error("preview_update_dspy_failed",
                                   ticket_id=ticket_id,
                                   error=str(dspy_error),
                                   exc_info=True)
                        error_msg = str(dspy_error).lower()
                        if "connection" in error_msg or "unavailable" in error_msg:
                            raise HTTPException(
                                status_code=503,
                                detail=f"DSPy service unavailable: {str(dspy_error)}"
                            )
                        raise HTTPException(
                            status_code=400,
                            detail=f"Failed to generate updated content: {str(dspy_error)}"
                        )
                    
                    # Extract title and description from DSPy response  
                    jira_info = {
                        'title': response.title,
                        'description': response.description
                    }
                    
                    # Create preview ticket (no JIRA update call)
                    preview_ticket = TicketDetail(
                        ticketId=ticket_id,
                        title=jira_info.get('title', ''),
                        description=jira_info.get('description', ''),
                        jiraUrl=jira_url
                    )
                    
                    tickets.append(preview_ticket)
                    successful_count += 1
                    logger.info("preview_update_ticket_success",
                               ticket_id=ticket_id,
                               title_preview=preview_ticket.title[:50] if preview_ticket.title else "")
                    
                except HTTPException:
                    # Re-raise HTTP exceptions
                    raise
                except Exception as e:
                    failed_count += 1
                    logger.error("preview_update_ticket_failed",
                               ticket_id=ticket_id,
                               error=str(e),
                               exc_info=True)
                    # Add error ticket to maintain order
                    error_ticket = TicketDetail(
                        ticketId=ticket_id,
                        title=f"Error: {ticket_id}",
                        description=f"Failed to generate preview: {str(e)}"
                    )
                    tickets.append(error_ticket)
            
            logger.info("preview_update_tickets_complete",
                       total_tickets=len(tickets),
                       successful=successful_count,
                       failed=failed_count)
            return tickets
            
        except HTTPException:
            # Re-raise HTTP exceptions
            raise
        except Exception as e:
            logger.error("preview_update_tickets_failed",
                        error=str(e),
                        exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Unexpected error during update preview generation: {str(e)}"
            )
