#!/usr/bin/env python3
"""
Prepara dados do FreshService para indexação no Azure AI Search.
Combina tickets com conversas, problems com notas, etc.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List
import html2text
import re


def setup_logging():
    """Configura logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)


def clean_html(html_content: str) -> str:
    """
    Remove HTML e retorna texto limpo.

    Args:
        html_content: Conteúdo HTML

    Returns:
        Texto limpo sem tags HTML
    """
    if not html_content:
        return ""

    # Converter HTML para texto
    h = html2text.HTML2Text()
    h.ignore_links = False
    h.ignore_images = True
    text = h.handle(html_content)

    # Remover múltiplas quebras de linha
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()


def load_json(filepath: Path) -> List[Dict]:
    """Carrega arquivo JSON."""
    if not filepath.exists():
        logging.warning(f"Arquivo não encontrado: {filepath}")
        return []

    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
        return data if isinstance(data, list) else []


def prepare_tickets(data_path: Path, logger: logging.Logger) -> List[Dict]:
    """
    Prepara tickets combinando com conversas e outros dados relacionados.

    Args:
        data_path: Caminho para diretório data/
        logger: Logger

    Returns:
        Lista de tickets enriquecidos para indexação
    """
    logger.info("=" * 60)
    logger.info("Preparando tickets para indexação")
    logger.info("=" * 60)

    tickets_dir = data_path / 'tickets'

    # Carregar todos os dados
    logger.info("Carregando tickets...")
    tickets = load_json(tickets_dir / 'tickets.json')

    logger.info("Carregando conversas...")
    conversations = load_json(tickets_dir / 'conversations.json')

    logger.info("Carregando tarefas...")
    tasks = load_json(tickets_dir / 'tasks.json')

    logger.info("Carregando time entries...")
    time_entries = load_json(tickets_dir / 'time_entries.json')

    logger.info("Carregando activities...")
    activities = load_json(tickets_dir / 'activities.json')

    # Organizar por ticket_id
    conversations_by_ticket = {}
    for conv in conversations:
        ticket_id = conv.get('ticket_id')
        if ticket_id not in conversations_by_ticket:
            conversations_by_ticket[ticket_id] = []
        conversations_by_ticket[ticket_id].append(conv)

    tasks_by_ticket = {}
    for task in tasks:
        ticket_id = task.get('ticket_id')
        if ticket_id not in tasks_by_ticket:
            tasks_by_ticket[ticket_id] = []
        tasks_by_ticket[ticket_id].append(task)

    # Preparar documentos para indexação
    documents = []

    logger.info(f"Processando {len(tickets)} tickets...")

    for ticket in tickets:
        ticket_id = ticket.get('id')

        # Obter conversas do ticket
        ticket_convs = conversations_by_ticket.get(ticket_id, [])

        # Combinar todas as conversas em um texto
        conversations_text = []
        for conv in ticket_convs:
            body = clean_html(conv.get('body_text', '') or conv.get('body', ''))
            if body:
                user_name = conv.get('user_id', 'Unknown')
                created_at = conv.get('created_at', '')
                conversations_text.append(f"[{created_at}] {user_name}: {body}")

        # Criar documento enriquecido
        doc = {
            # ID único (obrigatório para Azure Search)
            'id': str(ticket_id),

            # Campos principais
            'ticket_number': ticket.get('id'),
            'subject': ticket.get('subject', ''),
            'description': clean_html(ticket.get('description_text', '') or ticket.get('description', '')),
            'status': ticket.get('status_name', '') or str(ticket.get('status', '')),
            'priority': ticket.get('priority_name', '') or str(ticket.get('priority', '')),
            'ticket_type': ticket.get('type', ''),

            # Pessoas
            'requester_id': ticket.get('requester_id'),
            'responder_id': ticket.get('responder_id'),
            'agent_id': ticket.get('agent_id'),

            # Classificação
            'category': ticket.get('category', ''),
            'sub_category': ticket.get('sub_category', ''),
            'item_category': ticket.get('item_category', ''),
            'group_id': ticket.get('group_id'),
            'department_id': ticket.get('department_id'),

            # Datas
            'created_at': ticket.get('created_at'),
            'updated_at': ticket.get('updated_at'),
            'due_by': ticket.get('due_by'),
            'fr_due_by': ticket.get('fr_due_by'),
            'resolved_at': ticket.get('resolved_at'),
            'closed_at': ticket.get('closed_at'),

            # Tags
            'tags': ticket.get('tags', []),

            # CONVERSAS - CAMPO FUNDAMENTAL
            'conversations': '\n\n'.join(conversations_text),
            'conversations_count': len(ticket_convs),

            # Texto completo para busca (combina tudo)
            'full_content': ' '.join(filter(None, [
                ticket.get('subject', ''),
                clean_html(ticket.get('description_text', '') or ticket.get('description', '')),
                ' '.join(conversations_text)
            ])),

            # Tarefas
            'tasks_count': len(tasks_by_ticket.get(ticket_id, [])),

            # Custom fields (se existirem)
            'custom_fields': ticket.get('custom_fields', {}),

            # Source (para identificar origem)
            'source': 'freshservice_ticket'
        }

        documents.append(doc)

    logger.info(f"✓ {len(documents)} tickets preparados com conversas")
    return documents


