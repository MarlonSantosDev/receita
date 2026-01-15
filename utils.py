"""
Funções auxiliares para formatação, validação e parsing.
"""

import re
from typing import Optional


def limpar_cnpj(cnpj: str) -> str:
    """
    Remove formatação do CNPJ, deixando apenas números.
    
    Args:
        cnpj: CNPJ com ou sem formatação
        
    Returns:
        CNPJ apenas com números
    """
    return re.sub(r'[^\d]', '', cnpj)


def formatar_cnpj(cnpj: str) -> str:
    """
    Formata CNPJ no padrão XX.XXX.XXX/XXXX-XX.
    
    Args:
        cnpj: CNPJ sem formatação (14 dígitos)
        
    Returns:
        CNPJ formatado
    """
    cnpj_limpo = limpar_cnpj(cnpj)
    if len(cnpj_limpo) != 14:
        raise ValueError(f"CNPJ deve ter 14 dígitos, recebido: {len(cnpj_limpo)}")
    
    return f"{cnpj_limpo[:2]}.{cnpj_limpo[2:5]}.{cnpj_limpo[5:8]}/{cnpj_limpo[8:12]}-{cnpj_limpo[12:14]}"


def validar_cnpj(cnpj: str) -> bool:
    """
    Valida formato e dígitos verificadores do CNPJ.
    
    Args:
        cnpj: CNPJ a ser validado
        
    Returns:
        True se válido, False caso contrário
    """
    cnpj_limpo = limpar_cnpj(cnpj)
    
    # Verifica se tem 14 dígitos
    if len(cnpj_limpo) != 14:
        return False
    
    # Verifica se todos os dígitos são iguais (CNPJ inválido)
    if len(set(cnpj_limpo)) == 1:
        return False
    
    # ========================================================================
    # VALIDAÇÃO DOS DÍGITOS VERIFICADORES
    # ========================================================================
    # O CNPJ tem 2 dígitos verificadores (posições 12 e 13) calculados usando
    # um algoritmo específico com uma sequência de multiplicadores.
    # 
    # Algoritmo:
    # 1. Multiplica cada dígito pela sequência [6,5,4,3,2,9,8,7,6,5,4,3,2]
    # 2. Soma todos os resultados
    # 3. Calcula resto da divisão por 11
    # 4. Se resto < 2, dígito = 0; senão, dígito = 11 - resto
    # ========================================================================
    def calcular_digito(posicao: int) -> int:
        """
        Calcula o dígito verificador do CNPJ.
        
        Args:
            posicao: 12 para primeiro dígito, 13 para segundo
        
        Returns:
            Dígito verificador calculado (0-9)
        """
        # Sequência de multiplicadores para validação de CNPJ
        # Usa os 12 primeiros dígitos para calcular o 13º, e os 13 primeiros para o 14º
        sequencia = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        
        # Multiplica cada dígito pela sequência e soma
        soma = sum(int(cnpj_limpo[i]) * sequencia[i] for i in range(posicao))
        
        # Calcula resto da divisão por 11
        resto = soma % 11
        
        # Se resto < 2, dígito = 0; senão, dígito = 11 - resto
        return 0 if resto < 2 else 11 - resto
    
    # Valida primeiro dígito verificador (posição 12)
    digito1 = calcular_digito(12)
    if digito1 != int(cnpj_limpo[12]):
        return False
    
    # Valida segundo dígito verificador (posição 13)
    digito2 = calcular_digito(13)
    if digito2 != int(cnpj_limpo[13]):
        return False
    
    return True


