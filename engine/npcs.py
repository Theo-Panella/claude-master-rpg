"""NPCs: mostrar, listar, criar, gerar a partir de moldes, alterar estado; inventário e loja."""
import copy

from . import calendar_ as cal
from . import dice, quirks, rules, social, world
from .state import GameError, data, locations, npc_templates, suggest, table

TIER_ATTR = {"civil": 1, "estudante": 2, "pro": 3, "elite": 4, "calamidade": 5}


def show(save, nid, gm=True):
    from .character import sheet
    L = sheet(save, nid, gm=gm)
    ent = save.get(nid, materialize=False)
    loc = world.where(save, nid)
    L.append(f"📍 Agora: {locations().get(loc, {}).get('nome', loc) if loc else 'desconhecido / sem rotina'}")
    if nid in save.relations or nid in npc_templates() or nid in save.npcs:
        try:
            L += social.rel_show(save, nid)
        except GameError:
            pass
    return L


def list_(save, filtro=None):
    L = ["👥 NPCs (✱ = estado alterado neste save):"]
    allids = {**{k: v for k, v in npc_templates().items()}, **save.npcs}
    for nid, n in sorted(allids.items(), key=lambda kv: (kv[1].get("grupo", "zz"), kv[0])):
        if filtro and filtro not in (n.get("grupo", "") + nid + n.get("nome", "")).lower():
            continue
        tag = "molde" if n.get("generico") else n.get("grupo", "")
        L.append(f"   {'✱' if nid in save.npcs else ' '} {nid:<22} {n.get('nome', ''):<30} [{tag}] tier {n.get('tier', '?')} "
                 f"nv {n.get('nivel', '?')}{' — ' + n['status'] if n.get('status') not in (None, 'ativo') else ''}")
    return L