def prepare_problems(data_path: Path, logger: logging.Logger) -> List[Dict]:
    """
    Prepara problems combinando com notas e outros dados relacionados.
    """
    logger.info("=" * 60)
    logger.info("Preparando problems para indexação")
    logger.info("=" * 60)

    problems_dir = data_path / 'problems'

    # Carregar dados
    logger.info("Carregando problems...")
    problems = load_json(problems_dir / 'problems.json')

    logger.info("Carregando notas...")
    notes = load_json(problems_dir / 'notes.json')

    logger.info("Carregando tarefas...")
    tasks = load_json(problems_dir / 'tasks.json')

    # Organizar por problem_id
    notes_by_problem = {}
    for note in notes:
        problem_id = note.get('problem_id')
        if problem_id not in notes_by_problem:
            notes_by_problem[problem_id] = []
        notes_by_problem[problem_id].append(note)

    # Preparar documentos
    documents = []

    logger.info(f"Processando {len(problems)} problems...")

    for problem in problems:
        problem_id = problem.get('id')

        # Obter notas
        problem_notes = notes_by_problem.get(problem_id, [])

        # Combinar notas em texto
        notes_text = []
        for note in problem_notes:
            body = clean_html(note.get('body_text', '') or note.get('body', ''))
            if body:
                created_at = note.get('created_at', '')
                notes_text.append(f"[{created_at}] {body}")

        doc = {
            'id': f"problem_{problem_id}",
            'problem_number': problem.get('id'),
            'subject': problem.get('subject', ''),
            'description': clean_html(problem.get('description_text', '') or problem.get('description', '')),
            'status': problem.get('status_name', '') or str(problem.get('status', '')),
            'priority': problem.get('priority_name', '') or str(problem.get('priority', '')),
            'impact': problem.get('impact_name', '') or str(problem.get('impact', '')),

            'agent_id': problem.get('agent_id'),
            'group_id': problem.get('group_id'),
            'department_id': problem.get('department_id'),

            'category': problem.get('category', ''),
            'sub_category': problem.get('sub_category', ''),

            'created_at': problem.get('created_at'),
            'updated_at': problem.get('updated_at'),
            'due_by': problem.get('due_by'),

            # Notas
            'notes': '\n\n'.join(notes_text),
            'notes_count': len(problem_notes),

            # Texto completo
            'full_content': ' '.join(filter(None, [
                problem.get('subject', ''),
                clean_html(problem.get('description_text', '') or problem.get('description', '')),
                ' '.join(notes_text)
            ])),

            'source': 'freshservice_problem'
        }

        documents.append(doc)

    logger.info(f"✓ {len(documents)} problems preparados")
    return documents


def prepare_changes(data_path: Path, logger: logging.Logger) -> List[Dict]:
    """
    Prepara changes combinando com notas.
    """
    logger.info("=" * 60)
    logger.info("Preparando changes para indexação")
    logger.info("=" * 60)

    changes_dir = data_path / 'changes'

    logger.info("Carregando changes...")
    changes = load_json(changes_dir / 'changes.json')

    logger.info("Carregando notas...")
    notes = load_json(changes_dir / 'notes.json')

    # Organizar por change_id
    notes_by_change = {}
    for note in notes:
        change_id = note.get('change_id')
        if change_id not in notes_by_change:
            notes_by_change[change_id] = []
        notes_by_change[change_id].append(note)

    documents = []

    logger.info(f"Processando {len(changes)} changes...")

    for change in changes:
        change_id = change.get('id')

        # Obter notas
        change_notes = notes_by_change.get(change_id, [])

        # Combinar notas
        notes_text = []
        for note in change_notes:
            body = clean_html(note.get('body_text', '') or note.get('body', ''))
            if body:
                created_at = note.get('created_at', '')
                notes_text.append(f"[{created_at}] {body}")

        doc = {
            'id': f"change_{change_id}",
            'change_number': change.get('id'),
            'subject': change.get('subject', ''),
            'description': clean_html(change.get('description_text', '') or change.get('description', '')),
            'status': change.get('status_name', '') or str(change.get('status', '')),
            'priority': change.get('priority_name', '') or str(change.get('priority', '')),
            'risk': change.get('risk_name', '') or str(change.get('risk', '')),
            'impact': change.get('impact_name', '') or str(change.get('impact', '')),
            'change_type': change.get('change_type_name', '') or str(change.get('change_type', '')),

            'agent_id': change.get('agent_id'),
            'group_id': change.get('group_id'),
            'department_id': change.get('department_id'),

            'category': change.get('category', ''),
            'sub_category': change.get('sub_category', ''),

            'created_at': change.get('created_at'),
            'updated_at': change.get('updated_at'),
            'planned_start_date': change.get('planned_start_date'),
            'planned_end_date': change.get('planned_end_date'),

            # Notas
            'notes': '\n\n'.join(notes_text),
            'notes_count': len(change_notes),

            # Texto completo
            'full_content': ' '.join(filter(None, [
                change.get('subject', ''),
                clean_html(change.get('description_text', '') or change.get('description', '')),
                ' '.join(notes_text)
            ])),

            'source': 'freshservice_change'
        }

        documents.append(doc)

    logger.info(f"✓ {len(documents)} changes preparados")
    return documents


