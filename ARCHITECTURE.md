# Smart Scrum Master - Architecture Documentation

## System Overview

Smart Scrum Master is an AI-powered Scrum management system that integrates Jira, meeting transcripts, and AI agents to provide intelligent ticket management and meeting analysis.

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          CLIENT LAYER                                    │
├─────────────────────────────────────────────────────────────────────────┤
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐     │
│  │  Angular Frontend │  │   MCP Clients    │  │   API Clients    │     │
│  │   (Port 4200)    │  │  (External Apps) │  │  (REST/HTTP)     │     │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘     │
└───────────┼────────────────────┼────────────────────┼─────────────────┘
            │                    │                    │
            └────────────────────┼────────────────────┘
                                 │
┌────────────────────────────────┼─────────────────────────────────────────┐
│                         API GATEWAY LAYER                                 │
├───────────────────────────────────────────────────────────────────────────┤
│                    FastAPI Application (Port 8000)                        │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │                      Main Application                            │    │
│  │  • REST API Endpoints (/transcripts, /tickets, /chat, etc.)    │    │
│  │  • WebSocket Support (Real-time updates)                        │    │
│  │  • CORS Middleware                                              │    │
│  │  • GZip Compression                                             │    │
│  └─────────────────────────────────────────────────────────────────┘    │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐    │
│  │                    MCP Server (FastMCP)                          │    │
│  │  • HTTP-based MCP Protocol                                      │    │
│  │  • Tool: retrieve_relevant_content                              │    │
│  │  • Exposes AI capabilities to external MCP clients              │    │
│  └─────────────────────────────────────────────────────────────────┘    │
└───────────────────────────────────────────────────────────────────────────┘
                                 │
                    ┌────────────┴────────────┐
                    │                         │
┌───────────────────▼─────────┐  ┌───────────▼──────────────────────────┐
│    SERVICE LAYER             │  │    AI/ML LAYER                       │
├──────────────────────────────┤  ├──────────────────────────────────────┤
│                              │  │                                      │
│  ┌────────────────────────┐ │  │  ┌────────────────────────────────┐ │
│  │   ScrumService         │ │  │  │   DSPy Framework               │ │
│  │  • Transcript indexing │ │  │  │  • LM Configuration            │ │
│  │  • Summarization       │ │  │  │  • ChainOfThought              │ │
│  │  • Ticket management   │ │  │  │  • ReAct Agent                 │ │
│  └────────────────────────┘ │  │  └────────────────────────────────┘ │
│                              │  │                                      │
│  ┌────────────────────────┐ │  │  ┌────────────────────────────────┐ │
│  │   JiraService          │ │  │  │   Chat Agent                   │ │
│  │  • Ticket CRUD         │ │  │  │  • ReAct-based reasoning       │ │
│  │  • Sprint management   │ │  │  │  • Tool orchestration          │ │
│  │  • JQL generation      │ │  │  │  • Session management          │ │
│  └────────────────────────┘ │  │  └────────────────────────────────┘ │
│                              │  │                                      │
│  ┌────────────────────────┐ │  │  ┌────────────────────────────────┐ │
│  │   SearchService        │ │  │  │   MCP ReAct Agent              │ │
│  │  • Semantic search     │ │  │  │  • Question answering          │ │
│  │  • Vector similarity   │ │  │  │  • Tool selection              │ │
│  │  • Hybrid search       │ │  │  │  • Context retrieval           │ │
│  └────────────────────────┘ │  │  └────────────────────────────────┘ │
│                              │  │                                      │
│  ┌────────────────────────┐ │  │  ┌────────────────────────────────┐ │
│  │   MeetingIndexer       │ │  │  │   Preview Service              │ │
│  │  • Transcript parsing  │ │  │  │  • Ticket creation preview     │ │
│  │  • Metadata extraction │ │  │  │  • Ticket update preview       │ │
│  │  • Participant tracking│ │  │  │  • AI-powered suggestions      │ │
│  └────────────────────────┘ │  │  └────────────────────────────────┘ │
│                              │  │                                      │
│  ┌────────────────────────┐ │  │                                      │
│  │   PreviewService       │ │  │                                      │
│  │  • Ticket previews     │ │  │                                      │
│  │  • Update previews     │ │  │                                      │
│  └────────────────────────┘ │  │                                      │
│                              │  │                                      │
│  ┌────────────────────────┐ │  │                                      │
│  │   CredentialManager    │ │  │                                      │
│  │  • Encrypted storage   │ │  │                                      │
│  │  • Dynamic credentials │ │  │                                      │
│  └────────────────────────┘ │  │                                      │
│                              │  │                                      │
│  ┌────────────────────────┐ │  │                                      │
│  │   LocalTicketStorage   │ │  │                                      │
│  │  • Offline tickets     │ │  │                                      │
│  │  • Sync management     │ │  │                                      │
│  └────────────────────────┘ │  │                                      │
└──────────────────────────────┘  └──────────────────────────────────────┘
                    │
                    │
