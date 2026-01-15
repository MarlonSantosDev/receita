"""
Script principal para consulta de CNPJ na Receita Federal.
"""

import argparse
import json
import os
import sys
from dotenv import load_dotenv

from utils import validar_cnpj, limpar_cnpj, formatar_cnpj
from anticaptcha_client import AntiCaptchaClient, AntiCaptchaError
from receita_client import ReceitaClient, ReceitaClientError


def carregar_configuracao():
    """Carrega variáveis de ambiente do arquivo .env."""
    load_dotenv()
    
    api_key = os.getenv('ANTICAPTCHA_API_KEY')
    if not api_key:
        print("ERRO: Variável ANTICAPTCHA_API_KEY não encontrada!")
        print("Crie um arquivo .env com sua chave da API do Anti-Captcha.")
        print("Exemplo: ANTICAPTCHA_API_KEY=sua_chave_aqui")
        sys.exit(1)
    
    # ========================================================================
    # CONFIGURAÇÃO DE PROXY PARA ANTI-CAPTCHA
    # ========================================================================
    # O Anti-Captcha pode funcionar de duas formas:
    # 1. HCaptchaTask (com proxy) - Recomendado para melhor taxa de sucesso
    # 2. HCaptchaTaskProxyless (sem proxy) - Pode ter limitações
    #
    # A variável ANTICAPTCHA_USE_PROXY controla qual modo usar:
    # - true: Usa proxy (se configurado) -> HCaptchaTask
    # - false: Não usa proxy -> HCaptchaTaskProxyless
    # - Não especificado: Comportamento automático (usa proxy se configurado)
    # ========================================================================
    use_proxy_anticaptcha = os.getenv('ANTICAPTCHA_USE_PROXY', '').lower() in ['true', '1', 'yes', 'sim']
    
    proxy_config = None
    
    # Modo 1: ANTICAPTCHA_USE_PROXY=true -> Força uso de proxy
    if use_proxy_anticaptcha:
        proxy_type = os.getenv('PROXY_TYPE')
        proxy_address = os.getenv('PROXY_ADDRESS')
        proxy_port = os.getenv('PROXY_PORT')
        
        if proxy_type and proxy_address and proxy_port:
            proxy_config = {
                "proxyType": proxy_type,
                "proxyAddress": proxy_address,
                "proxyPort": proxy_port
            }
            
            # Adiciona autenticação se fornecida
            proxy_login = os.getenv('PROXY_LOGIN')
            proxy_password = os.getenv('PROXY_PASSWORD')
            
            if proxy_login:
                proxy_config["proxyLogin"] = proxy_login
            if proxy_password:
                proxy_config["proxyPassword"] = proxy_password
        else:
            print("⚠ AVISO: ANTICAPTCHA_USE_PROXY=true mas proxy não está configurado completamente.")
            print("  Verifique PROXY_TYPE, PROXY_ADDRESS e PROXY_PORT no arquivo .env")
            print("  Continuando sem proxy no Anti-Captcha...")
    # Modo 2: ANTICAPTCHA_USE_PROXY não especificado -> Comportamento automático
    # (compatibilidade com versões anteriores: usa proxy se estiver configurado)
    elif os.getenv('ANTICAPTCHA_USE_PROXY') is None:
        proxy_type = os.getenv('PROXY_TYPE')
        proxy_address = os.getenv('PROXY_ADDRESS')
        proxy_port = os.getenv('PROXY_PORT')
        
        if proxy_type and proxy_address and proxy_port:
            proxy_config = {
                "proxyType": proxy_type,
                "proxyAddress": proxy_address,
                "proxyPort": proxy_port
            }
            
            # Adiciona autenticação se fornecida
            proxy_login = os.getenv('PROXY_LOGIN')
            proxy_password = os.getenv('PROXY_PASSWORD')
            
            if proxy_login:
                proxy_config["proxyLogin"] = proxy_login
            if proxy_password:
                proxy_config["proxyPassword"] = proxy_password
    
    return api_key, proxy_config


