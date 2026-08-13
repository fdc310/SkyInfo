"""光遇助手 (SkyInfo) 事件监听器。

通过 LangBot EventListener 组件监听群聊/私聊消息。

触发方式：
- 关键词触发：消息包含「光遇」+ 查询关键词即直接查询，无需斜杠前缀。
- 帮助：发送「光遇帮助」查看指令列表。

数据来源：免费接口走应天API（t1qq），身高/蜡烛走独角兽API（ovoav）。

每日任务类数据（任务文字、任务位置图片、大蜡烛/季蜡/魔法、复刻、红石等）会做
「当日缓存」：每天第一次查询调接口，当天后续查询直接复用缓存。
"""

from __future__ import annotations

import re
from typing import Any

from langbot_plugin.api.definition.components.common.event_listener import EventListener
from langbot_plugin.api.entities import context
from langbot_plugin.api.entities.events import GroupMessageReceived, PersonMessageReceived
from langbot_plugin.api.entities.builtin.platform import message as platform_message

# 复用共享的查询逻辑
from ..tools import sky_api

# 帮助指令
_HELP_KEYWORDS = ("光遇帮助", "光遇？", "光遇help", "/光遇", "/光遇帮助")

# 文字查询类型的关键词（t1qq）
_QUERY_KEYWORDS = {
    "任务": ("任务", "每日任务"),
    "魔法": ("魔法", "免费魔法"),
    "季节": ("季节", "季节结束", "倒计时"),
}

# 图片查询关键词 -> 图片查询 key（t1qq）
_IMAGE_KEYWORDS = {
    "任务位置": "任务位置",
    "任务图": "任务位置",
    "任务图片": "任务位置",
    "复刻": "复刻",
    "先祖": "先祖",
    "复刻先祖": "复刻",
    "大蜡烛": "大蜡烛",
    "蜡烛位置": "大蜡烛",
    "季蜡位置": "季蜡位置",
    "魔法图": "魔法图",
    "魔法图片": "魔法图",
}

# 红石天气预报关键词（t1qq，返回图片 url 数组）
_RED_STONE_KEYWORDS = ("红石", "碎石")

# 蜡烛/代币查询关键词（ovoav，需绑定 token）
_CANDLE_KEYWORDS = ("蜡烛", "季蜡", "代币", "爱心", "升华")

_QUERY_HELP = [
    ("光遇任务", "每日任务（文字）"),
    ("光遇季节", "季节剩余倒计时"),
    ("光遇红石", "红石天气预报（图片）"),
    ("光遇大蜡烛", "大蜡烛位置（图片）"),
    ("光遇季蜡位置", "季节蜡烛位置（图片）"),
    ("光遇魔法", "今日免费魔法（文字）"),
    ("光遇魔法图", "免费魔法位置（图片）"),
    ("光遇复刻", "先祖复刻位置（图片）"),
    ("光遇任务位置", "每日任务位置（图片）"),
    ("光遇蜡烛", "蜡烛/季蜡/代币查询（需绑定 token）"),
    ("光遇身高", "身高查询（付费，需开启）"),
]


def _extract_sky_topic(text: str) -> str | None:
    """从消息中提取光遇文字查询关键词，无法识别返回 None。"""
    stripped = text.strip()
    if "光遇" not in stripped:
        return None
    idx = stripped.find("光遇")
    remainder = stripped[idx + 2:]
    remainder = re.sub(r"^(今天|明天|今日|明日|现在|最近|这周|本周|有什么|是什么|还有|的|怎么|啥|吗|呢|有没有)", "", remainder)
    remainder = remainder.strip()
    for key, keywords in _QUERY_KEYWORDS.items():
        for kw in keywords:
            if kw in remainder or remainder in kw:
                return key
    return None


def _find_image_query(text: str) -> str | None:
    """从消息中匹配图片查询关键词，返回图片查询 key；无匹配返回 None。"""
    if "光遇" not in text:
        return None
    for kw in sorted(_IMAGE_KEYWORDS.keys(), key=len, reverse=True):
        if kw in text:
            return _IMAGE_KEYWORDS[kw]
    return None


