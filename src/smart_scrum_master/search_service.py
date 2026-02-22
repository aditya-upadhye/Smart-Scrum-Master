"""
SearchService module for searching indexed transcripts.

This service provides semantic search and filtering capabilities across
indexed meeting transcripts stored in OpenSearch.
"""

import structlog
from typing import List, Optional, Dict, Any
from fastapi import HTTPException
from smart_scrum_master.models import TranscriptSearchResponse, SearchHit

logger = structlog.get_logger(__name__)


class SearchService:
    """
    Service for searching indexed transcripts with semantic search and filters.
    
    Supports searching by:
    - Semantic query (using embeddings)
    - Transcript IDs
    - Ticket IDs
    - Date ranges
    """
    
    def __init__(self, opensearch_client, embedder, index_name):
        """
        Initialize SearchService with required dependencies.
        
        Args:
            opensearch_client: OpenSearch client instance
            embedder: Embedder instance for generating query embeddings
            index_name: Name of the OpenSearch index to search
        """
        self.client = opensearch_client
        self.embedder = embedder
        self.index_name = index_name
        logger.info("search_service_initialized",
                   index_name=index_name,
                   has_client=opensearch_client is not None,
                   has_embedder=embedder is not None)
    
    async def search_transcripts(
        self,
        query: Optional[str] = None,
        trans_ids: Optional[List[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        ticket_ids: Optional[List[str]] = None,
        size: int = 10,
        use_hybrid: bool = False
    ) -> TranscriptSearchResponse:
        """
        Search transcripts with multiple filter criteria.
        
        Args:
            query: Optional semantic search query string
            trans_ids: Optional list of transcript IDs to filter by
            date_from: Optional start date for filtering (ISO format)
            date_to: Optional end date for filtering (ISO format)
            ticket_ids: Optional list of ticket IDs to filter by
            size: Maximum number of results to return (default: 10)
            use_hybrid: Whether to use hybrid search (semantic + keyword) (default: False)
            
        Returns:
            TranscriptSearchResponse: Search results with hits, total count, and query
            
        Raises:
            HTTPException: With appropriate status codes (400, 404, 503)
        """
        logger.info("search_transcripts_start",
                   has_query=query is not None,
                   query_preview=query[:50] if query else None,
                   trans_ids_count=len(trans_ids) if trans_ids else 0,
                   ticket_ids_count=len(ticket_ids) if ticket_ids else 0,
                   has_date_from=date_from is not None,
                   has_date_to=date_to is not None,
                   size=size,
                   use_hybrid=use_hybrid)
        
        try:
            # Validate parameters
            if not query and not trans_ids and not ticket_ids and not date_from and not date_to:
                logger.warning("search_validation_failed", reason="no_criteria")
                raise HTTPException(
                    status_code=400,
                    detail="At least one search criterion is required (query, transIds, ticketIds, or date range)"
                )
            
            if size <= 0 or size > 100:
                logger.warning("search_validation_failed", reason="invalid_size", size=size)
                raise HTTPException(
                    status_code=400,
                    detail="Size must be between 1 and 100"
                )
            
            # Validate date format if provided
            if date_from or date_to:
                try:
                    from datetime import datetime
                    if date_from:
                        datetime.fromisoformat(date_from.replace('Z', '+00:00'))
                    if date_to:
                        datetime.fromisoformat(date_to.replace('Z', '+00:00'))
                except ValueError as date_error:
                    logger.warning("search_validation_failed", 
                                 reason="invalid_date_format",
                                 date_from=date_from,
                                 date_to=date_to,
                                 error=str(date_error))
                    raise HTTPException(
                        status_code=400,
                        detail=f"Invalid date format. Use ISO format (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS): {str(date_error)}"
                    )
            
            # Build the search query
            try:
                search_query = self._build_search_query(
                    query=query,
                    trans_ids=trans_ids,
                    date_from=date_from,
                    date_to=date_to,
                    ticket_ids=ticket_ids,
                    size=size,
                    use_hybrid=use_hybrid
                )
            except Exception as build_error:
                logger.error("search_query_build_failed",
                           error=str(build_error),
                           exc_info=True)
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to build search query: {str(build_error)}"
                )
            
            # Check if index exists
            try:
                index_exists = self.client.indices.exists(index=self.index_name)
            except Exception as index_check_error:
                logger.error("search_index_check_failed",
                           index_name=self.index_name,
                           error=str(index_check_error),
                           exc_info=True)
                raise HTTPException(
                    status_code=503,
                    detail=f"Failed to connect to search service: {str(index_check_error)}"
                )
            
            if not index_exists:
                logger.warning("search_index_not_found", index_name=self.index_name)
                raise HTTPException(
                    status_code=404,
                    detail=f"Search index '{self.index_name}' not found. Please index transcripts first."
                )
            
            # Execute search
            logger.info("search_executing", index_name=self.index_name)
            try:
                response = self.client.search(index=self.index_name, body=search_query)
            except Exception as search_error:
                error_msg = str(search_error).lower()
                logger.error("search_execution_failed",
                           error=str(search_error),
                           exc_info=True)
                
                if "timeout" in error_msg:
                    raise HTTPException(
                        status_code=503,
                        detail="Search request timed out. Try reducing the size parameter or simplifying the query."
                    )
                elif "connection" in error_msg or "unavailable" in error_msg:
                    raise HTTPException(
                        status_code=503,
                        detail=f"Search service temporarily unavailable: {str(search_error)}"
                    )
                else:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Search query failed: {str(search_error)}"
                    )
            
            # Parse response
            hits = response.get("hits", {}).get("hits", [])
            total = response.get("hits", {}).get("total", {})
            
            # Handle different total formats (OpenSearch can return int or dict)
            if isinstance(total, dict):
                total_count = total.get("value", 0)
            else:
                total_count = total
            
            # Convert to SearchHit objects
            search_hits = []
            for hit in hits:
                try:
                    source = hit.get("_source", {})
                    
                    # Extract ticket IDs from the indexed field (stored as a list)
                    ticket_ids_list = source.get("ticketIds", []) or []
                    if isinstance(ticket_ids_list, str):
                        ticket_ids_list = [ticket_ids_list] if ticket_ids_list else []
                    
                    # Build metadata dict
                    metadata = {
                        "transId": source.get("transIds", ""),
                        "chunk_index": source.get("chunk", 0),
                        "one_word_description": source.get("one_word_description", "")
                    }
                    
                    search_hit = SearchHit(
                        transId=source.get("transIds", ""),
                        chunkText=source.get("text", ""),
                        score=hit.get("_score", 0.0) or 0.0,
                        ticketIds=ticket_ids_list,
                        metadata=metadata
                    )
                    search_hits.append(search_hit)
                except Exception as parse_error:
                    logger.warning("search_hit_parse_failed",
                                 hit_id=hit.get("_id"),
                                 error=str(parse_error))
                    # Continue processing other hits
                    continue
            
            logger.info("search_transcripts_complete",
                       hits_returned=len(search_hits),
                       total_matches=total_count,
                       query_preview=query[:50] if query else None)
            
            return TranscriptSearchResponse(
                hits=search_hits,
                total=total_count,
                query=query or ""
            )
            
        except HTTPException:
            # Re-raise HTTP exceptions
            raise
        except Exception as e:
            logger.error("search_transcripts_failed",
                        error=str(e),
                        exc_info=True)
            raise HTTPException(
                status_code=500,
                detail=f"Unexpected error during search: {str(e)}"
            )
    
    def _build_search_query(
        self,
        query: Optional[str] = None,
        trans_ids: Optional[List[str]] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        ticket_ids: Optional[List[str]] = None,
        size: int = 10,
        use_hybrid: bool = False
    ) -> Dict[str, Any]:
        """
        Construct OpenSearch bool query with filters and semantic/hybrid search.
        
        Args:
            query: Optional semantic search query string
            trans_ids: Optional list of transcript IDs to filter by
            date_from: Optional start date for filtering
            date_to: Optional end date for filtering
            ticket_ids: Optional list of ticket IDs to filter by
            size: Maximum number of results to return
            use_hybrid: Whether to use hybrid search (semantic + keyword)
            
        Returns:
            Dict: OpenSearch query body
            
        Raises:
            Exception: If embedding generation fails
        """
        # Build filter clauses
        filter_clauses = []
        
        # Filter by transcript IDs (transIds field — matches the indexed field name)
        if trans_ids:
            filter_clauses.append({
                "terms": {"transIds": trans_ids}
            })
            logger.info("search_query_filter_added", filter_type="trans_ids", count=len(trans_ids))
        
        # Filter by ticket IDs (ticketIds field — matches the indexed field name)
        if ticket_ids:
            filter_clauses.append({
                "terms": {"ticketIds": ticket_ids}
            })
            logger.info("search_query_filter_added", filter_type="ticket_ids", count=len(ticket_ids))
        
        # Note: date range filtering is skipped — the index does not store a timestamp field
        
        # Build the query
        if query:
            # Generate embedding for semantic/hybrid search
            logger.info("search_query_embedding_start", query_preview=query[:50])
            try:
                query_embedding = self.embedder.embed_chunks([query])[0]
                logger.info("search_query_embedding_success",
                           embedding_dim=len(query_embedding) if query_embedding else 0)
            except Exception as embed_error:
                logger.error("search_query_embedding_failed",
                           error=str(embed_error),
                           exc_info=True)
                raise Exception(f"Failed to generate query embedding: {str(embed_error)}")

            # Check if embedding is a zero vector (happens when Google API fails)
            # OpenSearch cosinesimil rejects zero vectors, so fall back to keyword search
            is_zero_vector = not any(query_embedding)

            if is_zero_vector:
                logger.warning("search_query_zero_vector_fallback",
                               reason="Embedding returned a zero vector; falling back to keyword search",
                               query_preview=query[:50])
                # BM25 keyword fallback — works regardless of embedding quality
                keyword_query: dict = {"match": {"text": {"query": query}}}
                bool_fallback: dict = {"must": keyword_query}
                if filter_clauses:
                    bool_fallback["filter"] = filter_clauses
                search_query = {
                    "query": {"bool": bool_fallback},
                    "size": size
                }
            elif use_hybrid:
                # Hybrid: k-NN semantic + BM25 keyword combined with bool/should
                logger.info("search_query_hybrid_mode", query_preview=query[:50])

                knn_clause = {
                    "knn": {
                        "embedding_vector": {
                            "vector": query_embedding,
                            "k": size
                        }
                    }
                }
                keyword_clause = {
                    "match": {
                        "text": {
                            "query": query,
                            "boost": 0.5
                        }
                    }
                }

                bool_query: dict = {
                    "should": [knn_clause, keyword_clause],
                    "minimum_should_match": 1
                }
                if filter_clauses:
                    bool_query["filter"] = filter_clauses

                search_query = {
                    "query": {"bool": bool_query},
                    "size": size
                }
                logger.info("search_query_hybrid_built",
                           filter_count=len(filter_clauses))
            else:
                # Pure k-NN semantic search
                # The index uses knn_vector with hnsw engine — must use knn query, not script_score
                logger.info("search_query_semantic_mode", query_preview=query[:50])

                if filter_clauses:
                    # Wrap knn inside a bool query so we can apply filters
                    search_query = {
                        "query": {
                            "bool": {
                                "must": {
                                    "knn": {
                                        "embedding_vector": {
                                            "vector": query_embedding,
                                            "k": size
                                        }
                                    }
                                },
                                "filter": filter_clauses
                            }
                        },
                        "size": size
                    }
                else:
                    search_query = {
                        "query": {
                            "knn": {
                                "embedding_vector": {
                                    "vector": query_embedding,
                                    "k": size
                                }
                            }
                        },
                        "size": size
                    }
        else:
            # No semantic search, just filters
            if filter_clauses:
                search_query = {
                    "query": {
                        "bool": {
                            "filter": filter_clauses
                        }
                    },
                    "size": size
                }
            else:
                # Match all if no query or filters
                search_query = {
                    "query": {"match_all": {}},
                    "size": size
                }
        
        logger.info("search_query_built",
                   has_semantic_query=query is not None,
                   filter_count=len(filter_clauses),
                   size=size)
        return search_query
