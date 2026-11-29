import asyncio
import io
import re
import discord
from discord.ext import commands
from discord import app_commands
from sistemas.banco import listar_farms, obter_farm, listar_cargos_permissao, status_visual_farm, listar_pagamentos_encerrados_pendentes
from sistemas.responsaveis import obter_cargo
from sistemas.lojas_farms import obter_loja_farm, salvar, nome_mapa, iniciar_lojas_farms

PENDENTES = set()
from sistemas.mapas import LIMITE_ENTRADA, otimizar_mapa


def autorizado(i, fid=None):
    return bool(i.guild and isinstance(i.user, discord.Member) and
        listar_cargos_permissao(i.guild.id,'criar_farm').intersection(r.id for r in i.user.roles) and
        (fid is None or (obter_farm(fid,i.guild.id) and obter_cargo(fid,i.user.id)=='proprietario')))


async def negar(i):
    await i.response.send_message('Sem permissão para esta operação.', ephemeral=True)


COR = discord.Color.from_rgb(175,31,40)
STATUS = {'disponivel':'🟢 Disponível','ocupada':'🔴 Alugada','pagamento_pendente':'🟡 Cobrança pendente','indisponivel':'⚫ Indisponível'}


def bloco_view(view, titulo, descricao):
    bloco = discord.ui.Container(accent_colour=COR)
    bloco.add_item(discord.ui.TextDisplay('## '+titulo))
    bloco.add_item(discord.ui.Separator())
    bloco.add_item(discord.ui.TextDisplay(descricao))
    view.add_item(bloco)
    return bloco


def rodape(bloco):
    bloco.add_item(discord.ui.Separator())
    bloco.add_item(discord.ui.TextDisplay('-# CRIPTO © 2026 • Sua farm em boas patas 🐾'))


