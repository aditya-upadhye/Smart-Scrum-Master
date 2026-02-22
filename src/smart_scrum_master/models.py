from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any
from datetime import datetime

class TicketsSearchRequest(BaseModel):
    sprintIds: Optional[List[str]] = None
    ticketIds: Optional[List[str]] = None
    epicKeys: Optional[List[str]] = None
    versionIds: Optional[List[str]] = None
    transIds: Optional[List[str]] = None
    backlog: Optional[bool] = None
    includeAssignments: Optional[bool] = False

class TranscriptRequest(BaseModel):
    texts: List[str]

class TranscriptResponseStatus(BaseModel):
    transId: str
    status: str

class TranscriptResponseSummary(BaseModel):
    transId: str
    summary: str

class TranscriptResponse(BaseModel):
    statuses: List[TranscriptResponseStatus]
    summaries: List[TranscriptResponseSummary]
    meetingIds: Optional[List[str]] = []  # Meeting IDs from OpenSearch indexing

class TicketsCreateRequest(BaseModel):
    topics: List[str]
    transIds: List[str]  # New field
    epicKey: Optional[str] = None  # Optional epic to assign tickets to
    sprintId: Optional[str] = None  # Optional sprint to assign tickets to
    toBacklog: Optional[bool] = None  # Optional flag to send to backlog

class TicketsUpdateRequest(BaseModel):
    ticketIds: List[str]
    transIds: List[str]  # New field

class AssignedSprint(BaseModel):
    """Sprint assignment information."""
    sprintId: str = Field(alias="sprintId")
    sprintName: str = Field(alias="sprintName")
    model_config = {"populate_by_name": True}

class AssignedVersion(BaseModel):
    """Version assignment information."""
    versionId: str = Field(alias="versionId")
    versionName: str = Field(alias="versionName")
    model_config = {"populate_by_name": True}

class TicketDetail(BaseModel):
    ticketId: Optional[str] = Field(default="")
    title: Optional[str] = Field(default="") # allows summary to be treated as title
    description: Optional[str] = Field(default="")
    metadata: Optional[Dict[str, Any]] = Field(default=None)  # Store transIds, topics, etc.
    assignedSprint: Optional[AssignedSprint] = Field(default=None, alias="assignedSprint")
    assignedEpic: Optional[str] = Field(default=None, alias="assignedEpic")
    assignedVersions: Optional[List[AssignedVersion]] = Field(default=[], alias="assignedVersions")
    jiraUrl: Optional[str] = Field(default=None, alias="jiraUrl")  # Direct link to JIRA ticket
    assignee: Optional[str] = Field(default=None)  # Ticket assignee display name
    model_config = {"populate_by_name": True}

class TicketsResponse(BaseModel):
    tickets: List[TicketDetail]

class TopicsRequest(BaseModel):
    transIds: List[str]

class TopicsResponse(BaseModel):
    topics: List[str]

class SprintsResponseItem(BaseModel):
    boardId: str
    sprintId: str
    sprintName: str
    sprintState: str

class SprintsResponse(BaseModel):
    sprints: List[SprintsResponseItem]

class LlmTicketResponse(BaseModel):
    title: str
    description: str

class LlmSummaryResponse(BaseModel):
    title: str
    description: str
    tickets_discussed: List[str]
    topics_discussed: List[str]
    full_summary: str

class LlmChunkResponse(BaseModel):
    ticket_ids: List[str]
    one_word_description: str

# Preview Models
class TicketPreviewRequest(BaseModel):
    """
    Request model for ticket creation preview.
    
    Attributes:
        topics: List of topics/contexts for ticket creation
        transIds: List of transcript IDs to use for context retrieval
        epicKey: Optional epic to assign tickets to
        sprintId: Optional sprint to assign tickets to
        toBacklog: Optional flag to send to backlog
    """
    topics: List[str]
    transIds: List[str]
    epicKey: Optional[str] = None
    sprintId: Optional[str] = None
    toBacklog: Optional[bool] = None

