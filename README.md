# hermes-plugin-midea

Hermes 插件：通过美的云 API 控制美的（美的美居 / MSmartHome）家电。

注册三个工具 + 一个斜杠命令：

| 能力 | 名称 |
|---|---|
| 列设备 | `midea_list_devices` |
| 读状态 | `midea_get_status` |
| 发控制 | `midea_control` |
| 斜杠命令 | `/midea list \| status <设备> \| on <设备> \| off <设备>` |

## 依赖的三方代码

`midea/core/` 逐字取自 [sususweet/midea_auto_cloud](https://github.com/sususweet/midea_auto_cloud)
（Apache-2.0，commit `e0c0b13` / v0.4.22）的 `custom_components/midea_auto_cloud/core/`，
只额外加了一个 `__init__.py`（上游该目录没有，靠父包的 `..core` 相对导入）。上游模块一行未改。

没搬的部分：Home Assistant 平台外壳（`climate.py` 等）、`core/session_store.py`（绑 hass）、
`device_mapping/`（绑 HA 常量，只当字段名参考）。本插件走的是**纯云端**路径，
不需要设备的 `.lua` 协议文件，因此不需要 `lupa` 才能工作（manifest 里仍声明它，
因为 `device.py` 导入时会 require）。

## 安装

从 GitHub 装（推荐）：

```bash
hermes plugins install tooplick/hermes-plugin-midea --enable
```

或本地开发：

```bash
cp -r ./ ~/.hermes/plugins/midea/
hermes plugins validate ~/.hermes/plugins/midea
hermes plugins enable midea
```

凭据走 Hermes 的标准 secret 路径，不进 config.yaml：

```bash
hermes secrets set MIDEA_ACCOUNT 你的账号
hermes secrets set MIDEA_PASSWORD 你的密码
```

## 配置

`~/.hermes/config.yaml`：

```yaml
plugins:
  entries:
    midea:
      settings:
        server: 美的美居          # 或 MSmartHome
        allow_devices: ["1234567"] # 设备 applianceCode，空 = 全部只读
        temp_min: 16
        temp_max: 30
        session_ttl_hours: 20      # 缓存 token 有效期，须 < 24（云端 token 约 1 天过期）
```

**token 缓存（不用每次登录）**：登录一次后，插件把 `access_token` +
`aes_key`/`aes_iv` 存到 `plugin-data/<ns>/state.json`。之后同一进程内直接复用；
进程重启或会话结束（`on_session_end`）也从缓存恢复，**不再登录**。实测两个独立进程：
`_get_client` 分别 5ms / 4ms、登录请求 0 次。云端 token 约 24h 过期，所以缓存 TTL 默认
20h；真过期了引擎会在内部自动重登，插件同时把**新 token 写回缓存**，不会反复登录。

**allow_devices 是白名单，默认空。** 空着也能 `midea_list_devices` 看设备，
但 `midea_get_status` / `midea_control` 会拒绝——因为这两个动的是真实硬件。
第一次用：先 `midea_list_devices` 拿到 code，再填进 allowlist。

## 安全边界

- 温度类字段（`temperature` / `target_temperature` / `small_temperature`）在出网前按
  `temp_min`/`temp_max` 钳制，超出即夹紧并在返回里标记 `clamped: true`。
- 没有批量动作：一次调用只作用于一台设备。
- `midea_control` 必须显式给 `control` 对象，不接受空对象。
- token 缓存在 `ctx.state`（落盘 `<hermes_home>/plugin-data/<ns>/state.json`，按 profile 隔离），
  TTL 默认 20 小时、上限 24；过期自动重登并刷新缓存。

## 为什么是插件，不是 MCP

MCP 每次调用起子进程，进程一结束 token 就没了，于是**每次控制都要重登一次**（实测登录链路
~880ms：`/v1/user/login/id/get` → `/mj/user/login` → 两个列表接口）。插件在进程内常驻
`aiohttp` 会话并缓存 token，跨进程复用，实测 `_get_client` 只要 4–5ms、登录请求 0 次。

参数知识也走双通道：`midea_get_status` 返回值带 `control_schema`（型号级「友好值 → 原始字段」
映射），另有内嵌 skill 讲解 46 个型号的差异。