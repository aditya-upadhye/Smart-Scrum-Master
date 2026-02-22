"""
Meeting Indexer Module for OpenSearch.

This module provides functionality to index meeting transcripts in OpenSearch
with metadata extraction, summarization, and full-text search capabilities.

Uses DSPy Chain of Thought for intelligent metadata extraction.
"""

import re
import dspy
import structlog
from typing import Dict, Any, List, Optional
from datetime import datetime
from opensearchpy import OpenSearch


logger = structlog.get_logger(__name__)


class ParticipantExtractionSignature(dspy.Signature):
    """Extract participant names from meeting transcript."""
    transcript = dspy.InputField(desc="Meeting transcript text")
    participants = dspy.OutputField(desc="Comma-separated list of participant full names (First Last format)")


class TopicExtractionSignature(dspy.Signature):
    """Extract main topics discussed in meeting."""
    transcript = dspy.InputField(desc="Meeting transcript text")
    topics = dspy.OutputField(desc="Comma-separated list of main topics discussed (2-4 words each)")


class MeetingSummarySignature(dspy.Signature):
    """Generate concise meeting summary."""
    transcript = dspy.InputField(desc="Full meeting transcript text")
    summary = dspy.OutputField(desc="Concise 2-3 paragraph summary covering key points, decisions, and action items")


