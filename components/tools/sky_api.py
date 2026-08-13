"""光遇助手 (SkyInfo) 共享 API 调用与格式化逻辑。

供 Tool 组件（LLM 自动调用）与 EventListener（关键词触发）复用。

数据来源：
- 免费接口（文字/图片）：https://api.t1qq.com/type/2 （应天API）
- 身高、蜡烛/代币：https://www.ovoav.com （独角兽API）
"""

from __future__ import annotations

import base64
import datetime
import json
from pathlib import Path
from typing import Any

import httpx

# 插件根目录（config.json 的存放位置）
_PLUGIN_ROOT = Path(__file__).resolve().parent.parent.parent

# 接口基础地址
_T1QQ_BASE = "https://api.t1qq.com/api/sky"
_OVOAV_BASE = "https://ovoav.com/api/sky"


def _load_file_config() -> dict[str, Any]:
    """从插件根目录的 config.json 读取配置（可选）。"""
    config_file = _PLUGIN_ROOT / "config.json"
    if not config_file.exists():
        return {}
    try:
        data = json.loads(config_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {}


def _merged_config(plugin_config: dict[str, Any]) -> dict[str, Any]:
    """合并控制台配置与 config.json 文件配置（文件配置优先级更低）。"""
    file_cfg = _load_file_config()
    merged = {**file_cfg, **plugin_config}
    return merged


def get_config_value(plugin_config: dict[str, Any], key: str, default: Any = None) -> Any:
    """获取配置值：优先控制台设置，回退到 config.json 文件。"""
    return _merged_config(plugin_config).get(key, default)


# ==================== 当日缓存 ====================
# 「每日」类数据当天不变，缓存当天结果，避免重复调用（免费额度有限）。

_day_cache: dict[str, tuple[str, Any]] = {}


def _today_str() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d")


def _cache_get(key: str) -> Any | None:
    """命中当天缓存则返回，否则返回 None。"""
    entry = _day_cache.get(key)
    if entry is not None and entry[0] == _today_str():
        return entry[1]
    return None


def _cache_set(key: str, value: Any) -> None:
    _day_cache[key] = (_today_str(), value)


# 需要「当日缓存」的接口路径（每天数据不变）
_CACHEABLE_PATHS = {
    "gyrw",       # 每日任务
    "sc/scrw",    # 每日任务位置图片
    "sc/scdl",    # 大蜡烛位置图片
    "sc/scjl",    # 季节蜡烛位置图片
    "mf/magic",   # 免费魔法图片
    "mf/mf",      # 今日免费魔法
    "sc/scfk",    # 先祖复刻位置图片
    "gytq",       # 红石天气预报
    "sc/gf/djs",  # 季节剩余倒计时
}


# ==================== t1qq 文字类接口（返回 JSON） ====================

# 查询类型 -> (接口路径, 接口显示名)
_T1QQ_TEXT_QUERIES: dict[str, tuple[str, str]] = {
    "任务": ("gyrw", "每日任务"),
    "每日任务": ("gyrw", "每日任务"),
    "魔法": ("mf/mf", "今日免费魔法"),
    "免费魔法": ("mf/mf", "今日免费魔法"),
    "季节": ("sc/gf/djs", "季节倒计时"),
    "季节倒计时": ("sc/gf/djs", "季节倒计时"),
    "季节结束": ("sc/gf/djs", "季节倒计时"),
}


# ==================== t1qq 图片类接口（返回二进制） ====================

# 图片查询类型 -> (接口路径, 接口显示名)
_T1QQ_IMAGE_QUERIES: dict[str, tuple[str, str]] = {
    "任务位置": ("sc/scrw", "每日任务位置"),
    "任务图": ("sc/scrw", "每日任务位置"),
    "任务图片": ("sc/scrw", "每日任务位置"),
    "复刻": ("sc/scfk", "先祖复刻位置"),
    "先祖": ("sc/scfk", "先祖复刻位置"),
    "复刻先祖": ("sc/scfk", "先祖复刻位置"),
    "大蜡烛": ("sc/scdl", "大蜡烛位置"),
    "蜡烛位置": ("sc/scdl", "大蜡烛位置"),
    "季蜡位置": ("sc/scjl", "季节蜡烛位置"),
    "魔法图": ("mf/magic", "免费魔法图片"),
    "魔法图片": ("mf/magic", "免费魔法图片"),
}

# t1qq 红石天气预报（JSON，data 是图片 url 数组）
_RED_STONE_PATH = "gytq"

# ==================== ovoav 保留接口 ====================

# 身高（付费）、蜡烛/代币（需 token）
_HEIGHT_PATH = "sgwz/sgv1"
_CANDLE_PATH = "lzcx/query"


async def call_api(url: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """调用接口并解析返回 JSON。失败返回 None。"""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
    except Exception:
        return None


async def _fetch_image_data_uri(url: str, key: str, name: str) -> tuple[str, str] | tuple[str, None]:
    """下载图片类接口并转为 data URI。

    图片类接口成功时直接返回图片二进制（Content-Type: image/*），
    失败时才返回 JSON（code/msg）。

    Returns:
        成功返回 (data_uri, name)，失败返回 (错误提示, None)。
    """
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params={"key": key})
            resp.raise_for_status()
            content_type = resp.headers.get("Content-Type", "")
            body = resp.content
    except Exception:
        return f"⚠ [{name}] 查询失败，请检查网络或稍后重试", None

    # 成功：图片二进制
    if "image/" in content_type:
        mime = _detect_image_mime(body)
        b64 = base64.b64encode(body).decode("utf-8")
        return f"data:{mime};base64,{b64}", name

    # 失败：JSON 错误响应
    try:
        result = resp.json()
    except Exception:
        return f"⚠ [{name}] 查询失败", None
    code = result.get("code")
    msg = result.get("msg") or ""
    if code != 200:
        return f"⚠ [{name}] 查询失败：{msg}", None

    # 兜底：JSON 里也可能带图片 url
    url_field = result.get("url") or result.get("data") or ""
    if isinstance(url_field, str) and url_field:
        return url_field, name
    return f"⚠ [{name}] 未获取到图片", None


def _detect_image_mime(body: bytes) -> str:
    """通过 magic bytes 判断图片真实格式。"""
    if body[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if body[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if body[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if body[:2] == b"BM":
        return "image/bmp"
    if body[:4] == b"RIFF" and body[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def match_text_query(command: str) -> tuple[str, str] | None:
    """匹配 t1qq 文字查询指令，返回 (路径, 名称)。"""
    command = command.strip()
    if command in _T1QQ_TEXT_QUERIES:
        return _T1QQ_TEXT_QUERIES[command]
    for key, val in _T1QQ_TEXT_QUERIES.items():
        if key.startswith(command) and len(command) >= 2:
            return val
    return None


def match_image_query(command: str) -> tuple[str, str] | None:
    """匹配 t1qq 图片查询指令，返回 (路径, 名称)。"""
    command = command.strip()
    if command in _T1QQ_IMAGE_QUERIES:
        return _T1QQ_IMAGE_QUERIES[command]
    for key, val in _T1QQ_IMAGE_QUERIES.items():
        if key.startswith(command) and len(command) >= 2:
            return val
    return None


def _format_t1qq_text(name: str, path: str, result: dict[str, Any]) -> str:
    """将 t1qq 文字接口的返回格式化为可读文本。"""
    lines: list[str] = [f"🕯 光遇 · {name}"]

    if path == "gyrw":
        # 每日任务: rw = [{text: "..."}]
        tasks = result.get("rw") or []
        if not tasks:
            lines.append("  暂无任务数据")
        else:
            for i, task in enumerate(tasks, 1):
                lines.append(f"  {i}. {task.get('text', '')}")
        return "\n".join(lines)

    if path == "mf/mf":
        # 今日免费魔法: mf = "今日免费魔法", magic = [{text: "..."}]
        title = result.get("mf", "今日免费魔法")
        magics = result.get("magic") or []
        lines.append(f"  {title}")
        for magic in magics:
            lines.append(f"  · {magic.get('text', '')}")
        return "\n".join(lines)

    if path == "sc/gf/djs":
        # 季节倒计时: data = {day, days, time, data: {...}}
        data = result.get("data") or {}
        days = data.get("days", "")
        time_str = data.get("time", "")
        lines.append(f"  {days}")
        if time_str:
            lines.append(f"  {time_str}")
        inner = data.get("data") or {}
        if isinstance(inner, dict):
            for k, v in inner.items():
                lines.append(f"  {k}: {v}")
        return "\n".join(lines)

    # 兜底：通用格式化
    return _format_generic(name, result)


def _format_generic(name: str, data: Any) -> str:
    """通用格式化（字符串/字典/列表）。"""
    lines: list[str] = [f"🕯 光遇 · {name}"]
    if isinstance(data, str):
        lines.append(f"  {data}")
    elif isinstance(data, dict):
        for k, v in data.items():
            lines.append(f"  {k}: {v}")
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                lines.append("  " + " ｜ ".join(f"{k}:{v}" for k, v in item.items()))
            else:
                lines.append(f"  {item}")
    else:
        lines.append(f"  {data}")
    return "\n".join(lines)


async def query_text(t1qq_api_key: str, query_key: str) -> str:
    """执行 t1qq 文字查询，返回格式化文本（或错误提示）。

    Args:
        t1qq_api_key: 应天API 密钥。
        query_key: 查询关键字，如 "任务"、"魔法"、"季节"。

    Returns:
        格式化文本，失败时以 "⚠" 开头。
    """
    matched = match_text_query(query_key)
    if matched is None:
        return f"⚠ 未知查询类型：{query_key}"
    path, name = matched

    if path in _CACHEABLE_PATHS:
        cached = _cache_get(f"text:{path}")
        if cached is not None:
            return cached

    result = await call_api(f"{_T1QQ_BASE}/{path}", params={"key": t1qq_api_key})
    if result is None:
        return f"⚠ [{name}] 查询失败，请检查网络或稍后重试"
    code = result.get("code")
    msg = result.get("msg") or ""
    if code != 200:
        return f"⚠ [{name}] 查询失败：{msg}"

    text = _format_t1qq_text(name, path, result)
    if path in _CACHEABLE_PATHS:
        _cache_set(f"text:{path}", text)
    return text


async def query_image(t1qq_api_key: str, query_key: str) -> tuple[str, str] | tuple[str, None]:
    """执行 t1qq 图片查询，返回 (data_uri, 名称) 或 (错误提示, None)。

    Args:
        t1qq_api_key: 应天API 密钥。
        query_key: 图片查询关键字，如 "大蜡烛"、"复刻"。

    Returns:
        成功返回 (data_uri, 显示名)，失败返回 (错误提示, None)。
    """
    matched = match_image_query(query_key)
    if matched is None:
        return f"⚠ 未知图片查询类型：{query_key}", None
    path, name = matched

    if path in _CACHEABLE_PATHS:
        cached = _cache_get(f"img:{path}")
        if cached is not None:
            return cached, name

    data_uri, ret_name = await _fetch_image_data_uri(
        f"{_T1QQ_BASE}/{path}", t1qq_api_key, name
    )
    if ret_name is None:
        return data_uri, None

    if path in _CACHEABLE_PATHS:
        _cache_set(f"img:{path}", data_uri)
    return data_uri, name


async def query_red_stone(t1qq_api_key: str) -> tuple[list[str], str] | tuple[list[str], None]:
    """查询红石天气预报（t1qq gytq），返回图片 url 列表。

    Returns:
        成功返回 (图片url列表, 名称)，失败返回 ([错误提示], None)。
    """
    name = "红石天气预报"
    path = _RED_STONE_PATH

    if path in _CACHEABLE_PATHS:
        cached = _cache_get(f"img:{path}")
        if cached is not None:
            return cached, name

    result = await call_api(f"{_T1QQ_BASE}/{path}", params={"key": t1qq_api_key})
    if result is None:
        return [f"⚠ [{name}] 查询失败，请检查网络或稍后重试"], None
    code = result.get("code")
    msg = result.get("msg") or ""
    if code != 200:
        return [f"⚠ [{name}] 查询失败：{msg}"], None

    urls = result.get("data") or []
    if not isinstance(urls, list) or not urls:
        return [f"⚠ [{name}] 未获取到图片"], None

    _cache_set(f"img:{path}", urls)
    return urls, name


async def query_height(ovoav_api_key: str) -> str:
    """查询身高（ovoav 付费接口 sgwz/sgv1）。

    Returns:
        格式化文本，失败时以 "⚠" 开头。
    """
    name = "身高查询"
    result = await call_api(f"{_OVOAV_BASE}/{_HEIGHT_PATH}", params={"key": ovoav_api_key})
    if result is None:
        return f"⚠ [{name}] 查询失败，请检查网络或稍后重试"
    code = result.get("code")
    msg = result.get("msg") or ""
    if code != 200:
        return f"⚠ [{name}] 查询失败：{msg}"
    data = result.get("data")
    if isinstance(data, str):
        return f"📏 光遇 · 身高查询\n\n{data}"
    return _format_generic(name, data)


async def query_candle(
    ovoav_api_key: str,
    user_id: str,
    token: str,
    query_type: str = "蜡烛变化查询",
) -> str:
    """执行蜡烛/代币变化查询（ovoav 免费接口 lzcx/query，需绑定 token）。

    Returns:
        格式化文本，失败时以 "⚠" 开头。
    """
    result = await call_api(
        f"{_OVOAV_BASE}/{_CANDLE_PATH}",
        params={
            "key": ovoav_api_key,
            "id": user_id,
            "msg": query_type,
            "token": token,
        },
    )
    if result is None:
        return "⚠ 查询失败，请检查网络或稍后重试"
    code = result.get("code")
    msg = result.get("msg") or ""
    if code != 200:
        return f"⚠ 查询失败：{msg}"
    answer = (result.get("data") or {}).get("answer", "")
    return f"🕯 光遇 · {query_type}\n\n{answer}"
