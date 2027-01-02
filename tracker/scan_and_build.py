# -*- coding: utf-8 -*-
"""
扫描 D:\yx\KugouMusicDownloads 中的全部歌曲，以及 G:\VideoBuild 和 g:\g_bilibli_video 中的成品视频，
生成 song_video_tracker/data.js 供 index.html 离线加载。
"""

import hashlib
import json
import os
import re
from datetime import datetime

import app_paths

BASE_DIR = app_paths.RES_DIR
DATA_DIR = app_paths.DATA_DIR
CONFIG_FILE = os.path.join(DATA_DIR, "tracker_config.json")
OUTPUT_JS = os.path.join(DATA_DIR, "data.js")
SELF_DIR_NAME = os.path.basename(BASE_DIR)

DEFAULT_ROOTS = {
    "musicRoot": r"D:\yx\KugouMusicDownloads",
    "videoBuildRoot": r"G:\VideoBuild",
    "workspaceRoot": r"g:\g_bilibli_video",
    "biliProjRoot": r"D:\yx\bilibi_video",
}


def _resolve_root_path(val: str) -> str:
    raw = str(val or "").strip().strip('"')
    if not raw:
        return ""
    raw = os.path.expandvars(os.path.expanduser(raw))
    if not os.path.isabs(raw):
        raw = os.path.abspath(os.path.join(BASE_DIR, raw))
    return os.path.normpath(raw)


def get_roots_config() -> dict:
    raw_cfg = {}
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                raw_cfg = loaded
        except Exception:
            raw_cfg = {}

    env_map = {
        "musicRoot": "TRACKER_MUSIC_ROOT",
        "videoBuildRoot": "TRACKER_VIDEOBUILD_ROOT",
        "workspaceRoot": "TRACKER_WORKSPACE_ROOT",
        "biliProjRoot": "TRACKER_PROJ_ROOT",
    }

    res = {}
    for key, default_val in DEFAULT_ROOTS.items():
        env_val = os.environ.get(env_map[key], "").strip()
        if env_val:
            res[key] = _resolve_root_path(env_val)
        elif key in raw_cfg and str(raw_cfg.get(key) or "").strip():
            res[key] = _resolve_root_path(str(raw_cfg[key]))
        else:
            fallback = _resolve_root_path(default_val)
            if key == "biliProjRoot" and not os.path.exists(fallback):
                parent_dir = os.path.dirname(BASE_DIR)
                if parent_dir and os.path.isdir(parent_dir):
                    fallback = os.path.normpath(parent_dir)
            res[key] = fallback

    raw_extra = raw_cfg.get("extraVideoRoots")
    if raw_extra is None:
        env_extra = os.environ.get("TRACKER_EXTRA_VIDEO_ROOTS", "").strip()
        raw_extra = [x for x in env_extra.split(os.pathsep) if x.strip()] if env_extra else []
    elif isinstance(raw_extra, str):
        raw_extra = [x for x in re.split(r"[\r\n;]+", raw_extra) if x.strip()]
    elif not isinstance(raw_extra, list):
        raw_extra = []

    extra_roots = []
    seen_extra = set()
    for item in raw_extra:
        resolved = _resolve_root_path(str(item))
        if resolved:
            norm_key = os.path.normcase(resolved)
            if norm_key not in seen_extra:
                seen_extra.add(norm_key)
                extra_roots.append(resolved)
    res["extraVideoRoots"] = extra_roots
    return res


