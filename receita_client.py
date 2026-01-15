"""
Cliente para interagir com o site da Receita Federal.
"""

import re
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from urllib.parse import urljoin, urlencode
from typing import Optional, Dict, Any
from bs4 import BeautifulSoup
from utils import formatar_cnpj, limpar_cnpj, parse_comprovante_html, extrair_texto_formatado
import urllib3


class EncodingHTTPAdapter(HTTPAdapter):
    """
    Adaptador HTTP personalizado que trata encoding corretamente.
    """
    
    def build_response(self, req, resp):
        """Sobrescreve build_response para tratar encoding antes do processamento."""
        response = super().build_response(req, resp)
        
        # Configura encoding para ISO-8859-1 se não estiver definido ou for UTF-8
        if response.encoding is None or response.encoding.lower() == 'utf-8':
            # Tenta detectar encoding do Content-Type
            content_type = response.headers.get('Content-Type', '')
            if 'charset=' in content_type:
                try:
                    charset = content_type.split('charset=')[1].split(';')[0].strip().lower()
                    if 'iso' in charset or 'latin' in charset or 'windows' in charset:
                        response.encoding = charset
                    else:
                        response.encoding = 'iso-8859-1'
                except:
                    response.encoding = 'iso-8859-1'
            else:
                response.encoding = 'iso-8859-1'
        
        return response


class ReceitaClientError(Exception):
    """Exceção personalizada para erros do cliente Receita."""
    pass


