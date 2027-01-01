#!/usr/bin/env python3
"""Gera a wiki estática do Abyssal Covenant lendo os .asset do Unity.

Uso:  python build_wiki.py [pasta-do-repo-do-jogo]   (saída em site/)
Abrir: site/index.html  (não precisa de servidor)

Lê Assets/_Project/Data/**/*.asset + Resources/RunContentCatalog.asset.
Imagens: resolve o GUID do sprite -> .png e converte para webp reduzido.
"""
import hashlib, html, json, os, re, shutil, sys
from collections import defaultdict
from pathlib import Path

import yaml
from PIL import Image

HERE = Path(__file__).resolve().parent
# Pasta do jogo: 1º argumento, variável ABYSSAL_REPO ou ../abyssal-covenant
GAME = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ABYSSAL_REPO", HERE.parent / "abyssal-covenant"))
ASSETS = GAME / "Assets"
DATA = ASSETS / "_Project" / "Data"
OUT = HERE / "site"
if not DATA.exists():
    sys.exit(f"Não achei os dados do jogo em {DATA}. Passe o caminho do repo: python build_wiki.py <pasta>")
IMG = OUT / "img"
IMG.mkdir(parents=True, exist_ok=True)
MAXW = 640

# ---------------------------------------------------------------- enums
CARD_TYPE = ["Ataque", "Habilidade", "Poder", "Estado", "Maldição"]
RARITY = ["Inicial", "Comum", "Incomum", "Rara", "Especial", "Maldição"]
TARGET = ["Nenhum", "Si mesmo", "Um inimigo", "Todos os inimigos", "Inimigo aleatório"]
TIER = ["Comum", "Elite", "Chefe"]
INTENT = ["Ataque", "Defesa", "Reforço", "Enfraquecer", "Ataque + Defesa", "Ataque + Debuff", "Desconhecida"]
RELIC_RARITY = ["Inicial", "Comum", "Incomum", "Rara", "Chefe", "Loja", "Evento"]
POTION_RARITY = ["Comum", "Incomum", "Rara"]
POTION_CTX = ["—", "Mapa e combate", "Só combate", "Só mapa"]

STATUS = {  # id -> (nome, debuff, decai, descrição curta)
    0: ("Força", 0, 0, "Aumenta o dano de ataques. Pode ser negativa."),
    1: ("Destreza", 0, 0, "Aumenta a Proteção ganha. Pode ser negativa."),
    2: ("Vulnerável", 1, 1, "Recebe mais dano de ataques; diminui 1 por turno."),
    3: ("Fraqueza", 1, 1, "Causa menos dano com ataques; diminui 1 por turno."),
    4: ("Fragilidade", 1, 1, "Ganha menos Proteção; diminui 1 por turno."),
    5: ("Sangramento", 1, 1, "Perde vida no fim do turno; diminui 1 por turno."),
    6: ("Espinhos", 0, 0, "Devolve dano a quem o atacar."),
    7: ("Placa", 0, 0, "Defesa que se mantém entre turnos."),
    8: ("Frenesi", 0, 0, "Poder de sangue do Sanguinário."),
    9: ("Fratura", 1, 0, "Mecânica do Carrasco: o alvo fica mais frágil a golpes pesados."),
    10: ("Sentença", 1, 1, "Mecânica do Carrasco: marca o alvo para execução."),
    11: ("Ímpeto", 0, 0, "Mecânica do Carrasco: embalo acumulado por ataques."),
    12: ("Aparo", 0, 0, "Mecânica do Carrasco: desvia o próximo golpe."),
    13: ("Postura do Carrasco", 0, 0, "Poder do Carrasco."),
    14: ("Fúria Metódica", 0, 0, "Poder do Carrasco."),
    15: ("Hemorragia", 1, 0, "Mecânica do Sanguinário: ferida aberta que cresce."),
    16: ("Sangue", 0, 0, "Essência Rubra do Sanguinário, gasta em cartas de sangue."),
    17: ("Contrato de Agonia", 0, 0, "Poder do Sanguinário."),
    18: ("Sangue em Movimento", 0, 0, "Poder do Sanguinário."),
    19: ("Liturgia Vermelha", 0, 1, "Poder temporário do Sanguinário."),
    20: ("Dissonância", 1, 0, "Mecânica do Extraterrestre."),
    21: ("Insight", 0, 0, "Mecânica do Extraterrestre."),
    22: ("Interferência", 1, 0, "Mecânica do Extraterrestre."),
    23: ("Previsão", 1, 0, "Mecânica do Extraterrestre."),
    24: ("Realidade Deslocada", 0, 1, "Poder temporário do Extraterrestre."),
    25: ("Poderes ativos", 0, 0, "Conta quantos Poderes estão em jogo."),
    26: ("Queimadura", 1, 0, "Dano de fogo contínuo; base das reações da Elementalista."),
    27: ("Marca de Fogo", 0, 0, "Marca elemental. Misturar marcas causa reações."),
    28: ("Marca de Água", 0, 0, "Marca elemental. Misturar marcas causa reações."),
    29: ("Marca de Vento", 0, 0, "Marca elemental. Misturar marcas causa reações."),
    30: ("Marca de Terra", 0, 0, "Marca elemental. Misturar marcas causa reações."),
    31: ("Foco", 0, 0, "Cresce ao insistir em um só elemento."),
    32: ("Encarnação do Fogo", 0, 0, "Poder da Elementalista."),
    33: ("Reação em Cadeia", 0, 0, "Poder da Elementalista."),
    34: ("Encarnação da Água", 0, 0, "Poder da Elementalista."),
    35: ("Encarnação do Vento", 0, 0, "Poder da Elementalista."),
    36: ("Encarnação da Terra", 0, 0, "Poder da Elementalista."),
    37: ("Missão do Fogo", 0, 0, "Missão da Elementalista."),
    38: ("Missão da Água", 0, 0, "Missão da Elementalista."),
    39: ("Missão do Vento", 0, 0, "Missão da Elementalista."),
    40: ("Missão da Terra", 0, 0, "Missão da Elementalista."),
    41: ("Papagaio", 0, 0, "Estágio do papagaio do Pirata."),
    43: ("Dívida", 0, 0, "Mecânica do Pirata."),
}

# Textos copiados do tooltip do jogo (CombatHudInspection.cs) e ícones (CombatUiTheme.cs)
REAL = {
 0:"Soma este valor ao dano de cada ataque.",
 1:"Soma este valor à Proteção que suas cartas dão.",
 2:"Recebe 50% a mais de dano de ataque.",
 3:"Causa 25% a menos de dano de ataque.",
 4:"Ganha 25% a menos de Proteção.",
 5:"No início do turno, perde este valor de vida, mesmo com Proteção.",
 6:"Quem atacar toma este valor de dano.",
 7:"Dá este valor de Proteção no fim de cada turno.",
 8:"Ganha este valor de Força sempre que um ataque tira vida.",
 9:"Cada ponto soma 1 de dano aos ataques do Carrasco contra este alvo. Algumas cartas gastam a Fratura para bater mais forte.",
 10:"Marca o alvo. Com pouca vida, ele toma dano extra de algumas cartas do Carrasco.",
 11:"Cada ataque do Carrasco enche 1. Quando enche, o próximo ataque gasta tudo e causa dano a mais.",
 12:"O próximo ataque inimigo perde até este valor de dano, e quem atacou leva esse dano de volta. Some no início do seu turno.",
 13:"O primeiro ataque de cada turno causa dano extra igual à Fratura do alvo.",
 14:"Quando o Ímpeto enche, o golpe causa 4 de dano a mais por ponto.",
 15:"Marca que as cartas do Sanguinário gastam para causar mais dano e gerar Sangue.",
 16:"Paga o custo vermelho das cartas. Você ganha ao perder PV com cartas e ao consumir Hemorragia. Fica guardado entre turnos e zera no fim da luta.",
 17:"No início do seu turno, perde 2 PV e ganha 2 de Sangue por ponto. Nunca deixa você com menos de 1 PV.",
 18:"Na primeira vez em cada turno que consome Hemorragia, compra 1 carta por ponto.",
 19:"Sacrifícios custam 1 PV a menos por ponto, no mínimo 1.",
 20:"Marcas do Extraterrestre. Com 3, o próximo ataque do alvo causa 25% menos dano. Com 6 vem o Colapso: 12 de dano que ignora Proteção, e as marcas zeram. O que passar de 6 fica no inimigo.",
 21:"Recurso do Extraterrestre, até 6. Algumas cartas gastam Insight.",
 22:"O próximo ataque deste inimigo causa 25% menos dano.",
 23:"Cada golpe do próximo ataque deste inimigo causa menos dano.",
 24:"Os efeitos ruins que você aplica nos inimigos valem em dobro.",
 26:"No início do turno, perde este valor de vida, mesmo com Proteção. Depois a Queimadura cai pela metade.",
 31:"Sobe 1 a cada carta seguida do mesmo elemento. Outro elemento volta para 1. Cada ponto acima do primeiro soma 1 ao dano, à Proteção e à Queimadura da carta.",
 33:"A primeira reação de cada turno acontece duas vezes.",
 43:"No começo do turno, a Dívida sai da sua energia. Cada ponto que faltar custa vida e descarta 1 carta da mão.",
}
ICON = {0:"Forca",1:"Destreza",2:"Vulneravel",3:"Fraqueza",4:"Fragil",5:"Sangramento",6:"Espinhos",7:"Fortificado",8:"Frenesi_de_Sangue",
 9:"Fratura",10:"Sentenca",11:"Impeto",12:"Aparo",13:"Postura_do_Carrasco",14:"Furia_Metodica",15:"Hemorragia",18:"Sangue_em_Movimento",
 20:"Dissonancia",21:"Insight",22:"Interferencia",23:"Previsao",24:"Realidade_Deslocada",25:"Poderes_Ativos",26:"Queimadura",
 27:"Marca_de_Fogo",28:"Marca_de_Agua",29:"Marca_de_Vento",30:"Marca_de_Terra",31:"Foco",32:"Encarnacao_do_Fogo",33:"Reacao_em_Cadeia",41:"Papagaio"}
for _k,_v in REAL.items():
    _n=STATUS[_k]; STATUS[_k]=(_n[0],_n[1],_n[2],_v)


def status_name(i):
    return STATUS.get(int(i), (f"Status {i}",))[0]


# ---------------------------------------------------------------- loading
def load_asset(path):
    txt = path.read_text(encoding="utf-8", errors="replace")
    lines = [l for l in txt.splitlines() if not l.startswith(("%YAML", "%TAG", "--- "))]
    try:
        doc = yaml.safe_load("\n".join(lines))
    except Exception as e:  # noqa
        return None
    if not isinstance(doc, dict) or "MonoBehaviour" not in doc:
        return None
    d = doc["MonoBehaviour"]
    refs = {}
    for r in (d.get("references") or {}).get("RefIds") or []:
        refs[r.get("rid")] = r
    d["_refs"] = refs
    return d


print("Indexando GUIDs…")
GUID_ASSET = {}   # guid -> .asset path
GUID_IMG = {}     # guid -> png path
IMG_BY_NAME = defaultdict(list)
for meta in ASSETS.rglob("*.meta"):
    n = meta.name
    if not (n.endswith(".asset.meta") or n.endswith(".png.meta")):
        continue
    m = re.search(r"^guid: ([0-9a-f]{32})", meta.read_text(errors="replace"), re.M)
    if not m:
        continue
    p = meta.with_suffix("")
    if n.endswith(".asset.meta"):
        GUID_ASSET[m.group(1)] = p
    else:
        GUID_IMG[m.group(1)] = p
        IMG_BY_NAME[p.stem].append(p)

_cache = {}


def asset_by_guid(g):
    if g not in GUID_ASSET:
        return None
    p = GUID_ASSET[g]
    if p not in _cache:
        _cache[p] = load_asset(p)
    return _cache[p]


def ref_guid(v):
    if isinstance(v, dict) and v.get("guid"):
        return v["guid"]
    return None


_img_done = {}


def image(png):
    """Converte para webp reduzido; devolve caminho relativo à raiz do site."""
    if png is None or not Path(png).exists():
        return None
    png = Path(png)
    if png in _img_done:
        return _img_done[png]
    h = hashlib.md5(str(png.relative_to(ASSETS)).encode()).hexdigest()[:10]
    name = f"{re.sub(r'[^A-Za-z0-9_]', '', png.stem)[:40]}_{h}.webp"
    dst = IMG / name
    try:
        if not dst.exists():
            im = Image.open(png).convert("RGBA")
            if im.width > MAXW:
                im = im.resize((MAXW, round(im.height * MAXW / im.width)), Image.LANCZOS)
            im.save(dst, "WEBP", quality=82)
        _img_done[png] = f"img/{name}"
    except Exception as e:  # noqa
        print("  img falhou", png.name, e)
        _img_done[png] = None
    return _img_done[png]


def img_from_ref(v):
    g = ref_guid(v)
    return image(GUID_IMG.get(g)) if g else None


def img_by_names(*names):
    for n in names:
        if n in IMG_BY_NAME:
            # prefere o PNG mais "completo" (maior)
            cands = sorted(IMG_BY_NAME[n], key=lambda p: p.stat().st_size, reverse=True)
            return image(cands[0])
    return None


