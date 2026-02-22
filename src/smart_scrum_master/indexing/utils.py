"""
Utility functions shared across the indexing module.
"""

from typing import List


def parse_ticket_list(tickets_str: str) -> List[str]:
    """
    Parse ticket IDs from DSPy output string format to list.
    Handles various formats like "['SS-123', 'SS-124']" or "SS-123, SS-124"
    
    Args:
        tickets_str: String representation of ticket IDs
        
    Returns:
        List of parsed ticket ID strings
    """
    if not tickets_str:
        return []
    
    try:
        # Try to parse as JSON list first
        if tickets_str.startswith('[') and tickets_str.endswith(']'):
            import ast
            return ast.literal_eval(tickets_str)
        
        # Handle comma-separated format
        tickets = [t.strip().strip('"\'') for t in tickets_str.split(',')]
        return [t for t in tickets if t]
        
    except Exception:
        # Fallback: split by common separators and filter
        import re
        tickets = re.findall(r'[A-Z]+-\d+', tickets_str)
        return tickets


def parse_topic_list(topics_str: str) -> List[str]:
    """
    Parse topics from DSPy output string format to list.
    Handles various formats like "['topic1', 'topic2']" or "topic1, topic2"
    
    Args:
        topics_str: String representation of topics
        
    Returns:
        List of parsed topic strings
    """
    if not topics_str:
        return []
    
    try:
        # Try to parse as JSON list first
        if topics_str.startswith('[') and topics_str.endswith(']'):
            import ast
            return ast.literal_eval(topics_str)
        
        # Handle comma-separated format
        topics = [t.strip().strip('"\'') for t in topics_str.split(',')]
        return [t for t in topics if t]
        
    except Exception:
        # Fallback: simple comma split
        return [t.strip() for t in topics_str.split(',') if t.strip()]