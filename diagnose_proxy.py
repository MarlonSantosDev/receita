"""
Script de diagnóstico completo para problemas de proxy.
"""

import os
import sys
import socket
import requests
from dotenv import load_dotenv


def test_dns_resolution(hostname):
    """Testa resolução DNS."""
    try:
        ip = socket.gethostbyname(hostname)
        print(f"   ✅ DNS resolvido: {hostname} -> {ip}")
        return ip
    except socket.gaierror:
        print(f"   ❌ Não foi possível resolver DNS: {hostname}")
        return None


def test_port_connection(address, port, timeout=5):
    """Testa conexão TCP direta na porta."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((address, int(port)))
        sock.close()
        
        if result == 0:
            print(f"   ✅ Porta {port} está aberta e acessível")
            return True
        else:
            print(f"   ❌ Porta {port} não está acessível (código: {result})")
            print(f"      Código {result}: ", end="")
            if result == 10061:
                print("Conexão recusada - serviço não está rodando")
            elif result == 10060:
                print("Timeout - porta pode estar bloqueada por firewall")
            elif result == 10051:
                print("Rede inacessível")
            else:
                print("Erro desconhecido")
            return False
    except Exception as e:
        print(f"   ❌ Erro ao testar porta: {str(e)}")
        return False


def test_proxy_http(proxy_config):
    """Testa conexão HTTP através do proxy."""
    proxy_type = proxy_config.get("proxyType", "http").lower()
    proxy_address = proxy_config["proxyAddress"]
    proxy_port = proxy_config["proxyPort"]
    proxy_login = proxy_config.get("proxyLogin")
    proxy_password = proxy_config.get("proxyPassword")
    
    # Monta URL do proxy
    if proxy_login and proxy_password:
        proxy_url = f"{proxy_type}://{proxy_login}:{proxy_password}@{proxy_address}:{proxy_port}"
    elif proxy_login:
        proxy_url = f"{proxy_type}://{proxy_login}@{proxy_address}:{proxy_port}"
    else:
        proxy_url = f"{proxy_type}://{proxy_address}:{proxy_port}"
    
    proxies = {
        "http": proxy_url,
        "https": proxy_url
    }
    
    print(f"   Testando: {proxy_type}://{proxy_address}:{proxy_port}")
    
    try:
        response = requests.get(
            "http://httpbin.org/ip",
            proxies=proxies,
            timeout=15
        )
        
        if response.status_code == 200:
            ip_data = response.json().get('origin', 'N/A')
            print(f"   ✅ Conexão HTTP bem-sucedida!")
            print(f"   IP através do proxy: {ip_data}")
            return True
        else:
            print(f"   ❌ Status HTTP {response.status_code}")
            return False
            
    except requests.exceptions.ProxyError as e:
        error_msg = str(e)
        print(f"   ❌ Erro de proxy: {error_msg[:100]}...")
        return False
    except Exception as e:
        print(f"   ❌ Erro: {str(e)[:100]}")
        return False


def main():
    """Função principal."""
    print("=" * 80)
    print("DIAGNÓSTICO COMPLETO DE PROXY")
    print("=" * 80)
    print()
    
    load_dotenv()
    
    proxy_type = os.getenv('PROXY_TYPE', 'http')
    proxy_address = os.getenv('PROXY_ADDRESS')
    proxy_port = os.getenv('PROXY_PORT')
    proxy_login = os.getenv('PROXY_LOGIN')
    proxy_password = os.getenv('PROXY_PASSWORD')
    
    if not proxy_address or not proxy_port:
        print("❌ Configuração incompleta no arquivo .env")
        print("   Verifique se PROXY_ADDRESS e PROXY_PORT estão definidos")
        sys.exit(1)
    
    print("📋 CONFIGURAÇÃO ATUAL:")
    print(f"   Tipo: {proxy_type}")
    print(f"   Endereço: {proxy_address}")
    print(f"   Porta: {proxy_port}")
    if proxy_login:
        print(f"   Usuário: {proxy_login}")
    if proxy_password:
        print(f"   Senha: {'*' * len(proxy_password)}")
    print()
    
    # Teste 1: Resolução DNS (se for hostname)
    print("1️⃣  TESTE DE DNS:")
    if not proxy_address.replace('.', '').isdigit():
        resolved_ip = test_dns_resolution(proxy_address)
        if resolved_ip:
            proxy_address = resolved_ip
            print(f"   ℹ️  Usando IP: {proxy_address}")
    else:
        print(f"   ✅ Endereço IP direto: {proxy_address}")
    print()
    
    # Teste 2: Conectividade de porta
    print("2️⃣  TESTE DE CONECTIVIDADE:")
    port_ok = test_port_connection(proxy_address, proxy_port)
    print()
    
    if not port_ok:
        print("⚠️  PROBLEMA DETECTADO:")
        print("   A porta não está acessível. Possíveis causas:")
        print("   1. O proxy não está rodando")
        print("   2. Firewall bloqueando a conexão")
        print("   3. Endereço ou porta incorretos")
        print("   4. Proxy em outra rede/VPN")
        print()
        print("💡 SOLUÇÕES:")
        print("   - Verifique se o serviço de proxy está rodando")
        print("   - Teste com: telnet " + proxy_address + " " + proxy_port)
        print("   - Verifique configurações de firewall")
        print("   - Confirme endereço e porta com o provedor do proxy")
        sys.exit(1)
    
    # Teste 3: Conexão HTTP através do proxy
    print("3️⃣  TESTE DE PROXY HTTP:")
    proxy_config = {
        "proxyType": proxy_type,
        "proxyAddress": proxy_address,
        "proxyPort": proxy_port
    }
    
    if proxy_login:
        proxy_config["proxyLogin"] = proxy_login
    if proxy_password:
        proxy_config["proxyPassword"] = proxy_password
    
    http_ok = test_proxy_http(proxy_config)
    print()
    
    if http_ok:
        print("=" * 80)
        print("✅ TODOS OS TESTES PASSARAM!")
        print("   Seu proxy está configurado corretamente.")
        print("   Você pode usar o script principal agora.")
        print("=" * 80)
        sys.exit(0)
    else:
        print("=" * 80)
        print("❌ FALHA NO TESTE HTTP")
        print()
        print("💡 POSSÍVEIS SOLUÇÕES:")
        print("   1. Verifique as credenciais (usuário/senha)")
        print("   2. Confirme o tipo de proxy (http/https/socks4/socks5)")
        print("   3. Verifique se o proxy requer autenticação")
        print("   4. Teste com outro serviço de proxy")
        print("=" * 80)
        sys.exit(1)


if __name__ == '__main__':
    main()
