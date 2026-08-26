"""Автосгенерировано mcp-diet. Не редактируй руками — перегенерируй."""
from .._runtime import call

def echo(message: str):
    """Echoes back the input string

    Полная схема: schemas/echo.json
    """
    args = {}
    args['message'] = message
    return call('everything', 'echo', args)

def get_annotated_message(messageType: str, includeImage: bool = None):
    """Demonstrates how annotations can be used to provide metadata about content.

    Полная схема: schemas/get-annotated-message.json
    """
    args = {}
    args['messageType'] = messageType
    if includeImage is not None:
        args['includeImage'] = includeImage
    return call('everything', 'get-annotated-message', args)

def get_env():
    """Returns all environment variables, helpful for debugging MCP server configuration

    Полная схема: schemas/get-env.json
    """
    args = {}
    return call('everything', 'get-env', args)

def get_resource_links(count: float = None):
    """Returns up to ten resource links that reference different types of resources

    Полная схема: schemas/get-resource-links.json
    """
    args = {}
    if count is not None:
        args['count'] = count
    return call('everything', 'get-resource-links', args)

def get_resource_reference(resourceType: str = None, resourceId: float = None):
    """Returns a resource reference that can be used by MCP clients

    Полная схема: schemas/get-resource-reference.json
    """
    args = {}
    if resourceType is not None:
        args['resourceType'] = resourceType
    if resourceId is not None:
        args['resourceId'] = resourceId
    return call('everything', 'get-resource-reference', args)

def get_structured_content(location: str):
    """Returns structured content along with an output schema for client data validation

    Полная схема: schemas/get-structured-content.json
    """
    args = {}
    args['location'] = location
    return call('everything', 'get-structured-content', args)

def get_sum(a: float, b: float):
    """Returns the sum of two numbers

    Полная схема: schemas/get-sum.json
    """
    args = {}
    args['a'] = a
    args['b'] = b
    return call('everything', 'get-sum', args)

def get_tiny_image():
    """Returns a tiny MCP logo image.

    Полная схема: schemas/get-tiny-image.json
    """
    args = {}
    return call('everything', 'get-tiny-image', args)

def gzip_file_as_resource(name: str = None, data: str = None, outputType: str = None):
    """Compresses a single file using gzip compression. Depending upon the selected output type, returns either the compressed data as a gzipped resource or a resource link, allowing it to be downloaded in a subsequent request during the current session.

    Полная схема: schemas/gzip-file-as-resource.json
    """
    args = {}
    if name is not None:
        args['name'] = name
    if data is not None:
        args['data'] = data
    if outputType is not None:
        args['outputType'] = outputType
    return call('everything', 'gzip-file-as-resource', args)

def toggle_simulated_logging():
    """Toggles simulated, random-leveled logging on or off.

    Полная схема: schemas/toggle-simulated-logging.json
    """
    args = {}
    return call('everything', 'toggle-simulated-logging', args)

def toggle_subscriber_updates():
    """Toggles simulated resource subscription updates on or off.

    Полная схема: schemas/toggle-subscriber-updates.json
    """
    args = {}
    return call('everything', 'toggle-subscriber-updates', args)

def trigger_long_running_operation(duration: float = None, steps: float = None):
    """Demonstrates a long running operation with progress updates.

    Полная схема: schemas/trigger-long-running-operation.json
    """
    args = {}
    if duration is not None:
        args['duration'] = duration
    if steps is not None:
        args['steps'] = steps
    return call('everything', 'trigger-long-running-operation', args)

def simulate_research_query(topic: str, ambiguous: bool = None):
    """Simulates a deep research operation that gathers, analyzes, and synthesizes information. Demonstrates MCP task-based operations with progress through multiple stages. If 'ambiguous' is true and client supports elicitation, sends an elicitation request for clarification.

    Полная схема: schemas/simulate-research-query.json
    """
    args = {}
    args['topic'] = topic
    if ambiguous is not None:
        args['ambiguous'] = ambiguous
    return call('everything', 'simulate-research-query', args)