class ReceitaClient:
    """
    Cliente para consultar CNPJ no site da Receita Federal.
    """
    
    BASE_URL = "https://solucoes.receita.fazenda.gov.br"
    
    # Site key do hCaptcha
    HCAPTCHA_SITE_KEY = "af4fc5a3-1ac5-4e6d-819d-324d412a5e9d"
    
    def __init__(self):
        """
        Inicializa o cliente com uma sessão HTTP.
        
        IMPORTANTE: Este método aplica monkey patches para resolver problemas de encoding.
        O servidor da Receita Federal retorna dados em ISO-8859-1, mas o requests/urllib3
        tenta decodificar como UTF-8 por padrão, causando erros durante redirects.
        """
        # ========================================================================
        # MONKEY PATCH 1: Intercepta decodificação de strings no requests
        # ========================================================================
        # O requests usa to_native_string() internamente para decodificar headers e URLs
        # durante redirects. Este patch intercepta essas chamadas e tenta ISO-8859-1
        # quando UTF-8 falha, evitando UnicodeDecodeError.
        import requests._internal_utils
        import urllib3.util.response as urllib3_response
        
        # Salva a função original antes de substituir
        original_to_native_string = requests._internal_utils.to_native_string
        
        def safe_to_native_string(string, encoding='utf-8'):
            """
            Wrapper seguro que tenta ISO-8859-1 se UTF-8 falhar.
            
            Fluxo:
            1. Tenta decodificar com encoding padrão (UTF-8)
            2. Se falhar, tenta ISO-8859-1 (encoding do servidor)
            3. Se ainda falhar, usa errors='replace' para evitar crash
            """
            try:
                return original_to_native_string(string, encoding)
            except (UnicodeDecodeError, UnicodeError):
                # UTF-8 falhou - tenta ISO-8859-1 (encoding do servidor da Receita)
                try:
                    if isinstance(string, bytes):
                        return string.decode('iso-8859-1')
                    return original_to_native_string(string, 'iso-8859-1')
                except:
                    # Última tentativa: substitui caracteres inválidos por '?'
                    # Isso evita crash mas pode perder informação
                    if isinstance(string, bytes):
                        return string.decode('iso-8859-1', errors='replace')
                    return string
        
        # Aplica o patch substituindo a função original
        requests._internal_utils.to_native_string = safe_to_native_string
        
        # ========================================================================
        # MONKEY PATCH 2: Intercepta decodificação de headers no urllib3
        # ========================================================================
        # O urllib3 também tenta decodificar headers como UTF-8. Este patch
        # intercepta get_header_value() para tratar encoding corretamente.
        if hasattr(urllib3_response, 'get_header_value'):
            original_get_header_value = urllib3_response.get_header_value
            
            def safe_get_header_value(headers, name, default=None):
                """
                Wrapper seguro para obter valores de headers com encoding correto.
                
                Importante: O header Location em redirects pode conter caracteres
                especiais (acentos) que precisam ser decodificados como ISO-8859-1.
                """
                try:
                    return original_get_header_value(headers, name, default)
                except (UnicodeDecodeError, UnicodeError):
                    # Se UTF-8 falhar, obtém o header bruto e decodifica manualmente
                    try:
                        if hasattr(headers, 'get'):
                            value = headers.get(name, default)
                            if isinstance(value, bytes):
                                # Decodifica como ISO-8859-1 (encoding do servidor)
                                return value.decode('iso-8859-1', errors='replace')
                            return value
                        return default
                    except:
                        return default
            
            # Aplica o patch
            urllib3_response.get_header_value = safe_get_header_value
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:147.0) Gecko/20100101 Firefox/147.0',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br, zstd',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'same-origin',
            'Sec-Fetch-User': '?1'
        })
        
        # Configura adaptador HTTP personalizado com retry e tratamento de encoding
        retry_strategy = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
        )
        adapter = EncodingHTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        
        # Hook para configurar encoding antes do processamento de redirects
        def response_hook(response, *args, **kwargs):
            # Configura encoding para ISO-8859-1 antes de processar redirects
            # Isso evita erros de encoding durante o processamento de redirects
            try:
                if response.encoding is None or response.encoding.lower() == 'utf-8':
                    # Tenta detectar encoding do Content-Type
                    content_type = response.headers.get('Content-Type', '')
                    if 'charset=' in content_type:
                        try:
                            charset = content_type.split('charset=')[1].split(';')[0].strip().lower()
                            if 'iso' in charset or 'latin' in charset or 'windows' in charset:
                                response.encoding = charset
                            else:
                                response.encoding = 'iso-8859-1'
                        except:
                            response.encoding = 'iso-8859-1'
                    else:
                        response.encoding = 'iso-8859-1'
            except Exception:
                # Se falhar, define ISO-8859-1 como padrão
                response.encoding = 'iso-8859-1'
            return response
        
        self.session.hooks['response'] = [response_hook]
    
    def _get_page(self, path: str, params: Optional[Dict] = None) -> str:
        """
        Faz uma requisição GET e retorna o HTML.
        
        Args:
            path: Caminho da URL
            params: Parâmetros de query string
            
        Returns:
            HTML da página
            
        Raises:
            ReceitaClientError: Se houver erro na requisição
        """
        url = f"{self.BASE_URL}{path}"
        max_redirects = 10
        current_url = url
        response = None
        
        try:
            # ========================================================================
            # PROCESSAMENTO MANUAL DE REDIRECTS
            # ========================================================================
            # Por que manual? O requests.processa redirects automaticamente, mas durante
            # esse processamento tenta decodificar headers (especialmente Location) como
            # UTF-8, causando UnicodeDecodeError quando o servidor usa ISO-8859-1.
            # 
            # Solução: Desabilitamos redirects automáticos (allow_redirects=False) e
            # processamos manualmente, decodificando o header Location corretamente.
            # ========================================================================
            for redirect_count in range(max_redirects):
                try:
                    # Faz requisição GET
                    # IMPORTANTE: allow_redirects=False para processar redirects manualmente
                    # O monkey patch deve interceptar erros de encoding antes que cheguem aqui
                    response = self.session.get(
                        current_url, 
                        params=params if redirect_count == 0 else None,  # Params apenas na primeira requisição
                        timeout=30,
                        allow_redirects=False  # CRÍTICO: Desabilita redirects automáticos
                    )
                except (UnicodeDecodeError, UnicodeError) as e:
                    # Se houver erro de encoding durante a requisição (não deveria chegar aqui com o monkey patch)
                    # Mas se chegar, tenta recuperar
                    error_details = f"Tipo: {type(e).__name__}, Mensagem: {str(e)}"
                    if hasattr(e, 'start'):
                        error_details += f", Posição: byte {e.start}"
                    
                    # Tenta fazer a requisição novamente com tratamento especial
                    try:
                        # Usa urllib3 diretamente como fallback
                        import urllib3
                        http = urllib3.PoolManager()
                        resp = http.request(
                            'GET',
                            current_url + ('?' + urlencode(params) if params else ''),
                            headers=self.session.headers,
                            timeout=30,
                            redirect=False
                        )
                        # Converte para objeto Response do requests
                        from requests import Response
                        response = Response()
                        response.status_code = resp.status
                        response.headers = resp.headers
                        response._content = resp.data
                        response.url = current_url
                        response.encoding = 'iso-8859-1'
                        print(f"  ⚠ Erro de encoding recuperado usando urllib3 diretamente")
                    except Exception as fallback_error:
                        raise ReceitaClientError(
                            f"Erro de encoding durante requisição GET para {current_url}. "
                            f"Motivo: O servidor retornou headers ou dados em encoding diferente de UTF-8. "
                            f"Detalhes técnicos: {error_details}. "
                            f"Tentativa de recuperação falhou: {str(fallback_error)}"
                        )
                
                # ========================================================================
                # LEITURA DO CONTEÚDO
                # ========================================================================
                # Usa response.content (não response.raw.read()) porque:
                # 1. response.content já descomprime automaticamente (gzip, deflate, etc)
                # 2. response.raw.read() requer seek() que falha com conteúdo comprimido
                # 3. response.content retorna bytes, permitindo decodificação manual
                # ========================================================================
                try:
                    content = response.content  # Já descomprime automaticamente
                except Exception as e:
                    raise ReceitaClientError(
                        f"Erro ao ler conteúdo da resposta de {current_url}. "
                        f"Motivo: {str(e)}"
                    )
                
                # ========================================================================
                # PROCESSAMENTO DE REDIRECTS
                # ========================================================================
                # Se a resposta for um redirect (301, 302, 303, 307, 308), precisamos:
                # 1. Extrair o header Location (que pode estar em ISO-8859-1)
                # 2. Decodificar corretamente (não como UTF-8)
                # 3. Construir a URL completa do redirect
                # 4. Fazer nova requisição para a URL redirecionada
                # ========================================================================
                if response.status_code in (301, 302, 303, 307, 308):
                    location = None
                    try:
                        # Extrai o header Location (pode ser bytes ou string)
                        location_raw = response.headers.get('Location')
                        if location_raw:
                            if isinstance(location_raw, bytes):
                                # Se for bytes, decodifica como ISO-8859-1 (encoding do servidor)
                                try:
                                    location = location_raw.decode('iso-8859-1')
                                except:
                                    # Fallback: tenta UTF-8 com substituição de erros
                                    location = location_raw.decode('utf-8', errors='replace')
                            else:
                                # Já é string, usa diretamente
                                location = location_raw
                    except Exception as e:
                        raise ReceitaClientError(
                            f"Erro ao processar header Location do redirect. "
                            f"URL: {current_url}, Status: {response.status_code}. "
                            f"Motivo: {str(e)}"
                        )
                    
                    if not location:
                        response.raise_for_status()
                        break
                    
                    # ========================================================================
                    # CONSTRUÇÃO DA URL DO REDIRECT
                    # ========================================================================
                    # O header Location pode ser:
                    # - Relativo absoluto: /caminho/pagina.asp -> adiciona BASE_URL
                    # - Absoluto: http://exemplo.com/pagina -> usa diretamente
                    # - Relativo: pagina.asp -> usa urljoin para resolver
                    # ========================================================================
                    if location.startswith('/'):
                        # URL relativa absoluta: /servicos/cnpjreva/...
                        current_url = f"{self.BASE_URL}{location}"
                    elif location.startswith('http'):
                        # URL absoluta: https://exemplo.com/...
                        current_url = location
                    else:
                        # URL relativa: pagina.asp -> resolve em relação à URL atual
                        current_url = urljoin(current_url, location)
                    
                    # Limpa params após primeiro redirect (não reenvia em redirects)
                    params = None
                    continue  # Faz nova requisição para a URL redirecionada
                
                # ========================================================================
                # RESPOSTA FINAL (não é redirect)
                # ========================================================================
                # Se chegou aqui, a resposta não é um redirect. Verifica status HTTP
                # e decodifica o conteúdo com o encoding correto.
                # ========================================================================
                response.raise_for_status()  # Lança exceção se status >= 400
                
                # ========================================================================
                # DECODIFICAÇÃO DO CONTEÚDO
                # ========================================================================
                # O servidor da Receita Federal retorna HTML em ISO-8859-1, mas pode
                # não especificar isso no header Content-Type. Precisamos:
                # 1. Tentar detectar encoding do Content-Type
                # 2. Se não encontrar, usar ISO-8859-1 como padrão
                # 3. Tentar múltiplos encodings se o primeiro falhar
                # ========================================================================
                try:
                    # Encoding padrão para sites brasileiros (Receita Federal usa ISO-8859-1)
                    encoding = 'iso-8859-1'
                    
                    # Tenta detectar encoding do header Content-Type
                    # Exemplo: "text/html; charset=iso-8859-1"
                    content_type = response.headers.get('Content-Type', '')
                    if 'charset=' in content_type:
                        try:
                            # Extrai charset do Content-Type
                            charset = content_type.split('charset=')[1].split(';')[0].strip().lower()
                            # Valida se é um encoding latino (ISO, Latin, Windows)
                            if 'iso' in charset or 'latin' in charset or 'windows' in charset:
                                encoding = charset
                        except:
                            pass  # Se falhar, usa ISO-8859-1 padrão
                    
                    # Tenta decodificar com o encoding detectado
                    try:
                        html = content.decode(encoding)
                    except (UnicodeDecodeError, LookupError):
                        # Se falhar, tenta outros encodings latinos comuns
                        # Ordem: ISO-8859-1, Latin-1, Windows-1252, CP1252
                        for enc in ['iso-8859-1', 'latin-1', 'windows-1252', 'cp1252']:
                            try:
                                html = content.decode(enc)
                                break  # Sucesso, sai do loop
                            except:
                                continue  # Tenta próximo encoding
                        else:
                            # Se todos falharem, usa ISO-8859-1 com substituição de erros
                            # Isso garante que nunca vai crashar, mas pode perder alguns caracteres
                            html = content.decode('iso-8859-1', errors='replace')
                    
                    return html
                    
                except Exception as e:
                    raise ReceitaClientError(
                        f"Erro ao decodificar conteúdo da resposta de {current_url}. "
                        f"Tamanho do conteúdo: {len(content)} bytes. "
                        f"Motivo: {str(e)}"
                    )
            
            # Se chegou aqui após muitos redirects, retorna a última resposta
            if response:
                response.raise_for_status()
                content = response.content  # Usa .content ao invés de .raw.read()
                return content.decode('iso-8859-1', errors='replace')
            else:
                raise ReceitaClientError(f"Nenhuma resposta recebida de {url}")
                
        except ReceitaClientError:
            raise
        except (UnicodeDecodeError, UnicodeError) as e:
            # Erro de encoding capturado - tenta recuperar usando ISO-8859-1
            error_details = f"Tipo: {type(e).__name__}, Mensagem: {str(e)}"
            if hasattr(e, 'start'):
                error_details += f", Posição: byte {e.start}"
            if hasattr(e, 'end'):
                error_details += f"-{e.end}"
            
            # Tenta recuperar o conteúdo se possível
            if response and hasattr(response, 'content'):
                try:
                    content = response.content
                    html = content.decode('iso-8859-1', errors='replace')
                    print(f"  ⚠ Erro de encoding recuperado usando ISO-8859-1")
                    return html
                except:
                    pass
            
            raise ReceitaClientError(
                f"Erro de encoding ao acessar {url}. "
                f"Motivo: O servidor retornou dados em encoding diferente de UTF-8. "
                f"Detalhes: {error_details}. "
                f"Solução: O código tentou usar ISO-8859-1 mas ainda falhou."
            )
        except requests.RequestException as e:
            error_msg = str(e)
            # Verifica se o erro contém informação sobre encoding
            if 'codec' in error_msg.lower() or 'decode' in error_msg.lower():
                raise ReceitaClientError(
                    f"Erro de encoding durante requisição GET para {url}. "
                    f"Motivo: {error_msg}. "
                    f"O servidor está retornando dados em encoding diferente de UTF-8."
                )
            raise ReceitaClientError(
                f"Erro de rede ao acessar {url}. "
                f"Motivo: {error_msg}"
            )
        except Exception as e:
            error_type = type(e).__name__
            error_msg = str(e)
            
            # Verifica se é erro relacionado a encoding
            if 'codec' in error_msg.lower() or 'decode' in error_msg.lower() or 'encoding' in error_msg.lower():
                raise ReceitaClientError(
                    f"Erro de encoding ao acessar {url}. "
                    f"Tipo: {error_type}. "
                    f"Motivo: {error_msg}. "
                    f"O servidor está retornando dados em encoding diferente de UTF-8."
                )
            
            raise ReceitaClientError(
                f"Erro inesperado ao acessar {url}. "
                f"Tipo: {error_type}. "
                f"Motivo: {error_msg}"
            )
    
    def _post_form(self, path: str, data: Dict[str, str]) -> str:
        """
        Faz uma requisição POST com dados de formulário.
        
        Args:
            path: Caminho da URL
            data: Dados do formulário
            
        Returns:
            HTML da resposta
            
        Raises:
            ReceitaClientError: Se houver erro na requisição
        """
        url = f"{self.BASE_URL}{path}"
        max_redirects = 10
        current_url = url
        response = None
        
        # Headers para requisição POST
        headers = {
            'Content-Type': 'application/x-www-form-urlencoded',
            'Origin': self.BASE_URL,
            'Referer': f"{self.BASE_URL}/servicos/cnpjreva/cnpjreva_solicitacao.asp"
        }
        
        try:
            # ========================================================================
            # PROCESSAMENTO MANUAL DE REDIRECTS (POST)
            # ========================================================================
            # Mesma lógica do _get_page: processa redirects manualmente para evitar
            # erros de encoding. O servidor pode redirecionar após o POST, e precisamos
            # decodificar o header Location corretamente.
            # ========================================================================
            for redirect_count in range(max_redirects):
                try:
                    # Faz requisição POST
                    # IMPORTANTE: data é enviado apenas na primeira requisição
                    # Em redirects subsequentes, data=None (não reenvia dados do formulário)
                    response = self.session.post(
                        current_url, 
                        data=data if redirect_count == 0 else None,  # Data apenas na primeira requisição
                        headers=headers, 
                        timeout=30,
                        allow_redirects=False  # CRÍTICO: Desabilita redirects automáticos
                    )
                except (UnicodeDecodeError, UnicodeError) as e:
                    raise ReceitaClientError(
                        f"Erro de encoding durante requisição POST para {current_url}. "
                        f"Motivo: O servidor retornou headers ou dados em encoding diferente de UTF-8. "
                        f"Detalhes técnicos: {type(e).__name__} - {str(e)}. "
                        f"Tentando usar encoding ISO-8859-1..."
                    )
                
                # Lê o conteúdo bruto antes de processar headers
                # Não tenta fazer seek pois pode falhar com conteúdo comprimido
                try:
                    content = response.content  # Usa .content que já descomprime automaticamente
                except Exception as e:
                    raise ReceitaClientError(
                        f"Erro ao ler conteúdo da resposta POST de {current_url}. "
                        f"Motivo: {str(e)}"
                    )
                
                # Processa headers manualmente com encoding correto
                if response.status_code in (301, 302, 303, 307, 308):
                    location = None
                    try:
                        # Tenta obter Location header de forma segura
                        location_raw = response.headers.get('Location')
                        if location_raw:
                            if isinstance(location_raw, bytes):
                                try:
                                    location = location_raw.decode('iso-8859-1')
                                except:
                                    location = location_raw.decode('utf-8', errors='replace')
                            else:
                                location = location_raw
                    except Exception as e:
                        raise ReceitaClientError(
                            f"Erro ao processar header Location do redirect após POST. "
                            f"URL: {current_url}, Status: {response.status_code}. "
                            f"Motivo: {str(e)}"
                        )
                    
                    if not location:
                        response.raise_for_status()
                        break
                    
                    # Constrói URL do redirect
                    if location.startswith('/'):
                        current_url = f"{self.BASE_URL}{location}"
                    elif location.startswith('http'):
                        current_url = location
                    else:
                        current_url = urljoin(current_url, location)
                    
                    data = None  # Limpa data após primeiro redirect
                    continue
                
                # Se não for redirect, processa a resposta
                response.raise_for_status()
                
                # Decodifica o conteúdo manualmente
                try:
                    # Tenta detectar encoding do conteúdo
                    encoding = 'iso-8859-1'  # Padrão para sites brasileiros
                    
                    # Tenta detectar encoding do header Content-Type
                    content_type = response.headers.get('Content-Type', '')
                    if 'charset=' in content_type:
                        try:
                            charset = content_type.split('charset=')[1].split(';')[0].strip().lower()
                            if 'iso' in charset or 'latin' in charset or 'windows' in charset:
                                encoding = charset
                        except:
                            pass
                    
                    # Decodifica o conteúdo
                    try:
                        html = content.decode(encoding)
                    except (UnicodeDecodeError, LookupError):
                        # Tenta outros encodings comuns
                        for enc in ['iso-8859-1', 'latin-1', 'windows-1252', 'cp1252']:
                            try:
                                html = content.decode(enc)
                                break
                            except:
                                continue
                        else:
                            # Última tentativa com errors='replace'
                            html = content.decode('iso-8859-1', errors='replace')
                    
                    return html
                    
                except Exception as e:
                    raise ReceitaClientError(
                        f"Erro ao decodificar conteúdo da resposta POST de {current_url}. "
                        f"Tamanho do conteúdo: {len(content)} bytes. "
                        f"Motivo: {str(e)}"
                    )
            
            # Se chegou aqui após muitos redirects, retorna a última resposta
            if response:
                response.raise_for_status()
                content = response.content  # Usa .content ao invés de .raw.read()
                return content.decode('iso-8859-1', errors='replace')
            else:
                raise ReceitaClientError(f"Nenhuma resposta recebida de {url}")
                
        except ReceitaClientError:
            raise
        except (UnicodeDecodeError, UnicodeError) as e:
            # Erro de encoding capturado - tenta recuperar usando ISO-8859-1
            error_details = f"Tipo: {type(e).__name__}, Mensagem: {str(e)}"
            if hasattr(e, 'start'):
                error_details += f", Posição: byte {e.start}"
            if hasattr(e, 'end'):
                error_details += f"-{e.end}"
            
            # Tenta recuperar o conteúdo se possível
            if response and hasattr(response, 'content'):
                try:
                    content = response.content
                    html = content.decode('iso-8859-1', errors='replace')
                    print(f"  ⚠ Erro de encoding recuperado usando ISO-8859-1")
                    return html
                except:
                    pass
            
            dados_str = f"origem={data.get('origem', 'N/A')}, cnpj={data.get('cnpj', 'N/A')}, search_type={data.get('search_type', 'N/A')}"
            
            raise ReceitaClientError(
                f"Erro de encoding ao enviar formulário POST para {url}. "
                f"Motivo: O servidor retornou dados em encoding diferente de UTF-8. "
                f"Detalhes: {error_details}. "
                f"Dados enviados: {dados_str}. "
                f"Solução: O código tentou usar ISO-8859-1 mas ainda falhou."
            )
        except requests.RequestException as e:
            error_msg = str(e)
            dados_str = f"origem={data.get('origem', 'N/A')}, cnpj={data.get('cnpj', 'N/A')}, search_type={data.get('search_type', 'N/A')}"
            
            # Verifica se o erro contém informação sobre encoding
            if 'codec' in error_msg.lower() or 'decode' in error_msg.lower():
                raise ReceitaClientError(
                    f"Erro de encoding durante requisição POST para {url}. "
                    f"Motivo: {error_msg}. "
                    f"O servidor está retornando dados em encoding diferente de UTF-8. "
                    f"Dados enviados: {dados_str}"
                )
            raise ReceitaClientError(
                f"Erro de rede ao enviar formulário POST para {url}. "
                f"Motivo: {error_msg}. "
                f"Dados enviados: {dados_str}"
            )
        except Exception as e:
            error_type = type(e).__name__
            error_msg = str(e)
            dados_str = f"origem={data.get('origem', 'N/A')}, cnpj={data.get('cnpj', 'N/A')}, search_type={data.get('search_type', 'N/A')}"
            
            # Verifica se é erro relacionado a encoding
            if 'codec' in error_msg.lower() or 'decode' in error_msg.lower() or 'encoding' in error_msg.lower():
                raise ReceitaClientError(
                    f"Erro de encoding ao enviar formulário POST para {url}. "
                    f"Tipo: {error_type}. "
                    f"Motivo: {error_msg}. "
                    f"O servidor está retornando dados em encoding diferente de UTF-8. "
                    f"Dados enviados: {dados_str}"
                )
            
            raise ReceitaClientError(
                f"Erro inesperado ao enviar formulário POST para {url}. "
                f"Tipo: {error_type}. "
                f"Motivo: {error_msg}. "
                f"Dados enviados: {dados_str}"
            )
    
    def validar_captcha(self, cnpj: str, captcha_token: str, campos_ocultos: Optional[Dict[str, str]] = None) -> bool:
        """
        Valida o captcha e inicia a consulta do CNPJ.
        
        Args:
            cnpj: CNPJ formatado (XX.XXX.XXX/XXXX-XX)
            captcha_token: Token do captcha resolvido
            campos_ocultos: Campos ocultos extraídos do formulário (opcional)
            
        Returns:
            True se validação foi bem-sucedida
            
        Raises:
            ReceitaClientError: Se houver erro na validação
        """
        print(f"  → Validando captcha para CNPJ: {cnpj}...")
        
        try:
            # Dados do formulário para validação do captcha
            data = {
                'origem': 'comprovante',
                'cnpj': cnpj,  # CNPJ formatado: XX.XXX.XXX/XXXX-XX
                'h-captcha-response': captcha_token,
                'search_type': 'cnpj'
            }
            
            # ========================================================================
            # ADIÇÃO DE CAMPOS OCULTOS
            # ========================================================================
            # Os campos ocultos (ViewState, EventValidation, etc.) são necessários
            # para validação do formulário ASP.NET. Eles devem ser enviados junto
            # com os dados do formulário.
            # 
            # IMPORTANTE: Alguns campos podem ter nomes específicos que precisam
            # ser preservados exatamente como foram extraídos.
            # ========================================================================
            if campos_ocultos:
                # Adiciona campos ocultos ao POST
                # IMPORTANTE: Não sobrescreve campos já existentes (origem, cnpj, etc.)
                for campo, valor in campos_ocultos.items():
                    if campo and valor and campo not in data:
                        data[campo] = valor
                
                print(f"  → Adicionando {len(campos_ocultos)} campo(s) oculto(s) ao POST")
                # Log dos nomes dos campos (sem valores por segurança)
                campos_nomes = list(campos_ocultos.keys())
                print(f"  → Campos ocultos: {', '.join(campos_nomes)}")
            
            # Log dos dados sendo enviados (sem o token completo por segurança)
            print(f"  → Enviando POST com dados:")
            print(f"     - origem: {data['origem']}")
            print(f"     - cnpj: {data['cnpj']}")
            print(f"     - h-captcha-response: {captcha_token[:50]}... (token truncado)")
            print(f"     - search_type: {data['search_type']}")
            
            html = self._post_form('/servicos/cnpjreva/valida_recaptcha.asp', data)
            
            # ========================================================================
            # DETECÇÃO E EXTRAÇÃO DE ERROS
            # ========================================================================
            # Após enviar o POST com o token do captcha, o servidor pode retornar
            # uma página de erro. Precisamos detectar e extrair a mensagem de erro
            # para informar ao usuário o motivo da falha.
            #
            # Estratégia:
            # 1. Verifica se há palavras-chave de erro no HTML (case-insensitive)
            # 2. Extrai mensagens de erro de diferentes tags HTML
            # 3. Remove duplicatas e retorna a mensagem mais relevante
            # ========================================================================
            html_lower = html.lower()
            if 'erro' in html_lower or 'inválido' in html_lower or 'error' in html_lower or 'campos não preenchidos' in html_lower:
                # Parse do HTML para extrair mensagens de erro estruturadas
                soup = BeautifulSoup(html, 'lxml')
                
                erro_textos = []
                
                # Estratégia 1: Procura em tags HTML comuns que contêm mensagens de erro
                # (div, span, p, td, th, label, strong, b)
                for tag in soup.find_all(['div', 'span', 'p', 'td', 'th', 'label', 'strong', 'b']):
                    texto = tag.get_text(strip=True)
                    if texto and ('erro' in texto.lower() or 'inválido' in texto.lower() or 'error' in texto.lower() or 'campos não preenchidos' in texto.lower()):
                        if len(texto) < 300:  # Limita tamanho para evitar textos muito longos
                            erro_textos.append(texto)
                
                # Estratégia 2: Procura em strings diretas do HTML (não dentro de tags)
                for string in soup.stripped_strings:
                    if 'erro' in string.lower() or 'inválido' in string.lower() or 'campos não preenchidos' in string.lower():
                        if len(string) < 300:
                            erro_textos.append(string)
                
                # Remove duplicatas mantendo a ordem original (primeira ocorrência)
                erro_textos = list(dict.fromkeys(erro_textos))
                
                if erro_textos:
                    mensagem_erro = erro_textos[0]
                    # Tenta encontrar mais contexto
                    if len(erro_textos) > 1:
                        mensagem_erro = f"{mensagem_erro} ({erro_textos[1]})"
                    
                    # Log adicional para debug
                    print(f"  ✗ HTML da resposta contém erro. Primeiros 500 caracteres:")
                    print(f"     {html[:500]}")
                    
                    raise ReceitaClientError(f"Erro na validação do captcha: {mensagem_erro.strip()}")
                
                # Se não encontrou mensagem específica, tenta extrair título ou heading
                title = soup.find('title')
                if title:
                    title_text = title.get_text(strip=True)
                    if 'erro' in title_text.lower():
                        raise ReceitaClientError(f"Erro na validação: {title_text}")
                
                # Última tentativa: mostra parte do HTML para debug
                print(f"  ✗ HTML da resposta (primeiros 1000 caracteres):")
                print(f"     {html[:1000]}")
                
                raise ReceitaClientError("Erro na validação do captcha - resposta do servidor indica erro")
            
            print("  ✓ Captcha validado com sucesso")
            return True
            
        except ReceitaClientError:
            raise
        except Exception as e:
            raise ReceitaClientError(f"Erro ao validar captcha: {str(e)}")
    
    def obter_status(self, cnpj: str) -> str:
        """
        Obtém o status da consulta.
        
        Args:
            cnpj: CNPJ sem formatação (14 dígitos)
            
        Returns:
            HTML da página de status
        """
        print("  → Obtendo status da consulta...")
        try:
            params = {
                'origem': 'comprovante',
                'cnpj': cnpj
            }
            html = self._get_page('/servicos/cnpjreva/Cnpjreva_Vstatus.asp', params)
            print("  ✓ Status obtido com sucesso")
            return html
        except Exception as e:
            print(f"  ✗ Erro ao obter status: {str(e)}")
            raise ReceitaClientError(f"Erro ao obter status da consulta: {str(e)}")
    
    def obter_campos(self) -> str:
        """
        Obtém os campos do formulário.
        
        Returns:
            HTML da página de campos
        """
        print("  → Obtendo campos do formulário...")
        try:
            html = self._get_page('/servicos/cnpjreva/Cnpjreva_Campos.asp')
            print("  ✓ Campos obtidos com sucesso")
            return html
        except Exception as e:
            print(f"  ✗ Erro ao obter campos: {str(e)}")
            raise ReceitaClientError(f"Erro ao obter campos: {str(e)}")
    
    def obter_comprovante(self) -> str:
        """
        Obtém o comprovante com os dados do CNPJ.
        
        Returns:
            HTML do comprovante
        """
        print("  → Obtendo comprovante...")
        try:
            html = self._get_page('/servicos/cnpjreva/Cnpjreva_Comprovante.asp')
            print("  ✓ Comprovante obtido com sucesso")
            return html
        except Exception as e:
            print(f"  ✗ Erro ao obter comprovante: {str(e)}")
            raise ReceitaClientError(f"Erro ao obter comprovante: {str(e)}")
    
    def inicializar_sessao(self):
        """
        Inicializa a sessão fazendo uma requisição inicial à página de solicitação
        para obter cookies de sessão e extrair campos ocultos do formulário.
        
        Returns:
            Dict com campos ocultos extraídos do formulário (se houver)
        """
        print("  → Inicializando sessão...")
        try:
            html = self._get_page('/servicos/cnpjreva/cnpjreva_solicitacao.asp')
            
            # Extrai campos ocultos do formulário
            campos_ocultos = {}
            try:
                soup = BeautifulSoup(html, 'lxml')
                # Procura por inputs hidden
                for input_tag in soup.find_all('input', type='hidden'):
                    name = input_tag.get('name', '')
                    value = input_tag.get('value', '')
                    if name and value:
                        campos_ocultos[name] = value
                
                # Procura por ViewState (comum em ASP.NET)
                viewstate = soup.find('input', {'name': re.compile(r'__VIEWSTATE', re.I)})
                if viewstate:
                    campos_ocultos['__VIEWSTATE'] = viewstate.get('value', '')
                
                # Procura por EventValidation
                event_validation = soup.find('input', {'name': re.compile(r'__EVENTVALIDATION', re.I)})
                if event_validation:
                    campos_ocultos['__EVENTVALIDATION'] = event_validation.get('value', '')
                
                if campos_ocultos:
                    print(f"  → {len(campos_ocultos)} campo(s) oculto(s) encontrado(s) no formulário")
            except Exception as e:
                # Se falhar ao extrair campos, continua mesmo assim
                print(f"  ⚠ Aviso: Não foi possível extrair campos ocultos: {str(e)}")
            
            print("  ✓ Sessão inicializada")
            return campos_ocultos
        except ReceitaClientError:
            # Se falhar, continua mesmo assim - os cookies podem ser obtidos depois
            print("  ⚠ Aviso: Falha ao inicializar sessão (continuando mesmo assim)")
            return {}
    
    def consultar_cnpj(self, cnpj: str, captcha_token: str) -> Dict[str, Any]:
        """
        Realiza a consulta completa do CNPJ na Receita Federal.
        
        Esta função orquestra todo o fluxo de consulta:
        1. Inicializa sessão e extrai campos ocultos
        2. Valida o captcha com o token fornecido
        3. Obtém status da consulta
        4. Obtém campos do formulário
        5. Obtém o comprovante final com os dados do CNPJ
        6. Extrai e estrutura os dados do HTML
        
        IMPORTANTE: A ordem das requisições é crítica. O servidor mantém estado
        na sessão, então cada passo depende do anterior.
        
        Args:
            cnpj: CNPJ (com ou sem formatação, será normalizado internamente)
            captcha_token: Token do captcha resolvido pelo Anti-Captcha
            
        Returns:
            Dicionário com os dados extraídos contendo:
            - cnpj: CNPJ formatado
            - cnpj_limpo: CNPJ sem formatação
            - html_comprovante: HTML completo do comprovante
            - texto_formatado: Texto legível extraído do HTML
            - Outros campos extraídos do HTML (razão social, endereço, etc.)
            
        Raises:
            ReceitaClientError: Se houver erro em qualquer etapa da consulta
        """
        # ========================================================================
        # ETAPA 1: Inicialização da Sessão
        # ========================================================================
        # Faz uma requisição inicial para obter cookies de sessão e extrair
        # campos ocultos do formulário (ViewState, EventValidation, etc.)
        # Esses campos podem ser necessários para o POST de validação do captcha.
        # ========================================================================
        campos_ocultos = self.inicializar_sessao()
        
        # Pequeno delay para garantir que os cookies estejam estabelecidos
        # antes de fazer requisições subsequentes
        time.sleep(0.5)
        
        # ========================================================================
        # ETAPA 2: Preparação do CNPJ
        # ========================================================================
        # O servidor espera CNPJ formatado (XX.XXX.XXX/XXXX-XX) para validação
        # do captcha, mas CNPJ sem formatação (14 dígitos) para outras requisições.
        # ========================================================================
        cnpj_formatado = formatar_cnpj(cnpj)  # Para validação do captcha
        cnpj_limpo = limpar_cnpj(cnpj)         # Para requisições de status/campos
        
        # ========================================================================
        # ETAPA 3: Validação do Captcha
        # ========================================================================
        # Envia o token do captcha resolvido junto com o CNPJ formatado.
        # Se houver campos ocultos, eles são incluídos no POST.
        # Esta etapa inicia o processo de consulta no servidor.
        # ========================================================================
        self.validar_captcha(cnpj_formatado, captcha_token, campos_ocultos if campos_ocultos else None)
        
        # ========================================================================
        # ETAPA 4: Obtenção do Status
        # ========================================================================
        # Verifica o status da consulta. O servidor processa a consulta de forma
        # assíncrona, então esta etapa pode ser necessária para garantir que
        # a consulta foi iniciada corretamente.
        # ========================================================================
        self.obter_status(cnpj_limpo)
        
        # ========================================================================
        # ETAPA 5: Obtenção dos Campos
        # ========================================================================
        # Obtém os campos do formulário. Esta etapa pode ser necessária para
        # preparar a sessão antes de obter o comprovante final.
        # ========================================================================
        self.obter_campos()
        
        # ========================================================================
        # ETAPA 6: Obtenção do Comprovante
        # ========================================================================
        # Obtém o comprovante final com os dados do CNPJ. Esta é a etapa mais
        # importante, pois contém todas as informações que queremos extrair.
        # ========================================================================
        html_comprovante = self.obter_comprovante()
        
        # ========================================================================
        # VALIDAÇÃO DO HTML DO COMPROVANTE
        # ========================================================================
        # Verifica se o HTML retornado é válido e não contém mensagens de erro.
        # Se o HTML estiver vazio ou muito curto, provavelmente houve um erro.
        # ========================================================================
        if not html_comprovante or len(html_comprovante.strip()) < 100:
            raise ReceitaClientError("HTML do comprovante está vazio ou muito curto")
        
        # Verifica se há mensagens de erro no HTML (case-insensitive)
        html_lower = html_comprovante.lower()
        if 'erro' in html_lower or 'não encontrado' in html_lower or 'inválido' in html_lower:
            # Tenta extrair a mensagem de erro específica do HTML
            soup = BeautifulSoup(html_comprovante, 'lxml')
            erro_msg = soup.find(string=re.compile(r'erro|não encontrado|inválido', re.I))
            if erro_msg:
                raise ReceitaClientError(f"Erro no comprovante: {erro_msg.strip()}")
            raise ReceitaClientError("Erro ao obter comprovante - verifique se o CNPJ está correto")
        
        # ========================================================================
        # ETAPA 7: Extração de Dados do HTML
        # ========================================================================
        # Extrai dados estruturados do HTML usando múltiplas estratégias:
        # - Tabelas HTML (padrão mais comum)
        # - Campos hidden
        # - Divs/Spans com classes específicas
        # ========================================================================
        dados = parse_comprovante_html(html_comprovante)
        
        # Se não conseguiu extrair dados suficientes, pelo menos retorna o texto formatado
        if not dados or len(dados) < 3:
            print("AVISO: Poucos dados extraídos do HTML. Tentando métodos alternativos...")
            dados = {}
        
        # ========================================================================
        # ETAPA 8: Adição de Metadados
        # ========================================================================
        # Adiciona informações adicionais ao resultado:
        # - CNPJ formatado e limpo
        # - HTML completo (para debug ou processamento posterior)
        # - Texto formatado (versão legível do HTML)
        # ========================================================================
        dados['cnpj'] = cnpj_formatado
        dados['cnpj_limpo'] = cnpj_limpo
        dados['html_comprovante'] = html_comprovante
        dados['texto_formatado'] = extrair_texto_formatado(html_comprovante)
        
        # Log de sucesso: conta quantos campos foram extraídos (excluindo metadados)
        campos_count = len([k for k in dados.keys() if k not in ['cnpj', 'cnpj_limpo', 'html_comprovante', 'texto_formatado']])
        print(f"  ✓ {campos_count} campos extraídos do HTML")
        
        return dados
