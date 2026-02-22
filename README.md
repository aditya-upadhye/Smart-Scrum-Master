# Smart Scrum Master

An AI-powered Scrum Master assistant that helps teams manage JIRA tickets, search meeting transcripts, and interact with an intelligent chat interface for meeting insights and ticket management.

## Features

### Core Features
- **Transcript Indexing**: Upload and index meeting transcripts (DOCX, VTT formats) into OpenSearch with semantic embeddings
- **AI-Powered Ticket Creation**: Generate JIRA tickets from meeting transcripts with AI-generated descriptions
- **Ticket Updates**: Update existing JIRA tickets with additional context from new meetings
- **Sprint Management**: Organize tickets by sprints and manage backlogs
- **Topic Extraction**: Automatically extract discussion topics from transcripts

### New Features

#### Credential Management
Configure JIRA credentials directly through the UI without needing to set environment variables or restart the application.

- **UI-Based Configuration**: Enter JIRA credentials through a settings interface
- **Secure Storage**: Credentials are encrypted using Fernet (AES-128) before storage
- **Credential Validation**: Test credentials before saving with real-time validation
- **Connection Testing**: Verify JIRA connectivity at any time
- **Fallback Support**: Automatically falls back to environment variables if no credentials are stored
- **Easy Updates**: Update or clear credentials without restarting the application

#### Offline Ticket Management
Create and manage tickets without an active JIRA connection, then sync when connectivity is restored.

- **Offline Creation**: Create tickets locally when JIRA is unavailable
- **Local Storage**: Tickets stored in browser IndexedDB with full details
- **Status Tracking**: Clear indicators for pending, synced, modified, and failed tickets
- **Unified View**: See both JIRA tickets and local pending tickets in one list
- **Bulk Operations**: Select and sync multiple tickets at once
- **Conflict Handling**: Graceful handling of sync failures with retry options

#### Ticket Synchronization
Seamlessly sync offline tickets with JIRA when connectivity is available.

- **Manual Sync**: Sync individual tickets or all pending tickets on demand
- **Auto-Sync**: Optional automatic sync when connectivity is restored
- **Progress Tracking**: Real-time progress indicators during sync operations
- **Error Recovery**: Detailed error messages with retry capabilities
- **Sync Summary**: View results of sync operations (successful/failed counts)
- **Selective Sync**: Choose which tickets to sync

#### Meeting History & Search
View and search through all your meeting transcripts with AI-generated summaries.

- **Recent Meetings**: Browse all indexed meetings sorted by date
- **AI Summaries**: Automatically generated summaries of key points and action items
- **Full-Text Search**: Search meetings by keywords, topics, or participants
- **Meeting Details**: View full transcripts with associated tickets
- **Ticket Linking**: See which tickets were generated from each meeting
- **Export Meetings**: Export meeting data and transcripts

#### Connectivity Detection
Automatic detection of network and JIRA connectivity status.

- **Real-Time Status**: Live connectivity indicator in the toolbar
- **Network Monitoring**: Detects online/offline status changes
- **JIRA Health Checks**: Periodic verification of JIRA connectivity
- **Smart Notifications**: Prompts to sync when connectivity is restored
- **Graceful Degradation**: Automatically switches to offline mode when needed

#### Session Management
Organize chat conversations by meeting or topic with persistent session history.

- **Multiple Sessions**: Create and manage multiple chat sessions
- **Meeting Context**: Link sessions to specific meetings for contextual responses
- **Session History**: Full conversation history preserved across sessions
- **Session Switching**: Easily switch between different conversation contexts
- **Session Naming**: Rename sessions for better organization

#### MCP Atlassian Integration
Leverage the Model Context Protocol (MCP) Atlassian server for enhanced JIRA operations.

- **Comprehensive Tools**: Access to jira_create_issue, jira_get_issue, jira_search, and more
- **Automatic Integration**: Seamlessly uses MCP when credentials are available
- **Graceful Fallback**: Falls back to direct API calls if MCP is unavailable
- **Docker-Based**: Runs MCP server in Docker container for easy setup

