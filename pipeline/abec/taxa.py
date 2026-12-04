"""分類群標註（D1）：依題目、關鍵字（必要時摘要開頭）判斷研究對象的分類群。

規則式、可重跑。一篇可以有多個分類群（例如「植物與傳粉昆蟲」）；
taxa_primary 取題目中最早出現的那一個。比不到的不硬猜，留給「未標註」（首頁故事顯示為「其他」）。
"""

from __future__ import annotations

import re

# 顯示順序與名稱
GROUPS = {
    "bird": "鳥類",
    "mammal": "哺乳類",
    "reptile": "爬行類",
    "amphibian": "兩棲類",
    "fish": "魚類",
    "insect": "昆蟲",
    "invertebrate": "其他無脊椎動物",
    "plant": "植物",
    "other": "微生物",
}

# 例外詞先處理：這些詞含有會誤判的字，直接指定分類群（或 None 表示忽略）
EXCEPTIONS: list[tuple[str, str | None]] = [
    # 地名、棲地名：不是研究對象
    (r"龜山島|龜山|竹圍|竹北|竹東|竹山|竹崎|新竹|鳥松|鷺鷥潭|黑面琵鷺保護區|琵鷺保護區|紅樹林|稻田|魚池鄉|鹿港|鹿野|鳳山|雞籠|猴硐|熊空|蛇窯", None),
    (r"琵琶鼠|鼠魚|狗母魚|吳郭魚|鱂|鯰", "fish"),
    (r"[微短長]?鰭烏賊|軟絲|槍烏賊|鎖管|招潮|和尚蟹|海蜷|多毛類|底泥動物|底棲動物|大型底棲", "invertebrate"),
    (r"步行蟲|隱翅蟲|叩頭蟲|角蟬|跳蟲", "insect"),
    (r"蜂虎|河烏|戴勝|佛法僧", "bird"), (r"老虎|齧齒|囓齒", "mammal"),
    (r"海蟑螂|螳螂蝦|龜足|茗荷", "invertebrate"),
    (r"水稻田|稻田|高位珊瑚礁森林|珊瑚礁森林|珊瑚礁生態系|綠色大學", None), (r"齧齒", "mammal"), (r"澤蘭", "plant"),
    (r"鱷魚|鱷", "reptile"), (r"鯨魚|鯨|海豚|白海豚|鼠海豚|儒艮", "mammal"),
    (r"章魚|魷魚|墨魚|烏賊|鮑魚|魚蝨|魚虱", "invertebrate"), (r"衣魚|蠹魚|石蛃", "insect"),
    (r"娃娃魚|山椒魚", "amphibian"), (r"蝦虎|鰕虎|蝦虎魚", "fish"),
    (r"蛇尾|海蛇尾|陽遂足", "invertebrate"), (r"蛇鵰|蛇鷲|蛇雕", "bird"),
    (r"鼠婦|潮蟲", "invertebrate"), (r"雞母蟲", "insect"), (r"樹蛙", "amphibian"),
    (r"龜殼花", "reptile"), (r"海龜|陸龜|澤龜|箱龜|食蛇龜|鱉", "reptile"),
    (r"鳥巢蕨|鳥榕", "plant"), (r"鳥類相|鳥類群聚|水鳥|猛禽|鳥類", "bird"),
    (r"寄生蟲|線蟲|吸蟲|絛蟲|渦蟲|扁蟲|蛔蟲|蟯蟲|輪蟲|蚯蚓|水蛭|沙蠶|星蟲", "invertebrate"),
    (r"共生藻", "other"), (r"植物園|動植物|動物園", None), (r"青竹絲", "reptile"), (r"竹節蟲", "insect"),
    (r"石虎|雲豹|水獺|獺", "mammal"),
    (r"金龜|天牛|鍬形蟲|豆象|竈馬|灶馬", "insect"), (r"海天牛", "invertebrate"), (r"牛奶榕|山豬枷|雀榕", "plant"), (r"魚塭|漁業|漁港|漁民|漁村", "fish"),
]