# ---------------------------------------------------------------- effects
_seen = set()


def describe_effect(rid, refs, depth=0):
    r = refs.get(rid)
    if not r:
        return None
    cls = r["type"]["class"]
    d = r.get("data") or {}
    if cls == "DealDamageEffect":
        return f"Causa {d.get('baseDamage')} de dano"
    if cls == "GainBlockEffect":
        return f"Ganha {d.get('baseBlock')} de Proteção"
    if cls == "ApplyStatusEffect":
        _seen.add(int(d.get("statusType", -1)))
        alvo = "em si" if d.get("applyToSelf") else "no alvo"
        return f"Aplica {d.get('stacks')} de {status_name(d.get('statusType', -1))} {alvo}"
    if cls == "RepeatEffect":
        inner = [describe_effect(x["rid"], refs, depth + 1) for x in d.get("nestedEffects") or []]
        inner = [i for i in inner if i]
        return f"{d.get('repeatCount')}× ({'; '.join(inner)})"
    if cls == "SummonEnemyEffect":
        a = asset_by_guid(ref_guid(d.get("enemyToSummon")) or "")
        extra = " (só se estiver sozinho)" if d.get("onlyWhenAlone") else ""
        hp = f", com {d.get('hpOverride')} de vida" if d.get("hpOverride") else ""
        return f"Invoca {d.get('count', 1)}× {a.get('enemyName') if a else 'um aliado'}{hp}, máx. {d.get('maxAliveEnemies')} inimigos vivos{extra}"
    if cls == "ModifyHpEffect":
        v = d.get("hpDelta", 0)
        return f"{'Recupera' if v > 0 else 'Perde'} {abs(v)} de vida" + (" (em si)" if d.get("applyToSelf") else "")
    if cls == "AddCardToPileEffect":
        a = asset_by_guid(ref_guid(d.get("cardToAdd")) or "")
        pile = ["no baralho de compra", "na mão", "no descarte", "no exílio"][min(int(d.get("targetPile", 2)), 3)]
        return f"Adiciona {d.get('count', 1)}× {a.get('title') if a else 'uma carta'} {pile} do jogador"
    if cls == "LifestealDamageEffect":
        return f"Causa {d.get('baseDamage')} de dano e cura {d.get('lifestealPercent')}% do dano causado"
    if cls == "TaxCardTypeEffect":
        return f"Cartas de {CARD_TYPE[min(int(d.get('cardType', 0)), 4)]} custam +{d.get('extraCost')} de Energia"
    if cls == "HealEffect":
        return f"Cura {d.get('amount', d.get('healAmount', ''))}"
    words = re.sub(r"(?<!^)(?=[A-Z])", " ", cls.replace("Effect", "")).strip()
    nums = [f"{k}={v}" for k, v in d.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return words + (f" ({', '.join(nums[:3])})" if nums else "")


ENEMY_SRC = ASSETS / "_Project" / "Scripts" / "Enemies"


def rule(file, name, default):
    """Número de uma constante das regras dos chefes (CarapaceRules, CisternRules, ...). Usa o padrão se o código mudar de forma."""
    try:
        t = (ENEMY_SRC / file).read_text(encoding="utf-8", errors="replace")
        return int(re.search(r"\b" + name + r"\s*=\s*(-?\d+)\s*;", t)[1])
    except Exception:  # noqa
        print(f"  aviso: não li {name} em {file}; usando {default}")
        return default


def describe_trait(rid, refs, moves=None):
    """Traço/condição do inimigo -> (nome, texto em português). Números vêm do asset."""
    r = refs.get(rid)
    if not r:
        return None
    c = r["type"]["class"]
    d = r.get("data") or {}
    name = d.get("traitName") or c
    g = d.get
    if c == "StartCombatBuffTrait":
        parts = []
        if g("startingBlock"):
            parts.append(f"{g('startingBlock')} de Proteção")
        if g("applyStatus") and g("statusStacks"):
            parts.append(f"{g('statusStacks')} de {status_name(g('statusType', -1))}")
        t = "Começa o combate com " + (" e ".join(parts) if parts else "um bônus") + "."
    elif c == "FirstHitDamageReductionTrait":
        t = f"O primeiro golpe que recebe em cada turno causa {g('flatReduction')} a menos de dano."
    elif c == "UntouchedResonanceTrait":
        gain = []
        if g("blockAmount"):
            gain.append(f"{g('blockAmount')} de Proteção")
        if g("strengthAmount"):
            gain.append(f"{g('strengthAmount')} de Força")
        t = (f"A partir do turno {g('minimumTurnNumber', 2)}, se não tomou dano desde o turno anterior, ganha "
             + (" e ".join(gain) or "um bônus") + " no início do turno.")
    elif c == "HpThresholdPhaseTrait":
        gain = []
        if g("cleanseDebuffs"):
            gain.append("remove todos os debuffs")
        if g("blockGain"):
            gain.append(f"ganha {g('blockGain')} de Proteção")
        if g("strengthGain"):
            gain.append(f"ganha {g('strengthGain')} de Força")
        t = f"Fase 2: ao chegar a {g('hpPercentThreshold')}% da vida (uma vez), " + ", ".join(gain) + "."
    elif c == "OnDeathEffectTrait":
        fx = [describe_effect(x["rid"], refs) for x in g("effects") or []]
        t = "Ao morrer: " + "; ".join(f for f in fx if f) + " (nos jogadores)."
    elif c == "HiveLinkTrait":
        t = (f"Com outro aliado vivo, recebe {g('damageReductionPercent')}% menos dano de ataque. "
             f"Quando um aliado morre, perde {g('recoilDamageOnAllyDeath')} de vida.")
    elif c == "SeasonalShiftTrait":
        n = g("turnsPerStance", 2)
        t = (f"Alterna de postura a cada {n} turnos. Caça: ganha {g('huntStrength')} de Força por turno. "
             f"Casca: ganha {g('barkBlock')} de Proteção, {g('barkThorns')} de Espinhos e cura {g('barkHeal')} por turno.")
    elif c == "ChargeInterruptTrait":
        nm = {m.get("moveId"): m.get("moveName") for m in moves or []}
        t = (f"O golpe carregado ({nm.get(g('chargedMoveId'), g('chargedMoveId'))}) é interrompido se perder {g('hpToInterrupt')} de vida ou mais "
             f"no mesmo turno dos jogadores; aí ele troca para {nm.get(g('fallbackMoveId'), g('fallbackMoveId'))}.")
    elif c == "CarapaceWaterTrait":
        lim = rule("CarapaceTraits.cs", "LimitPerPlayer", 20)
        fury = rule("CarapaceTraits.cs", "FuryPerSpill", 3)
        cor = rule("CarapaceTraits.cs", "Corrosion", 3)
        mx = rule("CarapaceTraits.cs", "MaxSpills", 3)
        sip = asset_by_guid(ref_guid(g("sip")) or "")
        sip_t = f" {sip.get('title')}: {clean_text(sip.get('description'))}" if sip else ""
        t = (f"Limite de {lim} de dano por jogador em cada turno. Passou do limite, ela derrama água (no máximo uma vez por turno): "
             f"ganha +{fury} de Força até o fim da luta e cada jogador recebe um Gole.{sip_t} "
             f"No {mx}º derramamento ela seca e muda para a forma furiosa, que alterna dois golpes. "
             f"Enquanto ela vive, cada jogador perde {cor} de vida no fim do turno dela (a Proteção não segura). "
             "Ela não morre antes de os jogadores enfrentarem um turno dela seca: o dano para em 1 de vida, e um golpe que a mataria seca tudo de uma vez.")
    elif c == "CisternRiteTrait":
        rc = rule("CisternTraits.cs", "RiteCharge", 9)
        pp = rule("CisternTraits.cs", "ProtectionPercentPerReservoir", 15)
        heal = rule("CisternTraits.cs", "RiteHealPerCharge", 5)
        sc = rule("CisternTraits.cs", "SacrificeCharge", 3)
        hpp = rule("CisternTraits.cs", "SacrificeHpPercent", 50)
        ds = rule("CisternTraits.cs", "DesperateStrength", 2)
        dv = rule("CisternTraits.cs", "DesperateVulnerableTurns", 2)
        t = (f"Carga do Rito: no começo do turno dela, cada Reservatório ativo (vivo e não drenado) dá +1 de Carga. Quando a Carga chegaria a {rc}, "
             f"ela anuncia o Rito da Maré um turno antes: o Rito causa dano em vários golpes, cura {heal} de vida por Carga gasta e zera a Carga. "
             f"Quebrar um Reservatório pode adiar o Rito. Cada Reservatório ativo faz ela receber {pp}% menos dano de ataque. "
             f"Sacrifício: com {hpp}% da vida ou menos (uma vez), ela marca o Reservatório de mais vida e, no turno seguinte, o absorve num golpe forte e ganha {sc} de Carga; "
             "quebrar o marcado antes cancela. "
             f"Ruptura: sem Reservatórios ativos, ela fica desesperada (+{ds} de Força, Vulnerável por {dv} turnos) e alterna a rajada com os golpes comuns. "
             "Se ela morre, os Reservatórios se rompem e a luta acaba.")
    elif c == "CisternReservoirTrait":
        t = ("Ligado à Matriarca: enquanto ativo, dá +1 de Carga do Rito a ela por turno e ela recebe menos dano. "
             "Quando absorvido (drenado), fica no lugar sem agir e deixa de dar Carga e proteção.")
    elif c == "LanternNightTrait":
        hp = rule("ForestBossTraits.cs", "HpPerThread", 4)
        t = ("Alterna Dia e Noite, começando no Dia. No Dia a intenção é visível; na Noite fica escondida. Cada lado segue a própria ordem fixa de 3 golpes e volta ao começo. "
             "Abaixo de 50% da vida, os golpes da Noite ficam mais fortes. O painel guarda as noites já vistas, em ordem.")
    elif c == "PuppeteerThreadTrait":
        hp = rule("ForestBossTraits.cs", "HpPerThread", 4)
        sp = rule("ForestBossTraits.cs", "StrengthPerThread", 1)
        cap = rule("ForestBossTraits.cs", "StrengthCap", 4)
        t = (f"Fio: depois da compra, amarra 1 carta da mão que o dono possa pagar (nunca Maldição nem Status). Se a carta é jogada, faz o efeito normal e o dono perde {hp} de vida (a Proteção não segura). "
             f"Se sobrar até o fim do turno, o Titereiro ganha +{sp} de Força, até +{cap} no total. "
             "Abaixo de 50% da vida amarra 2 cartas por turno. No co-op, cada jogador tem o próprio fio.")
    else:
        t = ""
    return name, t


def describe_effects(lst, refs):
    out = [describe_effect(x["rid"], refs) for x in lst or [] if isinstance(x, dict)]
    return [o for o in out if o]


def clean_text(s):
    if s is None:
        return ""
    s = re.sub(r"\{[a-z]?(\d+)\}", r"\1", str(s))
    return s.replace("\n", " ").strip()


# ---------------------------------------------------------------- dificuldade (lida de DifficultyRules.cs)
def load_difficulty():
    """Regras de dificuldade: nomes/regras de DifficultyRules.cs e percentuais de economia.json (se existir)."""
    f = ASSETS / "_Project" / "Scripts" / "Progression" / "DifficultyRules.cs"
    txt = f.read_text(encoding="utf-8", errors="replace")
    lv = re.findall(r'\("([^"]+)",\s*"([^"]+)"\)', txt.split("Levels =")[1].split("};")[0])
    eco = {"ascensao.a8_vida_inimigo_pct": 110, "ascensao.a9_dano_inimigo_pct": 110,
           "inimigos.vida_pct": 100, "inimigos.dano_pct": 100}
    ej = ASSETS / "_Project" / "Resources" / "Economy" / "economia.json"
    if ej.exists():
        eco.update(json.loads(ej.read_text(encoding="utf-8")))
    return [list(x) for x in lv], eco


def enemy_pct(kind, lvl):
    """Mesma conta de DifficultyRules.EnemyHpPercent / EnemyDamagePercent."""
    asc = ECO["ascensao.a8_vida_inimigo_pct"] if kind == "vida" else ECO["ascensao.a9_dano_inimigo_pct"]
    base = asc if lvl >= (8 if kind == "vida" else 9) else 100
    n = ECO.get(f"inimigos.{kind}_pct.n{lvl}", 0)
    knob = n if n > 0 else ECO[f"inimigos.{kind}_pct"]
    return base * knob // 100


try:
    LEVELS, ECO = load_difficulty()
    if len(LEVELS) > 9:  # texto de A8 e A9 acompanha o economia.json, como no jogo
        LEVELS[8][1] = f"Todos os inimigos têm {ECO['ascensao.a8_vida_inimigo_pct'] - 100}% mais vida."
        LEVELS[9][1] = f"Todos os ataques inimigos causam {ECO['ascensao.a9_dano_inimigo_pct'] - 100}% mais dano."
except Exception as ex:  # noqa
    print("  aviso: não li as regras de dificuldade:", ex)
    LEVELS, ECO = [], {}


def load_coop():
    """Números do co-op, lidos de CoopRules (CombatEngine.Seats.cs)."""
    cfg = dict(hp=[100, 100, 100, 105, 110, 115], dmg=[100, 100, 100, 110, 115, 125], a1=110, a2=120, boss=130, max=5)
    f = ASSETS / "_Project" / "Scripts" / "Combat" / "CombatEngine.Seats.cs"
    try:
        t = f.read_text(encoding="utf-8", errors="replace")
        arr = lambda n: [int(x) for x in re.search(n + r"\s*=\s*\{([^}]*)\}", t)[1].split(",")]
        cfg["hp"], cfg["dmg"] = arr("GroupHp"), arr("GroupDamage")
        m = re.search(r"players \* \(act <= 1 \? (\d+) : act >= 3 && isBoss \? (\d+) : (\d+)\)", t)
        cfg["a1"], cfg["boss"], cfg["a2"] = int(m[1]), int(m[2]), int(m[3])
        cfg["max"] = int(re.search(r"MaxPlayers = (\d+)", t)[1])
    except Exception as ex:  # noqa
        print("  aviso: não li CoopRules, usando valores conhecidos:", ex)
        cfg["ok"] = False
    return cfg


COOP = load_coop()


def coop_hp_pct(players, act, boss):
    """CombatEngine.PartyHpPercent (sem botões de luta; valem 100 por padrão)."""
    if players <= 1:
        return 100
    base = players * (COOP["a1"] if act <= 1 else COOP["boss"] if act >= 3 and boss else COOP["a2"])
    return base * COOP["hp"][min(players, COOP["max"])] // 100


def coop_dmg_pct(players):
    return COOP["dmg"][min(max(players, 0), COOP["max"])] if players > 1 else 100


def hp_at(v, lvl, party=100):
    # ApplyDifficulty: PV% = (dificuldade × grupo); soma ceil(PV·(pct-100)/100) ou tira o excesso
    pct = enemy_pct("vida", lvl) * party // 100
    if pct > 100:
        return v + (v * (pct - 100) + 99) // 100
    if pct < 100:
        return v - (v * (100 - pct) + 50) // 100
    return v


def dmg_at(v, lvl, coop=100):
    # ScaleOutgoingDamage: co-op arredonda para cima; Ascensão depois, ao mais próximo
    out = max(100, coop)
    d = v if out == 100 else (v * out + 99) // 100
    asc = enemy_pct("dano", lvl)
    if asc == 100 or d <= 0:
        return d
    return max(1, (d * asc + 50) // 100)


def hits_of(lst, refs):
    out = []
    for x in lst or []:
        r = refs.get((x or {}).get("rid"))
        if not r:
            continue
        d = r.get("data") or {}
        c = r["type"]["class"]
        if c == "DealDamageEffect":
            out.append(int(d.get("baseDamage", 0)))
        elif c == "RepeatEffect":
            inner = hits_of(d.get("nestedEffects"), refs)
            out += inner * int(d.get("repeatCount", 1))
    return out


# ---------------------------------------------------------------- collect
def collect(folder):
    out = []
    for p in sorted((DATA / folder).rglob("*.asset")):
        d = load_asset(p)
        if d:
            d["_path"] = p
            out.append(d)
    return out


FONTS = ASSETS / "_Project" / "Resources" / "Fonts"
(OUT / "fonts").mkdir(parents=True, exist_ok=True)
for f in ("RedHatDisplay-500.ttf", "LICENSE-RedHatDisplay-500.txt", "AbyssalTitulo-Bold.ttf", "OFL-AbyssalTitulo.txt"):
    if (FONTS / f).exists():
        shutil.copy(FONTS / f, OUT / "fonts" / f)
    else:
        print("  aviso: fonte não encontrada:", f)

print("Lendo dados…")
catalog = load_asset(ASSETS / "_Project" / "Resources" / "RunContentCatalog.asset") or {}
live_cards = {ref_guid(x) for x in catalog.get("cards", [])}
live_relics = {ref_guid(x) for x in catalog.get("relics", [])}
live_pots = {ref_guid(x) for x in catalog.get("potions", [])}

# guid por id para ligações
guid_of_path = {p: g for g, p in GUID_ASSET.items()}

heroes = collect("Characters")
cards_raw = collect("Cards")
enemies_raw = collect("Enemies")
relics_raw = collect("Relics")
pots_raw = collect("Potions")
enc_raw = collect("Encounters")
events_raw = collect("Events")
mystic_raw = collect("MysticPlaces")
acts_raw = [d for d in collect("Acts") if "actName" in d]

HERO_NAME = {h["id"]: h.get("characterName", h["id"]) for h in heroes}
HERO_TITLE = {h["id"]: h.get("title", "") for h in heroes}


def slug(s):
    return re.sub(r"[^A-Za-z0-9_\-]", "_", str(s))


# ---------------------------------------------------------------- model
cards = {}
for d in cards_raw:
    cid = d.get("id")
    if not cid or cid in cards:
        continue
    g = guid_of_path.get(d["_path"])
    art = img_from_ref(d.get("artwork")) or img_by_names(cid, cid + "_Art", cid.replace("CRD_", "CRD_") + "_Art")
    cards[cid] = dict(
        id=cid, name=d.get("title") or cid, desc=clean_text(d.get("description")),
        hero=d.get("characterId") or "", cost=d.get("energyCost", 0), blood=d.get("bloodCost", 0),
        type=CARD_TYPE[min(d.get("cardType", 0), 4)], rarity=RARITY[min(d.get("rarity", 0), 5)],
        target=TARGET[min(d.get("targetType", 0), 4)],
        up=d.get("hasUpgrade"), upname=d.get("upgradedTitle") or "",
        updesc=clean_text(d.get("upgradedDescription")),
        upcost=d.get("upgradedEnergyCost", d.get("energyCost", 0)),
        img=art, live=(g in live_cards) if live_cards else True,
        effects=(_seen.clear(), describe_effects(d.get("effects"), d["_refs"]))[1], guid=g,
        tags=int(d.get("tags") or 0), upblood=d.get("upgradedBloodCost", d.get("bloodCost", 0)), rawrar=d.get("rarity", 0), rawtype=d.get("cardType", 0),
    )
    describe_effects(d.get("upgradedEffects"), d["_refs"])
    cards[cid]["sts"] = sorted(_seen)

relics = {}
for d in relics_raw:
    rid = d.get("id")
    if not rid or rid in relics:
        continue
    g = guid_of_path.get(d["_path"])
    relics[rid] = dict(
        id=rid, name=d.get("relicName") or rid, desc=clean_text(d.get("description")),
        rarity=RELIC_RARITY[min(d.get("rarity", 0), 6)], img=img_from_ref(d.get("icon")) or img_by_names(rid),
        live=(g in live_relics) if live_relics else True, guid=g,
        hero=d.get("exclusiveCharacterId") or "",
        hooks=[(h_["type"]["class"], {k: v for k, v in (h_.get("data") or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
               for h_ in (d["_refs"].get(x.get("rid")) for x in d.get("hooks") or []) if h_],
    )

potions = {}
for d in pots_raw:
    pid = d.get("id")
    if not pid or pid in potions:
        continue
    g = guid_of_path.get(d["_path"])
    potions[pid] = dict(
        id=pid, name=d.get("potionName") or pid, desc=clean_text(d.get("description")),
        rarity=POTION_RARITY[min(d.get("rarity", 0), 2)], ctx=POTION_CTX[min(d.get("usageContext", 0), 3)],
        price=f"{d.get('minPrice', 0)}–{d.get('maxPrice', 0)}", img=img_from_ref(d.get("icon")) or img_by_names(pid),
        live=(g in live_pots) if live_pots else True,
    )

enemies = {}
for d in enemies_raw:
    eid = d.get("id")
    if not eid or eid in enemies:
        continue
    moves = []
    for m in d.get("moves") or []:
        total = None
        moves.append(dict(
            name=m.get("moveName") or m.get("moveId"), intent=INTENT[min(m.get("intentType", 6), 6)],
            weight=m.get("weight", 0), maxc=m.get("maxConsecutiveUses", 0),
            effects=(_seen.clear(), describe_effects(m.get("effects"), d["_refs"]))[1],
            scripted=bool(m.get("scripted")), sts=sorted(_seen), hits=hits_of(m.get("effects"), d["_refs"]),
        ))
    enemies[eid] = dict(
        id=eid, name=d.get("enemyName") or eid, tier=TIER[min(d.get("tier", 0), 2)],
        hp=(d.get("minHp"), d.get("maxHp")), moves=moves, guid=guid_of_path.get(d["_path"]),
        img=img_from_ref(d.get("sprite")) or img_by_names(eid, eid + "_Sprite"),
        traits=[x for x in (describe_trait(t.get("rid"), d["_refs"], d.get("moves")) for t in d.get("traits") or []) if x],
        cyclic=d.get("aiPatternMode") == 1,
    )
ENEMY_BY_GUID = {e["guid"]: e for e in enemies.values()}

encounters = []
for d in enc_raw:
    en = []
    for x in d.get("enemies") or []:
        g = ref_guid(x) or ref_guid(x.get("enemy") if isinstance(x, dict) else None)
        if g and g in ENEMY_BY_GUID:
            en.append(ENEMY_BY_GUID[g]["id"])
    encounters.append(dict(
        id=d.get("id") or d["_path"].stem, name=d.get("encounterName") or d.get("id"), act=d.get("actIndex"),
        elite=bool(d.get("isElite")), boss=bool(d.get("isBoss")),
        gold=f"{d.get('goldRewardMin', 0)}–{d.get('goldRewardMax', 0)}", enemies=en,
    ))

events = []
for d in events_raw + mystic_raw:
    events.append(dict(
        id=d.get("contentId"), name=d.get("displayName") or d.get("contentId"),
        text=clean_text(d.get("summaryText") or d.get("themeDescription")),
        mystic=d["_path"].parent.name.startswith("Mystic"),
        choices=[dict(label=c.get("label"), desc=clean_text(c.get("description")),
                      outcomes=[clean_text(b.get("resultNarrative")) for b in c.get("branches") or []])
                 for c in d.get("choices") or []],
    ))

acts = [dict(id=a.get("id"), name=a.get("actName"), idx=a.get("actIndex"),
             rmin=a.get("minRouteLength"), rmax=a.get("maxRouteLength"), paths=a.get("expectedPathCount"))
        for a in acts_raw]
acts.sort(key=lambda a: (a["idx"] or 0))

# heróis
hero_list = []
for d in heroes:
    hid = d["id"]
    deck = defaultdict(int)
    for x in d.get("startingDeck") or []:
        a = asset_by_guid(ref_guid(x))
        if a and a.get("id"):
            deck[a["id"]] += 1
    rel = asset_by_guid(ref_guid(d.get("startingRelic"))) if d.get("startingRelic") else None
    hero_list.append(dict(
        id=hid, name=d.get("characterName") or hid, title=d.get("title") or "", desc=clean_text(d.get("description")),
        hp=d.get("maxHp"), energy=d.get("startingEnergy"), draw=d.get("startingDrawCount"), gold=d.get("startingGold"),
        deck=dict(deck), relic=rel.get("id") if rel else None,
        img=img_by_names(f"{hid}_Duel", f"{hid}_Combat_Arte2", f"{hid}_Combat", f"{hid}_Scene", hid),
        scene=img_by_names(f"{hid}_Scene"),
        img2=img_by_names(f"{hid}_Duel", f"{hid}_Combat"),
    ))

# ---------------------------------------------------------------- html
CSS = """
@font-face{font-family:'Red Hat Display';src:url('fonts/RedHatDisplay-500.ttf') format('truetype');font-weight:100 900;font-display:swap}
@font-face{font-family:'Almendra';src:url('fonts/AbyssalTitulo-Bold.ttf') format('truetype');font-weight:700;font-display:swap}
h1,h2,.logo,.card b{font-weight:700}
:root{--bg:#0d0b12;--panel:#161220;--panel2:#1d1829;--line:#2f2740;--ink:#e8e2f0;--mut:#9a90ad;--acc:#c0392b;--gold:#d4a84b;--link:#e08a7a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 'Red Hat Display',system-ui,sans-serif;font-weight:500}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}
header{background:linear-gradient(#1b1226,#120d1a);border-bottom:2px solid var(--acc);position:sticky;top:0;z-index:5}
.top{max-width:1240px;margin:auto;display:flex;gap:18px;align-items:center;padding:10px 18px;flex-wrap:wrap}
.logo{font-size:21px;letter-spacing:2px;color:var(--gold);font-weight:bold}
nav{display:flex;gap:14px;flex-wrap:wrap;flex:1}nav a{color:var(--ink);font-size:14px}
#q{background:var(--panel2);border:1px solid var(--line);color:var(--ink);padding:6px 10px;border-radius:6px;width:210px}
#res{position:absolute;right:18px;top:52px;background:var(--panel);border:1px solid var(--line);border-radius:6px;max-height:60vh;overflow:auto;width:340px;display:none}
#res a{display:block;padding:6px 10px;border-bottom:1px solid var(--line);color:var(--ink)}#res a small{color:var(--mut)}
main{max-width:1240px;margin:20px auto;padding:0 18px}
h1{color:var(--gold);border-bottom:1px solid var(--line);padding-bottom:6px;margin-top:6px}h2{color:var(--gold);margin-top:28px;border-bottom:1px solid var(--line)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px;display:block;color:var(--ink)}
.card:hover{border-color:var(--acc);text-decoration:none}.card img{width:100%;aspect-ratio:1/1;object-fit:contain;background:#0a0810;border-radius:6px}
.card.cr img{aspect-ratio:3/4}.card b{display:block;margin-top:6px}.card small{color:var(--mut)}
.noimg{width:100%;aspect-ratio:1/1;background:#0a0810;border-radius:6px;display:flex;align-items:center;justify-content:center;color:var(--line);font-size:34px}
.box{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px;margin:12px 0}
.info{display:flex;gap:22px;flex-wrap:wrap}.info img{max-width:360px;width:100%;border-radius:8px;background:#0a0810;border:1px solid var(--line)}.info .gc img{max-width:none;border:0;border-radius:0;background:none}.info .gc img.art{background:#0a0810}
table{border-collapse:collapse;width:100%}th,td{border:1px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}th{background:var(--panel2);color:var(--gold)}
.tag{display:inline-block;background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:0 9px;font-size:12px;margin:0 4px 4px 0;color:var(--mut)}
.filters{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.filters select,.filters input{background:var(--panel2);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:6px 9px}
.gc{position:relative;aspect-ratio:240/335;container-type:inline-size;width:100%;font-family:'Red Hat Display',system-ui,sans-serif}
.gc>*{position:absolute}.gc img.art{object-fit:cover;background:#0a0810}.gc img.fr{inset:0;width:100%;height:100%;pointer-events:none}
.gc .tint{inset:0;mix-blend-mode:multiply;pointer-events:none}.gc.flat img{position:static;width:100%;height:100%;object-fit:cover;border-radius:6px}
.gc .tt{inset:0;width:100%;height:100%;overflow:visible;pointer-events:none}.gc .tt text{font-family:'Almendra','Red Hat Display',serif;font-weight:700;fill:var(--tc);stroke:#0b0708;stroke-width:9;paint-order:stroke;stroke-linejoin:round}.gc.up .tt text{fill:#05050d;stroke:rgba(5,5,13,.7);stroke-width:3}
.gc .ty{display:flex;align-items:center;justify-content:center;font-size:5.4cqw;font-weight:700;letter-spacing:.06em;color:var(--yc);white-space:nowrap}
.gc .ds{display:flex;align-items:center;justify-content:center;text-align:center;color:#ddd;line-height:1.22;overflow:hidden}.gc .ds i{font-style:normal;color:#d8a548}.gc .ds b{color:#fff;font-weight:700;text-decoration:underline dotted}
.gc img.orb{left:-6.7%;top:-4.8%;width:23.3%;height:16.7%;object-fit:contain}
.gc .cn{left:-6.7%;top:-4.8%;width:23.3%;height:16.7%;display:flex;align-items:center;justify-content:center;font-family:'Almendra','Red Hat Display',serif;font-weight:700;font-size:10.5cqw;color:var(--cc);-webkit-text-stroke:1.2px #0d0706;paint-order:stroke fill}
.gc img.bo{left:-13.8%;top:5.7%;width:20.3%;height:14.6%;object-fit:contain}.gc .bl{left:-13.8%;top:10.4%;width:20.3%;height:8.8%;display:flex;align-items:center;justify-content:center;font-family:'Almendra','Red Hat Display',serif;font-weight:700;font-size:8cqw;line-height:1;color:#fff;text-shadow:0 0 3px #300,0 1px 2px #300;z-index:3}
.gc img.gem{left:50%;width:7.5%;height:4.5%;transform:translate(-50%,-50%);object-fit:contain;filter:brightness(.8)}.gc img.gem.rare{filter:brightness(.8) drop-shadow(0 0 6px rgba(255,224,80,.85))}

.ctile{display:block;color:var(--ink);text-align:center}.ctile:hover{text-decoration:none}.ctile small{display:block;color:var(--mut);margin-top:6px}
.ctile .gc{transition:transform .12s}.ctile:hover .gc{transform:translateY(-3px)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:22px 16px;padding:14px 10px 0 16px}
.bigcards{display:flex;gap:28px;flex-wrap:wrap;padding:14px 14px 0 20px}.bigcards{flex-wrap:nowrap;align-items:flex-start}.bigcards figure{margin:0;width:min(250px,44vw)}.bigcards figcaption{text-align:center;color:var(--mut);margin-top:8px}
a.st{border-bottom:1px dotted var(--link)}.mut{color:var(--mut)}.stbox{display:flex;gap:14px;align-items:flex-start}.stbox img{width:64px;border:0;background:none}a.box{display:block;color:var(--ink)}a.box:hover{border-color:var(--acc);text-decoration:none}.up{color:#7fd08a}.deb{color:#e07a7a}.crumb{color:var(--mut);font-size:13px;margin-bottom:4px}
.hero{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
footer{max-width:1240px;margin:40px auto;padding:0 18px;color:var(--mut);font-size:12px}
"""

NAV = [("index.html", "Início"), ("herois.html", "Heróis"), ("cartas.html", "Cartas"), ("inimigos.html", "Inimigos"),
       ("reliquias.html", "Relíquias"), ("pocoes.html", "Poções"), ("status.html", "Status"),
       ("dificuldade.html", "Dificuldade"), ("eventos.html", "Eventos"), ("encontros.html", "Encontros"), ("atos.html", "Atos")]

SEARCH = []  # (nome, tipo, url)


def page(fname, title, body, depth=0):
    pre = "../" * depth
    nav = "".join(f'<a href="{pre}{u}">{t}</a>' for u, t in NAV)
    doc = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} — Abyssal Covenant Wiki</title><style>{CSS.replace("url('fonts/", "url('" + pre + "fonts/")}</style></head><body>
<header><div class="top"><a class="logo" href="{pre}index.html">ABYSSAL COVENANT</a><nav>{nav}</nav>
<input id="q" placeholder="Buscar…" autocomplete="off"></div><div id="res"></div></header>
<main>{body}</main>
<footer>Wiki gerada automaticamente a partir dos dados do jogo (<code>build_wiki.py</code>). Não edite à mão: rode o script de novo.</footer>
<script>window.PRE="{pre}";</script><script src="{pre}search.js"></script></body></html>"""
    p = OUT / fname
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(doc, encoding="utf-8")


def e(s):
    return html.escape(str(s if s is not None else ""))


def imgtag(src, pre="", cls=""):
    return f'<img loading="lazy" src="{pre}{src}" alt="">' if src else '<div class="noimg">☠</div>'


def tile(url, name, sub, src, cr=False, pre=""):
    if not pre and url.startswith("../"):
        pre = "../"
        url = url[3:]
    return f'<a class="card{" cr" if cr else ""}" href="{pre}{url}">{imgtag(src, pre)}<b>{e(name)}</b><small>{e(sub)}</small></a>'


def hero_label(h):
    return HERO_NAME.get(h, "Neutra") if h else "Neutra"


def filter_js(selectors):
    return """<script>
(function(){const items=[...document.querySelectorAll('[data-f]')];const sel=[...document.querySelectorAll('.filters [data-k]')];
const q=document.getElementById('fq');function ap(){const t=(q?q.value:'').toLowerCase();let n=0;
items.forEach(it=>{let ok=!t||it.dataset.n.toLowerCase().includes(t);sel.forEach(s=>{if(s.value&&it.dataset[s.dataset.k]!==s.value)ok=false});it.style.display=ok?'':'none';if(ok)n++});
const c=document.getElementById('cnt');if(c)c.textContent=n}
sel.forEach(s=>s.onchange=ap);if(q)q.oninput=ap;ap()})()</script>"""


def select(key, label, values):
    opts = "".join(f'<option value="{e(v)}">{e(v)}</option>' for v in values)
    return f'<select data-k="{key}"><option value="">{label}</option>{opts}</select>'


def wrap_f(inner_tile, **attrs):
    a = " ".join(f'data-{k}="{e(v)}"' for k, v in attrs.items())
    return f'<div data-f {a}>{inner_tile}</div>'


# -------- de onde vêm as relíquias (lido da campanha, eventos e regras)
ECOJ = {}
_ej = ASSETS / "_Project" / "Resources" / "Economy" / "economia.json"
if _ej.exists():
    ECOJ = json.loads(_ej.read_text(encoding="utf-8"))
try:
    UNLOCK_ALL = "UnlockAllContent = true" in (ASSETS / "_Project" / "Scripts" / "Progression" / "PlayerProfile.cs").read_text(encoding="utf-8", errors="replace")
except Exception:  # noqa
    UNLOCK_ALL = None

POOL_GUIDS, UNLOCKS = set(), defaultdict(list)
for cp in list(ASSETS.rglob("CAMP_*.asset")):
    cd = load_asset(cp)
    if not cd or "defaultEventEquipmentPool" not in cd:
        continue
    POOL_GUIDS |= {ref_guid(x) for x in cd.get("defaultEventEquipmentPool") or []}
    for u in cd.get("unlocks") or []:
        hero = HERO_NAME.get(u.get("characterId") or "", "")
        if u.get("actCompleted"):
            cond = f"vencer o Ato {u['actCompleted']} com {hero or 'o herói'}"
        elif hero:
            cond = f"{u.get('points')} de XP com {hero}"
        else:
            cond = f"{u.get('points')} de XP geral"
        for cid in u.get("contentIds") or []:
            if cond not in UNLOCKS[cid]:
                UNLOCKS[cid].append(cond)

EVENT_RELIC = defaultdict(list)  # guid da relíquia -> eventos que a dão de forma fixa
for ev_ in events_raw + mystic_raw:
    txt_ = ev_["_path"].read_text(encoding="utf-8", errors="replace")
    for g_ in set(re.findall(r"guid: ([0-9a-f]{32})", txt_)):
        if g_ in GUID_ASSET and str(GUID_ASSET[g_]).replace("\\", "/").find("/Relics/") >= 0:
            nm_ = ev_.get("displayName") or ev_.get("contentId")
            if nm_ not in EVENT_RELIC[g_]:
                EVENT_RELIC[g_].append(nm_)

STARTER_OF = {h["relic"]: h for h in hero_list if h["relic"]}
W_FIGHT = {"Comum": ECOJ.get("reliquias.peso.comum", 50), "Incomum": ECOJ.get("reliquias.peso.incomum", 33), "Rara": ECOJ.get("reliquias.peso.rara", 17)}
W_SHOP = {"Comum": ECOJ.get("loja.reliquia_peso.comum", 50), "Incomum": ECOJ.get("loja.reliquia_peso.incomum", 33), "Rara": ECOJ.get("loja.reliquia_peso.rara", 17)}


def shop_price(r):
    k = {"Comum": "comum_loja", "Incomum": "incomum", "Rara": "rara"}.get(r["rarity"], "outra")
    return ECOJ.get(f"preco_reliquia.{k}.min"), ECOJ.get(f"preco_reliquia.{k}.max")


def relic_origin(r, pool_all):
    """(resumo curto, lista de linhas). Regras conforme RewardService / ShopModels / EventModels do jogo."""
    short, lines = [], []
    in_pool = r["guid"] in POOL_GUIDS
    rar = r["rarity"]
    who = HERO_NAME.get(r["hero"], "qualquer herói") if r["hero"] else "qualquer herói"
    if r["id"] in STARTER_OF:
        h = STARTER_OF[r["id"]]
        short.append("Inicial")
        lines.append(f"Relíquia inicial: {h['name']} começa a partida com ela.")
    if rar in ("Comum", "Incomum", "Rara") and in_pool:
        tot = sum(W_FIGHT.values())

        def n_for(hero_id):
            return len([x for x in pool_all if x["rarity"] == rar and (not x["hero"] or x["hero"] == hero_id) and x["guid"] in POOL_GUIDS]) or 1
        heroes_ids = [r["hero"]] if r["hero"] else [h["id"] for h in hero_list]
        chances = [W_FIGHT[rar] / tot / n_for(h) * 100 for h in heroes_ids]
        lo_c, hi_c = min(chances), max(chances)
        cs = f"{lo_c:.1f}%" if abs(hi_c - lo_c) < 0.05 else f"{lo_c:.1f}% a {hi_c:.1f}%"
        short += ["Elite / luta marcada", "Loja", "Evento"]
        lines.append(f"Luta: cai de lutas de elite e de lutas comuns marcadas para dar relíquia. A raridade {rar} é sorteada com peso {W_FIGHT[rar]} de {tot}; "
                     f"dentro dela o sorteio é igual entre as relíquias que o herói pode receber (as gerais mais as exclusivas dele). "
                     f"Chance aproximada por queda: {cs}" + ("" if r["hero"] else " (varia com o herói)") + ", sem contar as que já tem.")
        lo, hi = shop_price(r)
        lines.append(f"Loja: entra no sorteio da loja" + (f", preço {lo}–{hi} de ouro" if lo else "") + ".")
        lines.append("Evento: pode ser dada por eventos que sorteiam uma relíquia do pool da campanha.")
    elif rar == "Chefe":
        short.append("Só Pesadelo / evento fixo" if r["guid"] in EVENT_RELIC else "Só Pesadelo")
        lines.append("Raridade Chefe: pelo código do jogo ela tem peso 0 nas quedas de luta e é excluída da loja e dos eventos sorteados. "
                     "Só entra no modo Pesadelo (escolha de relíquias no início)" + (" e em eventos que a dão de forma fixa." if r["guid"] in EVENT_RELIC else "."))
    elif rar not in ("Inicial",) and not in_pool:
        short.append("Fora do pool")
        lines.append("Não está no pool de relíquias da campanha: não cai de luta, loja nem evento sorteado.")
    if r["guid"] in EVENT_RELIC:
        lines.append("Evento com esta relíquia fixa: " + ", ".join(EVENT_RELIC[r["guid"]]) + ".")
        short.append("Evento fixo")
    if r["hero"]:
        lines.append(f"Exclusiva de {HERO_NAME.get(r['hero'], r['hero'])}: só aparece em partidas com esse herói.")
    else:
        lines.append("Geral: aparece para qualquer herói.")
    ul = UNLOCKS.get(r["id"])
    if ul:
        state = " (hoje tudo está liberado no jogo)" if UNLOCK_ALL else ""
        lines.append("Liberação: precisa de " + " ou ".join(ul) + state + ".")
        short.append("Liberada por XP")
    return short, lines


# -------- carta com moldura (réplica do CombatCardView)
FRAMES_DIR = ASSETS / "_Project" / "Resources" / "UI" / "CardsArte2"
CARD_OK = False
FRAME_LAYOUT, FRAME_CURVE, PIRATE_DRESS, HERO_FRAMESET = {}, {}, {}, {}


def _floats(t):
    return [float(x.replace("f", "")) for x in re.findall(r"-?\d*\.?\d+f?", t)]


def load_card_style():
    global CARD_OK
    f = ASSETS / "_Project" / "Scripts" / "UI" / "CombatUiTheme.cs"
    try:
        t = f.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r'\{\s*"(CARD_Frame_[A-Za-z_]+)",\s*new\[\]\s*\{(.*?)\}\s*\}\s*,', t, re.S):
            v = re.findall(r"new Vector4\(([^)]*)\)", m.group(2))
            if len(v) == 4:
                FRAME_LAYOUT[m.group(1)] = [_floats(x) for x in v]
        for m in re.finditer(r'\{\s*"(CARD_Frame_[A-Za-z_]+)",\s*new Vector2\(([^)]*)\)\s*\}', t):
            FRAME_CURVE[m.group(1)] = _floats(m.group(2))
        for m in re.finditer(r'DressPirate\(style,\s*"(\w+)",\s*((?:new Color\([^)]*\),?\s*)+)\)', t):
            cols = re.findall(r"new Color\(([^)]*)\)", m.group(2))
            PIRATE_DRESS[m.group(1)] = [_floats(c) for c in cols]
        for sk in (ASSETS / "_Project" / "Resources" / "Skins").glob("*.asset"):
            d_ = load_asset(sk)
            if d_ and d_.get("characterId"):
                HERO_FRAMESET[d_["characterId"]] = d_.get("cardFrameSet") or ""
        CARD_OK = len(FRAME_LAYOUT) > 10 and len(FRAME_CURVE) > 10
    except Exception as ex:  # noqa
        print("  aviso: não montei o estilo das cartas:", ex)
    if not CARD_OK:
        print("  aviso: cartas serão mostradas só com a ilustração")


load_card_style()


# -------- moldura da carta melhorada: porta estática do shader CardUpgradePrism (platina + prisma)
import numpy as np

_UP_LOOK = {  # (ganho, metal 0 ouro/1 prata, pano)
    "Executioner": (3.6, 1, True), "PirateOffering": (3.6, 0, False),
}


def _ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _lerp(a, b, t):
    return a + (b - a) * t


def _platinum(l):
    c = _lerp(np.array([.035, .04, .06]), np.array([.30, .33, .41]), _ss(.07, .13, l)[..., None])
    c = _lerp(c, np.array([.54, .58, .67]), _ss(.24, .30, l)[..., None])
    c = _lerp(c, np.array([.76, .80, .87]), _ss(.42, .48, l)[..., None])
    return _lerp(c, np.array([.95, .97, 1.]), _ss(.66, .72, l)[..., None])


def _prism(h):
    h = (np.floor(h * 9.) + _ss(.8, 1., h * 9. - np.floor(h * 9.))) / 9.
    return .5 + .5 * np.cos(6.2832 * (h[..., None] + np.array([0., .67, .33])))


_upf_cache = {}


def upgraded_frame(fn, fset, banner, desc, tint):
    """Moldura com filetes e faixa do nome em platina com cores de prisma (igual ao shader do jogo)."""
    key = (fn, tint)
    if key in _upf_cache:
        return _upf_cache[key]
    src = next(iter(FRAMES_DIR.rglob(fn + ".png")), None)
    if src is None:
        return None
    gain, metal, cloth = _UP_LOOK.get(fset, (3.6, 1, False))
    im = Image.open(src).convert("RGBA")
    if im.width > MAXW:
        im = im.resize((MAXW, round(im.height * MAXW / im.width)), Image.LANCZOS)
    tex = np.asarray(im, dtype=np.float64) / 255.0
    h_, w_ = tex.shape[:2]
    yy, xx = np.mgrid[0:h_, 0:w_]
    px, py = (xx + .5) / w_, (yy + .5) / h_
    c = tex[..., :3]
    a = tex[..., 3]
    l = c @ np.array([.3, .59, .11])
    hi, lo = c.max(-1), c.min(-1)
    sat = (hi - lo) / np.maximum(hi, .01)
    warm = (c[..., 1] - c[..., 2]) / np.maximum(hi - lo, .01)
    bx, by = banner
    dx = px - .5
    off = np.abs(py - (bx + by * dx * dx))
    bn = (1 - _ss(.043, .047, off)) * (np.abs(dx) <= .5 - .12)
    clo = _ss(.5, .62, sat) * (1 - _ss(.22, .34, warm)) * (c[..., 1] <= c[..., 0])
    if cloth:
        bn = bn * (1 - clo)
    x0, y0, x1, y1 = desc[0], desc[1], desc[2], min(desc[3], .87)
    intext = (px >= x0) & (px <= x1) & (py >= y0) & (py <= y1)
    gold = _ss(.28, .42, warm) * _ss(.22, .32, sat) * (c[..., 2] <= c[..., 1]) * (c[..., 1] <= c[..., 0]) * _ss(.10, .20, l)
    silver = (~intext) * _ss(.26, .40, l)
    m = gold if metal == 0 else silver
    k = np.maximum(m, bn) * _ss(.6, .9, a)
    lit = l * _lerp(_lerp(1.5, gain, bn), 1., _ss(.3, .6, l))
    lit = np.maximum(lit, .50 * bn * _ss(.10, .18, l * gain))
    plat = _platinum(lit)
    hue = _prism(px * .75 + py * .55)
    bb = bn[..., None]
    plat = _lerp(plat, plat * _lerp(.42 + hue * .95, .66 + hue * .62, bb), .8)
    dd = ((px + py * .45) / 2.6 + .212) % 1.0 * 2.6 - 1.3
    gl = (1 - _ss(.088, .10, np.abs(dd))) + .6 * (1 - _ss(.02, .03, np.abs(dd - .18)))
    plat = plat + (gl * .42 * _ss(.1, .3, lit))[..., None]
    body = np.array([int(tint[i:i + 2], 16) / 255 for i in (1, 3, 5)]) if tint else np.ones(3)
    rgb = _lerp(c * body, np.clip(plat, 0, 1), k[..., None])
    out = np.dstack([np.clip(rgb, 0, 1), a])
    res = Image.fromarray((out * 255 + .5).astype(np.uint8), "RGBA")
    name = f"UP_{fn}_{(tint or 'x').strip('#')}.webp"
    res.save(IMG / name, "WEBP", quality=88)
    rel = f"img/{name}"
    _upf_cache[key] = rel
    return rel


_GEM = {"Comum": "CARD_Gem_Common", "Incomum": "CARD_Gem_Uncommon", "Rara": "CARD_Gem_Rare"}
ELEMENT_TINT = {8: "#E0702A", 9: "#3478B8", 10: "#C3D3CE", 11: "#7F8F3E"}  # Fogo, Água, Vento, Terra (ElementColor)
_frame_cache = {}
_bp = ASSETS / "_Project" / "Resources" / "UI" / "HudV3" / "Orb" / "ORB_Blood_Active.png"
BLOOD = image(_bp) if _bp.exists() else None


def frame_name(c):
    if c["rawtype"] in (3, 4):
        return {"CRD_Sta_Brine": "CARD_Frame_Curse_Colosso", "CRD_Sta_QuarantineSignal": "CARD_Frame_Curse_Sentinela"}.get(c["id"], "CARD_Frame_Curse"), "Curse"
    fs = HERO_FRAMESET.get(c["hero"]) or "Neutral"
    offering = bool(c["tags"] & (1 << 12))
    if offering and fs == "Pirate":
        fs = "PirateOffering"
    kind = {0: "Attack", 1: "Skill"}.get(c["rawtype"], "Power")
    return f"CARD_Frame_{fs}_{kind}", fs


def _rgb(col):
    r, g, b = (round(max(0, min(1, x)) * 255) for x in col[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def card_html(c, up=False, pre=""):
    """Carta com moldura, no layout do jogo (medidas de CombatUiTheme.cs). Sem medidas, só a ilustração."""
    art = c["img"]
    if not CARD_OK:
        return f'<div class="gc flat">{imgtag(art, pre)}</div>'
    fn, fset = frame_name(c)
    if fn not in FRAME_LAYOUT:
        return f'<div class="gc flat">{imgtag(art, pre)}</div>'
    if fn not in _frame_cache:
        cand = list(FRAMES_DIR.rglob(fn + ".png"))
        _frame_cache[fn] = image(cand[0]) if cand else None
    frame = _frame_cache[fn]
    if not frame:
        return f'<div class="gc flat">{imgtag(art, pre)}</div>'
    A, T, Ty, D = FRAME_LAYOUT[fn]
    bx, by = FRAME_CURVE[fn]
    dress = PIRATE_DRESS.get(fset)
    ink = "#efe2c4"
    title_col = _rgb(dress[0]) if dress else ink
    type_col = _rgb(dress[1]) if dress else "#f7e8c7"
    cost_col = _rgb(dress[2]) if dress else "#faf6ed"
    orbname = {"Pirate": "CARD_CostOrb_Pirate", "PirateOffering": "CARD_CostOrb_PirateOffering"}.get(fset)
    orb_path = (FRAMES_DIR / (orbname + ".png")) if orbname else (ASSETS / "_Project" / "Resources" / "UI" / "HudV4" / "CostOrb.png")
    orb = image(orb_path) if orb_path.exists() else None
    name = (c["upname"] or c["name"]).rstrip("+") if up else c["name"].rstrip("+")
    desc = c["updesc"] if up and c["up"] else c["desc"]
    cost = c["upcost"] if up and c["up"] else c["cost"]
    blood = c["upblood"] if up and c["up"] else c["blood"]
    tint = next((v for bit, v in ELEMENT_TINT.items() if c["tags"] & (1 << bit)), None)
    if up:
        upf = upgraded_frame(fn, fset, (bx, by), D, tint)
        if upf:
            frame, tint = upf, None
    pct = lambda v: f"{v * 100:.3f}%"
    # título em arco: y = bx + by·d² (d = distância do meio, em fração da largura)
    H = 1000 * 335 / 240
    y0 = H * (bx + by * 0.33 ** 2)
    ya = H * bx
    yc = 2 * ya - y0
    est = len(name) * 0.5
    size = min(83.0, 660 / max(est, 1) if est else 83)
    size = max(size, 46.0)
    tl = f' textLength="660" lengthAdjust="spacingAndGlyphs"' if len(name) * size * 0.5 > 660 else ""
    pid = "p" + hashlib.md5((c["id"] + str(up)).encode()).hexdigest()[:8]
    gem = ""
    if c["rarity"] in _GEM and c["rawtype"] not in (3, 4):
        gp = FRAMES_DIR / "Gems" / (_GEM[c["rarity"]] + ".png")
        gi = image(gp) if gp.exists() else None
        if gi:
            cy = (bx - 0.0445) * 100
            gem = (f'<img class="gem{" rare" if c["rarity"] == "Rara" else ""}" loading="lazy" src="{pre}{gi}" alt="" '
                   f'style="top:{cy:.3f}%">')
    costtxt = "X" if cost is not None and cost < 0 else str(cost)
    dtxt = clean_text(desc)
    dsize = 5.8 if len(dtxt) <= 60 else 5.1 if len(dtxt) <= 100 else 4.5 if len(dtxt) <= 150 else 3.9
    dhtml = re.sub(r"(\d+)", r'<i>\1</i>', e(dtxt))
    dhtml = _pat.sub(lambda m: f'<b>{m.group(1)}</b>', dhtml) if "_pat" in globals() else dhtml
    tinth = ""
    if tint:
        tinth = (f'<div class="tint" style="background:{tint};-webkit-mask:url({pre}{frame}) center/100% 100%;mask:url({pre}{frame}) center/100% 100%"></div>')
    return (
        f'<div class="gc{" up" if up else ""}" style="--tc:{title_col};--yc:{type_col};--cc:{cost_col}">'
        f'{imgtag(art, pre).replace("<img", "<img class=art style='left:" + pct(A[0] - 0.01) + ";top:" + pct(A[1] - 0.01) + ";width:" + pct(A[2] - A[0] + 0.02) + ";height:" + pct(A[3] - A[1] + 0.02) + "'")}'
        f'<img class="fr" loading="lazy" src="{pre}{frame}" alt="">{tinth}{gem}'
        f'<svg class="tt" viewBox="0 0 1000 {H:.0f}" preserveAspectRatio="none"><defs><path id="{pid}" d="M170 {y0:.1f} Q500 {yc:.1f} 830 {y0:.1f}"/></defs>'
        f'<text font-size="{size:.0f}" text-anchor="middle" dominant-baseline="central"><textPath href="#{pid}" startOffset="50%"{tl}>{e(name)}</textPath></text></svg>'
        f'<span class="ty" style="left:{pct(Ty[0])};top:{pct(Ty[1])};width:{pct(Ty[2] - Ty[0])};height:{pct(Ty[3] - Ty[1])}">{e(c["type"]).upper()}</span>'
        f'<div class="ds" style="left:{pct(D[0])};top:{pct(D[1])};width:{pct(D[2] - D[0])};height:{pct(D[3] - D[1])};font-size:{dsize}cqw"><span>{dhtml}</span></div>'
        f'{f"<img class=orb src={pre}{orb} alt=>" if orb else ""}<span class="cn">{e(costtxt)}</span>'
        f'{f"<img class=bo src={pre}{BLOOD} alt=><span class=bl>{blood}</span>" if blood and BLOOD else f"<span class=bl>{blood}</span>" if blood else ""}'
        f'</div>')


def ctile(c, prefix="", sub=None, up=False):
    """Carta renderizada como link para a página dela."""
    pre = "../" if prefix == "../" else ""
    sub = sub if sub is not None else f'{hero_label(c["hero"])} · {c["type"]} · {c["cost"]}⚡'
    return f'<a class="ctile" href="{prefix}carta/{slug(c["id"])}.html">{card_html(c, up, pre)}<small>{e(sub)}</small></a>'


# -------- links de status
_names = {v[0]: k for k, v in STATUS.items()}
_names.update({"Frágil": 4, "Fraco": 3})
_pat = re.compile("(?<![\\wÀ-ÿ])(" + "|".join(re.escape(n) for n in sorted(_names, key=len, reverse=True)) + ")(?![\\wÀ-ÿ])")


def linkify(text, pre=""):
    """Escapa o texto e transforma nomes de status em links para a página do status."""
    return _pat.sub(lambda m: f'<a class="st" href="{pre}status/{_names[m.group(1)]}.html">{m.group(1)}</a>', e(text))


# -------- cartas
live_c = {k: v for k, v in cards.items() if v["live"]}
print(f"Cartas: {len(cards)} (no catálogo do jogo: {len(live_c)})")
shown_cards = live_c or cards
for c in shown_cards.values():
    SEARCH.append((c["name"], "Carta", f"carta/{slug(c['id'])}.html"))

body = ["<h1>Cartas</h1>", f'<p class="mut">{len(shown_cards)} cartas no jogo. <span id="cnt"></span> exibidas.</p>',
        '<div class="filters"><input id="fq" placeholder="Filtrar por nome…">',
        select("hero", "Herói", sorted({hero_label(c["hero"]) for c in shown_cards.values()})),
        select("type", "Tipo", CARD_TYPE), select("rar", "Raridade", RARITY),
        select("cost", "Custo", sorted({str(c["cost"]) for c in shown_cards.values()}, key=lambda x: (len(x), x))), "</div>",
        '<div class="cards">']
for c in sorted(shown_cards.values(), key=lambda c: (hero_label(c["hero"]), c["cost"], c["name"])):
    sub = f'{hero_label(c["hero"])} · {c["type"]} · {c["cost"]}⚡'
    body.append(wrap_f(ctile(c, "", sub), n=c["name"],
                       hero=hero_label(c["hero"]), type=c["type"], rar=c["rarity"], cost=c["cost"]))
body.append("</div>")
body.append(filter_js(None))
page("cartas.html", "Cartas", "\n".join(body))

for c in shown_cards.values():
    b = [f'<div class="crumb"><a href="../cartas.html">Cartas</a> › {e(hero_label(c["hero"]))}</div>', f'<h1>{e(c["name"])}</h1>',
         '<div class="info">', '<div class="bigcards">' + f'<figure>{card_html(c, False, "../")}<figcaption>Carta</figcaption></figure>'
         + (f'<figure>{card_html(c, True, "../")}<figcaption>Melhorada</figcaption></figure>' if c["up"] else "") + '</div>', '<div style="flex:1;min-width:280px">',
         '<table>',
         f'<tr><th>Herói</th><td>{e(hero_label(c["hero"]))}</td></tr>',
         f'<tr><th>Tipo</th><td>{e(c["type"])}</td></tr><tr><th>Raridade</th><td>{e(c["rarity"])}</td></tr>',
         f'<tr><th>Custo</th><td>{e(c["cost"])} de Energia' + (f' + {c["blood"]} de Sangue' if c["blood"] else "") + "</td></tr>",
         f'<tr><th>Alvo</th><td>{e(c["target"])}</td></tr>',
         f'<tr><th>Efeito</th><td>{linkify(c["desc"], "../") or "—"}</td></tr>']
    b.append("</table>")
    if c["up"]:
        nm = c["upname"] or c["name"] + "+"
        b.append(f'<h2>Normal × Melhorada</h2><table><tr><th></th><th>Normal</th><th class="up">Melhorada</th></tr>'
                 f'<tr><th>Nome</th><td>{e(c["name"])}</td><td class="up">{e(nm)}</td></tr>'
                 f'<tr><th>Custo</th><td>{e(c["cost"])}⚡</td><td class="up">{e(c["upcost"])}⚡</td></tr>'
                 f'<tr><th>Efeito</th><td>{linkify(c["desc"], "../")}</td><td class="up">{linkify(c["updesc"], "../")}</td></tr></table>')
    if c["effects"]:
        b.append('<h2>Efeitos (dados do motor)</h2><ul>' + "".join(f"<li>{e(x)}</li>" for x in c["effects"]) + "</ul>")
    if c["sts"]:
        b.append('<h2>Status envolvidos</h2>' + "".join(
            f'<a class="tag" href="../status/{i}.html">{e(status_name(i))}</a>' for i in c["sts"]))
    b.append(f'<p class="mut">ID: {e(c["id"])}</p></div></div>')
    rel = [x for x in shown_cards.values() if x["hero"] == c["hero"] and x["type"] == c["type"] and x["id"] != c["id"]]
    rel = sorted(rel, key=lambda x: (abs(x["cost"] - c["cost"]), x["name"]))[:6]
    if rel:
        b.append(f"<h2>Cartas parecidas ({e(hero_label(c['hero']))} · {e(c['type'])})</h2><div class='grid'>")
        for x in rel:
            b.append(ctile(x, "../", f'{x["rarity"]} · {x["cost"]}⚡'))
        b.append("</div>")
    page(f'carta/{slug(c["id"])}.html', c["name"], "\n".join(b), 1)

# -------- heróis
body = ["<h1>Heróis</h1>", '<div class="hero">']
for h in hero_list:
    body.append(tile(f'heroi/{slug(h["id"])}.html', h["name"], h["title"], h["img"], True))
    SEARCH.append((h["name"], "Herói", f'heroi/{slug(h["id"])}.html'))
body.append("</div>")
page("herois.html", "Heróis", "\n".join(body))
for h in hero_list:
    mine = [c for c in shown_cards.values() if c["hero"] == h["id"]]
    b = [f'<div class="crumb"><a href="../herois.html">Heróis</a></div>', f'<h1>{e(h["name"])}</h1>',
         f'<p class="mut"><i>{e(h["title"])}</i></p>', '<div class="info">', imgtag(h["img"], "../"),
         '<div style="flex:1;min-width:280px">', f'<p>{e(h["desc"])}</p><table>',
         f'<tr><th>Vida máxima</th><td>{e(h["hp"])}</td></tr><tr><th>Energia por turno</th><td>{e(h["energy"])}</td></tr>',
         f'<tr><th>Cartas na mão</th><td>{e(h["draw"])}</td></tr><tr><th>Ouro inicial</th><td>{e(h["gold"])}</td></tr>']
    if h["relic"] and h["relic"] in relics:
        r = relics[h["relic"]]
        b.append(f'<tr><th>Relíquia inicial</th><td><a href="../reliquia/{slug(r["id"])}.html">{e(r["name"])}</a> — {e(r["desc"])}</td></tr>')
    b.append("</table></div></div>")
    if h["deck"]:
        b.append("<h2>Baralho inicial</h2><div class='grid'>")
        for cid, n in h["deck"].items():
            c = cards.get(cid)
            if c:
                b.append(ctile(c, "../", f'{n}× {c["name"]}'))
        b.append("</div>")
    b.append(f"<h2>Todas as cartas ({len(mine)})</h2><div class='grid'>")
    for c in sorted(mine, key=lambda c: (c["cost"], c["name"])):
        b.append(ctile(c, "../", f'{c["rarity"]} · {c["cost"]}⚡'))
    b.append("</div>")
    page(f'heroi/{slug(h["id"])}.html', h["name"], "\n".join(b), 1)

# -------- inimigos
body = ["<h1>Inimigos e Chefes</h1>", '<div class="filters"><input id="fq" placeholder="Filtrar por nome…">',
        select("tier", "Tipo", TIER), "</div>", '<div class="grid">']
for en in sorted(enemies.values(), key=lambda x: (-TIER.index(x["tier"]), x["name"])):
    body.append(wrap_f(tile(f'inimigo/{slug(en["id"])}.html', en["name"], f'{en["tier"]} · {en["hp"][0]}–{en["hp"][1]} PV', en["img"]),
                       n=en["name"], tier=en["tier"]))
    SEARCH.append((en["name"], "Inimigo", f'inimigo/{slug(en["id"])}.html'))
body.append("</div>")
body.append(filter_js(None))
page("inimigos.html", "Inimigos", "\n".join(body))
enc_by_enemy = defaultdict(list)
for en_ in encounters:
    for eid in en_["enemies"]:
        enc_by_enemy[eid].append(en_)
for en in enemies.values():
    b = [f'<div class="crumb"><a href="../inimigos.html">Inimigos</a></div>', f'<h1>{e(en["name"])}</h1>', '<div class="info">',
         imgtag(en["img"], "../"), '<div style="flex:1;min-width:280px"><table>',
         f'<tr><th>Tipo</th><td>{e(en["tier"])}</td></tr>',
         f'<tr><th>Vida</th><td>{en["hp"][0]}–{en["hp"][1]}</td></tr>']
    b.append(f'<tr><th>Padrão de ação</th><td>{"Ordem fixa (repete em ciclo)" if en["cyclic"] else "Sorteio pelo peso de cada ação"}</td></tr>')
    b.append("</table></div></div>")
    if en["traits"]:
        b.append("<h2>Condições e habilidades</h2><div class='box'>")
        for nm, tx in en["traits"]:
            b.append(f"<p><b>{e(nm)}</b><br><span class='mut'>{e(tx) or 'Regra própria deste inimigo (veja o código do jogo).'}</span></p>")
        b.append("</div>")
    if en["cyclic"]:
        b.append("<h2>Ataques e ações (na ordem)</h2><table><tr><th>#</th><th>Ação</th><th>Intenção</th><th>Efeito</th></tr>")
        for i, m in enumerate(en["moves"], 1):
            b.append(f'<tr><td>{i}</td><td><b>{e(m["name"])}</b></td><td>{e(m["intent"])}</td><td>{linkify("; ".join(m["effects"]), "../") or "—"}</td></tr>')
    else:
        b.append("<h2>Ataques e ações</h2><table><tr><th>Ação</th><th>Intenção</th><th>Efeito</th><th>Peso</th><th>Máx. seguidas</th></tr>")
        for m in en["moves"]:
            tag = ' <span class="tag">só por regra do chefe</span>' if m["scripted"] else ""
            b.append(f'<tr><td><b>{e(m["name"])}</b>{tag}</td><td>{e(m["intent"])}</td><td>{linkify("; ".join(m["effects"]), "../") or "—"}</td><td>{m["weight"]}</td><td>{m["maxc"]}</td></tr>')
    b.append("</table>")
    if LEVELS:
        b.append("<h2>Por dificuldade</h2><p class='mut'>Jogando sozinho, calculado com as regras e o economia.json do jogo (PV e dano a mais arredondados para cima). Não inclui Força, Vulnerável e outros modificadores em combate.</p>")
        atk = [m for m in en["moves"] if m["hits"]]
        b.append("<table><tr><th>Nível</th><th>Regra nova</th><th>PV</th>" + "".join(f"<th>{e(m['name'])}</th>" for m in atk) + "</tr>")
        for lvl in range(len(LEVELS)):
            lo, hi = hp_at(en["hp"][0], lvl), hp_at(en["hp"][1], lvl)
            changed = lvl == 0 or hp_at(100, lvl) != hp_at(100, lvl - 1) or dmg_at(100, lvl) != dmg_at(100, lvl - 1)
            cells = ""
            for m in atk:
                hs = [dmg_at(h, lvl) for h in m["hits"]]
                cells += f"<td>{hs[0]}×{len(hs)}</td>" if len(hs) > 1 and len(set(hs)) == 1 else f"<td>{' + '.join(map(str, hs))}</td>"
            hp_txt = f"{lo}" if lo == hi else f"{lo}–{hi}"
            b.append(f'<tr{" style=background:var(--panel2)" if changed else ""}><td><b>{lvl}</b> {e(LEVELS[lvl][0])}</td><td class="mut">{e(LEVELS[lvl][1])}</td><td>{hp_txt}</td>{cells}</tr>')
        b.append("</table>")
    acts_of = sorted({x["act"] for x in enc_by_enemy.get(en["id"], []) if x["act"]})
    if LEVELS and acts_of:
        atk = [m for m in en["moves"] if m["hits"]]
        boss = en["tier"] == "Chefe"
        b.append("<h2>Co-op (2 a 5 jogadores)</h2><p class='mut'>PV e dano crescem com o grupo (regras do co-op do jogo). "
                 "Mostrado nos níveis 0 e 10. Com 4 ou mais jogadores, um inimigo comum sozinho no Ato 1 vem em dupla, cada um com 60% do PV.</p>")
        for act in acts_of:
            b.append(f"<h3>Ato {act}</h3><table><tr><th>Jogadores</th><th>PV nível 0</th><th>PV nível 10</th>"
                     + "".join(f"<th>{e(m['name'])} (0 / 10)</th>" for m in atk) + "</tr>")
            for pl in range(1, COOP["max"] + 1):
                party = coop_hp_pct(pl, act, boss)
                r0 = f"{hp_at(en['hp'][0], 0, party)}–{hp_at(en['hp'][1], 0, party)}"
                r10 = f"{hp_at(en['hp'][0], 10, party)}–{hp_at(en['hp'][1], 10, party)}"
                cells = ""
                for m in atk:
                    def fmt(l):
                        hs = [dmg_at(h, l, coop_dmg_pct(pl)) for h in m["hits"]]
                        return f"{hs[0]}×{len(hs)}" if len(hs) > 1 and len(set(hs)) == 1 else " + ".join(map(str, hs))
                    cells += f"<td>{fmt(0)} / {fmt(10)}</td>"
                b.append(f"<tr><td><b>{pl}</b></td><td>{r0}</td><td>{r10}</td>{cells}</tr>")
            b.append("</table>")
    if enc_by_enemy.get(en["id"]):
        b.append("<h2>Aparece em</h2><ul>" + "".join(
            f'<li>Ato {x["act"]}: {e(x["name"])}{" (elite)" if x["elite"] else ""}{" (chefe)" if x["boss"] else ""}</li>'
            for x in enc_by_enemy[en["id"]]) + "</ul>")
    page(f'inimigo/{slug(en["id"])}.html', en["name"], "\n".join(b), 1)

# -------- relíquias
live_r = {k: v for k, v in relics.items() if v["live"]} or relics
print(f"Relíquias: {len(relics)} (no jogo: {len(live_r)})")
POOL_ALL = list(live_r.values())
GERAL = "Geral"
hero_opts = [GERAL] + [h["name"] for h in hero_list]
org_opts = ["Inicial", "Luta (elite)", "Loja", "Evento", "Só Pesadelo", "Fora do pool"]


def rel_hero(r):
    if r["id"] in STARTER_OF:
        return STARTER_OF[r["id"]]["name"]
    return HERO_NAME.get(r["hero"], r["hero"]) if r["hero"] else GERAL


for r in live_r.values():
    r["org_short"], r["org_lines"] = relic_origin(r, POOL_ALL)
    SEARCH.append((r["name"], "Relíquia", f'reliquia/{slug(r["id"])}.html'))

body = ["<h1>Relíquias</h1>", f'<p class="mut">{len(live_r)} relíquias. Escolha um herói para ver só as dele (a relíquia inicial de cada herói aparece junto, marcada como Inicial).</p>',
        '<div class="filters" id="chips">' + "".join(f'<button type="button" class="chip" data-v="{e(v)}">{e(v)}</button>' for v in ["Todos"] + hero_opts) + "</div>",
        '<div class="filters"><input id="fq" placeholder="Filtrar por nome…">',
        select("hero", "Herói", hero_opts), select("rar", "Raridade", RELIC_RARITY[:5]),
        select("org", "Onde obter", org_opts), '<span class="mut"><span id="cnt"></span> exibidas</span></div>',
        '<table><tr><th></th><th>Nome</th><th>Herói</th><th>Raridade</th><th>Onde obter</th><th>Efeito</th></tr>']
for r in sorted(live_r.values(), key=lambda r: (rel_hero(r) != GERAL, rel_hero(r), RELIC_RARITY.index(r["rarity"]), r["name"])):
    orgs = []
    if "Inicial" in r["org_short"]:
        orgs.append("Inicial")
    if "Elite / luta marcada" in r["org_short"]:
        orgs += ["Luta (elite)", "Loja", "Evento"]
    if any(x.startswith("Só Pesadelo") for x in r["org_short"]):
        orgs.append("Só Pesadelo")
    if "Evento fixo" in r["org_short"] and "Evento" not in orgs:
        orgs.append("Evento")
    if "Fora do pool" in r["org_short"]:
        orgs.append("Fora do pool")
    r["orgs"] = orgs
    body.append(f'<tr data-f data-n="{e(r["name"])}" data-hero="{e(rel_hero(r))}" data-rar="{e(r["rarity"])}" data-orgs="{e("|".join(orgs))}">'
                f'<td style="width:64px">{imgtag(r["img"]).replace("<img", "<img width=56")}</td>'
                f'<td><a href="reliquia/{slug(r["id"])}.html"><b>{e(r["name"])}</b></a></td><td>{e(rel_hero(r))}</td><td>{e(r["rarity"])}</td>'
                f'<td class="mut">{e(", ".join(r["org_short"]))}</td><td>{linkify(r["desc"])}</td></tr>')
body.append("</table>")
body.append("""<style>.chip{background:var(--panel2);color:var(--ink);border:1px solid var(--line);border-radius:16px;padding:5px 13px;cursor:pointer;font:inherit}.chip.on{background:var(--acc);border-color:var(--acc)}</style>
<script>
(function(){const items=[...document.querySelectorAll('tr[data-f]')];const sel=[...document.querySelectorAll('.filters select[data-k]')];const q=document.getElementById('fq');
const chips=[...document.querySelectorAll('.chip')];let chip='';
function ap(){const t=(q.value||'').toLowerCase();let n=0;items.forEach(it=>{let ok=!t||it.dataset.n.toLowerCase().includes(t);
sel.forEach(s=>{if(!s.value)return;if(s.dataset.k==='org'){if(!it.dataset.orgs.split('|').includes(s.value))ok=false}else if(it.dataset[s.dataset.k]!==s.value)ok=false});
if(chip&&it.dataset.hero!==chip)ok=false;it.style.display=ok?'':'none';if(ok)n++});document.getElementById('cnt').textContent=n}
chips.forEach(c=>c.onclick=()=>{chip=c.dataset.v==='Todos'?'':c.dataset.v;chips.forEach(x=>x.classList.toggle('on',x===c));ap()});chips[0].classList.add('on');
sel.forEach(s=>s.onchange=ap);q.oninput=ap;ap()})()</script>""")
page("reliquias.html", "Relíquias", "\n".join(body))

for r in live_r.values():
    b = [f'<div class="crumb"><a href="../reliquias.html">Relíquias</a> › {e(rel_hero(r))}</div>', f'<h1>{e(r["name"])}</h1>', '<div class="info">',
         imgtag(r["img"], "../"), '<div style="flex:1;min-width:280px"><table>',
         f'<tr><th>Herói</th><td>{e(rel_hero(r))}</td></tr><tr><th>Raridade</th><td>{e(r["rarity"])}</td></tr>',
         f'<tr><th>Efeito</th><td>{linkify(r["desc"], "../")}</td></tr>',
         f'<tr><th>Onde obter</th><td>{e(", ".join(r["org_short"]))}</td></tr></table></div></div>',
         "<h2>Condições e origem</h2><div class='box'><ul>" + "".join(f"<li>{e(x)}</li>" for x in r["org_lines"]) + "</ul></div>"]
    hooks = [f"{re.sub(r'(?<!^)(?=[A-Z])', ' ', c_.replace('Relic', '')).strip()}" + (f" ({', '.join(f'{k}={v}' for k, v in d_.items())})" if d_ else "") for c_, d_ in r["hooks"]]
    same_h = [x for x in live_r.values() if x["hero"] == r["hero"] and x["id"] != r["id"]]
    cur = [f"É uma das {len([x for x in live_r.values() if x['hero'] == r['hero']])} relíquias " + (f"exclusivas de {e(HERO_NAME.get(r['hero'], r['hero']))}." if r["hero"] else "gerais do jogo."),
           f"Raridade {e(r['rarity'])}: {len([x for x in live_r.values() if x['rarity'] == r['rarity']])} relíquias no total."]
    b.append("<h2>Curiosidades</h2><div class='box'><ul>" + "".join(f"<li>{x}</li>" for x in cur) + "</ul></div>")
    b.append("<h2>Dados técnicos (para a equipe)</h2><div class='box mut'>ID: " + e(r["id"]) + ("<br>Gatilhos: " + e("; ".join(hooks)) if hooks else "") + "</div>")
    same = sorted([x for x in live_r.values() if x["rarity"] == r["rarity"] and x["hero"] == r["hero"] and x["id"] != r["id"]], key=lambda x: x["name"])[:6]
    if same:
        b.append(f"<h2>Outras relíquias {e(r['rarity'])}s de {e(rel_hero(r))}</h2><div class='grid'>")
        for x in same:
            b.append(tile(f'../reliquia/{slug(x["id"])}.html', x["name"], x["rarity"], x["img"]))
        b.append("</div>")
    page(f'reliquia/{slug(r["id"])}.html', r["name"], "\n".join(b), 1)

# -------- poções
live_p = {k: v for k, v in potions.items() if v["live"]} or potions
body = ["<h1>Poções</h1>", '<table><tr><th></th><th>Nome</th><th>Raridade</th><th>Uso</th><th>Preço</th><th>Efeito</th></tr>']
for p in sorted(live_p.values(), key=lambda p: (POTION_RARITY.index(p["rarity"]), p["name"])):
    body.append(f'<tr><td style="width:64px">{imgtag(p["img"]).replace("<img", "<img width=56")}</td><td><b>{e(p["name"])}</b></td>'
                f'<td>{e(p["rarity"])}</td><td>{e(p["ctx"])}</td><td>{e(p["price"])}</td><td>{e(p["desc"])}</td></tr>')
    SEARCH.append((p["name"], "Poção", "pocoes.html"))
body.append("</table>")
page("pocoes.html", "Poções", "\n".join(body))

# -------- status
uses_c = defaultdict(list)
uses_e = defaultdict(set)
for c in shown_cards.values():
    for i in c["sts"]:
        uses_c[i].append(c)
for en in enemies.values():
    for m in en["moves"]:
        for i in m["sts"]:
            uses_e[i].add(en["id"])


def status_icon(i):
    return img_by_names("Status_" + ICON[i]) if i in ICON else None


def compare_html(i):
    """Comparativos calculados com as mesmas contas do jogo (DamagePipeline / CombatEngine)."""
    import math
    dmg = lambda base, st=0, mult=1, weak=False, vul=False: max(0, math.floor((base + st * mult) * (0.75 if weak else 1) * (1.5 if vul else 1)))
    blk = lambda base, dex=0, frail=False: max(0, math.floor((base + dex) * (0.75 if frail else 1)))
    t = lambda head, rows: "<table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>" + "".join(
        "<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in rows) + "</table>"
    if i == 0:
        return ("<p>Conta do dano: <b>(dano da carta + Força × multiplicador) × Fraqueza × Vulnerável</b>, arredondado para baixo. "
                "Cartas de golpes múltiplos somam a Força em <b>cada</b> golpe. Algumas cartas multiplicam a Força (×2, ×3).</p>"
                + t(["Força", "Golpe de 6", "2 golpes de 4 (total)", "Carta com Força ×3 (base 6)"],
                    [[f, dmg(6, f), 2 * dmg(4, f), dmg(6, f, 3)] for f in (0, 1, 2, 3, 5, 8)]))
    if i == 1:
        return ("<p>Conta da Proteção: <b>(Proteção da carta + Destreza) × Fragilidade</b>, arredondado para baixo.</p>"
                + t(["Destreza", "Carta de 5 Proteção", "Carta de 8 Proteção", "Carta de 12 Proteção"],
                    [[d, blk(5, d), blk(8, d), blk(12, d)] for d in (0, 1, 2, 3, 5)]))
    if i == 2:
        return ("<p>Quem está Vulnerável recebe <b>50% a mais</b> de dano de ataque (×1,5, arredondado para baixo). Perde 1 de duração por turno.</p>"
                + t(["Golpe", "Normal", "Vulnerável", "Vulnerável + Fraqueza no atacante"],
                    [[d, d, dmg(d, vul=True), dmg(d, weak=True, vul=True)] for d in (4, 6, 9, 12, 20)]))
    if i == 3:
        return ("<p>Quem está com Fraqueza causa <b>25% a menos</b> de dano de ataque (×0,75, arredondado para baixo). Perde 1 de duração por turno.</p>"
                + t(["Golpe", "Normal", "Com Fraqueza", "Com Fraqueza + alvo Vulnerável"],
                    [[d, d, dmg(d, weak=True), dmg(d, weak=True, vul=True)] for d in (4, 6, 9, 12, 20)]))
    if i == 4:
        return ("<p>Quem está Frágil ganha <b>25% a menos</b> de Proteção (×0,75, arredondado para baixo). Perde 1 de duração por turno.</p>"
                + t(["Proteção da carta", "Normal", "Frágil", "Frágil com 2 de Destreza"],
                    [[b_, b_, blk(b_, frail=True), blk(b_, 2, True)] for b_ in (5, 8, 10, 14)]))
    if i == 5:
        rows, tot, n = [], 0, 5
        for turno in range(1, 6):
            tot += n
            rows.append([turno, n, tot])
            n -= 1
        return ("<p>No início do turno, perde vida igual aos pontos de Sangramento, <b>mesmo com Proteção</b>, e depois perde 1 ponto. "
                "Exemplo com 5 pontos:</p>" + t(["Turno", "Vida perdida", "Total acumulado"], rows))
    if i == 26:
        rows, tot, n = [], 0, 8
        for turno in range(1, 6):
            if n <= 0:
                break
            tot += n
            rows.append([turno, n, tot])
            n //= 2
        return ("<p>No início do turno, perde vida igual à Queimadura, <b>mesmo com Proteção</b>, e a Queimadura cai pela metade (arredonda para baixo; "
                "com a Encarnação do Fogo ela não cai). Exemplo com 8 pontos:</p>" + t(["Turno", "Vida perdida", "Total acumulado"], rows))
    if i == 6:
        return ("<p>Quem atacar toma o valor de Espinhos de volta, a cada golpe. Um ataque de vários golpes dispara a cada um.</p>"
                + t(["Espinhos", "Golpe único", "3 golpes"], [[n, n, 3 * n] for n in (2, 4, 6)]))
    if i == 7:
        return "<p>Dá o valor em Proteção no fim de cada turno, sem gastar carta.</p>" + t(["Placa", "Proteção em 3 turnos"], [[n, 3 * n] for n in (3, 5, 8)])
    return ""


LIST_ORDER = sorted(STATUS)
body = ["<h1>Status e mecânicas</h1><p class='mut'>Clique em um status para ver como funciona, comparativos, cartas de exemplo e os inimigos que o usam. Textos iguais aos do tooltip do jogo.</p>",
        '<div class="filters"><input id="fq" placeholder="Filtrar por nome…">' + select("k", "Tipo", ["Buff", "Debuff"]) + "</div>"]
body.append('<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(330px,1fr))">')
for i in LIST_ORDER:
    n, deb, dec, d = STATUS[i]
    body.append(f'<div data-f data-n="{e(n)}" data-k="{"Debuff" if deb else "Buff"}"><a class="box stbox" href="status/{i}.html">'
                f'<div style="flex:none">{imgtag(status_icon(i)).replace("<img", "<img style=width:56px;max-width:56px;border:0;background:none")}</div>'
                f'<div><b style="color:var(--gold)">{e(n)}</b> <span class="tag {"deb" if deb else "up"}">{"Debuff" if deb else "Buff"}</span>'
                f'<br><span class="mut">{e(d[:150])}{"…" if len(d) > 150 else ""}</span></div></a></div>')
    SEARCH.append((n, "Status", f"status/{i}.html"))
body.append("</div>")
body.append(filter_js(None))
page("status.html", "Status", "\n".join(body))

for i in LIST_ORDER:
    n, deb, dec, d = STATUS[i]
    b = [f'<div class="crumb"><a href="../status.html">Status</a></div>',
         f'<div class="stbox"><div style="flex:none">{imgtag(status_icon(i), "../").replace("<img", "<img style=width:80px;max-width:80px;border:0;background:none")}</div>'
         f'<div><h1 style="margin:0;border:0">{e(n)}</h1><span class="tag {"deb" if deb else "up"}">{"Debuff" if deb else "Buff"}</span>'
         f'<span class="tag">{"Diminui 1 por turno" if dec else "Permanente"}</span></div></div>',
         f'<div class="box"><b>O que faz</b><br>{linkify(d, "../")}</div>']
    cmp_ = compare_html(i)
    if cmp_:
        b.append("<h2>Comparativos</h2>" + cmp_)
    cs = sorted(uses_c.get(i, []), key=lambda c: (c["rarity"] != "Inicial", c["hero"], c["name"]))
    # exemplo: um por herói primeiro, depois o resto
    seen_h, ex, rest = set(), [], []
    for c in cs:
        (rest if c["hero"] in seen_h else ex).append(c)
        seen_h.add(c["hero"])
    shown = (ex + rest)[:12]
    if shown:
        b.append(f"<h2>Cartas que aplicam ({len(cs)})</h2><p class='mut'>Exemplos de heróis diferentes primeiro.</p><div class='grid'>")
        for c in shown:
            b.append(ctile(c, "../", f'{hero_label(c["hero"])} · {c["cost"]}⚡'))
        b.append("</div>")
        if len(cs) > 12:
            b.append('<p class="mut">E mais: ' + ", ".join(f'<a href="../carta/{slug(c["id"])}.html">{e(c["name"])}</a>' for c in (ex + rest)[12:40]) + (" …" if len(cs) > 40 else "") + "</p>")
    # cartas que citam o nome no texto (sem aplicar)
    mention = [c for c in shown_cards.values() if re.search(r"(?<![\wÀ-ÿ])" + re.escape(n) + r"(?![\wÀ-ÿ])", c["desc"]) and i not in c["sts"]]
    if mention:
        mention = sorted(mention, key=lambda c: c["name"])
        b.append(f"<h2>Cartas que citam no texto ({len(mention)})</h2><p class='mut'>Usam ou gastam {e(n)} sem aplicar.</p><div class='grid'>")
        for c in mention[:12]:
            b.append(ctile(c, "../", f'{hero_label(c["hero"])} · {c["cost"]}⚡'))
        b.append("</div>")
    if uses_e.get(i):
        b.append(f"<h2>Inimigos que aplicam ({len(uses_e[i])})</h2><div class='grid'>")
        for x in sorted(uses_e[i], key=lambda x: (-TIER.index(enemies[x]["tier"]), enemies[x]["name"]))[:18]:
            en = enemies[x]
            b.append(tile(f'../inimigo/{slug(x)}.html', en["name"], f'{en["tier"]} · {en["hp"][0]}–{en["hp"][1]} PV', en["img"]))
        b.append("</div>")
    page(f"status/{i}.html", n, "\n".join(b), 1)

# -------- dificuldade
if LEVELS:
    body = ["<h1>Dificuldade</h1><p class='mut'>Os 10 níveis são cumulativos: o nível 4 vale 1 + 2 + 3 + 4. Cada herói abre o próximo ao vencer no nível mais alto que já abriu. "
            "Texto igual ao das regras do jogo.</p>", "<table><tr><th>Nível</th><th>Nome</th><th>Regra</th><th>Inimigos</th></tr>"]
    for i, (n, r) in enumerate(LEVELS):
        eff = []
        if enemy_pct("vida", i) > 100:
            eff.append(f"PV ×{enemy_pct('vida', i)/100:g}")
        if enemy_pct("dano", i) > 100:
            eff.append(f"dano ×{enemy_pct('dano', i)/100:g}")
        body.append(f"<tr><td><b>{i}</b></td><td>{e(n)}</td><td>{e(r)}</td><td>{e(', '.join(eff)) or '—'}</td></tr>")
    body.append("</table><p class='mut'>Nos inimigos, o PV a mais e o dano são arredondados para cima. A tabela de cada inimigo e chefe mostra os valores nível a nível.</p>")
    page("dificuldade.html", "Dificuldade", "\n".join(body))
    SEARCH.append(("Dificuldade", "Página", "dificuldade.html"))

# -------- eventos
body = ["<h1>Eventos e lugares místicos</h1>"]
for ev in events:
    body.append(f'<div class="box"><h2 style="margin-top:0;border:0">{e(ev["name"])} <span class="tag">{"Lugar místico" if ev["mystic"] else "Evento"}</span></h2>'
                f'<p>{e(ev["text"])}</p><table><tr><th>Escolha</th><th>Efeito</th><th>Resultado</th></tr>')
    for c in ev["choices"]:
        body.append(f'<tr><td><b>{e(c["label"])}</b></td><td>{e(c["desc"])}</td><td class="mut">{e(" / ".join(o for o in c["outcomes"] if o))}</td></tr>')
    body.append("</table></div>")
    SEARCH.append((ev["name"], "Evento", "eventos.html"))
page("eventos.html", "Eventos", "\n".join(body))

# -------- encontros
body = ["<h1>Encontros</h1><table><tr><th>Ato</th><th>Encontro</th><th>Tipo</th><th>Ouro</th><th>Inimigos</th></tr>"]
for x in sorted(encounters, key=lambda x: (x["act"] or 0, x["boss"], x["elite"], x["name"] or "")):
    links = ", ".join(f'<a href="inimigo/{slug(i)}.html">{e(enemies[i]["name"])}</a>' for i in x["enemies"])
    body.append(f'<tr><td>{e(x["act"])}</td><td>{e(x["name"])}</td><td>{"Chefe" if x["boss"] else "Elite" if x["elite"] else "Comum"}</td><td>{x["gold"]}</td><td>{links or "—"}</td></tr>')
body.append("</table>")
page("encontros.html", "Encontros", "\n".join(body))

# -------- atos
body = ["<h1>Atos</h1>"]
for a in acts:
    body.append(f'<div class="box"><h2 style="margin-top:0;border:0">{e(a["name"])}</h2>'
                f'<p>Caminhos: {e(a["paths"])} · Extensão da rota: {e(a["rmin"])}–{e(a["rmax"])} nós</p></div>')
    SEARCH.append((a["name"], "Ato", "atos.html"))
page("atos.html", "Atos", "\n".join(body))

# -------- início
n_en = len(enemies)
body = ["<h1>Abyssal Covenant — Wiki</h1>",
        "<p>Roguelike deckbuilder tático 2D em fantasia sombria cósmica: 3 atos, combate por cartas, relíquias, poções, eventos e chefes. "
        "Esta wiki lista tudo o que existe no jogo, lido direto dos dados.</p>",
        '<div class="grid">']
for lbl, url, n in [("Heróis", "herois.html", len(hero_list)), ("Cartas", "cartas.html", len(shown_cards)),
                    ("Inimigos", "inimigos.html", n_en), ("Relíquias", "reliquias.html", len(live_r)),
                    ("Poções", "pocoes.html", len(live_p)), ("Eventos", "eventos.html", len(events)),
                    ("Encontros", "encontros.html", len(encounters)), ("Status", "status.html", len(STATUS))]:
    body.append(f'<a class="card" href="{url}"><b style="font-size:20px;color:var(--gold)">{n}</b><br><b>{lbl}</b></a>')
body.append("</div><h2>Heróis</h2><div class='hero'>")
for h in hero_list:
    body.append(tile(f'heroi/{slug(h["id"])}.html', h["name"], h["title"], h["img"], True))
body.append("</div><h2>Chefes</h2><div class='grid'>")
for en in enemies.values():
    if en["tier"] == "Chefe":
        body.append(tile(f'inimigo/{slug(en["id"])}.html', en["name"], f'{en["hp"][0]}–{en["hp"][1]} PV', en["img"]))
body.append("</div>")
page("index.html", "Início", "\n".join(body))

# -------- busca
(OUT / "search.js").write_text(
    "const S=" + json.dumps(SEARCH, ensure_ascii=False) + """;
const q=document.getElementById('q'),r=document.getElementById('res');
q.addEventListener('input',()=>{const t=q.value.trim().toLowerCase();if(t.length<2){r.style.display='none';return}
const m=S.filter(x=>x[0].toLowerCase().includes(t)).slice(0,25);
r.innerHTML=m.map(x=>`<a href="${window.PRE}${x[2]}">${x[0]} <small>${x[1]}</small></a>`).join('')||'<a>Nada encontrado</a>';r.style.display='block'});
document.addEventListener('click',e=>{if(e.target!==q)r.style.display='none'});""", encoding="utf-8")

print(f"Pronto: {OUT / 'index.html'}  ·  imagens: {len(list(IMG.glob('*.webp')))}")
