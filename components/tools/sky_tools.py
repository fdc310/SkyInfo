"""光遇助手 (SkyInfo) Tool 组件实现。

这些 Tool 注册给 LLM，用户用自然语言提问（如「光遇今天任务」）时，
LLM 会通过函数调用自动触发对应工具。

数据来源：免费接口走应天API（t1qq），身高/蜡烛走独角兽API（ovoav）。

注意：Tool.call 的签名由运行时通过 inspect 动态检测：
- 定义 session/query_id 参数则传入，否则仅传 params。
"""

from __future__ import annotations

from typing import Any

from langbot_plugin.api.definition.components.tool.tool import Tool
from langbot_plugin.api.entities.builtin.provider import session as provider_session

from . import sky_api


class SkyDailyQuest(Tool):
    """光遇每日任务工具。"""

    async def call(
        self,
        params: dict[str, Any],
        session: provider_session.Session,
        query_id: int,
    ) -> str:
        t1qq_api_key = sky_api.get_config_value(self.plugin.get_config(), "t1qq_api_key", "") or ""
        return await sky_api.query_text(t1qq_api_key, "任务")


class SkyMagic(Tool):
    """光遇今日免费魔法工具。"""

    async def call(
        self,
        params: dict[str, Any],
        session: provider_session.Session,
        query_id: int,
    ) -> str:
        t1qq_api_key = sky_api.get_config_value(self.plugin.get_config(), "t1qq_api_key", "") or ""
        return await sky_api.query_text(t1qq_api_key, "魔法")


class SkySeasonInfo(Tool):
    """光遇季节剩余倒计时工具。"""

    async def call(
        self,
        params: dict[str, Any],
        session: provider_session.Session,
        query_id: int,
    ) -> str:
        t1qq_api_key = sky_api.get_config_value(self.plugin.get_config(), "t1qq_api_key", "") or ""
        return await sky_api.query_text(t1qq_api_key, "季节")


class SkyRedStone(Tool):
    """光遇红石天气预报工具。"""

    async def call(
        self,
        params: dict[str, Any],
        session: provider_session.Session,
        query_id: int,
    ) -> str:
        t1qq_api_key = sky_api.get_config_value(self.plugin.get_config(), "t1qq_api_key", "") or ""
        urls, name = await sky_api.query_red_stone(t1qq_api_key)
        if name is None:
            return urls[0]
        return f"光遇红石天气预报图片（{len(urls)} 张）：" + "、".join(urls)


class SkyCandleQuery(Tool):
    """光遇蜡烛/代币查询工具（ovoav，需 token 绑定）。"""

    async def call(
        self,
        params: dict[str, Any],
        session: provider_session.Session,
        query_id: int,
    ) -> str:
        api_key = sky_api.get_config_value(self.plugin.get_config(), "api_key", "") or ""
        query_type = params.get("query_type", "蜡烛变化查询")
        token = params.get("token", "").strip()
        if not token:
            return (
                "用户尚未提供光遇小精灵 token，请先向用户索要小精灵 token"
                "（在小精灵「我的」页面复制完整字段），用于绑定后查询。"
            )
        user_id = str(getattr(session, "launcher_id", ""))
        return await sky_api.query_candle(api_key, user_id, token, query_type)


class SkyImageQuery(Tool):
    """光遇图片类位置查询工具（每日任务位置/大蜡烛/季蜡/魔法图/复刻）。"""

    async def call(
        self,
        params: dict[str, Any],
        session: provider_session.Session,
        query_id: int,
    ) -> str:
        t1qq_api_key = sky_api.get_config_value(self.plugin.get_config(), "t1qq_api_key", "") or ""
        query_type = params.get("query_type", "").strip()
        if not query_type:
            return "请指定要查询的图片类型（如：任务位置、复刻、大蜡烛、季蜡位置、魔法图）"
        data, name = await sky_api.query_image(t1qq_api_key, query_type)
        if name is None:
            return data
        size_kb = len(data) // 1024
        return (
            f"光遇{name}图片已获取（约 {size_kb}KB）。"
            f"图片为二进制数据无法以文本展示，请提示用户直接发送「光遇{query_type}」关键词，"
            f"插件会直接发送图片。"
        )