def exibir_resultado_json(dados: dict):
    """Exibe o resultado em formato JSON."""
    print("\n" + "="*80)
    print("RESULTADO (JSON)")
    print("="*80)
    
    # Remove HTML do JSON para melhor legibilidade
    dados_json = {k: v for k, v in dados.items() if k not in ['html_comprovante']}
    
    print(json.dumps(dados_json, indent=2, ensure_ascii=False))


def exibir_resultado_texto(dados: dict):
    """Exibe o resultado em formato texto legível."""
    print("\n" + "="*80)
    print("RESULTADO (TEXTO FORMATADO)")
    print("="*80)
    
    # Exibe dados estruturados
    if 'cnpj' in dados:
        print(f"\nCNPJ: {dados['cnpj']}")
    
    # Exibe outros campos
    for chave, valor in dados.items():
        if chave not in ['cnpj', 'cnpj_limpo', 'html_comprovante', 'texto_formatado']:
            if valor and str(valor).strip():
                print(f"{chave}: {valor}")
    
    # Exibe texto formatado do HTML se disponível
    if 'texto_formatado' in dados and dados['texto_formatado']:
        print("\n" + "-"*80)
        print("CONTEÚDO DO COMPROVANTE:")
        print("-"*80)
        print(dados['texto_formatado'])