#### Ticket Preview
Preview AI-generated ticket descriptions before creating or updating JIRA tickets.

- **Preview Creation**: See what tickets would look like before creating them
- **Preview Updates**: Review proposed updates to existing tickets
- **Edit Before Submit**: Modify AI-generated content in the preview dialog

#### Transcript Search
Search through indexed meeting transcripts using semantic search and multiple filter criteria.

- **Semantic Search**: Natural language queries with embedding-based similarity
- **Filter by Transcript IDs**: Search within specific meetings
- **Filter by Ticket IDs**: Find discussions related to specific tickets
- **Date Range Filtering**: Search meetings within a time period
- **Relevance Scoring**: Results ranked by semantic similarity

#### Intelligent Chat Interface (DSPy ReAct Agent)
Interact with an AI agent powered by DSPy's ReAct (Reasoning + Acting) pattern that can answer questions about meetings, query JIRA tickets, and perform ticket operations through natural conversation.

- **Natural Language Ticket Operations**: Create, update, delete, and search tickets using conversational commands
- **Intelligent Tool Selection**: Agent automatically selects and executes appropriate tools based on your request
- **Meeting Queries**: Ask questions about what was discussed in meetings
- **JIRA Queries**: Get information about tickets, sprints, and backlogs
- **Multi-Step Reasoning**: Agent can chain multiple tools to complete complex requests
- **Contextual Responses**: Agent retrieves relevant context from transcripts and JIRA
- **Citations**: Responses include references to source transcripts or tickets
- **Session Management**: Maintains conversation history for context
- **9 Built-in Tools**:
  - `create_jira_ticket`: Create new tickets
  - `update_jira_ticket`: Update existing tickets
  - `delete_jira_ticket`: Delete tickets (by Jira ID or local ID)
  - `get_jira_ticket`: Retrieve ticket details
  - `search_jira_tickets`: Search by sprint or backlog
  - `get_sprints`: List available sprints
  - `search_meetings`: Search meeting transcripts
  - `delete_meeting`: Delete meetings by ID
  - `get_meeting_details`: Get meeting details including participants and topics

## Setup Locally

### Prerequisites
- Python 3.9+
- Poetry
- Node.js and npm (for Angular frontend)
- OpenSearch instance
- JIRA Cloud account with API access
- Gemini API key

### Installation

1. Clone the repository and install dependencies:

```bash
poetry install
```

2. Set up environment variables:

```bash
export Gemini_API_KEY=your_Gemini_api_key
export OPENSEARCH_HOST=localhost
export OPENSEARCH_PORT=9200

# Optional: JIRA credentials (can also be configured via UI)
export JIRA_BASE_URL=https://your-domain.atlassian.net
export JIRA_EMAIL=your_email@example.com
export JIRA_API_TOKEN=your_jira_api_token
```

**Note:** JIRA credentials can now be configured through the Settings UI instead of environment variables. Environment variables serve as a fallback if no credentials are stored.

### Running the Application

#### Option 1: Production Mode (Recommended for Regular Use)

Build the Angular app once and run only the FastAPI server:

```bash
# Build Angular app (only needed after frontend changes)
poetry run build

# Run FastAPI server (serves built Angular app)
poetry run uvicorn src.smart_scrum_master.main:app --reload --host 0.0.0.0 --port 8000
```

Access the application at:
- **Frontend:** `http://localhost:8000/smartscrum`
- **API docs:** `http://localhost:8000/docs`

**Note:** You need to rebuild (`poetry run build`) after making any frontend changes.

#### Option 2: Development Mode (For Frontend Development)

Run both Angular dev server and FastAPI backend with hot reload:

```bash
poetry run dev
```

This will start:
- **Angular dev server** on `http://localhost:4200` (with hot reload)
- **FastAPI backend** on `http://localhost:8000`
- **API docs** at `http://localhost:8000/docs`

Access the application at `http://localhost:4200` for automatic reloading when you make frontend changes.

Press `Ctrl+C` to stop both servers.

