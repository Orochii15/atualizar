# CRIPTO — pacote de atualização para homologação

Não é uma instalação completa. Não aplicar diretamente em produção.

1. Pare o bot e faça backup integral da pasta original, incluindo cripto.db, arquivos WAL/SHM se existirem, assets e configurações. Prefira copiar o banco com o processo parado.
2. Crie uma cópia de teste do projeto original. Extraia os arquivos Python deste ZIP sobre a cópia, preservando a estrutura. Não apague arquivos ausentes do ZIP.
3. Acrescente as dependências de requirements_adicionais.txt ao requirements.txt original, sem remover dependências existentes. Instale com python -m pip install -r requirements.txt.
4. Preserve as variáveis DISCORD_TOKEN e LORITTA_API_TOKEN. Use um bot e servidor de teste, sem executar duas instâncias com o mesmo token. Habilite Message Content Intent no Developer Portal para captura de mapas.
5. Inicie com python main.py. Confira erros de importação, migrações e sincronização dos comandos. Na Discloud, preserve o arquivo de configuração original e envie a cópia completa somente após homologação.
6. Teste /setup, /central, /pagamentos e o painel /estatisticas; confira cadastro, fechamento, solicitação, bônus, renovação, DMs, mapas, permissões e crops globais. Teste com proprietário, gerente, administrador e membro comum. Verifique a sintaxe do comando de pagamento no Minecraft antes de usar.
7. Se houver falha, pare o bot e restaure a versão anterior e o backup correspondente do banco. Não sobrescreva dados novos sem avaliar perdas.

## Arquivos originais necessários
Preserve todos os módulos originais, em especial: comandos/crops/painel.py, comandos/farms/editar.py, comandos/farms/excluir_farm.py, comandos/config/logs.py, comandos/nick.py, comandos/sorteios/painel.py, comandos/setup/personalizacao.py, sistemas/editor/banco.py, sistemas/emojis.py, sistemas/gerenciar_permissoes_farm.py, sistemas/loritta_api.py, sistemas/responsaveis.py, sistemas/sorteios_automaticos.py, sistemas/sorteios_config.py, sistemas/valores.py.

## Inventário
Classificação prevista; se um arquivo já existir, compare com a sua versão antes de substituir.
- comandos/central.py — novo módulo ou extensão de atualização
- comandos/farms/botoes.py — substituição prevista
- comandos/farms/cadastrar.py — substituição prevista
- comandos/farms/estatisticas.py — substituição prevista
- comandos/farms/painel.py — substituição prevista
- comandos/farms/renovacao.py — novo módulo ou extensão de atualização
- comandos/pagamentos.py — novo módulo ou extensão de atualização
- comandos/setup/painel.py — substituição prevista
- main.py — substituição prevista
- sistemas/banco.py — substituição prevista
- sistemas/config_alugueis.py — novo módulo ou extensão de atualização
- sistemas/edicao_farms.py — novo módulo ou extensão de atualização
- sistemas/estatisticas.py — novo módulo ou extensão de atualização
- sistemas/fila_notificacoes.py — novo módulo ou extensão de atualização
- sistemas/gestao_responsaveis.py — novo módulo ou extensão de atualização
- sistemas/logs.py — substituição prevista
- sistemas/lojas_farms.py — novo módulo ou extensão de atualização
- sistemas/mapas.py — novo módulo ou extensão de atualização
- sistemas/notificacoes.py — novo módulo ou extensão de atualização
- sistemas/pagamentos.py — novo módulo ou extensão de atualização
- sistemas/recebedor.py — novo módulo ou extensão de atualização
- sistemas/solicitacoes.py — substituição prevista
- sistemas/tempo_aluguel.py — novo módulo ou extensão de atualização