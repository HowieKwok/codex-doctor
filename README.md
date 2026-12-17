# codex-doctor

ChatGPT / Codex 使用环境的**只读自检脚本**：一条命令检查本机网络出口、Chrome、桌面端与 Codex 认证、养号时长，逐项给出 `[通过]/[警告]/[不通过]/[提示]`，不通过或警告时直接打印「→ 操作」指引。

- 只读：不写文件、不改注册表/配置，只读取本机配置与进程 + 发起只读 HTTP GET/HEAD 请求
- 仅依赖 Python 标准库（Python 3.8+），无第三方包
- 跨平台：Windows / macOS（主要支持），Linux 尽力支持（无官方 ChatGPT 桌面端，对应项给出提示）
- 输出 UTF-8，Windows / macOS / Linux 终端均可直接阅读

> 仓库：<https://github.com/HowieKwok/codex-doctor>

## 快速开始

```bash
# Windows（python 或 py 均可；不要用 python3，部分是商店占位符）
python codex_doctor.py

# 用注册当天日期精确计算养号天数（推荐）
python codex_doctor.py --signup-date 2026-12-10

# macOS / Linux
python3 codex_doctor.py
python3 codex_doctor.py --signup-date 2026-12-10

# 重定向到文件时关闭彩色可省去 ANSI 转义
python codex_doctor.py --no-color > report.txt
```

参数：

| 参数 | 说明 |
|---|---|
| `--signup-date yyyy-MM-dd` | ChatGPT 账号注册日期；不传则按本机最早痕迹自动推测（并打印推测依据） |
| `--no-color` | 关闭彩色输出 |
| `-h, --help` | 查看帮助 |

退出码恒为 `0`（脚本只做检查，不把「不通过」当失败）。

## 检查项

输出固定分 5 个分区：网络出口、Chrome、桌面应用与 Codex 认证、养号时长、人工确认项。

### 第 1 步 · 网络出口（Clash Verge / TUN / 出口 IP / DNS / 时区）

| 检查项 | 通过标准 | 不通过/警告时提示 |
|---|---|---|
| Clash Verge 进程 | 存在 clash-verge / verge-mihomo / mihomo 进程（不含 clash-verge-service） | 启动 Clash Verge |
| TUN 开关 | `verge.yaml` 的 `enable_tun_mode: true` 且运行配置 `tun.enable: true` | 设置 → 打开「TUN 模式（虚拟网卡）」（不要只开系统代理） |
| TUN 虚拟网卡 | 存在 Up 的 TUN 网卡（Windows/Linux `Meta`、macOS `utunN`）且有 IPv4；IPv4 在 `198.18.0.0/16` 为通过 | 重开 TUN / 安装服务模式 |
| 严格路由 `strict-route` | `true` | 设置 → 虚拟网卡模式设置 → 打开「严格路由」 |
| Clash DNS | `dns.enable=true`、`enhanced-mode: fake-ip`、`dns-hijack` 含 `any:53`（块列表 / 流式 `[any:53]` / `tcp://`、`udp://` 前缀均可） | 在订阅扩展覆写/Merge 补上 |
| IPv6 | 顶层 `ipv6: false`、`dns.ipv6: false`、物理网卡无全局 IPv6 地址 | 关闭 Clash IPv6 与网卡 IPv6 |
| 出口 IP 信息 / 国家 | 出口在 **US** | 手动固定一个美国节点，别用香港/自动选择 |
| IP 标记 proxy / IP 类型 | 未被标记 proxy、`hosting=false`（非机房段）；主源不可达时按 ASN/组织名关键字推测并标注「推测」 | 换住宅/独享静态 IP，长期固定不变 |
| 系统时区与节点一致 | Windows 经 IANA→Windows 映射比对；mac/Linux 直接比对 IANA | 系统时区改为节点所在城市时区 |
| DNS 泄漏（fake-ip 生效） | `chatgpt.com` 解析为 `198.18.x.x`/`198.19.x.x` | 开 TUN+严格路由，让系统 DNS 稳定走 Clash |
| 系统时钟 | 与网络时间偏差 ≤ 60 秒 | 立即同步系统时间 |