**Use this mode when:**
- Developing frontend components
- Making UI changes
- Testing frontend features

**Use production mode when:**
- Working on backend only
- Testing the full integrated application
- Deploying to production

## Run with Docker

```bash
docker build -t smart-scrum-master .
docker run -p 8080:8080 \
  -e Gemini_API_KEY=your_key \
  -e JIRA_BASE_URL=your_jira_url \
  -e JIRA_EMAIL=your_email \
  -e JIRA_API_TOKEN=your_token \
  smart-scrum-master
```

## API Documentation

Check the interactive Swagger UI at `/docs` after running the server.

### Core Endpoints

#### Transcripts
- `POST /transcripts` - Upload and index meeting transcripts
- `GET /transcripts` - List all indexed transcripts

#### Tickets
- `POST /tickets` - Create JIRA tickets from topics and transcripts
- `PUT /tickets` - Update existing JIRA tickets with new context
- `GET /tickets` - Retrieve tickets by sprint or ticket IDs

#### Topics & Sprints
- `GET /topics` - Get extracted topics from transcripts
- `GET /sprints` - List available sprints

### New API Endpoints

#### Credential Management

**POST /credentials**

Save and validate JIRA credentials.

Request:
```json
{
  "baseUrl": "https://your-domain.atlassian.net",
  "email": "user@example.com",
  "apiToken": "your_api_token",
  "projectKey": "AUTO"
}
```

Response:
```json
{
  "isValid": true,
  "jiraUser": "user@example.com",
  "availableProjects": ["AUTO", "SCRUM"],
  "message": "Credentials validated successfully"
}
```

**GET /credentials/status**

Check if credentials are configured.

Response:
```json
{
  "isConfigured": true,
  "source": "stored",
  "baseUrl": "https://your-domain.atlassian.net",
  "email": "user@example.com"
}
```

**DELETE /credentials**

Clear stored credentials.

Response:
```json
{
  "message": "Credentials cleared successfully"
}
```

**POST /credentials/test**

Test JIRA connection.

Response:
```json
{
  "isConnected": true,
  "message": "Successfully connected to JIRA"
}
```

#### Bulk Ticket Operations

**POST /tickets/bulk**

Create multiple tickets in JIRA.

Request:
```json
{
  "tickets": [
    {
      "localId": "uuid-1",
      "title": "Ticket 1",
      "description": "Description 1",
      "metadata": {
        "transIds": ["meeting1.docx"],
        "topics": ["topic1"]
      }
    }
  ]
}
```

Response:
```json
{
  "results": [
    {
      "localId": "uuid-1",
      "jiraId": "AUTO-123",
      "status": "success",
      "error": null
    }
  ],
  "total": 1,
  "successful": 1,
  "failed": 0
}
```

**PUT /tickets/bulk**

Update multiple tickets in JIRA.

Request:
```json
{
  "updates": [
    {
      "localId": "uuid-1",
      "jiraId": "AUTO-123",
      "title": "Updated Title",
      "description": "Updated Description"
    }
  ]
}
```

Response:
```json
{
  "results": [
    {
      "localId": "uuid-1",
      "jiraId": "AUTO-123",
      "status": "success",
      "error": null
    }
  ],
  "total": 1,
  "successful": 1,
  "failed": 0
}
```

#### Meeting Management

**GET /meetings/recent**

List recent meetings with summaries.

Query Parameters:
- `limit` (optional): Maximum number of meetings to return (default: 10)

Response:
```json
{
  "meetings": [
    {
      "id": "meeting_20250115_143000",
      "date": "2025-01-15T14:30:00Z",
      "filename": "standup_jan15.docx",
      "summary": "Daily standup - discussed sprint progress...",
      "participants": ["Alice", "Bob", "Charlie"],
      "topics": ["sprint progress", "blockers", "deployment"],
      "ticketCount": 3,
      "pendingTicketCount": 1
    }
  ]
}
```

**GET /meetings/{meeting_id}**

Get detailed meeting information.