class TicketUpdatePreviewRequest(BaseModel):
    """
    Request model for ticket update preview.
    
    Attributes:
        ticketIds: List of JIRA ticket IDs to preview updates for
        transIds: List of transcript IDs to use for context retrieval
    """
    ticketIds: List[str]
    transIds: List[str]

# Search Models
class TranscriptSearchRequest(BaseModel):
    """
    Request model for transcript search with multiple filter criteria.
    
    Attributes:
        query: Optional semantic search query string
        transIds: Optional list of transcript IDs to filter by
        ticketIds: Optional list of ticket IDs to filter by
        dateFrom: Optional start date for filtering (ISO format)
        dateTo: Optional end date for filtering (ISO format)
        size: Maximum number of results to return (default: 10, max: 100)
        useHybrid: Whether to use hybrid search (semantic + keyword) (default: False)
    """
    query: Optional[str] = None
    transIds: Optional[List[str]] = None
    ticketIds: Optional[List[str]] = None
    dateFrom: Optional[str] = None
    dateTo: Optional[str] = None
    size: Optional[int] = 10
    useHybrid: Optional[bool] = False

class SearchHit(BaseModel):
    """
    Single search result from transcript search.
    
    Attributes:
        transId: Transcript identifier (source file name)
        chunkText: Text content of the matching chunk
        score: Relevance score (higher is more relevant)
        ticketIds: List of ticket IDs associated with this chunk
        metadata: Additional metadata (source_file, chunk_index, timestamp, etc.)
    """
    transId: str
    chunkText: str
    score: float
    ticketIds: List[str]
    metadata: Dict[str, Any]

class TranscriptSearchResponse(BaseModel):
    """
    Response model for transcript search.
    
    Attributes:
        hits: List of search results
        total: Total number of matching documents
        query: Original search query string
    """
    hits: List[SearchHit]
    total: int
    query: str

# Chat Models
class ChatMessage(BaseModel):
    """
    Single chat message in conversation history.
    
    Attributes:
        role: Message role ("user" or "agent")
        content: Message text content
        timestamp: ISO format timestamp of the message
        citations: Optional list of citations (transcript IDs or ticket IDs)
        action: Optional action taken (create_ticket, update_ticket, etc.)
    """
    role: str  # "user" or "agent"
    content: str
    timestamp: str
    citations: Optional[List[str]] = None
    action: Optional[str] = None

class ChatRequest(BaseModel):
    """
    Request model for chat endpoint.
    
    Attributes:
        message: User's message text
        sessionId: Session identifier for conversation context
        stream: Optional flag for streaming responses (default: False)
        selectedTranscripts: Optional list of transcript IDs to use for context
    """
    message: str
    sessionId: str
    stream: Optional[bool] = False
    selectedTranscripts: Optional[List[str]] = None

class ChatResponse(BaseModel):
    """
    Response model from chat endpoint.
    
    Attributes:
        response: Agent's response text
        sessionId: Session identifier
        citations: List of citations (transcript IDs or ticket IDs)
        action: Optional action taken (none, create_ticket, update_ticket, query)
        actionResult: Optional result of action execution (ticket details, error info, etc.)
    """
    response: str
    sessionId: str
    citations: List[str]
    action: Optional[str] = None
    actionResult: Optional[Dict[str, Any]] = None

class ChatHistoryRequest(BaseModel):
    """
    Request model for retrieving chat history.
    
    Attributes:
        sessionId: Session identifier
        limit: Optional maximum number of messages to return (default: 50)
    """
    sessionId: str
    limit: Optional[int] = 50

class ChatHistoryResponse(BaseModel):
    """
    Response model with chat conversation history.
    
    Attributes:
        sessionId: Session identifier
        messages: List of chat messages in chronological order
        totalMessages: Total number of messages in the session
    """
    sessionId: str
    messages: List[ChatMessage]
    totalMessages: int

# Credential Management Models
class StoredCredentials(BaseModel):
    """
    Encrypted credentials stored on backend.
    
    Attributes:
        base_url: JIRA base URL
        email: User email address
        encrypted_token: Encrypted API token
        project_key: Default JIRA project key
        created_at: Timestamp when credentials were created
        updated_at: Timestamp when credentials were last updated
    """
    base_url: str
    email: str
    encrypted_token: str
    project_key: str
    created_at: datetime
    updated_at: datetime