出口 IP 查询主用 `ip-api.com`（带 hosting/proxy/timezone；免费接口仅 HTTP，降级到 `ipwho.is` / `ipinfo.io` 时这两个字段不可得，输出会标注「主源不可达，已降级，请人工复核」）。时钟偏差取 3 个动态接口（ip-api / ipinfo / GitHub API）Date 头的中位数，不足 2 个再补静态站，单个缓存源不会把偏差带偏。Teredo/ISATAP 等伪隧道接口、macOS 系统自带的无 IP utun、其他 VPN 网卡均不计入 Clash TUN 网卡，也不冒充物理 IPv6；Clash 进程精确匹配 `clash-verge` / `verge-mihomo` / `mihomo`（不含 `clash-verge-service`）。进程 / 网卡 / 时区等采集命令失败（不可用或超时）时，对应项输出「警告：采集失败」而不会误报为「未检测到」或假通过。

### 第 1~3 步 · Chrome 浏览器环境

| 检查项 | 通过标准 | 说明 |
|---|---|---|
| Chrome 语言（英文优先） | 任一配置文件语言以 `en-US` 开头 | 建议单独建英文配置文件专登 ChatGPT/Apple |
| Chrome 安全 DNS（DoH） | 所有配置文件均未开启 `secure` 模式 | 避免绕过 Clash DNS |
| Chrome WebRTC 策略 | 任一配置文件为 `disable_non_proxied_udp`，或检测到 Chrome 策略 `WebRtcIPHandling=disable_non_proxied_udp`（Windows 注册表 `HKLM/HKCU\SOFTWARE\Policies\Google\Chrome`；macOS `defaults read com.google.Chrome`；Linux `/etc/opt/chrome/policies/{managed,recommended}/*.json`） | 新版 Chrome 已移除「更多内容设置 → WebRTC」入口，按提示写策略后到 chrome://policy 重载并到 browserleaks.com/webrtc 验证 |

### 第 3 步补充 · ChatGPT 桌面应用 / Codex 认证（手机号验证）

| 检查项 | 通过标准 | 说明 |
|---|---|---|
| ChatGPT 桌面应用 | 检测到 `OpenAI.*` Store 包或 ChatGPT 进程（macOS：`/Applications/ChatGPT.app`；Linux 记提示） | 从 chatgpt.com/download 或 Microsoft Store 安装 |
| Codex 认证（`.codex/auth.json`） | `~/.codex/auth.json` 存在且含 `tokens` 或 `OPENAI_API_KEY`；只报告修改时间与结构，不输出任何令牌内容；坏 JSON 或无认证字段记警告 | 不存在 = 桌面端/Codex 尚未完成登录；若触发手机号验证，需支持地区的真实手机号（+86/港澳号、VoIP、接码平台不行） |
| 桌面端代理兜底配置（可选） | 仅提示 `.codex/.env` 是否含 `HTTP_PROXY`、`config.toml` 是否 `supports_websockets = false` | 仅当桌面端 `Reconnecting 1/5` / 等待网络 时才需要 |

### 养号时长

| 已过天数 | 级别 | 文案 |
|---|---|---|
| < 7 天 | 警告 | 还差 N 天满 7 天，期间别换节点、别上脚本 |
| 7–13 天 | 通过 | 已满 7 天下限，养到 14 天更稳 |
| ≥ 14 天 | 通过 | 已过 14 天建议期 |
| 起始日晚于今天 | 警告 | 检查 `--signup-date` 或系统日期 |
| 无来源且未传参 | 提示 | 用注册当天日期重跑 `--signup-date` |