def create(save, nid, nome, tier="civil", nivel=1, papel="", attrs=None, quirk_nome=None, quirk_desc=None, efeitos=None,
           personalidade="", objetivos="", local=None, grupo="original"):
    if nid in save.npcs or nid in npc_templates():
        raise GameError(f"Já existe NPC com id '{nid}'.")
    if tier not in rules.TIERS:
        raise GameError(f"Tier inválido. Use: {', '.join(rules.TIERS)}")
    base = TIER_ATTR[tier]
    at = {a: base - (1 if a in ("INT", "PRE") and tier == "civil" else 0) for a in rules.ATTRS}
    for kv in (attrs or "").split(","):
        if "=" in kv:
            k, v = kv.split("=")
            at[rules.norm_attr(k.strip())] = int(v)
    q = None
    if quirk_nome:
        effs = []
        for kv in (efeitos or "utilidade=1").split(","):
            k, v = kv.split("=")
            if k.strip() not in quirks.EFFECTS:
                raise GameError(f"Efeito inválido '{k}'.")
            effs.append({"tipo": k.strip(), "rank": int(v)})
        q = {"nome": quirk_nome, "tipo": "emissor", "descricao": quirk_desc or "", "efeitos": effs, "drawbacks": [],
             "maestria": max(1, nivel // 2)}
    n = {"id": nid, "nome": nome, "papel": papel, "tier": tier, "nivel": nivel, "atributos": at, "pericias": {},
         "quirk": q, "personalidade": personalidade, "objetivos": objetivos, "grupo": grupo, "criado_em": save.world["data"]}
    if local:
        n["local_override"] = {"local": local, "ate": None}
    rules.refresh(n, full=True)
    save.npcs[nid] = n
    return [f"🧍 NPC criado: {nome} ({nid}) — {papel or grupo}, tier {tier}, nível {nivel}. Agora é canon deste save."]


def create_from(save, sheet):
    nid = sheet.get("id")
    if not nid or not sheet.get("nome"):
        raise GameError("JSON do NPC precisa de 'id' e 'nome'.")
    if nid in save.npcs or nid in npc_templates():
        raise GameError(f"Já existe NPC com id '{nid}'.")
    sheet.setdefault("tier", "civil")
    sheet.setdefault("atributos", {a: TIER_ATTR[sheet["tier"]] for a in rules.ATTRS})
    sheet.setdefault("grupo", "original")
    rules.refresh(sheet, full=True)
    save.npcs[nid] = sheet
    return [f"🧍 NPC criado: {sheet['nome']} ({nid}). Agora é canon deste save."]


def gen(save, molde, nome=None):
    tpl = npc_templates().get(molde)
    if not tpl or not tpl.get("generico"):
        raise GameError(f"Molde genérico desconhecido '{molde}'." + suggest(molde, [k for k, v in npc_templates().items() if v.get("generico")]))
    names = table("nomes")
    if not nome:
        nome = f"{dice.pick([{'v': s} for s in names['sobrenomes']])['v']} {dice.pick([{'v': s} for s in names['nomes']])['v']}"
    nid = f"{molde}_{nome.split()[0].lower()}"
    k = 2
    while nid in save.npcs:
        nid = f"{molde}_{nome.split()[0].lower()}{k}"
        k += 1
    n = copy.deepcopy(tpl)
    n.pop("generico")
    n.update({"id": nid, "nome": nome, "grupo": "gerado", "molde": molde, "criado_em": save.world["data"]})
    rules.refresh(n, full=True)
    save.npcs[nid] = n
    return [f"🧍 NPC gerado: {nome} ({nid}) a partir do molde '{molde}'. Persistente neste save."]


SETTABLE = {"status": ("ativo", "nocauteado", "morto", "preso", "desaparecido", "hospitalizado"), "local": None, "nota": None,
            "alias": None, "tier": tuple(rules.TIERS)}


def set_(save, nid, campo, valor, ate=None):
    if campo not in SETTABLE:
        raise GameError(f"Campo não alterável por aqui. Use: {', '.join(SETTABLE)}")
    if SETTABLE[campo] and valor not in SETTABLE[campo]:
        raise GameError(f"Valor inválido. Use: {', '.join(SETTABLE[campo])}")
    ent = save.get(nid)
    if campo == "local":
        if valor not in locations():
            raise GameError(f"Local desconhecido." + suggest(valor, locations()))
        ent["local_override"] = {"local": valor, "ate": ate}
    elif campo == "nota":
        ent.setdefault("notas_save", []).append({"data": save.world["data"], "txt": valor})
    else:
        ent[campo] = valor
        if campo == "tier":
            rules.refresh(ent)
    save.log_roll(f"npc set {nid} {campo}={valor}")
    return [f"✏ {ent.get('nome')}: {campo} = {valor}" + (f" até {ate}" if ate else "")]


# --------------------------------------------------------------- inventário
def items_db():
    return {i["id"]: i for i in data("items")}


def inv_add(save, iid, qtd=1, who="player"):
    db = items_db()
    if iid not in db:
        raise GameError(f"Item desconhecido '{iid}'." + suggest(iid, db))
    ent = save.get(who)
    for i in ent.setdefault("inventario", []):
        if i["id"] == iid:
            i["qtd"] = i.get("qtd", 1) + qtd
            break
    else:
        ent["inventario"].append({"id": iid, "qtd": qtd, "equipado": False})
    return [f"🎒 +{qtd} {db[iid]['nome']}"]


def inv_remove(save, iid, qtd=1, who="player"):
    ent = save.get(who)
    for i in ent.get("inventario", []):
        if i["id"] == iid:
            i["qtd"] = i.get("qtd", 1) - qtd
            if i["qtd"] <= 0:
                ent["inventario"].remove(i)
            return [f"🎒 -{qtd} {items_db().get(iid, {}).get('nome', iid)}"]
    raise GameError(f"Não possui '{iid}'.")


def inv_equip(save, iid, on=True):
    p = save.player
    for i in p.get("inventario", []):
        if i["id"] == iid:
            if items_db()[iid].get("tipo") not in ("equipamento", "arma", "suporte"):
                raise GameError("Item não é equipável.")
            i["equipado"] = on
            rules.refresh(p)
            return [f"🎽 {'Equipou' if on else 'Desequipou'} {items_db()[iid]['nome']}"]
    raise GameError(f"Não possui '{iid}'.")


def inv_use(save, iid, target="player"):
    db = items_db()
    p = save.player
    if not any(i["id"] == iid for i in p.get("inventario", [])):
        raise GameError(f"Não possui '{iid}'.")
    it = db[iid]
    ef = it.get("uso")
    if not ef:
        raise GameError(f"{it['nome']} não é consumível.")
    lines = [f"🧪 Usa {it['nome']} em {save.get(target).get('nome')}"]
    tgt = save.get(target)
    if ef.get("cura"):
        lines += quirks.heal(save, target, dice.roll(ef["cura"])["total"], it["nome"])
    if ef.get("estamina"):
        r = dice.roll(ef["estamina"])["total"]
        tgt["estamina"]["atual"] = min(tgt["estamina"]["max"], tgt["estamina"]["atual"] + r)
        lines.append(f"   +{r} estamina")
    if ef.get("fadiga") and target == "player":
        v = p.setdefault("vida", {})
        v["fadiga"] = max(0, min(100, v.get("fadiga", 0) + ef["fadiga"]))
        lines.append(f"   fadiga {ef['fadiga']:+d}")
    if ef.get("remove_cond"):
        if rules.remove_condition(tgt, ef["remove_cond"]):
            lines.append(f"   remove {ef['remove_cond']}")
    lines += inv_remove(save, iid, 1)
    return lines


def shop(save):
    loc = locations().get(save.world.get("local"), {})
    tags = set(loc.get("tags", []))
    L = [f"🏪 À venda em {loc.get('nome', '?')}:"]
    for it in data("items"):
        if tags & set(it.get("loja", [])):
            L.append(f"   {it['id']:<22} {it['nome']:<30} {it['preco']:>7}¥  {it.get('descricao', '')}")
    if len(L) == 1:
        L.append("   (nada à venda aqui)")
    return L


def buy(save, iid, qtd=1):
    db = items_db()
    if iid not in db:
        raise GameError(f"Item desconhecido '{iid}'." + suggest(iid, db))
    loc = locations().get(save.world.get("local"), {})
    if not set(loc.get("tags", [])) & set(db[iid].get("loja", [])):
        raise GameError(f"{db[iid]['nome']} não é vendido aqui.")
    cost = db[iid]["preco"] * qtd
    p = save.player
    if p.get("ienes", 0) < cost:
        raise GameError(f"Custa {cost}¥, você tem {p.get('ienes', 0)}¥.")
    p["ienes"] -= cost
    return [f"💴 -{cost}¥"] + inv_add(save, iid, qtd)
