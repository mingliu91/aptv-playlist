import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

# Set CHECK_STREAMS=1 to probe candidate streams and drop dead ones.
CHECK_STREAMS = os.environ.get("CHECK_STREAMS") == "1"
PROBE_TIMEOUT = float(os.environ.get("PROBE_TIMEOUT", "6"))
PROBE_WORKERS = int(os.environ.get("PROBE_WORKERS", "24"))

INPUT = Path("archive/iptv_collection.m3u")
OUTPUT = Path("playlist.m3u")

CCTV_SOURCE = "https://raw.githubusercontent.com/best-fan/iptv-sources/main/cn_cctv.m3u8"
SATELLITE_SOURCE = "https://raw.githubusercontent.com/best-fan/iptv-sources/main/cn_province_status.m3u8"

# Extra upstream playlists merged in as backup-line candidates.
EXTRA_SOURCES = [
    "https://raw.githubusercontent.com/Kimentanm/aptv/master/m3u/iptv.m3u",
    "https://raw.githubusercontent.com/suxuang/myIPTV/main/ipv4.m3u",
    "https://iptv-org.github.io/iptv/index.m3u",
    "https://iptv-org.github.io/iptv/countries/jp.m3u",
    "https://iptv-org.github.io/iptv/countries/kr.m3u",
    "https://iptv-org.github.io/iptv/countries/au.m3u",
    "https://iptv-org.github.io/iptv/countries/tw.m3u",
    "https://iptv-org.github.io/iptv/countries/hk.m3u",
]

_extra_cache = None

def load_extra_channels():
    global _extra_cache
    if _extra_cache is not None:
        return _extra_cache
    channels = []
    for url in EXTRA_SOURCES:
        try:
            got = parse_m3u_text(download_text(url))
            print(f"备用源 {url}: {len(got)} 个频道")
            channels.extend(got)
        except Exception as exc:
            print(f"备用源下载失败 {url}: {exc}")
    _extra_cache = channels
    return channels

GROUPS = ["央视", "卫视", "城市", "港澳台", "日本", "韩国", "澳洲", "美国", "欧洲", "国际"]

BLACKLIST = ["购物", "教育", "培训", "课堂", "少儿", "春晚", "回放", "重播", "点播", "录像", "历史", "测试", "广告", "宣传片", "MV", "北京影帝", "北京大妈", "特种兵之火凤凰"]

CITY_KEYWORDS = ["北京", "上海", "广州", "深圳", "成都", "重庆", "杭州", "南京", "武汉", "西安", "天津"]

SATELLITE = [
    "湖南卫视", "浙江卫视", "江苏卫视", "东方卫视", "北京卫视",
    "广东卫视", "深圳卫视", "四川卫视", "安徽卫视", "山东卫视",
    "河南卫视", "湖北卫视", "江西卫视", "福建东南卫视", "广西卫视",
    "云南卫视", "贵州卫视", "辽宁卫视", "黑龙江卫视", "吉林卫视",
    "河北卫视", "山西卫视", "陕西卫视", "甘肃卫视", "宁夏卫视",
    "新疆卫视", "内蒙古卫视", "青海卫视", "海南卫视",
]

def download_text(url):
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", errors="ignore")

def parse_m3u_text(text):
    lines = text.splitlines()
    channels = []
    i = 0
    while i < len(lines):
        if lines[i].startswith("#EXTINF"):
            info = lines[i]
            name = info.split(",", 1)[1].strip() if "," in info else "未知频道"
            if i + 1 < len(lines):
                url = lines[i + 1].strip()
                if url.startswith("http"):
                    channels.append({"info": info, "name": name, "url": url})
            i += 2
        else:
            i += 1
    return channels

def parse_archive():
    if not INPUT.exists():
        raise FileNotFoundError(INPUT)
    return parse_m3u_text(INPUT.read_text(encoding="utf-8", errors="ignore"))

def canonical_name(name):
    name = re.sub(r"（备用）|\(备用\)", "", name).strip()
    name = re.sub(r"^(凤凰(中文|资讯|香港))(台|高清)$", r"\1", name)
    name = re.sub(r"^凤凰卫视台$", "凤凰卫视", name)
    name = re.sub(r"\s*1080[Pp]$", "", name).strip()
    return name