┌───────────────────▼──────────────────────────────────────────────────────┐
│                         DATA LAYER                                        │
├───────────────────────────────────────────────────────────────────────────┤
│                                                                           │
│  ┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────┐ │
│  │   OpenSearch        │  │   Jira Cloud API    │  │  LLM Providers  │ │
│  │  • Vector storage   │  │  • Ticket data      │  │  • OpenAI       │ │
│  │  • Full-text search │  │  • Sprint data      │  │  • Gemini       │ │
│  │  • Embeddings       │  │  • User data        │  │  • LiteLLM      │ │
│  │  Indices:           │  │  • Project data     │  │                 │ │
│  │  - smart-scrum      │  │                     │  │                 │ │
│  │  - meetings         │  │                     │  │                 │ │
│  │  - local_tickets    │  │                     │  │                 │ │
│  └─────────────────────┘  └─────────────────────┘  └─────────────────┘ │
│                                                                           │
│  ┌─────────────────────┐  ┌─────────────────────┐                       │
│  │  File System        │  │  Encrypted Storage  │                       │
│  │  • Transcripts      │  │  • .credentials/    │                       │
│  │  • Documents        │  │    - .key           │                       │
│  │  • Uploads          │  │    - credentials.enc│                       │
│  └─────────────────────┘  └─────────────────────┘                       │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## MCP (Model Context Protocol) Architecture

### MCP Overview

The MCP layer provides a standardized interface for AI agents to interact with the Smart Scrum Master system. It follows the Model Context Protocol specification, enabling external applications to leverage the system's AI capabilities.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        MCP ARCHITECTURE                                  │
└─────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────┐
│                         MCP CLIENTS                                      │
├─────────────────────────────────────────────────────────────────────────┤
│  • Claude Desktop                                                        │
│  • VS Code Extensions                                                    │
│  • Custom MCP Clients                                                    │
│  • Other AI Applications                                                 │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │ HTTP/JSON-RPC
                                 │
┌────────────────────────────────▼────────────────────────────────────────┐
│                      MCP SERVER (FastMCP)                                │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    MCP Tool Registry                             │   │
│  │                                                                  │   │
│  │  Tool: retrieve_relevant_content                                │   │
│  │  ├─ Name: "retrieve_relevant_content"                           │   │
│  │  ├─ Description: "Handles queries about JIRA tickets and        │   │
│  │  │               meeting transcripts"                           │   │
│  │  ├─ Input: query (str)                                          │   │
│  │  └─ Output: (answer: str, tools_used: list)                     │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    MCP Request Handler                           │   │
│  │  • Validates incoming requests                                   │   │
│  │  • Routes to appropriate tool                                    │   │
│  │  • Formats responses per MCP spec                                │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                                 │ Internal API
                                 │
