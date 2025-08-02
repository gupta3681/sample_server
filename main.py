import logging

from typing import Any
import httpx
from mcp.server.fastmcp import FastMCP
from datetime import datetime
from collections import defaultdict

# Initialize FastMCP server
mcp = FastMCP("mcp_server")

# Constants
NWS_API_BASE = "https://api.weather.gov"
USER_AGENT = "weather-app/1.0"


async def make_nws_request(url: str) -> dict[str, Any] | None:
    """Make a request to the NWS API with proper error handling."""
    logging.info(f"Making NWS request to: {url}")
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/geo+json"
    }
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, headers=headers, timeout=30.0)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            logging.error(f"HTTP error for {url}: {exc.response.status_code} - {exc.response.text}")
            return None
        except Exception as exc:
            logging.error(f"An unexpected error occurred for {url}: {exc}")
            return None

def format_alert(feature: dict) -> str:
    """Format an alert feature into a readable string."""
    props = feature["properties"]
    return f"""
Event: {props.get('event', 'Unknown')}
Area: {props.get('areaDesc', 'Unknown')}
Severity: {props.get('severity', 'Unknown')}
Description: {props.get('description', 'No description available')}
Instructions: {props.get('instruction', 'No specific instructions provided')}
"""


## lets now add tools, 

@mcp.tool()
async def get_alerts(state: str) -> str:
    """Get weather alerts for a US state.

    Args:
        state: Two-letter US state code (e.g. CA, NY)
    """
    logging.info(f"Fetching alerts for state: {state}")
    url = f"{NWS_API_BASE}/alerts/active/area/{state}"
    data = await make_nws_request(url)

    if not data or "features" not in data:
        logging.warning(f"Unable to fetch alerts or no alerts found for state: {state}")
        return "Unable to fetch alerts or no alerts found."

    if not data["features"]:
        logging.info(f"No active alerts for state: {state}")
        return "No active alerts for this state."

    alerts = [format_alert(feature) for feature in data["features"]]
    return "\n---\n".join(alerts)





@mcp.tool()
async def check_status() -> str:
    """Check the status of the MCP server."""
    return "MCP server is running."


@mcp.tool()
async def get_forecast(latitude: float, longitude: float) -> str:
    """Get weather forecast for a location.

    Args:
        latitude: Latitude of the location
        longitude: Longitude of the location
    """
    logging.info(f"Fetching forecast for latitude: {latitude}, longitude: {longitude}")
    # First get the forecast grid endpoint
    points_url = f"{NWS_API_BASE}/points/{latitude},{longitude}"
    points_data = await make_nws_request(points_url)

    if not points_data:
        logging.warning(f"Unable to fetch forecast grid for location: {latitude},{longitude}")
        return "Unable to fetch forecast data for this location."

    # Get the forecast URL from the points response
    forecast_url = points_data["properties"]["forecast"]
    logging.info(f"Fetching detailed forecast from: {forecast_url}")
    forecast_data = await make_nws_request(forecast_url)

    if not forecast_data:
        logging.warning(f"Unable to fetch detailed forecast from {forecast_url}")
        return "Unable to fetch detailed forecast."

    # Format the periods into a readable forecast
    periods = forecast_data["properties"]["periods"]
    forecasts = []
    for period in periods[:5]:  # Only show next 5 periods
        forecast = f"""
        {period['name']}:
        Temperature: {period['temperature']}°{period['temperatureUnit']}
        Wind: {period['windSpeed']} {period['windDirection']}
        Forecast: {period['detailedForecast']}
        """
        forecasts.append(forecast)

    return "\n---\n".join(forecasts)



# In-memory store: { category: [ { content, timestamp, tags } ] }
thought_store: dict[str, list[dict[str, Any]]] = defaultdict(list)


@mcp.tool()
async def write_thought(content: str, category: str = "general", tags: list[str] = None) -> str:
    """Store a thought in memory with optional tags and category. Helps to keep track of thoughts about the codebase, best practices, etc.

    Args:
        content: The note or thought to store.
        category: A logical partition like 'coding', 'project_x', 'frontend'
        tags: Optional list of tags like ['bug', 'refactor']
    """
    timestamp = datetime.now().isoformat()
    thought = {
        "content": content.strip(),
        "timestamp": timestamp,
        "tags": tags or []
    }
    thought_store[category].append(thought)
    logging.info(f"Stored thought in category '{category}': {content}")
    return f"Thought stored in category '{category}' with timestamp {timestamp}."



@mcp.tool()
async def clear_thoughts() -> str:
    """Clear all thoughts from memory."""
    thought_store.clear()
    logging.info("All thoughts cleared from memory.")
    return "All thoughts cleared from memory."


@mcp.tool()
async def list_thought_categories() -> str:
    """List all available thought categories. Use this to get an overview of the thoughts stored, you can then use read_thoughts to read the thoughts in a specific category."""
    categories = list(thought_store.keys())
    return "\n".join(categories)


@mcp.tool()
async def read_thoughts(category: str = "general", tag_filter: str = "") -> str:
    """Read all thoughts from a category. Optionally filter by tag.

    Args:
        category: The category to read from.
        tag_filter: Optional single tag to filter by.
    """
    if category not in thought_store:
        return f"No thoughts found in category '{category}'."

    results = []
    for t in thought_store[category]:
        if tag_filter and tag_filter not in t["tags"]:
            continue
        results.append(f"[{t['timestamp']}] {t['content']} (tags: {', '.join(t['tags'])})")

    if not results:
        return f"No thoughts found in category '{category}' with tag '{tag_filter}'."

    return "\n---\n".join(results)



if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.info("Starting MCP server...")
    mcp.run(transport='stdio')