class SkyInfoEventListener(EventListener):

    async def initialize(self) -> None:
        await super().initialize()

        plugin_config = self.plugin.get_config() or {}
        self.api_key = sky_api.get_config_value(plugin_config, "api_key", "") or ""
        self.t1qq_api_key = sky_api.get_config_value(plugin_config, "t1qq_api_key", "") or ""
        self.enable_height = bool(
            sky_api.get_config_value(plugin_config, "enable_height", False)
        )

        # 内存缓存：每人绑定信息 {user_id: token}（重启即失效）
        self.bindings: dict[str, str] = {}

        @self.handler(GroupMessageReceived)
        async def group_handler(event_context: context.EventContext):
            await self._handle_event(event_context)

        @self.handler(PersonMessageReceived)
        async def person_handler(event_context: context.EventContext):
            await self._handle_event(event_context)

    # ==================== 核心入口 ====================

    async def _handle_event(self, event_context: context.EventContext) -> None:
        event = event_context.event
        message_chain = event.message_chain
        text = str(message_chain).strip()
        if not text:
            return

        # 帮助指令
        if text in _HELP_KEYWORDS or "光遇帮助" in text:
            await event_context.reply(
                platform_message.MessageChain(
                    [platform_message.Plain(text=self._build_help())]
                ),
                quote_origin=True,
            )
            event_context.prevent_default()
            return

        # 身高查询（付费，ovoav）
        if "身高" in text and "光遇" in text:
            await self._handle_height(event_context)
            event_context.prevent_default()
            return

        # 蜡烛/代币绑定
        if "光遇绑定" in text:
            await self._handle_bind(event_context, text)
            event_context.prevent_default()
            return
        if "光遇解绑" in text:
            await self._handle_unbind(event_context)
            event_context.prevent_default()
            return

        # 红石天气预报（t1qq，发多张图）
        if "光遇" in text and any(kw in text for kw in _RED_STONE_KEYWORDS):
            await self._handle_red_stone(event_context)
            event_context.prevent_default()
            return

        # 图片关键词查询（t1qq）
        image_key = _find_image_query(text)
        if image_key:
            await self._handle_image_query(event_context, image_key)
            event_context.prevent_default()
            return

        # 文字关键词查询（t1qq）
        topic = _extract_sky_topic(text)
        if topic:
            await self._handle_query(event_context, topic, text)
            event_context.prevent_default()
            return

        # 蜡烛/代币查询（ovoav，需绑定 token，放在图片/文字之后避免「大蜡烛」「季蜡位置」误触发）
        if "光遇" in text and any(kw in text for kw in _CANDLE_KEYWORDS):
            await self._handle_candle(event_context, text, str(event.sender_id))
            event_context.prevent_default()
            return

        # 不匹配则交回默认流程（不拦截）

    # ==================== 文字查询分发 ====================

    async def _handle_query(
        self,
        event_context: context.EventContext,
        topic: str,
        text: str,
    ) -> None:
        result_text = await sky_api.query_text(self.t1qq_api_key, topic)
        await event_context.reply(
            platform_message.MessageChain([platform_message.Plain(text=result_text)]),
            quote_origin=True,
        )

    # ==================== 图片查询 ====================

    async def _reply_image(self, event_context: context.EventContext, data: str) -> None:
        """根据图片数据格式（URL 或 base64）发送图片消息。"""
        if data.startswith("http://") or data.startswith("https://"):
            await event_context.reply(
                platform_message.MessageChain([platform_message.Image(url=data)]),
                quote_origin=True,
            )
        elif data.startswith("data:image"):
            await event_context.reply(
                platform_message.MessageChain([platform_message.Image(base64=data)]),
                quote_origin=True,
            )
        else:
            await event_context.reply(
                platform_message.MessageChain(
                    [platform_message.Image(base64=f"data:image/jpeg;base64,{data}")]
                ),
                quote_origin=True,
            )

    async def _handle_image_query(
        self,
        event_context: context.EventContext,
        image_key: str,
    ) -> None:
        data, name = await sky_api.query_image(self.t1qq_api_key, image_key)
        if name is None:
            await event_context.reply(
                platform_message.MessageChain([platform_message.Plain(text=data)]),
                quote_origin=True,
            )
            return
        await self._reply_image(event_context, data)

    async def _handle_red_stone(self, event_context: context.EventContext) -> None:
        urls, name = await sky_api.query_red_stone(self.t1qq_api_key)
        if name is None:
            await event_context.reply(
                platform_message.MessageChain([platform_message.Plain(text=urls[0])]),
                quote_origin=True,
            )
            return
        # 红石天气预报可能返回多张图片
        for url in urls:
            await self._reply_image(event_context, url)

    # ==================== 蜡烛/代币查询 ====================

    async def _handle_candle(
        self,
        event_context: context.EventContext,
        text: str,
        user_id: str,
    ) -> None:
        token = self.bindings.get(user_id)
        if not token:
            await event_context.reply(
                platform_message.MessageChain(
                    [platform_message.Plain(
                        text=(
                            "⚠ 查询蜡烛需要先绑定光遇小精灵 token。\n"
                            "请发送：光遇绑定 <token>\n"
                            "（token 在小精灵「我的」页面复制）"
                        )
                    )]
                ),
                quote_origin=True,
            )
            return

        query_type = "蜡烛变化查询"
        if "季蜡" in text:
            query_type = "季节蜡烛查询"
        elif "爱心" in text:
            query_type = "爱心变化查询"
        elif "升华" in text:
            query_type = "升华蜡烛查询"
        elif "代币" in text:
            query_type = "代币变化查询"
        elif "魔法" in text:
            query_type = "魔法变化查询"

        result_text = await sky_api.query_candle(self.api_key, user_id, token, query_type)
        await event_context.reply(
            platform_message.MessageChain([platform_message.Plain(text=result_text)]),
            quote_origin=True,
        )

    async def _handle_bind(
        self,
        event_context: context.EventContext,
        text: str,
    ) -> None:
        """处理「光遇绑定 <token>」。"""
        user_id = str(event_context.event.sender_id)
        m = re.search(r"绑定\s*[:：]?\s*(\S+)", text)
        if not m:
            await event_context.reply(
                platform_message.MessageChain(
                    [platform_message.Plain(
                        text=(
                            "用法：光遇绑定 <小精灵token>\n例如：光遇绑定 abc123...\n"
                            "解绑：光遇解绑"
                        )
                    )]
                ),
                quote_origin=True,
            )
            return

        token = m.group(1).strip()
        self.bindings[user_id] = token
        await event_context.reply(
            platform_message.MessageChain(
                [platform_message.Plain(text="✅ 绑定成功！发送「光遇蜡烛」即可查询")]
            ),
            quote_origin=True,
        )

    async def _handle_unbind(self, event_context: context.EventContext) -> None:
        user_id = str(event_context.event.sender_id)
        self.bindings.pop(user_id, None)
        await event_context.reply(
            platform_message.MessageChain([platform_message.Plain(text="✅ 已解绑")]),
            quote_origin=True,
        )

    # ==================== 身高查询（付费，ovoav） ====================

    async def _handle_height(self, event_context: context.EventContext) -> None:
        if not self.enable_height:
            await event_context.reply(
                platform_message.MessageChain(
                    [platform_message.Plain(
                        text=(
                            "⚠ 身高查询为付费接口（约0.03元/次），默认未开启。\n"
                            "如需使用，请在插件设置中开启 enable_height，并确保账户有余额。"
                        )
                    )]
                ),
                quote_origin=True,
            )
            return

        result_text = await sky_api.query_height(self.api_key)
        await event_context.reply(
            platform_message.MessageChain([platform_message.Plain(text=result_text)]),
            quote_origin=True,
        )

    # ==================== 工具方法 ====================

    def _build_help(self) -> str:
        lines = ["🕯 光遇助手使用帮助"]
        lines.append("")
        lines.append("直接发送关键词即可查询：")
        for cmd, desc in _QUERY_HELP:
            lines.append(f"  {cmd}  — {desc}")
        lines.append("")
        lines.append("（也可直接自然语言提问，AI 会自动调用工具查询）")
        lines.append("")
        lines.append("蜡烛/代币（需绑定 token）：")
        lines.append("  光遇绑定 <token>  — 绑定小精灵 token")
        lines.append("  光遇蜡烛 / 光遇季蜡 / 光遇代币  — 查询变化")
        lines.append("")
        lines.append("身高查询（付费可选）：")
        lines.append("  光遇身高  — 身高查询（需在插件设置开启）")
        return "\n".join(lines)