class CredentialValidationResult(BaseModel):
    """
    Result of credential validation.
    
    Attributes:
        is_valid: Whether credentials are valid
        error_message: Error message if validation failed
        jira_user: JIRA user email/name if validation succeeded
        available_projects: List of available project keys
    """
    is_valid: bool = Field(alias="isValid")
    error_message: Optional[str] = Field(default=None, alias="errorMessage")
    jira_user: Optional[str] = Field(default=None, alias="jiraUser")
    available_projects: List[str] = Field(default=[], alias="availableProjects")
    
    model_config = {"populate_by_name": True}

class JiraCredentialsRequest(BaseModel):
    """
    Request model for saving JIRA credentials.
    
    Attributes:
        baseUrl: JIRA base URL
        email: User email address
        apiToken: JIRA API token
        projectKey: Default JIRA project key
    """
    baseUrl: str
    email: str
    apiToken: str
    projectKey: str

class CredentialStatusResponse(BaseModel):
    """
    Response model for credential status endpoint.
    
    Attributes:
        isConfigured: Whether credentials are configured
        source: Source of credentials ("stored" or "environment")
        baseUrl: JIRA base URL (non-sensitive)
        email: User email (non-sensitive)
    """
    isConfigured: bool
    source: Optional[str] = None  # "stored" or "environment"
    baseUrl: Optional[str] = None
    email: Optional[str] = None

# Bulk Ticket Operation Models
class TicketCreateData(BaseModel):
    """
    Data for creating a single ticket in bulk operations.
    
    Attributes:
        localId: Local UUID for tracking the ticket
        title: Ticket title/summary
        description: Ticket description
        meetingId: Optional meeting ID to link the ticket to
        metadata: Additional metadata (transIds, topics, etc.)
    """
    localId: str
    title: str
    description: str
    meetingId: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = {}

class BulkTicketCreateRequest(BaseModel):
    """
    Request for creating multiple tickets in bulk.
    
    Attributes:
        tickets: List of tickets to create
        sprintId: Optional sprint ID to assign tickets to
        epicKey: Optional epic key to link tickets to
        versionId: Optional version ID to assign tickets to
    """
    tickets: List[TicketCreateData]
    sprintId: Optional[int] = None
    epicKey: Optional[str] = None
    versionId: Optional[int] = None

class TicketUpdateData(BaseModel):
    """
    Data for updating a single ticket in bulk operations.
    
    Attributes:
        localId: Local UUID for tracking the ticket
        jiraId: JIRA ticket ID to update
        title: Updated ticket title/summary
        description: Updated ticket description
    """
    localId: str
    jiraId: str
    title: str
    description: str

class BulkTicketUpdateRequest(BaseModel):
    """
    Request for updating multiple tickets in bulk.
    
    Attributes:
        updates: List of ticket updates
    """
    updates: List[TicketUpdateData]

class SyncResult(BaseModel):
    """
    Result of syncing a single ticket.
    
    Attributes:
        localId: Local UUID of the ticket
        jiraId: JIRA ticket ID (null if sync failed)
        status: Sync status ("success" or "failed")
        error: Error message if sync failed
    """
    localId: str
    jiraId: Optional[str] = None
    status: str  # "success" or "failed"
    error: Optional[str] = None

class BulkSyncResult(BaseModel):
    """
    Result of bulk ticket sync operation.
    
    Attributes:
        results: List of individual sync results
        total: Total number of tickets processed
        successful: Number of successful syncs
        failed: Number of failed syncs
    """
    results: List[SyncResult]
    total: int
    successful: int
    failed: int

# Meeting Models
class MeetingTicketReference(BaseModel):
    """
    Reference to a ticket associated with a meeting.
    
    Attributes:
        localId: Local UUID of the ticket (optional)
        jiraId: JIRA ticket ID (optional)
        title: Ticket title
    """
    localId: Optional[str] = None
    jiraId: Optional[str] = None
    title: str

