#!/usr/bin/env python3
"""
FreshService Data Extractor - READ-ONLY MODE
================================================================================
ATENÇÃO: Este script é APENAS DE LEITURA (READ-ONLY)
- Nunca insere, atualiza ou remove tickets/dados no FreshService
- Usa apenas operações GET (consulta)
- Não modifica nenhum dado no servidor
- Apenas salva dados localmente em arquivos JSON
================================================================================

Extracts tickets, conversations, problems, changes, and incidents from FreshService API
for use in RAG (Retrieval-Augmented Generation) systems.
"""

import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from tqdm import tqdm


class FreshServiceClient:
    """Client for interacting with FreshService API v2."""

    def __init__(self, api_key: str, domain: str, config: Dict[str, Any]):
        """
        Initialize the FreshService API client.

        Args:
            api_key: FreshService API key
            domain: FreshService domain (e.g., 'your-domain.freshservice.com')
            config: Configuration dictionary with settings
        """
        self.api_key = api_key
        self.domain = domain.replace('https://', '').replace('http://', '')
        self.base_url = f"https://{self.domain}/api/v2"
        self.session = requests.Session()
        self.session.auth = (api_key, 'X')
        self.session.headers.update({
            'Content-Type': 'application/json'
        })

        self.per_page = config['settings']['per_page']
        self.max_retries = config['settings']['max_retries']
        self.retry_delay = config['settings']['retry_delay']
        self.rate_limit_delay = config['settings']['rate_limit_delay']
        self.test_mode = config['settings'].get('test_mode', False)
        self.max_items_test = config['settings'].get('max_items_test', 50)
        self.updated_since = config['settings'].get('updated_since', None)

        self.logger = logging.getLogger(__name__)

        if self.test_mode:
            self.logger.warning(f"🧪 TEST MODE ENABLED - Limiting extraction to {self.max_items_test} items per entity")

        if self.updated_since:
            self.logger.warning(f"📅 DATE FILTER ENABLED - Only extracting items updated since {self.updated_since}")

    def _make_request(self, method: str, endpoint: str, **kwargs) -> Optional[requests.Response]:
        """
        Make an API request with retry logic and rate limiting.

        SAFETY: Only GET requests are allowed (read-only mode).

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path
            **kwargs: Additional arguments to pass to requests

        Returns:
            Response object or None if all retries failed
        """
        # SAFETY CHECK: Only allow GET requests (read-only)
        if method.upper() != 'GET':
            raise ValueError(f"Only GET requests are allowed (read-only mode). Attempted: {method}")

        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        for attempt in range(self.max_retries):
            try:
                response = self.session.request(method, url, **kwargs)

                # Handle rate limiting
                if response.status_code == 429:
                    retry_after = int(response.headers.get('Retry-After', 60))
                    self.logger.warning(f"Rate limited. Waiting {retry_after} seconds...")
                    time.sleep(retry_after)
                    continue

                response.raise_for_status()
                time.sleep(self.rate_limit_delay)  # Polite rate limiting
                return response

            except requests.exceptions.RequestException as e:
                self.logger.warning(f"Request failed (attempt {attempt + 1}/{self.max_retries}): {e}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay * (attempt + 1))  # Exponential backoff
                else:
                    self.logger.error(f"All retries failed for {url}")
                    return None

        return None

    def get_paginated(self, endpoint: str, params: Optional[Dict] = None) -> List[Dict]:
        """
        Fetch all pages of a paginated endpoint.

        Args:
            endpoint: API endpoint path
            params: Query parameters

        Returns:
            List of all items from all pages
        """
        all_items = []
        page = 1
        params = params or {}
        params['per_page'] = self.per_page

        # Add date filter if configured, but only for main endpoints (not sub-resources)
        # Sub-resources like /tickets/{id}/conversations don't support updated_since
        is_main_endpoint = '/' not in endpoint or endpoint in ['tickets', 'problems', 'changes', 'incidents']
        if self.updated_since and is_main_endpoint:
            params['updated_since'] = self.updated_since

        with tqdm(desc=f"Fetching {endpoint}", unit=" pages") as pbar:
            while True:
                params['page'] = page
                response = self._make_request('GET', endpoint, params=params)

                if not response:
                    self.logger.error(f"Failed to fetch page {page} of {endpoint}")
                    break

                try:
                    data = response.json()

                    # Handle different response structures
                    # FreshService API returns items in different keys depending on endpoint
                    items = []
                    for key in data.keys():
                        if isinstance(data[key], list):
                            items = data[key]
                            break

                    if not items:
                        break

                    all_items.extend(items)
                    pbar.update(1)
                    pbar.set_postfix({'items': len(all_items)})

                    # Check if test mode limit is reached
                    if self.test_mode and len(all_items) >= self.max_items_test:
                        self.logger.info(f"🧪 Test mode limit reached ({self.max_items_test} items)")
                        break

                    # Check if there are more pages
                    if len(items) < self.per_page:
                        break

                    page += 1

                except json.JSONDecodeError as e:
                    self.logger.error(f"Failed to parse JSON response: {e}")
                    break

        # Trim to exact limit in test mode
        if self.test_mode and len(all_items) > self.max_items_test:
            all_items = all_items[:self.max_items_test]

        return all_items

    def get_single(self, endpoint: str) -> Optional[Dict]:
        """
        Fetch a single item from an endpoint.

        Args:
            endpoint: API endpoint path

        Returns:
            Item dictionary or None if failed
        """
        response = self._make_request('GET', endpoint)
        if response:
            try:
                return response.json()
            except json.JSONDecodeError:
                self.logger.error(f"Failed to parse JSON from {endpoint}")
        return None


class DataExtractor:
    """Handles extraction of data from FreshService."""

    def __init__(self, client: FreshServiceClient, output_dir: Path, checkpoint_enabled: bool = False):
        """
        Initialize the data extractor.

        Args:
            client: FreshService API client
            output_dir: Directory to save extracted data
            checkpoint_enabled: Enable checkpoint saving for resumable extraction
        """
        self.client = client
        self.output_dir = output_dir
        self.checkpoint_enabled = checkpoint_enabled
        self.checkpoint_interval = 100  # Save progress every 100 tickets
        self.logger = logging.getLogger(__name__)

        if self.checkpoint_enabled:
            self.logger.info("✅ Checkpoint enabled - Progress will be saved every 100 tickets")

    def save_json(self, data: Any, filepath: Path):
        """Save data to JSON file."""
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Saved {len(data) if isinstance(data, list) else 1} items to {filepath}")

    def load_checkpoint(self, checkpoint_file: Path):
        """Load checkpoint if it exists."""
        if checkpoint_file.exists():
            try:
                with open(checkpoint_file, 'r') as f:
                    return json.load(f)
            except:
                return None
        return None

    def save_checkpoint(self, checkpoint_file: Path, data: dict):
        """Save checkpoint data."""
        checkpoint_file.parent.mkdir(parents=True, exist_ok=True)
        with open(checkpoint_file, 'w') as f:
            json.dump(data, f, indent=2)
        self.logger.info(f"💾 Checkpoint saved: {data.get('processed', 0)} tickets processed")

    def extract_tickets(self):
        """Extract all tickets with their conversations, tasks, time entries, and activities."""
        self.logger.info("=" * 60)
        self.logger.info("Starting ticket extraction")
        self.logger.info("=" * 60)

        tickets_dir = self.output_dir / 'tickets'

        # Fetch all tickets
        self.logger.info("Fetching all tickets...")
        tickets = self.client.get_paginated('tickets')
        self.save_json(tickets, tickets_dir / 'tickets.json')

        if not tickets:
            self.logger.warning("No tickets found")
            return

        # Extract related data for each ticket
        all_conversations = []
        all_tasks = []
        all_time_entries = []
        all_activities = []

        # Load checkpoint if enabled
        checkpoint_file = tickets_dir / '.checkpoint.json'
        start_index = 0

        if self.checkpoint_enabled:
            checkpoint = self.load_checkpoint(checkpoint_file)
            if checkpoint:
                start_index = checkpoint.get('processed', 0)
                all_conversations = checkpoint.get('conversations', [])
                all_tasks = checkpoint.get('tasks', [])
                all_time_entries = checkpoint.get('time_entries', [])
                all_activities = checkpoint.get('activities', [])
                self.logger.info(f"📂 Resuming from checkpoint: {start_index}/{len(tickets)} tickets already processed")

        self.logger.info(f"Extracting detailed data for {len(tickets)} tickets (starting from {start_index})...")

        for idx, ticket in enumerate(tqdm(tickets[start_index:], desc="Processing tickets", initial=start_index, total=len(tickets))):
            ticket_id = ticket['id']

            # Get conversations (includes replies and notes)
            conversations = self.client.get_paginated(f'tickets/{ticket_id}/conversations')
            for conv in conversations:
                conv['ticket_id'] = ticket_id
            all_conversations.extend(conversations)

            # Get tasks
            tasks = self.client.get_paginated(f'tickets/{ticket_id}/tasks')
            for task in tasks:
                task['ticket_id'] = ticket_id
            all_tasks.extend(tasks)

            # Get time entries
            time_entries = self.client.get_paginated(f'tickets/{ticket_id}/time_entries')
            for entry in time_entries:
                entry['ticket_id'] = ticket_id
            all_time_entries.extend(time_entries)

            # Get activities (audit log)
            activities_data = self.client.get_single(f'tickets/{ticket_id}/activities')
            if activities_data and 'activities' in activities_data:
                activities = activities_data['activities']
                for activity in activities:
                    activity['ticket_id'] = ticket_id
                all_activities.extend(activities)

            # Save checkpoint every N tickets
            if self.checkpoint_enabled and (start_index + idx + 1) % self.checkpoint_interval == 0:
                checkpoint_data = {
                    'processed': start_index + idx + 1,
                    'total': len(tickets),
                    'conversations': all_conversations,
                    'tasks': all_tasks,
                    'time_entries': all_time_entries,
                    'activities': all_activities
                }
                self.save_checkpoint(checkpoint_file, checkpoint_data)

        # Save all related data
        self.save_json(all_conversations, tickets_dir / 'conversations.json')
        self.save_json(all_tasks, tickets_dir / 'tasks.json')
        self.save_json(all_time_entries, tickets_dir / 'time_entries.json')
        self.save_json(all_activities, tickets_dir / 'activities.json')

        # Remove checkpoint file after successful completion
        if self.checkpoint_enabled and checkpoint_file.exists():
            checkpoint_file.unlink()
            self.logger.info("✓ Checkpoint removed after successful completion")

        self.logger.info(f"Ticket extraction complete: {len(tickets)} tickets, "
                        f"{len(all_conversations)} conversations, "
                        f"{len(all_tasks)} tasks, "
                        f"{len(all_time_entries)} time entries, "
                        f"{len(all_activities)} activities")

    def extract_problems(self):
        """Extract all problems with their notes, tasks, and time entries."""
        self.logger.info("=" * 60)
        self.logger.info("Starting problems extraction")
        self.logger.info("=" * 60)

        problems_dir = self.output_dir / 'problems'

        # Fetch all problems
        self.logger.info("Fetching all problems...")
        problems = self.client.get_paginated('problems')
        self.save_json(problems, problems_dir / 'problems.json')

        if not problems:
            self.logger.warning("No problems found")
            return

        # Extract related data for each problem
        all_notes = []
        all_tasks = []
        all_time_entries = []

        self.logger.info(f"Extracting detailed data for {len(problems)} problems...")

        for problem in tqdm(problems, desc="Processing problems"):
            problem_id = problem['id']

            # Get notes
            notes = self.client.get_paginated(f'problems/{problem_id}/notes')
            for note in notes:
                note['problem_id'] = problem_id
            all_notes.extend(notes)

            # Get tasks
            tasks = self.client.get_paginated(f'problems/{problem_id}/tasks')
            for task in tasks:
                task['problem_id'] = problem_id
            all_tasks.extend(tasks)

            # Get time entries
            time_entries = self.client.get_paginated(f'problems/{problem_id}/time_entries')
            for entry in time_entries:
                entry['problem_id'] = problem_id
            all_time_entries.extend(time_entries)

        # Save all related data
        self.save_json(all_notes, problems_dir / 'notes.json')
        self.save_json(all_tasks, problems_dir / 'tasks.json')
        self.save_json(all_time_entries, problems_dir / 'time_entries.json')

        self.logger.info(f"Problems extraction complete: {len(problems)} problems, "
                        f"{len(all_notes)} notes, "
                        f"{len(all_tasks)} tasks, "
                        f"{len(all_time_entries)} time entries")

    def extract_changes(self):
        """Extract all changes with their notes and approvals."""
        self.logger.info("=" * 60)
        self.logger.info("Starting changes extraction")
        self.logger.info("=" * 60)

        changes_dir = self.output_dir / 'changes'

        # Fetch all changes
        self.logger.info("Fetching all changes...")
        changes = self.client.get_paginated('changes')
        self.save_json(changes, changes_dir / 'changes.json')

        if not changes:
            self.logger.warning("No changes found")
            return

        # Extract related data for each change
        all_notes = []
        all_approval_groups = []

        self.logger.info(f"Extracting detailed data for {len(changes)} changes...")

        for change in tqdm(changes, desc="Processing changes"):
            change_id = change['id']

            # Get notes
            notes = self.client.get_paginated(f'changes/{change_id}/notes')
            for note in notes:
                note['change_id'] = change_id
            all_notes.extend(notes)

            # Get approval groups
            approval_groups = self.client.get_paginated(f'changes/{change_id}/approval_groups')
            for group in approval_groups:
                group['change_id'] = change_id
            all_approval_groups.extend(approval_groups)

        # Save all related data
        self.save_json(all_notes, changes_dir / 'notes.json')
        self.save_json(all_approval_groups, changes_dir / 'approval_groups.json')

        self.logger.info(f"Changes extraction complete: {len(changes)} changes, "
                        f"{len(all_notes)} notes, "
                        f"{len(all_approval_groups)} approval groups")

    def extract_incidents(self):
        """Extract all incidents with their updates."""
        self.logger.info("=" * 60)
        self.logger.info("Starting incidents extraction")
        self.logger.info("=" * 60)

        incidents_dir = self.output_dir / 'incidents'

        # Fetch all incidents
        self.logger.info("Fetching all incidents...")
        incidents = self.client.get_paginated('incidents')
        self.save_json(incidents, incidents_dir / 'incidents.json')

        if not incidents:
            self.logger.warning("No incidents found")
            return

        # Extract updates for each incident
        all_updates = []

        self.logger.info(f"Extracting detailed data for {len(incidents)} incidents...")

        for incident in tqdm(incidents, desc="Processing incidents"):
            incident_id = incident['id']

            # Get updates
            updates = self.client.get_paginated(f'incidents/{incident_id}/updates')
            for update in updates:
                update['incident_id'] = incident_id
            all_updates.extend(updates)

        # Save all related data
        self.save_json(all_updates, incidents_dir / 'updates.json')

        self.logger.info(f"Incidents extraction complete: {len(incidents)} incidents, "
                        f"{len(all_updates)} updates")


def setup_logging(log_dir: Path):
    """Setup logging configuration."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"extraction_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )

    return logging.getLogger(__name__)


def load_config(config_path: Path) -> Dict[str, Any]:
    """Load configuration from JSON file."""
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    with open(config_path, 'r') as f:
        return json.load(f)


def main():
    """Main entry point."""
    # Setup paths
    base_dir = Path(__file__).parent
    config_path = base_dir / 'config.json'
    data_dir = base_dir / 'data'
    log_dir = base_dir / 'logs'

    # Setup logging
    logger = setup_logging(log_dir)
    logger.info("=" * 60)
    logger.info("FreshService Data Extraction Started")
    logger.info("=" * 60)

    try:
        # Load configuration
        logger.info(f"Loading configuration from {config_path}")
        config = load_config(config_path)

        # Support both unified config (with 'freshservice' key) and legacy format
        if 'freshservice' in config:
            fs_config = config['freshservice']
        else:
            fs_config = config

        # Validate configuration
        if fs_config['api_key'] == 'YOUR_API_KEY_HERE' or fs_config['api_key'] == 'SUA_API_KEY_FRESHSERVICE':
            logger.error("Please configure your API key in config.json")
            sys.exit(1)

        # Initialize client
        logger.info(f"Connecting to FreshService domain: {fs_config['domain']}")
        client = FreshServiceClient(
            api_key=fs_config['api_key'],
            domain=fs_config['domain'],
            config=fs_config
        )

        # Initialize extractor with checkpoint support
        checkpoint_enabled = fs_config['settings'].get('checkpoint_enabled', False)
        extractor = DataExtractor(client, data_dir, checkpoint_enabled=checkpoint_enabled)

        # Extract data based on configuration
        start_time = time.time()

        if fs_config['entities_to_extract'].get('tickets', True):
            extractor.extract_tickets()

        if fs_config['entities_to_extract'].get('problems', True):
            extractor.extract_problems()

        if fs_config['entities_to_extract'].get('changes', True):
            extractor.extract_changes()

        if fs_config['entities_to_extract'].get('incidents', True):
            extractor.extract_incidents()

        # Summary
        elapsed_time = time.time() - start_time
        logger.info("=" * 60)
        logger.info("Extraction Complete!")
        logger.info(f"Total time: {elapsed_time:.2f} seconds")
        logger.info(f"Data saved to: {data_dir}")
        logger.info("=" * 60)

    except Exception as e:
        logger.error(f"Fatal error during extraction: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