class CentralView(discord.ui.LayoutView):
    def __init__(self, i, pagina=0):
        super().__init__(timeout=600)
        farms = [f for f in listar_farms(i.guild.id) if obter_cargo(f['id'],i.user.id)=='proprietario']
        pagina = max(0,min(pagina,(len(farms)-1)//25))
        estados = [status_visual_farm(f) for f in farms]
        ids = {f['id'] for f in farms}
        dividas = [a for a in listar_pagamentos_encerrados_pendentes(i.guild.id) if a['farm_id'] in ids]
        from comandos.farms.botoes import formatar
        descricao = f'**Minhas farms:** {len(farms)}\n' + '\n'.join(f'{label}: **{estados.count(chave)}**' for chave,label in STATUS.items())
        descricao += f'\n**Cobranças encerradas pendentes:** {len(dividas)} • {formatar(sum(a["valor_total"] for a in dividas))} Sonecas'
        bloco = bloco_view(self,'🐾 CRIPTO | Central do proprietário',descricao)
        if farms:
            bloco.add_item(discord.ui.ActionRow(EscolherFarm(farms[pagina*25:pagina*25+25])))
        linha = discord.ui.ActionRow()
        for delta, label in [(-1,'Anterior'),(1,'Próxima')]:
            b=discord.ui.Button(label=label,disabled=not 0<=pagina+delta<max(1,(len(farms)+24)//25))
            async def mudar(interaction, d=delta):
                if not autorizado(interaction): return await negar(interaction)
                await interaction.response.edit_message(view=CentralView(interaction,pagina+d))
            b.callback=mudar
            linha.add_item(b)
        cadastrar=discord.ui.Button(label='Cadastrar farm',style=discord.ButtonStyle.success)
        async def cadastro(interaction):
            if not autorizado(interaction): return await negar(interaction)
            from comandos.farms.cadastrar import FormularioFarm
            await interaction.response.send_modal(FormularioFarm())
        cadastrar.callback=cadastro
        linha.add_item(cadastrar)
        bloco.add_item(linha)
        extras=discord.ui.ActionRow()
        pagamentos=discord.ui.Button(label='Pagamentos',style=discord.ButtonStyle.secondary)
        async def abrir_pagamentos(interaction):
            if not autorizado(interaction): return await negar(interaction)
            from comandos.pagamentos import Central as CentralPagamentos
            await interaction.response.send_message(view=CentralPagamentos(interaction.guild.id,interaction.user.id),ephemeral=True)
        pagamentos.callback=abrir_pagamentos
        extras.add_item(pagamentos)
        estatisticas=discord.ui.Button(label='Minhas estatísticas',style=discord.ButtonStyle.secondary)
        async def abrir_estatisticas(interaction):
            if not autorizado(interaction): return await negar(interaction)
            from comandos.farms.estatisticas import abrir_estatisticas
            await abrir_estatisticas(interaction)
        estatisticas.callback=abrir_estatisticas
        extras.add_item(estatisticas)
        bloco.add_item(extras)
        rodape(bloco)


class EscolherFarm(discord.ui.Select):
    def __init__(self, farms):
        super().__init__(placeholder='Selecione sua farm',options=[discord.SelectOption(label=f['nome'][:100],value=str(f['id'])) for f in farms])
    async def callback(self,i):
        fid=int(self.values[0])
        if not autorizado(i,fid): return await negar(i)
        await i.response.edit_message(view=FarmView(i,fid))


def texto(i,fid):
    f=obter_farm(fid,i.guild.id); c=obter_loja_farm(i.guild.id,fid)
    return f"**CRIPTO | {discord.utils.escape_markdown(f['nome'])}**\nLoja: {c.get('loja') or 'Não configurada'}\nMapa: {'Configurado' if c.get('mapa') else 'Não configurado'}"


class LojaModal(discord.ui.Modal,title='Comando da loja'):
    loja=discord.ui.TextInput(label='Comando completo (vazio para remover)',required=False,max_length=150,placeholder='/loja Nick beterraba')
    def __init__(self,fid):
        super().__init__(); self.fid=fid
    async def on_submit(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        v=str(self.loja.value).strip()
        if v and not re.fullmatch(r'/loja [A-Za-z0-9_]{3,16} [\w -]{1,100}',v):
            return await i.response.send_message('Use /loja Nick nome_da_loja.',ephemeral=True)
        salvar(i.guild.id,self.fid,i.user.id,loja=v or None)
        await i.response.edit_message(view=FarmView(i,self.fid))


class EditarFarmModal(discord.ui.Modal):
    def __init__(self, farm):
        super().__init__(title='CRIPTO | Editar farm')
        self.fid = farm['id']
        self.nome = discord.ui.TextInput(label='Nome', default=farm['nome'], max_length=60)
        self.andares = discord.ui.TextInput(label='Andares', default=str(farm['andares']), max_length=6)
        self.diaria = discord.ui.TextInput(label='Diária em Sonecas', default=format(farm['preco_aluguel'], '.2f'), max_length=20)
        for campo in (self.nome, self.andares, self.diaria):
            self.add_item(campo)

    async def on_submit(self, i):
        if not autorizado(i, self.fid): return await negar(i)
        from comandos.farms.botoes import validar_diaria_personalizada, atualizar_publicacao
        from sistemas.edicao_farms import editar_farm
        from sistemas.logs import enviar_log
        try:
            diaria = validar_diaria_personalizada(self.diaria.value)
            if diaria is None: raise ValueError('Informe a diária.')
            anterior = editar_farm(i.guild.id, self.fid, i.user.id, self.nome.value, int(self.andares.value), diaria)
        except (ValueError, PermissionError) as erro:
            return await i.response.send_message(str(erro), ephemeral=True)
        await i.response.edit_message(view=FarmView(i, self.fid))
        resultados = await asyncio.gather(
            atualizar_publicacao(i.client, self.fid, i.guild.id, estrito=True),
            enviar_log(i.client, i.guild.id, 'Farm editada',
                f'Responsável: <@{i.user.id}>\nNome: {anterior["nome"]} → {self.nome.value}\nAndares: {anterior["andares"]} → {self.andares.value}\nDiária: {anterior["preco_aluguel"]} → {diaria}'),
            return_exceptions=True)
        if any(isinstance(r, Exception) or r is False for r in resultados):
            await i.followup.send('Dados salvos, mas houve falha na atualização do painel ou dos logs.', ephemeral=True)


class DisponibilidadeView(discord.ui.LayoutView):
    def __init__(self, fid, destino):
        super().__init__(timeout=120)
        self.fid, self.destino = fid, destino
        bloco = bloco_view(self, 'CRIPTO | Alterar disponibilidade',
                           f'Confirma alterar para **{STATUS[destino]}**?')
        confirmar = discord.ui.Button(label='Confirmar', style=discord.ButtonStyle.primary)
        cancelar = discord.ui.Button(label='Cancelar', style=discord.ButtonStyle.secondary)
        confirmar.callback = self.confirmar
        cancelar.callback = self.cancelar
        bloco.add_item(discord.ui.ActionRow(confirmar, cancelar))
        rodape(bloco)

    async def cancelar(self, i):
        if not autorizado(i, self.fid): return await negar(i)
        await i.response.edit_message(view=FarmView(i, self.fid))

    async def confirmar(self, i):
        if not autorizado(i, self.fid): return await negar(i)
        from sistemas.edicao_farms import alterar_disponibilidade
        from comandos.farms.botoes import atualizar_publicacao
        from sistemas.logs import enviar_log
        try:
            anterior = alterar_disponibilidade(i.guild.id, self.fid, i.user.id, self.destino)
        except (ValueError, PermissionError) as erro:
            return await i.response.send_message(str(erro), ephemeral=True)
        await i.response.edit_message(view=FarmView(i, self.fid))
        if anterior == self.destino: return
        resultados = await asyncio.gather(
            atualizar_publicacao(i.client, self.fid, i.guild.id, estrito=True),
            enviar_log(i.client, i.guild.id, 'Disponibilidade alterada',
                       f'Farm: {obter_farm(self.fid, i.guild.id)["nome"]}\nResponsável: <@{i.user.id}>\n{STATUS[anterior]} → {STATUS[self.destino]}'),
            return_exceptions=True)
        if any(isinstance(r, Exception) or r is False for r in resultados):
            await i.followup.send('Disponibilidade salva, mas houve falha na sincronização ou nos logs.', ephemeral=True)


class ConfirmarResponsavel(discord.ui.LayoutView):
    def __init__(self, i, fid, uid, cargo):
        super().__init__(timeout=180)
        self.fid, self.uid, self.cargo, self.autor = fid, uid, cargo, i.user.id
        bloco = bloco_view(self, 'CRIPTO | Confirmar alteração', f'Membro: <@{uid}>\nNovo cargo: {cargo or "Remover responsável"}')
        sim = discord.ui.Button(label='Confirmar', style=discord.ButtonStyle.danger if cargo is None else discord.ButtonStyle.success)
        nao = discord.ui.Button(label='Cancelar')
        sim.callback = self.confirmar
        nao.callback = self.cancelar
        bloco.add_item(discord.ui.ActionRow(sim, nao))
        rodape(bloco)

    async def cancelar(self, i):
        if i.user.id != self.autor or not autorizado(i,self.fid): return await negar(i)
        await i.response.edit_message(view=ResponsaveisView(i,self.fid))

    async def confirmar(self, i):
        if i.user.id != self.autor or not autorizado(i,self.fid): return await negar(i)
        from sistemas.gestao_responsaveis import alterar_responsavel
        from sistemas.logs import enviar_log
        from comandos.farms.botoes import atualizar_publicacao
        uid = self.uid
        await i.response.defer(ephemeral=True, thinking=True)
        try:
            farm = obter_farm(self.fid, i.guild.id)
            canal = i.guild.get_channel(farm['canal_id']) or await i.guild.fetch_channel(farm['canal_id'])
            if not isinstance(canal, discord.TextChannel) or not canal.permissions_for(i.guild.me).manage_roles:
                raise PermissionError('O bot precisa de Gerenciar Cargos no canal.')
            if self.cargo is not None:
                membro = i.guild.get_member(uid) or await i.guild.fetch_member(uid)
                if membro.bot: raise ValueError('Bots não podem ser responsáveis.')
            if not autorizado(i, self.fid): raise PermissionError('Permissão removida.')
            anteriores, atuais = alterar_responsavel(i.guild.id, self.fid, i.user.id, uid, self.cargo)
        except (ValueError, PermissionError, discord.HTTPException) as erro:
            return await i.followup.send(str(erro), ephemeral=True)
        resultados = await asyncio.gather(
            atualizar_publicacao(i.client,self.fid,i.guild.id,estrito=True),
            enviar_log(i.client,i.guild.id,'Responsáveis alterados',f'Farm: {farm["nome"]}\nAutor: <@{i.user.id}>\nMembro: <@{uid}>\n{anteriores.get(uid) or "Nenhum"} → {self.cargo or "Removido"}'),
            return_exceptions=True)
        falha = any(isinstance(r, Exception) or r is False for r in resultados)
        await i.followup.send('Alteração salva. A sincronização das permissões está na fila automática.' + (' Falha na atualização do painel ou nos logs.' if falha else ''), ephemeral=True)
        if autorizado(i,self.fid):
            await i.followup.send(view=ResponsaveisView(i,self.fid),ephemeral=True)


class SelecionarResponsavel(discord.ui.LayoutView):
    def __init__(self, i, fid, cargo, pagina=0):
        super().__init__(timeout=180)
        self.fid, self.cargo, self.autor = fid, cargo, i.user.id
        from sistemas.responsaveis import listar_responsaveis
        registros = listar_responsaveis(fid)
        bloco = bloco_view(self, 'CRIPTO | Selecionar responsável', 'Selecione um membro para continuar.')
        if cargo is not None:
            seletor = discord.ui.UserSelect(placeholder='Pesquisar membro...', min_values=1, max_values=1)
        elif registros:
            pagina = max(0,min(pagina,(len(registros)-1)//25))
            opcoes = []
            for r in registros[pagina*25:(pagina+1)*25]:
                uid = r['usuario_id']; membro = i.guild.get_member(uid)
                opcoes.append(discord.SelectOption(label=str(membro.display_name if membro else uid)[:100], value=str(uid), description=r['cargo']))
            seletor = discord.ui.Select(placeholder='Responsável cadastrado...', options=opcoes)
        else:
            seletor = None
        if seletor is not None:
            async def selecionar(interaction):
                if interaction.user.id != self.autor or not autorizado(interaction,fid): return await negar(interaction)
                valor = seletor.values[0]
                uid = int(valor.id if cargo is not None else valor)
                if cargo is not None and getattr(valor,'bot',False):
                    return await interaction.response.send_message('Bots não podem ser responsáveis.',ephemeral=True)
                await interaction.response.edit_message(view=ConfirmarResponsavel(interaction,fid,uid,cargo))
            seletor.callback = selecionar
            bloco.add_item(discord.ui.ActionRow(seletor))
        linha = discord.ui.ActionRow()
        if cargo is None and len(registros)>25:
            for label, delta in [('Anterior',-1),('Próxima',1)]:
                botao = discord.ui.Button(label=label,disabled=not 0<=pagina+delta< (len(registros)+24)//25)
                async def mudar(interaction,d=delta):
                    if interaction.user.id != self.autor or not autorizado(interaction,fid): return await negar(interaction)
                    await interaction.response.edit_message(view=SelecionarResponsavel(interaction,fid,cargo,pagina+d))
                botao.callback=mudar; linha.add_item(botao)
        voltar=discord.ui.Button(label='Voltar')
        async def cancelar(interaction):
            if interaction.user.id != self.autor or not autorizado(interaction,fid): return await negar(interaction)
            await interaction.response.edit_message(view=ResponsaveisView(interaction,fid))
        voltar.callback=cancelar; linha.add_item(voltar); bloco.add_item(linha); rodape(bloco)


class ResponsaveisView(discord.ui.LayoutView):
    def __init__(self,i,fid):
        super().__init__(timeout=600)
        self.fid=fid
        from sistemas.responsaveis import listar_responsaveis
        texto = '\n'.join(f'**{cargo.title()}:** '+(', '.join(f'<@{r["usuario_id"]}>' for r in listar_responsaveis(fid,cargo)) or 'Nenhum') for cargo in ('proprietario','gerente'))
        bloco=bloco_view(self,'CRIPTO | Responsáveis',texto[:3500])
        linha=discord.ui.ActionRow()
        for label,cargo in [('Adicionar proprietário','proprietario'),('Adicionar gerente','gerente'),('Remover responsável',None)]:
            b=discord.ui.Button(label=label,style=discord.ButtonStyle.danger if cargo is None else discord.ButtonStyle.secondary)
            async def abrir(interaction,c=cargo):
                if not autorizado(interaction,self.fid): return await negar(interaction)
                await interaction.response.edit_message(view=SelecionarResponsavel(interaction,self.fid,c))
            b.callback=abrir
            linha.add_item(b)
        b=discord.ui.Button(label='Voltar'); b.callback=self.voltar; linha.add_item(b)
        bloco.add_item(linha); rodape(bloco)
    async def voltar(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        await i.response.edit_message(view=FarmView(i,self.fid))


class FarmView(discord.ui.LayoutView):
    def __init__(self,i,fid):
        super().__init__(timeout=600); self.fid=fid
        f=obter_farm(fid,i.guild.id)
        from sistemas.responsaveis import listar_responsaveis
        from comandos.farms.botoes import formatar
        responsaveis = '\n'.join(f'**{cargo.title()}:** '+(', '.join(f'<@{r["usuario_id"]}>' for r in listar_responsaveis(fid,cargo)) or 'Nenhum') for cargo in ('proprietario','gerente'))
        bloco=bloco_view(self,'CRIPTO | Minha farm',texto(i,fid)+f'\n**Status:** {STATUS.get(status_visual_farm(f),f["status"])}\n**Diária:** {formatar(f["preco_aluguel"])} Sonecas\n'+responsaveis)
        linha=discord.ui.ActionRow()
        for label,callback,style in [('Configurar loja',self.loja,discord.ButtonStyle.secondary),('Enviar mapa',self.mapa,discord.ButtonStyle.success),('Visualizar mapa',self.ver,discord.ButtonStyle.secondary),('Remover mapa',self.remover,discord.ButtonStyle.danger)]:
            b=discord.ui.Button(label=label,style=style)
            b.callback=callback
            linha.add_item(b)
        bloco.add_item(linha)
        linha=discord.ui.ActionRow()
        if f['canal_id'] and f['mensagem_id']:
            linha.add_item(discord.ui.Button(label='Gerenciar no painel da farm',url=f'https://discord.com/channels/{i.guild.id}/{f["canal_id"]}/{f["mensagem_id"]}'))
        editar=discord.ui.Button(label='Editar farm'); editar.callback=self.editar; linha.add_item(editar)
        disponibilidade=discord.ui.Button(label='Alterar disponibilidade', disabled=status_visual_farm(f) not in ('disponivel','indisponivel')); disponibilidade.callback=self.disponibilidade; linha.add_item(disponibilidade)
        b=discord.ui.Button(label='Responsáveis'); b.callback=self.responsaveis; linha.add_item(b)
        b=discord.ui.Button(label='Voltar'); b.callback=self.voltar; linha.add_item(b)
        bloco.add_item(linha)
        rodape(bloco)
    async def responsaveis(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        await i.response.edit_message(view=ResponsaveisView(i,self.fid))
    async def disponibilidade(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        estado = status_visual_farm(obter_farm(self.fid,i.guild.id))
        if estado not in ('disponivel','indisponivel'):
            return await i.response.send_message('A disponibilidade não pode ser alterada neste estado.',ephemeral=True)
        await i.response.edit_message(view=DisponibilidadeView(self.fid, 'indisponivel' if estado == 'disponivel' else 'disponivel'))
    async def editar(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        await i.response.send_modal(EditarFarmModal(obter_farm(self.fid,i.guild.id)))
    async def loja(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        await i.response.send_modal(LojaModal(self.fid))
    async def mapa(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        chave=(i.guild.id,i.channel_id,i.user.id)
        if chave in PENDENTES: return await i.response.send_message('Já existe um envio em andamento neste canal.',ephemeral=True)
        PENDENTES.add(chave)
        try:
            await i.response.send_message('Envie uma imagem PNG, JPG ou WEBP (até 25 MB) neste canal em até 2 minutos.',ephemeral=True)
            m=await i.client.wait_for('message',timeout=120,check=lambda m: m.guild and (m.guild.id,m.channel.id,m.author.id)==chave and bool(m.attachments))
            a=m.attachments[0]
            if a.size>LIMITE_ENTRADA: raise ValueError('Imagem acima de 25 MB.')
            dados=await a.read()
            dados, ext = await asyncio.to_thread(otimizar_mapa, dados)
            if not autorizado(i,self.fid): raise PermissionError('Permissão removida.')
            salvar(i.guild.id,self.fid,i.user.id,mapa=dados,extensao=ext)
            await i.followup.send('Mapa armazenado com sucesso.',ephemeral=True)
        except asyncio.TimeoutError:
            await i.followup.send('Tempo de envio encerrado.',ephemeral=True)
        except ValueError as erro:
            await i.followup.send(str(erro), ephemeral=True)
        except Exception:
            await i.followup.send('Não foi possível salvar a imagem. O mapa anterior foi preservado.',ephemeral=True)
        finally: PENDENTES.discard(chave)
    async def ver(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        c=obter_loja_farm(i.guild.id,self.fid)
        if not c.get('mapa'): return await i.response.send_message('Nenhum mapa cadastrado.',ephemeral=True)
        await i.response.send_message(file=discord.File(io.BytesIO(c['mapa']),filename=nome_mapa(obter_farm(self.fid,i.guild.id),c['extensao'])),ephemeral=True)
    async def remover(self,i):
        if not autorizado(i,self.fid): return await negar(i)
        salvar(i.guild.id,self.fid,i.user.id,mapa=None,extensao=None)
        await i.response.edit_message(view=FarmView(i,self.fid))
    async def voltar(self,i):
        if not autorizado(i): return await negar(i)
        await i.response.edit_message(view=CentralView(i))


class Central(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.worker = asyncio.create_task(self.processar_permissoes())

    def cog_unload(self):
        self.worker.cancel()

    async def processar_permissoes(self):
        import json
        from sistemas.gestao_responsaveis import pendencias_permissoes, concluir_permissoes
        from sistemas.responsaveis import listar_responsaveis
        from sistemas.gerenciar_permissoes_farm import sincronizar_permissoes_farm
        await self.bot.wait_until_ready()
        while True:
            try:
                for item in pendencias_permissoes():
                    fid, sid, versao = item['farm_id'], item['servidor_id'], item['versao']
                    try:
                        farm = obter_farm(fid, sid)
                        if not farm or farm['excluida_em'] is not None:
                            concluir_permissoes(fid, versao, True)
                            continue
                        guild = self.bot.get_guild(sid)
                        if guild is None: raise RuntimeError('Servidor indisponível')
                        canal = guild.get_channel(farm['canal_id']) or await guild.fetch_channel(farm['canal_id'])
                        if not isinstance(canal, discord.TextChannel): raise RuntimeError('Canal inválido')
                        registros = listar_responsaveis(fid)
                        await asyncio.wait_for(sincronizar_permissoes_farm(canal, [r['usuario_id'] for r in registros if r['cargo']=='proprietario'], [r['usuario_id'] for r in registros if r['cargo']=='gerente'], anteriores=json.loads(item['anteriores'])), timeout=30)
                        concluir_permissoes(fid, versao, True)
                    except Exception as erro:
                        print(f'CRIPTO | Permissões farm {fid}: {erro!r}')
                        concluir_permissoes(fid, versao, False)
            except Exception as erro:
                print(f'CRIPTO | Fila de permissões: {erro!r}')
            await asyncio.sleep(10)

    @app_commands.command(name='central',description='Gerencie suas farms, lojas e mapas.')
    @app_commands.guild_only()
    async def central(self,i:discord.Interaction):
        if not autorizado(i): return await negar(i)
        await i.response.send_message(view=CentralView(i),ephemeral=True)


async def setup(bot):
    iniciar_lojas_farms()
    await bot.add_cog(Central(bot))