class Meeting(BaseModel):
    """
    Meeting document from OpenSearch.
    
    Attributes:
        id: Meeting document ID
        date: Meeting date (ISO format)
        filename: Original transcript filename
        summary: AI-generated summary
        participants: List of participant names
        topics: List of topics discussed
        full_text: Full transcript text
        tickets: List of associated tickets
        indexed_at: Timestamp when meeting was indexed
    """
    id: str
    date: str
    filename: str
    summary: str
    participants: List[str]
    topics: List[str]
    full_text: str
    tickets: List[MeetingTicketReference]
    indexed_at: str

class MeetingListItem(BaseModel):
    """
    Simplified meeting item for list views.
    
    Attributes:
        id: Meeting document ID
        date: Meeting date (ISO format)
        filename: Original transcript filename
        summary: AI-generated summary (preview)
        participants: List of participant names
        topics: List of topics discussed
        ticket_count: Number of associated tickets
        pending_ticket_count: Number of pending (unsynced) tickets
    """
    id: str
    date: str
    filename: str
    summary: str
    participants: List[str]
    topics: List[str]
    ticket_count: int
    pending_ticket_count: int

class MeetingsListResponse(BaseModel):
    """
    Response model for meetings list endpoint.
    
    Attributes:
        meetings: List of meeting items
        total: Total number of meetings
    """
    meetings: List[MeetingListItem]
    total: int

class MeetingIndexRequest(BaseModel):
    """
    Request model for indexing a new meeting transcript.
    
    Attributes:
        filename: Transcript filename
        transcript_text: Full transcript text
    """
    filename: str
    transcript_text: str

class MeetingIndexResponse(BaseModel):
    """
    Response model for meeting indexing.
    
    Attributes:
        meeting_id: ID of the indexed meeting
        message: Success message
    """
    meeting_id: str
    message: str

class LinkTicketRequest(BaseModel):
    """
    Request model for linking a ticket to a meeting.
    
    Attributes:
        ticket: Ticket reference to link
    """
    ticket: MeetingTicketReference

class MeetingDeletionSummary(BaseModel):
    """
    Summary of meeting deletion operation.
    
    Attributes:
        meeting_id: ID of the deleted meeting
        tickets_deleted: Number of tickets deleted
        ticket_ids: List of deleted ticket IDs
    """
    meeting_id: str
    tickets_deleted: int
    ticket_ids: List[str]

class BulkMeetingDeletionRequest(BaseModel):
    """
    Request model for bulk meeting deletion.
    
    Attributes:
        meeting_ids: List of meeting IDs to delete
        delete_tickets: Whether to delete associated tickets
    """
    meeting_ids: List[str]
    delete_tickets: bool = False

class BulkMeetingDeletionResult(BaseModel):
    """
    Result of bulk meeting deletion operation.
    
    Attributes:
        deleted: List of successfully deleted meetings
        failed: List of failed deletions with error messages
        total: Total number of meetings processed
        successful: Number of successful deletions
        failed_count: Number of failed deletions
    """
    deleted: List[MeetingDeletionSummary]
    failed: List[Dict[str, str]]  # {"meeting_id": "...", "error": "..."}
    total: int
    successful: int
    failed_count: int

# Epic, Sprint, Version Models
class Epic(BaseModel):
    """
    JIRA Epic information.
    
    Attributes:
        epicId: Epic ID
        epicKey: Epic key (e.g., "BICY-123")
        epicName: Epic name/summary
        epicSummary: Epic summary
    """
    epicId: str = Field(alias="epicId")
    epicKey: str = Field(alias="epicKey")
    epicName: str = Field(alias="epicName")
    epicSummary: str = Field(alias="epicSummary")
    
    model_config = {"populate_by_name": True}

class Version(BaseModel):
    """
    JIRA Version information.
    
    Attributes:
        versionId: Version ID
        versionName: Version name
        released: Whether version is released
        archived: Whether version is archived
    """
    versionId: str = Field(alias="versionId")
    versionName: str = Field(alias="versionName")
    released: bool = Field(default=False, alias="released")
    archived: bool = Field(default=False, alias="archived")
    
    model_config = {"populate_by_name": True}