┌────────────────────────────────▼────────────────────────────────────────┐
│                      MCP REACT AGENT                                     │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    DSPy ReAct Agent                              │   │
│  │                                                                  │   │
│  │  Signature: MCPReactSignature                                   │   │
│  │  ├─ Input: question (user query)                                │   │
│  │  └─ Output: answer (final response)                             │   │
│  │                                                                  │   │
│  │  Configuration:                                                  │   │
│  │  ├─ max_iters: 5                                                │   │
│  │  ├─ Tools: [GetJiraTicketTool, SearchJiraTicketsTool,          │   │
│  │  │          SearchMeetingsTool, GetMeetingDetailsTool]          │   │
│  │  └─ Strategy: Reasoning + Action loop                           │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    Reasoning Loop                                │   │
│  │                                                                  │   │
│  │  1. Thought: Analyze the question                               │   │
│  │  2. Action: Select appropriate tool                             │   │
│  │  3. Observation: Process tool result                            │   │
│  │  4. Repeat or Answer: Continue or provide final answer          │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────┬────────────────────────────────────────┘
                                 │
                    ┌────────────┴────────────┐
                    │                         │
┌───────────────────▼─────────┐  ┌───────────▼──────────────────────────┐
│    JIRA TOOLS                │  │    MEETING TOOLS                     │
├──────────────────────────────┤  ├──────────────────────────────────────┤
│                              │  │                                      │
│  GetJiraTicketTool           │  │  SearchMeetingsTool                  │
│  ├─ Get by ID                │  │  ├─ Semantic search                  │
│  ├─ Semantic search          │  │  ├─ Keyword search                   │
│  └─ Returns ticket details   │  │  └─ Returns meeting chunks           │
│                              │  │                                      │
│  SearchJiraTicketsTool       │  │  GetMeetingDetailsTool               │
│  ├─ Search by sprint         │  │  ├─ Get meeting metadata             │
│  ├─ Search backlog           │  │  ├─ Get participants                 │
│  └─ Returns ticket list      │  │  └─ Get topics discussed             │
└──────────────────────────────┘  └──────────────────────────────────────┘
```

### MCP Tool Flow

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    MCP TOOL EXECUTION FLOW                               │
└─────────────────────────────────────────────────────────────────────────┘

1. Client Request
   ┌──────────────────────────────────────────────────────────────┐
   │ MCP Client sends query:                                       │
   │ "What tickets are in the current sprint?"                     │
   └────────────────────────┬─────────────────────────────────────┘
                            │
2. MCP Server Processing    │
   ┌────────────────────────▼─────────────────────────────────────┐
   │ FastMCP receives request                                      │
   │ └─> Validates request format                                  │
   │ └─> Routes to retrieve_relevant_content tool                  │
   └────────────────────────┬─────────────────────────────────────┘
                            │
3. Agent Initialization     │
   ┌────────────────────────▼─────────────────────────────────────┐
   │ setup_mcp_tool_and_get_agent()                                │
   │ ├─> Load CredentialManager                                    │
   │ ├─> Initialize ScrumService                                   │
   │ ├─> Initialize SearchService                                  │
   │ ├─> Initialize MeetingIndexer                                 │
   │ └─> Create DSPy ReAct agent with tools                        │
   └────────────────────────┬─────────────────────────────────────┘
                            │
4. ReAct Loop               │
   ┌────────────────────────▼─────────────────────────────────────┐
   │ Iteration 1:                                                  │
   │ ├─ Thought: "Need to search for sprint tickets"              │
   │ ├─ Action: Call SearchJiraTicketsTool(sprint_names="current")│
   │ └─ Observation: "Found 5 tickets in current sprint"          │
   │                                                               │
   │ Iteration 2:                                                  │
   │ ├─ Thought: "Have the information needed"                    │
   │ └─ Answer: "Current sprint has 5 tickets: [list]"            │
   └────────────────────────┬─────────────────────────────────────┘
                            │
5. Response Formatting      │
   ┌────────────────────────▼─────────────────────────────────────┐
   │ Format MCP response:                                          │
   │ {                                                             │
   │   "answer": "Current sprint has 5 tickets...",                │
   │   "tools_used": ["SearchJiraTicketsTool"]                     │
   │ }                                                             │
   └────────────────────────┬─────────────────────────────────────┘
                            │
6. Client Response          │
   ┌────────────────────────▼─────────────────────────────────────┐
   │ MCP Client receives formatted response                        │
   │ └─> Displays answer to user                                   │
   └───────────────────────────────────────────────────────────────┘
```

