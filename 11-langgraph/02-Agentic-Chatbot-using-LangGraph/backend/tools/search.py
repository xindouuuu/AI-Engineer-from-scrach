import os

from langchain_core.tools import tool
from langchain_tavily import TavilySearch

if os.getenv("TAVILY_API_KEY"):
    search_tool = TavilySearch(
        max_results=5,
        topic="general",
        search_depth="advanced",
    )
else:

    @tool
    def search_tool(query: str) -> str:
        """Search the web for current events or information not in the model's knowledge."""
        return (
            "Web search API key is missing. "
            "Set the TAVILY_API_KEY environment variable."
        )