PATTERNS: list[tuple[str, str]] = [
    # 鳥類
    # 單字：只放「看到就一定是鳥」的字（多字鳥名寫在下一行，避免字元集合把「畫眉」拆成「畫」「眉」）
    (r"[䴉鳥鵐鶯鷺鴞雀鴉鷹鴿鷸鴴鶇鵯鶲鵑鷗鴨鵝雁鶴鸛鷲鵰隼鷴雉鶉鴒鶺鵪鷚鵲鶥鸚鵡鸕鷀鵜鶘鷦鷯]", "bird"),
    (r"燕鷗|家燕|洋燕|雨燕|燕子|翠鳥|啄木鳥|夜鷹|繡眼|畫眉|藍鵲|八色鳥|冠羽|琵鷺|伯勞|大冠鷲|藪鳥|山雀|柳鶯|雞(?!母蟲)|雛鳥|鳴禽|候鳥", "bird"),
    # 哺乳類
    (r"獼猴|猴|猿|蝙蝠|蝠|鼠(?!婦)|鼩|鼴|松鼠|飛鼠|鹿|羌|水鹿|山羌|黑熊|熊|貂|鼬|獾|獴|穿山甲|山豬|野豬|豬|狐|貓|犬|狗|兔|牛|羊|海獅|海豹|哺乳", "mammal"),
    # 爬行類
    (r"蛇|蜥|壁虎|守宮|石龍子|蜓蜥|草蜥|攀蜥|龍蜥|龜|鱉|爬行|爬蟲", "reptile"),
    # 兩棲類
    (r"蛙|蟾蜍|蟾|蠑螈|兩棲|蝌蚪", "amphibian"),
    # 魚類
    (r"魚|鯛|鯉|鰻|鯊|鱸|鮭|鱒|鮪|鯖|鯽|鯰|鱧|鬥魚|鯔|鰕|鮨|鰓|仔稚魚|魚類", "fish"),
    # 昆蟲
    (r"昆蟲|蝶|蛾|蜂|蟻|蚊|蠅|蟬|甲蟲|鍬形|金龜|天牛|象鼻蟲|螢|蜻蜓|蜓|蟌|蟋蟀|螽|蝗|竹節蟲|螳螂|椿象|蝽|蚜|介殼蟲|薊馬|白蟻|蟑螂|蠊|瓢蟲|跳蟲|毛蟲|幼蟲|果蠅|搖蚊|蚋|虻|水生昆蟲|蜉蝣|石蠅|石蛾|蝨|蚤", "insect"),
    # 其他無脊椎動物
    (r"蜘蛛|蛛|蠍|蟎|蜱|蜈蚣|馬陸|蟹|蝦|寄居蟹|藤壺|橈足|端足|等足|甲殼|螺|貝|蛤|牡蠣|蚵|蝸牛|蛞蝓|軟體動物|珊瑚|海葵|水母|海綿|海膽|海參|海星|苔蘚蟲|無脊椎|底棲生物|浮游動物|水蚤|輪蟲|鱟", "invertebrate"),
    # 植物
    (r"植物|植群|植被|種子|花粉|開花|花朵|花蜜|果實|苔蘚|蕨|藻(?!類共生)|草本|木本|竹|蘭花|蘭科|榕|樹種|樹木|喬木|灌木|葉片|樹冠|樹皮|禾草|雜草|作物|水稻", "plant"),
    # 微生物
    (r"真菌|菌根|細菌|微生物|病毒|壺菌|病原|黴菌|酵母", "other"),
]

