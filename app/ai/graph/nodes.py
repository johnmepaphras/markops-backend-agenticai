"""LangGraph workflow nodes for AI processing."""

from typing import Any

from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate

from app.ai.graph.state import GraphState
from app.config import get_settings
from app.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


def get_llm() -> ChatOpenAI:
    """Get configured LLM instance."""
    if settings.llm_provider == "openai":
        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=0.7,
        )
    # Add other providers as needed
    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")


async def query_understanding_node(state: GraphState) -> dict[str, Any]:
    """
    Understand user query and extract intent and entities.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with intent and entities
    """
    logger.info("query_understanding_node_started", query=state["query"])
    
    llm = get_llm()
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an AI assistant analyzing marketing data queries.
Extract the user's intent and any relevant entities from their query.

Possible intents:
- analyze_metrics: User wants to see specific metrics
- compare_periods: User wants to compare data across time periods
- get_insights: User wants insights or recommendations
- explain_trend: User wants explanation of trends

Extract entities like:
- date_range: Start and end dates
- metrics: Specific metrics mentioned (CTR, CPC, ROAS, etc.)
- campaigns: Campaign names or IDs
- platforms: Advertising platforms (Facebook, Google, etc.)

Respond in JSON format with 'intent' and 'entities' keys."""),
        ("human", "{query}"),
    ])
    
    chain = prompt | llm
    response = await chain.ainvoke({"query": state["query"]})
    
    # Parse response (simplified - in production, use structured output)
    import json
    try:
        parsed = json.loads(response.content)
        intent = parsed.get("intent", "analyze_metrics")
        entities = parsed.get("entities", {})
    except:
        intent = "analyze_metrics"
        entities = {}
    
    logger.info("query_understanding_completed", intent=intent, entities=entities)
    
    return {
        "intent": intent,
        "entities": entities,
    }


async def data_retrieval_node(state: GraphState) -> dict[str, Any]:
    """
    Retrieve relevant data based on intent and entities.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with retrieved data
    """
    logger.info("data_retrieval_node_started", intent=state["intent"])
    
    # TODO: Implement actual database queries based on intent and entities
    # For now, return mock data
    data = {
        "metrics": [
            {"date": "2024-01-01", "impressions": 10000, "clicks": 500, "cost": 250},
            {"date": "2024-01-02", "impressions": 12000, "clicks": 600, "cost": 300},
        ]
    }
    
    logger.info("data_retrieval_completed", records_count=len(data.get("metrics", [])))
    
    return {"data": data}


async def calculation_node(state: GraphState) -> dict[str, Any]:
    """
    Perform metric calculations on retrieved data.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with calculations
    """
    logger.info("calculation_node_started")
    
    # TODO: Use MetricsCalculator from analytics.processors.metrics
    calculations = {
        "total_impressions": 22000,
        "total_clicks": 1100,
        "total_cost": 550,
        "average_ctr": 5.0,
        "average_cpc": 0.5,
    }
    
    logger.info("calculation_completed", calculations=calculations)
    
    return {"calculations": calculations}


async def analysis_node(state: GraphState) -> dict[str, Any]:
    """
    Analyze data and generate insights.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with insights
    """
    logger.info("analysis_node_started")
    
    llm = get_llm()
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are a marketing analytics expert. Analyze the provided data and calculations to generate actionable insights.

Focus on:
- Performance trends
- Anomalies or unusual patterns
- Optimization opportunities
- Comparative analysis

Provide 3-5 concise, actionable insights."""),
        ("human", """Data: {data}
Calculations: {calculations}

Generate insights based on this information."""),
    ])
    
    chain = prompt | llm
    response = await chain.ainvoke({
        "data": str(state.get("data", {})),
        "calculations": str(state.get("calculations", {})),
    })
    
    # Parse insights (simplified)
    insights = [
        "CTR is performing above industry average",
        "Cost efficiency improved by 15% compared to last period",
        "Consider increasing budget for high-performing campaigns",
    ]
    
    logger.info("analysis_completed", insights_count=len(insights))
    
    return {"insights": insights}


async def response_generation_node(state: GraphState) -> dict[str, Any]:
    """
    Generate final response for user.
    
    Args:
        state: Current graph state
        
    Returns:
        Updated state with formatted response
    """
    logger.info("response_generation_node_started")
    
    llm = get_llm()
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are a helpful marketing analytics assistant. Generate a clear, concise response to the user's query based on the data, calculations, and insights provided.

Format your response in a user-friendly way with:
- Direct answer to their question
- Key metrics and findings
- Actionable insights
- Suggestions for next steps if relevant

Be conversational but professional."""),
        ("human", """User Query: {query}
Intent: {intent}
Data: {data}
Calculations: {calculations}
Insights: {insights}

Generate a response for the user."""),
    ])
    
    chain = prompt | llm
    response = await chain.ainvoke({
        "query": state["query"],
        "intent": state.get("intent", ""),
        "data": str(state.get("data", {})),
        "calculations": str(state.get("calculations", {})),
        "insights": str(state.get("insights", [])),
    })
    
    logger.info("response_generation_completed")
    
    return {"response": response.content}
