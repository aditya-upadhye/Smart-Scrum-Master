from collections import defaultdict
import json
import logging
import dspy
import os
from typing import List, Tuple, Dict, Any
from smart_scrum_master.models import TranscriptResponseStatus, LlmChunkResponse
from smart_scrum_master.environment import Environment
from smart_scrum_master.indexing.utils import parse_ticket_list

from opensearchpy import OpenSearch, helpers

logger = logging.getLogger(__name__)


class ChunkAnalysisSignature(dspy.Signature):
    """Analyzes transcript chunks to extract ticket IDs and topic descriptions."""
    transcript_chunk = dspy.InputField(desc="Chunk of meeting transcript text to analyze")
    jira_prefix = dspy.InputField(desc="JIRA ticket prefix to identify ticket IDs (e.g., 'SS-', 'AUTO-')")
    ticket_ids = dspy.OutputField(desc="Array of exact JIRA ticket IDs mentioned in the chunk (e.g., ['SS-123', 'SS-124'])")
    one_word_description = dspy.OutputField(desc="Single word capturing the main topic of this chunk")

class ChunkAnalyzer(dspy.Module):
    """DSPy Module for analyzing transcript chunks to extract metadata."""
    
    def __init__(self):
        super().__init__()
        
        # DSPy is configured globally in main.py, no local configuration needed
        logger.info("ChunkAnalyzer using global DSPy configuration")
        self.analyzer = dspy.ChainOfThought(ChunkAnalysisSignature)
    
    def forward(self, transcript_chunk: str, jira_prefix: str):
        """
        Analyze a transcript chunk to extract ticket IDs and topic description.
        
        Args:
            transcript_chunk: Text content of the chunk
            jira_prefix: JIRA project prefix for identifying ticket IDs
            
        Returns:
            Result with ticket_ids (list) and one_word_description (str)
        """
        result = self.analyzer(
            transcript_chunk=transcript_chunk,
            jira_prefix=jira_prefix
        )
        
        return result


