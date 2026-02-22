from fastmcp import FastMCP
import dspy
from smart_scrum_master.credential_manager import CredentialManager
from smart_scrum_master.scrum_service import ScrumService
from smart_scrum_master.meeting_indexer import MeetingIndexer
from smart_scrum_master.search_service import SearchService
from smart_scrum_master.jira_tools import GetJiraTicketTool, SearchJiraTicketsTool, SearchMeetingsTool, GetMeetingDetailsTool

mcp = FastMCP(name="SmartScrumMaster MCP")

class MCPReactSignature(dspy.Signature):
    """Answers question by searching through existing Jira Tickets and Meeting Transcripts, then answers based on the found context."""
    question = dspy.InputField(desc="User question or request")
    answer = dspy.OutputField(desc="Final answer to the user's question")

_mcp_react_agent = None
def setup_mcp_tool_and_get_agent():
    global _mcp_react_agent
    if _mcp_react_agent is None:
        # load credentials and services
        credential_manager = CredentialManager()
        scrum_service = ScrumService(index_name="smart_scrum_master", credential_manager=credential_manager)
        search_service = SearchService(
            scrum_service.opensearch_client,
            scrum_service.embedder,
            scrum_service.index_name
        )
        meeting_indexer = MeetingIndexer(
            scrum_service.opensearch_client
        )
        local_storage_service = None
        jira_service = scrum_service.jira_service
        tools = [
            GetJiraTicketTool(jira_service, local_storage_service),
            SearchJiraTicketsTool(jira_service, local_storage_service),
            SearchMeetingsTool(search_service),
            GetMeetingDetailsTool(meeting_indexer),
        ]
        _mcp_react_agent = dspy.ReAct(MCPReactSignature, tools=tools, max_iters=5)
    return _mcp_react_agent

@mcp.tool(
    name="retrieve_relevant_content",
    description="""
               Handles any question/query or requests about anything related to JIRA tickets and any meeting recording transcriptions.
 
                Use this tool when the user's query is anything related to JIRA tickets or meeting recordings.
                """
)
async def retrieve_relevant_content(query: str) -> tuple[str, list]:
    """
    Handles any question/query or requests about anything related to JIRA tickets and any meeting recording transcriptions.
 
    Use this tool when the user's query is anything related to JIRA tickets or meeting recordings.
    """
    # technically a rewrite of process_message but for MCP specific tool (no session ID and no actions)
    context = ""
    context += "Available Tools:\n"
    context += "- get_jira_ticket: Get ticket details by ID OR search by keywords/content (supports both ID lookup and semantic search)\n"
    context += "- search_jira_tickets: Search tickets by sprint or backlog\n"
    context += "- search_meetings: Search meeting transcripts\n"
    context += "- get_meeting_details: Get meeting details including participants and topics\n"
    context += "\nIMPORTANT: Use get_jira_ticket for both ID lookups and keyword searches. It automatically detects the query type.\n"

    agent = setup_mcp_tool_and_get_agent()
    response = agent(question=query, context=context)
    tools_used = response.tool_calls if hasattr(response, 'tool_calls') and response.tool_calls else []
    return response.answer, tools_used