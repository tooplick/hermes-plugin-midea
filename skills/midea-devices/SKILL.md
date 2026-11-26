---
name: midea-devices
description: Control Midea (美的) appliances through the midea plugin — how to read live status and which raw protocol fields to send for a control command. Load this before any midea_control call; every appliance type uses different keys.
---

# 美的家电控制：参数怎么传

这个技能解释 `midea_list_devices` / `midea_get_status` / `midea_control` 三个工具**该怎么用、该传什么**。工具本身不替你翻译「制冷 26 度」，参数必须是设备自己的协议字段名。

## 铁律：先读再写

任何时候要下发控制，先调 `midea_get_status`：

1. 它返回的是这台设备**真实上报的字段集合**，设备型号不同字段完全不同（46 个型号，13 个有温控，其余是开关/数值/选择器）。
2. `midea_control` 只接受你在 status 里见过的 key。**不要凭型号名字猜字段**。
3. 插件会自动先读一次实时状态，剔除你要改的 key 后作为基线一起发（设备 Lua 是「先应用 status 再叠加 control」），所以一次控制只需传要改的字段。

### `control_schema`：不用背表，直接照抄

`midea_get_status` 的返回里除了 `status`，还有 `control_schema`——它按设备型号给出**可写字段 → 原始协议值**的映射，直接照它组装 `control` 即可：

```json
{
  "type": "T0xAC",
  "climate": {
    "power_key": "power",
    "hvac_modes":  {"cool": {"mode": "cool", "power": "on"}, "off": {"power": "off"}},
    "target_temperature": ["temperature", "small_temperature"],
    "min_temp": 17, "max_temp": 30,
    "fan_modes":   {"auto": {"wind_speed": 102}, "low": {"wind_speed": 40}},
    "swing_modes": {"both": {"wind_swing_lr": "on", "wind_swing_ud": "on"}},
    "preset_modes": {"eco": {"eco": "on"}}
  },
  "writable": {"SWITCH": {"aux_heat": "on/off"}}
}
```

用法：用户说「制冷 26 度」→ 取 `hvac_modes["cool"]` 得到 `{"mode":"cool","power":"on"}`，再补 `temperature: 26`，合并下发。用户说「风大一点」→ 取 `fan_modes["high"]`。字段对不上就用 `status` 里的真实字段名。

`control_schema` 缺失（未知型号）时，退回 `status` 实际字段 + 下方型号表；两者都没有就想清楚再问用户，不要盲发。

## 通用调用形状

```
midea_list_devices()                          → 设备列表 + applianceCode + device_type
midea_get_status(device="<code 或名字>")      → 该设备当前全部属性
midea_control(device="<code 或名字>", control={...})
```

- `device` 可以是 `applianceCode`（数字串）或设备名。名字只做**唯一**匹配，模糊命中多台会直接报错而不是乱猜。
- 设备必须在插件配置 `allow_devices` 白名单里，否则读和写都被拒（默认空 = 全部只读）。
- 温度会被钳制在 `temp_min`/`temp_max`（默认 16–30）之间。

## 空调类（最常见，13 个型号里有温控）

以 `T0xAC`（美的分体/壁挂主流型号）为例，`midea_get_status` 返回后按字段写：

| 意图 | 传什么 |
|---|---|
| 开机 | `{"power": "on"}` |
| 关机 | `{"power": "off"}` |
| 制冷 26°C | `{"power": "on", "mode": "cool", "temperature": 26, "small_temperature": 0}` |
| 制热 22.5°C | `{"power": "on", "mode": "heat", "temperature": 22, "small_temperature": 0.5}` |
| 送风 | `{"power": "on", "mode": "fan"}` |
| 除湿 | `{"power": "on", "mode": "dry"}` |
| 自动 | `{"power": "on", "mode": "auto"}` |
| 风速 | `{"wind_speed": 20}` 静音 / 40 低 / 60 中 / 80 高 / 100 满 / 102 自动 |
| 左右摆风 | `{"wind_swing_lr": "on"}` |
| 上下摆风 | `{"wind_swing_ud": "on"}` |
| 节能 | `{"eco": "on"}` |
| 舒适省电 | `{"comfort_power_save": "on"}` |
| 强劲 | `{"strong_wind": "on"}` |
| 电辅热 | `{"ptc": "on"}` |