Response:
```json
{
  "id": "meeting_20250115_143000",
  "date": "2025-01-15T14:30:00Z",
  "filename": "standup_jan15.docx",
  "summary": "Daily standup - discussed sprint progress...",
  "participants": ["Alice", "Bob", "Charlie"],
  "topics": ["sprint progress", "blockers", "deployment"],
  "full_text": "Full transcript text...",
  "tickets": [
    {
      "localId": "uuid-1",
      "jiraId": "AUTO-123",
      "title": "Fix deployment issue"
    }
  ]
}
```

**POST /meetings/index**

Index a new meeting transcript.

Request:
```json
{
  "file": "meeting_transcript.docx",
  "content": "Full transcript text..."
}
```

Response:
```json
{
  "meetingId": "meeting_20250115_143000",
  "summary": "Generated summary...",
  "topics": ["topic1", "topic2"]
}
```

**DELETE /meetings/{meeting_id}**

Delete a meeting.

Query Parameters:
- `delete_tickets` (optional): Whether to delete associated tickets (default: false)

Response:
```json
{
  "message": "Meeting deleted successfully",
  "ticketsDeleted": 2
}
```

**DELETE /meetings/bulk**

Delete multiple meetings.

Request:
```json
{
  "meetingIds": ["meeting_id_1", "meeting_id_2"],
  "deleteTickets": true
}
```

Response:
```json
{
  "total": 2,
  "deleted": 2,
  "failed": 0,
  "ticketsDeleted": 5
}
```

**DELETE /meetings/{meeting_id}/tickets/{ticket_id}**

Delete a specific ticket from a meeting.

Response:
```json
{
  "message": "Ticket removed from meeting"
}
```

#### Ticket Preview

**POST /tickets/preview**

Preview ticket creation without creating actual JIRA tickets.

Request:
```json
{
  "topics": ["User authentication", "Database migration"],
  "transIds": ["meeting1.docx", "meeting2.vtt"]
}
```

Response:
```json
{
  "tickets": [
    {
      "ticketId": null,
      "title": "Implement User Authentication",
      "description": "Based on meeting discussions...",
      "status": "To Do"
    }
  ]
}
```

**PUT /tickets/preview**

Preview ticket updates without modifying actual JIRA tickets.

Request:
```json
{
  "ticketIds": ["SS-123", "SS-456"],
  "transIds": ["meeting3.docx"]
}
```

Response:
```json
{
  "tickets": [
    {
      "ticketId": "SS-123",
      "title": "Updated Title",
      "description": "Updated description with new context...",
      "status": "In Progress"
    }
  ]
}
```

#### Transcript Search

**POST /transcripts/search**

Search indexed transcripts with semantic search and filters.

Request:
```json
{
  "query": "authentication implementation",
  "transIds": ["meeting1.docx", "meeting2.vtt"],
  "ticketIds": ["SS-123"],
  "dateFrom": "2024-01-01",
  "dateTo": "2024-12-31",
  "size": 10
}
```

Response:
```json
{
  "hits": [
    {
      "transId": "meeting1.docx",
      "chunkText": "We discussed implementing OAuth 2.0 for user authentication...",
      "score": 0.89,
      "ticketIds": ["SS-123"],
      "metadata": {
        "timestamp": "2024-03-15T10:30:00Z",
        "speaker": "John Doe"
      }
    }
  ],
  "total": 5,
  "query": "authentication implementation"
}
```

#### Chat Interface

**POST /chat**

Send a message to the AI chat agent.

Request:
```json
{
  "message": "What was discussed about SS-123?",
  "sessionId": "session-uuid-123",
  "stream": false
}
```

Response:
```json
{
  "response": "In the meeting on March 15th, the team discussed implementing OAuth 2.0 for SS-123...",
  "sessionId": "session-uuid-123",
  "citations": ["meeting1.docx", "SS-123"],
  "action": "none",
  "actionResult": null
}
```

**POST /chat/history**

Retrieve conversation history for a session.

Request:
```json
{
  "sessionId": "session-uuid-123",
  "limit": 50
}
```