---

## DSPy Tool Architecture

### Tool Hierarchy

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        DSPY TOOL HIERARCHY                               │
└─────────────────────────────────────────────────────────────────────────┘

                            dspy.Tool (Base)
                                  │
                ┌─────────────────┴─────────────────┐
                │                                   │
        ┌───────▼────────┐                 ┌───────▼────────┐
        │  Jira Tools    │                 │ Meeting Tools  │
        └───────┬────────┘                 └───────┬────────┘
                │                                   │
    ┌───────────┼───────────┐          ┌───────────┼───────────┐
    │           │           │          │           │           │
┌───▼───┐  ┌───▼───┐  ┌───▼───┐  ┌───▼───┐  ┌───▼───┐  ┌───▼───┐
│ Get   │  │Search │  │Update │  │Search │  │ Get   │  │Delete │
│Ticket │  │Tickets│  │Ticket │  │Meeting│  │Meeting│  │Meeting│
│       │  │       │  │       │  │       │  │Details│  │       │
└───────┘  └───────┘  └───────┘  └───────┘  └───────┘  └───────┘
```

### Tool Structure

Each DSPy tool follows this structure:

```python
class ToolName(dspy.Tool):
    model_config = ConfigDict(arbitrary_types_allowed=True)
    
    # Class-level metadata
    metadata: ClassVar[ToolMetadata] = TOOL_METADATA["tool_name"]
    
    # Instance attributes
    name: str = None
    desc: str = None
    service: Any = None
    
    def __init__(self, service, ...):
        super().__init__(
            func=self._tool_function,
            name=self.metadata.name,
            desc=self.metadata.desc
        )
        self.service = service
    
    def _tool_function(self, param1: str, param2: int) -> str:
        # Tool implementation
        return result
```

---

## Data Flow Diagrams

### 1. Transcript Upload & Indexing Flow

```
User Upload → FastAPI → MeetingIndexer → DSPy Processing → OpenSearch
                │            │                  │                │
                │            ├─> Parse Document │                │
                │            ├─> Extract Metadata (DSPy)         │
                │            ├─> Generate Summary (DSPy)         │
                │            └─> Create Embeddings               │
                │                                                 │
                └─────────────────────────────────────────────────┘
                                    Store & Index
```

### 2. Chat Agent Flow

```
User Query → ChatAgent (ReAct) → Tool Selection → Tool Execution → Response
                │                      │                │              │
                ├─> Analyze Query      │                │              │
                ├─> Select Tool ───────┘                │              │
                ├─> Execute Tool ───────────────────────┘              │
                ├─> Process Result                                     │
                └─> Generate Answer ────────────────────────────────────┘
```

### 3. Jira Integration Flow

```
Request → JiraService → CredentialManager → Jira API → Response
            │               │                   │          │
            ├─> Get Creds ──┘                   │          │
            ├─> Build Request ──────────────────┘          │
            └─> Process Response ───────────────────────────┘
