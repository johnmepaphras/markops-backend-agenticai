import os
import asyncio
from agno.agent import Agent, RunOutput
from app.models.llms import get_llm

llm = get_llm()

def get_agent():
    agent = Agent(
        model=llm,
        name='report-summary-agent',
        instructions="""
You are a senior marketing data analyst.

You will receive campaign performance data in Markdown format.

Your task:
- Analyze the metrics carefully
- Identify key insights
- Highlight trends and anomalies
- Provide a clear business summary
- Keep it concise but insightful
- Use bullet points where necessary
""",
        markdown=True,
    )
    return agent