# Consulta CNPJ - Receita Federal

Script Python para consultar CNPJ no site da Receita Federal, automatizando a resolução do captcha hCaptcha usando o serviço Anti-Captcha.

## Requisitos

- Python 3.8 ou superior
- Ambiente virtual (`.venv` já criado)
- Chave da API do Anti-Captcha

## Instalação

1. Ative o ambiente virtual:
```bash
.venv\Scripts\activate
```

2. Instale as dependências:
```bash
pip install -r requirements.txt
```

3. Configure a chave do Anti-Captcha e o proxy:
   - Crie um arquivo `.env` na raiz do projeto
   - Adicione sua chave e configuração do proxy:
```
ANTICAPTCHA_API_KEY=sua_chave_aqui

# Usar Proxy no Anti-Captcha (opcional)
# true = usa proxy (se configurado abaixo) - recomendado
# false = não usa proxy (modo HCaptchaTaskProxyless)
# Se não especificado, usa proxy automaticamente se estiver configurado
ANTICAPTCHA_USE_PROXY=true

# Configuração de Proxy (obrigatório se ANTICAPTCHA_USE_PROXY=true)
PROXY_TYPE=http
PROXY_ADDRESS=seu_proxy.com
PROXY_PORT=8080

# Autenticação do Proxy (opcional)
PROXY_LOGIN=usuario
PROXY_PASSWORD=senha
```

   Você pode obter uma chave em: https://anti-captcha.com/
   
   **Importante**: 
   - O uso de proxy é recomendado para melhor funcionamento do serviço Anti-Captcha.
   - Se `ANTICAPTCHA_USE_PROXY=true`, o proxy deve estar configurado completamente.
   - Se `ANTICAPTCHA_USE_PROXY=false`, o Anti-Captcha usará modo sem proxy (HCaptchaTaskProxyless).
   - Tipos de proxy suportados: `http`, `https`, `socks4`, `socks5`

## Uso

### Consulta básica

```bash
python main.py 50787666000100
```

Ou com formatação:

```bash
python main.py 50.787.666/0001-00
```

### Opções de saída

Exibir apenas JSON:
```bash
python main.py 50787666000100 --json-only
```

Exibir apenas texto formatado:
```bash
python main.py 50787666000100 --text-only
```

## Estrutura do Projeto

### Arquivos Principais
- `main.py` - Script principal com CLI
- `receita_client.py` - Cliente para interagir com a Receita Federal
- `anticaptcha_client.py` - Cliente para resolver captchas via Anti-Captcha
- `utils.py` - Funções auxiliares (formatação, validação, parsing)
- `requirements.txt` - Dependências do projeto
- `env.example.txt` - Exemplo de configuração do arquivo `.env`

### Arquivos Auxiliares (Opcionais)
- `test_proxy.py` - Script para testar configuração de proxy
- `diagnose_proxy.py` - Script de diagnóstico avançado para problemas de proxy
- `PROXY_SERVICES.md` - Lista de serviços de proxy recomendados

## Fluxo de Execução

1. Valida o CNPJ informado
2. Cria uma tarefa no Anti-Captcha para resolver o hCaptcha
3. Aguarda a resolução do captcha
4. Valida o captcha no site da Receita Federal
5. Realiza a sequência de requisições para obter os dados:
   - Status da consulta
   - Campos do formulário
   - Comprovante com os dados do CNPJ
6. Extrai e exibe os dados em JSON e texto formatado

## Tratamento de Erros

O script trata os seguintes erros:
- CNPJ inválido
- Chave do Anti-Captcha não configurada
- Erros na API do Anti-Captcha
- Erros nas requisições HTTP
- Timeout na resolução do captcha

## Configuração de Proxy

O script pode usar proxy para resolver os captchas via Anti-Captcha. Configure no arquivo `.env`:

### Controle de uso de proxy

- **ANTICAPTCHA_USE_PROXY**: Controla se o Anti-Captcha deve usar proxy
  - `true`: Usa proxy (se configurado) - **recomendado**
  - `false`: Não usa proxy (modo HCaptchaTaskProxyless)
  - Se não especificado: usa proxy automaticamente se estiver configurado

### Configuração do proxy (obrigatório se ANTICAPTCHA_USE_PROXY=true)

- **PROXY_TYPE**: Tipo do proxy (`http`, `https`, `socks4`, `socks5`)
- **PROXY_ADDRESS**: Endereço do proxy
- **PROXY_PORT**: Porta do proxy
- **PROXY_LOGIN**: Usuário do proxy (opcional)
- **PROXY_PASSWORD**: Senha do proxy (opcional)

### Exemplos de configuração

**Com proxy (recomendado):**
```
ANTICAPTCHA_USE_PROXY=true
PROXY_TYPE=http
PROXY_ADDRESS=seu_proxy.com
PROXY_PORT=8080
```

**Sem proxy:**
```
ANTICAPTCHA_USE_PROXY=false
```

**Comportamento automático (compatibilidade):**
```
# Não especificar ANTICAPTCHA_USE_PROXY
# Se proxy estiver configurado, usa; se não, não usa
PROXY_TYPE=http
PROXY_ADDRESS=seu_proxy.com
PROXY_PORT=8080
```

### Testando a configuração do proxy

Antes de usar o script principal, você pode testar se o proxy está configurado corretamente:

```bash
python test_proxy.py
```

Este script irá:
- Carregar a configuração do arquivo `.env`
- Testar a conexão com o proxy
- Mostrar o IP detectado através do proxy
- Indicar se a configuração está correta

### Onde obter um proxy?

Consulte o arquivo `PROXY_SERVICES.md` para uma lista de serviços de proxy recomendados (gratuitos e pagos).

## Notas

- O site key do hCaptcha está fixo no código (`af4fc5a3-1ac5-4e6d-819d-324d412a5e9d`)
- O script mantém uma sessão HTTP para preservar cookies entre requisições
- O parsing HTML pode precisar de ajustes se a estrutura do site mudar
- **Recomendado**: Use sempre um proxy configurado para melhor funcionamento