class TranscriptIndexer:
    def __init__(self,
                 opensearch_client: OpenSearch,
                 embedder):
        """
        - opensearch_client: OpenSearch client instance
        - embedder: must have .embed_chunks([str]) -> List[List[float]]
        """
        self.client = opensearch_client
        self.embedder = embedder
        
        # Initialize DSPy chunk analyzer
        self.chunk_analyzer = ChunkAnalyzer()
        logger.info("TranscriptIndexer initialized with DSPy ChunkAnalyzer")

    def _check_document_exists(self, index_name: str, filename: str) -> bool:
        """
        Check if documents with the given transId (filename) already exist in the index.
        Returns True if documents exist, False otherwise.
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
            response = self.client.search(index=index_name, body=query)
            exists = response['hits']['total']['value'] > 0
            if exists:
                logger.info(f"📋 Document {filename} already exists in index {index_name}")
            return exists
        except Exception as e:
            logger.error(f"❌ Error checking document existence for {filename}: {e}")
            return False

    def _ensure_index_exists(self, index_name: str):
        """
        If the index does not exist, create it with the following mapping:
          - text: text
          - chunk_id: keyword
          - source_file: keyword
          - word_start_index, word_end_index: integer
          - ticket_ids: keyword array
          - one_word_description: keyword
          - embedding_vector: dense_vector (dims=1536)
        """
        if not self.client.indices.exists(index=index_name):
            mapping = {
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                    "index": {
                        "knn": True,
                        "knn.space_type": "cosinesimil"
                    }
                },
                "mappings": {
                    "properties": {
                        "text": {"type": "text"},
                        "chunk": {"type": "integer"},
                        "transIds": {"type": "keyword"},
                        "word_start_index": {"type": "integer"},
                        "word_end_index": {"type": "integer"},
                        "ticketIds": {"type": "keyword"},
                        "one_word_description": {"type": "keyword"},
                        "embedding_vector": {
                            "type": "knn_vector",
                            "dimension": 768,
                            "method": {
                                "name": "hnsw",
                                "space_type": "cosinesimil",
                                "engine": "lucene",
                                "parameters": {
                                    "ef_construction": 100,
                                    "m": 16
                                }
                            }
                        } 
                    }
                }
            }
            try:
                self.client.indices.create(index=index_name, body=mapping)
                logger.info(f"🆕 Created OpenSearch index: {index_name}")
            except Exception as e:
                logger.error(f"❌ Failed to create index {index_name}: {e}", exc_info=True)
                raise

    @staticmethod
    def _chunk_text(full_text: str,
                    chunk_size_words: int = 200,
                    overlap_words: int = 50) -> List[Dict[str, Any]]:
        """
        Split full_text into overlapping chunks of chunk_size_words, with overlap_words overlap.
        Returns a list of dicts:
          { "chunk_id": str, "text": str, "word_start_index": int, "word_end_index": int }
        """
        words = full_text.split()
        total_words = len(words)
        chunks = []
        chunk_id_seq = 0
        start = 0

        while start < total_words:
            end = min(start + chunk_size_words, total_words)
            chunk_words = words[start:end]
            chunk_text = " ".join(chunk_words)
            chunks.append({
                "chunk_id": chunk_id_seq,
                "text": chunk_text,
                "word_start_index": start,
                "word_end_index": end - 1
            })
            chunk_id_seq += 1
            start = start + chunk_size_words - overlap_words

        logger.info(f"🔪 Split text into {len(chunks)} chunks")
        return chunks


    def index_files(self,
                    files: List[Tuple[str, str]],
                    index_name: str,
                    chunk_size: int = 200,
                    overlap: int = 50,
                    ) -> Tuple[List, Dict[str, List[str]]]:
        """
        - files: list of (filename, raw_text) tuples (already parsed from bytes)
        - index_name: target OpenSearch index name
        - chunk_size, overlap: chunking parameters

        Returns:
          (status_dict, chunked_tickets_per_file)
            status_dict = {
              "transId": name,
              "status": "success",
            }
            chunked_tickets_per_file = { filename: [ticket_ids found in chunks] }
        """
        # 1) Make sure index exists
        self._ensure_index_exists(index_name)

        all_actions = []
        indexed_files = []
        skipped_files = []
        tickets_per_file: Dict[str, List[str]] = {}

        for filename, raw_text in files:
            logger.info(f"🔍 Processing file: {filename}")
            
            # Check if document already exists
            if self._check_document_exists(index_name, filename):
                logger.info(f"⏭️ Skipping {filename} - already indexed")
                skipped_files.append(filename)
                tickets_per_file[filename] = []
                continue
            
            # 2) Chunk the text
            chunks = self._chunk_text(
                full_text=raw_text,
                chunk_size_words=chunk_size,
                overlap_words=overlap
            )

            tickets_per_file[filename] = []
            chunk_texts = [c["text"] for c in chunks]

            # 3) Embed all chunks — skip this file if embedding fails
            try:
                embeddings = self.embedder.embed_chunks(chunk_texts)
            except Exception as embed_err:
                logger.error(f"❌ Embedding failed for {filename}, skipping indexing: {embed_err}")
                skipped_files.append(filename)
                continue

            # 4) For each chunk: use DSPy module to extract ticket IDs & one-word description
            for i, chunk in enumerate(chunks):
                chunk_text = chunk["text"]
                embedding_vector = embeddings[i]

                # Use DSPy module instead of direct LLM call (chunk_prompt is no longer needed)
                ticket_ids = []
                one_word_desc = ""
                try:
                    result = self.chunk_analyzer.forward(
                        transcript_chunk=chunk_text[:1000],  # Truncate to avoid token limits
                        jira_prefix=Environment.JIRA_TICKET_PREFIX
                    )
                    
                    # Parse the DSPy result
                    ticket_ids = parse_ticket_list(result.ticket_ids)
                    one_word_desc = str(result.one_word_description).strip()
                    
                except Exception as e:
                    # Never error if extraction fails; just use empty lists/strings
                    logger.warning(f"DSPy chunk analysis failed for chunk {i} in {filename}: {e}")
                    ticket_ids = []
                    one_word_desc = ""

                # Collect unique tickets for the file
                for t in ticket_ids:
                    if t not in tickets_per_file[filename]:
                        tickets_per_file[filename].append(t)

                # Build indexing action
                action = {
                    "_index": index_name,
                    "_source": {
                        "text": chunk_text,
                        "chunk": chunk["chunk_id"],
                        "transIds": filename,
                        "word_start_index": chunk["word_start_index"],
                        "word_end_index": chunk["word_end_index"],
                        "ticketIds": ticket_ids,
                        "one_word_description": one_word_desc,
                        "embedding_vector": embedding_vector
                    }
                }
                all_actions.append(action)

            indexed_files.append(filename)

        # 5) Bulk‐index all chunk documents
        if all_actions:
            try:
                helpers.bulk(self.client, all_actions)
                logger.info(f"📥 Bulk-indexed {len(all_actions)} chunks into '{index_name}'")
            except Exception as e:
                logger.error(f"❌ Bulk indexing failed: {e}", exc_info=True)
                raise

        # Create status for all files (indexed + skipped)
        all_processed_files = indexed_files + skipped_files
        status = [TranscriptResponseStatus(transId=name, 
                status="success" if name in all_processed_files else "error") for name, _ in files]
        return status, tickets_per_file