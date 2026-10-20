"""研究主題分類（D3）：以原團隊的分類草案為基礎，整理成 13 類。

依題目、關鍵字的用詞計分，組別名稱當作輔助（原始組別常把多種主題合併成一組，
2021 年只有 O-A 這類代碼，所以不能只看組別）。一篇可以有多個主題，topic 取分數最高者。
"""

from __future__ import annotations

import re

TOPICS = {
    "behavior": "動物行為",
    "population": "族群生態與生活史",
    "community": "群聚、生態系與多樣性",
    "physiology": "生理與形態",
    "molecular": "分子生態與族群遺傳",
    "systematics": "分類、親緣與演化",
    "interaction": "物種交互作用",
    "conservation": "保育與經營管理",
    "global": "全球變遷與巨觀生態",
    "data": "公民科學與生態資訊",
    "education": "環境教育與人文",
    "industry": "生態產業與旅遊",
    "plant": "植物生態",
}

# 同分時的優先順序：越具體的主題越前面
PRIORITY = ["data", "education", "industry", "global", "molecular", "systematics", "interaction",
            "physiology", "behavior", "conservation", "population", "community", "plant"]

WORDS: dict[str, str] = {
    "behavior": r"行為|鳴叫|鳴聲|叫聲|求偶|擇偶|交配|育幼|親代|攻擊|領域|覓食|取食|社會性|社群|溝通|訊號|學習|動物認知|個性|警戒|防禦|擬態|偽裝|活動模式|作息|遷徙|洄游|歸巢|展示|behavio|mating|courtship|forag|signal|song|vocal|personality|cognit|learning|aggress|territor|parental|migrat",
    "population": r"族群|豐度|密度|存活|生活史|繁殖|生殖|性別比|年齡|成長|標放|再捕|population|demograph|life history|reproduct|surviv|abundance|density|growth",
    "community": r"群聚|多樣性|動物相|鳥類相|植物相|物種組成|生態系|食物網|營養階|穩定同位素|能量流|生物量|演替|棲地利用|棲地選擇|空間分布|分布|community|assemblage|diversity|ecosystem|food web|isotope|habitat use|distribution",
    "physiology": r"生理|代謝|體溫|溫度耐受|耐受|呼吸|荷爾蒙|激素|免疫|毒液|毒腺|毒素|酵素|視覺|聽覺|感覺|感官|形態|形質|骨骼|肌肉|飛行|運動力學|physiolog|metabol|thermal|hormon|immun|venom|toxin|vision|visual|morpholog|biomechan",
    "molecular": r"基因|遺傳|DNA|分子|轉錄體|基因體|微衛星|粒線體|定序|條碼|genetic|genom|transcriptom|DNA|molecular|microsatellite|mitochondri|barcod|sequenc",
    "systematics": r"分類|新種|新紀錄|親緣|系統發育|演化|化石|古生物|種化|物種界定|taxonom|new species|new record|phylogen|evolution|fossil|speciation|systematic|species delimitation",
    "interaction": r"傳粉|授粉|訪花|種子傳播|寄生|共生|宿主|寄主|植食|捕食|掠食|天敵|競爭|互利|食性|pollinat|seed dispers|parasit|symbio|host|herbivor|predat|mutualis|competition|diet",
    "conservation": r"保育|保護區|保護|復育|瀕危|稀有|外來種|入侵|經營管理|管理|路殺|救傷|收容|監測|資源調查|普查|干擾|衝突|移除|conservation|endangered|threatened|invasive|management|monitoring|restoration|roadkill|rescue",
    "global": r"氣候變遷|暖化|全球變遷|海洋酸化|極端氣候|巨觀|大尺度|物種分布模式|分布模式|海平面|climate|warming|global change|macroecolog|species distribution model",
    "data": r"公民科學|資料庫|生物多樣性資訊|開放資料|資料整合|自動相機|紅外線|相機陷阱|深度學習|機器學習|人工智慧|影像辨識|聲景|被動聲學|環境DNA|eDNA|citizen|database|camera trap|deep learning|machine learning|artificial intelligence|soundscape|acoustic monitoring",
    "education": r"教育|教學|課程|學生|學習成效|原住民|文化|社區|民眾|認知與態度|態度|問卷|博物館|education|teaching|curricul|student|indigenous|questionnaire|museum",
    "industry": r"生態旅遊|旅遊|產業|經濟|友善|綠色|生態系服務|觀光|農業|漁業|ecotour|touris|econom|ecosystem service|agricultur|fisher",
    "plant": r"植群|植被|植物群聚|森林結構|樹種組成|演替|vegetation|forest structure",
}

SESSION_MAP: list[tuple[str, str]] = [
    (r"公民科學|生物多樣性資料|資訊", "data"), (r"教育|綠色大學", "education"),
    (r"產業|旅遊|經濟|生態系服務", "industry"), (r"全球變遷|氣候", "global"),
    (r"分子|遺傳", "molecular"), (r"親緣|分類|演化|古生物|系統發育", "systematics"),
    (r"交互|互動", "interaction"), (r"生理", "physiology"), (r"行為|認知", "behavior"),
    (r"保育|經營管理|瀕危|濕地|溼地", "conservation"), (r"族群|生活史", "population"),
    (r"群聚|生態系|多樣性", "community"), (r"植物", "plant"),
]

_W = {k: re.compile(v, re.I) for k, v in WORDS.items()}


def classify(r: dict) -> tuple[list[str], str | None]:
    score: dict[str, float] = {}
    title = " ".join(filter(None, [r.get("title"), r.get("title_en")]))
    kw = " ".join((r.get("keywords") or []) + (r.get("keywords_en") or []))
    for k, pat in _W.items():
        s = 2 * len(pat.findall(title)) + len(pat.findall(kw))
        if s:
            score[k] = s
    sess = r.get("session") or ""
    for pat, k in SESSION_MAP:
        if re.search(pat, sess):
            score[k] = score.get(k, 0) + 1.0
    if r.get("taxa_primary") == "plant":
        score["plant"] = score.get("plant", 0) + 1
    if not score:
        return [], None
    order = sorted(score, key=lambda k: (-score[k], PRIORITY.index(k)))
    return order, order[0]


def run(records: list[dict]) -> dict:
    stats = {"tagged": 0, "by_topic": {}}
    for r in records:
        ts, t = classify(r)
        r["topics"] = ts
        r["topic"] = t
        if t:
            stats["tagged"] += 1
            stats["by_topic"][t] = stats["by_topic"].get(t, 0) + 1
    return stats
