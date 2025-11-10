#!/usr/bin/env python3
"""
Script principal que executa todo o pipeline:
1. Extrai dados do FreshService
2. Prepara dados (combina tickets com conversas)
3. Cria índices no Azure AI Search
4. Indexa os dados no Azure

Execute: python run_all.py
"""

import json
import logging
import subprocess
import sys
from pathlib import Path


def setup_logging():
    """Configura logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)


def run_script(script_name: str, logger: logging.Logger) -> bool:
    """
    Executa um script Python.

    Args:
        script_name: Nome do script (ex: 'extract_data.py')
        logger: Logger

    Returns:
        True se sucesso, False se falha
    """
    logger.info(f"\n{'='*60}")
    logger.info(f"Executando: {script_name}")
    logger.info(f"{'='*60}\n")

    try:
        result = subprocess.run(
            [sys.executable, script_name],
            check=True,
            capture_output=False,
            text=True
        )
        logger.info(f"✓ {script_name} concluído com sucesso!")
        return True

    except subprocess.CalledProcessError as e:
        logger.error(f"❌ Erro ao executar {script_name}")
        logger.error(f"Código de saída: {e.returncode}")
        return False
    except Exception as e:
        logger.error(f"❌ Erro inesperado ao executar {script_name}: {e}")
        return False


def validate_config(logger: logging.Logger) -> bool:
    """
    Valida se o arquivo de configuração existe e está correto.

    Args:
        logger: Logger

    Returns:
        True se configuração é válida
    """
    config_path = Path(__file__).parent / 'config.json'

    if not config_path.exists():
        logger.error("❌ Arquivo config.json não encontrado!")
        logger.error("\nPara começar:")
        logger.error("1. Copie o arquivo exemplo:")
        logger.error("   cp config.example.json config.json")
        logger.error("\n2. Edite config.json e configure:")
        logger.error("   - FreshService API key e domain")
        logger.error("   - Azure AI Search endpoint e API key")
        return False

    try:
        with open(config_path, 'r') as f:
            config = json.load(f)

        # Validar FreshService
        if 'freshservice' not in config:
            logger.error("❌ Configuração 'freshservice' não encontrada em config.json")
            return False

        fs_config = config['freshservice']
        if fs_config.get('api_key', '') in ['', 'SUA_API_KEY_FRESHSERVICE']:
            logger.error("❌ Configure a API key do FreshService em config.json")
            return False

        if fs_config.get('domain', '') in ['', 'seu-dominio.freshservice.com']:
            logger.error("❌ Configure o domain do FreshService em config.json")
            return False

        # Validar Azure
        if 'azure_search' not in config:
            logger.error("❌ Configuração 'azure_search' não encontrada em config.json")
            return False

        azure_config = config['azure_search']
        if azure_config.get('endpoint', '') in ['', 'https://SEU-RECURSO.search.windows.net']:
            logger.error("❌ Configure o endpoint do Azure AI Search em config.json")
            return False

        if azure_config.get('api_key', '') in ['', 'SUA_API_KEY_AZURE']:
            logger.error("❌ Configure a API key do Azure AI Search em config.json")
            return False

        logger.info("✓ Configuração validada com sucesso!")
        return True

    except json.JSONDecodeError as e:
        logger.error(f"❌ Erro ao ler config.json: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ Erro ao validar configuração: {e}")
        return False


def main():
    """Main entry point."""
    logger = setup_logging()

    print("=" * 60)
    print("AGENTE EFICIENTI - PIPELINE COMPLETO")
    print("=" * 60)
    print("\nEste script executará:")
    print("1. Extração de dados do FreshService")
    print("2. Preparação de dados (combinar tickets + conversas)")
    print("3. Criação de índices no Azure AI Search")
    print("4. Indexação dos dados no Azure")
    print("=" * 60)

    # Validar configuração
    logger.info("\nValidando configuração...")
    if not validate_config(logger):
        logger.error("\n❌ Corrija a configuração antes de continuar.")
        sys.exit(1)

    # Perguntar confirmação
    print("\n⚠️  Este processo pode levar de 20-40 minutos dependendo da quantidade de dados.")
    response = input("\nDeseja continuar? (s/n): ").strip().lower()

    if response not in ['s', 'y', 'sim', 'yes']:
        logger.info("Operação cancelada pelo usuário.")
        sys.exit(0)

    # Executar pipeline
    scripts = [
        ('extract_data.py', 'Extração do FreshService'),
        ('prepare_data.py', 'Preparação de dados'),
        ('create_index.py', 'Criação de índices no Azure'),
        ('index_data.py', 'Indexação no Azure'),
    ]

    failed = []

    for script, description in scripts:
        logger.info(f"\n\n{'#'*60}")
        logger.info(f"ETAPA: {description}")
        logger.info(f"{'#'*60}\n")

        if not run_script(script, logger):
            failed.append(script)
            logger.error(f"\n❌ Pipeline interrompido devido a erro em {script}")
            break

    # Resumo final
    print("\n\n" + "=" * 60)
    print("RESUMO DO PIPELINE")
    print("=" * 60)

    if not failed:
        print("\n✅ PIPELINE COMPLETED SUCCESSFULLY")
        print("\nAll data has been:")
        print("  ✓ Extracted from Freshservice")
        print("  ✓ Prepared and enriched")
        print("  ✓ Indexed in Azure AI Search")
        print("\nNext steps:")
        print("  1. Test queries in Azure Portal")
        print("  2. Configure your application")
    else:
        print("\n❌ PIPELINE FAILED")
        print(f"\nError in: {', '.join(failed)}")
        print("\nVerifique os logs acima para detalhes.")
        sys.exit(1)

    print("=" * 60)


if __name__ == '__main__':
    main()
