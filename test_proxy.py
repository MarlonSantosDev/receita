"""
Script para testar configuração de proxy antes de usar no script principal.
"""

import os
import sys
import socket
import requests
from dotenv import load_dotenv


def test_proxy_connection(proxy_config: dict) -> bool:
    """
    Testa a conexão com o proxy.
    
    Args:
        proxy_config: Configuração do proxy
        
    Returns:
        True se a conexão foi bem-sucedida, False caso contrário
    """
    import socket
    
    proxy_type = proxy_config.get("proxyType", "http").lower()
    proxy_address = proxy_config["proxyAddress"]
    proxy_port = proxy_config["proxyPort"]
    proxy_login = proxy_config.get("proxyLogin")
    proxy_password = proxy_config.get("proxyPassword")
    
    print(f"Testando conexão com proxy: {proxy_type}://{proxy_address}:{proxy_port}")
    print()
    
    # Teste 1: Verifica se consegue resolver o DNS e conectar na porta
    print("1. Testando conectividade básica...")
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        result = sock.connect_ex((proxy_address, int(proxy_port)))
        sock.close()
        
        if result == 0:
            print("   ✅ Porta acessível")
        else:
            print(f"   ❌ Porta {proxy_port} não está acessível (código: {result})")
            print("   💡 Verifique se o proxy está rodando e se o firewall permite conexões")
            return False
    except socket.gaierror:
        print(f"   ❌ Não foi possível resolver o endereço {proxy_address}")
        print("   💡 Verifique se o endereço do proxy está correto")
        return False
    except Exception as e:
        print(f"   ⚠️  Erro ao testar conectividade: {str(e)}")
    print()
    
    # Teste 2: Testa conexão HTTP através do proxy
    print("2. Testando conexão HTTP através do proxy...")
    
    # Monta a URL do proxy
    if proxy_login and proxy_password:
        proxy_url = f"{proxy_type}://{proxy_login}:{proxy_password}@{proxy_address}:{proxy_port}"
        proxy_url_display = f"{proxy_type}://{proxy_login}:***@{proxy_address}:{proxy_port}"
    else:
        proxy_url = f"{proxy_type}://{proxy_address}:{proxy_port}"
        proxy_url_display = proxy_url
    
    print(f"   URL do proxy: {proxy_url_display}")
    
    proxies = {
        "http": proxy_url,
        "https": proxy_url
    }
    
    try:
        # Testa com um site simples
        response = requests.get(
            "http://httpbin.org/ip",
            proxies=proxies,
            timeout=15
        )
        
        if response.status_code == 200:
            print("   ✅ Conexão HTTP bem-sucedida!")
            ip_data = response.json().get('origin', 'N/A')
            print(f"   IP detectado: {ip_data}")
            return True
        else:
            print(f"   ❌ Erro na conexão: Status {response.status_code}")
            return False
            
    except requests.exceptions.ProxyError as e:
        error_msg = str(e)
        print(f"   ❌ Erro de proxy: {error_msg}")
        
        # Análise mais detalhada do erro
        if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
            print("   💡 O proxy não está respondendo. Verifique:")
            print("      - Se o proxy está rodando")
            print("      - Se o endereço e porta estão corretos")
            print("      - Se há firewall bloqueando a conexão")
        elif "authentication" in error_msg.lower() or "401" in error_msg or "407" in error_msg:
            print("   💡 Erro de autenticação. Verifique:")
            print("      - Se o usuário e senha estão corretos")
            print("      - Se o proxy requer autenticação")
        elif "connection refused" in error_msg.lower():
            print("   💡 Conexão recusada. Verifique:")
            print("      - Se o proxy está rodando na porta especificada")
            print("      - Se o tipo de proxy está correto (http/https/socks4/socks5)")
        
        return False
    except requests.exceptions.Timeout:
        print("   ❌ Timeout ao conectar com o proxy (15 segundos)")
        print("   💡 O proxy pode estar lento ou inacessível")
        return False
    except requests.exceptions.ConnectionError as e:
        print(f"   ❌ Erro de conexão: {str(e)}")
        print("   💡 Verifique se o proxy está acessível da sua rede")
        return False
    except Exception as e:
        print(f"   ❌ Erro inesperado: {str(e)}")
        return False


def main():
    """Função principal."""
    print("=" * 80)
    print("TESTE DE CONFIGURAÇÃO DE PROXY")
    print("=" * 80)
    print()
    
    # Carrega variáveis de ambiente
    load_dotenv()
    
    proxy_type = os.getenv('PROXY_TYPE')
    proxy_address = os.getenv('PROXY_ADDRESS')
    proxy_port = os.getenv('PROXY_PORT')
    
    if not proxy_type or not proxy_address or not proxy_port:
        print("❌ Configuração de proxy não encontrada no arquivo .env")
        print()
        print("Adicione as seguintes variáveis ao arquivo .env:")
        print("  PROXY_TYPE=http")
        print("  PROXY_ADDRESS=seu_proxy.com")
        print("  PROXY_PORT=8080")
        print("  PROXY_LOGIN=usuario (opcional)")
        print("  PROXY_PASSWORD=senha (opcional)")
        sys.exit(1)
    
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
    
    print(f"Tipo: {proxy_type}")
    print(f"Endereço: {proxy_address}")
    print(f"Porta: {proxy_port}")
    if proxy_login:
        print(f"Usuário: {proxy_login}")
    print()
    
    # Testa a conexão
    if test_proxy_connection(proxy_config):
        print()
        print("✅ Proxy configurado corretamente! Você pode usar o script principal.")
        sys.exit(0)
    else:
        print()
        print("❌ Falha na conexão com o proxy. Verifique:")
        print("   1. Se o endereço e porta estão corretos")
        print("   2. Se o proxy está acessível")
        print("   3. Se as credenciais estão corretas (se necessário)")
        sys.exit(1)


if __name__ == '__main__':
    main()
