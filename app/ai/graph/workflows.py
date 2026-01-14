"""LangGraph workflow definition."""

from langgraph.graph import StateGraph, END

from app.ai.graph.nodes import (
    query_understanding_node,
    data_retrieval_node,
    calculation_node,
    analysis_node,
    response_generation_node,
)
from app.ai.graph.state import GraphState
from app.logging_config import get_logger

logger = get_logger(__name__)


def create_workflow() -> StateGraph:
    """
    Create the LangGraph workflow for AI chat.
    
    Returns:
        Configured StateGraph
    """
    # Create graph
    workflow = StateGraph(GraphState)

    # Add nodes
    workflow.add_node("understand_query", query_understanding_node)
    workflow.add_node("retrieve_data", data_retrieval_node)
    workflow.add_node("calculate_metrics", calculation_node)
    workflow.add_node("analyze", analysis_node)
    workflow.add_node("generate_response", response_generation_node)

    # Define edges (workflow flow)
    workflow.set_entry_point("understand_query")
    workflow.add_edge("understand_query", "retrieve_data")
    workflow.add_edge("retrieve_data", "calculate_metrics")
    workflow.add_edge("calculate_metrics", "analyze")
    workflow.add_edge("analyze", "generate_response")
    workflow.add_edge("generate_response", END)

    logger.info("langgraph_workflow_created")
    
    return workflow


# Compile the workflow
compiled_workflow = create_workflow().compile()


async def process_query(query: str, context: dict | None = None) -> str:
    """
    Process a user query through the AI workflow.
    
    Args:
        query: User query
        context: Additional context (conversation history, etc.)
        
    Returns:
        AI-generated response
    """
    logger.info("processing_query", query=query)
    
    # Initialize state
    initial_state: GraphState = {
        "query": query,
        "intent": "",
        "entities": {},
        "data": {},
        "calculations": {},
        "insights": [],
        "response": "",
        "messages": [],
        "context": context or {},
    }
    
    # Run workflow
    result = await compiled_workflow.ainvoke(initial_state)
    
    logger.info("query_processed", response_length=len(result.get("response", "")))
    
    return result.get("response", "I'm sorry, I couldn't process your query.")