def main():
    """Função principal."""
    parser = argparse.ArgumentParser(
        description='Consulta CNPJ na Receita Federal',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  python main.py 50787666000100
  python main.py 50.787.666/0001-00
        """
    )
    
    parser.add_argument(
        'cnpj',
        type=str,
        help='CNPJ a ser consultado (com ou sem formatação)'
    )
    
    parser.add_argument(
        '--json-only',
        action='store_true',
        help='Exibir apenas resultado em JSON'
    )
    
    parser.add_argument(
        '--text-only',
        action='store_true',
        help='Exibir apenas resultado em texto'
    )
    
    parser.add_argument(
        '--skip-validation',
        action='store_true',
        help='Pular validação de dígitos verificadores (permite consultar CNPJs mesmo com dígitos incorretos)'
    )
    
    args = parser.parse_args()
    
    # Valida formato básico do CNPJ (14 dígitos)
    cnpj_limpo = limpar_cnpj(args.cnpj)
    if len(cnpj_limpo) != 14:
        print(f"ERRO: CNPJ deve ter 14 dígitos, recebido: {len(cnpj_limpo)} dígitos")
        sys.exit(1)
    
    # Verifica se todos os dígitos são iguais (CNPJ inválido)
    if len(set(cnpj_limpo)) == 1:
        print(f"ERRO: CNPJ inválido (todos os dígitos são iguais): {args.cnpj}")
        sys.exit(1)
    
    # Valida dígitos verificadores (opcional)
    cnpj_valido = validar_cnpj(args.cnpj)
    if not cnpj_valido:
        if args.skip_validation:
            print(f"⚠ AVISO: CNPJ pode ter dígitos verificadores incorretos: {args.cnpj}")
            print("  Continuando com a consulta (validação pulada)...")
        else:
            print(f"⚠ AVISO: CNPJ pode ter dígitos verificadores incorretos: {args.cnpj}")
            print("  A consulta será tentada mesmo assim.")
            print("  Use --skip-validation para suprimir este aviso em execuções futuras.")
    
    # cnpj_limpo já foi calculado acima
    cnpj_formatado = formatar_cnpj(cnpj_limpo)
    
    print(f"Consultando CNPJ: {cnpj_formatado}")
    print("-" * 80)
    
    try:
        # ETAPA 1: Carrega configuração
        print("[1/6] Carregando configuração...")
        api_key, proxy_config = carregar_configuracao()
        print("✓ Configuração carregada com sucesso")
        
        # ETAPA 2: Inicializa clientes
        print("\n[2/6] Inicializando clientes...")
        anticaptcha = AntiCaptchaClient(api_key, proxy_config)
        receita = ReceitaClient()
        if proxy_config:
            proxy_info = f"{proxy_config['proxyType']}://{proxy_config['proxyAddress']}:{proxy_config['proxyPort']}"
            if 'proxyLogin' in proxy_config:
                proxy_info += f" (usuário: {proxy_config['proxyLogin']})"
            print(f"✓ Anti-Captcha usando proxy: {proxy_info}")
        else:
            print("✓ Anti-Captcha em modo sem proxy (HCaptchaTaskProxyless)")
        print("✓ Clientes inicializados")
        
        # ETAPA 3: Resolve captcha
        print("\n[3/6] Resolvendo captcha...")
        try:
            website_url = f"{ReceitaClient.BASE_URL}/servicos/cnpjreva/cnpjreva_solicitacao.asp"
            captcha_token = anticaptcha.solve_hcaptcha(website_url, ReceitaClient.HCAPTCHA_SITE_KEY)
            print("✓ Captcha resolvido com sucesso")
        except AntiCaptchaError as e:
            print(f"✗ ERRO ao resolver captcha: {str(e)}")
            print("\nPONTO DE FALHA: Etapa 3 - Resolução do Captcha")
            print("MOTIVO: Não foi possível resolver o captcha hCaptcha")
            raise
        except Exception as e:
            print(f"✗ ERRO inesperado ao resolver captcha: {str(e)}")
            print("\nPONTO DE FALHA: Etapa 3 - Resolução do Captcha")
            print("MOTIVO: Erro inesperado durante a resolução do captcha")
            raise
        
        # ETAPA 4: Fazendo consulta
        print("\n[4/6] Fazendo consulta na Receita Federal...")
        try:
            dados = receita.consultar_cnpj(cnpj_limpo, captcha_token)
            print("✓ Consulta realizada com sucesso")
        except ReceitaClientError as e:
            print(f"✗ ERRO na consulta: {str(e)}")
            print("\nPONTO DE FALHA: Etapa 4 - Consulta na Receita Federal")
            print(f"MOTIVO: {str(e)}")
            raise
        except Exception as e:
            print(f"✗ ERRO inesperado na consulta: {str(e)}")
            print("\nPONTO DE FALHA: Etapa 4 - Consulta na Receita Federal")
            print("MOTIVO: Erro inesperado durante a consulta")
            raise
        
        # ETAPA 5: Extraindo dados HTML/JSON
        print("\n[5/6] Extraindo dados do HTML...")
        if not dados:
            print("✗ AVISO: Nenhum dado foi retornado da consulta")
            print("\nPONTO DE FALHA: Etapa 5 - Extração de Dados")
            print("MOTIVO: A consulta não retornou dados")
            sys.exit(1)
        
        campos_extraidos = [k for k in dados.keys() if k not in ['cnpj', 'cnpj_limpo', 'html_comprovante', 'texto_formatado']]
        if campos_extraidos:
            print(f"✓ {len(campos_extraidos)} campos extraídos do HTML")
        else:
            print("⚠ AVISO: Poucos dados extraídos do HTML (apenas texto formatado disponível)")
        
        # ETAPA 6: Saída
        print("\n[6/6] Gerando saída...")
        try:
            if args.json_only:
                exibir_resultado_json(dados)
            elif args.text_only:
                exibir_resultado_texto(dados)
            else:
                exibir_resultado_json(dados)
                exibir_resultado_texto(dados)
            print("✓ Saída gerada com sucesso")
        except Exception as e:
            print(f"✗ ERRO ao gerar saída: {str(e)}")
            print("\nPONTO DE FALHA: Etapa 6 - Geração de Saída")
            print("MOTIVO: Erro ao formatar ou exibir os resultados")
            raise
        
        print("\n" + "="*80)
        print("✓ CONSULTA CONCLUÍDA COM SUCESSO!")
        print("="*80)
        
    except AntiCaptchaError as e:
        print("\n" + "="*80)
        print("✗ ERRO NO ANTI-CAPTCHA")
        print("="*80)
        print(f"Motivo: {str(e)}")
        sys.exit(1)
    except ReceitaClientError as e:
        print("\n" + "="*80)
        print("✗ ERRO NA CONSULTA")
        print("="*80)
        print(f"Motivo: {str(e)}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\n⚠ Operação cancelada pelo usuário.")
        sys.exit(1)
    except Exception as e:
        print("\n" + "="*80)
        print("✗ ERRO INESPERADO")
        print("="*80)
        print(f"Motivo: {str(e)}")
        import traceback
        print("\nTraceback completo:")
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