def prepare_incidents(data_path: Path, logger: logging.Logger) -> List[Dict]:
    """
    Prepara incidents combinando com updates.
    """
    logger.info("=" * 60)
    logger.info("Preparando incidents para indexação")
    logger.info("=" * 60)

    incidents_dir = data_path / 'incidents'

    logger.info("Carregando incidents...")
    incidents = load_json(incidents_dir / 'incidents.json')

    logger.info("Carregando updates...")
    updates = load_json(incidents_dir / 'updates.json')

    # Organizar por incident_id
    updates_by_incident = {}
    for update in updates:
        incident_id = update.get('incident_id')
        if incident_id not in updates_by_incident:
            updates_by_incident[incident_id] = []
        updates_by_incident[incident_id].append(update)

    documents = []

    logger.info(f"Processando {len(incidents)} incidents...")

    for incident in incidents:
        incident_id = incident.get('id')

        # Obter updates
        incident_updates = updates_by_incident.get(incident_id, [])

        # Combinar updates
        updates_text = []
        for update in incident_updates:
            body = clean_html(update.get('body_text', '') or update.get('body', ''))
            if body:
                created_at = update.get('created_at', '')
                updates_text.append(f"[{created_at}] {body}")

        doc = {
            'id': f"incident_{incident_id}",
            'incident_number': incident.get('id'),
            'subject': incident.get('subject', ''),
            'description': clean_html(incident.get('description_text', '') or incident.get('description', '')),
            'status': incident.get('status_name', '') or str(incident.get('status', '')),
            'priority': incident.get('priority_name', '') or str(incident.get('priority', '')),
            'urgency': incident.get('urgency_name', '') or str(incident.get('urgency', '')),
            'impact': incident.get('impact_name', '') or str(incident.get('impact', '')),

            'agent_id': incident.get('agent_id'),
            'group_id': incident.get('group_id'),
            'department_id': incident.get('department_id'),

            'category': incident.get('category', ''),
            'sub_category': incident.get('sub_category', ''),

            'created_at': incident.get('created_at'),
            'updated_at': incident.get('updated_at'),

            # Updates
            'updates': '\n\n'.join(updates_text),
            'updates_count': len(incident_updates),

            # Texto completo
            'full_content': ' '.join(filter(None, [
                incident.get('subject', ''),
                clean_html(incident.get('description_text', '') or incident.get('description', '')),
                ' '.join(updates_text)
            ])),

            'source': 'freshservice_incident'
        }

        documents.append(doc)

    logger.info(f"✓ {len(incidents)} incidents preparados")
    return documents


def main():
    """Main entry point."""
    logger = setup_logging()

    # Carregar configuração
    config_path = Path(__file__).parent / 'config.json'

    if not config_path.exists():
        logger.error("Arquivo config.json não encontrado!")
        logger.error("Copie config.example.json para config.json e configure")
        return

    with open(config_path, 'r') as f:
        config = json.load(f)

    data_path = Path(config['settings']['data_path'])

    if not data_path.exists():
        logger.error(f"Diretório de dados não encontrado: {data_path}")
        logger.error("Execute primeiro o script extract_data.py do freshservice-api")
        return

    # Preparar todos os dados
    logger.info("Starting data preparation")

    all_data = {
        'tickets': prepare_tickets(data_path, logger),
        'problems': prepare_problems(data_path, logger),
        'changes': prepare_changes(data_path, logger),
        'incidents': prepare_incidents(data_path, logger)
    }

    # Salvar dados preparados
    output_dir = Path(__file__).parent / 'prepared_data'
    output_dir.mkdir(exist_ok=True)

    for entity_type, documents in all_data.items():
        output_file = output_dir / f'{entity_type}_prepared.json'
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(documents, f, indent=2, ensure_ascii=False)
        logger.info(f"✓ Salvos {len(documents)} documentos em {output_file}")

    # Summary
    logger.info("=" * 60)
    logger.info("✅ DATA PREPARATION COMPLETED")
    logger.info("=" * 60)
    for entity_type, documents in all_data.items():
        logger.info(f"  {entity_type}: {len(documents)} documents")
    logger.info("=" * 60)
    logger.info("Next step: Run create_index.py to create Azure indices")


if __name__ == '__main__':
    main()