**半度必须拆两个字段**：`temperature` 是整数位，`small_temperature` 只能是 `0` 或 `0.5`。直接传 `26.5` 插件会自动拆成 `temperature: 26, small_temperature: 0.5`；小数 <0.25 会被舍掉（上游为防浮点噪声）。

注意 `T0xAC` 的风扇模式值是 `"fan"` 不是 `"fan_only"` —— 上表的 `mode` 列是**协议值**，`fan_only` 只是 HA 的友好名。

## 其他型号：字段名完全不同，必须查表

真实差异示例（全部来自上游 `device_mapping/`）：

| 型号 | 品类 | 电源字段 | 关键差异 |
|---|---|---|---|
| `T0xAC` | 空调 | `power` | `mode` 用字符串；`temperature`+`small_temperature` |
| `T0x21` | 中央空调 | `run_mode` | 模式是**数字字符串** `"0"`–`"5"`；`fan_speed` 也是 `"0"`–`"8"` |
| `T0x44` | 空调 | `power` | `mode` 是**整数** 1–5；`wind_speed` 30/60/90/102 |
| `T0xCC` | 空调 | `power` | **嵌套点号**：`mode.current`、`wind_speed.level`、`temperature.current` |
| `T0xCF` | 热泵 | `power_state` | `run_mode` + `heat_enable`/`cool_enable` 分开开关 |
| `T0x13` | 风扇/浴霸 | `fan_power` | `fan_scene` 场景字符串；温控字段 `const_temperature_value` |
| `T0x5D` | 洗衣机 | `power_switch` | `ice_making_mode`、`cleaning_switch`、`uv_sterilization_switch` |
| `T0xB8` | 扫地机 | — | `work_status`、`sweep_mop_mode`、`mop`、`sub_work_status` |

完整 46 个型号的写入字段见 `references/device-types.md`。

## 登录与 token（用户最常问的坑）

**不需要每次控制都重新登录。** 插件进程内常驻一个 `aiohttp` 会话 + 一份 access token，
三种情况分别处理：

| 情况 | 行为 | 实测 |
|---|---|---|
| 同一会话内连续控制 | 内存里直接复用，零额外请求 | 首次 750ms，之后一次真实调用 589ms（只是业务请求） |
| 会话结束（`on_session_end`）、进程重启 | 从 `plugin-data/.../state.json` 恢复 token，**不登录** | 关闭会话后再次调用：登录耗时 **0ms、登录请求 0 次** |
| token 到期（美的云约 24h） | 引擎内部自动重登，插件把**新 token 立刻写回缓存** | 伪造失效 token → `engine_relogin=True, cache_updated=True` |

关键点：插件把缓存 TTL 设成 **20 小时**（比云端的 24h 更短），所以不会拿着已死的
token 去撞 `40002`；真撞上了也会自动重登并把新 token 落盘，不会陷入「每次都要登录」的循环。

只有一种情况会真的重新登录：缓存文件被删、账号密码错了、或缓存超过 20 小时且进程是新起的
（那就登一次，再存 20 小时）。

## 失败信号怎么读

| 返回 | 含义 | 下一步 |
|---|---|---|
| `configured: false` | 没配 `MIDEA_ACCOUNT`/`MIDEA_PASSWORD` | 让用户写进 `.env` |
| `device ... is not in allow_devices` | 白名单没开 | 加到 `plugins.entries.midea.settings.allow_devices` |
| `unknown device` | 名字没匹配上 | 先 `midea_list_devices` 拿准确 code |
| `cloud_error.code == "1307"` | **设备离线**（云端明确说的，不是代码问题） | 让用户开空调电源/检查 Wi-Fi，别重复重试 |
| `cloud_error.code` 其他值 | 云端业务错误 | 把 `cloud_error.msg` 原样报给用户 |
| `ok: false` + `the cloud did not acknowledge` | 云端没确认 | 可能是设备刚断线（1306 无异步应答） |

## 不要做的事

- 不要一次发整份状态去「显式设置」—— 只传要改的字段，基线由插件自动补。
- 不要批量全屋开机。一次一台，逐台确认 `ok: true`。
- 不要传 `fan_only`、`26.5` 这类友好值给非 `T0xAC` 型号 —— 各型号协议不同，查表。
- 不要假设型号 = 品类。`T0x13` 和 `T0xAC` 都带 climate 实体，但一个是风扇一个是空调。
