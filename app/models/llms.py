import os
import logging
from agno.models.azure import AzureOpenAI
from agno.knowledge.embedder.azure_openai import AzureOpenAIEmbedder

logger = logging.getLogger(__name__)

def get_llm(llm='azure-4omini', temperature=0.0):
    """
    Get LLM 
    """
    logger.info('Selected LLM: %s', llm)
    if(llm=='azure-4o'):
        logger.info('Loading 4o')
        return AzureOpenAI(temperature=temperature,
                        id=os.getenv("AZURE_DEPLOYMENT_NAME"),
                        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
                        api_version="2024-08-01-preview",
                        timeout=50,
                        max_retries=1,
                        )
    elif(llm=='azure-4omini'):
        logger.info('Loading 4omini')
        return AzureOpenAI(temperature=temperature,
                        id=os.getenv("AZURE_DEPLOYMENT_NAME"),
                        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
                        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
                        api_version="2024-08-01-preview",
                        timeout=50,
                        max_retries=1,
                        # model_kwargs={'parallel_tool_calls': False}
                        )
