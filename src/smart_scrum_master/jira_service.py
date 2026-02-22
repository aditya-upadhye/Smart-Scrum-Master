import base64
import json
import logging
import os
from typing import List, Tuple, Optional, Dict, Any

import dspy
import requests

logger = logging.getLogger(__name__)
JIRA_BASE_URL = "https://gradeupemail.atlassian.net/"
EMAIL        = "gradeupemail@gmail.com"
API_TOKEN    = os.getenv("JIRA_API_TOKEN", "")
PROJECT_KEY  = "SCRUM"

# Use Basic auth for Atlassian Cloud (email:api_token base64-encoded)
_basic = base64.b64encode(f"{EMAIL}:{API_TOKEN}".encode()).decode()
HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Authorization": f"Basic {_basic}"
}


class JqlGenerationSignature(dspy.Signature):
    """Generate a valid JQL query for Jira ticket retrieval."""

    project_key = dspy.InputField(desc="Active Jira project key, e.g. BICY")
    intent = dspy.InputField(desc="High-level intent such as search_tickets, backlog_lookup, sprint_lookup")
    filters = dspy.InputField(desc="JSON encoded filters including sprints, epics, versions, query text, backlog flag, etc")
    fallback = dspy.InputField(desc="Baseline JQL that is known to work; refine or reuse it.")
    jql = dspy.OutputField(desc="Final JQL string only. Do not include explanations or markdown.")