def parse_comprovante_html(html: str) -> dict:
    """
    Extrai dados do comprovante CNPJ do HTML retornado pela Receita Federal.
    
    Esta função usa múltiplas estratégias para extrair dados, pois a estrutura
    HTML pode variar. Tenta encontrar dados em:
    1. Campos hidden (inputs type="hidden") - PRIORIDADE: mais confiável
    2. Tabelas HTML (padrão mais comum)
    3. Divs/Spans com classes específicas (padrão ASP.NET)
    4. Extração por padrões de texto (fallback)
    
    Args:
        html: HTML da página do comprovante
        
    Returns:
        Dicionário com os dados extraídos (chave: valor)
    """
    from bs4 import BeautifulSoup
    
    soup = BeautifulSoup(html, 'lxml')
    dados = {}
    
    # ========================================================================
    # ESTRATÉGIA 1: Campos Hidden (Inputs Type="hidden") - PRIORIDADE
    # ========================================================================
    # A Receita Federal geralmente armazena os dados principais em campos hidden.
    # Estes são mais confiáveis que a extração de tabelas, pois não dependem
    # da estrutura visual do HTML.
    # ========================================================================
    inputs = soup.find_all('input', type='hidden')
    for input_tag in inputs:
        name = input_tag.get('name', '')
        value = input_tag.get('value', '')
        if name and value:
            # Normaliza o nome do campo (remove espaços extras)
            name_limpo = name.strip()
            dados[name_limpo] = value.strip()
    
    # ========================================================================
    # ESTRATÉGIA 2: Extração de Tabelas HTML
    # ========================================================================
    # A Receita Federal também retorna dados em tabelas HTML onde:
    # - Primeira coluna (td/th) = Nome do campo (ex: "Razão Social")
    # - Segunda coluna (td/th) = Valor do campo (ex: "EMPRESA LTDA")
    # 
    # IMPORTANTE: Algumas linhas podem ter mais de 2 células, então precisamos
    # ser mais cuidadosos na extração para evitar concatenar valores incorretamente.
    # ========================================================================
    tabelas = soup.find_all('table')
    
    for tabela in tabelas:
        linhas = tabela.find_all('tr')
        for linha in linhas:
            celulas = linha.find_all(['td', 'th'])
            
            # Processa apenas linhas com exatamente 2 células (chave: valor)
            if len(celulas) == 2:
                chave = celulas[0].get_text(strip=True)
                valor = celulas[1].get_text(strip=True)
                
                # Valida que a chave parece ser um nome de campo (não muito longa)
                # e que o valor não está vazio
                if chave and valor and len(chave) < 100:
                    # Normaliza a chave removendo dois pontos e espaços extras no final
                    # Exemplo: "Razão Social:" -> "Razão Social"
                    chave_limpa = re.sub(r'[:\.\s]+$', '', chave).strip()
                    
                    # Validações adicionais para evitar chaves inválidas
                    chaves_invalidas = [
                        'DE INSCRIÇÃO', '/DISTRITO', 'E DE SITUAÇÃO CADASTRAL',
                        'que consta neste comprovante', 'data e hora de Brasília',
                        'Emitido no dia', 'Página:'
                    ]
                    
                    # Verifica se a chave não contém partes inválidas
                    chave_valida = True
                    for chave_invalida in chaves_invalidas:
                        if chave_invalida.upper() in chave_limpa.upper():
                            chave_valida = False
                            break
                    
                    # Validações do valor
                    valores_invalidos = ['*****', '(NOME DE FANTASIA)', 'NÃO INFORMADA', 'NÃO INFORMADO']
                    # NOTA: '********' é válido para Nome Fantasia, mas será tratado na estratégia 3
                    # Aqui rejeitamos para evitar adicionar em outras chaves
                    
                    # Só adiciona se a chave for válida e não estiver vazia
                    if (chave_valida and chave_limpa and 
                        chave_limpa not in ['', ' ', '\n', '\t'] and
                        valor not in valores_invalidos and
                        valor != '********' and  # Rejeita "********" aqui (será tratado na estratégia 3)
                        not chave_limpa.startswith('Emitido') and  # Evita chaves de data/hora
                        not chave_limpa.startswith('Página') and
                        'Emitido' not in chave_limpa and  # Evita chaves que contêm "Emitido"
                        'Página' not in chave_limpa):  # Evita chaves que contêm "Página"
                        # Evita sobrescrever dados de campos hidden (mais confiáveis)
                        if chave_limpa not in dados:
                            dados[chave_limpa] = valor
    
    # ========================================================================
    # ESTRATÉGIA 3: Extração por Padrões de Texto (Fallback)
    # ========================================================================
    # Se não encontrou dados suficientes, tenta extrair de padrões de texto
    # comuns no HTML. O HTML da Receita Federal geralmente tem a estrutura:
    # "LABEL\nVALOR" onde o valor está na linha seguinte ao label.
    # ========================================================================
    # Se não encontrou dados suficientes, tenta extrair por padrões
    if len(dados) < 5:
        # Obtém o texto completo preservando quebras de linha
        texto_completo = soup.get_text(separator='\n')
        linhas = [linha.strip() for linha in texto_completo.split('\n') if linha.strip()]
        
        # Mapeia labels para nomes de campos normalizados (ordem importa - mais específicos primeiro)
        # IMPORTANTE: Labels mais específicos devem vir primeiro para evitar matches incorretos
        labels_campos = [
            ('NÚMERO DE INSCRIÇÃO', None),  # Ignora (já temos cnpj)
            ('TÍTULO DO ESTABELECIMENTO (NOME DE FANTASIA)', 'Nome Fantasia'),
            ('CÓDIGO E DESCRIÇÃO DA ATIVIDADE ECONÔMICA PRINCIPAL', 'Atividade Econômica Principal'),
            ('CÓDIGO E DESCRIÇÃO DA NATUREZA JURÍDICA', 'Natureza Jurídica'),
            ('CÓDIGO E DESCRIÇÃO DAS ATIVIDADES ECONÔMICAS SECUNDÁRIAS', None),  # Ignora
            ('BAIRRO/DISTRITO', 'Bairro'),
            ('NOME EMPRESARIAL', 'Nome Empresarial'),
            ('RAZÃO SOCIAL', 'Razão Social'),
            ('LOGRADOURO', 'Logradouro'),
            ('NÚMERO', 'Número'),
            ('COMPLEMENTO', 'Complemento'),
            ('BAIRRO', 'Bairro'),
            ('MUNICÍPIO', 'Município'),
            ('UF', 'UF'),
            ('CEP', 'CEP'),
            ('TELEFONE', 'Telefone'),
            ('ENDEREÇO ELETRÔNICO', 'Email'),
            ('SITUAÇÃO CADASTRAL', 'Situação Cadastral'),
            ('DATA DE ABERTURA', 'Data de Abertura'),
            ('DATA DA SITUAÇÃO CADASTRAL', None),  # Ignora (já temos Situação Cadastral)
            ('MOTIVO DE SITUAÇÃO CADASTRAL', None),  # Ignora
            ('DATA DA SITUAÇÃO ESPECIAL', None),  # Ignora
            ('PORTE', 'Porte'),
            ('ATIVIDADE ECONÔMICA PRINCIPAL', 'Atividade Econômica Principal'),
            ('NATUREZA JURÍDICA', 'Natureza Jurídica'),
            ('ENTE FEDERATIVO RESPONSÁVEL (EFR)', None),  # Ignora
        ]
        
        # Lista de labels conhecidos para evitar confundir valores com labels
        todos_labels = [label.upper() for label, _ in labels_campos if _ is not None]
        
        # Procura por labels e pega o valor da linha seguinte
        # IMPORTANTE: Processa em ordem para evitar que um campo pegue o valor de outro
        i = 0
        campos_processados = set()  # Rastreia quais campos já foram processados
        
        while i < len(linhas):
            linha_atual = linhas[i]
            linha_atual_upper = linha_atual.upper()
            
            # Verifica se a linha atual é um label conhecido
            for label, nome_campo in labels_campos:
                if nome_campo is None:  # Campo ignorado
                    continue
                
                # Se o campo já foi processado, pula
                if nome_campo in campos_processados:
                    continue
                
                label_upper = label.upper()
                
                # Verifica se a linha corresponde exatamente ao label
                # IMPORTANTE: Aceita apenas matches exatos para evitar confusão
                label_match = False
                if label_upper == 'TÍTULO DO ESTABELECIMENTO (NOME DE FANTASIA)':
                    # Label composto: deve ser exatamente igual
                    if linha_atual_upper == label_upper:
                        label_match = True
                elif label_upper == 'BAIRRO/DISTRITO':
                    # Label composto: aceita se a linha contém o label
                    if label_upper in linha_atual_upper:
                        label_match = True
                else:
                    # Labels simples: aceita apenas se for exatamente igual
                    # NÃO aceita se começa com o label mas tem texto adicional
                    # (isso evita pegar "NÚMERO DE INSCRIÇÃO" quando procura por "NÚMERO")
                    if linha_atual_upper == label_upper:
                        label_match = True
                
                if label_match:
                    # Pega a próxima linha não vazia como valor
                    valor = None
                    for j in range(i + 1, min(i + 4, len(linhas))):  # Verifica até 3 linhas à frente
                        linha_seguinte = linhas[j].strip()
                        if not linha_seguinte:
                            continue
                        
                        linha_seguinte_upper = linha_seguinte.upper()
                        
                        # Verifica se não é outro label conhecido
                        eh_label = False
                        for outro_label in todos_labels:
                            # Verifica se é exatamente o label
                            if linha_seguinte_upper == outro_label:
                                eh_label = True
                                break
                        
                        if not eh_label:
                            # Validações do valor
                            valores_invalidos_exatos = [
                                '(NOME DE FANTASIA)', 
                                'NÃO INFORMADA', 'NÃO INFORMADO',
                                'Comprovante de Inscrição e de Situação Cadastral',
                                'que consta neste comprovante é a declarada pelo contribuinte.',
                                'DE INSCRIÇÃO', '/DISTRITO', 'E DE SITUAÇÃO CADASTRAL',
                            ]
                            
                            # Valores que contêm texto inválido
                            valores_invalidos_parciais = [
                                'data e hora de Brasília', 'Página:',
                                'Comprovante', 'REPÚBLICA', 'CADASTRO',
                                'Cidadão', 'Confira', 'A informação', 'Emitido no dia'
                            ]
                            
                            # Verifica se é um valor inválido exato
                            valor_invalido = False
                            if linha_seguinte in valores_invalidos_exatos:
                                valor_invalido = True
                            else:
                                # Verifica se contém texto inválido (mas aceita "********" para Nome Fantasia)
                                for invalido in valores_invalidos_parciais:
                                    if invalido.upper() in linha_seguinte_upper:
                                        valor_invalido = True
                                        break
                            
                            # Aceita "********" apenas para Nome Fantasia
                            if nome_campo == 'Nome Fantasia' and linha_seguinte == '********':
                                valor_invalido = False
                            
                            if (not valor_invalido and
                                len(linha_seguinte) < 200 and  # Evita valores muito longos
                                linha_seguinte != '*****'):  # Rejeita "*****" mas aceita "********" para Nome Fantasia
                                valor = linha_seguinte
                                break
                    
                    # Se encontrou valor e o campo ainda não existe, adiciona
                    if valor and nome_campo not in dados:
                        dados[nome_campo] = valor
                        campos_processados.add(nome_campo)  # Marca como processado
                        break  # Sai do loop de labels para processar próxima linha
            
            i += 1
    
    # ========================================================================
    # ESTRATÉGIA 4: Divs/Spans com Classes Específicas
    # ========================================================================
    # Padrão comum em sites ASP.NET: dados em divs/spans com classes como
    # "campo", "dado", "valor", etc. Formato: "Label: Valor"
    # ========================================================================
    campos = soup.find_all(['div', 'span'], class_=re.compile(r'campo|dado|valor', re.I))
    for campo in campos:
        texto = campo.get_text(strip=True)
        if texto:
            # Tenta extrair label e valor separados por ":"
            # Exemplo: "CNPJ: 12.345.678/0001-90" -> {"CNPJ": "12.345.678/0001-90"}
            partes = re.split(r'[:]', texto, 1)
            if len(partes) == 2:
                chave = partes[0].strip()
                valor = partes[1].strip()
                # Só adiciona se não existir e se o valor não for muito genérico
                if chave and valor and chave not in dados and valor not in ['********', '*****']:
                    dados[chave] = valor
    
    return dados


def extrair_texto_formatado(html: str) -> str:
    """
    Extrai texto formatado do HTML para exibição legível.
    
    Args:
        html: HTML da página
        
    Returns:
        Texto formatado
    """
    from bs4 import BeautifulSoup
    
    soup = BeautifulSoup(html, 'lxml')
    
    # Remove scripts e styles
    for script in soup(["script", "style"]):
        script.decompose()
    
    # Obtém texto
    texto = soup.get_text()
    
    # Limpa linhas em branco excessivas
    linhas = [linha.strip() for linha in texto.splitlines()]
    linhas = [linha for linha in linhas if linha]
    
    return '\n'.join(linhas)
