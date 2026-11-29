import os
import logging
import random
import discord

from discord.ext import commands, tasks
from dotenv import load_dotenv

from sistemas.banco import (
    iniciar_banco,
    iniciar_configuracoes,
    iniciar_farms,
    iniciar_alugueis,
    iniciar_permissoes_cargos,
    listar_paineis_crops,
)
from sistemas.editor.banco import iniciar_editor
from sistemas.responsaveis import iniciar_responsaveis
from sistemas.solicitacoes import iniciar_solicitacoes

ROXO = "\033[95m"
LILAS = "\033[94m"
VERDE = "\033[92m"
AMARELO = "\033[93m"
VERMELHO = "\033[91m"
BRANCO = "\033[97m"
RESET = "\033[0m"


def mostrar_banner():
    print(f"""
{ROXO}╔══════════════════════════════════════════════╗
║                                              ║
║              C R I P T O                     ║
║                                              ║
║          SISTEMA DE GERENCIAMENTO            ║
║                                              ║
╚══════════════════════════════════════════════╝{RESET}
""")


def mostrar_status(sistema, status="CARREGADO"):
    print(f"  {VERDE}✓{RESET} {BRANCO}{sistema:<29}{RESET}{VERDE}{status}{RESET}")


def mostrar_erro(sistema, erro):
    print(f"  {VERMELHO}✗{RESET} {BRANCO}{sistema:<29}{RESET}{VERMELHO}ERRO{RESET}")
    print(f"\n{VERMELHO}  Detalhes: {erro}{RESET}\n")


load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

STATUS_CRIPTO = [
    "💼 Administrando suas farms",
    "🌾 Fiscalizando as plantações",
    "🐾 Sua farm em boas patas",
    "🦴 Trabalhando por ossinhos",
    "📊 Conferindo os aluguéis",
    "💰 Contando os lucros",
    "🐶 Sorrindo para os clientes",
]
ultimo_status = None
mercado_sincronizado_na_inicializacao = False


@tasks.loop(minutes=5)
async def alternar_status():
    global ultimo_status
    opcoes = [status for status in STATUS_CRIPTO if status != ultimo_status]
    novo_status = random.choice(opcoes or STATUS_CRIPTO)
    await bot.change_presence(
        status=discord.Status.online,
        activity=discord.CustomActivity(name=novo_status),
    )
    ultimo_status = novo_status


@alternar_status.before_loop
async def aguardar_bot_pronto():
    await bot.wait_until_ready()


@bot.event
async def on_ready():
    global mercado_sincronizado_na_inicializacao
    print(f"\n{ROXO}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{RESET}")
    print(f"\n  {VERDE}❤️ CRIPTO ONLINE!{RESET}")
    print(f"  {LILAS}🐶 Conectado como: {bot.user}{RESET}")
    print(f"\n{ROXO}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━{RESET}\n")

    # O on_ready pode ser executado novamente após reconexões.
    if not mercado_sincronizado_na_inicializacao:
        mercado_sincronizado_na_inicializacao = True
        try:
            from comandos.crops.painel import sincronizar_paineis_crops
            atualizados, falhas = await sincronizar_paineis_crops(bot)
            mostrar_status("Painéis do Mercado Global", f"{atualizados} atualizados / {falhas} falhas")
        except Exception as erro:
            mostrar_erro("Sincronização do mercado", erro)
            # Permite tentar novamente após uma reconexão.
            mercado_sincronizado_na_inicializacao = False


@bot.tree.command(name="ping", description="Verifica se o Cripto está online.")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message("❤️ CRIPTO ONLINE!")


@bot.event
async def setup_hook():
    print(f"\n{LILAS}  ◈ INICIALIZANDO SISTEMAS...\n{RESET}")

    try:
        iniciar_banco()
        iniciar_configuracoes()
        iniciar_farms()
        iniciar_alugueis()
        iniciar_solicitacoes()
        iniciar_permissoes_cargos()
        mostrar_status("Banco de dados", "ONLINE")
        mostrar_status("Sistema de aluguéis")
        mostrar_status("Solicitações de aluguel")
        mostrar_status("Permissões por cargo")
    except Exception as erro:
        mostrar_erro("Banco de dados", erro)
        raise

    try:
        iniciar_editor()
        mostrar_status("Banco do editor /setup", "ONLINE")
    except Exception as erro:
        mostrar_erro("Banco do editor /setup", erro)
        raise

    try:
        iniciar_responsaveis()
        mostrar_status("Sistema de responsáveis")
    except Exception as erro:
        mostrar_erro("Sistema de responsáveis", erro)
        raise

    # O cadastrar.py já registra os botões persistentes das farms,
    # do painel público e das solicitações pendentes.
    # Não carregar comandos.farms.painel como extensão separada.
    extensoes = (
        ("comandos.crops.painel", "Sistema de crops"),
        ("comandos.farms.estatisticas", "Painel de estatísticas"),
        ("comandos.config.logs", "Sistema de logs"),
        ("comandos.farms.cadastrar", "Sistema de farms"),
        ("comandos.farms.excluir_farm", "Sistema de exclusão de farms"),
        ("comandos.nick", "Consulta de nick Minecraft"),
        ("comandos.setup.painel", "Sistema de configuração /setup"),
        ("comandos.sorteios.painel", "Sorteios"),
        ("comandos.pagamentos", "Central de pagamentos"),
        ("comandos.central", "Central do proprietário"),
    )
    for modulo, nome in extensoes:
        try:
            await bot.load_extension(modulo)
            mostrar_status(nome)
        except Exception as erro:
            mostrar_erro(nome, erro)
            raise

    try:
        from comandos.crops.painel import criar_painel_crops_view

        paineis = listar_paineis_crops()
        restaurados = 0
        for painel in paineis:
            try:
                bot.add_view(
                    criar_painel_crops_view(painel["servidor_id"]),
                    message_id=painel["mensagem_id"],
                )
                restaurados += 1
            except Exception as erro:
                print(f"⚠️ CRIPTO | Painel de crops {painel['mensagem_id']}: {erro!r}")
        mostrar_status("Botões persistentes", f"{restaurados} painel(is) do mercado")
    except Exception as erro:
        mostrar_erro("Botões persistentes", erro)
        raise

    try:
        comandos = await bot.tree.sync()
        mostrar_status("Comandos sincronizados", str(len(comandos)))
    except Exception as erro:
        mostrar_erro("Sincronização de comandos", erro)
        raise

    try:
        if not alternar_status.is_running():
            alternar_status.start()
        mostrar_status("Status personalizados", "ATIVADO")
    except Exception as erro:
        mostrar_erro("Status personalizados", erro)
        raise


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("Token não encontrado! Configure a variável de ambiente DISCORD_TOKEN.")
    logging.getLogger("discord").setLevel(logging.WARNING)
    mostrar_banner()
    print(f"{AMARELO}  ◈ Conectando ao Discord...{RESET}")
    bot.run(TOKEN)