class EpicsResponse(BaseModel):
    """
    Response model for epics list.
    
    Attributes:
        epics: List of epics
    """
    epics: List[Epic]

class VersionsResponse(BaseModel):
    """
    Response model for versions list.
    
    Attributes:
        versions: List of versions
    """
    versions: List[Version]

class TicketAssignmentRequest(BaseModel):
    """
    Request model for assigning ticket to sprint/epic/version.
    
    Attributes:
        ticketId: JIRA ticket ID
        sprintId: Optional sprint ID
        epicKey: Optional epic key
        versionId: Optional version ID
    """
    ticketId: str
    sprintId: Optional[str] = None
    epicKey: Optional[str] = None
    versionId: Optional[str] = None

class EnhancedTicketCreateData(BaseModel):
    """
    Enhanced data for creating a ticket with sprint/epic/version assignment.
    
    Attributes:
        localId: Local UUID for tracking
        title: Ticket title
        description: Ticket description
        meetingId: Optional meeting ID
        metadata: Additional metadata
        sprintId: Optional sprint ID to assign
        epicKey: Optional epic key to assign
        versionId: Optional version ID to assign
    """
    localId: str
    title: str
    description: str
    meetingId: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = {}
    sprintId: Optional[str] = None
    epicKey: Optional[str] = None
    versionId: Optional[str] = None

class EnhancedBulkTicketCreateRequest(BaseModel):
    """
    Enhanced request for creating multiple tickets with assignments.
    
    Attributes:
        tickets: List of tickets to create with optional assignments
    """
    tickets: List[EnhancedTicketCreateData]

# JIRA Ticket Search Models
class JiraTicketSearchRequest(BaseModel):
    """
    Request model for searching JIRA tickets.
    
    Attributes:
        query: Text to search in ticket summary and description
        ticketIds: Specific ticket IDs to fetch
        size: Maximum number of results to return (default: 50)
    """
    query: Optional[str] = None
    ticketIds: Optional[List[str]] = None
    size: int = 50

class JiraTicketSearchHit(BaseModel):
    """
    Single JIRA ticket search result.
    
    Attributes:
        ticketId: JIRA ticket ID (e.g., "PROJ-123")
        title: Ticket summary/title
        description: Ticket description (optional, may be empty)
        jiraUrl: Direct URL to view ticket in JIRA
    """
    ticketId: str
    title: str
    description: Optional[str] = ""
    jiraUrl: str

class JiraTicketSearchResponse(BaseModel):
    """
    Response model for JIRA ticket search.
    
    Attributes:
        hits: List of matching tickets
        total: Total number of results
        query: Original search query
    """
    hits: List[JiraTicketSearchHit]
    total: int
    query: str

# Transcript Search Models (for semantic search in OpenSearch)
class TranscriptSearchRequest(BaseModel):
    """
    Request model for searching transcripts.
    
    Attributes:
        query: Semantic search query
        transIds: Filter by specific transcript IDs
        ticketIds: Filter by specific ticket IDs
        dateFrom: Filter by start date (ISO format)
        dateTo: Filter by end date (ISO format)
        size: Maximum number of results (default: 10)
        useHybrid: Use hybrid search (semantic + keyword) (default: False)
    """
    query: Optional[str] = None
    transIds: Optional[List[str]] = None
    ticketIds: Optional[List[str]] = None
    dateFrom: Optional[str] = None
    dateTo: Optional[str] = None
    size: int = 10
    useHybrid: bool = False

class SearchHit(BaseModel):
    """
    Single transcript search result.
    
    Attributes:
        transId: Transcript ID
        chunkText: Text chunk from transcript
        score: Relevance score
        ticketIds: Associated ticket IDs
        metadata: Additional metadata
    """
    transId: str
    chunkText: str
    score: float
    ticketIds: List[str]
    metadata: Dict[str, Any]

class TranscriptSearchResponse(BaseModel):
    """
    Response model for transcript search.
    
    Attributes:
        hits: List of matching transcript chunks
        total: Total number of results
        query: Original search query
    """
    hits: List[SearchHit]
    total: int
    query: str