class MeetingIndexer:
    """
    Service for indexing meeting transcripts in OpenSearch.
    
    Handles:
    - Meeting transcript indexing with metadata
    - AI-powered summarization using DSPy
    - Intelligent participant extraction using DSPy
    - Topic extraction using DSPy
    - Full-text search
    - Meeting retrieval
    """
    
    def __init__(self, opensearch_client: OpenSearch):
        """
        Initialize MeetingIndexer with DSPy modules.
        
        Args:
            opensearch_client: OpenSearch client instance
        """
        self.client = opensearch_client
        self.index_name = "meetings"
        
        # Initialize DSPy modules for metadata extraction
        self.participant_extractor = dspy.ChainOfThought(ParticipantExtractionSignature)
        self.topic_extractor = dspy.ChainOfThought(TopicExtractionSignature)
        self.summarizer = dspy.ChainOfThought(MeetingSummarySignature)
        
        # Performance optimization: caching
        self.cache = {}
        self.cache_ttl = 3600  # 1 hour cache TTL
        
        # Ensure index exists on initialization
        self._ensure_index_exists()
        
        logger.info("meeting_indexer_initialized", 
                   index_name=self.index_name,
                   dspy_modules_enabled=True,
                   caching_enabled=True)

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
                            "id": {"type": "keyword"},
                            "date": {"type": "date"},
                            "filename": {"type": "keyword"},
                            "summary": {"type": "text"},
                            "participants": {"type": "keyword"},
                            "topics": {"type": "keyword"},
                            "full_text": {"type": "text"},
                            "tickets": {
                                "type": "nested",
                                "properties": {
                                    "localId": {"type": "keyword"},
                                    "jiraId": {"type": "keyword"},
                                    "title": {"type": "text"}
                                }
                            },
                            "indexed_at": {"type": "date"}
                        }
                    }
                }
                
                self.client.indices.create(index=self.index_name, body=mappings)
                logger.info("meeting_index_created", index_name=self.index_name)
            else:
                logger.info("meeting_index_exists", index_name=self.index_name)
        except Exception as e:
            logger.error("meeting_index_creation_failed", 
                        index_name=self.index_name,
                        error=str(e),
                        exc_info=True)
            raise

    def _get_cache_key(self, text: str) -> str:
        """Generate cache key from text using MD5 hash."""
        import hashlib
        return hashlib.md5(text.encode()).hexdigest()
    
    def _extract_metadata(self, transcript_text: str) -> Dict[str, Any]:
        """
        Extract metadata from transcript text using DSPy Chain of Thought.
        
        Uses AI to intelligently extract:
        - Participants (names mentioned in various formats)
        - Topics (key discussion points)
        
        Performance optimizations:
        - Caching: Results cached for 1 hour
        - Parallel execution: Participant and topic extraction run concurrently
        
        Args:
            transcript_text: Full transcript text
            
        Returns:
            Dictionary with participants and topics lists
        """
        import time
        import asyncio
        from concurrent.futures import ThreadPoolExecutor
        
        # Truncate transcript if too long (keep first 4000 chars for extraction)
        truncated_transcript = transcript_text[:4000] if len(transcript_text) > 4000 else transcript_text
        
        # Check cache first
        cache_key = self._get_cache_key(truncated_transcript)
        if cache_key in self.cache:
            cached_data, timestamp = self.cache[cache_key]
            if time.time() - timestamp < self.cache_ttl:
                logger.info("metadata_cache_hit", cache_key=cache_key[:8])
                return cached_data
        
        metadata = {
            "participants": [],
            "topics": []
        }
        
        try:
            logger.info("extracting_metadata_with_dspy_parallel", 
                       transcript_length=len(truncated_transcript))
            
            start_time = time.time()
            
            # Run participant and topic extraction in parallel using ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=2) as executor:
                # Submit both tasks
                participant_future = executor.submit(
                    self.participant_extractor,
                    transcript=truncated_transcript
                )
                topic_future = executor.submit(
                    self.topic_extractor,
                    transcript=truncated_transcript
                )
                
                # Wait for both to complete
                participant_result = participant_future.result()
                topic_result = topic_future.result()
            
            extraction_time = time.time() - start_time
            
            # Parse comma-separated participants
            if hasattr(participant_result, 'participants') and participant_result.participants:
                participants_str = str(participant_result.participants)
                # Split by comma and clean
                participants = [
                    p.strip() 
                    for p in participants_str.split(',') 
                    if p.strip() and len(p.strip()) > 2
                ]
                # Remove duplicates and limit
                metadata["participants"] = sorted(list(set(participants)))[:20]
            
            # Parse comma-separated topics
            if hasattr(topic_result, 'topics') and topic_result.topics:
                topics_str = str(topic_result.topics)
                # Split by comma and clean
                topics = [
                    t.strip() 
                    for t in topics_str.split(',') 
                    if t.strip() and len(t.strip()) > 2
                ]
                # Remove duplicates and limit
                metadata["topics"] = sorted(list(set(topics)))[:20]
            
            logger.info("metadata_extracted_with_dspy_parallel",
                       participants_count=len(metadata["participants"]),
                       topics_count=len(metadata["topics"]),
                       extraction_time_ms=int(extraction_time * 1000))
            
            # Cache the result
            self.cache[cache_key] = (metadata, time.time())
            
        except Exception as e:
            logger.error("dspy_metadata_extraction_failed", 
                        error=str(e), 
                        exc_info=True)
            # Fallback to empty metadata on error
        
        return metadata

    async def index_meeting(
        self, 
        transcript_file: str, 
        transcript_text: str
    ) -> str:
        """
        Index a meeting transcript in OpenSearch using DSPy for all AI operations.
        
        Performance optimizations:
        - Parallel execution: Summary and metadata extraction run concurrently
        - Caching: Metadata results cached for duplicate transcripts
        
        Steps:
        1. Run summary and metadata extraction in parallel
        2. Create document structure
        3. Index in OpenSearch
        
        Args:
            transcript_file: Filename of the transcript
            transcript_text: Full transcript text
            
        Returns:
            Meeting ID (document ID in OpenSearch)
        """
        import time
        from concurrent.futures import ThreadPoolExecutor
        
        logger.info("meeting_indexing_start", 
                   filename=transcript_file,
                   using_dspy=True,
                   optimized=True)
        
        try:
            start_time = time.time()
            
            # Prepare truncated versions
            truncated_for_summary = transcript_text[:6000] if len(transcript_text) > 6000 else transcript_text
            
            # 1. Run summary and metadata extraction in parallel
            logger.info("running_dspy_operations_parallel", filename=transcript_file)
            
            with ThreadPoolExecutor(max_workers=2) as executor:
                # Submit summary generation
                summary_future = executor.submit(
                    self.summarizer,
                    transcript=truncated_for_summary
                )
                
                # Submit metadata extraction (which itself runs participant/topic in parallel)
                metadata_future = executor.submit(
                    self._extract_metadata,
                    transcript_text
                )
                
                # Wait for both to complete
                summary_result = summary_future.result()
                metadata = metadata_future.result()
            
            summary = str(summary_result.summary) if hasattr(summary_result, 'summary') else "Summary generation failed."
            
            dspy_time = time.time() - start_time
            logger.info("dspy_operations_completed_parallel",
                       filename=transcript_file,
                       total_time_ms=int(dspy_time * 1000))
            
            # 2. Create document
            meeting_id = f"meeting_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            doc = {
                "id": meeting_id,
                "date": datetime.now().isoformat(),
                "filename": transcript_file,
                "summary": summary,
                "participants": metadata.get("participants", []),
                "topics": metadata.get("topics", []),
                "full_text": transcript_text,
                "tickets": [],
                "indexed_at": datetime.now().isoformat()
            }
            
            # 3. Index in OpenSearch
            self.client.index(index=self.index_name, body=doc, id=meeting_id)
            
            total_time = time.time() - start_time
            logger.info("meeting_indexed_successfully_optimized",
                       meeting_id=meeting_id,
                       filename=transcript_file,
                       participants_count=len(doc["participants"]),
                       topics_count=len(doc["topics"]),
                       summary_length=len(summary),
                       total_time_ms=int(total_time * 1000),
                       dspy_time_ms=int(dspy_time * 1000))
            
            return meeting_id
            
        except Exception as e:
            logger.error("meeting_indexing_failed",
                        filename=transcript_file,
                        error=str(e),
                        exc_info=True)
            raise

    def search_meetings(
        self, 
        query: str, 
        limit: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search meetings using full-text search.
        
        Searches across summary, full_text, and topics fields.
        
        Args:
            query: Search query string
            limit: Maximum number of results to return
            
        Returns:
            List of meeting documents matching the query
        """
        logger.info("meeting_search_start", query=query, limit=limit)
        
        try:
            search_body = {
                "query": {
                    "multi_match": {
                        "query": query,
                        "fields": ["summary", "full_text", "topics"]
                    }
                },
                "size": limit,
                "sort": [{"date": "desc"}]
            }
            
            result = self.client.search(index=self.index_name, body=search_body)
            
            hits = [hit["_source"] for hit in result["hits"]["hits"]]
            
            logger.info("meeting_search_complete",
                       query=query,
                       results_count=len(hits),
                       total_matches=result["hits"]["total"]["value"])
            
            return hits
            
        except Exception as e:
            logger.error("meeting_search_failed",
                        query=query,
                        error=str(e),
                        exc_info=True)
            return []

    def get_meeting(self, meeting_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a meeting by ID.
        
        Args:
            meeting_id: Meeting document ID
            
        Returns:
            Meeting document or None if not found
        """
        logger.info("meeting_get_start", meeting_id=meeting_id)
        
        try:
            result = self.client.get(index=self.index_name, id=meeting_id)
            
            meeting = result["_source"]
            
            logger.info("meeting_get_success", meeting_id=meeting_id)
            
            return meeting
            
        except Exception as e:
            logger.error("meeting_get_failed",
                        meeting_id=meeting_id,
                        error=str(e),
                        exc_info=True)
            return None

    def delete_meeting(self, meeting_id: str) -> bool:
        """
        Delete a meeting from OpenSearch.
        
        Args:
            meeting_id: Meeting document ID to delete
            
        Returns:
            True if deletion was successful, False otherwise
        """
        logger.info("meeting_delete_start", meeting_id=meeting_id)
        
        try:
            self.client.delete(index=self.index_name, id=meeting_id)
            
            logger.info("meeting_deleted_successfully", meeting_id=meeting_id)
            
            return True
            
        except Exception as e:
            logger.error("meeting_delete_failed",
                        meeting_id=meeting_id,
                        error=str(e),
                        exc_info=True)
            return False

    def remove_ticket_from_meeting(
        self, 
        meeting_id: str, 
        ticket_id: str
    ) -> bool:
        """
        Remove a ticket reference from a meeting document.
        
        Args:
            meeting_id: Meeting document ID
            ticket_id: Ticket ID to remove (can be localId or jiraId)
            
        Returns:
            True if removal was successful, False otherwise
        """
        logger.info("meeting_ticket_remove_start",
                   meeting_id=meeting_id,
                   ticket_id=ticket_id)
        
        try:
            # Get current meeting
            meeting = self.get_meeting(meeting_id)
            if not meeting:
                logger.warning("meeting_not_found_for_ticket_removal",
                             meeting_id=meeting_id)
                return False
            
            # Filter out the ticket
            original_count = len(meeting.get("tickets", []))
            meeting["tickets"] = [
                t for t in meeting.get("tickets", [])
                if t.get("localId") != ticket_id and t.get("jiraId") != ticket_id
            ]
            new_count = len(meeting["tickets"])
            
            if original_count == new_count:
                logger.warning("ticket_not_found_in_meeting",
                             meeting_id=meeting_id,
                             ticket_id=ticket_id)
                return False
            
            # Update the document
            self.client.index(
                index=self.index_name,
                id=meeting_id,
                body=meeting
            )
            
            logger.info("meeting_ticket_removed_successfully",
                       meeting_id=meeting_id,
                       ticket_id=ticket_id,
                       tickets_remaining=new_count)
            
            return True
            
        except Exception as e:
            logger.error("meeting_ticket_remove_failed",
                        meeting_id=meeting_id,
                        ticket_id=ticket_id,
                        error=str(e),
                        exc_info=True)
            return False

    def bulk_delete_meetings(
        self, 
        meeting_ids: List[str]
    ) -> Dict[str, Any]:
        """
        Delete multiple meetings in batch.
        
        Args:
            meeting_ids: List of meeting IDs to delete
            
        Returns:
            Dictionary with deletion results
        """
        logger.info("meeting_bulk_delete_start",
                   meeting_count=len(meeting_ids))
        
        deleted = []
        failed = []
        
        for meeting_id in meeting_ids:
            try:
                success = self.delete_meeting(meeting_id)
                if success:
                    deleted.append(meeting_id)
                else:
                    failed.append({
                        "meeting_id": meeting_id,
                        "error": "Deletion failed"
                    })
            except Exception as e:
                failed.append({
                    "meeting_id": meeting_id,
                    "error": str(e)
                })
        
        result = {
            "deleted": deleted,
            "failed": failed,
            "total": len(meeting_ids),
            "successful": len(deleted),
            "failed_count": len(failed)
        }
        
        logger.info("meeting_bulk_delete_complete",
                   total=result["total"],
                   successful=result["successful"],
                   failed=result["failed_count"])
        
        return result

    def link_ticket_to_meeting(
        self,
        meeting_id: str,
        ticket: Dict[str, Any]
    ) -> bool:
        """
        Link a ticket to a meeting document.
        
        Args:
            meeting_id: Meeting document ID
            ticket: Ticket reference with localId, jiraId, and title
            
        Returns:
            True if linking was successful, False otherwise
        """
        logger.info("meeting_ticket_link_start",
                   meeting_id=meeting_id,
                   ticket_id=ticket.get("jiraId") or ticket.get("localId"))
        
        try:
            # Get current meeting
            meeting = self.get_meeting(meeting_id)
            if not meeting:
                logger.warning("meeting_not_found_for_ticket_link",
                             meeting_id=meeting_id)
                return False
            
            # Add ticket to meeting's tickets list
            if "tickets" not in meeting:
                meeting["tickets"] = []
            
            # Check if ticket already exists (by localId or jiraId)
            ticket_id = ticket.get("jiraId") or ticket.get("localId")
            existing = any(
                t.get("localId") == ticket_id or t.get("jiraId") == ticket_id
                for t in meeting["tickets"]
            )
            
            if not existing:
                meeting["tickets"].append({
                    "localId": ticket.get("localId"),
                    "jiraId": ticket.get("jiraId"),
                    "title": ticket.get("title", "")
                })
                
                # Update the document
                self.client.index(
                    index=self.index_name,
                    id=meeting_id,
                    body=meeting
                )
                
                logger.info("meeting_ticket_linked_successfully",
                           meeting_id=meeting_id,
                           ticket_id=ticket_id,
                           total_tickets=len(meeting["tickets"]))
            else:
                logger.info("meeting_ticket_already_linked",
                           meeting_id=meeting_id,
                           ticket_id=ticket_id)
            
            return True
            
        except Exception as e:
            logger.error("meeting_ticket_link_failed",
                        meeting_id=meeting_id,
                        ticket_id=ticket.get("jiraId") or ticket.get("localId"),
                        error=str(e),
                        exc_info=True)
            return False

    def get_meeting_by_filename(self, filename: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve a meeting by filename.
        
        Args:
            filename: Transcript filename
            
        Returns:
            Meeting document or None if not found
        """
        logger.info("meeting_get_by_filename_start", filename=filename)
        
        try:
            search_body = {
                "query": {
                    "term": {
                        "filename": filename
                    }
                },
                "size": 1,
                "sort": [{"indexed_at": "desc"}]
            }
            
            result = self.client.search(index=self.index_name, body=search_body)
            
            if result["hits"]["total"]["value"] > 0:
                meeting = result["hits"]["hits"][0]["_source"]
                logger.info("meeting_get_by_filename_success", 
                           filename=filename,
                           meeting_id=meeting.get("id"))
                return meeting
            else:
                logger.info("meeting_get_by_filename_not_found", filename=filename)
                return None
            
        except Exception as e:
            logger.error("meeting_get_by_filename_failed",
                        filename=filename,
                        error=str(e),
                        exc_info=True)
            return None

    def list_recent_meetings(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        List recent meetings sorted by date.
        
        Args:
            limit: Maximum number of meetings to return (default: 100)
            
        Returns:
            List of meeting documents sorted by date (newest first)
        """
        logger.info("meeting_list_recent_start", limit=limit)
        
        try:
            search_body = {
                "query": {
                    "match_all": {}
                },
                "size": limit,
                "sort": [{"date": "desc"}]
            }
            
            result = self.client.search(index=self.index_name, body=search_body)
            
            meetings = [hit["_source"] for hit in result["hits"]["hits"]]
            
            logger.info("meeting_list_recent_success",
                       meetings_count=len(meetings),
                       total=result["hits"]["total"]["value"])
            
            return meetings
            
        except Exception as e:
            logger.error("meeting_list_recent_failed",
                        error=str(e),
                        exc_info=True)
            return []
