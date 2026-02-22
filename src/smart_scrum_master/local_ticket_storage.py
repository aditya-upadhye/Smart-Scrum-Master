"""
Local Ticket Storage Module using OpenSearch.

This module provides backend storage for "local" tickets (pending Jira sync)
using OpenSearch instead of browser IndexedDB. This enables full CRUD operations
via the chat agent and API.
"""

import structlog
from typing import Dict, Any, List, Optional
from datetime import datetime
from opensearchpy import OpenSearch
import uuid


logger = structlog.get_logger(__name__)


class LocalTicketStorage:
    """
    Service for managing local (pending) tickets in OpenSearch.
    
    Handles:
    - Creating local tickets (not yet in Jira)
    - Retrieving local tickets
    - Updating local tickets
    - Deleting local tickets
    - Syncing local tickets to Jira
    """
    
    def __init__(self, opensearch_client: OpenSearch):
        """
        Initialize LocalTicketStorage.
        
        Args:
            opensearch_client: OpenSearch client instance
        """
        self.client = opensearch_client
        self.index_name = "local_tickets"
        
        # Ensure index exists on initialization
        self._ensure_index_exists()
        
        logger.info("local_ticket_storage_initialized", index_name=self.index_name)
    
    def _ensure_index_exists(self):
        """
        Create OpenSearch index with proper mappings if it doesn't exist.
        """
        try:
            if not self.client.indices.exists(index=self.index_name):
                # Define index mappings
                mappings = {
                    "mappings": {
                        "properties": {
                            "local_id": {"type": "keyword"},
                            "jira_id": {"type": "keyword"},
                            "title": {"type": "text"},
                            "description": {"type": "text"},
                            "status": {"type": "keyword"},  # pending, synced, failed
                            "meeting_id": {"type": "keyword"},
                            "metadata": {"type": "object"},
                            "created_at": {"type": "date"},
                            "updated_at": {"type": "date"},
                            "synced_at": {"type": "date"},
                            "sync_error": {"type": "text"}
                        }
                    }
                }
                
                self.client.indices.create(index=self.index_name, body=mappings)
                logger.info("local_ticket_index_created", index_name=self.index_name)
            else:
                logger.info("local_ticket_index_exists", index_name=self.index_name)
        except Exception as e:
            logger.error("local_ticket_index_creation_failed", 
                        index_name=self.index_name,
                        error=str(e),
                        exc_info=True)
            raise
    
    def create_ticket(
        self,
        title: str,
        description: str,
        meeting_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Create a new local ticket.
        
        Args:
            title: Ticket title
            description: Ticket description
            meeting_id: Optional meeting ID to link
            metadata: Optional additional metadata
            
        Returns:
            Created ticket document
        """
        logger.info("local_ticket_create_start", title=title[:50])
        
        try:
            # Generate UUID for local ticket
            local_id = str(uuid.uuid4())
            
            # Create document
            doc = {
                "local_id": local_id,
                "jira_id": None,
                "title": title,
                "description": description,
                "status": "pending",
                "meeting_id": meeting_id,
                "metadata": metadata or {},
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
                "synced_at": None,
                "sync_error": None
            }
            
            # Index in OpenSearch
            self.client.index(index=self.index_name, body=doc, id=local_id)
            
            logger.info("local_ticket_created",
                       local_id=local_id,
                       title=title[:50])
            
            return doc
            
        except Exception as e:
            logger.error("local_ticket_create_failed",
                        title=title[:50],
                        error=str(e),
                        exc_info=True)
            raise
    
    def get_ticket(self, local_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a local ticket by ID.
        
        Args:
            local_id: Local ticket ID (UUID)
            
        Returns:
            Ticket document or None if not found
        """
        logger.info("local_ticket_get_start", local_id=local_id)
        
        try:
            result = self.client.get(index=self.index_name, id=local_id)
            
            ticket = result["_source"]
            
            logger.info("local_ticket_get_success", local_id=local_id)
            
            return ticket
            
        except Exception as e:
            logger.error("local_ticket_get_failed",
                        local_id=local_id,
                        error=str(e))
            return None
    
    def update_ticket(
        self,
        local_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        status: Optional[str] = None,
        jira_id: Optional[str] = None,
        sync_error: Optional[str] = None
    ) -> bool:
        """
        Update a local ticket.
        
        Args:
            local_id: Local ticket ID
            title: Optional new title
            description: Optional new description
            status: Optional new status
            jira_id: Optional Jira ID (when synced)
            sync_error: Optional sync error message
            
        Returns:
            True if update successful, False otherwise
        """
        logger.info("local_ticket_update_start", local_id=local_id)
        
        try:
            # Get current ticket
            ticket = self.get_ticket(local_id)
            if not ticket:
                logger.warning("local_ticket_not_found_for_update", local_id=local_id)
                return False
            
            # Update fields
            if title is not None:
                ticket["title"] = title
            if description is not None:
                ticket["description"] = description
            if status is not None:
                ticket["status"] = status
            if jira_id is not None:
                ticket["jira_id"] = jira_id
                ticket["synced_at"] = datetime.now().isoformat()
            if sync_error is not None:
                ticket["sync_error"] = sync_error
            
            ticket["updated_at"] = datetime.now().isoformat()
            
            # Update in OpenSearch
            self.client.index(index=self.index_name, body=ticket, id=local_id)
            
            logger.info("local_ticket_updated",
                       local_id=local_id,
                       status=ticket["status"])
            
            return True
            
        except Exception as e:
            logger.error("local_ticket_update_failed",
                        local_id=local_id,
                        error=str(e),
                        exc_info=True)
            return False
    
    def delete_ticket(self, local_id: str) -> bool:
        """
        Delete a local ticket.
        
        Args:
            local_id: Local ticket ID
            
        Returns:
            True if deletion successful, False otherwise
        """
        logger.info("local_ticket_delete_start", local_id=local_id)
        
        try:
            self.client.delete(index=self.index_name, id=local_id)
            
            logger.info("local_ticket_deleted", local_id=local_id)
            
            return True
            
        except Exception as e:
            logger.error("local_ticket_delete_failed",
                        local_id=local_id,
                        error=str(e),
                        exc_info=True)
            return False
    
    def list_tickets(
        self,
        status: Optional[str] = None,
        meeting_id: Optional[str] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        List local tickets with optional filters.
        
        Args:
            status: Optional status filter (pending, synced, failed)
            meeting_id: Optional meeting ID filter
            limit: Maximum number of results
            
        Returns:
            List of ticket documents
        """
        logger.info("local_ticket_list_start",
                   status=status,
                   meeting_id=meeting_id,
                   limit=limit)
        
        try:
            # Build query
            must_clauses = []
            
            if status:
                must_clauses.append({"term": {"status": status}})
            
            if meeting_id:
                must_clauses.append({"term": {"meeting_id": meeting_id}})
            
            if must_clauses:
                query = {"bool": {"must": must_clauses}}
            else:
                query = {"match_all": {}}
            
            search_body = {
                "query": query,
                "size": limit,
                "sort": [{"created_at": "desc"}]
            }
            
            result = self.client.search(index=self.index_name, body=search_body)
            
            tickets = [hit["_source"] for hit in result["hits"]["hits"]]
            
            logger.info("local_ticket_list_success",
                       count=len(tickets),
                       total=result["hits"]["total"]["value"])
            
            return tickets
            
        except Exception as e:
            logger.error("local_ticket_list_failed",
                        error=str(e),
                        exc_info=True)
            return []
    
    def sync_to_jira(
        self,
        local_id: str,
        jira_service
    ) -> Dict[str, Any]:
        """
        Sync a local ticket to Jira.
        
        Args:
            local_id: Local ticket ID
            jira_service: JiraService instance
            
        Returns:
            Result dictionary with status and details
        """
        logger.info("local_ticket_sync_start", local_id=local_id)
        
        try:
            # Get local ticket
            ticket = self.get_ticket(local_id)
            if not ticket:
                return {
                    "status": "error",
                    "message": f"Local ticket {local_id} not found"
                }
            
            # Create in Jira
            jira_result = jira_service.create_ticket({
                "title": ticket["title"],
                "description": ticket["description"]
            })
            
            jira_id = jira_result.get("ticketId")
            
            # Update local ticket with Jira ID
            self.update_ticket(
                local_id=local_id,
                status="synced",
                jira_id=jira_id
            )
            
            logger.info("local_ticket_synced",
                       local_id=local_id,
                       jira_id=jira_id)
            
            return {
                "status": "success",
                "local_id": local_id,
                "jira_id": jira_id,
                "message": f"Successfully synced to {jira_id}"
            }
            
        except Exception as e:
            logger.error("local_ticket_sync_failed",
                        local_id=local_id,
                        error=str(e),
                        exc_info=True)
            
            # Update ticket with error
            self.update_ticket(
                local_id=local_id,
                status="failed",
                sync_error=str(e)
            )
            
            return {
                "status": "error",
                "local_id": local_id,
                "message": f"Sync failed: {str(e)}"
            }
    
    def bulk_sync_to_jira(
        self,
        jira_service,
        status_filter: str = "pending"
    ) -> Dict[str, Any]:
        """
        Sync all pending local tickets to Jira.
        
        Args:
            jira_service: JiraService instance
            status_filter: Status to filter (default: pending)
            
        Returns:
            Summary of sync operation
        """
        logger.info("local_ticket_bulk_sync_start", status=status_filter)
        
        try:
            # Get all pending tickets
            tickets = self.list_tickets(status=status_filter)
            
            results = []
            successful = 0
            failed = 0
            
            for ticket in tickets:
                result = self.sync_to_jira(ticket["local_id"], jira_service)
                results.append(result)
                
                if result["status"] == "success":
                    successful += 1
                else:
                    failed += 1
            
            summary = {
                "total": len(tickets),
                "successful": successful,
                "failed": failed,
                "results": results
            }
            
            logger.info("local_ticket_bulk_sync_complete",
                       total=summary["total"],
                       successful=summary["successful"],
                       failed=summary["failed"])
            
            return summary
            
        except Exception as e:
            logger.error("local_ticket_bulk_sync_failed",
                        error=str(e),
                        exc_info=True)
            return {
                "total": 0,
                "successful": 0,
                "failed": 0,
                "error": str(e)
            }