EN_PATTERNS: list[tuple[str, str]] = [
    (r"\b(bird|avian|songbird|passerine|seabird|shorebird|raptor|owl|egret|heron|spoonbill|warbler|thrush|bulbul|swallow|swift|pheasant|parrot|woodpecker|tern|gull|duck)s?\b", "bird"),
    (r"\b(mammal|bat|rodent|mouse|mice|rat|vole|shrew|squirrel|macaque|monkey|primate|deer|muntjac|sambar|bear|marten|weasel|pangolin|boar|pig|cat|dog|dolphin|whale|cetacean|porpoise)s?\b", "mammal"),
    (r"\b(reptile|lizard|gecko|skink|snake|turtle|tortoise|terrapin|crocodile)s?\b", "reptile"),
    (r"\b(amphibian|frog|toad|anuran|tadpole|salamander|newt|caecilian)s?\b", "amphibian"),
    (r"\b(squid|cuttlefish|octopus|polychaete|mantis shrimp|stomatopod|collembola|springtail)s?\b", "invertebrate"),
    (r"\b(treehopper|membracid\w*|leafhopper|planthopper)s?\b", "insect"),
    (r"\b(fish|fishes|killifish|rivulus|kryptolebias|tilapia|goby|gobies|salmon|trout|eel|shark|ray|cichlid|guppy|medaka|zebrafish|minnow|carp|tuna|reef fish)\b", "fish"),
    (r"\b(insect|butterfl(y|ies)|moth|bee|wasp|ant|termite|beetle|weevil|firefl(y|ies)|dragonfl(y|ies)|damselfl(y|ies)|mosquito|fly|flies|drosophila|cicada|cricket|grasshopper|aphid|caterpillar|larva|larvae|stick insect|mantis|cockroach)s?\b", "insect"),
    (r"\b(spider|scorpion|mite|tick|centipede|millipede|crab|shrimp|prawn|crustacean|copepod|amphipod|isopod|barnacle|snail|slug|mollus[ck]|bivalve|oyster|clam|coral|anemone|jellyfish|sponge|sea urchin|sea cucumber|starfish|nematode|earthworm|leech|horseshoe crab|zooplankton|invertebrate)s?\b", "invertebrate"),
    (r"\b(plant|tree|seedling|seed|pollen|flower|fruit|leaf|leaves|moss|fern|alga|algae|seagrass|mangrove|grass|herb|shrub|vegetation|forest canopy)s?\b", "plant"),
    (r"\b(orthoptera|lepidoptera|coleoptera|hymenoptera|diptera|odonata|hemiptera|plecoptera|trichoptera|ephemeroptera|blattodea|mantodea|phasmatodea|\w+idae: \w+inae)\b", "insect"),
    (r"\b(araneae|acari|decapoda|gastropoda|bivalvia|cnidaria|scleractinia)\b", "invertebrate"),
    (r"\b(anura|caudata)\b", "amphibian"), (r"\b(squamata|testudines)\b", "reptile"),
    (r"\b(aves)\b", "bird"), (r"\b(chiroptera|rodentia|carnivora|cetacea)\b", "mammal"),
    (r"\b(fung(us|i)|bacteri(um|a)|microb(e|es|ial|iome)|virus|chytrid|pathogen|yeast)\b", "other"),
]


# 第二輪補充規則（2026-12，檢視首頁故事第五章「未標註分類群」後加入）：
# 只用在第一輪完全比不到類群的發表（且只看題目、物種與關鍵字，不看摘要），已標註的結果不受影響。
EXTRA_EXCEPTIONS: list[tuple[str, str | None]] = [
    (r"鴛鴦湖|燕巢|鶯歌|鷺鷥潭|鵝鑾鼻|鳳林|龍潭|龍洞|松山|熊本", None),  # 地名
    (r"蝎虎|蠍虎|鱗趾虎", "reptile"), (r"海牛亞目|海蛞蝓|海兔", "invertebrate"), (r"藍綠菌", "other"),
    (r"蟲癭|蟻獅", "insect"), (r"細根|根系", "plant"),
]
EXTRA_PATTERNS: list[tuple[str, str]] = [
    (r"鴛鴦|毛腳燕|噪眉|鷓鴣|鳩|鸝|八哥|沙燕|卷尾|烏頭翁|鳶|鸊鷉|鷽|啄花", "bird"),
    (r"狼|猩猩|豪豬|靈長類|有蹄類|偶蹄|狒|白鼻心|麝香貓|非洲象|亞洲象|古象|大象|小獸|獸類|食肉目", "mammal"),
    (r"蟒|恐龍|鐮刀龍|竊蛋龍", "reptile"),
    (r"[鰍鮀鮈鰏鯡鯷鰺鯧鮋鯝鱊鰆鯙鱚鰈鮃鰨鱵鯒鯻鰱鱅鰂鮟鰤鰹鯓鱲鰶]|石賓|溪哥|苦花|鰟鮍|魨", "fish"),
    (r"蜻蛉|草蛉|螳蛉|螟|埋葬蟲|蠶|[鱗膜鞘雙直半襀毛纓]翅目|蜩|蠓", "insect"),
    (r"蟳|九孔|蛭|蛩|倍足|節肢動物|環節動物|腹足|頭足|螨|恙蟲|磷蝦|蚌|蜆|水螅|海鞘|蠕蟲|土壤動物|蝦蛄|蜷|小頭蟲|端腳|介形蟲|蜘|蚓|貧毛|囊舌目|喜陰蟲", "invertebrate"),
    (r"海草|莞草|泰來草|櫻草|冷杉|紅楠|黃杞|海茄苳|水筆仔|林木|樹幹|林隙|森林動態|凋落物|枯落物|浮游植物|矽藻|觀音座蓮|蘇鐵|水韭|檜|櫟|石葦|油點草", "plant"),
    (r"菌|原生動物|原生生物|有孔蟲", "other"),
]
EXTRA_EN_PATTERNS: list[tuple[str, str]] = [
    (r"\b(liocichla|ibis|babbler|laughingthrush|flycatcher|kingfisher|sparrow|myna|martin|nuthatch(es)?|pomatorhinus)s?\b", "bird"),
    (r"\b(vole|microtus|murine|balaenids?|odontocetes?|porcupines?|badgers?|wol(f|ves)|orangutans?|otters?|civets?|hystrix)\b", "mammal"),
    (r"\b(gekko|lepidodactylus|python|dinosaur|therizinosaur\w*|japalura|sphenomorphus|anolis)s?\b", "reptile"),
    (r"\b(\w+frogs?|bufo|buergeria)\b", "amphibian"),
    (r"\b(catfish|damsel?fish|anchov(y|ies)|mullets?|teleostei?|pomfrets?|trevally|herrings?|sardines?|groupers?|snappers?|wrasses?|liobagrus|parapercis|hagfish|bichirs?|icefish|\w+fishes)\b", "fish"),
    (r"\b(papilio|mantispids?|antlions?|myrmeleon|nicrophorus|spittlebugs?|elymnias)\b", "insect"),
    (r"\b(cuttlefish(es)?|gorgonians?|sea whips?|madrepora|euphausi\w*|krill|argyrod\w*|annelids?|gastropods?|nudibranchs?|cephalopods?|arthropods?|chiggers?|annelida|viviparid\w*)\b", "invertebrate"),
    (r"\b(thalassia|phytoplankton|machilus|primula|abies|fine roots?|nepenthes|macleaya)\b", "plant"),
    (r"\b(cyanobacteri\w*|bacterial|protists?)\b", "other"),
]