Response:
```json
{
  "sessionId": "session-uuid-123",
  "messages": [
    {
      "role": "user",
      "content": "What was discussed about SS-123?",
      "timestamp": "2024-03-15T14:30:00Z",
      "citations": null,
      "action": null
    },
    {
      "role": "agent",
      "content": "In the meeting on March 15th...",
      "timestamp": "2024-03-15T14:30:05Z",
      "citations": ["meeting1.docx", "SS-123"],
      "action": "none"
    }
  ],
  "totalMessages": 2
}
```

### Chat Commands Examples

The chat interface uses DSPy ReAct agent to understand and execute natural language commands:

#### Ticket Operations
- **Create tickets**: 
  - "Create a ticket for implementing OAuth"
  - "Make a new ticket about the bug we discussed in yesterday's meeting"
- **Update tickets**: 
  - "Update AUTO-123 to include mobile support"
  - "Add the new requirements to ticket SS-456"
- **Delete tickets**:
  - "Delete ticket AUTO-789"
  - "Remove the duplicate ticket SS-999"
- **Query tickets**: 
  - "Show me all tickets in Sprint 5"
  - "What's the status of AUTO-123?"
  - "List all backlog tickets"

#### Meeting Queries
- "What was discussed in the last sprint planning?"
- "Find meetings about authentication"
- "What did we decide about the database migration?"

#### Sprint Management
- "What sprints are available?"
- "Show me tickets in the current sprint"
- "List all active sprints"

#### Complex Multi-Step Requests
- "Create a ticket for the API issue we discussed and link it to Sprint 5"
- "Find all tickets related to authentication and update them with the new security requirements"
- "Search meetings about performance and create tickets for the action items"

The agent automatically:
1. Understands your intent
2. Selects appropriate tools
3. Executes actions in the right order
4. Provides natural language responses with citations

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Angular Frontend                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐  │
│  │   Existing   │  │   Preview    │  │   Chat Interface     │  │
│  │   UI Views   │  │   Components │  │   Component          │  │
│  └──────────────┘  └──────────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                      FastAPI Backend                             │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │  Preview, Search, Chat Endpoints + Core Endpoints        │   │
│  └──────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────┘
                              │
                ┌─────────────┼─────────────┐
                ▼             ▼             ▼
        ┌──────────────┐ ┌──────────┐ ┌──────────────┐
        │ ScrumService │ │ChatAgent │ │JiraService   │
        │              │ │(DSPy)    │ │              │
        └──────────────┘ └──────────┘ └──────────────┘
                │             │             │
                ▼             ▼             ▼
        ┌──────────────────────────────────────────┐
        │         OpenSearch + Embeddings          │
        └──────────────────────────────────────────┘
                              │
                              ▼
                    ┌──────────────────┐
                    │   JIRA Cloud     │
                    └──────────────────┘