class JiraService:
    """
    JIRA Service with dynamic credential support using Bearer token authentication.
    
    Uses CredentialManager to retrieve credentials dynamically,
    supporting both stored credentials and environment variables.
    """
    
    def __init__(self, credential_manager=None):
        """
        Initialize JiraService with optional CredentialManager.
        
        Args:
            credential_manager: CredentialManager instance for dynamic credentials.
        """
        self.credential_manager = credential_manager
        self._jql_generator = None
        logger.info("JiraService initialized with dynamic credential support")
    
    def _get_auth_headers(self) -> Tuple[str, dict, str]:
        """
        Get authentication headers and base URL from active credentials.
        
        Returns:
            Tuple of (base_url, headers, project_key)
            Headers include Bearer token authentication.
        
        Raises:
            RuntimeError: If no credentials are available
        """
        if self.credential_manager:
            credentials = self.credential_manager.get_active_credentials()
            if credentials:
                base_url = credentials['base_url'].rstrip('/')
                # Atlassian Cloud uses Basic auth: base64(email:api_token)
                token = base64.b64encode(
                    f"{credentials['email']}:{credentials['api_token']}".encode()
                ).decode()
                headers = {
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Authorization": f"Basic {token}"
                }
                logger.debug(f"Using dynamic credentials for {credentials.get('email', 'user')}")
                return base_url, headers, credentials['project_key']
        
        raise RuntimeError("No credentials available. Please configure JIRA credentials.")

    def _ensure_jql_generator(self):
        """Instantiate the DSPy Chain of Thought generator on demand."""
        if self._jql_generator is None:
            try:
                self._jql_generator = dspy.ChainOfThought(JqlGenerationSignature)
                logger.info("jql_generator_initialized with strategy: chain_of_thought")
            except Exception as exc:
                logger.warning(f"jql_generator_init_failed: {str(exc)}")
                self._jql_generator = None
                return None
        return self._jql_generator

    def _generate_jql_query(
        self,
        *,
        project_key: str,
        intent: str,
        fallback: str,
        filters: Dict[str, Any]
    ) -> str:
        """Generate a JQL query using DSPy with a safe fallback."""
        generator = self._ensure_jql_generator()
        if generator is None:
            return fallback

        try:
            payload = json.dumps(filters, default=str, ensure_ascii=True)
            prediction = generator(
                project_key=project_key,
                intent=intent,
                filters=payload,
                fallback=fallback
            )
            candidate = (getattr(prediction, "jql", "") or "").strip()
            if not candidate:
                raise ValueError("empty output")

            sanitized = " ".join(candidate.split())
            if project_key not in sanitized:
                raise ValueError("project key missing")

            return sanitized
        except Exception as exc:
            logger.warning(
                "jql_generation_failed",
                intent=intent,
                error=str(exc)
            )
            return fallback
    
    def get_epic_link_field_id(self) -> str:
        """
        Returns the custom field ID for 'Epic Link'.
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/api/2/field"
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()

        for field in response.json():
            if field.get("name") == "Epic Link":
                return field["id"]

        raise RuntimeError("Could not find 'Epic Link' field.")

    def run_search(self, jql: str, max_results: int = 50, start_at: int = 0) -> List[dict]:
        """
        Executes a JQL query and returns up to max_results issues.
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/api/2/search"
        all_issues = []
        original_max_results = max_results
        
        while len(all_issues) < original_max_results:
            remaining = original_max_results - len(all_issues)
            current_batch_size = min(remaining, 50)
            
            params = {
                "jql": jql,
                "startAt": start_at,
                "maxResults": current_batch_size,
                "fields": "summary,description,assignee"
            }
            response = requests.get(url, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            batch_issues = data.get("issues", [])
            for issue in batch_issues:
                assignee_data = issue["fields"].get("assignee")
                assignee_name = assignee_data.get("displayName") if assignee_data else None
                
                all_issues.append({
                    "ticketId": issue["key"],
                    "title": issue["fields"]["summary"],
                    "description": issue["fields"].get("description", ""),
                    "assignee": assignee_name
                })

            if len(batch_issues) < current_batch_size or len(all_issues) >= original_max_results:
                break
            start_at += current_batch_size

        return all_issues[:original_max_results]
    
    def search_tickets(
        self,
        query: Optional[str] = None,
        ticket_ids: Optional[List[str]] = None,
        max_results: int = 50
    ) -> List[dict]:
        """
        Search JIRA tickets by text query or specific ticket IDs.
        
        Args:
            query: Text to search in summary and description
            ticket_ids: Specific ticket IDs to fetch
            max_results: Maximum number of results to return
            
        Returns:
            List of ticket dictionaries with ticketId, title, description, and jiraUrl
        """
        base_url, headers, project_key = self._get_auth_headers()
        
        # If specific ticket IDs are provided, fetch them directly
        if ticket_ids:
            results = []
            for ticket_id in ticket_ids:
                try:
                    url = f"{base_url}/rest/api/2/issue/{ticket_id}"
                    params = {"fields": "summary,description"}
                    response = requests.get(url, headers=headers, params=params, timeout=15)
                    response.raise_for_status()
                    data = response.json()
                    
                    results.append({
                        "ticketId": data["key"],
                        "title": data["fields"]["summary"],
                        "description": data["fields"].get("description") or "",
                        "jiraUrl": f"{base_url}/browse/{data['key']}"
                    })
                except Exception as e:
                    logger.warning(f"Failed to fetch ticket {ticket_id}: {e}")
                    continue
            return results
        
        # Build JQL query for text search
        query_type = "recent"
        if query:
            query_upper = query.upper().strip()
            if '-' in query_upper or query_upper.startswith(project_key):
                fallback_jql = (
                    f'project = "{project_key}" '
                    f'AND (key = "{query_upper}" OR summary ~ "{query}") '
                    "ORDER BY created DESC"
                )
                query_type = "ticket_id"
            else:
                fallback_jql = (
                    f'project = "{project_key}" '
                    f'AND text ~ "{query}" ORDER BY created DESC'
                )
                query_type = "text_search"
        else:
            fallback_jql = f'project = "{project_key}" ORDER BY created DESC'

        jql = self._generate_jql_query(
            project_key=project_key,
            intent="search_tickets",
            fallback=fallback_jql,
            filters={
                "query": query,
                "query_type": query_type,
                "max_results": max_results
            }
        )

        logger.info(f"searching_jira_tickets with jql: {jql}, query_type: {query_type}")
        
        # Execute search
        url = f"{base_url}/rest/api/2/search"
        all_issues = []
        start_at = 0
        
        while len(all_issues) < max_results:
            remaining = max_results - len(all_issues)
            current_batch_size = min(remaining, 50)
            
            params = {
                "jql": jql,
                "startAt": start_at,
                "maxResults": current_batch_size,
                "fields": "summary,description"
            }
            
            try:
                response = requests.get(url, headers=headers, params=params, timeout=30)
                response.raise_for_status()
                data = response.json()
                
                batch_issues = data.get("issues", [])
                for issue in batch_issues:
                    assignee_data = issue["fields"].get("assignee")
                    assignee_name = assignee_data.get("displayName") if assignee_data else None
                    
                    all_issues.append({
                        "ticketId": issue["key"],
                        "title": issue["fields"]["summary"],
                        "description": issue["fields"].get("description") or "",
                        "jiraUrl": f"{base_url}/browse/{issue['key']}",
                        "assignee": assignee_name
                    })
                
                if len(batch_issues) < current_batch_size:
                    break
                start_at += current_batch_size
            except Exception as e:
                logger.error(f"Failed to search JIRA tickets: {e}")
                raise
        
        return all_issues[:max_results]

    def get_tickets(
        self,
        sprint_ids: List[str] = None,
        ticket_ids: List[str] = None,
        epic_keys: List[str] = None,
        version_ids: List[str] = None,
        backlog: bool = False,
        include_assignments: bool = False
    ) -> List[dict]:
        """
        Fetch tickets based on any combination of filters.
        
        Args:
          • sprint_ids: list of sprint-name strings (e.g. ["SS Sprint 1", "SS Sprint 2"])
          • ticket_ids: list of Jira keys (e.g. ["SS-10", "SS-9"])
          • epic_keys: list of epic keys (e.g. ["BICY-100"])
          • version_ids: list of version IDs
          • backlog: if True, include backlog issues (sprint IS EMPTY)
          • include_assignments: if True, include sprint/epic/version assignment info

        Returns the UNION of all matching issues, with duplicates removed.
        """
        base_url, headers, project_key = self._get_auth_headers()
        results: List[dict] = []
        seen_keys = set()

        # Get Epic Link field ID - not available on team-managed projects, gracefully skip
        epic_link_field = None
        try:
            epic_link_field = self.get_epic_link_field_id()
        except (RuntimeError, Exception) as e:
            # Team-managed Jira Cloud projects don't have 'Epic Link'; use 'parent' instead
            logger.debug(f"Epic Link field not available (team-managed project?): {e}")

        # Determine fields to fetch - always include epic for analytics
        fields = "summary,description,assignee"
        if epic_link_field:
            fields += f",{epic_link_field}"
        
        if include_assignments:
            fields += ",sprint,fixVersions"

        if ticket_ids:
            for key in ticket_ids:
                try: 
                    url = f"{base_url}/rest/api/2/issue/{key}"
                    params = {"fields": fields}
                    resp = requests.get(url, headers=headers, params=params, timeout=15)
                    resp.raise_for_status()
                    data = resp.json()
                    ticket = self._parse_ticket(data, epic_link_field, include_assignments)
                    if ticket["ticketId"] not in seen_keys:
                        seen_keys.add(ticket["ticketId"])
                        results.append(ticket)
                except Exception as e:
                    logger.warning(f"Failed to fetch ticket {key}: {e}")
                    continue

        # Build JQL queries - handle backlog separately if combined with other sprint filters
        queries_to_run = []
        
        # Query 1: Non-backlog filters
        if sprint_ids or epic_keys or version_ids or (not backlog and not ticket_ids):
            jql_parts = [f'project = "{project_key}"']

            if sprint_ids:
                # Jira Cloud JQL requires quoted sprint names, not numeric IDs.
                # e.g.  sprint IN ("Sprint 1", "Sprint 2")  — NOT sprint IN (2)
                try:
                    all_sprints = self.get_all_sprints()
                    id_to_name = {s['sprintId']: s['sprintName'] for s in all_sprints}
                    sprint_terms = []
                    for sid in sprint_ids:
                        name = id_to_name.get(str(sid))
                        if name:
                            # Escape any embedded quotes in the name
                            safe_name = name.replace('"', '\\"')
                            sprint_terms.append(f'"{safe_name}"')
                        else:
                            sprint_terms.append(str(sid))  # fallback: raw ID
                    sprint_list = ", ".join(sprint_terms)
                except Exception as e:
                    logger.warning(f"Could not resolve sprint names, falling back to IDs: {e}")
                    sprint_list = ", ".join([str(s) for s in sprint_ids])
                jql_parts.append(f'sprint IN ({sprint_list})')

            if epic_keys and epic_link_field:
                quoted_epics = ", ".join([f'"{key}"' for key in epic_keys])
                jql_parts.append(f'"{epic_link_field}" IN ({quoted_epics})')

            if version_ids:
                quoted_versions = ", ".join(version_ids)
                jql_parts.append(f'fixVersion IN ({quoted_versions})')

            fallback_jql = " AND ".join(jql_parts) + " ORDER BY created DESC"
            queries_to_run.append(
                self._generate_jql_query(
                    project_key=project_key,
                    intent="filtered_ticket_search",
                    fallback=fallback_jql,
                    filters={
                        "sprint_ids": sprint_ids,
                        "epic_keys": epic_keys,
                        "version_ids": version_ids,
                        "backlog": False,
                        "include_assignments": include_assignments
                    }
                )
            )

        # Query 2: Backlog query (separate to avoid conflicts)
        if backlog:
            backlog_jql_parts = [f'project = "{project_key}"', 'sprint IS EMPTY']

            if epic_keys and epic_link_field:
                quoted_epics = ", ".join([f'"{key}"' for key in epic_keys])
                backlog_jql_parts.append(f'"{epic_link_field}" IN ({quoted_epics})')

            if version_ids:
                quoted_versions = ", ".join(version_ids)
                backlog_jql_parts.append(f'fixVersion IN ({quoted_versions})')

            fallback_backlog_jql = " AND ".join(backlog_jql_parts) + " ORDER BY created DESC"
            queries_to_run.append(
                self._generate_jql_query(
                    project_key=project_key,
                    intent="backlog_ticket_search",
                    fallback=fallback_backlog_jql,
                    filters={
                        "epic_keys": epic_keys,
                        "version_ids": version_ids,
                        "backlog": True,
                        "include_assignments": include_assignments
                    }
                )
            )
        
        # Execute all JQL queries
        for jql in queries_to_run:
            try:
                logger.info(f"Executing JQL: {jql}")
                issues = self.run_search_with_fields(jql, fields)
                for data in issues:
                    ticket = self._parse_ticket(data, epic_link_field, include_assignments)
                    if ticket["ticketId"] not in seen_keys:
                        seen_keys.add(ticket["ticketId"])
                        results.append(ticket)
            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 410:
                    # 410 Gone: /rest/api/2/search is not supported for team-managed
                    # Jira Cloud projects.  Use the Agile API as a full fallback.
                    logger.warning(
                        f"JQL search returned 410 (team-managed project). "
                        f"Falling back to Agile API. sprint_ids={sprint_ids}"
                    )
                    if sprint_ids:
                        # Filter by specific sprints via sprint issues endpoint
                        for sid in sprint_ids:
                            for data in self.get_sprint_issues(str(sid), fields):
                                ticket = self._parse_ticket(data, epic_link_field, include_assignments)
                                if ticket["ticketId"] not in seen_keys:
                                    seen_keys.add(ticket["ticketId"])
                                    results.append(ticket)
                    else:
                        # No sprint filter — fetch all issues from the board
                        for data in self.get_board_issues(fields=fields):
                            ticket = self._parse_ticket(data, epic_link_field, include_assignments)
                            if ticket["ticketId"] not in seen_keys:
                                seen_keys.add(ticket["ticketId"])
                                results.append(ticket)
                else:
                    logger.warning(f"Failed to search with JQL: {e}")
            except Exception as e:
                logger.warning(f"Failed to search with JQL: {e}")

        return results

    def get_board_issues(self, fields: str = "summary,description,assignee", max_results: int = 200) -> List[dict]:
        """
        Fetch all issues from the first available board using the Agile API.

        Used as a fallback for team-managed Jira Cloud projects where
        /rest/api/2/search returns 410 Gone even for plain project queries.

        Returns:
            List of raw Jira issue dicts (same structure as /rest/api/2/search)
        """
        base_url, headers, project_key = self._get_auth_headers()

        # Get the first available board
        try:
            boards = self.get_all_boards(project_key)
            if not boards:
                # Try global board search (team-managed projects)
                resp = requests.get(
                    f"{base_url}/rest/agile/1.0/board",
                    headers=headers,
                    params={"maxResults": 10},
                    timeout=20,
                )
                resp.raise_for_status()
                boards = [
                    {"boardId": str(b["id"]), "boardName": b.get("name", "")}
                    for b in resp.json().get("values", [])
                ]
        except Exception as e:
            logger.error(f"get_board_issues: could not find a board: {e}")
            return []

        if not boards:
            logger.warning("get_board_issues: no boards found")
            return []

        board_id = boards[0]["boardId"]
        url = f"{base_url}/rest/agile/1.0/board/{board_id}/issue"
        all_issues: List[dict] = []
        start_at = 0

        while len(all_issues) < max_results:
            batch_size = min(50, max_results - len(all_issues))
            params = {
                "startAt": start_at,
                "maxResults": batch_size,
                "fields": fields,
            }
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            batch = data.get("issues", [])
            all_issues.extend(batch)
            if len(batch) < batch_size or len(all_issues) >= max_results:
                break
            start_at += batch_size

        logger.info(f"Agile board API returned {len(all_issues)} issues from board {board_id}")
        return all_issues[:max_results]

    def get_sprint_issues(self, sprint_id: str, fields: str = "summary,description,assignee", max_results: int = 200) -> List[dict]:
        """
        Fetch all issues in a sprint using the Agile API.

        Works for both classic and team-managed (next-gen) Jira Cloud projects.
        Falls back gracefully when the standard JQL sprint field returns 410 Gone.

        Args:
            sprint_id: Numeric sprint ID (string)
            fields: Comma-separated Jira field names to include
            max_results: Maximum number of issues to return

        Returns:
            List of raw Jira issue dicts (same structure as /rest/api/2/search)
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/agile/1.0/sprint/{sprint_id}/issue"
        all_issues: List[dict] = []
        start_at = 0

        while len(all_issues) < max_results:
            batch_size = min(50, max_results - len(all_issues))
            params = {
                "startAt": start_at,
                "maxResults": batch_size,
                "fields": fields,
            }
            resp = requests.get(url, headers=headers, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            batch = data.get("issues", [])
            all_issues.extend(batch)

            if len(batch) < batch_size or len(all_issues) >= max_results:
                break
            start_at += batch_size

        logger.info(f"Agile API returned {len(all_issues)} issues for sprint {sprint_id}")
        return all_issues[:max_results]

    
    def _parse_ticket(self, issue_data: dict, epic_link_field: Optional[str], include_assignments: bool) -> dict:
        """Parse JIRA issue data into ticket dict."""
        # Get base URL for JIRA link
        base_url, _, _ = self._get_auth_headers()
        
        # Parse assignee
        assignee_data = issue_data["fields"].get("assignee")
        assignee_name = assignee_data.get("displayName") if assignee_data else None
        
        # Parse epic info - always include for analytics
        epic_key = None
        if epic_link_field:
            epic_key = issue_data["fields"].get(epic_link_field)
        
        ticket = {
            "ticketId": issue_data["key"],
            "title": issue_data["fields"]["summary"],
            "description": issue_data["fields"].get("description", ""),
            "jiraUrl": f"{base_url}/browse/{issue_data['key']}",
            "assignee": assignee_name,
            "assignedEpic": epic_key if epic_key else None
        }
        
        if include_assignments:
            # Parse sprint info
            sprints = issue_data["fields"].get("sprint", [])
            if sprints:
                # Get the most recent sprint
                if isinstance(sprints, list) and len(sprints) > 0:
                    sprint = sprints[-1]
                    ticket["assignedSprint"] = {
                        "sprintId": str(sprint.get("id", "")),
                        "sprintName": sprint.get("name", "")
                    }
                else:
                    ticket["assignedSprint"] = None
            else:
                ticket["assignedSprint"] = None
            
            # Epic info already set above, no need to set again
            
            # Parse version info
            versions = issue_data["fields"].get("fixVersions", [])
            if versions and len(versions) > 0:
                ticket["assignedVersions"] = [
                    {
                        "versionId": v.get("id", ""),
                        "versionName": v.get("name", "")
                    }
                    for v in versions
                ]
            else:
                ticket["assignedVersions"] = []
        
        return ticket
    
    def run_search_with_fields(self, jql: str, fields: str, max_results: int = 50) -> List[dict]:
        """
        Executes a JQL query and returns raw issue data with specified fields.
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/api/2/search"
        all_issues = []
        start_at = 0
        
        while len(all_issues) < max_results:
            remaining = max_results - len(all_issues)
            current_batch_size = min(remaining, 50)
            
            params = {
                "jql": jql,
                "startAt": start_at,
                "maxResults": current_batch_size,
                "fields": fields
            }
            response = requests.get(url, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()

            batch_issues = data.get("issues", [])
            all_issues.extend(batch_issues)

            if len(batch_issues) < current_batch_size or len(all_issues) >= max_results:
                break
            start_at += current_batch_size

        return all_issues[:max_results]

    def fetch_ticket(self, issue_key: str) -> Tuple[str, str, str]:
        """
        Returns a single issue -> summary, description, and JIRA URL
        
        Returns:
            Tuple of (summary, description, jira_url)
        """
        try:
            base_url, headers, _ = self._get_auth_headers()
            url = f"{base_url}/rest/api/2/issue/{issue_key}"
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            data = response.json()
            jira_url = f"{base_url}/browse/{issue_key}"
            return data["fields"]["summary"], data["fields"].get("description", ""), jira_url
        except Exception as e:
            logger.error(f"Failed to fetch ticket {issue_key}: {e}")
            return ("", "", "")
    
    def create_ticket(self, ticket_data: dict, epic_key: str = None, sprint_id: str = None) -> dict:
        """
        Creates a new issue of type "Task" in the project.
        
        Args:
            ticket_data: Dict with "title" and "description"
            epic_key: Optional epic key to assign the ticket to
            sprint_id: Optional sprint ID to assign the ticket to
        
        Returns { "ticketId", "title", "description" }.
        """
        base_url, headers, project_key = self._get_auth_headers()
        url = f"{base_url}/rest/api/2/issue"
        
        fields = {
            "project": {"key": project_key},
            "summary": ticket_data["title"],
            "description": ticket_data["description"],
            "issuetype": {"name": "Task"}
        }
        
        # Add epic link if provided
        if epic_key:
            fields["parent"] = {"key": epic_key}
        
        payload = {"fields": fields}
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        
        ticket_id = response.json()["key"]
        
        # Add to sprint if provided
        if sprint_id:
            try:
                sprint_url = f"{base_url}/rest/agile/1.0/sprint/{sprint_id}/issue"
                sprint_payload = {"issues": [ticket_id]}
                sprint_response = requests.post(sprint_url, headers=headers, json=sprint_payload, timeout=15)
                sprint_response.raise_for_status()
            except Exception as e:
                logger.warning(f"sprint_assignment_failed for ticket_id: {ticket_id}, sprint_id: {sprint_id}, error: {str(e)}")
        
        return {
            "ticketId": ticket_id,
            "title": ticket_data["title"],
            "description": ticket_data["description"]
        }

    def update_ticket(self, ticket_data: dict, ticket_id: str) -> dict:
        """
        Updates summary & description of an existing issue.
        Returns the updated { "ticketId", "title", "description" }.
        """
        base_url, headers, _ = self._get_auth_headers()
        issue_key = ticket_id
        fields_to_update = {
            "summary": ticket_data["title"],
            "description": ticket_data["description"]
        }
        url = f"{base_url}/rest/api/2/issue/{issue_key}"
        payload = {"fields": fields_to_update}
        response = requests.put(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        return {
            "ticketId": issue_key,
            "title": ticket_data["title"],
            "description": ticket_data["description"]
        }
    
    def update_ticket_fields(self, ticket_id: str, fields: dict) -> dict:
        """
        Update specific fields of a JIRA ticket.
        
        Args:
            ticket_id: JIRA ticket ID
            fields: Dict of fields to update (e.g., {"summary": "New title", "description": "New desc"})
            
        Returns:
            Dict with success status
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/api/2/issue/{ticket_id}"
        payload = {"fields": fields}
        response = requests.put(url, headers=headers, json=payload, timeout=15)
        response.raise_for_status()
        return {"success": True, "ticketId": ticket_id}

    def get_all_boards(self, project_key: Optional[str] = None) -> List[dict]:
        """
        Fetches all boards for the project.
        Returns a list of dicts: { "boardId", "boardName", "boardType" }.
        """
        base_url, headers, proj_key = self._get_auth_headers()
        if not project_key:
            project_key = proj_key
        
        boards = []
        url = f"{base_url}/rest/agile/1.0/board"
        start_at = 0
        max_results = 50
        
        while True:
            params = {
                "startAt": start_at,
                "maxResults": max_results,
                "projectKeyOrId": project_key
            }
            resp = requests.get(url, headers=headers, params=params, timeout=20)
            resp.raise_for_status()
            data = resp.json()
            
            for board in data.get("values", []):
                boards.append({
                    "boardId": str(board["id"]),
                    "boardName": board["name"],
                    "boardType": board["type"]
                })
            
            if data.get("isLast", True):
                break
            start_at += max_results
        
        return boards
    
    def get_all_sprints(self, board_id: Optional[int] = None) -> List[dict]:
        """
        Fetches all sprints for the given board ID.
        If no board_id provided, uses the first available board for the project.
        Falls back to searching ALL boards if the project-scoped query returns none
        (handles Jira Cloud team-managed projects which may not show up in board search).
        Returns a list of dicts: { "boardId", "sprintId", "sprintName", "sprintState" }.
        """
        base_url, headers, project_key = self._get_auth_headers()

        # If no board_id provided, get the first board for the project
        if board_id is None:
            try:
                boards = self.get_all_boards(project_key)
                if not boards:
                    # Team-managed projects on Jira Cloud may not appear in project-scoped
                    # board search.  Try fetching ALL boards and use the first one.
                    logger.warning(
                        f"No boards found for project {project_key}. "
                        "Trying global board search (team-managed project?)."
                    )
                    all_boards_resp = requests.get(
                        f"{base_url}/rest/agile/1.0/board",
                        headers=headers,
                        params={"maxResults": 10},
                        timeout=20,
                    )
                    all_boards_resp.raise_for_status()
                    all_boards_data = all_boards_resp.json()
                    boards = [
                        {
                            "boardId": str(b["id"]),
                            "boardName": b.get("name", ""),
                            "boardType": b.get("type", ""),
                        }
                        for b in all_boards_data.get("values", [])
                    ]

                if not boards:
                    logger.warning(f"No boards found at all for project {project_key}")
                    return []

                board_id = int(boards[0]["boardId"])
                logger.info(
                    f"Using board {board_id} ({boards[0]['boardName']}) for project {project_key}"
                )
            except Exception as e:
                logger.error(f"Failed to get boards: {e}")
                return []

        sprints = []
        sprints_url = f"{base_url}/rest/agile/1.0/board/{board_id}/sprint"
        start_at = 0
        max_results = 50

        try:
            while True:
                params = {"startAt": start_at, "maxResults": max_results}
                resp = requests.get(sprints_url, headers=headers, params=params, timeout=20)
                resp.raise_for_status()
                data = resp.json()

                for sprint in data.get("values", []):
                    name = str(sprint.get("name", "")).strip()
                    state = str(sprint.get("state", "")).strip()
                    # Skip sprints with empty names — they are unusable in the UI
                    if not name:
                        logger.debug(f"Skipping sprint {sprint.get('id')} with empty name")
                        continue
                    sprints.append({
                        "boardId": str(board_id),
                        "sprintId": str(sprint["id"]),
                        "sprintName": name,
                        "sprintState": state,
                    })

                if data.get("isLast", True):
                    break
                start_at += max_results
        except requests.exceptions.HTTPError as e:
            if e.response and e.response.status_code == 404:
                logger.warning(f"Board {board_id} not found")
                return []
            raise

        return sprints
    
    def get_all_epics(self, project_key: Optional[str] = None) -> List[dict]:
        """
        Fetches all epics for the project.
        Returns a list of dicts: { "epicId", "epicKey", "epicName", "epicSummary" }.
        """
        base_url, headers, proj_key = self._get_auth_headers()
        if not project_key:
            project_key = proj_key
        
        # Search for all epics in the project
        jql = f'project = "{project_key}" AND issuetype = Epic ORDER BY created DESC'
        url = f"{base_url}/rest/api/2/search"
        
        epics = []
        start_at = 0
        max_results = 50
        
        while True:
            params = {
                "jql": jql,
                "startAt": start_at,
                "maxResults": max_results,
                "fields": "summary,key"
            }
            resp = requests.get(url, headers=headers, params=params, timeout=20)
            resp.raise_for_status()
            data = resp.json()
            
            for issue in data.get("issues", []):
                epics.append({
                    "epicId": issue["id"],
                    "epicKey": issue["key"],
                    "epicName": issue["fields"]["summary"],
                    "epicSummary": issue["fields"]["summary"]
                })
            
            if len(data.get("issues", [])) < max_results:
                break
            start_at += max_results
        
        return epics
    
    def get_all_versions(self, project_key: Optional[str] = None) -> List[dict]:
        """
        Fetches all versions for the project.
        Returns a list of dicts: { "versionId", "versionName", "released", "archived" }.
        """
        base_url, headers, proj_key = self._get_auth_headers()
        if not project_key:
            project_key = proj_key
        
        url = f"{base_url}/rest/api/2/project/{project_key}/versions"
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        
        versions = []
        for version in data:
            versions.append({
                "versionId": version["id"],
                "versionName": version["name"],
                "released": version.get("released", False),
                "archived": version.get("archived", False)
            })
        
        return versions
    
    def assign_ticket_to_sprint(self, ticket_id: str, sprint_id: str) -> dict:
        """
        Assign a ticket to a sprint.
        
        Args:
            ticket_id: JIRA ticket ID
            sprint_id: Sprint ID
            
        Returns:
            Dict with success status
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/agile/1.0/sprint/{sprint_id}/issue"
        payload = {"issues": [ticket_id]}
        
        resp = requests.post(url, headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        return {"success": True, "ticketId": ticket_id, "sprintId": sprint_id}
    
    def assign_ticket_to_epic(self, ticket_id: str, epic_key: str) -> dict:
        """
        Assign a ticket to an epic using the Epic Link field.
        
        Args:
            ticket_id: JIRA ticket ID
            epic_key: Epic key (e.g., "BICY-123")
            
        Returns:
            Dict with success status
        """
        base_url, headers, _ = self._get_auth_headers()
        
        # Get the Epic Link field ID
        epic_link_field = self.get_epic_link_field_id()
        
        url = f"{base_url}/rest/api/2/issue/{ticket_id}"
        payload = {
            "fields": {
                epic_link_field: epic_key
            }
        }
        
        resp = requests.put(url, headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        return {"success": True, "ticketId": ticket_id, "epicKey": epic_key}
    
    def assign_ticket_to_version(self, ticket_id: str, version_id: str, field_type: str = "fixVersions") -> dict:
        """
        Assign a ticket to a version (fixVersions or affectedVersions).
        
        Args:
            ticket_id: JIRA ticket ID
            version_id: Version ID
            field_type: "fixVersions" or "affectedVersions"
            
        Returns:
            Dict with success status
        """
        base_url, headers, _ = self._get_auth_headers()
        url = f"{base_url}/rest/api/2/issue/{ticket_id}"
        payload = {
            "fields": {
                field_type: [{"id": version_id}]
            }
        }
        
        resp = requests.put(url, headers=headers, json=payload, timeout=15)
        resp.raise_for_status()
        return {"success": True, "ticketId": ticket_id, "versionId": version_id}
    
    def test_connection(self) -> bool:
        """
        Test JIRA connection with current credentials.
        
        Makes a test API call to /rest/api/2/myself to verify authentication.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            base_url, headers, _ = self._get_auth_headers()
            url = f"{base_url}/rest/api/2/myself"
            
            logger.info(f"Testing JIRA connection to {base_url}")
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                logger.info("JIRA connection test successful")
                return True
            else:
                logger.warning(f"JIRA connection test failed with status {response.status_code}")
                return False
        
        except requests.exceptions.ConnectionError as e:
            logger.error(f"JIRA connection error: {e}")
            return False
        
        except requests.exceptions.Timeout as e:
            logger.error(f"JIRA connection timeout: {e}")
            return False
        
        except Exception as e:
            logger.error(f"JIRA connection test failed: {e}")
            return False
