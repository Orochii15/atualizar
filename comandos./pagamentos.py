"""Central privada de cobranças encerradas do CRIPTO."""
import discord
from discord.ext import commands
from sistemas.banco import conectar, arquivar_cobranca, confirmar_pagamento_encerrado
from sistemas.responsaveis import pode_gerenciar_aluguel
from comandos.farms.botoes import formatar


def consultar(sid, uid, categoria='todas'):
    filtro = {'todas': '', 'bloqueantes': 'AND a.cobranca_arquivada_em IS NULL',
              'arquivadas': 'AND a.cobranca_arquivada_em IS NOT NULL'}[categoria]
    with conectar() as db:
        return db.execute(f'''SELECT a.*, f.nome AS farm_nome FROM alugueis a
            JOIN farms f ON f.id=a.farm_id AND f.servidor_id=a.servidor_id
            WHERE a.servidor_id=? AND a.encerrado_em IS NOT NULL AND a.pagamento='pendente'
            AND EXISTS (SELECT 1 FROM farm_responsaveis r WHERE r.farm_id=f.id
                AND r.usuario_id=? AND r.cargo IN ('proprietario','gerente'))
            {filtro} ORDER BY a.id DESC''', (sid, uid)).fetchall()


class Central(discord.ui.LayoutView):
    def __init__(self, sid, uid, categoria='todas', pagina=0, selecionada=None, aviso=''):
        super().__init__(timeout=600)
        self.sid, self.uid, self.categoria = sid, uid, categoria
        todas = consultar(sid, uid)
        linhas = consultar(sid, uid, categoria)
        self.pagina = max(0, min(pagina, (len(linhas)-1)//25))
        itens = linhas[self.pagina*25:(self.pagina+1)*25]
        self.selecionada = next((a for a in itens if a['id']==selecionada), None)
        bloco = discord.ui.Container(accent_colour=discord.Color.from_rgb(175,31,40))
        bloco.add_item(discord.ui.TextDisplay('## 💰 CRIPTO | Central de Pagamentos'))
        arquivadas = sum(a['cobranca_arquivada_em'] is not None for a in todas)
        bloco.add_item(discord.ui.TextDisplay(f'**Total a receber:** {formatar(sum(a["valor_total"] for a in todas))} Sonecas\n**Pendências:** {len(todas)} • **Bloqueantes:** {len(todas)-arquivadas} • **Arquivadas:** {arquivadas}'))
        if aviso:
            bloco.add_item(discord.ui.TextDisplay(aviso))
        menu = discord.ui.Select(placeholder='Selecione uma categoria', options=[discord.SelectOption(label=l,value=v,default=v==categoria) for v,l in [('todas','Todas as pendências'),('bloqueantes','Cobranças bloqueantes'),('arquivadas','Cobranças arquivadas')]])
        async def mudar(i):
            await i.response.edit_message(view=Central(sid,uid,menu.values[0]))
        menu.callback=mudar
        bloco.add_item(discord.ui.ActionRow(menu))
        if itens:
            escolha=discord.ui.Select(placeholder='Selecione uma cobrança',options=[discord.SelectOption(label=f'{a["farm_nome"]} — {a["nick"]}'[:100],value=str(a['id']),description=f'{formatar(a["valor_total"])} Sonecas',default=a['id']==selecionada) for a in itens])
            async def escolher(i):
                await i.response.edit_message(view=Central(sid,uid,categoria,self.pagina,int(escolha.values[0])))
            escolha.callback=escolher
            bloco.add_item(discord.ui.ActionRow(escolha))
        else:
            bloco.add_item(discord.ui.TextDisplay('Nenhuma cobrança nesta categoria.'))
        if self.selecionada:
            a=self.selecionada
            bloco.add_item(discord.ui.TextDisplay(f'**Farm:** {discord.utils.escape_markdown(a["farm_nome"])}\n**Nick:** `{a["nick"]}`\n**Valor:** {formatar(a["valor_total"])} Sonecas\n**Estado:** '+('Arquivada' if a['cobranca_arquivada_em'] else 'Pendente')))
            linha=discord.ui.ActionRow()
            for arquivar in (False,True):
                if arquivar and a['cobranca_arquivada_em']: continue
                b=discord.ui.Button(label='Arquivar cobrança' if arquivar else 'Confirmar pagamento',style=discord.ButtonStyle.secondary if arquivar else discord.ButtonStyle.success)
                async def agir(i, arq=arquivar):
                    await i.response.edit_message(view=Confirmacao(self,arq))
                b.callback=agir
                linha.add_item(b)
            bloco.add_item(linha)
        nav=discord.ui.ActionRow()
        for label,delta in [('Anterior',-1),('Próxima',1),('Atualizar',0),('Fechar',None)]:
            b=discord.ui.Button(label=label,style=discord.ButtonStyle.secondary,disabled=(delta==-1 and self.pagina==0) or (delta==1 and (self.pagina+1)*25>=len(linhas)))
            async def navegar(i,d=delta):
                if d is None: await i.response.edit_message(view=None,content='Central encerrada.')
                else: await i.response.edit_message(view=Central(sid,uid,categoria,self.pagina+d))
            b.callback=navegar
            nav.add_item(b)
        bloco.add_item(nav)
        bloco.add_item(discord.ui.TextDisplay('-# CRIPTO © 2026 • Sua farm em boas patas 🐾'))
        self.add_item(bloco)

    async def interaction_check(self,i):
        if i.guild_id==self.sid and i.user.id==self.uid: return True
        await i.response.send_message('Esta central não pertence a você.',ephemeral=True)
        return False


class Confirmacao(discord.ui.LayoutView):
    def __init__(self,central,arquivar):
        super().__init__(timeout=120)
        self.central=central
        a=central.selecionada
        bloco=discord.ui.Container(discord.ui.TextDisplay('## '+('Arquivar cobrança?' if arquivar else 'Confirmar recebimento?')+f'\n**Nick:** `{a["nick"]}` • **Valor:** {formatar(a["valor_total"])} Sonecas\n'+('A dívida continuará pendente.' if arquivar else 'Confirme somente após receber o valor.')))
        sim=discord.ui.Button(label='Confirmar',style=discord.ButtonStyle.success)
        voltar=discord.ui.Button(label='Voltar',style=discord.ButtonStyle.secondary)
        async def cancelar(i):
            await i.response.edit_message(view=Central(central.sid,central.uid,central.categoria,central.pagina,a['id']))
        async def executar(i):
            await i.response.defer()
            fn=arquivar_cobranca if arquivar else confirmar_pagamento_encerrado
            resultado=fn(a['id'],central.sid,central.uid)
            aviso='Cobrança arquivada.' if arquivar else 'Pagamento confirmado.'
            if resultado is None: aviso='Cobrança já resolvida ou sem autorização.'
            await i.edit_original_response(view=Central(central.sid,central.uid,central.categoria,central.pagina,aviso=aviso))
            if resultado:
                from sistemas.pagamentos import agendar_resolucao
                agendar_resolucao(i.client, resultado, arquivar)
        sim.callback=executar
        voltar.callback=cancelar
        bloco.add_item(discord.ui.ActionRow(sim,voltar))
        self.add_item(bloco)

    async def interaction_check(self,i):
        return await self.central.interaction_check(i)


class Pagamentos(commands.Cog):
    @discord.app_commands.command(name='pagamentos',description='Consulte as cobranças das suas farms.')
    @discord.app_commands.guild_only()
    async def pagamentos(self,interaction:discord.Interaction):
        await interaction.response.send_message(view=Central(interaction.guild_id,interaction.user.id),ephemeral=True)


async def setup(bot):
    await bot.add_cog(Pagamentos())
