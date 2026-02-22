import json
import os
import logging
import dspy
from typing import List, Tuple, Dict, Any
from smart_scrum_master.models import LlmSummaryResponse
from smart_scrum_master.environment import Environment
from smart_scrum_master.indexing.utils import parse_ticket_list, parse_topic_list

logger = logging.getLogger(__name__)


class TranscriptSummarySignature(dspy.Signature):
    """Summarizes meeting transcripts and generates lists of structured output."""
    transcript_snippet = dspy.InputField(desc="Snippet of meeting transcript to summarize")
    jira_prefix = dspy.InputField(desc="JIRA ticket prefix to identify ticket IDs")
    title = dspy.OutputField(desc="Short meeting title")
    description = dspy.OutputField(desc="Two-sentence overview of the meeting")
    tickets_discussed = dspy.OutputField(desc="List of exact ticket IDs discussed (e.g., ['BICY-123', 'BICY-124'])")
    topics_discussed = dspy.OutputField(desc="Array of main topics/themes mentioned")
    full_summary = dspy.OutputField(desc="Multi-sentence paragraph summarizing key points and decisions")


class TranscriptSummarizer(dspy.Module):
    """DSPy Module for generating structured summaries of meeting transcripts."""
    
    def __init__(self):
        super().__init__()
        self.summarize = dspy.ChainOfThought(TranscriptSummarySignature)
    
    def forward(self, transcript_snippet: str, jira_prefix: str):
        """
        Generate a structured summary of a transcript snippet.
        
        Args:
            transcript_snippet: Text content of the meeting transcript
            jira_prefix: JIRA project prefix for identifying ticket IDs
            
        Returns:
            Summary with title, description, tickets_discussed, topics_discussed, full_summary
        """
        result = self.summarize(
            transcript_snippet=transcript_snippet,
            jira_prefix=jira_prefix
        )
        
        return result


def get_summaries(transcripts: List[Tuple[str, str]]) -> Dict[str, Any]:
    """
    For each (filename, raw_text):
      - Use DSPy Module to produce a structured summary with:
          title, description, tickets_discussed, topics_discussed, full_summary
      - Return a dict: { filename: { ... } }
    
    DSPy configuration is expected to be set up globally.
    """
    summaries: Dict[str, Any] = {}
    
    # Ensure DSPy is configured (check and reconfigure if needed)
    try:
        # Check if LM is configured
        current_lm = dspy.settings.lm
        if current_lm is None:
            logger.warning("DSPy LM not configured, configuring now...")
            google_api_key = os.getenv("GOOGLE_API_KEY")
            if not google_api_key:
                logger.error("❌ GOOGLE_API_KEY is missing!")
                raise RuntimeError("GOOGLE_API_KEY environment variable is required")
            
            dspy_lm = dspy.LM(model="gemini/gemini-2.0-flash", api_key=google_api_key, max_tokens=4000, cache=True)
            dspy.settings.configure(lm=dspy_lm)
            logger.info("✅ DSPy configured for summarization with model: gemini-2.0-flash")
        else:
            logger.info("Using existing DSPy configuration for summarization")
    except Exception as e:
        logger.error(f"Failed to configure DSPy: {e}")
        raise
    
    # Initialize the DSPy module
    summarizer = TranscriptSummarizer()

    for filename, content in transcripts:
        logger.info(f"  📝 Summarizing file: {filename}")
        snippet = content[:15000]  # Check that this is larger than chunk size

        try:
            # Use DSPy module to generate summary using global configuration
            result = summarizer.forward(
                transcript_snippet=snippet,
                jira_prefix=Environment.JIRA_TICKET_PREFIX
            )
            
            # Convert DSPy result to the expected format
            parsed = {
                "title": result.title,
                "description": result.description,
                "tickets_discussed": parse_ticket_list(result.tickets_discussed),
                "topics_discussed": parse_topic_list(result.topics_discussed),
                "full_summary": result.full_summary
            }
            
        except Exception as e:
            logger.error(f"    ❌ DSPy summary generation failed for {filename}: {e}", exc_info=True)
            parsed = {
                "title": "",
                "description": "",
                "tickets_discussed": [],
                "topics_discussed": [],
                "full_summary": ""
            }

        summaries[filename] = parsed

    return summaries


def clean_summaries(raw_summaries: Dict[str, Any]) -> Dict:
    """
    Currently a passthrough—expand if you need post-processing.
    """
    return{k: s['full_summary'] for k, s in raw_summaries.items()}


def check_ticket_and_summary(summaries: Dict[str, Any],
                             chunked_tickets: Dict[str, List[str]]):
    """
    Warn if chunk-level ticket IDs are missing from the file-level summary.
    """
    for fname, tickets in chunked_tickets.items():
        summary_tix = summaries.get(fname, {}).get("tickets_discussed", [])
        missing = set(tickets) - set(summary_tix)
        if missing:
            logger.warning(f"[WARN] {fname}: chunk-level tickets {missing} missing from summary.")
    
