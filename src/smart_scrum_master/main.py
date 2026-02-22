import asyncio
import logging
import warnings
from dotenv import load_dotenv
load_dotenv()  # Load .env file before anything else reads env vars
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse ,StreamingResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional ,List
import structlog
from fastapi import FastAPI, Query
from typing import Optional
import requests

warnings.filterwarnings("ignore", message=".*__annotations__.*")
from smart_scrum_master.indexing.read_docs import read_and_parse_files
from smart_scrum_master.models import (
    TranscriptRequest, TranscriptResponse, TranscriptResponseSummary,
    TicketsCreateRequest, TicketsResponse,
    TicketsUpdateRequest, TopicsRequest, TicketDetail, TopicsResponse,
    SprintsResponse, TicketsSearchRequest, TicketPreviewRequest, TicketUpdatePreviewRequest,
    TranscriptSearchRequest, TranscriptSearchResponse,
    ChatRequest, ChatResponse, ChatHistoryRequest, ChatHistoryResponse, ChatMessage,
    JiraCredentialsRequest, CredentialStatusResponse, CredentialValidationResult,
    BulkTicketCreateRequest, BulkTicketUpdateRequest, BulkSyncResult, SyncResult,
    Meeting, MeetingListItem, MeetingsListResponse, MeetingIndexRequest, 
    MeetingIndexResponse, LinkTicketRequest, MeetingTicketReference,
    MeetingDeletionSummary, BulkMeetingDeletionRequest, BulkMeetingDeletionResult,
    Epic, Version, EpicsResponse, VersionsResponse, TicketAssignmentRequest,
    EnhancedTicketCreateData, EnhancedBulkTicketCreateRequest,
    JiraTicketSearchRequest, JiraTicketSearchResponse, JiraTicketSearchHit
)
from smart_scrum_master.scrum_service import ScrumService
from smart_scrum_master.preview_service import PreviewService
from smart_scrum_master.search_service import SearchService
from smart_scrum_master.chat_agent import ChatAgent
from smart_scrum_master.meeting_indexer import MeetingIndexer
from smart_scrum_master.loggingconfig import setup_logging
from contextlib import asynccontextmanager
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os
import json
import dspy
from smart_scrum_master.mcp.mcp_tools import mcp

setup_logging()
logger = structlog.get_logger(__name__)

def configure_dspy_globally():
    """Configure DSPy once globally with Google API key validation."""
    google_api_key = os.getenv("GOOGLE_API_KEY")
    if not google_api_key:
        logger.error("❌ GOOGLE_API_KEY is missing!")
        raise RuntimeError("GOOGLE_API_KEY environment variable is required")
    
    # Configure DSPy with Gemini
    dspy_lm = dspy.LM(model="gemini/gemini-2.5-flash", api_key=google_api_key, max_tokens=4000, cache=True)
    dspy.settings.configure(lm=dspy_lm)
    logger.info("✅ DSPy configured globally", model="gemini-2.0-flash")

# Initialize MCP app at module level
mcp_app = mcp.http_app()

@asynccontextmanager
async def combined_lifespan(app: FastAPI):
    """Combined lifespan that includes both MCP and application initialization."""
    logger.info("Smart SCRUM Service is starting...")
    
    # Configure DSPy globally before initializing services
    configure_dspy_globally()
    
    # Initialize PreviewService after scrum_service is ready
    global preview_service
    preview_service = PreviewService(
        scrum_service.retrieval
    )
    logger.info("✅ PreviewService initialized in lifespan")
    
    # Initialize SearchService after scrum_service is ready
    global search_service
    search_service = SearchService(
        scrum_service.opensearch_client,
        scrum_service.embedder,
        scrum_service.index_name
    )
    logger.info("✅ SearchService initialized in lifespan")
    
    # Initialize MeetingIndexer first (without chat_agent)
    global meeting_indexer
    meeting_indexer = MeetingIndexer(
        scrum_service.opensearch_client
    )
    logger.info("✅ MeetingIndexer initialized in lifespan (without chat_agent)")
    
    # Initialize ChatAgent with meeting_indexer, local_ticket_storage, and scrum_service
    global chat_agent
    chat_agent = ChatAgent(
        scrum_service.retrieval,
        scrum_service.jira_service,
        meeting_indexer=meeting_indexer,
        local_ticket_storage=local_ticket_storage,
        scrum_service=scrum_service,
        search_service=search_service,
        preview_service=preview_service
    )
    logger.info("✅ ChatAgent initialized in lifespan")
    
    # Set chat_agent in meeting_indexer
    meeting_indexer.chat_agent = chat_agent
    logger.info("✅ MeetingIndexer updated with chat_agent")
    
    # Start MCP lifespan
    async with mcp_app.lifespan(app):
        yield
    
    logger.info("Smart SCRUM Service is shutting down...")

app = FastAPI(title="Smart SCRUM Master API", version="1.0.0", 
              lifespan=combined_lifespan)

# Add performance middleware
app.add_middleware(GZipMiddleware, minimum_size=1000)  # Compress responses > 1KB
logger.info("✅ GZip compression middleware enabled")

# Initialize CredentialManager first
from smart_scrum_master.credential_manager import CredentialManager
from smart_scrum_master.local_ticket_storage import LocalTicketStorage

credential_manager = CredentialManager()

# Initialize ScrumService with CredentialManager
scrum_service = ScrumService(index_name='smart-scrum', credential_manager=credential_manager)

# Initialize LocalTicketStorage
local_ticket_storage = LocalTicketStorage(scrum_service.opensearch_client)
preview_service = None  # Will be initialized in lifespan
search_service = None  # Will be initialized in lifespan
chat_agent = None  # Will be initialized in lifespan
meeting_indexer = None  # Will be initialized in lifespan

# Serve static files from Angular build's 'browser' directory
frontend_dist_path = os.path.join(
    os.path.dirname(__file__),
    'frontend',
    'smart-scrum-ui',
    'dist',
    'smart-scrum-ui',
    'browser'
)

app.mount("/smartscrum", StaticFiles(directory=frontend_dist_path), name="smartscrum")

# Serve index.html at /smartscrum/
@app.get("/smartscrum")
async def serve_index():
    index_file = os.path.join(frontend_dist_path, "index.html")
    return FileResponse(index_file)

@app.post("/transcripts")
async def post_transcripts(
    files: List[UploadFile] = File(
        ...,
        description="One or more transcript files (.docx or .vtt)"
    ),
    chunk_size: Optional[int] = Form(
        600,
        description="Number of words per chunk (default: 200)"
    ),
    overlap: Optional[int] = Form(
        50,
        description="Number of overlapping words between chunks (default: 50)"
    )
) -> TranscriptResponse:
    """
    Accept multiple transcript files (.docx or .vtt). For each file:
      1) Read contents into memory (bytes).
      2) Parse text (docx→text, vtt→text).
      3) Chunk, embed, extract ticket/topic metadata, and index into OpenSearch.
      4) Summarize the full transcript via OpenAI.
      5) Index meeting in OpenSearch with metadata and summary.
    *Note: Cannot use streaming as the UI will not support it currently... :(
    """
    try:
        logger.info(f"Received {len(files)} file(s) for /transcripts")

        # A + B: Read and Parse all the files
        processed_files = await read_and_parse_files(files, logger)
        if not processed_files:
            logger.warning("transcripts_no_valid_files")
            raise HTTPException(status_code=400, detail="No valid transcripts found in uploads.")
        
        logger.info("🚀 Starting concurrent indexing and summarization tasks")

        # Step C: Launch indexing and summarization concurrently
        indexing_task = asyncio.create_task(
            scrum_service.index_transcripts(
                files=processed_files,
                chunk_size=chunk_size,
                overlap=overlap
            )
        )
        summary_task = asyncio.create_task(
            scrum_service.summarize_transcripts(processed_files)
        )
        index_result, raw_summaries = await asyncio.gather(indexing_task, summary_task)
        status_dict, chunked_tickets = index_result
        scrum_service.check_and_union_tickets_per_transcript(raw_summaries, chunked_tickets)
        cleaned_summaries = [TranscriptResponseSummary(transId=k,summary=s['full_summary']) for k, s in raw_summaries.items()]

        # Step D: Index meetings in OpenSearch (after processing)
        meeting_ids = []
        if meeting_indexer:
            logger.info("🔍 Indexing meetings in OpenSearch")
            for filename, content in processed_files:
                try:
                    meeting_id = await meeting_indexer.index_meeting(
                        transcript_file=filename,
                        transcript_text=content
                    )
                    meeting_ids.append(meeting_id)
                    logger.info("meeting_indexed", 
                               filename=filename, 
                               meeting_id=meeting_id)
                except Exception as meeting_error:
                    logger.error("meeting_indexing_failed",
                               filename=filename,
                               error=str(meeting_error),
                               exc_info=True)
                    # Continue processing other files even if one fails
            
            logger.info("meetings_indexed_successfully", 
                       total_files=len(processed_files),
                       indexed_count=len(meeting_ids))
        else:
            logger.warning("meeting_indexer_not_available")

        logger.info("transcripts_processed_successfully", file_count=len(files))
        return TranscriptResponse(
            statuses=status_dict, 
            summaries=cleaned_summaries,
            meetingIds=meeting_ids
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("transcripts_processing_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process transcripts: {str(e)}"
        )

@app.post("/tickets/search", response_model=TicketsResponse)
async def search_tickets(request: TicketsSearchRequest):
    """
    Search for JIRA tickets with optional filters.
    
    Supports filtering by:
    - Sprint IDs
    - Ticket IDs
    - Epic Keys
    - Version IDs
    - Backlog status
    - Include assignment information (sprint/epic/version)
    """
    try:
        logger.info("tickets_search_request",
                   has_sprint_ids=request.sprintIds is not None,
                   has_ticket_ids=request.ticketIds is not None,
                   has_epic_keys=request.epicKeys is not None,
                   has_version_ids=request.versionIds is not None,
                   has_trans_ids=request.transIds is not None,
                   backlog=request.backlog,
                   include_assignments=request.includeAssignments)
        
        # Fetch tickets from JIRA with enhanced filters
        tickets = scrum_service.jira_service.get_tickets(
            sprint_ids=request.sprintIds,
            ticket_ids=request.ticketIds,
            epic_keys=request.epicKeys,
            version_ids=request.versionIds,
            backlog=request.backlog,
            include_assignments=request.includeAssignments
        )
        
        cleaned_result = TicketsResponse(tickets=[TicketDetail(**t) for t in tickets])
        
        logger.info("tickets_search_success", ticket_count=len(cleaned_result.tickets))
        return cleaned_result
    
    except requests.exceptions.HTTPError as e:
        logger.error("tickets_search_jira_error",
                    status_code=e.response.status_code if e.response else None,
                    error=str(e))
        if e.response and e.response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="JIRA authentication failed. Please check your credentials."
            )
        elif e.response and e.response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="Access forbidden. Please check your JIRA permissions."
            )
        else:
            raise HTTPException(
                status_code=503,
                detail=f"JIRA service error: {str(e)}"
            )
    except Exception as e:
        logger.error("tickets_search_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to search tickets: {str(e)}"
        )

