import asyncio

from app.ai.agents.base_agent import get_agent
from sqlalchemy.ext.asyncio import AsyncSession


class AIService:
    def __init__(
            self,
            session: AsyncSession,
        ):
        self.session = session
        self.agent = get_agent()

    async def handle_query(self, prompt: str):
        """Send query to Agno agent and return response."""
        response = await asyncio.to_thread(self.agent.run, prompt)
        return response