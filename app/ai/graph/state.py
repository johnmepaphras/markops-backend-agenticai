"""LangGraph state definition for AI workflows."""

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class GraphState(TypedDict):
    """State for the LangGraph workflow."""

    # User query
    query: str
    
    # Detected intent (e.g., "analyze_metrics", "compare_campaigns", "get_insights")
    intent: str
    
    # Extracted entities (e.g., date ranges, campaign names, metrics)
    entities: dict
    
    # Retrieved data from database
    data: dict
    
    # Calculated metrics
    calculations: dict
    
    # Generated insights
    insights: list[str]
    
    # Final response
    response: str
    
    # Conversation history
    messages: Annotated[list, add_messages]
    
    # Additional context
    context: dict