@app.post("/tickets", response_model=TicketsResponse)
async def post_tickets(request: TicketsCreateRequest):
    """
    Create JIRA tickets from topics and transcripts.
    
    If JIRA credentials are not available, returns ticket data without JIRA IDs
    so the frontend can store them locally for later sync.
    """
    try:
        logger.info("tickets_create_request",
                   topic_count=len(request.topics),
                   trans_count=len(request.transIds))
        
        # Check if credentials are available
        if not credential_manager.get_active_credentials():
            logger.info("tickets_create_no_credentials_generating_preview",
                       topic_count=len(request.topics))
            # Generate ticket data without creating in JIRA
            tickets = await preview_service.preview_create_tickets(request.topics, request.transIds)
            
            # Add metadata to tickets (transIds and topics)
            for idx, ticket in enumerate(tickets):
                ticket.metadata = {
                    "transIds": request.transIds,
                    "topics": [request.topics[idx]] if idx < len(request.topics) else []
                }
                # Clear description for local storage (only keep title and metadata)
                ticket.description = ""
            
            logger.info("tickets_create_preview_generated", ticket_count=len(tickets))
            return TicketsResponse(tickets=tickets)
        
        # Credentials available - create in JIRA
        # First generate ticket previews
        tickets = await preview_service.preview_create_tickets(request.topics, request.transIds)
        
        # Then create each ticket in JIRA
        created_tickets = []
        for ticket in tickets:
            try:
                jira_ticket = scrum_service.jira_service.create_ticket({
                    "title": ticket.title,
                    "description": ticket.description
                })
                
                # Assign to sprint/epic if specified
                if request.sprintId:
                    scrum_service.jira_service.assign_ticket_to_sprint(
                        jira_ticket["ticketId"], request.sprintId
                    )
                
                if request.epicKey:
                    scrum_service.jira_service.assign_ticket_to_epic(
                        jira_ticket["ticketId"], request.epicKey
                    )
                
                created_tickets.append(TicketDetail(**jira_ticket))
                
            except Exception as e:
                logger.error("ticket_create_failed",
                           title=ticket.title[:50],
                           error=str(e))
                # Continue with other tickets even if one fails
        
        logger.info("tickets_create_success", ticket_count=len(created_tickets))
        return TicketsResponse(tickets=created_tickets)
    
    except requests.exceptions.HTTPError as e:
        logger.error("tickets_create_jira_error",
                    status_code=e.response.status_code if e.response else None,
                    error=str(e))
        if e.response and e.response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="JIRA authentication failed. Please check your credentials."
            )
        elif e.response and e.response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="Access forbidden. Please check your JIRA permissions."
            )
        else:
            raise HTTPException(
                status_code=503,
                detail=f"JIRA service error: {str(e)}"
            )
    except Exception as e:
        logger.error("tickets_create_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create tickets: {str(e)}"
        )

@app.put("/tickets", response_model=TicketsResponse)
async def put_tickets(request: TicketsUpdateRequest):
    """
    Update existing JIRA tickets with new information from transcripts.
    """
    try:
        logger.info("tickets_update_request",
                   ticket_count=len(request.ticketIds),
                   trans_count=len(request.transIds))
        
        # If transcript IDs are provided, generate updated content from transcripts
        if request.transIds and len(request.transIds) > 0:
            # Generate updated ticket content using preview service
            tickets = await preview_service.preview_update_tickets(request.ticketIds, request.transIds)
            
            # Then update each ticket in JIRA
            updated_tickets = []
            for ticket in tickets:
                try:
                    if not ticket.ticketId:
                        logger.warning("ticket_update_skipped_no_id", title=ticket.title[:50])
                        continue
                    
                    updated_ticket = scrum_service.jira_service.update_ticket(
                        ticket_data={
                            "title": ticket.title,
                            "description": ticket.description
                        },
                        ticket_id=ticket.ticketId
                    )
                    
                    updated_tickets.append(TicketDetail(**updated_ticket))
                    
                except Exception as e:
                    logger.error("ticket_update_failed",
                               ticket_id=ticket.ticketId,
                               error=str(e))
                    # Continue with other tickets even if one fails
            
            logger.info("tickets_update_success", ticket_count=len(updated_tickets))
            return TicketsResponse(tickets=updated_tickets)
        else:
            # No transcripts provided - this shouldn't happen from the UI
            # Return error asking for transcript IDs
            logger.warning("tickets_update_no_transcripts",
                         ticket_count=len(request.ticketIds))
            raise HTTPException(
                status_code=400,
                detail="Transcript IDs are required to update tickets. Please provide at least one transcript ID."
            )
    
    except requests.exceptions.HTTPError as e:
        logger.error("tickets_update_jira_error",
                    status_code=e.response.status_code if e.response else None,
                    error=str(e))
        if e.response and e.response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="JIRA authentication failed. Please check your credentials."
            )
        elif e.response and e.response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="Access forbidden. Please check your JIRA permissions."
            )
        elif e.response and e.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="One or more tickets not found in JIRA."
            )
        else:
            raise HTTPException(
                status_code=503,
                detail=f"JIRA service error: {str(e)}"
            )
    except Exception as e:
        logger.error("tickets_update_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update tickets: {str(e)}"
        )

@app.post("/tickets/preview", response_model=TicketsResponse)
async def post_tickets_preview(request: TicketPreviewRequest):
    """
    Generate preview for ticket creation without creating actual JIRA tickets.
    
    This endpoint uses the same AI logic as POST /tickets but skips the JIRA API calls,
    allowing users to review and adjust content before committing changes.
    """
    logger.info("preview_create_request",
               topic_count=len(request.topics),
               transcript_count=len(request.transIds))
    
    # Service handles validation and raises HTTPException with appropriate status codes
    tickets = await preview_service.preview_create_tickets(request.topics, request.transIds)
    
    logger.info("preview_create_success", ticket_count=len(tickets))
    return TicketsResponse(tickets=tickets)

@app.put("/tickets/preview", response_model=TicketsResponse)
async def put_tickets_preview(request: TicketUpdatePreviewRequest):
    """
    Generate preview for ticket updates without modifying actual JIRA tickets.
    
    This endpoint uses the same AI logic as PUT /tickets but skips the JIRA update calls,
    allowing users to review updated content before committing changes.
    """
    logger.info("preview_update_request",
               ticket_count=len(request.ticketIds),
               transcript_count=len(request.transIds))
    
    # Service handles validation and raises HTTPException with appropriate status codes
    tickets = await preview_service.preview_update_tickets(request.ticketIds, request.transIds)
    
    logger.info("preview_update_success", ticket_count=len(tickets))
    return TicketsResponse(tickets=tickets)