def normalize_name(name):
    # Strip quality tags so "CNN (1080p)" and "CNN" match as one channel
    # with multiple backup lines.
    name = re.sub(r"\(?\b(2160|1440|1080|720|576|480|360|270)p\)?", "", name, flags=re.I)
    name = re.sub(r"\[(2160|1440|1080|720|576|480|360|270)\]", "", name)
    return re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]", "", name).lower()

def get_response_time(info):
    match = re.search(r'response-time="(\d+)ms"', info, re.I)
    return int(match.group(1)) if match else 999999

def is_cctv(name):
    return bool(re.search(r"\bCCTV[- ]?(1[0-7]|[1-9])\b", name, re.I))

def normalize_cctv(name):
    match = re.search(r"CCTV[- ]?(1[0-7]|[1-9])", name, re.I)
    return f"CCTV-{match.group(1)}" if match else None

def get_group(name):
    n = name.lower()
    if is_cctv(name) or any(x in name for x in ["央视", "CGTN"]):
        return "央视"
    if any(x in name for x in ["香港", "翡翠台", "明珠台", "凤凰", "TVB", "澳门", "澳视", "台湾", "台视", "中视", "华视", "民视"]):
        return "港澳台"
    if any(x in n for x in ["nhk", "tbs", "fuji", "ntv", "tv asahi", "abema", "japan"]):
        return "日本"
    if any(x in n for x in ["kbs", "jtbc", "korea"]):
        return "韩国"
    if any(x in n for x in ["australia", "7news", "9news", "10 play"]):
        return "澳洲"
    if any(x in n for x in ["cnn", "fox news", "cnbc", "bloomberg", "abc news", "nbc", "cbs", "msnbc", "usa"]):
        return "美国"
    if any(x in n for x in ["bbc", "sky news", "dw", "france 24", "euronews", "itv", "channel 4", "uk"]):
        return "欧洲"
    if any(x in n for x in ["al jazeera", "international", "global", "world"]):
        return "国际"
    if any(x in name for x in CITY_KEYWORDS):
        return "城市"
    if any(x in name for x in SATELLITE):
        return "卫视"
    return None

def clean_info(info, group, name=None):
    info = re.sub(r'group-title="[^"]*"', f'group-title="{group}"', info)
    if 'group-title=' not in info:
        info = info.replace("#EXTINF:-1", f'#EXTINF:-1 group-title="{group}"')
    if name and "," in info:
        info = info.split(",", 1)[0] + "," + name
    # APTV merges backup lines into one channel only when tvg-id and
    # tvg-name match exactly, so unify both to the display name.
    display = name or (info.rsplit(",", 1)[-1].strip() if "," in info else "")
    display = re.sub(r"\s*\(\d+p\)\s*(\[.*\])?$", "", display).strip()
    if display:
        for attr in ("tvg-id", "tvg-name"):
            if f'{attr}="' in info:
                info = re.sub(rf'{attr}="[^"]*"', f'{attr}="{display}"', info)
            else:
                info = info.replace("#EXTINF:-1", f'#EXTINF:-1 {attr}="{display}"', 1)
    return info

def probe_alive(url):
    """Return True if the stream URL responds with a success/redirect status."""
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-1023"})
    try:
        with urlopen(request, timeout=PROBE_TIMEOUT) as response:
            return 200 <= response.status < 400
    except Exception:
        return False

def filter_alive(candidates):
    """Keep only reachable candidates; fall back to all if none respond.

    Some sources block datacenter IPs (e.g. GitHub Actions runners) while
    working fine from a home network, so an all-dead result keeps the
    original candidates instead of dropping the channel entirely.
    """
    if not CHECK_STREAMS:
        return candidates
    with ThreadPoolExecutor(max_workers=PROBE_WORKERS) as pool:
        alive = [ch for ch, ok in zip(candidates, pool.map(lambda c: probe_alive(c["url"]), candidates)) if ok]
    return alive or candidates