def _scan(text: str, extra: bool = False) -> list[tuple[int, str]]:
    """回傳 (出現位置, 分類群) 清單。extra=True 時用第二輪補充規則。"""
    if not text:
        return []
    hits: list[tuple[int, str]] = []
    masked = text
    for pat, g in (EXTRA_EXCEPTIONS if extra else EXCEPTIONS):
        for m in re.finditer(pat, masked):
            if g:
                hits.append((m.start(), g))
        masked = re.sub(pat, lambda m: "　" * len(m.group(0)), masked)
    for pat, g in (EXTRA_PATTERNS if extra else PATTERNS):
        for m in re.finditer(pat, masked):
            hits.append((m.start(), g))
    low = masked.lower()
    for pat, g in (EXTRA_EN_PATTERNS if extra else EN_PATTERNS):
        for m in re.finditer(pat, low):
            hits.append((m.start(), g))
    return sorted(hits)


def classify(r: dict) -> tuple[list[str], str | None, str | None]:
    """回傳 (分類群清單, 主要分類群, 依據來源 title|species|keywords|abstract，第二輪加上 +extra)。"""
    sources = [
        ("title", " ".join(filter(None, [r.get("title"), r.get("title_en")]))),
        ("species", " ".join(r.get("species") or [])),
        ("keywords", " ".join((r.get("keywords") or []) + (r.get("keywords_en") or []))),
        ("abstract", (r.get("abstract") or r.get("abstract_en") or "")[:160]),
    ]
    for extra in (False, True):
        for src, text in sources:
            if extra and src == "abstract":
                continue  # 補充規則比較寬，不用在摘要上
            hits = _scan(text, extra)
            if src == "title" and len({g for _, g in hits}) >= 3:
                return [], None, "multi"  # 題目列出三個以上類群：多類群研究，不硬標
            if src == "abstract":  # 摘要開頭只用來補動植物，避免背景敘述（例如疫情）被當成研究對象
                hits = [h for h in hits if h[1] != "other"]
            if hits:
                order = []
                for _, g in hits:
                    if g not in order:
                        order.append(g)
                return order, order[0], src + ("+extra" if extra else "")
    return [], None, None


def run(records: list[dict]) -> dict:
    stats = {"total": len(records), "tagged": 0, "by_source": {}, "by_group": {}}
    for r in records:
        groups, primary, src = classify(r)
        r["taxa"] = groups
        r["taxa_primary"] = primary
        r["taxa_source"] = src
        if primary:
            stats["tagged"] += 1
            stats["by_source"][src] = stats["by_source"].get(src, 0) + 1
            stats["by_group"][primary] = stats["by_group"].get(primary, 0) + 1
    return stats
