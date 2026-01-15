# Serviços de Proxy Recomendados

Este documento lista alguns serviços de proxy que podem ser usados com o script de consulta CNPJ.

## ⚠️ Importante

- O script precisa de um proxy **residencial** ou **datacenter** que suporte conexões HTTPS
- O proxy deve ter baixa latência para melhor performance
- Alguns serviços oferecem proxies gratuitos, mas podem ter limitações

## Serviços de Proxy Pagos (Recomendados)

### 1. **Bright Data (antigo Luminati)**
- **Website**: https://brightdata.com/
- **Tipo**: Residencial e Datacenter
- **Preço**: A partir de $500/mês
- **Vantagens**: Alta qualidade, muitos IPs, boa documentação
- **Desvantagens**: Preço alto

### 2. **Smartproxy**
- **Website**: https://smartproxy.com/
- **Tipo**: Residencial e Datacenter
- **Preço**: A partir de $14/mês
- **Vantagens**: Preço acessível, boa qualidade
- **Desvantagens**: Limitações de tráfego

### 3. **Oxylabs**
- **Website**: https://oxylabs.io/
- **Tipo**: Residencial e Datacenter
- **Preço**: A partir de $300/mês
- **Vantagens**: Alta qualidade, muitos IPs
- **Desvantagens**: Preço alto

### 4. **Proxy-Cheap**
- **Website**: https://proxy-cheap.com/
- **Tipo**: Datacenter
- **Preço**: A partir de $3/mês
- **Vantagens**: Preço muito baixo
- **Desvantagens**: Qualidade pode variar

### 5. **IPRoyal**
- **Website**: https://iproyal.com/
- **Tipo**: Residencial e Datacenter
- **Preço**: A partir de $1.75/GB
- **Vantagens**: Preço por uso, flexível
- **Desvantagens**: Pode ficar caro com muito uso

## Serviços de Proxy Gratuitos (Para Testes)

### ⚠️ Aviso
Proxies gratuitos geralmente têm:
- Baixa confiabilidade
- Limitações de velocidade
- Pode não funcionar com HTTPS
- Podem ser inseguros

### Opções Gratuitas:

1. **Free Proxy List**
   - Website: https://www.proxy-list.download/
   - Lista de proxies públicos
   - Use apenas para testes

2. **ProxyScrape**
   - Website: https://proxyscrape.com/
   - API para obter proxies gratuitos
   - Limitações de uso

## Como Configurar

### Exemplo com Proxy HTTP:

```env
PROXY_TYPE=http
PROXY_ADDRESS=proxy.example.com
PROXY_PORT=8080
PROXY_LOGIN=usuario
PROXY_PASSWORD=senha
```

### Exemplo com Proxy SOCKS5:

```env
PROXY_TYPE=socks5
PROXY_ADDRESS=proxy.example.com
PROXY_PORT=1080
PROXY_LOGIN=usuario
PROXY_PASSWORD=senha
```

## Testando o Proxy

Use o script `test_proxy.py` para testar sua configuração:

```bash
python test_proxy.py
```

Este script irá:
1. Carregar a configuração do arquivo `.env`
2. Testar a conexão com o proxy
3. Mostrar o IP detectado através do proxy
4. Indicar se a configuração está correta

## Proxy Local (Para Desenvolvimento)

Se você quiser testar localmente, pode usar ferramentas como:

- **Squid Proxy**: https://www.squid-cache.org/
- **3proxy**: https://3proxy.org/
- **Tinyproxy**: https://tinyproxy.github.io/

## Recomendações

1. **Para Produção**: Use um serviço pago confiável
2. **Para Testes**: Pode usar proxies gratuitos, mas tenha cuidado
3. **Sempre teste**: Use `test_proxy.py` antes de usar no script principal
4. **Rotação de IPs**: Alguns serviços oferecem rotação automática de IPs

## Suporte

Se tiver problemas com o proxy:
1. Execute `test_proxy.py` para diagnosticar
2. Verifique se o proxy suporta HTTPS
3. Confirme que as credenciais estão corretas
4. Teste a conexão manualmente com `curl` ou `wget`