自动推测来源（取最早，按需显示）：`~/.codex/auth.json`、`~/.codex`、`~/.codex/sessions`、`%APPDATA%\Codex`、`%APPDATA%\OpenAI`、`%LOCALAPPDATA%\OpenAI`、`%LOCALAPPDATA%\Codex`、`%LOCALAPPDATA%\Packages\OpenAI*`（macOS 为 `~/Library/Application Support/{Codex,OpenAI}`，Linux 为 `~/.config` / `~/.local/share`）。时间戳取法：macOS 用 birthtime、Windows 用 ctime（创建时间）、Linux 无创建时间退回 mtime（仅近似，输出会注明），真实注册日请用 `--signup-date`。

### 人工确认项（脚本查不到）

脚本末尾固定打印 6 条人工核对清单：browserleaks DNS/WebRTC 复核；美区 Apple ID 与免税州地址；iPhone 官方 App 与代理客户端；注册与报错处理；Apple 美国官网礼品卡 → App 内订阅 Plus；长期保号纪律。

## 平台差异

| 能力 | Windows | macOS | Linux |
|---|---|---|---|
| Clash 配置目录 | `%APPDATA%\io.github.clash-verge-rev.clash-verge-rev\` | `~/Library/Application Support/io.github.clash-verge-rev.clash-verge-rev/` | `~/.config/.../verge.yaml` + `~/.local/share/...` |
| 进程 / 网卡 | `tasklist` / `ipconfig /all`（中文/英文输出均可，媒体断开与 Teredo/ISATAP 伪接口已处理） | `ps` / `ifconfig`（utun 无 status 行，按 flags 的 UP 判断）+ `scutil --dns` | `ps` / `ip -o addr,link` + `/etc/resolv.conf` |
| 时区 | `tzutil /g` + 映射表 | `readlink /etc/localtime` | `timedatectl` / `/etc/timezone` |
| Chrome 数据目录 | `%LOCALAPPDATA%\Google\Chrome\User Data` | `~/Library/Application Support/Google/Chrome` | `~/.config/google-chrome` |
| 桌面应用 | Store 包 / `ChatGPT.exe` | `ChatGPT.app` | 无官方桌面端（提示跳过） |

## 开发与测试

```bash
python -m unittest -v test_codex_doctor
```

- 72 个离线单元测试：YAML 段解析与注释、dns-hijack 多种写法（块列表/流式/`tcp://`/`udp://`）、Clash/出口/时区/Chrome/应用/认证/养号判定、Windows 中文/英文 ipconfig 解析（含媒体断开、Teredo/ISATAP 伪接口、多行续行 DNS）、macOS ifconfig（无 status 行的 utun、系统自带无 IP 的 utun0/utun1）、其他 VPN 网卡与 `clash-verge-service` 排除、Linux ip 解析、采集失败不冒充结论、时钟中位数、Chrome 畸形配置、WebRtcIPHandling 策略检测与 reg query 解析、机房关键字推测、auth 读取失败、注释配置、时区映射表一致性、边界值、所有 WARN/FAIL 必有修复指引、输出 GBK 可编码、只读源码检查、`--help`、注入假采集的 `main()` 端到端。
- 源码为只读声明：测试会检查不存在写文件/写注册表/`os.system` 调用，网络请求仅 GET/HEAD。

项目结构：

```
codex_doctor.py        # 单文件实现（纯函数判定 + 平台采集 + 渲染）
test_codex_doctor.py   # 离线单元测试
README.md
```

## 声明与风险

- 本工具只做检查与提示，不修改任何配置，也**不能保证账号不被封**。OpenAI 官方明确：从不支持地区访问或使用不支持地区的付款方式，账号可被封锁或停用；香港、澳门、中国内地不在支持列表。
- 使用免税州账单地址省销售税属于灰色地带，存在违反平台条款与当地税法的合规风险，请自行评估。
- 部分检测为本地近似判断（DNS 用系统解析是否返回 fake-ip、WebRTC 读 Chrome 配置文件与 WebRtcIPHandling 策略、ip-api 不可达时机房类型按组织名关键字推测），浏览器端泄漏请按输出中的人工确认项到 browserleaks 复核。