# Local Tickets Management Endpoints
@app.get("/local-tickets")
async def get_local_tickets(
    status: Optional[str] = Query(None, description="Filter by status"),
    meeting_id: Optional[str] = Query(None, description="Filter by meeting ID"),
    limit: int = Query(100, description="Maximum results")
):
    """List local tickets from backend storage."""
    logger.info("local_ticket_list_request", status=status, meeting_id=meeting_id, limit=limit)
    
    try:
        tickets = local_ticket_storage.list_tickets(status=status, meeting_id=meeting_id, limit=limit)
        logger.info("local_ticket_list_success", count=len(tickets))
        return {"tickets": tickets}
    except Exception as e:
        logger.error("local_ticket_list_error", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to list tickets: {str(e)}")

@app.get("/local-tickets/{ticket_id}")
async def get_local_ticket(ticket_id: str):
    """Get full ticket details including description."""
    logger.info("local_ticket_get_request", ticket_id=ticket_id)
    
    try:
        ticket = local_ticket_storage.get_ticket(ticket_id)
        if not ticket:
            raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
        logger.info("local_ticket_get_success", ticket_id=ticket_id)
        return ticket
    except HTTPException:
        raise
    except Exception as e:
        logger.error("local_ticket_get_error", ticket_id=ticket_id, error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to get ticket: {str(e)}")

@app.put("/local-tickets/{ticket_id}")
async def update_local_ticket(ticket_id: str, title: Optional[str] = None, description: Optional[str] = None):
    """Update ticket title/description. Syncs to JIRA if connected."""
    logger.info("local_ticket_update_request", ticket_id=ticket_id)
    
    try:
        ticket = local_ticket_storage.get_ticket(ticket_id)
        if not ticket:
            raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found")
        
        # Update local storage
        local_ticket_storage.update_ticket(local_id=ticket_id, title=title, description=description)
        
        # Update JIRA if synced
        jira_id = ticket.get("jira_id")
        if jira_id and credential_manager.get_active_credentials():
            try:
                update_data = {}
                if title:
                    update_data["summary"] = title
                if description:
                    update_data["description"] = description
                scrum_service.jira_service.update_ticket_fields(jira_id, update_data)
                logger.info("local_ticket_jira_updated", ticket_id=ticket_id, jira_id=jira_id)
            except Exception as e:
                logger.warning("local_ticket_jira_update_failed", error=str(e))
        
        logger.info("local_ticket_update_success", ticket_id=ticket_id)
        return {"message": "Ticket updated", "ticket_id": ticket_id}
    except HTTPException:
        raise
    except Exception as e:
        logger.error("local_ticket_update_error", error=str(e), exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to update: {str(e)}")

@app.post("/transcripts/search", response_model=TranscriptSearchResponse)
async def search_transcripts(request: TranscriptSearchRequest):
    """
    Search indexed transcripts using semantic search and filters.
    
    Supports searching by:
    - Semantic query (using embeddings)
    - Transcript IDs
    - Ticket IDs
    - Date ranges
    
    Returns matching transcript chunks with relevance scores and metadata.
    """
    logger.info("search_request",
               has_query=request.query is not None,
               has_trans_ids=request.transIds is not None,
               has_ticket_ids=request.ticketIds is not None,
               has_date_range=(request.dateFrom is not None or request.dateTo is not None),
               size=request.size)
    
    # Service handles validation and raises HTTPException with appropriate status codes
    result = await search_service.search_transcripts(
        query=request.query,
        trans_ids=request.transIds,
        date_from=request.dateFrom,
        date_to=request.dateTo,
        ticket_ids=request.ticketIds,
        size=request.size or 10,
        use_hybrid=request.useHybrid or False
    )
    
    logger.info("search_success",
               total_results=result.total,
               returned_hits=len(result.hits))
    return result

@app.post("/jira/tickets/search")
async def search_jira_tickets(request: "JiraTicketSearchRequest"):
    """
    Search JIRA tickets by text query or specific ticket IDs.
    
    This endpoint searches directly in JIRA (not local storage) and returns
    tickets with their JIRA URLs for direct access.
    
    Args:
        request: Search request with query and/or ticketIds
        
    Returns:
        JiraTicketSearchResponse with matching tickets
    """
    from smart_scrum_master.models import JiraTicketSearchRequest, JiraTicketSearchResponse, JiraTicketSearchHit
    
    logger.info("jira_ticket_search_request",
               has_query=request.query is not None,
               has_ticket_ids=request.ticketIds is not None,
               size=request.size)
    
    try:
        # Call JIRA service to search tickets
        tickets = scrum_service.jira_service.search_tickets(
            query=request.query,
            ticket_ids=request.ticketIds,
            max_results=request.size
        )
        
        # Convert to response model
        hits = [
            JiraTicketSearchHit(
                ticketId=ticket["ticketId"],
                title=ticket["title"],
                description=ticket["description"],
                jiraUrl=ticket["jiraUrl"]
            )
            for ticket in tickets
        ]
        
        logger.info("jira_ticket_search_success",
                   total_results=len(hits),
                   query=request.query)
        
        return JiraTicketSearchResponse(
            hits=hits,
            total=len(hits),
            query=request.query or ""
        )
    
    except RuntimeError as e:
        # Credentials not configured
        logger.error("jira_ticket_search_credentials_error", error=str(e))
        raise HTTPException(
            status_code=401,
            detail=str(e)
        )
    except requests.exceptions.HTTPError as e:
        # JIRA API error
        status_code = e.response.status_code if e.response else 500
        logger.error("jira_ticket_search_api_error",
                    status_code=status_code,
                    error=str(e))
        raise HTTPException(
            status_code=status_code,
            detail=f"JIRA API error: {str(e)}"
        )
    except Exception as e:
        logger.error("jira_ticket_search_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to search JIRA tickets: {str(e)}"
        )

@app.get("/topics", response_model=TopicsResponse)
async def get_topics(transIds: List[str] = Query(...)):
    """
    Fetch topics for specified transcripts.
    """
    try:
        logger.info("topics_request", trans_count=len(transIds))
        
        topics = await scrum_service.fetch_topics_for_transcripts(transIds)
        
        logger.info("topics_success", topic_count=len(topics))
        return {"topics": topics}
    
    except Exception as e:
        logger.error("topics_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch topics: {str(e)}"
        )

@app.get("/sprints", response_model=SprintsResponse)
async def get_sprints(project: Optional[str] = Query(None)):
    """
    Fetch sprints for a project.
    """
    try:
        logger.info("sprints_request", project=project)
        
        sprints = await scrum_service.fetch_sprints(project)
        
        logger.info("sprints_success", sprint_count=len(sprints))
        return {"sprints": sprints}
    
    except requests.exceptions.HTTPError as e:
        logger.error("sprints_jira_error",
                    status_code=e.response.status_code if e.response else None,
                    error=str(e))
        if e.response and e.response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="JIRA authentication failed. Please check your credentials."
            )
        elif e.response and e.response.status_code == 403:
            raise HTTPException(
                status_code=403,
                detail="Access forbidden. Please check your JIRA permissions."
            )
        else:
            raise HTTPException(
                status_code=503,
                detail=f"JIRA service error: {str(e)}"
            )
    except Exception as e:
        logger.error("sprints_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch sprints: {str(e)}"
        )

@app.get("/epics", response_model=EpicsResponse)
async def get_epics(project: Optional[str] = Query(None)):
    """
    Fetch all epics for a project.
    """
    try:
        logger.info("epics_request", project=project)
        
        epics = scrum_service.jira_service.get_all_epics(project_key=project)
        
        logger.info("epics_success", epic_count=len(epics))
        return {"epics": epics}
    
    except requests.exceptions.HTTPError as e:
        logger.error("epics_jira_error",
                    status_code=e.response.status_code if e.response else None,
                    error=str(e))
        if e.response and e.response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="JIRA authentication failed. Please check your credentials."
            )
        else:
            raise HTTPException(
                status_code=503,
                detail=f"JIRA service error: {str(e)}"
            )
    except Exception as e:
        logger.error("epics_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch epics: {str(e)}"
        )

@app.get("/versions", response_model=VersionsResponse)
async def get_versions(project: Optional[str] = Query(None)):
    """
    Fetch all versions for a project.
    """
    try:
        logger.info("versions_request", project=project)
        
        versions = scrum_service.jira_service.get_all_versions(project_key=project)
        
        logger.info("versions_success", version_count=len(versions))
        return {"versions": versions}
    
    except requests.exceptions.HTTPError as e:
        logger.error("versions_jira_error",
                    status_code=e.response.status_code if e.response else None,
                    error=str(e))
        if e.response and e.response.status_code == 401:
            raise HTTPException(
                status_code=401,
                detail="JIRA authentication failed. Please check your credentials."
            )
        else:
            raise HTTPException(
                status_code=503,
                detail=f"JIRA service error: {str(e)}"
            )
    except Exception as e:
        logger.error("versions_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to fetch versions: {str(e)}"
        )

@app.post("/tickets/assign")
async def assign_ticket(request: TicketAssignmentRequest):
    """
    Assign a ticket to sprint, epic, and/or version.
    """
    try:
        logger.info("ticket_assign_request", ticket_id=request.ticketId)
        
        results = {}
        
        if request.sprintId:
            result = scrum_service.jira_service.assign_ticket_to_sprint(
                request.ticketId, request.sprintId
            )
            results["sprint"] = result
        
        if request.epicKey:
            result = scrum_service.jira_service.assign_ticket_to_epic(
                request.ticketId, request.epicKey
            )
            results["epic"] = result
        
        if request.versionId:
            result = scrum_service.jira_service.assign_ticket_to_version(
                request.ticketId, request.versionId
            )
            results["version"] = result
        
        logger.info("ticket_assign_success", ticket_id=request.ticketId)
        return {"success": True, "ticketId": request.ticketId, "assignments": results}
    
    except Exception as e:
        logger.error("ticket_assign_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to assign ticket: {str(e)}"
        )

@app.post("/tickets/bulk-enhanced", response_model=BulkSyncResult)
async def create_tickets_bulk_enhanced(request: EnhancedBulkTicketCreateRequest):
    """
    Create multiple tickets in JIRA with optional sprint/epic/version assignments.
    """
    try:
        logger.info("bulk_enhanced_create_request", ticket_count=len(request.tickets))
        
        results = []
        successful = 0
        failed = 0
        
        for ticket_data in request.tickets:
            try:
                # Create the ticket
                jira_ticket = scrum_service.jira_service.create_ticket({
                    "title": ticket_data.title,
                    "description": ticket_data.description
                })
                
                ticket_id = jira_ticket["ticketId"]
                
                # Assign to sprint/epic/version if specified
                if ticket_data.sprintId:
                    scrum_service.jira_service.assign_ticket_to_sprint(
                        ticket_id, ticket_data.sprintId
                    )
                
                if ticket_data.epicKey:
                    scrum_service.jira_service.assign_ticket_to_epic(
                        ticket_id, ticket_data.epicKey
                    )
                
                if ticket_data.versionId:
                    scrum_service.jira_service.assign_ticket_to_version(
                        ticket_id, ticket_data.versionId
                    )
                
                # Update local storage
                local_ticket_storage.update_ticket(
                    local_id=ticket_data.localId,
                    jira_id=ticket_id,
                    status="synced"
                )
                
                results.append(SyncResult(
                    localId=ticket_data.localId,
                    jiraId=ticket_id,
                    status="success"
                ))
                successful += 1
                
            except Exception as e:
                logger.error("bulk_enhanced_create_item_failed",
                           local_id=ticket_data.localId,
                           error=str(e))
                results.append(SyncResult(
                    localId=ticket_data.localId,
                    status="failed",
                    error=str(e)
                ))
                failed += 1
        
        logger.info("bulk_enhanced_create_complete",
                   total=len(request.tickets),
                   successful=successful,
                   failed=failed)
        
        return BulkSyncResult(
            results=results,
            total=len(request.tickets),
            successful=successful,
            failed=failed
        )
    
    except Exception as e:
        logger.error("bulk_enhanced_create_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create tickets: {str(e)}"
        )

@app.post("/chat", response_model=ChatResponse)
async def chat_endpoint(request: ChatRequest):
    """
    Process a chat message through the DSPy-based chat agent.
    
    The agent can:
    - Answer questions about meetings and JIRA tickets
    - Create tickets through natural language
    - Update tickets through conversation
    - Maintain context across the session
    - Use selected transcripts for focused context
    
    Returns a response with citations and any actions taken.
    """
    logger.info("chat_request",
               session_id=request.sessionId,
               message_preview=request.message[:100],
               selected_transcripts=request.selectedTranscripts)
    
    # Service handles validation and error handling, returns ChatResponse even on errors
    response = await chat_agent.process_message(
        message=request.message,
        session_id=request.sessionId,
        selected_transcripts=request.selectedTranscripts
    )
    
    logger.info("chat_response",
               session_id=request.sessionId,
               action=response.action,
               citations_count=len(response.citations))
    
    return response

@app.post("/chat/history", response_model=ChatHistoryResponse)
async def chat_history_endpoint(request: ChatHistoryRequest):
    """
    Retrieve conversation history for a chat session.
    
    Returns the message history for the specified session, including:
    - User messages
    - Agent responses
    - Citations
    - Actions taken
    
    If the session doesn't exist, returns an empty history.
    """
    logger.info("chat_history_request",
               session_id=request.sessionId,
               limit=request.limit)
    
    # Validate request
    if not request.sessionId or not request.sessionId.strip():
        logger.warning("chat_history_validation_failed", reason="empty_session_id")
        raise HTTPException(
            status_code=400,
            detail="Session ID is required"
        )
    
    # Check if session exists
    if request.sessionId not in chat_agent.sessions:
        logger.info("chat_history_session_not_found", session_id=request.sessionId)
        return ChatHistoryResponse(
            sessionId=request.sessionId,
            messages=[],
            totalMessages=0
        )
    
    # Get session history
    messages = chat_agent.get_session_history(
        session_id=request.sessionId,
        limit=request.limit or 50
    )
    
    # Get total message count from session
    session = chat_agent.sessions[request.sessionId]
    total_messages = len(session.history) * 2  # Each exchange has 2 messages (user + agent)
    
    logger.info("chat_history_success",
               session_id=request.sessionId,
               messages_returned=len(messages),
               total_messages=total_messages)
    
    return ChatHistoryResponse(
        sessionId=request.sessionId,
        messages=messages,
        totalMessages=total_messages
    )

# Credential Management Endpoints

@app.post("/credentials", response_model=CredentialValidationResult)
async def save_credentials(request: JiraCredentialsRequest):
    """
    Save and validate JIRA credentials.
    
    This endpoint:
    1. Validates credentials by testing JIRA connection
    2. If valid, encrypts and stores them securely
    3. Returns validation result with user info and available projects
    
    The stored credentials will be used for all subsequent JIRA operations.
    """
    logger.info("credentials_save_request",
               base_url=request.baseUrl,
               email=request.email,
               project_key=request.projectKey)
    
    try:
        # Validate credentials first
        validation_result = credential_manager.validate_credentials(
            base_url=request.baseUrl,
            email=request.email,
            api_token=request.apiToken
        )
        
        if not validation_result.is_valid:
            logger.warning("credentials_validation_failed",
                          email=request.email,
                          error=validation_result.error_message)
            raise HTTPException(
                status_code=401,
                detail=validation_result.error_message
            )
        
        # Save credentials if validation succeeded
        credential_manager.save_credentials(
            base_url=request.baseUrl,
            email=request.email,
            api_token=request.apiToken,
            project_key=request.projectKey
        )
        
        logger.info("credentials_saved_successfully",
                   email=request.email,
                   jira_user=validation_result.jira_user,
                   projects_count=len(validation_result.available_projects))
        
        return validation_result
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("credentials_save_error",
                    email=request.email,
                    error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save credentials: {str(e)}"
        )

@app.get("/credentials/status", response_model=CredentialStatusResponse)
async def get_credentials_status():
    """
    Check if JIRA credentials are configured.
    
    Returns:
    - Whether credentials are configured
    - Source of credentials (stored or environment)
    - Non-sensitive credential info (base URL and email)
    
    Does not return the API token for security reasons.
    """
    logger.info("credentials_status_request")
    
    try:
        # Check for stored credentials first
        stored_creds = credential_manager.load_credentials()
        
        if stored_creds:
            logger.info("credentials_status_found",
                       source="stored",
                       email=stored_creds['email'])
            return CredentialStatusResponse(
                isConfigured=True,
                source="stored",
                baseUrl=stored_creds['base_url'],
                email=stored_creds['email']
            )
        
        # Check for environment variable credentials
        import os
        env_base_url = os.getenv('JIRA_BASE_URL')
        env_email = os.getenv('JIRA_EMAIL')
        env_token = os.getenv('JIRA_API_TOKEN')
        env_project = os.getenv('JIRA_PROJECT_KEY')
        
        if all([env_base_url, env_email, env_token, env_project]):
            logger.info("credentials_status_found",
                       source="environment",
                       email=env_email)
            return CredentialStatusResponse(
                isConfigured=True,
                source="environment",
                baseUrl=env_base_url,
                email=env_email
            )
        
        # No credentials found
        logger.info("credentials_status_not_found")
        return CredentialStatusResponse(
            isConfigured=False
        )
    
    except Exception as e:
        logger.error("credentials_status_error", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to check credentials status: {str(e)}"
        )

@app.delete("/credentials")
async def delete_credentials():
    """
    Clear stored JIRA credentials.
    
    This endpoint:
    1. Securely deletes stored credentials
    2. Reverts to environment variable configuration (if available)
    3. Returns success message
    
    Note: This does not affect environment variables, only stored credentials.
    """
    logger.info("credentials_delete_request")
    
    try:
        credential_manager.clear_credentials()
        
        logger.info("credentials_deleted_successfully")
        return JSONResponse(
            status_code=200,
            content={"message": "Credentials cleared successfully"}
        )
    
    except Exception as e:
        logger.error("credentials_delete_error", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Failed to clear credentials: {str(e)}"
        )

# Bulk Ticket Operations

@app.post("/tickets/bulk", response_model=BulkSyncResult)
async def create_tickets_bulk(request: BulkTicketCreateRequest):
    """
    Create multiple tickets in JIRA in bulk.
    
    This endpoint:
    1. Accepts a list of tickets to create
    2. Iterates through each ticket and creates it in JIRA
    3. Collects results (success/failure) for each ticket
    4. Continues processing even if individual tickets fail
    5. Returns detailed results for all tickets
    
    Used for syncing offline tickets to JIRA.
    """
    logger.info("bulk_create_request",
               ticket_count=len(request.tickets))
    
    results: List[SyncResult] = []
    successful = 0
    failed = 0
    
    for ticket_data in request.tickets:
        try:
            logger.info("bulk_create_processing_ticket",
                       local_id=ticket_data.localId,
                       title=ticket_data.title[:50],
                       meeting_id=ticket_data.meetingId)
            
            # Create ticket in JIRA using JiraService with assignment options
            ticket_info = {
                "title": ticket_data.title,
                "description": ticket_data.description
            }
            
            # Add assignment options if provided
            if request.sprintId:
                ticket_info["sprintId"] = request.sprintId
            if request.epicKey:
                ticket_info["epicKey"] = request.epicKey
            if request.versionId:
                ticket_info["versionId"] = request.versionId
            
            created_ticket = scrum_service.jira_service.create_ticket(ticket_info)
            
            # Link ticket to meeting if meetingId is provided
            if ticket_data.meetingId and meeting_indexer:
                try:
                    meeting_indexer.link_ticket_to_meeting(
                        meeting_id=ticket_data.meetingId,
                        ticket={
                            "localId": ticket_data.localId,
                            "jiraId": created_ticket["ticketId"],
                            "title": ticket_data.title
                        }
                    )
                    logger.info("ticket_linked_to_meeting",
                               local_id=ticket_data.localId,
                               jira_id=created_ticket["ticketId"],
                               meeting_id=ticket_data.meetingId)
                except Exception as link_error:
                    logger.warning("ticket_meeting_link_failed",
                                 local_id=ticket_data.localId,
                                 meeting_id=ticket_data.meetingId,
                                 error=str(link_error))
                    # Continue even if linking fails
            
            # Success result
            results.append(SyncResult(
                localId=ticket_data.localId,
                jiraId=created_ticket["ticketId"],
                status="success",
                error=None
            ))
            successful += 1
            
            logger.info("bulk_create_ticket_success",
                       local_id=ticket_data.localId,
                       jira_id=created_ticket["ticketId"])
        
        except requests.exceptions.HTTPError as e:
            # HTTP error from JIRA API
            error_msg = f"JIRA API error: {e.response.status_code} - {e.response.text[:200]}"
            results.append(SyncResult(
                localId=ticket_data.localId,
                jiraId=None,
                status="failed",
                error=error_msg
            ))
            failed += 1
            
            logger.warning("bulk_create_ticket_failed",
                          local_id=ticket_data.localId,
                          error=error_msg)
        
        except Exception as e:
            # Other errors
            error_msg = f"Error creating ticket: {str(e)}"
            results.append(SyncResult(
                localId=ticket_data.localId,
                jiraId=None,
                status="failed",
                error=error_msg
            ))
            failed += 1
            
            logger.error("bulk_create_ticket_error",
                        local_id=ticket_data.localId,
                        error=str(e))
    
    logger.info("bulk_create_complete",
               total=len(request.tickets),
               successful=successful,
               failed=failed)
    
    return BulkSyncResult(
        results=results,
        total=len(request.tickets),
        successful=successful,
        failed=failed
    )

@app.put("/tickets/bulk", response_model=BulkSyncResult)
async def update_tickets_bulk(request: BulkTicketUpdateRequest):
    """
    Update multiple tickets in JIRA in bulk.
    
    This endpoint:
    1. Accepts a list of ticket updates
    2. Iterates through each update and applies it in JIRA
    3. Collects results (success/failure) for each update
    4. Continues processing even if individual updates fail
    5. Returns detailed results for all updates
    
    Used for syncing modified offline tickets to JIRA.
    """
    logger.info("bulk_update_request",
               update_count=len(request.updates))
    
    results: List[SyncResult] = []
    successful = 0
    failed = 0
    
    for update_data in request.updates:
        try:
            logger.info("bulk_update_processing_ticket",
                       local_id=update_data.localId,
                       jira_id=update_data.jiraId,
                       title=update_data.title[:50])
            
            # Update ticket in JIRA using JiraService
            updated_ticket = scrum_service.jira_service.update_ticket(
                ticket_data={
                    "title": update_data.title,
                    "description": update_data.description
                },
                ticket_id=update_data.jiraId
            )
            
            # Success result
            results.append(SyncResult(
                localId=update_data.localId,
                jiraId=updated_ticket["ticketId"],
                status="success",
                error=None
            ))
            successful += 1
            
            logger.info("bulk_update_ticket_success",
                       local_id=update_data.localId,
                       jira_id=update_data.jiraId)
        
        except requests.exceptions.HTTPError as e:
            # HTTP error from JIRA API
            error_msg = f"JIRA API error: {e.response.status_code} - {e.response.text[:200]}"
            results.append(SyncResult(
                localId=update_data.localId,
                jiraId=update_data.jiraId,
                status="failed",
                error=error_msg
            ))
            failed += 1
            
            logger.warning("bulk_update_ticket_failed",
                          local_id=update_data.localId,
                          jira_id=update_data.jiraId,
                          error=error_msg)
        
        except Exception as e:
            # Other errors
            error_msg = f"Error updating ticket: {str(e)}"
            results.append(SyncResult(
                localId=update_data.localId,
                jiraId=update_data.jiraId,
                status="failed",
                error=error_msg
            ))
            failed += 1
            
            logger.error("bulk_update_ticket_error",
                        local_id=update_data.localId,
                        jira_id=update_data.jiraId,
                        error=str(e))
    
    logger.info("bulk_update_complete",
               total=len(request.updates),
               successful=successful,
               failed=failed)
    
    return BulkSyncResult(
        results=results,
        total=len(request.updates),
        successful=successful,
        failed=failed
    )

# Meeting Management Endpoints

@app.get("/meetings/recent", response_model=MeetingsListResponse)
async def get_recent_meetings(limit: int = Query(10, ge=1, le=100)):
    """
    Get recent meetings sorted by date (newest first).
    
    This endpoint:
    1. Retrieves meetings from OpenSearch
    2. Sorts by date (newest first)
    3. Returns simplified meeting items with ticket counts
    
    Args:
        limit: Maximum number of meetings to return (default: 10, max: 100)
    
    Returns:
        List of recent meetings with metadata
    """
    logger.info("meetings_recent_request", limit=limit)
    
    try:
        # Check if meeting_indexer is initialized
        if meeting_indexer is None:
            logger.error("meeting_indexer_not_initialized")
            raise HTTPException(
                status_code=503,
                detail="Meeting indexer not initialized. Please restart the server."
            )
        
        # Search all meetings, sorted by date
        search_body = {
            "query": {"match_all": {}},
            "size": limit,
            "sort": [{"date": "desc"}]
        }
        
        result = scrum_service.opensearch_client.search(
            index=meeting_indexer.index_name,
            body=search_body
        )
        
        meetings = []
        for hit in result["hits"]["hits"]:
            source = hit["_source"]
            
            # Count pending tickets (tickets without jiraId)
            pending_count = sum(
                1 for ticket in source.get("tickets", [])
                if not ticket.get("jiraId")
            )
            
            meetings.append(MeetingListItem(
                id=source["id"],
                date=source["date"],
                filename=source["filename"],
                summary=source["summary"][:200] + "..." if len(source["summary"]) > 200 else source["summary"],
                participants=source.get("participants", []),
                topics=source.get("topics", []),
                ticket_count=len(source.get("tickets", [])),
                pending_ticket_count=pending_count
            ))
        
        total = result["hits"]["total"]["value"]
        
        logger.info("meetings_recent_success",
                   meetings_count=len(meetings),
                   total=total)
        
        return MeetingsListResponse(
            meetings=meetings,
            total=total
        )
    
    except Exception as e:
        logger.error("meetings_recent_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve meetings: {str(e)}"
        )

@app.get("/meetings/{meeting_id}", response_model=Meeting)
async def get_meeting(meeting_id: str):
    """
    Get detailed information about a specific meeting.
    
    This endpoint:
    1. Retrieves meeting document from OpenSearch by ID
    2. Returns full meeting details including transcript and tickets
    
    Args:
        meeting_id: Meeting document ID
    
    Returns:
        Full meeting document with all details
    """
    logger.info("meeting_get_request", meeting_id=meeting_id)
    
    try:
        meeting_data = meeting_indexer.get_meeting(meeting_id)
        
        if not meeting_data:
            logger.warning("meeting_not_found", meeting_id=meeting_id)
            raise HTTPException(
                status_code=404,
                detail=f"Meeting not found: {meeting_id}"
            )
        
        # Convert to Meeting model
        meeting = Meeting(
            id=meeting_data["id"],
            date=meeting_data["date"],
            filename=meeting_data["filename"],
            summary=meeting_data["summary"],
            participants=meeting_data.get("participants", []),
            topics=meeting_data.get("topics", []),
            full_text=meeting_data["full_text"],
            tickets=[
                MeetingTicketReference(**ticket)
                for ticket in meeting_data.get("tickets", [])
            ],
            indexed_at=meeting_data["indexed_at"]
        )
        
        logger.info("meeting_get_success", meeting_id=meeting_id)
        return meeting
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("meeting_get_error",
                    meeting_id=meeting_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to retrieve meeting: {str(e)}"
        )

@app.post("/meetings/index", response_model=MeetingIndexResponse)
async def index_meeting(request: MeetingIndexRequest):
    """
    Index a new meeting transcript in OpenSearch.
    
    This endpoint:
    1. Accepts transcript filename and text
    2. Generates AI summary using chat agent
    3. Extracts metadata (participants, topics)
    4. Indexes in OpenSearch
    5. Returns meeting ID
    
    Args:
        request: Meeting index request with filename and transcript text
    
    Returns:
        Meeting ID and success message
    """
    logger.info("meeting_index_request", filename=request.filename)
    
    try:
        # Index the meeting
        meeting_id = await meeting_indexer.index_meeting(
            transcript_file=request.filename,
            transcript_text=request.transcript_text
        )
        
        logger.info("meeting_index_success",
                   meeting_id=meeting_id,
                   filename=request.filename)
        
        return MeetingIndexResponse(
            meeting_id=meeting_id,
            message=f"Meeting indexed successfully: {meeting_id}"
        )
    
    except Exception as e:
        logger.error("meeting_index_error",
                    filename=request.filename,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to index meeting: {str(e)}"
        )

@app.post("/meetings/{meeting_id}/tickets")
async def link_ticket_to_meeting(meeting_id: str, request: LinkTicketRequest):
    """
    Link a ticket to a meeting.
    
    This endpoint:
    1. Retrieves the meeting document
    2. Adds ticket reference to the meeting's tickets list
    3. Updates the meeting document in OpenSearch
    
    Args:
        meeting_id: Meeting document ID
        request: Ticket reference to link
    
    Returns:
        Success message
    """
    logger.info("meeting_link_ticket_request",
               meeting_id=meeting_id,
               ticket_local_id=request.ticket.localId,
               ticket_jira_id=request.ticket.jiraId)
    
    try:
        # Get existing meeting
        meeting_data = meeting_indexer.get_meeting(meeting_id)
        
        if not meeting_data:
            logger.warning("meeting_not_found", meeting_id=meeting_id)
            raise HTTPException(
                status_code=404,
                detail=f"Meeting not found: {meeting_id}"
            )
        
        # Add ticket to meeting's tickets list
        tickets = meeting_data.get("tickets", [])
        
        # Check if ticket already linked (by localId or jiraId)
        ticket_exists = any(
            (t.get("localId") == request.ticket.localId and request.ticket.localId) or
            (t.get("jiraId") == request.ticket.jiraId and request.ticket.jiraId)
            for t in tickets
        )
        
        if not ticket_exists:
            tickets.append({
                "localId": request.ticket.localId,
                "jiraId": request.ticket.jiraId,
                "title": request.ticket.title
            })
            
            # Update meeting document
            meeting_data["tickets"] = tickets
            
            scrum_service.opensearch_client.index(
                index=meeting_indexer.index_name,
                id=meeting_id,
                body=meeting_data
            )
            
            logger.info("meeting_link_ticket_success",
                       meeting_id=meeting_id,
                       ticket_local_id=request.ticket.localId,
                       ticket_jira_id=request.ticket.jiraId)
            
            return JSONResponse(
                status_code=200,
                content={
                    "message": "Ticket linked to meeting successfully",
                    "meeting_id": meeting_id,
                    "ticket_count": len(tickets)
                }
            )
        else:
            logger.info("meeting_link_ticket_already_exists",
                       meeting_id=meeting_id,
                       ticket_local_id=request.ticket.localId,
                       ticket_jira_id=request.ticket.jiraId)
            
            return JSONResponse(
                status_code=200,
                content={
                    "message": "Ticket already linked to meeting",
                    "meeting_id": meeting_id,
                    "ticket_count": len(tickets)
                }
            )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("meeting_link_ticket_error",
                    meeting_id=meeting_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to link ticket to meeting: {str(e)}"
        )

@app.delete("/meetings/bulk", response_model=BulkMeetingDeletionResult)
async def bulk_delete_meetings(request: BulkMeetingDeletionRequest):
    """
    Delete multiple meetings in batch.
    
    This endpoint:
    1. Accepts a list of meeting IDs to delete
    2. For each meeting, optionally deletes associated tickets
    3. Deletes meetings from OpenSearch
    4. Returns summary of deleted meetings and tickets
    5. Handles partial failures gracefully
    
    Args:
        request: Bulk deletion request with meeting IDs and delete_tickets flag
    
    Returns:
        Bulk deletion result with success/failure details
    """
    logger.info("meeting_bulk_delete_request",
               meeting_count=len(request.meeting_ids),
               delete_tickets=request.delete_tickets)
    
    try:
        deleted_summaries = []
        failed_deletions = []
        
        for meeting_id in request.meeting_ids:
            try:
                # Get meeting to retrieve ticket list
                meeting_data = meeting_indexer.get_meeting(meeting_id)
                
                if not meeting_data:
                    logger.warning("meeting_not_found_in_bulk_delete",
                                 meeting_id=meeting_id)
                    failed_deletions.append({
                        "meeting_id": meeting_id,
                        "error": "Meeting not found"
                    })
                    continue
                
                # Track deleted tickets
                deleted_ticket_ids = []
                
                # Optionally collect ticket IDs for deletion
                if request.delete_tickets:
                    tickets = meeting_data.get("tickets", [])
                    for ticket in tickets:
                        ticket_id = ticket.get("jiraId") or ticket.get("localId")
                        if ticket_id:
                            deleted_ticket_ids.append(ticket_id)
                
                # Delete meeting from OpenSearch
                success = meeting_indexer.delete_meeting(meeting_id)
                
                if success:
                    deleted_summaries.append(
                        MeetingDeletionSummary(
                            meeting_id=meeting_id,
                            tickets_deleted=len(deleted_ticket_ids),
                            ticket_ids=deleted_ticket_ids
                        )
                    )
                    logger.info("meeting_deleted_in_bulk",
                               meeting_id=meeting_id,
                               tickets_deleted=len(deleted_ticket_ids))
                else:
                    failed_deletions.append({
                        "meeting_id": meeting_id,
                        "error": "Deletion failed"
                    })
                    logger.error("meeting_deletion_failed_in_bulk",
                               meeting_id=meeting_id)
                
            except Exception as e:
                logger.error("meeting_bulk_delete_item_error",
                           meeting_id=meeting_id,
                           error=str(e),
                           exc_info=True)
                failed_deletions.append({
                    "meeting_id": meeting_id,
                    "error": str(e)
                })
        
        result = BulkMeetingDeletionResult(
            deleted=deleted_summaries,
            failed=failed_deletions,
            total=len(request.meeting_ids),
            successful=len(deleted_summaries),
            failed_count=len(failed_deletions)
        )
        
        logger.info("meeting_bulk_delete_complete",
                   total=result.total,
                   successful=result.successful,
                   failed=result.failed_count)
        
        return result
    
    except Exception as e:
        logger.error("meeting_bulk_delete_error",
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to bulk delete meetings: {str(e)}"
        )

@app.delete("/meetings/{meeting_id}", response_model=MeetingDeletionSummary)
async def delete_meeting(
    meeting_id: str,
    delete_tickets: bool = Query(False, description="Whether to delete associated tickets")
):
    """
    Delete a meeting from OpenSearch.
    
    This endpoint:
    1. Retrieves the meeting document
    2. Optionally deletes associated local tickets
    3. Deletes the meeting document from OpenSearch
    4. Returns deletion summary
    
    Args:
        meeting_id: Meeting document ID to delete
        delete_tickets: Whether to delete associated tickets (default: False)
    
    Returns:
        Deletion summary with meeting ID and deleted ticket count
    """
    logger.info("meeting_delete_request",
               meeting_id=meeting_id,
               delete_tickets=delete_tickets)
    
    try:
        # Get meeting to retrieve ticket list
        meeting_data = meeting_indexer.get_meeting(meeting_id)
        
        if not meeting_data:
            logger.warning("meeting_not_found_for_deletion", meeting_id=meeting_id)
            raise HTTPException(
                status_code=404,
                detail=f"Meeting not found: {meeting_id}"
            )
        
        # Track deleted tickets
        deleted_ticket_ids = []
        
        # Optionally delete associated tickets
        if delete_tickets:
            tickets = meeting_data.get("tickets", [])
            for ticket in tickets:
                # Note: This only tracks ticket IDs. Actual deletion from local storage
                # should be handled by the frontend's LocalStorageService
                ticket_id = ticket.get("jiraId") or ticket.get("localId")
                if ticket_id:
                    deleted_ticket_ids.append(ticket_id)
            
            logger.info("meeting_tickets_marked_for_deletion",
                       meeting_id=meeting_id,
                       ticket_count=len(deleted_ticket_ids))
        
        # Delete meeting from OpenSearch
        success = meeting_indexer.delete_meeting(meeting_id)
        
        if not success:
            logger.error("meeting_deletion_failed", meeting_id=meeting_id)
            raise HTTPException(
                status_code=500,
                detail=f"Failed to delete meeting: {meeting_id}"
            )
        
        logger.info("meeting_deleted_successfully",
                   meeting_id=meeting_id,
                   tickets_deleted=len(deleted_ticket_ids))
        
        return MeetingDeletionSummary(
            meeting_id=meeting_id,
            tickets_deleted=len(deleted_ticket_ids),
            ticket_ids=deleted_ticket_ids
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("meeting_delete_error",
                    meeting_id=meeting_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete meeting: {str(e)}"
        )

@app.delete("/meetings/{meeting_id}/tickets/{ticket_id}")
async def delete_ticket_from_meeting(
    meeting_id: str,
    ticket_id: str,
    delete_from_storage: bool = Query(True, description="Whether to delete from local storage")
):
    """
    Remove a ticket reference from a meeting document.
    
    This endpoint:
    1. Retrieves the meeting document
    2. Removes the ticket reference from the meeting's tickets list
    3. Updates the meeting document in OpenSearch
    4. Returns success message
    
    Note: The delete_from_storage parameter is informational for the frontend.
    Actual deletion from local storage should be handled by the frontend's LocalStorageService.
    
    Args:
        meeting_id: Meeting document ID
        ticket_id: Ticket ID to remove (can be localId or jiraId)
        delete_from_storage: Whether to delete from local storage (default: True)
    
    Returns:
        Success message with updated ticket count
    """
    logger.info("meeting_ticket_delete_request",
               meeting_id=meeting_id,
               ticket_id=ticket_id,
               delete_from_storage=delete_from_storage)
    
    try:
        # Remove ticket from meeting
        success = meeting_indexer.remove_ticket_from_meeting(meeting_id, ticket_id)
        
        if not success:
            # Check if meeting exists
            meeting_data = meeting_indexer.get_meeting(meeting_id)
            if not meeting_data:
                logger.warning("meeting_not_found_for_ticket_deletion",
                             meeting_id=meeting_id)
                raise HTTPException(
                    status_code=404,
                    detail=f"Meeting not found: {meeting_id}"
                )
            else:
                logger.warning("ticket_not_found_in_meeting",
                             meeting_id=meeting_id,
                             ticket_id=ticket_id)
                raise HTTPException(
                    status_code=404,
                    detail=f"Ticket not found in meeting: {ticket_id}"
                )
        
        # Get updated meeting to return ticket count
        updated_meeting = meeting_indexer.get_meeting(meeting_id)
        ticket_count = len(updated_meeting.get("tickets", [])) if updated_meeting else 0
        
        logger.info("meeting_ticket_deleted_successfully",
                   meeting_id=meeting_id,
                   ticket_id=ticket_id,
                   remaining_tickets=ticket_count)
        
        return JSONResponse(
            status_code=200,
            content={
                "message": "Ticket removed from meeting successfully",
                "meeting_id": meeting_id,
                "ticket_id": ticket_id,
                "ticket_count": ticket_count,
                "delete_from_storage": delete_from_storage
            }
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("meeting_ticket_delete_error",
                    meeting_id=meeting_id,
                    ticket_id=ticket_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete ticket from meeting: {str(e)}"
        )



# Local Ticket Management Endpoints

@app.post("/local-tickets", response_model=TicketDetail)
async def create_local_ticket(
    title: str = Form(...),
    description: str = Form(...),
    meeting_id: Optional[str] = Form(None)
):
    """
    Create a local ticket (pending Jira sync) in OpenSearch.
    
    This endpoint creates a ticket in the backend's OpenSearch storage,
    allowing full CRUD operations via API and chat agent.
    """
    logger.info("local_ticket_create_request",
               title=title[:50],
               meeting_id=meeting_id)
    
    try:
        ticket = local_ticket_storage.create_ticket(
            title=title,
            description=description,
            meeting_id=meeting_id
        )
        
        logger.info("local_ticket_created",
                   local_id=ticket["local_id"],
                   title=title[:50])
        
        return TicketDetail(
            ticketId=ticket["local_id"],
            title=ticket["title"],
            description=ticket["description"]
        )
    
    except Exception as e:
        logger.error("local_ticket_create_error",
                    title=title[:50],
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to create local ticket: {str(e)}"
        )


@app.get("/local-tickets", response_model=TicketsResponse)
async def list_local_tickets(
    status: Optional[str] = Query(None),
    meeting_id: Optional[str] = Query(None),
    limit: int = Query(100)
):
    """
    List local tickets with optional filters.
    
    Query Parameters:
    - status: Filter by status (pending, synced, failed)
    - meeting_id: Filter by meeting ID
    - limit: Maximum number of results (default: 100)
    """
    logger.info("local_ticket_list_request",
               status=status,
               meeting_id=meeting_id,
               limit=limit)
    
    try:
        tickets = local_ticket_storage.list_tickets(
            status=status,
            meeting_id=meeting_id,
            limit=limit
        )
        
        ticket_details = [
            TicketDetail(
                ticketId=t["local_id"],
                title=t["title"],
                description=t["description"]
            )
            for t in tickets
        ]
        
        logger.info("local_ticket_list_success",
                   count=len(ticket_details))
        
        return TicketsResponse(tickets=ticket_details)
    
    except Exception as e:
        logger.error("local_ticket_list_error",
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list local tickets: {str(e)}"
        )


@app.get("/local-tickets/{local_id}", response_model=TicketDetail)
async def get_local_ticket(local_id: str):
    """
    Get a specific local ticket by ID.
    """
    logger.info("local_ticket_get_request", local_id=local_id)
    
    try:
        ticket = local_ticket_storage.get_ticket(local_id)
        
        if not ticket:
            logger.warning("local_ticket_not_found", local_id=local_id)
            raise HTTPException(
                status_code=404,
                detail=f"Local ticket {local_id} not found"
            )
        
        logger.info("local_ticket_get_success", local_id=local_id)
        
        return TicketDetail(
            ticketId=ticket["local_id"],
            title=ticket["title"],
            description=ticket["description"]
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("local_ticket_get_error",
                    local_id=local_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get local ticket: {str(e)}"
        )


@app.put("/local-tickets/{local_id}", response_model=TicketDetail)
async def update_local_ticket(
    local_id: str,
    title: Optional[str] = Form(None),
    description: Optional[str] = Form(None)
):
    """
    Update a local ticket.
    """
    logger.info("local_ticket_update_request",
               local_id=local_id,
               has_title=title is not None,
               has_description=description is not None)
    
    try:
        success = local_ticket_storage.update_ticket(
            local_id=local_id,
            title=title,
            description=description
        )
        
        if not success:
            logger.warning("local_ticket_update_not_found", local_id=local_id)
            raise HTTPException(
                status_code=404,
                detail=f"Local ticket {local_id} not found"
            )
        
        # Get updated ticket
        ticket = local_ticket_storage.get_ticket(local_id)
        
        logger.info("local_ticket_updated", local_id=local_id)
        
        return TicketDetail(
            ticketId=ticket["local_id"],
            title=ticket["title"],
            description=ticket["description"]
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("local_ticket_update_error",
                    local_id=local_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to update local ticket: {str(e)}"
        )


@app.delete("/local-tickets/{local_id}")
async def delete_local_ticket(local_id: str):
    """
    Delete a local ticket.
    """
    logger.info("local_ticket_delete_request", local_id=local_id)
    
    try:
        success = local_ticket_storage.delete_ticket(local_id)
        
        if not success:
            logger.warning("local_ticket_delete_not_found", local_id=local_id)
            raise HTTPException(
                status_code=404,
                detail=f"Local ticket {local_id} not found"
            )
        
        logger.info("local_ticket_deleted", local_id=local_id)
        
        return JSONResponse(
            status_code=200,
            content={"message": f"Local ticket {local_id} deleted successfully"}
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error("local_ticket_delete_error",
                    local_id=local_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete local ticket: {str(e)}"
        )


@app.post("/local-tickets/{local_id}/sync")
async def sync_local_ticket(local_id: str):
    """
    Sync a local ticket to Jira.
    """
    logger.info("local_ticket_sync_request", local_id=local_id)
    
    try:
        result = local_ticket_storage.sync_to_jira(
            local_id=local_id,
            jira_service=scrum_service.jira_service
        )
        
        logger.info("local_ticket_sync_complete",
                   local_id=local_id,
                   status=result["status"])
        
        return JSONResponse(
            status_code=200 if result["status"] == "success" else 500,
            content=result
        )
    
    except Exception as e:
        logger.error("local_ticket_sync_error",
                    local_id=local_id,
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to sync local ticket: {str(e)}"
        )


@app.post("/local-tickets/sync-all")
async def sync_all_local_tickets():
    """
    Sync all pending local tickets to Jira.
    """
    logger.info("local_ticket_sync_all_request")
    
    try:
        result = local_ticket_storage.bulk_sync_to_jira(
            jira_service=scrum_service.jira_service,
            status_filter="pending"
        )
        
        logger.info("local_ticket_sync_all_complete",
                   total=result["total"],
                   successful=result["successful"],
                   failed=result["failed"])
        
        return JSONResponse(
            status_code=200,
            content=result
        )
    
    except Exception as e:
        logger.error("local_ticket_sync_all_error",
                    error=str(e),
                    exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to sync all local tickets: {str(e)}"
        )


# Transcript and Ticket ID List Endpoints for Search UX

@app.get("/transcripts/list")
async def list_transcript_ids():
    """
    List all indexed transcript IDs (source files).
    
    Returns a list of transcript IDs that can be used for searching.
    Useful for UI to display available transcripts and enable quick search.
    """
    logger.info("transcript_list_request")
    
    try:
        # Query OpenSearch for unique source_file values
        agg_query = {
            "size": 0,
            "aggs": {
                "unique_transcripts": {
                    "terms": {
                        "field": "source_file",
                        "size": 1000
                    }
                }
            }
        }
        
        response = scrum_service.opensearch_client.search(
            index=scrum_service.index_name,
            body=agg_query
        )
        
        # Extract unique transcript IDs
        buckets = response.get("aggregations", {}).get("unique_transcripts", {}).get("buckets", [])
        transcript_ids = [bucket["key"] for bucket in buckets]
        
        logger.info("transcript_list_success", count=len(transcript_ids))
        
        return JSONResponse(
            status_code=200,
            content={
                "transcripts": transcript_ids,
                "count": len(transcript_ids)
            }
        )
    
    except Exception as e:
        logger.error("transcript_list_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list transcripts: {str(e)}"
        )


@app.get("/tickets/ids")
async def list_ticket_ids():
    """
    List all ticket IDs (both Jira and local).
    
    Returns a list of ticket IDs that can be used for searching.
    Useful for UI to display available tickets and enable quick search.
    """
    logger.info("ticket_ids_list_request")
    
    try:
        ticket_ids = []
        
        # Get Jira tickets
        try:
            jira_tickets = scrum_service.jira_service.get_tickets()
            ticket_ids.extend([t["ticketId"] for t in jira_tickets if t.get("ticketId")])
        except Exception as jira_error:
            logger.warning("ticket_ids_jira_failed", error=str(jira_error))
        
        # Get local tickets
        try:
            local_tickets = local_ticket_storage.list_tickets(limit=1000)
            ticket_ids.extend([t["local_id"] for t in local_tickets])
        except Exception as local_error:
            logger.warning("ticket_ids_local_failed", error=str(local_error))
        
        logger.info("ticket_ids_list_success", count=len(ticket_ids))
        
        return JSONResponse(
            status_code=200,
            content={
                "ticketIds": ticket_ids,
                "count": len(ticket_ids)
            }
        )
    
    except Exception as e:
        logger.error("ticket_ids_list_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to list ticket IDs: {str(e)}"
        )


# ============================================================================
# Credentials Management Endpoints
# ============================================================================

@app.post("/credentials", response_model=CredentialValidationResult)
async def save_credentials(request: JiraCredentialsRequest):
    """
    Save and validate JIRA credentials.
    
    Stores credentials securely and validates them against JIRA API.
    """
    logger.info("credentials_save_request", base_url=request.baseUrl, email=request.email)
    
    try:
        # Save credentials using CredentialManager
        credential_manager.save_credentials(
            base_url=request.baseUrl,
            email=request.email,
            api_token=request.apiToken,
            project_key=request.projectKey
        )
        
        logger.info("credentials_saved", base_url=request.baseUrl)
        
        # Test the credentials
        try:
            # Atlassian Cloud requires Basic auth: base64(email:api_token)
            import base64 as _b64
            _tok = _b64.b64encode(f"{request.email}:{request.apiToken}".encode()).decode()
            headers = {
                "Accept": "application/json",
                "Authorization": f"Basic {_tok}"
            }
            response = requests.get(
                f"{request.baseUrl}/rest/api/2/myself",
                headers=headers,
                timeout=10
            )
            response.raise_for_status()
            
            user_data = response.json()
            logger.info("credentials_validated", 
                       email=request.email,
                       jira_user=user_data.get("displayName"))
            
            return CredentialValidationResult(
                is_valid=True,
                jira_user=user_data.get("displayName")
            )
        
        except requests.exceptions.RequestException as e:
            logger.error("credentials_validation_failed", error=str(e))
            # Credentials saved but validation failed
            return CredentialValidationResult(
                is_valid=False,
                error_message=f"Credentials saved but validation failed: {str(e)}"
            )
    
    except Exception as e:
        logger.error("credentials_save_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save credentials: {str(e)}"
        )


@app.get("/credentials/status", response_model=CredentialStatusResponse)
async def get_credentials_status():
    """
    Get the status of stored credentials.
    
    Returns whether credentials are configured and their source (stored or environment).
    Does not return sensitive information like API tokens.
    """
    logger.info("credentials_status_request")
    
    try:
        # Check if credentials are available
        credentials = credential_manager.get_active_credentials()
        
        if credentials:
            logger.info("credentials_status_found", source=credentials.get("source", "stored"))
            return CredentialStatusResponse(
                isConfigured=True,
                source=credentials.get("source", "stored"),
                baseUrl=credentials.get("base_url"),
                email=credentials.get("email")
            )
        else:
            logger.info("credentials_status_not_found")
            return CredentialStatusResponse(
                isConfigured=False
            )
    
    except Exception as e:
        logger.error("credentials_status_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to get credentials status: {str(e)}"
        )


@app.post("/credentials/validate", response_model=CredentialValidationResult)
async def validate_credentials(request: JiraCredentialsRequest):
    """
    Validate JIRA credentials without saving them.
    
    Tests credentials against JIRA API to verify they work.
    Use this for "Test Connection" functionality.
    """
    logger.info("credentials_validate_request", base_url=request.baseUrl, email=request.email)
    
    try:
        # Atlassian Cloud requires Basic auth: base64(email:api_token)
        import base64 as _b64
        _token = _b64.b64encode(f"{request.email}:{request.apiToken}".encode()).decode()
        headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {_token}"
        }
        response = requests.get(
            f"{request.baseUrl}/rest/api/2/myself",
            headers=headers,
            timeout=10
        )
        response.raise_for_status()
        
        user_data = response.json()
        logger.info("credentials_validate_success", 
                   email=request.email,
                   jira_user=user_data.get("displayName"))
        
        return CredentialValidationResult(
            is_valid=True,
            jira_user=user_data.get("displayName")
        )
    
    except requests.exceptions.RequestException as e:
        logger.error("credentials_validate_failed", error=str(e))
        return CredentialValidationResult(
            is_valid=False,
            error_message=f"Connection failed: {str(e)}"
        )
    
    except Exception as e:
        logger.error("credentials_validate_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to validate credentials: {str(e)}"
        )


@app.post("/credentials/test")
async def test_credentials():
    """
    Test the currently SAVED credentials by making a simple JIRA API call.
    
    Returns whether the connection is successful.
    Use this to test already-saved credentials.
    Used by ConnectivityService for periodic checks.
    
    Returns 200 OK with isConnected=false when no credentials configured (not an error).
    """
    logger.info("credentials_test_request")
    
    try:
        # Get active credentials
        credentials = credential_manager.get_active_credentials()
        
        if not credentials:
            logger.info("credentials_test_no_credentials")
            # Return 200 with isConnected=false instead of 400 error
            # This is expected when credentials haven't been configured yet
            return JSONResponse(
                status_code=200,
                content={
                    "isConnected": False,
                    "message": "No credentials configured"
                }
            )
        
        # Atlassian Cloud requires Basic auth: base64(email:api_token)
        import base64 as _b64
        _tok = _b64.b64encode(f"{credentials['email']}:{credentials['api_token']}".encode()).decode()
        headers = {
            "Accept": "application/json",
            "Authorization": f"Basic {_tok}"
        }
        
        response = requests.get(
            f"{credentials['base_url']}/rest/api/2/myself",
            headers=headers,
            timeout=10
        )
        response.raise_for_status()
        
        user_data = response.json()
        logger.info("credentials_test_success", 
                   jira_user=user_data.get("displayName"))
        
        return JSONResponse(
            status_code=200,
            content={
                "isConnected": True,
                "message": f"Successfully connected to JIRA as {user_data.get('displayName')}"
            }
        )
    
    except requests.exceptions.RequestException as e:
        logger.error("credentials_test_failed", error=str(e))
        return JSONResponse(
            status_code=200,
            content={
                "isConnected": False,
                "message": f"Connection failed: {str(e)}"
            }
        )
    
    except Exception as e:
        logger.error("credentials_test_error", error=str(e), exc_info=True)
        return JSONResponse(
            status_code=200,
            content={
                "isConnected": False,
                "message": f"Error testing credentials: {str(e)}"
            }
        )


@app.delete("/credentials")
async def delete_credentials():
    """
    Delete stored credentials.
    
    Removes credentials from encrypted storage.
    """
    logger.info("credentials_delete_request")
    
    try:
        credential_manager.clear_credentials()
        logger.info("credentials_deleted")
        
        return JSONResponse(
            status_code=200,
            content={"message": "Credentials deleted successfully"}
        )
    
    except Exception as e:
        logger.error("credentials_delete_error", error=str(e), exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to delete credentials: {str(e)}"
        )
        
# Mount MCP server at /mcp using HTTP transport
app.mount("/", mcp_app)
