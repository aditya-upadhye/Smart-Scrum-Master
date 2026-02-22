# Content-Type for request and response
REQUEST = "application/smart-scrum-request-v1+json"
RESPONSE = "application/smart-scrum-response-v1+json"

# Default responses for standard HTTP status codes
responses = {
    400: {"description": "Invalid file format or missing input"},
    500: {"description": "Internal server error during"},
}
