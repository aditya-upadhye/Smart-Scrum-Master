
import os
from typing import List, Tuple, Dict, Any
import asyncio
from fastapi import UploadFile
import yaml
from smart_scrum_master.environment import Environment
from contextlib import asynccontextmanager
from smart_scrum_master.indexing.index import TranscriptIndexer  
from smart_scrum_master.indexing.summarizer import get_summaries, check_ticket_and_summary
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from opensearchpy import OpenSearch, helpers, RequestsHttpConnection
from smart_scrum_master.jira_service import JiraService
import google.generativeai as genai
from smart_scrum_master.retrieval import Retrieval
from smart_scrum_master.models import TicketDetail, LlmTicketResponse
import logging
logger = logging.getLogger(__name__)

def get_opensearch_instance(host: str = None,
                            port: int = None,
                            http_auth: tuple = None) -> OpenSearch:
    """
    function for defining the opensearch instance so it's able to be passed in
    Environment variables OPENSEARCH_HOST and OPENSEARCH_PORT
    are used if host/port aren't explicitly passed.
    """
    host = host or Environment.OPENSEARCH_HOST
    port = port or Environment.OPENSEARCH_PORT
    client_args = [{"host": host, "port": port}]
    http_auth = http_auth or (Environment.OPENSEARCH_USERNAME, Environment.OPENSEARCH_PASSWORD)
    if http_auth:
        client = OpenSearch(hosts=client_args, http_auth=http_auth,
                            use_ssl=True, verify_certs=False, ssl_show_warn=False,
                            connection_class=RequestsHttpConnection)
    else:
        client = OpenSearch(hosts=client_args)
    try:
        if client.ping():
            logger.info("✅ OpenSearch ping succeeded")
        else:
            logger.error("❌ OpenSearch ping returned False")
    except Exception as e:
        logger.error(f"❌ OpenSearch ping raised exception: {e}", exc_info=True)

    return client

class Embedder:
    """
    class for embedding — uses google.generativeai directly to avoid
    langchain_google_genai routing to v1beta where text-embedding-004 is unavailable.
    """
    EMBEDDING_MODEL = "models/text-embedding-004"
    EMBEDDING_DIM = 768

    def __init__(self):
        # genai is already configured globally via LLMInstance; nothing extra needed here.
        pass

    def embed_chunks(self, text_chunks: List[str]) -> List[List[float]]:
        """
        Given a list of chunk strings, return corresponding embedding vectors.
        Raises on failure so callers know embeddings did not succeed.
        """
        try:
            vectors = []
            for chunk in text_chunks:
                result = genai.embed_content(
                    model=self.EMBEDDING_MODEL,
                    content=chunk,
                    task_type="retrieval_document"
                )
                vectors.append(result["embedding"])
            logger.info(f"🔢 Generated embeddings for {len(text_chunks)} chunks")
            return vectors
        except Exception as e:
            logger.error(f"❌ Embedding failed: {e}", exc_info=True)
            raise


class LLMInstance:
    """
    Wraps Google Gemini async client for calling chat completions.
    """
    def __init__(self):
        google_key = os.getenv("GOOGLE_API_KEY")
        if not google_key:
            logger.error("❌ GOOGLE_API_KEY is missing!")
            raise RuntimeError("GOOGLE_API_KEY environment variable is required")
        genai.configure(api_key=google_key)
        self.llm = genai.GenerativeModel("gemini-2.0-flash")

    async def invoke_llm(self, prompt: str):
        """
        Calls Gemini with a single user message.
        """
        try:
            response = await self.llm.generate_content_async(prompt)
            return response
        except Exception as e:
            logger.error(f"❌ LLM invocation failed: {e}", exc_info=True)
            raise

    async def invoke_llm_w_structure_output(self, prompt: str, output_type):
        """
        Calls Gemini with structured JSON output using response_schema.
        """
        try:
            import json
            generation_config = genai.types.GenerationConfig(
                response_mime_type="application/json",
                response_schema=output_type
            )
            response = await self.llm.generate_content_async(
                prompt,
                generation_config=generation_config
            )
            return response
        except Exception as e:
            logger.error(f"❌ LLM invocation failed: {e}", exc_info=True)
            raise
    
    def parse_response(self, response) -> Any:
        """
        Convert a Gemini response into the parsed output.
        For structured output, parses the JSON text into the expected format.
        """
        import json
        try:
            return json.loads(response.text)
        except Exception:
            return response.text

