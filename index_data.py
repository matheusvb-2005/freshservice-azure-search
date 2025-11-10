#!/usr/bin/env python3
"""
Indexa dados preparados no Azure AI Search.
Faz upload em batches para melhor performance.
"""

import json
import logging
import sys
import time
from pathlib import Path
from typing import List, Dict

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.core.exceptions import AzureError
from tqdm import tqdm


def setup_logging():
    """Configura logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)


def upload_documents_batch(
    search_client: SearchClient,
    documents: List[Dict],
    batch_size: int,
    logger: logging.Logger
) -> tuple:
    """
    Faz upload de documentos em batches.

    Args:
        search_client: Cliente do Azure Search
        documents: Lista de documentos a indexar
        batch_size: Tamanho do batch
        logger: Logger

    Returns:
        Tupla (total_sucesso, total_falha)
    """
    total_docs = len(documents)
    total_success = 0
    total_failed = 0

    # Processar em batches
    with tqdm(total=total_docs, desc="Indexando", unit=" docs") as pbar:
        for i in range(0, total_docs, batch_size):
            batch = documents[i:i + batch_size]

            try:
                # Upload batch
                result = search_client.upload_documents(documents=batch)

                # Contar sucessos e falhas
                success = sum(1 for r in result if r.succeeded)
                failed = len(result) - success

                total_success += success
                total_failed += failed

                pbar.update(len(batch))
                pbar.set_postfix({
                    'sucesso': total_success,
                    'falhas': total_failed
                })

                # Pequeno delay para evitar throttling
                time.sleep(0.1)

            except AzureError as e:
                logger.error(f"Erro no batch {i}-{i+batch_size}: {e}")
                total_failed += len(batch)
                pbar.update(len(batch))

    return total_success, total_failed


def index_entity(
    endpoint: str,
    api_key: str,
    index_name: str,
    documents: List[Dict],
    batch_size: int,
    logger: logging.Logger
):
    """
    Indexa uma entidade específica.

    Args:
        endpoint: Endpoint do Azure Search
        api_key: API key
        index_name: Nome do índice
        documents: Documentos a indexar
        batch_size: Tamanho do batch
        logger: Logger
    """
    if not documents:
        logger.warning(f"  ⚠️  Nenhum documento para indexar em {index_name}")
        return

    logger.info(f"\n{'='*60}")
    logger.info(f"Indexando: {index_name}")
    logger.info(f"Total de documentos: {len(documents)}")
    logger.info(f"{'='*60}")

    # Criar cliente para este índice
    credential = AzureKeyCredential(api_key)
    search_client = SearchClient(
        endpoint=endpoint,
        index_name=index_name,
        credential=credential
    )

    try:
        # Fazer upload
        start_time = time.time()
        total_success, total_failed = upload_documents_batch(
            search_client,
            documents,
            batch_size,
            logger
        )
        elapsed_time = time.time() - start_time

        # Summary
        logger.info(f"\n✓ Indexing completed:")
        logger.info(f"  - Success: {total_success}")
        logger.info(f"  - Failed: {total_failed}")
        logger.info(f"  - Time: {elapsed_time:.2f}s")

        if total_failed > 0:
            logger.warning(f"  ⚠️  {total_failed} documents failed")

    except Exception as e:
        logger.error(f"❌ Erro ao indexar {index_name}: {e}")
        raise


def verify_indexing(
    endpoint: str,
    api_key: str,
    index_name: str,
    expected_count: int,
    logger: logging.Logger
):
    """
    Verifica se a indexação foi bem-sucedida.

    Args:
        endpoint: Endpoint do Azure Search
        api_key: API key
        index_name: Nome do índice
        expected_count: Número esperado de documentos
        logger: Logger
    """
    credential = AzureKeyCredential(api_key)
    search_client = SearchClient(
        endpoint=endpoint,
        index_name=index_name,
        credential=credential
    )

    try:
        # Buscar contagem total
        result = search_client.search("*", include_total_count=True)
        actual_count = result.get_count()

        logger.info(f"\n{'='*60}")
        logger.info(f"Verificação: {index_name}")
        logger.info(f"{'='*60}")
        logger.info(f"  Esperado: {expected_count} documentos")
        logger.info(f"  Indexado: {actual_count} documentos")

        if actual_count == expected_count:
            logger.info(f"  ✓ Verificação OK!")
        else:
            logger.warning(f"  ⚠️  Diferença de {expected_count - actual_count} documentos")

    except Exception as e:
        logger.error(f"❌ Erro na verificação de {index_name}: {e}")


def main():
    """Main entry point."""
    logger = setup_logging()

    # Carregar configuração
    config_path = Path(__file__).parent / 'config.json'

    if not config_path.exists():
        logger.error("❌ Arquivo config.json não encontrado!")
        sys.exit(1)

    with open(config_path, 'r') as f:
        config = json.load(f)

    endpoint = config['azure_search']['endpoint']
    api_key = config['azure_search']['api_key']
    batch_size = config['settings']['batch_size']

    if 'SEU-RECURSO' in endpoint or 'SUA_API_KEY' in api_key:
        logger.error("❌ Configure o endpoint e API key do Azure em azure_config.json")
        sys.exit(1)

    # Verificar se dados preparados existem
    prepared_data_dir = Path(__file__).parent / 'prepared_data'

    if not prepared_data_dir.exists():
        logger.error("❌ Diretório prepared_data não encontrado!")
        logger.error("Execute primeiro: python prepare_data.py")
        sys.exit(1)

    logger.info("=" * 60)
    logger.info("STARTING AZURE AI SEARCH INDEXING")
    logger.info("=" * 60)

    # Indexar cada entidade
    entities = ['tickets', 'problems', 'changes', 'incidents']
    total_start_time = time.time()

    for entity in entities:
        # Carregar dados preparados
        data_file = prepared_data_dir / f'{entity}_prepared.json'

        if not data_file.exists():
            logger.warning(f"⚠️  Arquivo não encontrado: {data_file}")
            continue

        with open(data_file, 'r', encoding='utf-8') as f:
            documents = json.load(f)

        # Skip if entity not in config indices
        if entity not in config['indices']:
            logger.info(f"⏭️  Pulando {entity} (não configurado nos índices)")
            continue

        # Indexar
        index_name = config['indices'][entity]

        try:
            index_entity(
                endpoint,
                api_key,
                index_name,
                documents,
                batch_size,
                logger
            )

            # Aguardar um pouco para Azure processar
            logger.info("Aguardando processamento no Azure...")
            time.sleep(5)

            # Verificar indexação
            verify_indexing(
                endpoint,
                api_key,
                index_name,
                len(documents),
                logger
            )

        except Exception as e:
            logger.error(f"❌ Erro ao indexar {entity}: {e}")
            continue

    total_elapsed = time.time() - total_start_time

    # Final summary
    logger.info("\n" + "=" * 60)
    logger.info("✅ INDEXING COMPLETED")
    logger.info("=" * 60)
    logger.info(f"Total time: {total_elapsed:.2f}s")
    logger.info("\nNext steps:")
    logger.info("1. Test queries in Azure Portal")
    logger.info("2. Configure your application to use the indices")
    logger.info("3. Implemente busca semântica (se habilitado)")
    logger.info("=" * 60)


if __name__ == '__main__':
    main()