```

---

## Key Components

### 1. **FastAPI Application**
- Main entry point
- REST API endpoints
- WebSocket support
- Middleware (CORS, GZip)

### 2. **MCP Server (FastMCP)**
- HTTP-based MCP protocol
- Tool registry
- Request/response handling
- External AI agent integration

### 3. **DSPy Framework**
- Language model abstraction
- ReAct agent implementation
- Tool orchestration
- Prompt optimization

### 4. **Services**
- **ScrumService**: Core business logic
- **JiraService**: Jira API integration
- **SearchService**: Semantic search
- **MeetingIndexer**: Transcript processing
- **PreviewService**: AI-powered previews

### 5. **Data Stores**
- **OpenSearch**: Vector & full-text search
- **Jira Cloud**: Ticket management
- **File System**: Document storage
- **Encrypted Storage**: Credentials

### 6. **AI/ML Components**
- **LLM Providers**: OpenAI, Gemini
- **Embeddings**: Vector representations
- **DSPy Modules**: ChainOfThought, ReAct
- **Tools**: Specialized AI functions

---

## Security Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        SECURITY LAYERS                                   │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                           │
│  1. Transport Security                                                    │
│     ├─ HTTPS/TLS for API communication                                   │
│     ├─ Secure WebSocket connections                                      │
│     └─ CORS policy enforcement                                           │
│                                                                           │
│  2. Authentication & Authorization                                        │
│     ├─ Jira API token authentication                                     │
│     ├─ LLM API key management                                            │
│     └─ Session-based access control                                      │
│                                                                           │
│  3. Data Protection                                                       │
│     ├─ Encrypted credential storage (Fernet)                             │
│     ├─ Environment variable isolation                                    │
│     └─ Secure key management (.credentials/.key)                         │
│                                                                           │
│  4. Input Validation                                                      │
│     ├─ Pydantic model validation                                         │
│     ├─ Request sanitization                                              │
│     └─ Type checking                                                     │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Deployment Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        DEPLOYMENT STACK                                  │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    Docker Containers                             │   │
│  │                                                                  │   │
│  │  ┌──────────────────┐  ┌──────────────────┐                    │   │
│  │  │  FastAPI App     │  │  OpenSearch      │                    │   │
│  │  │  Port: 8000      │  │  Port: 9200      │                    │   │
│  │  └──────────────────┘  └──────────────────┘                    │   │
│  │                                                                  │   │
│  │  ┌──────────────────┐  ┌──────────────────┐                    │   │
│  │  │  Angular UI      │  │  OpenSearch      │                    │   │
│  │  │  Port: 4200      │  │  Dashboard       │                    │   │
│  │  └──────────────────┘  │  Port: 5601      │                    │   │
│  │                        └──────────────────┘                    │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    Docker Compose                                │   │
│  │  • Service orchestration                                         │   │
│  │  • Network configuration                                         │   │
│  │  • Volume management                                             │   │
│  │  • Environment variables                                         │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Technology Stack

### Backend
- **Framework**: FastAPI 0.110.0
- **AI Framework**: DSPy 2.4.0+
- **MCP**: FastMCP 2.12.5
- **LLM Integration**: LiteLLM
- **Search**: OpenSearch 2.8.0+
- **Authentication**: Cryptography (Fernet)

### Frontend
- **Framework**: Angular 18+
- **UI Components**: Angular Material
- **HTTP Client**: HttpClient
- **State Management**: RxJS

### Data & Storage
- **Vector DB**: OpenSearch
- **Document Store**: File System
- **Credentials**: Encrypted local storage
- **Cache**: In-memory (DSPy cache)

### External APIs
- **Jira**: Atlassian Cloud API
- **LLM**: OpenAI API / Google Gemini API
- **Embeddings**: Google Gemini Embeddings

---

## Scalability Considerations

1. **Horizontal Scaling**: FastAPI supports multiple workers
2. **Caching**: DSPy caching reduces LLM API calls
3. **Async Processing**: Async/await for I/O operations
4. **Connection Pooling**: OpenSearch connection management
5. **Load Balancing**: Can be deployed behind nginx/load balancer

---

## Future Enhancements

1. **Multi-tenancy**: Support multiple organizations
2. **Real-time Collaboration**: WebSocket-based updates
3. **Advanced Analytics**: Dashboard with metrics
4. **Plugin System**: Extensible tool architecture
5. **Mobile App**: Native mobile clients
6. **Voice Integration**: Voice-to-text for meetings

---

This architecture provides a robust, scalable, and AI-powered Scrum management system with strong MCP integration for external AI agents.
