"""分類群標註（D1）：判斷每篇發表研究對象的分類群。

依據的優先順序：
1. 物種名（2026-12 起）：題目、物種欄位、關鍵字裡出現的物種名，依臺灣物種名錄 TaiCOL 的分類階層決定分類群。
   - 中文名對照表：data/extra/species/checklist/names.tsv（由 pipeline/tools/build_taxa_names.py 從 TaiCOL 物種檔案產生）
   - 學名與物種欄位：data/extra/species/paper_taxa.tsv、taxa.tsv（match_taicol.py 對 TaiCOL API 的比對結果）
   - 人工修正：corrections/taxa_names.tsv（同名異物、地名、題目裡的非研究對象）
   - 交叉驗證：data/extra/species/checklist/verify.tsv（pipeline/tools/verify_taxa_groups.py 以 TBN、GBIF 查核）。
     TaiCOL 的判定與另外兩個名錄都不同（conflict）時：兩者一致就改用它們的分類群，否則不採用這個名稱。
   這一層避免以字判斷的誤判，例如「黃魚鴞」的「魚」、「東方果實蠅」的「果實」、「食蟹獴」的「蟹」。
   題目裡的類群詞（「鳥類」「植物」「昆蟲」⋯）也一起列入，例如「臺灣獼猴對植物種子的散播」為哺乳類＋植物。
2. 關鍵字規則（原本的做法）：題目、物種欄位、關鍵字都找不到物種名時，才依字詞規則判斷（都沒有才看摘要開頭）。
   主要分類群同樣取最早出現的動物；「珊瑚礁」在有其他類群時視為棲地。

一篇可以有多個分類群；taxa_primary 取題目中最早出現的那一個（題目沒有時取物種欄位的第一個）。
比不到的不硬猜，留給「未標註」（首頁故事顯示為「其他」）。題目列出三個以上類群視為多類群研究，不標註。
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

from . import config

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
    "other": "真菌與微生物",
}

# 例外詞先處理：這些詞含有會誤判的字，直接指定分類群（或 None 表示忽略）
EXCEPTIONS: list[tuple[str, str | None]] = [
    # 血液寄生蟲多是原生生物（瘧原蟲、血變形蟲），要排在「寄生蟲」之前
    (r"血液寄生蟲|瘧原蟲|血孢子蟲|血變形蟲", "other"),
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
    # 名稱裡有別類群的字（2026-12 依 TaiCOL 校正時加入；物種名層通常已先處理）
    (r"魚鴞|魚鷹|魚狗", "bird"), (r"果實蠅|實蠅", "insect"), (r"食蟹獴", "mammal"), (r"蜓蜥", "reptile"),
    (r"共生藻", "plant"), (r"植物園|動植物|動物園", None), (r"青竹絲", "reptile"), (r"竹節蟲", "insect"),
    (r"石虎|雲豹|水獺|獺", "mammal"),
    # 2026-12 審查補充：名稱中含別類群單字（「貓頭鷹」的貓、「牛蛙」「蝸牛」的牛、「鰓蛭」的鰓）
    (r"貓頭鷹", "bird"), (r"牛蛙", "amphibian"), (r"蝸牛|海牛亞目|海牛|鰓蛭|鰓足|後鰓|裸鰓", "invertebrate"), (r"有螫", "insect"),
    (r"牛津|龍蝦洞|超級細菌", None), (r"蝠蠅|蝙蝠蠅", "insect"),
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
    (r"魚|鯛|鯉|鰻|鯊|鱸|鮭|鱒|鮪|鯖|鯽|鯰|鱧|鬥魚|鯔|鰕|鮨|仔稚魚|魚類", "fish"),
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
    (r"\b(treehopper|membracid\w*|leafhopper|planthopper|froghopper|spittlebug)s?\b", "insect"),
    (r"\b(fish|fishes|killifish|rivulus|kryptolebias|tilapia|goby|gobies|salmon|trout|eel|shark|ray|cichlid|guppy|medaka|zebrafish|minnow|carp|tuna|reef fish)\b", "fish"),
    (r"\b(insect|butterfl(y|ies)|moth|bee|wasp|ant|termite|beetle|weevil|firefl(y|ies)|dragonfl(y|ies)|damselfl(y|ies)|mosquito|fly|flies|drosophila|cicada|cricket|grasshopper|aphid|caterpillar|larva|larvae|stick insect|mantis|cockroach)s?\b", "insect"),
    (r"\b(spider|scorpion|mite|tick|centipede|millipede|crab|shrimp|prawn|crustacean|copepod|amphipod|isopod|barnacle|snail|slug|mollus[ck]|bivalve|oyster|clam|coral|anemone|jellyfish|sponge|sea urchin|sea cucumber|starfish|nematode|earthworm|leech|horseshoe crab|zooplankton|invertebrate)s?\b", "invertebrate"),
    (r"\b(plant|tree|seedling|seed|pollen|flower|fruit|leaf|leaves|moss|fern|alga|algae|seagrass|mangrove|grass|herb|shrub|vegetation|forest canopy)s?\b", "plant"),
    (r"\b(orthoptera|lepidoptera|coleoptera|hymenoptera|diptera|odonata|hemiptera|plecoptera|trichoptera|ephemeroptera|blattodea|mantodea|phasmatodea|\w+idae: \w+inae)\b", "insect"),
    (r"\b(araneae|acari|decapoda|gastropoda|bivalvia|cnidaria|scleractinia)\b", "invertebrate"),
    (r"\b(anura|caudata)\b", "amphibian"), (r"\b(squamata|testudines)\b", "reptile"),
    (r"\b(aves)\b", "bird"), (r"\b(chiroptera|rodentia|carnivora|cetacea)\b", "mammal"),
    (r"\b(fung(us|i)|bacteri(um|a)|microb(e|es|ial|iome)|virus(es)?|sars-cov-2|coronavirus(es)?|chytrid|pathogen|yeast)\b", "other"),
]


# 第二輪補充規則（2026-12，檢視首頁故事第五章「未標註分類群」後加入）：
# 只用在第一輪完全比不到類群的發表（且只看題目、物種與關鍵字，不看摘要），已標註的結果不受影響。
EXTRA_EXCEPTIONS: list[tuple[str, str | None]] = [
    (r"鴛鴦湖|燕巢|鶯歌|鷺鷥潭|鵝鑾鼻|鳳林|龍潭|龍洞|松山|熊本", None),  # 地名
    (r"海洋中的靈長類", None),  # 比喻頭足類
    (r"超級細菌|牛津|龍蝦洞", None),  # 議題、地名、技術名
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
    (r"\b(daphnia|cladocerans?|chelicerates?)\b", "invertebrate"), (r"\b(otoliths?)\b", "fish"),
    (r"\b(cuttlefish(es)?|gorgonians?|sea whips?|madrepora|euphausi\w*|krill|argyrod\w*|annelids?|gastropods?|nudibranchs?|cephalopods?|arthropods?|chiggers?|annelida|viviparid\w*)\b", "invertebrate"),
    (r"\b(thalassia|phytoplankton|machilus|primula|abies|fine roots?|nepenthes|macleaya)\b", "plant"),
    (r"\b(cyanobacteri\w*|bacterial|protists?)\b", "other"),
]


# 泛稱（「寄生蟲」）不搶主要分類群：位置往後推，題目裡有具名的宿主或其他動物時以它們為主
GENERIC = re.compile(r"寄生蟲")
GENERIC_SHIFT = 10 ** 5


def _scan(text: str, extra: bool = False) -> list[tuple[int, str]]:
    """回傳 (出現位置, 分類群) 清單。extra=True 時用第二輪補充規則。"""
    if not text:
        return []
    hits: list[tuple[int, str]] = []
    masked = text
    for pat, g in (EXTRA_EXCEPTIONS if extra else EXCEPTIONS):
        for m in re.finditer(pat, masked):
            if g:
                hits.append((m.start() + (GENERIC_SHIFT if GENERIC.fullmatch(m.group(0)) else 0), g))
        masked = re.sub(pat, lambda m: "　" * len(m.group(0)), masked)
    for pat, g in (EXTRA_PATTERNS if extra else PATTERNS):
        for m in re.finditer(pat, masked):
            hits.append((m.start(), g))
    low = masked.lower()
    for pat, g in (EXTRA_EN_PATTERNS if extra else EN_PATTERNS):
        for m in re.finditer(pat, low):
            hits.append((m.start(), g))
    return sorted(hits)


# ── 第 1 層：物種名 ──────────────────────────────────────────────

SPECIES_DIR = config.REPO / "data" / "extra" / "species"
NAME_FIXES = config.REPO / "corrections" / "taxa_names.tsv"
FISH_CLASSES = {"Actinopteri", "Chondrichthyes", "Elasmobranchii", "Holocephali", "Myxini", "Petromyzonti", "Sarcopterygii", "Cladistia"}
ALGAE_PHYLA = {"Ochrophyta", "Bacillariophyta", "Haptophyta", "Cryptista", "Miozoa"}


def taicol_group(kingdom: str, phylum: str, cls: str) -> str | None:
    """TaiCOL 的界、門、綱 → 網站的九個分類群（build_taxa_names.py 也用這個對應）。"""
    if kingdom == "Plantae":
        return "plant"
    if kingdom == "Animalia":
        return {"Aves": "bird", "Mammalia": "mammal", "Reptilia": "reptile", "Amphibia": "amphibian",
                "Insecta": "insect"}.get(cls) or ("fish" if cls in FISH_CLASSES else
                                                  None if phylum == "Chordata" and not cls else "invertebrate")
    if kingdom == "Chromista":
        return "plant" if phylum in ALGAE_PHYLA else "other"
    return "other" if kingdom else None


# 名稱後面接這些字時，是地名或棲地（「合歡山」「甘蔗田」「檳榔園」「紅檜造林地」「海草床」）或物質（「丁香油」），不是研究對象
# 「葡萄糖」「水飛薊素」「靈芝粉」「鳳梨農」也一樣
NOT_SUBJECT_AFTER = re.compile(r"(山|溪|湖|潭|埤|池|水庫|園|田|林(?!蛙)|純林|人工林|混合林|天然林|次生林|樣區|床|種植|造林|農|"
                               r"油|萃取|糖|素|酸|鹼|粉|酒|茶|港|鄉|村|島|嶼|橋|灣|坑|崙|寮|國家公園|保護區|保留區|農場)")
# 題目裡的類群詞：和物種名一起列入（不含單字，以免「竹筒」「果實」這類棲地、食物被當成研究對象）
GROUP_WORDS: list[tuple[str, str]] = [
    (r"鳥類|水鳥|猛禽|鳴禽|候鳥|雛鳥|燕雀目|鷸鴴", "bird"),
    (r"哺乳|獸類|蝙蝠|鼠類|[囓齧嚙]齒|靈長類|鯨豚|有蹄類|食肉目", "mammal"),
    (r"爬行|爬蟲|蛇類|蜥蜴|龜類|龜鱉|海龜", "reptile"),
    (r"兩棲|兩生|蛙類|蝌蚪|無尾目|無尾類", "amphibian"),
    (r"魚類|仔稚魚|稚魚|幼魚|魚群|魚種|魚卵", "fish"),
    (r"昆蟲|蝶類|蛾類|蟻類|蜂類|甲蟲|鱗翅目|鞘翅目|膜翅目|雙翅目|半翅目|直翅目|蜻蛉|螢火蟲", "insect"),
    (r"無脊椎|底棲生物|底棲動物|浮游動物|甲殼類|節肢動物|軟體動物|蜘蛛|螺類|貝類|蟹類|蝦類|珊瑚(?!礁)|海葵|水母", "invertebrate"),
    (r"植物|植群|植被|種子|花粉|樹種|林木|藻類", "plant"),
    (r"真菌|細菌|微生物|病毒|病原|菌根", "other"),
]


def _tsv(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return list(csv.DictReader(p.open(encoding="utf-8"), delimiter="\t"))


@lru_cache(maxsize=1)
def _verified() -> dict[tuple[str, str], str | None]:
    """交叉驗證判為 conflict 的名稱：(kind, 名稱) → 改用的分類群（None：不採用）。"""
    out: dict[tuple[str, str], str | None] = {}
    for r in _tsv(SPECIES_DIR / "checklist" / "verify.tsv"):
        if r["verdict"] != "conflict":
            continue
        votes = {g for g in (r["tbn_group"], r["gbif_group"]) if g and "|" not in g}
        out[(r["kind"], r["name"])] = votes.pop() if len(votes) == 1 else None
    return out


@lru_cache(maxsize=1)
def _names() -> tuple[dict[str, str | None], re.Pattern | None]:
    """中文名 → 分類群（None：人工標記為不判斷）。同名對到不同類群時：只有一個類群用它當正式名就取那個，否則不收。"""
    table: dict[str, str | None] = {}
    for r in _tsv(SPECIES_DIR / "checklist" / "names.tsv"):
        off = [g for g in r["off"].split(",") if g]
        alt = [g for g in r["alt"].split(",") if g]
        if len(off) == 1:
            table[r["name"]] = off[0]
        elif not off and len(alt) == 1 and len(r["name"]) >= 3:
            # 只有別名的兩字名稱多是地方俗名（魚的「紅衣」「老鼠」「油煙」），容易和一般詞彙撞名，不收
            table[r["name"]] = alt[0]
    for (kind, name), g in _verified().items():
        if kind == "dict" and name in table:
            table[name] = g
    for r in _tsv(NAME_FIXES):
        table[r["name"]] = None if r["group"] == "-" else r["group"]
    if not table:
        return {}, None
    # 只用含中文的名稱：純英文字母的別名（如「SAR」）會撞到題目裡的縮寫
    table = {k: v for k, v in table.items() if re.search(r"[\u3400-\u9fff]", k)}
    if not table:
        return {}, None
    keys = sorted(table, key=len, reverse=True)
    return table, re.compile("|".join(map(re.escape, keys)))


@lru_cache(maxsize=1)
def _matched() -> dict[str, list[tuple[str, str, str]]]:
    """每篇在 paper_taxa.tsv 中對到 TaiCOL 的名稱：id → [(來源, 原文名稱, 分類群)]（只取物種欄位與題目學名）。"""
    taxa = {r["taxon_id"]: r for r in _tsv(SPECIES_DIR / "taxa.tsv")}
    out: dict[str, list[tuple[str, str, str]]] = {}
    for r in _tsv(SPECIES_DIR / "paper_taxa.tsv"):
        t = taxa.get(r["taxon_id"])
        if r["status"] != "matched" or r["source"] not in ("species", "title_sci") or not t:
            continue
        g = taicol_group(t["kingdom"], t["phylum"], t["class"])
        if ("match", r["name_in_source"]) in _verified():
            # TaiCOL API 當初的比對與 TBN、GBIF 都不符（例如 Meles meles 被模糊比對成 Melo melo）
            g = _verified()[("match", r["name_in_source"])]
        if g:
            out.setdefault(r["id"], []).append((r["source"], r["name_in_source"], g))
    return out


def _mask_places(text: str) -> str:
    for pat, g in EXCEPTIONS + EXTRA_EXCEPTIONS:
        if g is None:
            text = re.sub(pat, lambda m: "　" * len(m.group(0)), text)
    return text


def _name_hits(text: str) -> tuple[list[tuple[int, str]], str]:
    """在文字中找物種名：回傳 ([(位置, 分類群)], 遮掉物種名後的文字)。長的名稱優先，不重疊。"""
    table, rx = _names()
    if not text or rx is None:
        return [], text
    text = _mask_places(text.replace("台", "臺"))
    found: list[tuple[int, int, str]] = []
    pos = 0
    while (m := rx.search(text, pos)):
        # 從這個位置起找最長的名稱（正規式的選擇項已依長度排序）
        found.append((m.start(), m.end(), m.group(0)))
        pos = m.end()
    hits: list[tuple[int, str]] = []
    masked = list(text)
    for i, (a, b, name) in enumerate(found):
        g = table.get(name)
        for k in range(a, b):
            masked[k] = "　"
        if g is None:
            continue
        if NOT_SUBJECT_AFTER.match(text, b):
            continue
        # 兩字名稱緊接著另一個物種名，是修飾語（例如「烏龜怪方蟹」）
        if b - a == 2 and i + 1 < len(found) and found[i + 1][0] == b:
            continue
        hits.append((a, g))
    return hits, "".join(masked)


# 「珊瑚礁」多半是棲地（「珊瑚礁魚類」「高位珊瑚礁林的梅花鹿」「珊瑚礁的微生物」）：
# 題目裡還有其他類群時，不把珊瑚礁算成無脊椎動物；只有珊瑚礁時（「珊瑚礁體檢」）才算。
REEF = re.compile(r"珊瑚礁|coral reefs?|reef", re.I)


def _drop_reef(hits: list[tuple[int, str]], text: str) -> list[tuple[int, str]]:
    spans = [(m.start(), m.end()) for m in REEF.finditer(text)]
    if not spans:
        return hits
    rest = [(p, g) for p, g in hits if not (g == "invertebrate" and any(a <= p < b for a, b in spans))]
    return rest or hits


def _group_words(text: str) -> list[tuple[int, str]]:
    return [(m.start(), g) for pat, g in GROUP_WORDS for m in re.finditer(pat, text)]


ANIMALS = {"bird", "mammal", "reptile", "amphibian", "fish", "insect", "invertebrate"}


def _order(hits: list[tuple[int, str]]) -> tuple[list[str], str]:
    """依位置排序去重；主要分類群取最早出現的動物類群（沒有動物才取植物或微生物）。
    研討會以動物為主，題目裡的植物常是棲地或食物（「柳杉人工林的藍腹鷴」「檳榔園的鳥類」）。"""
    order: list[str] = []
    for _, g in sorted(hits):
        if g not in order:
            order.append(g)
    return order, next((g for g in order if g in ANIMALS), order[0])


def _by_names(r: dict, sources: tuple[str, ...] = ("title", "species")) -> tuple[list[str], str | None, str | None] | None:
    """第 1 層：題目、物種欄位（或關鍵字）中的物種名。找不到任何物種名時回傳 None。"""
    BIG = 10 ** 6
    matched = _matched().get(r.get("id", ""), [])
    hits: list[tuple[int, str]] = []
    if "title" in sources:
        title = " ".join(filter(None, [r.get("title"), r.get("title_en")]))
        hits, masked = _name_hits(r.get("title") or "")
        # 題目學名（括號內的二名法）：依在題目中的位置排入
        for src, name, g in matched:
            if src == "title_sci":
                i = title.find(name)
                hits.append((i if i >= 0 else len(title), g))
    extra: list[tuple[int, str]] = []
    if "species" in sources:
        sp_hits, _ = _name_hits(" ".join(r.get("species") or []))
        extra += [(BIG + p, g) for p, g in sp_hits]
        extra += [(BIG * 2, g) for src, _, g in matched if src == "species"]
    if "keywords" in sources:
        kw_hits, _ = _name_hits(" ".join(r.get("keywords") or []))
        extra += [(BIG * 3 + p, g) for p, g in kw_hits]
    if not hits and not extra:
        return None
    src = "names:title" if hits else "names:species" if "species" in sources else "names:keywords"
    if "title" in sources:
        if not hits:
            masked = _mask_places(r.get("title") or "")
        # 題目裡其餘的類群詞，以及遮掉物種名之後還比得到的動物（例如「蘇鐵小灰蝶」的「蝶」、「啄花鳥」的「鳥」）
        hits += _group_words(masked)
        hits += [(p, g) for p, g in _scan(masked) if g in ANIMALS]
        hits = _drop_reef(hits, masked)
        # 題目列出三類以上動物：多類群研究，不硬標（植物、微生物常是棲地或食物，不算進來）
        if len({g for _, g in hits if g in ANIMALS}) >= 3:
            return [], None, "multi"
    order, primary = _order(hits + extra)
    return order, primary, src


# ── 第 2 層：關鍵字規則（找不到物種名時） ─────────────────────────────

def classify(r: dict) -> tuple[list[str], str | None, str | None]:
    """回傳 (分類群清單, 主要分類群, 依據來源)。
    依據來源：names:title|names:species|names:keywords（物種名）、title|species|keywords|abstract（關鍵字規則，第二輪加上 +extra）、multi。"""
    by_names = _by_names(r)
    if by_names is not None:
        return by_names
    sources = [
        ("title", " ".join(filter(None, [r.get("title"), r.get("title_en")]))),
        ("species", " ".join(r.get("species") or [])),
        ("keywords", " ".join((r.get("keywords") or []) + (r.get("keywords_en") or []))),
        ("abstract", (r.get("abstract") or r.get("abstract_en") or "")[:160]),
    ]
    # 先看題目、物種、關鍵字（一般規則、再補充規則），都沒有才看摘要開頭：
    # 題目裡的「紅毛猩猩」「小獸類」比摘要開頭的背景敘述可靠
    passes = [(False, s) for s in sources[:3]] + [(True, s) for s in sources[:3]] + [(False, sources[3])]
    for extra, (src, text) in passes:
        if src == "keywords" and not extra:
            kw = _by_names(r, ("keywords",))
            if kw is not None:
                return kw
        hits = _scan(text, extra)
        if src != "abstract":  # 摘要開頭的「珊瑚礁」常是調查海域的主體，保留
            hits = _drop_reef(hits, text)
        if src == "title" and len({g for _, g in hits if g in ANIMALS}) >= 3:
            return [], None, "multi"  # 題目列出三個以上類群：多類群研究，不硬標
        if src == "abstract":  # 摘要開頭只用來補動植物，避免背景敘述（例如疫情）被當成研究對象
            hits = [h for h in hits if h[1] != "other"]
            if len({g for _, g in hits if g in ANIMALS}) >= 3:
                return [], None, "multi"  # 摘要開頭列舉多個動物類群（例如流域關注物種盤點）
        if hits:
            # 主要分類群同第 1 層：取最早出現的動物（「內共生菌⋯沫蟬」「真菌感染螞蟻」以宿主動物為主）
            order, primary = _order(hits)
            return order, primary, src + ("+extra" if extra else "")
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