def _load_raw_config() -> dict:
    if os.path.isfile(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                return loaded
        except Exception:
            pass
    return {}


def _save_raw_config(cfg: dict) -> None:
    os.makedirs(os.path.dirname(CONFIG_FILE) or DATA_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_FILE)


def get_lan_config() -> dict:
    raw = _load_raw_config()
    return {
        "lanEnabled": bool(raw.get("lanEnabled", False)),
        "lanToken": str(raw.get("lanToken") or "").strip(),
    }


def save_lan_config(lan_enabled=None, lan_token=None) -> dict:
    existing = _load_raw_config()
    if lan_enabled is not None:
        existing["lanEnabled"] = bool(lan_enabled)
    if lan_token is not None:
        existing["lanToken"] = str(lan_token).strip()
    _save_raw_config(existing)
    return get_lan_config()


def save_roots_config(patch: dict) -> dict:
    existing = _load_raw_config()

    for key in DEFAULT_ROOTS:
        if key in patch:
            val = str(patch.get(key) or "").strip().strip('"')
            if val:
                existing[key] = val
            else:
                existing.pop(key, None)

    if "extraVideoRoots" in patch:
        raw_extra = patch.get("extraVideoRoots")
        if isinstance(raw_extra, str):
            items = [x.strip().strip('"') for x in re.split(r"[\r\n;]+", raw_extra) if x.strip().strip('"')]
        elif isinstance(raw_extra, list):
            items = [str(x or "").strip().strip('"') for x in raw_extra if str(x or "").strip().strip('"')]
        else:
            items = []
        dedup = []
        seen = set()
        for it in items:
            resolved = _resolve_root_path(it)
            key = os.path.normcase(resolved) if resolved else ""
            if key and key not in seen:
                seen.add(key)
                dedup.append(it)
        if dedup:
            existing["extraVideoRoots"] = dedup
        else:
            existing.pop("extraVideoRoots", None)

    if "lanEnabled" in patch:
        existing["lanEnabled"] = bool(patch.get("lanEnabled"))

    _save_raw_config(existing)
    return get_roots_config()


_INITIAL_ROOTS = get_roots_config()
MUSIC_ROOT = _INITIAL_ROOTS["musicRoot"]
VIDEOBUILD_ROOT = _INITIAL_ROOTS["videoBuildRoot"]
WORKSPACE_ROOT = _INITIAL_ROOTS["workspaceRoot"]
BILI_PROJ_ROOT = _INITIAL_ROOTS["biliProjRoot"]
EXTRA_VIDEO_ROOTS = _INITIAL_ROOTS["extraVideoRoots"]
SCAN_FOLDERS = ["中文歌", "日语歌", "纯音乐", "英文positive歌", "done_Msmv", "new_kgm"]
AUDIO_EXTS = {".mp3", ".flac", ".wav", ".m4a", ".kgg", ".kgm"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}

# 规范化合并同一首歌的不同命名格式
CANONICAL_ALIASES = {
    "南屏晚钟 (Live)-华晨宇&苏诗丁": "华晨宇、苏诗丁 - 南屏晚钟 (Live)",
    "杀破狼-哥哥妹妹": "哥哥妹妹 - 杀破狼",
}

# 显式视频 -> 歌曲映射（针对缩写、别名、中文译名或单字歌名等不易模糊匹配的情况）
# key: 视频文件名或子串(小写), value: 规范歌名(或其唯一子串)
EXPLICIT_VIDEO_RULES = [
    ("guiano、花譜 - 花", "Guiano、花譜 - 花 (feat. 花譜)"),
    ("hachi_夏灯篭", "HACHI - 夏灯篭"),
    ("hachi_八月の蛍", "HACHI - 八月の蛍 (八月的萤火虫)"),
    ("radwimps_夢灯籠", "RADWIMPS - 夢灯籠 (梦灯笼)"),
    ("radwimps_なんでもないや", "RADWIMPS - なんでもないや (没什么大不了)(Movie edit.)"),
    ("radwimps_前前前世", "RADWIMPS - 前前前世 (Movie ver.)"),
    ("radwimps_大丈夫", "RADWIMPS - 大丈夫 (Movie edit)"),
    ("radwimps_sparkle_english", "RADWIMPS - Sparkle (English ver.)"),
    ("radwimps - dream lantern", "RADWIMPS - Dream lantern (English ver.)"),
    ("radwimps、十明_すずめ", "RADWIMPS、十明 - すずめ (铃芽)(feat.十明)"),
    ("call your name", "澤野弘之、R!N#Gemie - Call your name (Gv)"),
    ("ram_wire_僕らの手には何もないけど", "RAM WIRE - 僕らの手には何もないけど、 (尽管我们的手中空无一物)"),
    ("tayori_夢遊", "tayori - 夢遊"),
    ("生命线_钢琴治愈_成片", "Diary - 生命线 (钢琴治愈)"),
    ("minamo-ゆかな", "minamo-ゆかな"),
    ("勋章-鹿晗", "勋章-鹿晗"),
    ("野火-姚六一", "野火-姚六一"),
    ("逐浪 - 津静公路", "逐浪 - 津静公路No.26&瘪"),
    ("花譜、佐倉綾音_あさひ", "花譜、佐倉綾音 - あさひ (朝日)"),
    ("谭渊 - 知我", "谭渊 - 知我 (寻我)"),
    ("meja_always with me", "Meja - いつも何度でも"),
    ("hillsong_young_free_wake", "Hillsong Young & Free - Wake (Studio)"),
    ("there_for_you_haluna", "Halüna、Le Bober - There For You"),
    ("something_just_like_this_megamix", "AnDyWuMUSICLAND - Something Just Like This (Megamix)"),
    ("difficult_jay_bombay", "Jay Bombay、NEIMY - Difficult"),
    ("forester_madeline_heart", "Forester、madeline - Heart"),
    ("ivory_tower", "澤野弘之、SennaRin - IVORY TOWER (feat. SennaRin)"),
    ("viva_la_vida", "Coldplay - Viva La Vida"),
    ("blue_治愈系动漫风景", "澤野弘之 - Blue (3-6)"),
    ("love_is_expensive", "Harrk Kendall - Love Is Expensive (Downtone version)"),
    ("afang_空山野马", "AFang - 空山野马 (纯音乐)"),
    ("wolves_mv", "Selena Gomez、Marshmello - Wolves"),
    ("ヒバナ_フローリア", "ヒバナ - フローリア (Floria)"),
    ("aozorafantasii_sea_of_stars", "aozorafantasii - Sea of Stars"),
    ("more_than_words_羊文学", "羊文学 - more than words"),
    ("aimer_refrain", "Aimer - Ref#rain"),
    ("daoko_米津玄師_打上花火", "米津玄師、Daoko - 打上花火"),
    ("ヨルシカ_だから僕は音楽を辞めた", "ヨルシカ - だから僕は音楽を辞めた (所以我放弃了音乐)"),
    ("ヨルシカ_老人と海", "ヨルシカ - 老人と海 (The Old Man and the Sea)"),
    ("ラブリーサマーちゃん_ルミネセンス", "ラブリーサマーちゃん - ルミネセンス (冷光)"),
    ("白色海岸_生命是一场绚烂的浪费", "白色海岸The White Coast - 生命是一场绚烂的浪费 (All The Way Out)"),
    ("superficiallove", "Karim Mika、Gabs - Superficial Love"),
    ("plastic_panorama", "Postiljonen - Plastic Panorama"),
    ("when_you_were_here_arforest", "Various Artists、ARForest - When You Were Here"),
    ("hope_is_the_thing_with_feathers", "知更鸟、HOYO-MiX、Chevy - 希望有羽毛和翅膀 (Hope Is the Thing With Feathers)"),
    ("leave_me_out", "July Child - Leave Me Out"),
    ("vicetone_nevada", "Vicetone、Cozi Zuehlsdorff - Nevada"),
    ("when_you_were_mine", "Hayd - When You Were Mine"),
    ("hollow_coves_coastline", "Hollow Coves - Coastline"),
    ("forever_yours_california", "Kaluma、NEA EINI、Yann Mul...arto、Charlie Gustavsson - Forever Yours (California)"),
    ("come back to me (mike rizzo", "Come Back To Me (Mike Rizzo Radio Edit)-宇多田ヒカル"),
    ("come back to me-utada", "Come Back To Me-Utada"),
    ("cry for me (feat. ami)-michita", "Cry For Me (feat. Ami)-Michita"),
    ("i wish my mind would shut up", "I Wish My Mind Would Shut Up-Ivoris"),
    ("all we know-the chainsmokers", "All We Know-The Chainsmokers&Phoebe Ryan"),
    ("be me-doul", "BE ME-Doul"),
    ("cage-tielle", "Cage-Tielle&泽野弘之"),
    ("is it just me", "Is It Just Me？(Explicit)-Sasha Alex Sloan"),
    ("ticking away", "TICKING AWAY (VCT ANTHEM 2023) (流光似箭)-Grabbitz&无畏契约&bbno$"),
    ("written in the stars", "Written in the Stars - 元气牛油果"),
    ("she_her_her_hers_episode_33", "She Her Her Hers - Episode 33"),
    ("华晨宇_好想爱这个世界啊", "华晨宇 - 好想爱这个世界啊"),
    ("angus & julia stone - chateau", "Angus & Julia Stone - Chateau (Acoustic)"),
    ("hayden calnin - warm with you", "Hayden Calnin - Warm with You"),
    ("imagine dragons_believer", "Imagine Dragons - Believer"),
    ("queen_we will rock you", "Queen - We Will Rock You"),
    ("ryan gosling、emma stone_city of stars", "Ryan Gosling、Emma Stone - City Of Stars"),
    ("sunken boat沉舟乐队", "Sunken Boat沉舟乐队 - 就让我坠入海底 (Sink Into A Deep Sea)"),
    ("南屏晚钟", "华晨宇、苏诗丁 - 南屏晚钟 (Live)"),
    ("告五人 - 不具名的花", "告五人 - 不具名的花"),
    ("告五人 - 从未见过的海", "告五人 - 从未见过的海"),
    ("告五人 - 夜里无星", "告五人 - 夜里无星"),
    ("告五人_在这座城市遗失了你", "告五人 - 在这座城市遗失了你"),
    ("告五人_爱人错过", "告五人 - 爱人错过"),
    ("杀破狼_哥哥妹妹", "哥哥妹妹 - 杀破狼"),
    ("橘子海_夏日漱石", "橘子海 - 夏日漱石 (Summer Cozy Rock)"),
    ("蜡笔小心carrie - dream2020", "蜡笔小心Carrie - Dream2020"),
    ("坠落星空 (合唱版)", "阮言Ruany、小先生 - 坠落星空 (合唱版)"),
]


def norm_stem(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    stem = re.sub(r"\(\d+\)$", "", stem).strip()
    return CANONICAL_ALIASES.get(stem, stem)


def parse_artist_title(stem: str):
    if " - " in stem:
        a, t = stem.split(" - ", 1)
        return a.strip(), t.strip()
    if "-" in stem:
        # Handle reversed Title-Artist downloaded from Kugou
        reversed_titles = {
            "All We Know", "BE ME", "Cage", "Come Back To Me (Mike Rizzo Radio Edit)",
            "Come Back To Me", "Cry For Me (feat. Ami)", "I Wish My Mind Would Shut Up",
            "Is It Just Me？(Explicit)", "minamo", "TICKING AWAY (VCT ANTHEM 2023) (流光似箭)",
            "勋章", "野火", "南屏晚钟 (Live)", "杀破狼",
        }
        left, right = stem.split("-", 1)
        if left.strip() in reversed_titles:
            return right.strip(), left.strip()
        return left.strip(), right.strip()
    return "", stem.strip()


def classify_smart(stem: str, folders: set) -> str:
    s_low = stem.lower()

    # 1. 日语 / 动漫原声 / 日系唱见
    jp_keywords = [
        "radwimps", "aimer", "hachi", "tayori", "ram wire", "majiko", "kain、",
        "aozorafantasii", "silent siren", "she her her hers", "meja", "utada", "宇多田",
        "澤野弘之", "泽野弘之", "sawanohiroyuki", "ゆかな", "花譜", "花谱", "佐倉綾音",
        "米津玄師", "羊文学", "猫瑾", "羽生まゐご", "鎖那", "高瀬統也", "當山みれい",
        "佐藤千亜妃", "吐息", "ヒバナ", "ヨルシカ", "ラブリーサマーちゃん", "ユイカ",
        "こはならむ", "あれくん", "akie秋绘", "lefty hand cream", "dr.phonk - 幹物女",
        "doul", "michita", "moumoon",
    ]
    if "日语歌" in folders or re.search(r"[\u3040-\u30ff]", stem) or any(k in s_low for k in jp_keywords):
        # Note: pure instrumental Sawano/Japanese piano stays in instrumental if it's in 纯音乐
        if "纯音乐" in folders and not any(k in s_low for k in ["vocal", "feat"]):
            pass
        else:
            return "日语歌曲 · 动漫原声"

    # 2. 纯音乐拆分：钢琴治愈 vs 氛围/影视游戏配乐/Phonk/纯电音
    if "纯音乐" in folders and "中文歌" not in folders and "英文positive歌" not in folders:
        ambient_elec_keywords = [
            "phonk", "andrew prahlow", "toby fox", "undertale", "arforest", "澤野弘之",
            "徐梦圆", "tobu", "vexento", "tez cadey", "the chemical brothers",
            "roger subirana", "flawed mangoes", "aesttc", "elzio", "vøJ".lower(), "vzeus",
            "hazy year", "prodbymend", "proy mend", "prog monster", "ray-x",
            "jacoo", "ian post", "clear sky", "cr3.", "djsouta", "dj onesay", "dr.phonk",
            "bootleg", "remix", "radio edit", "slowed", "梦核", "白噪音", "海浪", "rain sound",
            "sleepy times", "sleep music", "luchangsheng", "星游记", "fight song", "london music",
            "stranger things", "dragon tongue", "two", "the sound rocket", "gaxo", "be alone",
            "lazer boomerang", "slipfunc", "xeuphoria", "20001s1", "jellyrose",
        ]
        if any(k in s_low for k in ambient_elec_keywords):
            return "纯音乐 · 配乐 / 电音 / 氛围"
        return "纯音乐 · 钢琴 / 治愈轻音乐"

    # 3. 欧美电音 / 游戏燃曲 / 励志节奏
    edm_game_keywords = [
        "vicetone", "martin garrix", "chainsmokers", "illenium", "halüna", "anthony keyrouz",
        "romy wave", "krista marina", "arc north", "karim mika", "postiljonen", "jay bombay",
        "hoang、alisa", "frank walker", "kastra", "michael calf", "thimlife", "andywumusicland",
        "dream tunes", "ray-x", "hoyo-mix", "知更鸟", "茶理理", "英雄联盟", "legends never die",
        "ticking away", "无畏契约", "hillsong", "simply worship", "frogmonster", "kaluma",
        "元气牛油果", "written in the stars", "ivory tower", "imagine dragons", "queen - we will rock",
        "shakira", "auli'i cravalho", "lunity", "陈淑婷kelsichen", "spotlight", "蔡徐坤",
    ]
    if any(k in s_low for k in edm_game_keywords):
        return "欧美电音 · 游戏 / 燃曲"

    # 4. 英文流行 / 民谣 / 抒情
    en_pop_keywords = [
        "taylor swift", "billie eilish", "lana del rey", "troye sivan", "ed sheeran",
        "carly rae jepsen", "avril lavigne", "coldplay", "onerepublic", "westlife",
        "justin bieber", "b.o.b", "boyce avenue", "angus & julia stone", "hollow coves",
        "hayd", "hayden calnin", "sasha alex sloan", "selena gomez", "marshmello",
        "gracie abrams", "ryan gosling", "ryan mack", "galen crew", "i don't like mirrors",
        "ivoris", "lukas graham", "madilyn", "matilda", "morgan wallen", "one direction",
        "phoebe ryan", "rasmus faber", "russian red", "skyler", "tom rosenthal",
        "tove styrke", "us the duo", "wild", "zwette", "alexander 23", "allie moss",
        "anthem lights", "anthony gonzalez", "aron wright", "cody fry", "daniel seavey",
        "ehrling", "ellem", "finley & mark", "forester", "girl in red", "groove coverage",
        "haru、chanyeong", "jaymes young", "jigglepuff", "joy williams", "july child",
        "lxy7", "måns zelmerlöw", "skylar grey", "young rising sons", "_yyu", "aesttc",
        "七元 - ", "安依甜", "果味纯氧", "樱木", "艺落", "网络歌手 - take me hand",
        "双笙 (陈元汐)、封茗囧菌 - we", "森冬 - dried out", "驼儿 - common love",
        "蜡笔小心carrie - dream2020", "乃万nineone - i don't",
    ]
    if "英文positive歌" in folders or not re.search(r"[\u4e00-\u9fff]", stem) or any(k in s_low for k in en_pop_keywords):
        return "英文流行 · 民谣 / 励志"

    # 5. 国风古韵 / 二次元中文 / 仙侠影视
    guofeng_keywords = [
        "双笙", "封茗囧菌", "hanser", "星尘", "洛尘鞅", "谭渊", "音阙诗听", "鬼卞", "银临",
        "魏虎虎", "哥哥妹妹 - 杀破狼", "胡歌", "刘宇宁", "尘ah.", "王力宏 - 天地龙鳞",
        "缘分一道桥", "王菲 - 水调歌头", "福禄寿", "京剧猫", "赛尔号", "何凝霜",
        "小嫦娥", "棠梨煎雪", "世末歌者", "声声慢", "霜雪千年", "红昭愿", "戏文姑娘",
        "芳华慢", "时光卷轴", "笛月", "梅花诫", "山鬼", "岁神行春令", "干物女",
        "小小怪下士", "樱花草", "京剧", "金玉良缘", "张碧晨 - 年轮",
    ]
    if any(k in s_low for k in guofeng_keywords):
        return "国风古韵 · 中文二次元"

    # 6. 华语乐队 / 独立民谣 / 说唱
    indie_band_keywords = [
        "告五人", "橘子海", "沉舟乐队", "sunken boat", "康士坦的变化球", "逃跑计划",
        "犬儒乐队", "南青乐队", "赵雷", "吴垚滔", "拂言", "姚六一", "津静公路",
        "乃万", "新秀", "焦迈奇", "徐秉龙", "沈以诚", "门图",
        "绿皮火车", "马里奥", "一颗狼星", "孟维来", "曹方", "朴树",
    ]
    if any(k in s_low for k in indie_band_keywords):
        return "华语乐队 · 独立民谣"

    # 7. 默认：华语流行 · 经典抒情
    return "华语流行 · 经典抒情"


def make_video_entry(filename: str, rel_path: str, full_path: str, source: str) -> dict:
    try:
        ts = float(os.path.getmtime(full_path))
        mtime_str = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    except OSError:
        ts = 0.0
        mtime_str = ""
    return {
        "filename": filename,
        "rel_path": rel_path,
        "full_path": full_path,
        "source": source,
        "mtimeTs": ts,
        "mtime": mtime_str,
    }


def _has_any_file(proj_dir: str, folder_names) -> bool:
    for name in folder_names:
        sub = os.path.join(proj_dir, name)
        if not os.path.isdir(sub):
            continue
        try:
            for entry in os.scandir(sub):
                if entry.is_file():
                    return True
                if entry.is_dir():
                    for sub_entry in os.scandir(entry.path):
                        if sub_entry.is_file():
                            return True
        except OSError:
            pass
    return False


def find_cover_path(proj_dir: str) -> str:
    if not proj_dir or not os.path.isdir(proj_dir):
        return ""
    try:
        files = sorted(
            f for f in os.listdir(proj_dir)
            if "封面" in f and os.path.isfile(os.path.join(proj_dir, f))
        )
    except OSError:
        return ""
    jpgs = [f for f in files if os.path.splitext(f)[1].lower() in {".jpg", ".jpeg"}]
    if jpgs:
        return os.path.join(proj_dir, jpgs[0])
    pngs = [f for f in files if os.path.splitext(f)[1].lower() == ".png"]
    if pngs:
        return os.path.join(proj_dir, pngs[0])
    return ""


COVER_IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def find_video_cover_path(vid_path: str, song_obj=None, extra_cover_dirs=None) -> str:
    if vid_path:
        vdir = os.path.dirname(vid_path)
        vstem = os.path.splitext(os.path.basename(vid_path))[0].lower()
        if os.path.isdir(vdir):
            try:
                entries = sorted(os.listdir(vdir))
            except OSError:
                entries = []
            imgs = [
                f for f in entries
                if os.path.splitext(f)[1].lower() in COVER_IMG_EXTS
                and os.path.isfile(os.path.join(vdir, f))
            ]
            # 1. Exact stem or <stem>_cover / <stem>_封面 match in same folder
            stem_prefixes = (
                vstem,
                f"{vstem}_cover",
                f"{vstem}-cover",
                f"{vstem} cover",
                f"{vstem}_封面",
                f"{vstem}-封面",
                f"{vstem}封面",
            )
            for fn in imgs:
                fstem = os.path.splitext(fn)[0].lower()
                if fstem in stem_prefixes:
                    return os.path.join(vdir, fn)

            # 2. Dedicated folder containing only this video (or project root / output/)
            vids_in_dir = [
                f for f in entries
                if os.path.splitext(f)[1].lower() in VIDEO_EXTS
                and os.path.isfile(os.path.join(vdir, f))
            ]
            if len(vids_in_dir) <= 1:
                for fn in imgs:
                    fl = fn.lower()
                    if "封面" in fl or "cover" in fl:
                        return os.path.join(vdir, fn)

            # 3. Parent directory cover when video sits in .../output/<video>
            if os.path.basename(vdir).lower() == "output":
                parent_cover = find_cover_path(os.path.dirname(vdir))
                if parent_cover:
                    return parent_cover

    if song_obj and song_obj.get("coverPath"):
        cp = song_obj["coverPath"]
        if os.path.isfile(cp):
            return cp

    if extra_cover_dirs and vid_path:
        vstem_raw = os.path.splitext(os.path.basename(vid_path))[0]
        matched_dir = match_proj_dir(vstem_raw, extra_cover_dirs)
        if matched_dir:
            cp = find_cover_path(matched_dir)
            if cp:
                return cp
    return ""


def detect_pipeline(proj_dir: str, has_matched_video: bool = False) -> dict:
    work_dir = os.path.join(proj_dir, "work")
    has_work = os.path.isdir(work_dir)

    def in_work(name: str) -> bool:
        return has_work and os.path.isfile(os.path.join(work_dir, name))

    try:
        entries = os.listdir(proj_dir)
    except OSError:
        entries = []

    root_files = [f for f in entries if os.path.isfile(os.path.join(proj_dir, f))]
    cover_files = [
        f for f in root_files
        if "封面" in f and os.path.splitext(f)[1].lower() in {".jpg", ".jpeg", ".png"}
    ]
    root_videos = [
        f for f in root_files
        if os.path.splitext(f)[1].lower() in VIDEO_EXTS
    ]

    analyze_done = in_work("audio_analysis.json") or in_work("lyrics.lrc")
    search_done = in_work("bili_candidates.json")
    clips_done = in_work("clips_manifest.json")
    clips_partial = (not clips_done) and _has_any_file(proj_dir, ("raw_clips", "screening_sheets"))
    subs_done = in_work("subtitles_manifest.json")
    render_done = in_work("final_timeline.json") or in_work("base_video.mp4")
    render_partial = (not render_done) and os.path.isfile(os.path.join(proj_dir, "step5_render.py"))
    cover_done = len(cover_files) > 0
    final_done = len(root_videos) > 0 or has_matched_video

    steps = [
        {"key": "analyze", "label": "分析", "done": analyze_done, "partial": False},
        {"key": "search", "label": "搜素材", "done": search_done, "partial": False},
        {"key": "clips", "label": "下载筛选", "done": clips_done, "partial": clips_partial},
        {"key": "subs", "label": "字幕", "done": subs_done, "partial": False},
        {"key": "render", "label": "渲染", "done": render_done, "partial": render_partial},
        {"key": "cover", "label": "封面", "done": cover_done, "partial": False},
        {"key": "final", "label": "成品", "done": final_done, "partial": False},
    ]

    done_count = sum(1 for st in steps if st["done"])
    next_label = next((st["label"] for st in steps if not st["done"]), "已完成")

    mtimes = []
    for p in [proj_dir, work_dir] + [os.path.join(proj_dir, f) for f in root_files]:
        try:
            if os.path.exists(p):
                mtimes.append(os.path.getmtime(p))
        except OSError:
            pass
    if has_work:
        try:
            for wf in os.scandir(work_dir):
                if wf.is_file():
                    mtimes.append(wf.stat().st_mtime)
        except OSError:
            pass
    latest_ts = max(mtimes) if mtimes else 0.0
    last_modified = datetime.fromtimestamp(latest_ts).strftime("%Y-%m-%d %H:%M") if latest_ts > 0 else ""

    return {
        "steps": steps,
        "doneCount": done_count,
        "total": len(steps),
        "nextLabel": next_label,
        "lastModified": last_modified,
    }


def match_proj_dir(stem: str, proj_dict: dict) -> str:
    if stem in proj_dict:
        return proj_dict[stem]
    s_norm = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", stem.lower())
    for d_name, d_path in proj_dict.items():
        d_norm = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", d_name.lower())
        if d_norm == s_norm or (len(d_norm) >= 6 and (d_norm in s_norm or s_norm in d_norm)):
            return d_path
    return ""


LAST_SCAN_INFO = {}


def compute_content_hash(payload: dict) -> str:
    core = {
        "songs": payload.get("songs", []),
        "allVideos": payload.get("allVideos", []),
        "unmatchedVideos": payload.get("unmatchedVideos", []),
        "extraVideoRoots": payload.get("extraVideoRoots", []),
    }
    raw = json.dumps(core, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def read_existing_data(js_path: str = OUTPUT_JS) -> dict:
    if not os.path.isfile(js_path):
        return {}
    try:
        with open(js_path, "r", encoding="utf-8") as f:
            txt = f.read().strip()
        if "=" not in txt:
            return {}
        raw_json = txt[txt.index("=") + 1:].strip().rstrip(";").strip()
        return json.loads(raw_json)
    except Exception:
        return {}


def scan_all(force_write: bool = True, quiet: bool = False):
    global MUSIC_ROOT, VIDEOBUILD_ROOT, WORKSPACE_ROOT, BILI_PROJ_ROOT, EXTRA_VIDEO_ROOTS
    roots_cfg = get_roots_config()
    MUSIC_ROOT = roots_cfg["musicRoot"]
    VIDEOBUILD_ROOT = roots_cfg["videoBuildRoot"]
    WORKSPACE_ROOT = roots_cfg["workspaceRoot"]
    BILI_PROJ_ROOT = roots_cfg["biliProjRoot"]
    EXTRA_VIDEO_ROOTS = roots_cfg.get("extraVideoRoots") or []

    songs = {}
    for fl in SCAN_FOLDERS:
        folder_path = os.path.join(MUSIC_ROOT, fl)
        if not os.path.exists(folder_path):
            continue
        for root, _, files in os.walk(folder_path):
            for f in files:
                ext = os.path.splitext(f)[1].lower()
                if ext in AUDIO_EXTS:
                    stem = norm_stem(f)
                    rel_path = os.path.relpath(os.path.join(root, f), MUSIC_ROOT)
                    entry = songs.setdefault(
                        stem,
                        {
                            "id": stem,
                            "folders": set(),
                            "audio_files": [],
                            "videos": [],
                        },
                    )
                    entry["folders"].add(fl)
                    entry["audio_files"].append(rel_path)

    # Scan finished videos in VideoBuild & workspace
    raw_videos = []
    if VIDEOBUILD_ROOT and os.path.exists(VIDEOBUILD_ROOT):
        for root, _, files in os.walk(VIDEOBUILD_ROOT):
            rel = os.path.relpath(root, VIDEOBUILD_ROOT)
            if "生成好的成品视频" in rel or "有字幕的可升级" in rel or rel == "aiProfile视频":
                for f in files:
                    if os.path.splitext(f)[1].lower() in VIDEO_EXTS:
                        raw_videos.append(
                            make_video_entry(
                                f,
                                os.path.join(rel, f),
                                os.path.join(root, f),
                                VIDEOBUILD_ROOT,
                            )
                        )

    if WORKSPACE_ROOT and os.path.exists(WORKSPACE_ROOT):
        for d in os.listdir(WORKSPACE_ROOT):
            op = os.path.join(WORKSPACE_ROOT, d, "output")
            if os.path.isdir(op):
                for f in os.listdir(op):
                    if os.path.splitext(f)[1].lower() in VIDEO_EXTS:
                        raw_videos.append(
                            make_video_entry(
                                f,
                                os.path.join(d, "output", f),
                                os.path.join(op, f),
                                WORKSPACE_ROOT,
                            )
                        )

    # Scan cover folders in G:\VideoBuild\video图片 (moved/archived song project covers)
    video_pic_dirs = {}
    if VIDEOBUILD_ROOT:
        vp_root = os.path.join(VIDEOBUILD_ROOT, "video图片")
        if os.path.isdir(vp_root):
            try:
                for d in os.listdir(vp_root):
                    full_d = os.path.join(vp_root, d)
                    if os.path.isdir(full_d) and d not in {"Archive_video_proj", "arXiv_video", "arXiv_video_proj", "font_script", "test_cases"}:
                        video_pic_dirs[d] = full_d
                vp_arch = os.path.join(vp_root, "Archive_video_proj")
                if os.path.isdir(vp_arch):
                    for d in os.listdir(vp_arch):
                        full_d = os.path.join(vp_arch, d)
                        if os.path.isdir(full_d) and d not in video_pic_dirs:
                            video_pic_dirs[d] = full_d
            except OSError:
                pass

    # Scan finished videos & active/archived project folders in BILI_PROJ_ROOT
    active_proj_dirs = {}
    archived_proj_dirs = {}
    if BILI_PROJ_ROOT and os.path.exists(BILI_PROJ_ROOT):
        skip_parts = {"raw_clips", "work", "raw", "tmp", "clips", "src_downloads", "chapters", "song_video_tracker", "a_song_video_tracker", SELF_DIR_NAME, "Archive_video_proj", "arXiv_video"}
        for root, dirs, files in os.walk(BILI_PROJ_ROOT):
            rel = os.path.relpath(root, BILI_PROJ_ROOT)
            parts = [] if rel == "." else rel.split(os.sep)
            if any(p in skip_parts for p in parts):
                dirs[:] = []
                continue
            for f in files:
                if os.path.splitext(f)[1].lower() in VIDEO_EXTS:
                    raw_videos.append(
                        make_video_entry(
                            f,
                            os.path.join(rel, f) if rel != "." else f,
                            os.path.join(root, f),
                            BILI_PROJ_ROOT,
                        )
                    )

        non_song_dirs = {"Archive_video_proj", "arXiv_video", "audio", "fonts", "font_script", "__pycache__", "song_video_tracker", "a_song_video_tracker", SELF_DIR_NAME}
        for d in os.listdir(BILI_PROJ_ROOT):
            full_d = os.path.join(BILI_PROJ_ROOT, d)
            if os.path.isdir(full_d) and d not in non_song_dirs:
                active_proj_dirs[d] = full_d

        archive_root = os.path.join(BILI_PROJ_ROOT, "Archive_video_proj")
        if os.path.isdir(archive_root):
            for d in os.listdir(archive_root):
                full_d = os.path.join(archive_root, d)
                if os.path.isdir(full_d):
                    archived_proj_dirs[d] = full_d

    # Scan ALL material/video files inside user-added extraVideoRoots
    seen_video_paths = {os.path.normcase(os.path.abspath(v["full_path"])) for v in raw_videos}
    for extra_root in EXTRA_VIDEO_ROOTS:
        if not extra_root or not os.path.isdir(extra_root):
            continue
        for root, _, files in os.walk(extra_root):
            rel_dir = os.path.relpath(root, extra_root)
            for f in files:
                if os.path.splitext(f)[1].lower() not in VIDEO_EXTS:
                    continue
                full_p = os.path.join(root, f)
                norm_p = os.path.normcase(os.path.abspath(full_p))
                if norm_p in seen_video_paths:
                    continue
                seen_video_paths.add(norm_p)
                rel_p = f if rel_dir == "." else os.path.join(rel_dir, f)
                entry = make_video_entry(f, rel_p, full_p, extra_root)
                entry["isExtra"] = True
                entry["extraRoot"] = extra_root
                raw_videos.append(entry)

    # Match videos to songs
    unmatched_videos = []
    for vid in raw_videos:
        if vid.get("isExtra"):
            unmatched_videos.append(vid)
            continue
        fn_low = vid["filename"].lower()
        rel_low = vid["rel_path"].lower()
        matched_stem = None

        # 1) Explicit rules first
        for key, target in EXPLICIT_VIDEO_RULES:
            if key in fn_low or key in rel_low:
                if target in songs:
                    matched_stem = target
                    break

        # 2) Fuzzy match fallback for future newly-added videos
        if not matched_stem:
            vc = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", os.path.splitext(fn_low)[0])
            best_len = 0
            for stem in songs:
                artist, title = parse_artist_title(stem)
                sc = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", stem.lower())
                t_core = re.sub(r"\(.*?\)|（.*?）|~.*?~", "", title).strip()
                tc = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", t_core.lower())
                ac = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", artist.lower())
                if (sc and sc in vc) or (tc and ((ac and ac in vc and tc in vc) or (len(tc) >= 3 and tc in vc))):
                    score = (1000 + len(sc)) if (sc and sc in vc) else (len(tc) + (len(ac) if ac and ac in vc else 0))
                    for p in re.findall(r"[\(（]([^\)）]+)[\)）]", title):
                        pc = re.sub(r"[^a-z0-9\u4e00-\u9fff\u3040-\u30ff]+", "", p.lower())
                        if pc and pc in vc:
                            score += len(pc)
                    if score > best_len:
                        matched_stem = stem
                        best_len = score

        if matched_stem:
            songs[matched_stem]["videos"].append(
                {
                    "filename": vid["filename"],
                    "rel_path": vid["rel_path"],
                    "full_path": vid["full_path"],
                    "source": vid["source"],
                    "mtimeTs": vid["mtimeTs"],
                    "mtime": vid["mtime"],
                }
            )
        else:
            unmatched_videos.append(vid)

    # Build final list
    song_list = []
    song_by_id = {}
    for stem in sorted(songs.keys(), key=lambda x: x.lower()):
        info = songs[stem]
        artist, title = parse_artist_title(stem)
        folders = sorted(info["folders"])
        # Primary original folder (prefer non-done_Msmv if also in main folder, or show primary)
        if "日语歌" in folders:
            orig_cat = "日语歌"
        elif "英文positive歌" in folders:
            orig_cat = "英文positive歌"
        elif "纯音乐" in folders:
            orig_cat = "纯音乐"
        elif "中文歌" in folders:
            orig_cat = "中文歌"
        elif "done_Msmv" in folders:
            orig_cat = "done_Msmv"
        else:
            orig_cat = "new_kgm"

        smart_cat = classify_smart(stem, info["folders"])
        videos = sorted(info["videos"], key=lambda v: v["rel_path"])

        # Match active or archived engineering folder in D:\yx\bilibi_video
        proj_dir = match_proj_dir(stem, active_proj_dirs)
        proj_archived = False
        if not proj_dir:
            proj_dir = match_proj_dir(stem, archived_proj_dirs)
            if proj_dir:
                proj_archived = True

        has_video = len(videos) > 0
        pipeline = detect_pipeline(proj_dir, has_video) if (proj_dir and not proj_archived) else None
        cover_path = find_cover_path(proj_dir) if proj_dir else ""
        if not cover_path and video_pic_dirs:
            vp_dir = match_proj_dir(stem, video_pic_dirs)
            if vp_dir:
                cover_path = find_cover_path(vp_dir)
        latest_video_ts = max((v.get("mtimeTs", 0.0) for v in videos), default=0.0)
        latest_video_at = datetime.fromtimestamp(latest_video_ts).strftime("%Y-%m-%d %H:%M") if latest_video_ts > 0 else ""

        if has_video:
            prod_status = "done"
        elif proj_dir and not proj_archived:
            prod_status = "wip"
        else:
            prod_status = "todo"

        song_obj = {
            "id": stem,
            "title": title,
            "artist": artist,
            "smartCategory": smart_cat,
            "folderCategory": orig_cat,
            "folders": folders,
            "audioFiles": sorted(set(info["audio_files"])),
            "hasVideo": has_video,
            "videos": videos,
            "projDir": proj_dir,
            "projArchived": proj_archived,
            "pipeline": pipeline,
            "coverPath": cover_path,
            "latestVideoTs": latest_video_ts,
            "latestVideoAt": latest_video_at,
            "prodStatus": prod_status,
        }
        song_list.append(song_obj)
        song_by_id[stem] = song_obj

    # Build complete categorized allVideos list (for the Video Library tab)
    proj_batch_name = f"{BILI_PROJ_ROOT} (当前工程)"
    ws_batch_name = f"{WORKSPACE_ROOT} (最新)"

    def get_video_batch(vid):
        if vid.get("extraRoot"):
            return f"扩展路径 · {vid['extraRoot']}"
        rel = vid["rel_path"]
        if vid["source"] == BILI_PROJ_ROOT:
            return proj_batch_name
        if vid["source"] == WORKSPACE_ROOT:
            return ws_batch_name
        parts = rel.split(os.sep)
        top = parts[0] if parts else "其他"
        if top == "11-20to11-25":
            if "自然晨昏治愈之旅" in rel:
                return "11-20to11-25 · 自然晨昏治愈之旅"
            if "重做升级版" in rel:
                return "11-20to11-25 · 重做升级版"
            if "有字幕的可升级" in rel:
                return "11-20to11-25 · 有字幕的可升级"
            if "纯音乐withoutSubtitles" in rel:
                return "11-20to11-25 · 纯音乐无字幕版"
            return "11-20to11-25 · 早期成品"
        return top

    def get_video_category(vid, song_obj):
        if vid.get("isExtra"):
            return "自定义路径 · 素材视频"
        rel = vid["rel_path"]
        if "自然晨昏治愈之旅" in rel:
            return "自然晨昏治愈之旅 (4K / 1080P)"
        if rel.startswith("aiProfile视频"):
            return "AI 专题 / 科普视频"
        if "有字幕的可升级" in rel:
            return "待升级 / 有字幕历史版本"
        if "治愈风景_山河入梦" in rel:
            return "纯音乐 · 治愈动漫风景 MV"
        if song_obj:
            sc = song_obj["smartCategory"]
            if sc.startswith("日语"):
                return "日语 · 二次元动漫 MV"
            if sc.startswith("纯音乐"):
                return "纯音乐 · 治愈动漫风景 MV"
            if sc.startswith("华语") or sc.startswith("国风"):
                return "华语 · 流行 / 乐队 / 国风 MV"
            return "欧美 · 流行 / 电音 / 燃曲 MV"
        fn_low = vid["filename"].lower()
        if re.search(r"[\u3040-\u30ff]", vid["filename"]) or "radwimps" in fn_low or "anime" in fn_low:
            return "日语 · 二次元动漫 MV"
        return "其他成品视频"

    # Reverse map full_path -> song_obj
    vid_to_song = {}
    for s in song_list:
        for v in s["videos"]:
            vid_to_song[v["full_path"]] = s

    all_videos = []
    for vid in sorted(raw_videos, key=lambda x: (x["rel_path"].lower())):
        s_obj = vid_to_song.get(vid["full_path"])
        try:
            size_mb = round(os.path.getsize(vid["full_path"]) / (1024 * 1024), 1)
        except OSError:
            size_mb = 0.0
        batch = get_video_batch(vid)
        vcat = get_video_category(vid, s_obj)
        tags = []
        rel = vid["rel_path"]
        if "重做升级版" in rel:
            tags.append("重做升级版")
        if "4K" in rel or "4k" in rel:
            tags.append("4K极清")
        if "有字幕的可升级" in rel:
            tags.append("可升级")
        if "纯音乐withoutSubtitles" in rel:
            tags.append("无字幕版")
        if "WhiteGlow" in rel:
            tags.append("WhiteGlow")
        if "PatronusIceBlue" in rel:
            tags.append("PatronusIceBlue")
        if "_v2" in rel or "v02" in rel:
            tags.append("V2")
        if vid.get("isExtra"):
            tags.append("自定义路径")

        vid_cover_path = find_video_cover_path(vid["full_path"], s_obj, extra_cover_dirs=video_pic_dirs)
        all_videos.append(
            {
                "id": vid["full_path"],
                "filename": vid["filename"],
                "rel_path": vid["rel_path"],
                "full_path": vid["full_path"],
                "source": vid["source"],
                "isExtra": bool(vid.get("isExtra")),
                "batch": batch,
                "videoCategory": vcat,
                "tags": tags,
                "sizeMB": size_mb,
                "mtimeTs": vid["mtimeTs"],
                "mtime": vid["mtime"],
                "coverPath": vid_cover_path,
                "matchedSongId": s_obj["id"] if s_obj else "",
                "matchedSongTitle": (f"{s_obj['title']} — {s_obj['artist']}" if s_obj and s_obj["artist"] else (s_obj["title"] if s_obj else "")),
            }
        )

    video_cat_order = [
        "华语 · 流行 / 乐队 / 国风 MV",
        "日语 · 二次元动漫 MV",
        "欧美 · 流行 / 电音 / 燃曲 MV",
        "纯音乐 · 治愈动漫风景 MV",
        "自然晨昏治愈之旅 (4K / 1080P)",
        "待升级 / 有字幕历史版本",
        "AI 专题 / 科普视频",
        "自定义路径 · 素材视频",
        "其他成品视频",
    ]

    # Dynamically place any MM-DD date folders in newest-first order
    date_batches = sorted(
        {v["batch"] for v in all_videos if re.match(r"^\d{2}-\d{2}$", v["batch"])},
        reverse=True,
    )
    extra_batches = [f"扩展路径 · {er}" for er in EXTRA_VIDEO_ROOTS]
    video_batch_order = [
        proj_batch_name,
        ws_batch_name,
        *extra_batches,
        *date_batches,
        "11-20to11-25 · 重做升级版",
        "11-20to11-25 · 纯音乐无字幕版",
        "11-20to11-25 · 早期成品",
        "11-20to11-25 · 有字幕的可升级",
        "11-20to11-25 · 自然晨昏治愈之旅",
        "aiProfile视频",
    ]

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payload = {
        "generatedAt": now_str,
        "recentDays": 7,
        "musicRoot": MUSIC_ROOT,
        "videoBuildRoot": VIDEOBUILD_ROOT,
        "workspaceRoot": WORKSPACE_ROOT,
        "biliProjRoot": BILI_PROJ_ROOT,
        "extraVideoRoots": EXTRA_VIDEO_ROOTS,
        "smartCategoryOrder": [
            "华语流行 · 经典抒情",
            "华语乐队 · 独立民谣",
            "国风古韵 · 中文二次元",
            "日语歌曲 · 动漫原声",
            "英文流行 · 民谣 / 励志",
            "欧美电音 · 游戏 / 燃曲",
            "纯音乐 · 钢琴 / 治愈轻音乐",
            "纯音乐 · 配乐 / 电音 / 氛围",
        ],
        "folderCategoryOrder": [
            "中文歌",
            "英文positive歌",
            "日语歌",
            "纯音乐",
            "done_Msmv",
            "new_kgm",
        ],
        "videoCategoryOrder": video_cat_order,
        "videoBatchOrder": video_batch_order,
        "songs": song_list,
        "allVideos": all_videos,
        "unmatchedVideos": unmatched_videos,
    }

    content_hash = compute_content_hash(payload)
    payload["contentHash"] = content_hash

    existing = read_existing_data(OUTPUT_JS)
    existing_hash = existing.get("contentHash", "")
    changed = (existing_hash != content_hash)
    should_write = force_write or changed or (not os.path.isfile(OUTPUT_JS))

    if should_write:
        tmp_path = OUTPUT_JS + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write("window.SONG_TRACKER_DATA = ")
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write(";\n")
        os.replace(tmp_path, OUTPUT_JS)
        effective_gen_at = now_str
    else:
        effective_gen_at = existing.get("generatedAt") or now_str

    matched_count = sum(1 for s in song_list if s["hasVideo"])
    wip_songs = [s for s in song_list if s["prodStatus"] == "wip"]

    global LAST_SCAN_INFO
    LAST_SCAN_INFO = {
        "generatedAt": effective_gen_at,
        "lastCheckedAt": now_str,
        "contentHash": content_hash,
        "changed": changed,
        "wrote": should_write,
        "songCount": len(song_list),
        "matchedCount": matched_count,
        "wipCount": len(wip_songs),
        "videoCount": len(all_videos),
    }

    if not quiet:
        print(f"Generated {OUTPUT_JS} (changed={changed}, hash={content_hash})")
        print(f"Total unique songs: {len(song_list)}")
        print(f"Songs with matched videos: {matched_count}")
        print(f"Songs in progress (WIP): {len(wip_songs)}")
        print(f"Unmatched special/ambient videos: {len(unmatched_videos)}")
        from collections import Counter
        print("\nSmart category breakdown:")
        c = Counter(s["smartCategory"] for s in song_list)
        for k in payload["smartCategoryOrder"]:
            done_c = sum(1 for s in song_list if s["smartCategory"] == k and s["hasVideo"])
            print(f"  {k}: {c[k]} 首 (已匹配视频 {done_c} 首)")

        print("\nWIP songs (in progress):")
        for s in wip_songs:
            pl = s.get("pipeline") or {}
            print(f"  - {s['id']} | {pl.get('doneCount', 0)}/{pl.get('total', 7)} | 下一步: {pl.get('nextLabel', '?')} | 更新: {pl.get('lastModified', '')}")

        print("\n10 most recent finished songs:")
        recent_done = sorted(
            (s for s in song_list if s["hasVideo"]),
            key=lambda x: x.get("latestVideoTs", 0.0),
            reverse=True,
        )[:10]
        for s in recent_done:
            print(f"  - {s['latestVideoAt']} | {s['id']} ({len(s['videos'])} vids)")

        print("\nUnmatched special videos:")
        for u in unmatched_videos:
            print(f"  - {u['rel_path']}")

    return effective_gen_at


if __name__ == "__main__":
    scan_all()