def get_quality(name, info=""):
    """Resolution in vertical pixels from name/info tags, 0 if unknown.

    Satellite sources tag quality in tvg-name like [576]/[1080] inside the
    EXTINF line, while archive sources use (1080p) in the channel name.
    """
    text = f"{name} {info}"
    match = re.search(r"(2160|1440|1080|720|576|480|360|270)p", text, re.I)
    if not match:
        match = re.search(r"\[(2160|1440|1080|720|576|480|360)\]", text)
    if match:
        return int(match.group(1))
    if re.search(r"\b(4k|uhd)\b", text, re.I):
        return 2160
    if re.search(r"\bfhd\b", text, re.I):
        return 1080
    if re.search(r"\bhd\b", text, re.I):
        return 720
    return 0

# Channels whose best known quality is below this are dropped.
# Channels with unknown quality (e.g. CCTV/satellite sources without a
# resolution tag) are kept.
MIN_QUALITY = int(os.environ.get("MIN_QUALITY", "1080"))

# Backup lines kept per channel; APTV switches to the next line on timeout.
MAX_SOURCES = int(os.environ.get("MAX_SOURCES", "3"))

def rank_candidates(candidates):
    candidates = filter_alive(candidates)
    # Highest quality first, then fastest response time.
    ranked = sorted(candidates, key=lambda x: (-get_quality(x["name"], x["info"]), get_response_time(x["info"]), len(x["url"])))
    seen_urls, unique = set(), []
    for ch in ranked:
        if ch["url"] in seen_urls:
            continue
        seen_urls.add(ch["url"])
        unique.append(ch)
    return unique

def choose_best(candidates):
    return rank_candidates(candidates)[0]

def choose_top(candidates, keep_below_min=False):
    """Top backup sources for one channel, best first.

    Sources below MIN_QUALITY are excluded when an HD source exists.
    With keep_below_min (satellite), the best source is kept even if it
    is below MIN_QUALITY, so the channel never disappears.
    """
    ranked = rank_candidates(candidates)
    hd = [ch for ch in ranked if quality_ok(ch)]
    if hd:
        return hd[:MAX_SOURCES]
    return ranked[:MAX_SOURCES] if keep_below_min else []

def quality_ok(channel):
    quality = get_quality(channel["name"], channel["info"])
    return quality == 0 or quality >= MIN_QUALITY

def build_cctv():
    print("读取央视专用源...")
    channels = parse_m3u_text(download_text(CCTV_SOURCE)) + load_extra_channels()
    candidates = {}
    for ch in channels:
        name = normalize_cctv(ch["name"])
        if not name:
            continue
        ch["name"] = name
        candidates.setdefault(name, []).append(ch)
    result = []
    for name, items in candidates.items():
        for ch in choose_top(items, keep_below_min=True):
            ch["info"] = clean_info(ch["info"], "央视", name)
            result.append(ch)
    result.sort(key=lambda x: int(re.search(r"\d+", x["name"]).group()))
    return result

def build_satellite():
    print("读取卫视专用源...")
    channels = parse_m3u_text(download_text(SATELLITE_SOURCE)) + load_extra_channels()
    candidates = {}
    for ch in channels:
        name = ch["name"]
        if not any(x in name for x in SATELLITE):
            continue
        candidates.setdefault(normalize_name(name), []).append(ch)
    result = []
    for items in candidates.values():
        top = choose_top(items, keep_below_min=True)
        for ch in top:
            ch["info"] = clean_info(ch["info"], "卫视")
            result.append(ch)
        if top:
            print(f"卫视 {top[0]['name']}: {len(items)} 个候选 -> 保留 {len(top)} 条线路")
    result.sort(key=lambda x: x["name"])
    return result

# Foreign groups keep mainstream channels only (owner preference):
# US/UK/Japan/Korea/Australia/HK/Taiwan majors, drop obscure channels.
MAINSTREAM = [
    r"^cnn (international|headlines)", r"^fox news", r"^nbc news now",
    r"^bloomberg", r"^abc news live( \(1080p\))?$", r"^bbc news",
    r"^sky news$", r"^itv1", r"^channel 4", r"^france 24 english",
    r"^nhk", r"^kbs", r"^abc australia", r"^al jazeera english",
    r"^tvb", r"^tvbs", r"凤凰",
]
MAINSTREAM_EXCLUDE = ["iraq", "masr", "espanol", "spanish", "latin", "arabia", "arabic", "pashto", "urdu", "hindi", "vietnam", "特种兵"]