```

## Smart SCRUM Master UI 

Access the Angular frontend at `/smartscrum` after running the server.

### UI Features
- Upload and manage transcripts
- Create and update tickets with preview
- Search transcripts with filters
- Chat interface for intelligent assistance
- Sprint and topic management

## Development

### Project Structure

```
smart-scrum-master/
├── src/smart_scrum_master/
│   ├── main.py                 # FastAPI application
│   ├── models.py               # Pydantic models
│   ├── scrum_service.py        # Core scrum logic
│   ├── jira_service.py         # JIRA integration
│   ├── preview_service.py      # Ticket preview service
│   ├── search_service.py       # Transcript search service
│   ├── chat_agent.py           # DSPy-based chat agent
│   ├── mcp/
│   │   └── jira_server.py      # MCP tools for JIRA
│   ├── openapi/
│   │   └── smart-scrum-openapi.yaml
│   └── frontend/
│       └── smart-scrum-ui/     # Angular application
├── pyproject.toml
├── Dockerfile
└── README.md
```

### Running Tests

```bash
poetry run pytest
```

### Code Style

The project follows PEP 8 guidelines. Format code with:

```bash
poetry run black .
poetry run isort .
```

## Workflows

### Configuring Credentials via UI

1. Click the **Settings** icon in the toolbar
2. Navigate to the **Credentials** tab
3. Enter your JIRA credentials:
   - **JIRA Base URL**: Your Atlassian domain (e.g., `https://your-domain.atlassian.net`)
   - **Email**: Your JIRA account email
   - **API Token**: Generate from [Atlassian Account Settings](https://id.atlassian.com/manage-profile/security/api-tokens)
   - **Project Key**: Your JIRA project key (e.g., `AUTO`)
4. Click **Test Connection** to verify credentials
5. Click **Save Credentials** to store them securely
6. Credentials are encrypted and stored locally

### Working Offline

1. **Create Tickets Offline**:
   - Navigate to the Tickets view
   - Click **Create Ticket**
   - Fill in ticket details
   - Ticket is saved locally with "Pending" status
   - A cloud upload icon indicates the ticket needs syncing

2. **View Local Tickets**:
   - Local tickets appear in the ticket list with status badges
   - **Pending**: Not yet synced to JIRA
   - **Synced**: Successfully synced with JIRA
   - **Modified**: Synced but modified locally
   - **Failed**: Sync attempt failed

3. **Sync Tickets**:
   - Click **Sync All Pending** to sync all pending tickets
   - Or select specific tickets and click **Sync Selected**
   - Progress indicator shows sync status
   - Summary dialog displays results (successful/failed)

4. **Handle Sync Failures**:
   - Failed tickets show an error icon with tooltip
   - Click the retry button to attempt sync again
   - View detailed error messages in the sync result dialog

### Viewing Meeting History

1. Click the **Meetings** icon in the toolbar
2. Browse recent meetings sorted by date
3. Use the search bar to filter by keywords
4. Click on a meeting card to view:
   - AI-generated summary
   - Full transcript
   - Associated tickets
   - Topics and participants
5. Export meetings or delete them as needed

### Managing Sessions

1. In the Chat interface, click the session dropdown
2. Create a new session with **New Session**
3. Switch between sessions to maintain separate conversation contexts
4. Rename sessions for better organization
5. Sessions linked to meetings automatically use meeting context

### Syncing with JIRA

1. **Manual Sync**:
   - Click **Sync All Pending** in the toolbar
   - Or select specific tickets and use **Sync Selected**

2. **Auto-Sync**:
   - Go to Settings > Sync Options
   - Enable **Auto-sync on connectivity restore**
   - Tickets automatically sync when connection is restored

3. **Monitor Sync Status**:
   - Connectivity indicator in toolbar shows online/offline status
   - Pending ticket count badge shows how many tickets need syncing
   - Progress bar displays during sync operations

## Troubleshooting

### Common Issues

#### Credential Configuration

**Credentials Not Saving**
- Ensure you have write permissions in the application directory
- Check that the `.credentials` folder can be created
- Verify no antivirus software is blocking file writes
- Try clearing browser cache and reconfiguring

**Credential Validation Fails**
- Verify JIRA Base URL format: `https://your-domain.atlassian.net` (no trailing slash)
- Ensure API token is valid and not expired
- Check that email matches the API token owner
- Verify network connectivity to JIRA
- Test credentials directly in JIRA web interface

**Connection Test Fails**
- Check firewall settings allow HTTPS connections to JIRA
- Verify proxy settings if behind corporate proxy
- Ensure JIRA instance is accessible from your network
- Check JIRA service status at [Atlassian Status](https://status.atlassian.com/)

#### Offline Storage

**Tickets Not Saving Locally**
- Check browser supports IndexedDB (all modern browsers do)
- Verify browser storage is not disabled
- Check available storage space (Settings > Local Storage tab)
- Clear browser data if storage quota exceeded
- Try using a different browser

**Local Tickets Not Appearing**
- Refresh the page to reload from IndexedDB
- Check browser console for JavaScript errors
- Verify IndexedDB is not corrupted (clear and reimport data)
- Check that tickets were created while offline mode was active

**Storage Quota Exceeded**
- Export local data before clearing
- Delete old synced tickets
- Sync pending tickets to JIRA then clear local storage
- Check storage statistics in Settings > Local Storage

#### Synchronization

**Sync Fails for All Tickets**
- Verify JIRA credentials are configured and valid
- Check network connectivity (connectivity indicator in toolbar)
- Test JIRA connection in Settings > Credentials
- Review error messages in sync result dialog
- Check JIRA API rate limits

**Some Tickets Fail to Sync**
- Review individual error messages for each failed ticket
- Common issues:
  - Invalid project key
  - Missing required fields
  - Insufficient JIRA permissions
  - Ticket description too long
- Edit ticket details and retry sync
- Check JIRA project settings and permissions

**Sync Progress Stuck**
- Wait for timeout (30 seconds per ticket)
- Refresh the page to reset sync state
- Check network connectivity
- Review browser console for errors
- Try syncing tickets individually

#### Meeting History

**Meetings Not Appearing**
- Ensure transcripts were uploaded and indexed
- Check OpenSearch is running and accessible
- Verify meeting indexing completed successfully
- Check browser console for API errors
- Refresh the meetings list

**Search Returns No Results**
- Verify meetings are indexed in OpenSearch
- Try broader search terms
- Check date range filters are not too restrictive
- Ensure OpenSearch index exists and has data
- Review OpenSearch logs for indexing errors

**Meeting Details Not Loading**
- Check meeting ID is valid
- Verify OpenSearch connectivity
- Refresh the page and try again
- Check browser console for errors

#### Connectivity Detection

**Connectivity Indicator Always Shows Offline**
- Check actual network connectivity
- Verify backend server is running
- Test backend health endpoint: `GET /health`
- Check browser console for connectivity check errors
- Disable browser extensions that might interfere

**Auto-Sync Not Triggering**
- Verify auto-sync is enabled in Settings > Sync Options
- Check connectivity indicator shows online status
- Ensure there are pending tickets to sync
- Review browser console for event listener errors

#### MCP Atlassian Integration

**MCP Client Fails to Initialize**
- Ensure Docker is installed and running
- Check Docker has internet access to pull images
- Verify credentials are configured
- Review backend logs for MCP initialization errors
- Try restarting the backend server

**MCP Tools Not Working**
- Check MCP client initialized successfully (backend logs)
- Verify JIRA credentials are valid
- Ensure Docker container is running
- Review MCP server logs in Docker
- Fallback to direct API calls should work automatically

#### OpenSearch Connection Failed
- Ensure OpenSearch is running and accessible
- Check OPENSEARCH_HOST and OPENSEARCH_PORT environment variables
- Verify firewall allows connections to OpenSearch
- Test OpenSearch directly: `curl http://localhost:9200`

#### JIRA Authentication Failed
- Verify JIRA_API_TOKEN is valid (or configure via UI)
- Ensure JIRA_EMAIL matches the token owner's email
- Check JIRA_BASE_URL format (should include https://)
- Generate a new API token if expired
- Use Settings UI to reconfigure credentials

#### Chat Agent Not Responding
- Verify Gemini_API_KEY is set and valid
- Check OpenSearch index has transcripts
- Review logs for DSPy initialization errors
- Ensure sufficient Gemini API credits
- Check network connectivity to Gemini

#### Preview Returns Empty Results
- Ensure transcripts are indexed in OpenSearch
- Verify transIds match indexed transcript source files
- Check that topics are valid and relevant
- Review OpenSearch query logs

### Getting Help

If you encounter issues not covered here:

1. Check the browser console for JavaScript errors
2. Review backend logs for server-side errors
3. Verify all prerequisites are installed and running
4. Test individual components (OpenSearch, JIRA, Gemini)
5. Open an issue on GitHub with:
   - Detailed error description
   - Steps to reproduce
   - Browser and OS information
   - Relevant log excerpts (remove sensitive data)

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes with tests
4. Submit a pull request

## License

[Add your license information here]

## Support

For issues and questions, please open an issue on the GitHub repository.

--- Notes ---
