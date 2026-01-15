"""
Cliente para interagir com a API do Anti-Captcha.
"""

import time
import requests
from typing import Optional, Dict, Any


class AntiCaptchaError(Exception):
    """Exceção personalizada para erros do Anti-Captcha."""
    pass


class AntiCaptchaClient:
    """
    Cliente para resolver captchas usando o serviço Anti-Captcha.
    """
    
    API_BASE_URL = "https://api.anti-captcha.com"
    
    def __init__(self, api_key: str, proxy_config: Optional[Dict[str, str]] = None):
        """
        Inicializa o cliente Anti-Captcha.
        
        Args:
            api_key: Chave da API do Anti-Captcha
            proxy_config: Configuração do proxy (opcional). Deve conter:
                - proxyType: "http", "https", "socks4" ou "socks5"
                - proxyAddress: Endereço do proxy
                - proxyPort: Porta do proxy
                - proxyLogin: Usuário do proxy (opcional)
                - proxyPassword: Senha do proxy (opcional)
        """
        self.api_key = api_key
        self.proxy_config = proxy_config
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        })
    
    def create_task(self, website_url: str, website_key: str) -> int:
        """
        Cria uma tarefa para resolver um hCaptcha.
        
        Args:
            website_url: URL do site que contém o captcha
            website_key: Site key do hCaptcha
            
        Returns:
            ID da tarefa criada
            
        Raises:
            AntiCaptchaError: Se houver erro na criação da tarefa
        """
        url = f"{self.API_BASE_URL}/createTask"
        
        # ========================================================================
        # SELEÇÃO DO TIPO DE TAREFA
        # ========================================================================
        # O Anti-Captcha oferece dois tipos de tarefa para hCaptcha:
        # 1. HCaptchaTask: Usa proxy (melhor taxa de sucesso, recomendado)
        # 2. HCaptchaTaskProxyless: Sem proxy (pode ter limitações)
        #
        # Escolhemos baseado na presença de proxy_config:
        # - Com proxy -> HCaptchaTask (mais confiável)
        # - Sem proxy -> HCaptchaTaskProxyless (fallback)
        # ========================================================================
        if self.proxy_config:
            # Modo com proxy: melhor taxa de sucesso
            task = {
                "type": "HCaptchaTask",
                "websiteURL": website_url,
                "websiteKey": website_key,
                "proxyType": self.proxy_config.get("proxyType", "http"),  # http, https, socks4, socks5
                "proxyAddress": self.proxy_config["proxyAddress"],
                "proxyPort": int(self.proxy_config["proxyPort"])
            }
            
            # Adiciona autenticação do proxy se fornecida (opcional)
            if "proxyLogin" in self.proxy_config:
                task["proxyLogin"] = self.proxy_config["proxyLogin"]
            if "proxyPassword" in self.proxy_config:
                task["proxyPassword"] = self.proxy_config["proxyPassword"]
        else:
            # Modo sem proxy: fallback quando proxy não está disponível
            task = {
                "type": "HCaptchaTaskProxyless",
                "websiteURL": website_url,
                "websiteKey": website_key
            }
        
        payload = {
            "clientKey": self.api_key,
            "task": task
        }
        
        try:
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            if data.get("errorId") != 0:
                error_code = data.get("errorCode")
                error_description = data.get("errorDescription", "Erro desconhecido")
                raise AntiCaptchaError(f"Erro {error_code}: {error_description}")
            
            task_id = data.get("taskId")
            if not task_id:
                raise AntiCaptchaError("Resposta da API não contém taskId")
            
            return task_id
            
        except requests.RequestException as e:
            raise AntiCaptchaError(f"Erro na requisição: {str(e)}")
    
    def get_task_result(self, task_id: int) -> Optional[Dict[str, Any]]:
        """
        Obtém o resultado de uma tarefa.
        
        Args:
            task_id: ID da tarefa
            
        Returns:
            Dicionário com o resultado ou None se ainda estiver processando
            
        Raises:
            AntiCaptchaError: Se houver erro ao obter o resultado
        """
        url = f"{self.API_BASE_URL}/getTaskResult"
        
        payload = {
            "clientKey": self.api_key,
            "taskId": task_id
        }
        
        try:
            response = self.session.post(url, json=payload, timeout=30)
            response.raise_for_status()
            data = response.json()
            
            if data.get("errorId") != 0:
                error_code = data.get("errorCode")
                error_description = data.get("errorDescription", "Erro desconhecido")
                raise AntiCaptchaError(f"Erro {error_code}: {error_description}")
            
            status = data.get("status")
            
            if status == "processing":
                return None
            
            if status == "ready":
                # ========================================================================
                # EXTRAÇÃO DO TOKEN DO CAPTCHA
                # ========================================================================
                # IMPORTANTE: O Anti-Captcha retorna o token do hCaptcha no campo
                # "gRecaptchaResponse" (mesmo nome usado para reCAPTCHA, mas funciona).
                # 
                # Estratégia de extração:
                # 1. Tenta gRecaptchaResponse (campo padrão)
                # 2. Fallback para "token" ou "hCaptchaResponse" (caso mude no futuro)
                # ========================================================================
                solution = data.get("solution", {})
                
                # Campo padrão: gRecaptchaResponse (funciona para hCaptcha também)
                token = solution.get("gRecaptchaResponse")
                
                # Fallback: tenta outros possíveis campos (caso a API mude)
                if not token:
                    token = solution.get("token") or solution.get("hCaptchaResponse")
                
                if not token:
                    raise AntiCaptchaError("Token do captcha não encontrado na resposta")
                return {
                    "token": token,
                    "status": "ready"
                }
            
            raise AntiCaptchaError(f"Status desconhecido: {status}")
            
        except requests.RequestException as e:
            raise AntiCaptchaError(f"Erro na requisição: {str(e)}")
    
    def wait_for_result(self, task_id: int, max_wait: int = 120, check_interval: int = 3) -> str:
        """
        Aguarda o resultado de uma tarefa até que esteja pronta.
        
        Esta função implementa polling: verifica periodicamente se a tarefa
        foi resolvida. O Anti-Captcha processa a tarefa de forma assíncrona,
        então precisamos aguardar até que o status seja "ready".
        
        Args:
            task_id: ID da tarefa criada
            max_wait: Tempo máximo de espera em segundos (padrão: 120 = 2 minutos)
            check_interval: Intervalo entre verificações em segundos (padrão: 3)
            
        Returns:
            Token do captcha resolvido
            
        Raises:
            AntiCaptchaError: Se houver erro ou timeout após max_wait segundos
        """
        start_time = time.time()
        
        # Loop de polling: verifica periodicamente até que a tarefa esteja pronta
        while time.time() - start_time < max_wait:
            result = self.get_task_result(task_id)
            
            # Se a tarefa estiver pronta, retorna o token
            if result and result.get("status") == "ready":
                return result["token"]
            
            # Aguarda antes de verificar novamente (evita sobrecarga na API)
            time.sleep(check_interval)
        
        # Se chegou aqui, excedeu o tempo máximo de espera
        raise AntiCaptchaError(f"Timeout aguardando resultado da tarefa {task_id}")
    
    def solve_hcaptcha(self, website_url: str, website_key: str) -> str:
        """
        Resolve um hCaptcha de forma síncrona.
        
        Args:
            website_url: URL do site que contém o captcha
            website_key: Site key do hCaptcha
            
        Returns:
            Token do captcha resolvido
            
        Raises:
            AntiCaptchaError: Se houver erro ao resolver o captcha
        """
        print("Criando tarefa no Anti-Captcha...")
        task_id = self.create_task(website_url, website_key)
        print(f"Tarefa criada: {task_id}")
        print("Aguardando resolução do captcha...")
        
        token = self.wait_for_result(task_id)
        print("Captcha resolvido com sucesso!")
        
        return token