def is_mainstream(name):
    n = name.lower()
    if any(x in n for x in MAINSTREAM_EXCLUDE):
        return False
    return any(re.search(x, n) for x in MAINSTREAM)

def build_archive_channels():
    print("读取综合源...")
    primary = parse_archive()
    # Extra sources only supply backup lines for channels the primary
    # source already carries; they must not add new channels.
    primary_keys = {normalize_name(ch["name"]) for ch in primary}
    def extra_ok(ch):
        if normalize_name(ch["name"]) in primary_keys:
            return True
        group = get_group(ch["name"])
        return group in ("日本", "韩国", "澳洲", "港澳台") and is_mainstream(ch["name"])
    extra = [ch for ch in load_extra_channels() if extra_ok(ch)]
    channels = primary + extra
    candidates = {group: {} for group in GROUPS}
    for ch in channels:
        ch["name"] = canonical_name(ch["name"])
        name = ch["name"]
        if any(word.lower() in name.lower() for word in BLACKLIST):
            continue
        if is_cctv(name):
            continue
        group = get_group(name)
        if not group or group == "卫视":
            continue
        if group in ("日本", "韩国", "澳洲", "美国", "欧洲", "国际") and not is_mainstream(name):
            continue
        key = normalize_name(name)
        if key:
            candidates[group].setdefault(key, []).append(ch)
    result = {group: [] for group in GROUPS}
    for group in GROUPS:
        if group == "央视":
            continue
        for items in candidates[group].values():
            for ch in choose_top(items):
                ch["info"] = clean_info(ch["info"], group)
                result[group].append(ch)
    return result

def main():
    print("=" * 50)
    print("APTV 最终版 IPTV Playlist Builder")
    print("=" * 50)

    result = {group: [] for group in GROUPS}
    result["央视"] = build_cctv()
    result["卫视"] = build_satellite()
    archive_result = build_archive_channels()

    for group in GROUPS:
        if group not in ["央视", "卫视"]:
            result[group] = archive_result[group]

    seen_names, seen_entries = set(), set()
    for group in GROUPS:
        cleaned = []
        for ch in result[group]:
            name_key = normalize_name(ch["name"])
            entry_key = (name_key, ch["url"])
            # Same channel may appear once per group; backup lines share the
            # name but differ by URL. A channel already claimed by an
            # earlier group is dropped from later groups.
            if entry_key in seen_entries:
                continue
            if name_key in seen_names and all(c["name"] != ch["name"] for c in cleaned):
                continue
            seen_entries.add(entry_key)
            seen_names.add(name_key)
            cleaned.append(ch)
        result[group] = cleaned

    # APTV aggregates same-name channels across configs, not within one
    # playlist, so split backup lines into playlist.m3u / playlist2.m3u /
    # playlist3.m3u for use with an APTV aggregate config.
    outputs = {i: ["#EXTM3U", "#EXT-X-APP APTV", "#EXT-X-APTV-TYPE remote"] for i in range(MAX_SOURCES)}
    for group in GROUPS:
        channels = {}
        for ch in result[group]:
            channels.setdefault(normalize_name(ch["name"]), []).append(ch)
        for items in channels.values():
            for i, ch in enumerate(items[:MAX_SOURCES]):
                outputs[i].append(clean_info(ch["info"], group))
                outputs[i].append(ch["url"])

    OUTPUT.write_text("\n".join(outputs[0]) + "\n", encoding="utf-8")
    for i in range(1, MAX_SOURCES):
        Path(f"playlist{i + 1}.m3u").write_text("\n".join(outputs[i]) + "\n", encoding="utf-8")

    print("\n" + "=" * 50)
    print("最终结果")
    print("=" * 50)
    total = 0
    for group in GROUPS:
        count = len(result[group])
        total += count
        print(f"{group}: {count}")
    print("-" * 50)
    print(f"最终频道: {total}")
    print(f"Playlist: {OUTPUT}")
    print("=" * 50)

if __name__ == "__main__":
    main()
