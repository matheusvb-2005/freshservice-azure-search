#!/usr/bin/env python3
"""
Cria índices no Azure AI Search para tickets, problems, changes e incidents.
"""

import json
import logging
import sys
from pathlib import Path

from azure.core.credentials import AzureKeyCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    ComplexField,
    CorsOptions,
    SearchIndex,
    SearchField,
    SearchFieldDataType,
    SimpleField,
    SearchableField,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    VectorSearch,
    HnswAlgorithmConfiguration,
)


def setup_logging():
    """Configura logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)


def create_tickets_index(index_name: str) -> SearchIndex:
    """
    Cria schema do índice para tickets.

    Campos otimizados para busca:
    - subject: Título do ticket (peso alto na busca)
    - description: Descrição (peso médio)
    - conversations: TODAS as conversas (peso alto - FUNDAMENTAL)
    - full_content: Texto completo combinado para busca semântica
    """
    fields = [
        # ID único (obrigatório)
        SimpleField(
            name="id",
            type=SearchFieldDataType.String,
            key=True,
            filterable=True,
        ),

        # Campos principais - SEARCHABLE (pesquisáveis)
        SearchableField(
            name="subject",
            type=SearchFieldDataType.String,
            analyzer_name="standard.lucene",  # Analyzer em português
        ),
        SearchableField(
            name="description",
            type=SearchFieldDataType.String,
            analyzer_name="standard.lucene",
        ),

        # CONVERSATIONS - CAMPO FUNDAMENTAL
        SearchableField(
            name="conversations",
            type=SearchFieldDataType.String,
            analyzer_name="standard.lucene",
        ),

        # Full content para busca semântica
        SearchableField(
            name="full_content",
            type=SearchFieldDataType.String,
            analyzer_name="standard.lucene",
        ),

        # Campos filtráveis
        SimpleField(
            name="ticket_number",
            type=SearchFieldDataType.Int64,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="status",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),
        SimpleField(
            name="priority",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),
        SimpleField(
            name="ticket_type",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),

        # Pessoas
        SimpleField(
            name="requester_id",
            type=SearchFieldDataType.Int64,
            filterable=True,
        ),
        SimpleField(
            name="responder_id",
            type=SearchFieldDataType.Int64,
            filterable=True,
        ),
        SimpleField(
            name="agent_id",
            type=SearchFieldDataType.Int64,
            filterable=True,
        ),

        # Classificação
        SearchableField(
            name="category",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),
        SearchableField(
            name="sub_category",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),
        SearchableField(
            name="item_category",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),
        SimpleField(
            name="group_id",
            type=SearchFieldDataType.Int64,
            filterable=True,
        ),
        SimpleField(
            name="department_id",
            type=SearchFieldDataType.Int64,
            filterable=True,
        ),

        # Datas
        SimpleField(
            name="created_at",
            type=SearchFieldDataType.DateTimeOffset,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="updated_at",
            type=SearchFieldDataType.DateTimeOffset,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="due_by",
            type=SearchFieldDataType.DateTimeOffset,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="fr_due_by",
            type=SearchFieldDataType.DateTimeOffset,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="resolved_at",
            type=SearchFieldDataType.DateTimeOffset,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="closed_at",
            type=SearchFieldDataType.DateTimeOffset,
            filterable=True,
            sortable=True,
        ),

        # Tags (collection)
        SimpleField(
            name="tags",
            type=SearchFieldDataType.Collection(SearchFieldDataType.String),
            filterable=True,
            facetable=True,
        ),

        # Contadores
        SimpleField(
            name="conversations_count",
            type=SearchFieldDataType.Int32,
            filterable=True,
            sortable=True,
        ),
        SimpleField(
            name="tasks_count",
            type=SearchFieldDataType.Int32,
            filterable=True,
            sortable=True,
        ),

        # Custom Fields (campos personalizados do Freshservice)
        ComplexField(
            name="custom_fields",
            fields=[
                SearchableField(name="categoria_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="departamento_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="fornecedor", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="major_incident_type", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SimpleField(name="pending_notification_to_requester", type=SearchFieldDataType.Boolean, filterable=True),
                SimpleField(name="second_pending_notification_to_requester", type=SearchFieldDataType.Boolean, filterable=True),
                SearchableField(name="servio_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="sintoma_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="subcategoria_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SimpleField(name="third_pending_notification_to_requester", type=SearchFieldDataType.Boolean, filterable=True),
                SearchableField(name="tipo_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="unidade_de_negocio_bampt", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="business_impact", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SearchableField(name="impacted_locations", type=SearchFieldDataType.String, filterable=True, facetable=True),
                SimpleField(name="no_of_customers_impacted", type=SearchFieldDataType.Int32, filterable=True, sortable=True),
            ]
        ),

        # Source
        SimpleField(
            name="source",
            type=SearchFieldDataType.String,
            filterable=True,
            facetable=True,
        ),
    ]

    # Configuração de busca semântica (opcional, mas recomendado)
    semantic_config = SemanticConfiguration(
        name="default",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="subject"),
            content_fields=[
                SemanticField(field_name="description"),
                SemanticField(field_name="conversations"),
                SemanticField(field_name="full_content"),
            ],
            keywords_fields=[
                SemanticField(field_name="tags"),
                SemanticField(field_name="category"),
            ]
        )
    )

    semantic_search = SemanticSearch(configurations=[semantic_config])

    # Criar índice
    index = SearchIndex(
        name=index_name,
        fields=fields,
        semantic_search=semantic_search,
        cors_options=CorsOptions(allowed_origins=["*"]),
    )

    return index


def create_problems_index(index_name: str) -> SearchIndex:
    """Cria schema do índice para problems."""
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
        SimpleField(name="problem_number", type=SearchFieldDataType.Int64, filterable=True, sortable=True),
        SearchableField(name="subject", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="description", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="notes", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="full_content", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),

        SimpleField(name="status", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="priority", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="impact", type=SearchFieldDataType.String, filterable=True, facetable=True),

        SimpleField(name="agent_id", type=SearchFieldDataType.Int64, filterable=True),
        SimpleField(name="group_id", type=SearchFieldDataType.Int64, filterable=True),
        SimpleField(name="department_id", type=SearchFieldDataType.Int64, filterable=True),

        SearchableField(name="category", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchableField(name="sub_category", type=SearchFieldDataType.String, filterable=True, facetable=True),

        SimpleField(name="created_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="updated_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="due_by", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),

        SimpleField(name="notes_count", type=SearchFieldDataType.Int32, filterable=True, sortable=True),
        SimpleField(name="source", type=SearchFieldDataType.String, filterable=True, facetable=True),
    ]

    semantic_config = SemanticConfiguration(
        name="default",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="subject"),
            content_fields=[
                SemanticField(field_name="description"),
                SemanticField(field_name="notes"),
            ],
        )
    )

    return SearchIndex(
        name=index_name,
        fields=fields,
        semantic_search=SemanticSearch(configurations=[semantic_config]),
        cors_options=CorsOptions(allowed_origins=["*"]),
    )


def create_changes_index(index_name: str) -> SearchIndex:
    """Cria schema do índice para changes."""
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
        SimpleField(name="change_number", type=SearchFieldDataType.Int64, filterable=True, sortable=True),
        SearchableField(name="subject", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="description", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="notes", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="full_content", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),

        SimpleField(name="status", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="priority", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="risk", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="impact", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="change_type", type=SearchFieldDataType.String, filterable=True, facetable=True),

        SimpleField(name="agent_id", type=SearchFieldDataType.Int64, filterable=True),
        SimpleField(name="group_id", type=SearchFieldDataType.Int64, filterable=True),
        SimpleField(name="department_id", type=SearchFieldDataType.Int64, filterable=True),

        SearchableField(name="category", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchableField(name="sub_category", type=SearchFieldDataType.String, filterable=True, facetable=True),

        SimpleField(name="created_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="updated_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="planned_start_date", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="planned_end_date", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),

        SimpleField(name="notes_count", type=SearchFieldDataType.Int32, filterable=True, sortable=True),
        SimpleField(name="source", type=SearchFieldDataType.String, filterable=True, facetable=True),
    ]

    semantic_config = SemanticConfiguration(
        name="default",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="subject"),
            content_fields=[
                SemanticField(field_name="description"),
                SemanticField(field_name="notes"),
            ],
        )
    )

    return SearchIndex(
        name=index_name,
        fields=fields,
        semantic_search=SemanticSearch(configurations=[semantic_config]),
        cors_options=CorsOptions(allowed_origins=["*"]),
    )


def create_incidents_index(index_name: str) -> SearchIndex:
    """Cria schema do índice para incidents."""
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True, filterable=True),
        SimpleField(name="incident_number", type=SearchFieldDataType.Int64, filterable=True, sortable=True),
        SearchableField(name="subject", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="description", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="updates", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),
        SearchableField(name="full_content", type=SearchFieldDataType.String, analyzer_name="standard.lucene"),

        SimpleField(name="status", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="priority", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="urgency", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="impact", type=SearchFieldDataType.String, filterable=True, facetable=True),

        SimpleField(name="agent_id", type=SearchFieldDataType.Int64, filterable=True),
        SimpleField(name="group_id", type=SearchFieldDataType.Int64, filterable=True),
        SimpleField(name="department_id", type=SearchFieldDataType.Int64, filterable=True),

        SearchableField(name="category", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchableField(name="sub_category", type=SearchFieldDataType.String, filterable=True, facetable=True),

        SimpleField(name="created_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),
        SimpleField(name="updated_at", type=SearchFieldDataType.DateTimeOffset, filterable=True, sortable=True),

        SimpleField(name="updates_count", type=SearchFieldDataType.Int32, filterable=True, sortable=True),
        SimpleField(name="source", type=SearchFieldDataType.String, filterable=True, facetable=True),
    ]

    semantic_config = SemanticConfiguration(
        name="default",
        prioritized_fields=SemanticPrioritizedFields(
            title_field=SemanticField(field_name="subject"),
            content_fields=[
                SemanticField(field_name="description"),
                SemanticField(field_name="updates"),
            ],
        )
    )

    return SearchIndex(
        name=index_name,
        fields=fields,
        semantic_search=SemanticSearch(configurations=[semantic_config]),
        cors_options=CorsOptions(allowed_origins=["*"]),
    )


def main():
    """Main entry point."""
    logger = setup_logging()

    # Carregar configuração
    config_path = Path(__file__).parent / 'config.json'

    if not config_path.exists():
        logger.error("❌ Arquivo config.json não encontrado!")
        logger.error("Copie config.example.json para config.json e configure")
        sys.exit(1)

    with open(config_path, 'r') as f:
        config = json.load(f)

    endpoint = config['azure_search']['endpoint']
    api_key = config['azure_search']['api_key']

    if 'SEU-RECURSO' in endpoint or 'SUA_API_KEY' in api_key:
        logger.error("❌ Configure o endpoint e API key do Azure em azure_config.json")
        sys.exit(1)

    # Criar cliente
    credential = AzureKeyCredential(api_key)
    index_client = SearchIndexClient(endpoint=endpoint, credential=credential)

    logger.info("=" * 60)
    logger.info("Criando índices no Azure AI Search")
    logger.info("=" * 60)

    # Criar cada índice
    indices_config = {
        'tickets': create_tickets_index,
        'problems': create_problems_index,
        'changes': create_changes_index,
        'incidents': create_incidents_index,
    }

    for entity_type, create_func in indices_config.items():
        # Skip if entity not in config
        if entity_type not in config['indices']:
            logger.info(f"\n⏭️  Pulando {entity_type} (não configurado)")
            continue

        index_name = config['indices'][entity_type]
        logger.info(f"\nCriando índice: {index_name}")

        try:
            # Verificar se já existe
            try:
                existing_index = index_client.get_index(index_name)
                logger.warning(f"  ⚠️  Índice {index_name} já existe. Deletando...")
                index_client.delete_index(index_name)
            except:
                pass

            # Criar novo índice
            index = create_func(index_name)
            result = index_client.create_index(index)
            logger.info(f"  ✓ Índice {index_name} criado com sucesso!")

        except Exception as e:
            logger.error(f"  ❌ Erro ao criar índice {index_name}: {e}")
            sys.exit(1)

    logger.info("\n" + "=" * 60)
    logger.info("ALL INDICES CREATED SUCCESSFULLY!")
    logger.info("=" * 60)
    logger.info("\nNext step: Run index_data.py to upload documents")


if __name__ == '__main__':
    main()
