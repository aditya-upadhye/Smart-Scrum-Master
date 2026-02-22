import os
class Environment:    
    # ------------------------
    # 🧠 LLM & Embedding Models
    # ------------------------
    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")                              # Google Gemini API key
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/text-embedding-004")  # Gemini embedding model
    EMBEDDING_DIMENSION = int(os.getenv("EMBEDDING_DIMENSION", "768"))        # Embedding vector size -- Gemini text-embedding-004: 768
    MAX_INPUT_TOKENS = int(os.getenv("MAX_INPUT_TOKENS", "80000"))            # Max input tokens for LLM
    LLM_MODEL = os.getenv("LLM_MODEL", "gemini/gemini-2.5-flash")             # Main LLM model
    LLM_MODEL_TIMEOUT_IN_SECONDS = int(os.getenv("LLM_MODEL_TIMEOUT_IN_SECONDS", 120))  # LLM timeout
    PER_CHUNK_TOKEN_LIMIT = int(os.getenv("PER_CHUNK_TOKEN_LIMIT", "3000"))        # Max tokens per chunk
    
    # ---------------------------
    # 🔍 OpenSearch Configuration
    # ---------------------------
    OPENSEARCH_HOST = os.getenv("OPENSEARCH_HOST", "localhost")               # OpenSearch host 
    OPENSEARCH_PORT = int(os.getenv("OPENSEARCH_PORT", "9200"))                    # OpenSearch port
    OPENSEARCH_USERNAME = os.getenv("OPENSEARCH_USERNAME", "admin")           # OpenSearch username
    OPENSEARCH_PASSWORD = os.getenv("OPENSEARCH_PASSWORD", "Rocket@123#!_")   # OpenSearch password
    OPENSEARCH_SIZE = int(os.getenv("OPENSEARCH_SIZE", "3"))                      # Max search results per query
    OPENSEARCH_INDEX = os.getenv("OPENSEARCH_INDEX", "smart_chat_documents")  # Default index
    
    # ---------------------------
    JIRA_TICKET_PREFIX = os.getenv("JIRA_TICKET_PREFIX", "BICY-")           # Jira ticket prefix