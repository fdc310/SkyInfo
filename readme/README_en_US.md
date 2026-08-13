# SkyInfo (光遇助手)

🕯 A LangBot plugin that queries "Sky: Children of the Light" daily quests, season countdown, red stone weather forecast, and image-based locations (daily candles, seasonal candles, magic, spirits, quest locations).

Data source: [T1QQ API](https://api.t1qq.com/type/2) (free endpoints) + [Unicorn API](https://www.ovoav.com/) (height, candle/token).

## ✨ Two Trigger Modes

### 1. AI Auto-Invoke (Recommended)
The plugin provides **Tool components**. LangBot's LLM understands natural language and calls the tools automatically — no commands to remember:

> Just ask: "What quests does Sky have today?", "When does the season end?", "Is there a red stone today?", "What free magic is available today?", "Check my Sky candles"

### 2. Keyword Trigger
Messages containing "光遇" + a query keyword trigger the query directly:

| Input | Description | Type | Source |
| --- | --- | --- | --- |
| 光遇任务 | Daily quests | Text | t1qq |
| 光遇季节 | Season countdown | Text | t1qq |
| 光遇魔法 | Today's free magic | Text | t1qq |
| 光遇红石 | Red stone weather | Image | t1qq |
| 光遇大蜡烛 | Large candle location | Image | t1qq |
| 光遇季蜡位置 | Seasonal candle location | Image | t1qq |
| 光遇魔法图 | Free magic location | Image | t1qq |
| 光遇复刻 | Spirit location | Image | t1qq |
| 光遇任务位置 | Quest location | Image | t1qq |
| 光遇蜡烛 | Candle/token changes (token binding) | Text | ovoav |
| 光遇身高 | Height query (paid) | Text | ovoav |
| 光遇帮助 | Help menu | - | - |

### Daily Cache
Daily data (quests, candle/seasonal/magic locations, spirits, red stone, season countdown) does not change within a day. The plugin queries the API **only once per day** and reuses the cache for subsequent queries, saving API quota.

## Configuration

Configure in LangBot plugin settings:

| Config | Required | Description |
| --- | --- | --- |
| `t1qq_api_key` | ✅ | T1QQ API key (all free endpoints), apply at https://api.t1qq.com/user/key |
| `api_key` | ❌ | Unicorn API key (height, candle/token), apply at https://ovoav.com/user/key |
| `enable_height` | ❌ | Enable paid height query, default `false` |

## Install

1. Upload `dist/fdc310-SkyInfo-0.3.0.lbpkg` in LangBot WebUI "Extensions → Plugins"
2. Configure `t1qq_api_key` (free endpoints) and `api_key` (height/candle)

## Candle Token Binding

To query candle changes you need to bind your Sky "精灵" token:

```
光遇绑定 <token>
光遇解绑
```

## Disclaimer

For educational use only. Data is from third-party APIs (T1QQ api.t1qq.com, Unicorn ovoav.com).
Please comply with their terms of service and the game's official rules. Users are responsible for any paid API costs.