class ScrumService:
    def __init__(self, index_name="smart-scrum", credential_manager=None):
        """
        Initialize:
          - OpenSearch client
          - Embedder
          - LLMInstance
          - TranscriptIndexer
          - Retrieval (if you need it)
          - JiraService with CredentialManager
        
        Args:
            index_name: Name of the OpenSearch index
            credential_manager: CredentialManager instance for dynamic JIRA credentials
        """
        self.opensearch_client = get_opensearch_instance()
        self.index_name = index_name
        self.embedder = Embedder()
        self.retrieval = Retrieval(self.opensearch_client, self.index_name, self.embedder)
        self.llm = LLMInstance()
        self.indexer = TranscriptIndexer(self.opensearch_client, self.embedder) 
        self.global_summaries: Dict[str, Any] = {} # holds all the topic_lists for all files?
        self.prompt_dict = self.read_prompts()
        self.jira_service = JiraService(credential_manager=credential_manager)

    def read_prompts(self) -> dict:
        prompt_path = "src/smart_scrum_master/prompts.yaml"
        try:
            # Explicitly open with UTF-8 encoding to avoid decoding errors on Windows
            with open(prompt_path, "r", encoding="utf-8") as file:
                data = yaml.safe_load(file)
        except UnicodeDecodeError as ude:
            logger.error(f"❌ UnicodeDecodeError while reading '{prompt_path}': {ude}", exc_info=True)
            return {}
        except Exception as e:
            logger.error(f"❌ Failed to load or parse '{prompt_path}': {e}", exc_info=True)
            return {}

        prompts = data.get("prompts", [])
        prompt_dict: Dict[str, str] = {}
        for prompt in prompts:
            pid = prompt.get("id")
            content = prompt.get("content", "")
            if pid and isinstance(content, str):
                prompt_dict[pid] = content
            else:
                logger.warning(f"⚠️ Skipping invalid prompt entry: {prompt}")
        return prompt_dict
    
    def _check_if_already_indexed(self, filename: str) -> bool:
        """
        Check if a file is already indexed by looking in OpenSearch
        """
        try:
            query = {
                "query": {
                    "term": {
                        "transIds": filename
                    }
                },
                "size": 1
            }
            response = self.opensearch_client.search(index=self.index_name, body=query)
            return response['hits']['total']['value'] > 0
        except Exception as e:
            logger.error(f"❌ Error checking if {filename} is indexed: {e}")
            return False

    async def index_transcripts(self,
                                files: List[Tuple[str, str]],
                                chunk_size: int = 600,
                                overlap: int = 50
                                ) -> Tuple[List, Dict[str, List[str]]]:
        """
        Accepts a list of in-memory (filename, raw_text) tuples, not UploadFile.
        Delegates to TranscriptIndexer.index_transcripts(...) which returns a tuple.
        Always returns a tuple: (status_dict, chunked_tickets_dict).
        """
        # If nothing valid:
        if not files:
            status_error = {
                "status": "error",
                "message": "No valid transcript files to process."
            }
            return status_error, {}

        # Separate files into already indexed and new files
        files_to_index = []
        already_indexed_files = []
        
        for filename, raw_text in files:
            if self._check_if_already_indexed(filename):
                already_indexed_files.append((filename, raw_text))
                logger.info(f"📋 File {filename} already indexed, skipping indexing")
            else:
                files_to_index.append((filename, raw_text))

        # Step B: Run indexing only for new files
        try:
            if files_to_index:
                index_status, chunked_tickets = self.indexer.index_files(
                    files=files_to_index,
                    index_name=self.index_name,
                    chunk_size=chunk_size,
                    overlap=overlap
                )
            else:
                index_status = []
                chunked_tickets = {}
            
            # Add status for already indexed files
            for filename, _ in already_indexed_files:
                index_status.append({
                    "transId": filename,
                    "status": "success"
                })
                chunked_tickets[filename] = []  # Will be populated from global summaries if available
                
        except Exception as e:
            logger.error(f"❌ Exception in underlying index_transcripts: {e}", exc_info=True)
            status_error = [{
                "transId": name,
                "status": f"Error - Indexing failed: {e}"
            } for name, _ in files]
            return status_error, {}

        return index_status, chunked_tickets

    async def summarize_transcripts(self, files: List[Tuple[str, str]]) -> Dict:
        # If nothing valid:
        if not files:
            status_error = {
                "status": "error",
                "message": "No valid transcript files to process."
            }
            return status_error, {}

        # Separate files into already summarized and new files
        files_to_summarize = []
        already_summarized = {}
        
        for filename, raw_text in files:
            if filename in self.global_summaries:
                already_summarized[filename] = self.global_summaries[filename]
                logger.info(f"📋 Summary for {filename} already exists, using cached version")
            else:
                files_to_summarize.append((filename, raw_text))

        # Step B: Run summarizer only for new files
        try:
            if files_to_summarize:
                raw_summaries = get_summaries(files_to_summarize)
                if not isinstance(raw_summaries, dict):
                    raise ValueError(f"Unexpected return from get_summaries: {raw_summaries}")
            else:
                raw_summaries = {}
            
            # Combine new summaries with already existing ones
            raw_summaries.update(already_summarized)
            
        except Exception as e:
            logger.error(f"❌ Summarization failed: {e}", exc_info=True)
            raw_summaries = already_summarized  # At least return the cached ones

        self.global_summaries.update(raw_summaries) # extend the global summaries dict
        return raw_summaries
    
    def check_and_union_tickets_per_transcript(self, summaries, chunked_tickets):
        for fname, tickets in chunked_tickets.items():
            summary_tix = summaries.get(fname, {}).get("tickets_discussed", [])
            missing = set(tickets) - set(summary_tix)
            if missing:
                logger.warning(f"[WARN] {fname}: chunk-level tickets {missing} missing from summary.")
            if fname in self.global_summaries:
                self.global_summaries[fname]['tickets_discussed'] = list(set(tickets).union(summary_tix))

    # these functions do the preprocessing of the payloads
    async def fetch_jira_tickets(self, sprintIds: list, ticketIds: list, transIds: list, backlog: bool = False) -> list:
        # 1. IF transIDs given , then collect all ticks mentioned in transcript => self.global_summaries[transId]['tickets']
        for id in transIds:
            ticketIds.extend(self.global_summaries.get(id, {"tickets_discussed": []})['tickets_discussed'])
        tickets = self.jira_service.get_tickets(sprint_ids=sprintIds, ticket_ids=ticketIds, backlog=backlog)
        return tickets
    
    async def fetch_topics_for_transcripts(self, transIds: list) -> list:
        # this is called WHEN user selects "create tickets" on frontend and selects transcripts
        # NO JIRA - gets topics for each global_summary
        all_topics = []
        for id in transIds:
            all_topics.extend(self.global_summaries.get(id, {"topics_discussed": []})['topics_discussed'])
        return all_topics
        
    async def fetch_sprints(self, project: str) -> list:
        try:
            result = self.jira_service.get_all_sprints()
            return result if result else []
        except Exception as e:
            logger.error(f"Error occurred fetching sprints: {e}")
            return []
 

    def initialize_model():
        return