#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ChatGPT / Codex 环境自检（只读脚本）

只读取本机配置/进程并做只读网络查询；不写文件、不改注册表、不改任何设置。
不通过/警告项会打印「→ 操作」指引。仅依赖 Python 标准库，兼容 Python 3.8+。

用法：
    python codex_doctor.py
    python codex_doctor.py --signup-date 2026-12-10
    python codex_doctor.py --no-color
"""
import argparse
import csv
import email.utils
import json
import locale
import os
import platform
import re
import socket
import statistics
import subprocess
import sys
import threading
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

STATUS_LABEL = {"PASS": "通过", "WARN": "警告", "FAIL": "不通过", "INFO": "提示"}
STATUS_COLOR = {"PASS": "\033[32m", "WARN": "\033[33m", "FAIL": "\033[31m", "INFO": "\033[36m"}
RESET = "\033[0m"

CLASH_DIR_NAME = "io.github.clash-verge-rev.clash-verge-rev"
CLASH_NAMES = ("clash-verge", "verge-mihomo", "mihomo")
FAKE_IP_RE = re.compile(r"^198\.1[89]\.")

# IANA → Windows 时区 ID（仅美国时区需要；macOS/Linux 直接比对 IANA 字符串）
WINDOWS_TZ = {
    "America/New_York": "Eastern Standard Time",
    "America/Detroit": "Eastern Standard Time",
    "America/Indiana/Indianapolis": "Eastern Standard Time",
    "America/Indiana/Vincennes": "Eastern Standard Time",
    "America/Indiana/Marengo": "Eastern Standard Time",
    "America/Indiana/Petersburg": "Eastern Standard Time",
    "America/Indiana/Vevay": "Eastern Standard Time",
    "America/Kentucky/Louisville": "Eastern Standard Time",
    "America/Kentucky/Monticello": "Eastern Standard Time",
    "America/Chicago": "Central Standard Time",
    "America/Indiana/Chicago": "Central Standard Time",
    "America/Indiana/Knox": "Central Standard Time",
    "America/Indiana/Tell_City": "Central Standard Time",
    "America/Menominee": "Central Standard Time",
    "America/North_Dakota/Center": "Central Standard Time",
    "America/North_Dakota/New_Salem": "Central Standard Time",
    "America/North_Dakota/Beulah": "Central Standard Time",
    "America/Denver": "Mountain Standard Time",
    "America/Boise": "Mountain Standard Time",
    "America/Phoenix": "US Mountain Standard Time",
    "America/Los_Angeles": "Pacific Standard Time",
    "America/Anchorage": "Alaskan Standard Time",
    "America/Juneau": "Alaskan Standard Time",
    "America/Nome": "Alaskan Standard Time",
    "America/Sitka": "Alaskan Standard Time",
    "America/Yakutat": "Alaskan Standard Time",
    "America/Metlakatla": "Alaskan Standard Time",
    "America/Adak": "Aleutian Standard Time",
    "Pacific/Honolulu": "Hawaiian Standard Time",
}
TZ_HINT = {
    "America/New_York": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Detroit": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Indiana/Indianapolis": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Indiana/Vincennes": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Indiana/Marengo": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Indiana/Petersburg": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Indiana/Vevay": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Kentucky/Louisville": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Kentucky/Monticello": "(UTC-05:00) 东部时间(美国和加拿大)",
    "America/Chicago": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/Indiana/Chicago": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/Indiana/Knox": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/Indiana/Tell_City": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/Menominee": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/North_Dakota/Center": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/North_Dakota/New_Salem": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/North_Dakota/Beulah": "(UTC-06:00) 中部时间(美国和加拿大)",
    "America/Denver": "(UTC-07:00) 山地时间(美国和加拿大)",
    "America/Boise": "(UTC-07:00) 山地时间(美国和加拿大)",
    "America/Phoenix": "(UTC-07:00) 山地时间(亚利桑那州)",
    "America/Los_Angeles": "(UTC-08:00) 太平洋时间(美国和加拿大)",
    "America/Anchorage": "(UTC-09:00) 阿拉斯加时间",
    "America/Juneau": "(UTC-09:00) 阿拉斯加时间",
    "America/Nome": "(UTC-09:00) 阿拉斯加时间",
    "America/Sitka": "(UTC-09:00) 阿拉斯加时间",
    "America/Yakutat": "(UTC-09:00) 阿拉斯加时间",
    "America/Metlakatla": "(UTC-09:00) 阿拉斯加时间",
    "America/Adak": "(UTC-10:00) 阿留申时间",
    "Pacific/Honolulu": "(UTC-10:00) 夏威夷时间",
}

MANUAL_ITEMS = [
    "browserleaks.com/webrtc：公网 IP 应等于出口 IP；browserleaks.com/dns：DNS 不应出现国内运营商；ping0.cc / scamalytics.com：看 IP 风险分",
    "iPhone：新建美区 Apple ID（地区美国、付款方式 None、账单地址在免税州 DE/OR/MT/NH/AK），只在 App Store 登录，不登 iCloud",
    "iPhone：下载官方 ChatGPT（发布者 OpenAI）与代理客户端（Karing / sing-box MT / Shadowrocket），锁定同一美国节点或同城",
    "注册 ChatGPT：Chrome 英文配置文件走美国节点，在 chatgpt.com 用邮箱注册；报 unsupported country / too many requests 时清缓存或换更干净的美国节点，别连试",
    "付款：Apple 美国官网 apple.com/shop/gift-cards 用招行 VISA 买 $25/$50 电子卡（失败一次就停），App Store 兑换后到 iPhone ChatGPT App 内订阅 Plus $19.99；不要网页直刷招行 VISA、不要用港区 Apple ID、不要买第三方低价卡/成品号/代充",
    "长期：固定节点不跨区、一机一号不共号、不用接码号、不登低价区；被封先申诉（openai.com/form/appeal），不要立刻重注册",
]


@dataclass(frozen=True)
class Check:
    status: str  # PASS / WARN / FAIL / INFO
    name: str
    detail: str = ""
    fix: str = ""


# ======================= 纯函数：解析与判定（可离线单测） =======================

def _strip_comment(line):
    """去掉 YAML 行尾注释（# 前有空白或位于行首）"""
    return re.sub(r"(^|\s)#.*$", "", line)


def parse_yaml_section(lines, section):
    """取顶层 key 下缩进行列表（极简 YAML 读取，不依赖第三方库）"""
    out, inside = [], False
    for raw in lines:
        line = _strip_comment(raw)
        m = re.match(r"^([A-Za-z0-9_-]+):", line)
        if m:
            inside = (m.group(1) == section)
            continue
        if inside and re.match(r"^\s+", line):
            out.append(line)
    return out


def section_value(section_lines, key):
    rx = re.compile(r"^\s+" + re.escape(key) + r":\s*(.+?)\s*$")
    for raw in section_lines:
        m = rx.match(_strip_comment(raw))
        if m:
            return m.group(1).strip("\"'")
    return None


def top_level_value(lines, key):
    rx = re.compile(r"^" + re.escape(key) + r":\s*(\S+)")
    for raw in lines:
        m = rx.match(_strip_comment(raw))
        if m:
            return m.group(1).strip("\"'")
    return None


# 排除伪隧道接口（Teredo / ISATAP / 6to4），避免被误当成 Clash TUN 网卡
PSEUDO_ADAPTER_RE = re.compile(r"teredo|isatap|6to4|pseudo|kernel debug", re.I)
# 排除其他 VPN 软件的隧道网卡，避免 Clash TUN 没开时误命中
OTHER_VPN_RE = re.compile(r"wireguard|openvpn|tailscale|zerotier|nordlynx|proton|surfshark|expressvpn|"
                          r"globalprotect|anyconnect|fortinet|sangfor|easyconnect", re.I)


def find_tun_adapters(adapters):
    """识别 Clash TUN 网卡（Windows/Linux: Meta、macOS: utunN 等）。
    要求 Up 且至少有一个 IPv4：macOS 自带的 utun0/utun1 是 Up 但没有 IP，不能算 Clash TUN"""
    tun = []
    for a in adapters:
        name = a.get("name") or ""
        desc = a.get("desc") or ""
        if (PSEUDO_ADAPTER_RE.search(name) or PSEUDO_ADAPTER_RE.search(desc)
                or OTHER_VPN_RE.search(name) or OTHER_VPN_RE.search(desc)):
            continue
        if a.get("up") and a.get("ipv4") and (re.search(r"meta|tun|clash|mihomo", name, re.I)
                                              or re.search(r"tunnel|wintun|meta", desc, re.I)):
            tun.append(a)
    return tun


def _is_clash_process(name):
    """精确匹配 Clash Verge / mihomo 进程名（排除 clash-verge-service 等）"""
    base = str(name).replace("\\", "/").rsplit("/", 1)[-1].lower()
    if base.endswith(".exe"):
        base = base[:-4]
    return base in CLASH_NAMES


def get_tun_dns(adapters):
    for a in find_tun_adapters(adapters):
        if any(FAKE_IP_RE.match(ip) for ip in a.get("ipv4", [])):
            return list(a.get("dns", []))
    return []


def has_dns_hijack(tun_sec):
    """dns-hijack 兼容块列表、流式 [any:53]、tcp:// / udp:// 前缀（注释已在 parse_yaml_section 剥离）"""
    text = "\n".join(tun_sec)
    for m in re.finditer(r"dns-hijack:\s*\[([^\]]*)\]", text):
        for item in m.group(1).split(","):
            item = item.strip().strip("\"'")
            if re.match(r"^(?:(?:tcp|udp)://)?any:53$", item):
                return True
    for ln in tun_sec:
        if re.match(r"^\s*-\s*['\"]?(?:(?:tcp|udp)://)?any:53['\"]?\s*$", ln):
            return True
    return False


def build_clash_checks(procs, verge_text, rt_text, adapters):
    checks = []
    if procs is None:
        checks.append(Check("WARN", "Clash Verge 进程", "进程枚举失败（tasklist / ps 命令不可用或超时），无法判断 Clash 是否运行",
                            "手动确认 Clash Verge 已启动，或修复系统命令后重跑"))
    else:
        running = sorted({str(p).replace("\\", "/").rsplit("/", 1)[-1]
                          for p in procs if _is_clash_process(p)})
        if running:
            checks.append(Check("PASS", "Clash Verge 进程", ", ".join(running)))
        else:
            checks.append(Check("FAIL", "Clash Verge 进程", "未检测到 clash-verge / verge-mihomo 进程",
                                "先启动 Clash Verge，确认 TUN 模式已开启后重跑本脚本"))

    lines = (rt_text or "").splitlines()
    tun_sec = parse_yaml_section(lines, "tun")
    dns_sec = parse_yaml_section(lines, "dns")

    verge_tun = None
    if verge_text:
        m = re.search(r"(?m)^enable_tun_mode:\s*(\S+)", verge_text)
        if m:
            verge_tun = m.group(1)
    tun_enable = section_value(tun_sec, "enable")
    if verge_tun == "true" and tun_enable == "true":
        checks.append(Check("PASS", "TUN 开关", "verge.yaml enable_tun_mode=true；运行配置 tun.enable=true"))
    else:
        checks.append(Check("FAIL", "TUN 开关",
                            f"verge.yaml enable_tun_mode={verge_tun}；运行配置 tun.enable={tun_enable}",
                            "Clash Verge → 设置 → 打开「TUN 模式（虚拟网卡）」（不要只开系统代理），等网卡出现后重跑"))

    adapters_ok = adapters is not None
    adapters = adapters or []
    tun_adapters = find_tun_adapters(adapters) if adapters_ok else []
    tun_info, tun_ok = [], False
    for a in tun_adapters:
        ips = a.get("ipv4", [])
        dns = a.get("dns", [])
        tun_info.append(f'{a.get("name")} IP={",".join(ips)} DNS={",".join(dns)}')
        if any(FAKE_IP_RE.match(ip) for ip in ips):
            tun_ok = True
    if not adapters_ok:
        checks.append(Check("WARN", "TUN 虚拟网卡", "网卡信息采集失败（ipconfig / ifconfig / ip 命令不可用或超时），无法判断 TUN 网卡",
                            "修复系统命令后重跑；或手动确认 Clash Verge TUN 模式已开启并出现虚拟网卡"))
    elif not tun_adapters:
        checks.append(Check("FAIL", "TUN 虚拟网卡", "未找到处于 Up 状态的 TUN 网卡",
                            "Clash Verge → 设置 → 打开「TUN 模式」，并确认已安装「服务模式」（Service Mode）"))
    elif tun_ok:
        checks.append(Check("PASS", "TUN 虚拟网卡", " | ".join(tun_info)))
    else:
        checks.append(Check("WARN", "TUN 虚拟网卡", "网卡存在但 IP 不在 198.18.0.0/16：" + " | ".join(tun_info),
                            "在 Clash Verge 重新开关一次 TUN 模式；确认 fake-ip 范围是 198.18.0.1/16"))

    strict = section_value(tun_sec, "strict-route")
    if strict == "true":
        checks.append(Check("PASS", "严格路由 strict-route", "true"))
    else:
        checks.append(Check("WARN", "严格路由 strict-route", f"当前 {strict}",
                            "Clash Verge → 设置 → 虚拟网卡模式设置 → 打开「严格路由」，防止流量绕过 TUN 直连"))

    dns_enable = section_value(dns_sec, "enable")
    enh = section_value(dns_sec, "enhanced-mode")
    fake_range = section_value(dns_sec, "fake-ip-range")
    hijack = has_dns_hijack(tun_sec)
    if dns_enable == "true" and enh == "fake-ip" and hijack:
        checks.append(Check("PASS", "Clash DNS（fake-ip + 劫持 53 端口）",
                            f"enhanced-mode={enh}，fake-ip-range={fake_range}，dns-hijack 含 any:53"))
    else:
        checks.append(Check("FAIL", "Clash DNS（fake-ip + 劫持 53 端口）",
                            f"dns.enable={dns_enable}，enhanced-mode={enh}，dns-hijack any:53={hijack}",
                            "订阅配置需含 dns.enable=true、enhanced-mode: fake-ip、tun.dns-hijack 含 any:53（块列表写 `- any:53`，流式写 `[any:53]` 亦可）；在 Clash Verge 的订阅扩展覆写/Merge 里补"))

    dns_v6 = section_value(dns_sec, "ipv6")
    top_v6 = top_level_value(lines, "ipv6")
    tun_names = {a.get("name") for a in tun_adapters}
    phys_v6 = []
    for a in adapters:
        name, desc = a.get("name") or "", a.get("desc") or ""
        # TUN 自身、未启用网卡、伪接口与其他 VPN 的 IPv6 不计入物理网卡
        if (not a.get("up") or name in tun_names or PSEUDO_ADAPTER_RE.search(name)
                or PSEUDO_ADAPTER_RE.search(desc) or OTHER_VPN_RE.search(name) or OTHER_VPN_RE.search(desc)):
            continue
        phys_v6.extend(a.get("ipv6", []))
    if not adapters_ok:
        checks.append(Check("WARN", "IPv6 关闭/无全局 IPv6",
                            f"网卡 IPv6 采集失败（命令不可用或超时）；配置项 顶层 ipv6={top_v6}，dns.ipv6={dns_v6}",
                            "修复系统命令后重跑；或手动确认已在 Clash 与网卡属性中关闭 IPv6"))
    elif dns_v6 == "false" and top_v6 == "false" and not phys_v6:
        checks.append(Check("PASS", "IPv6 关闭/无全局 IPv6", "dns.ipv6=false，顶层 ipv6=false，物理网卡无全局 IPv6 地址"))
    else:
        checks.append(Check("WARN", "IPv6 关闭/无全局 IPv6",
                            f"顶层 ipv6={top_v6}，dns.ipv6={dns_v6}，物理网卡全局 IPv6 数={len(phys_v6)}",
                            "Clash Verge 设置里关闭 IPv6（含 DNS IPv6）；Windows 网卡属性取消勾选 Internet 协议版本 6 (TCP/IPv6)；避免 IPv6 绕过 TUN 泄漏真实位置"))
    return checks


# 机房/云厂商/托管商关键字（按 ASN 组织名推测 hosting，仅当 ip-api 主源不可达时兜底）
HOSTING_KEYWORDS = (
    "amazon", "aws", "google cloud", "google llc", "microsoft", "azure", "digitalocean", "vultr",
    "hetzner", "ovh", "linode", "akamai", "oracle", "alibaba", "aliyun", "tencent", "cloudflare",
    "hivelocity", "choopa", "m247", "quadranet", "colocrossing", "zenlayer", "datacamp", "leaseweb",
    "scaleway", "contabo", "bandwagonhost", "hosting", "datacenter", "data center", "colocation",
    "cloud", "vps", "dedicated server", "server", "idc", "cdn",
)
# 住宅宽带/运营商关键字
RESIDENTIAL_KEYWORDS = (
    "comcast", "xfinity", "verizon", "at&t", "spectrum", "charter", "cox ", "t-mobile", "centurylink",
    "frontier", "windstream", "broadband", "telecom", "communications", "cable", "fiber", "dsl",
    "wireless", "mobile", "cellular", "internet service",
)


def classify_hosting(text):
    """按 ASN/组织名关键字推测是否机房 IP：True=机房，False=住宅/宽带，None=无法判断"""
    t = (text or "").lower()
    if not t:
        return None
    if any(k in t for k in HOSTING_KEYWORDS):
        return True
    if any(k in t for k in RESIDENTIAL_KEYWORDS):
        return False
    return None


def build_geo_checks(geo, sys_tz, is_windows, is_linux=False):
    if not geo:
        return [Check("FAIL", "出口 IP 查询", "ip-api.com / ipwho.is / ipinfo.io 均查询失败",
                      "确认 TUN 已全局接管：浏览器访问 http://ip-api.com 应显示美国 IP")]
    checks = [Check("INFO", "出口 IP 信息",
                    f'{geo.get("query")} | {geo.get("country")} {geo.get("regionName")} {geo.get("city")} | '
                    f'{geo.get("isp")} | {geo.get("asn")} | 时区 {geo.get("timezone")} | 来源 {geo.get("source")}')]
    if geo.get("countryCode") == "US":
        checks.append(Check("PASS", "出口 IP 国家", f'美国（{geo.get("regionName")}, {geo.get("city")}）'))
    else:
        checks.append(Check("FAIL", "出口 IP 国家", f'{geo.get("country")}（{geo.get("countryCode")}），不是美国',
                            "Clash Verge → 代理/节点 → 手动固定一个美国节点（不要香港、不要自动选择/负载均衡），固定后不要频繁切换"))

    src = geo.get("source") or "未知来源"
    if src != "ip-api.com":
        unknown_msg = f"主源 ip-api.com 不可达，已降级到 {src}（该源不返回该字段），请到 ping0.cc / scamalytics.com 人工复核"
    else:
        unknown_msg = f"查询源 {src} 未返回该字段，请到 ping0.cc / scamalytics.com 人工查看"

    proxy = geo.get("proxy")
    if proxy is True:
        checks.append(Check("WARN", "IP 标记 proxy", "该 IP 被标记为代理", "换一个更干净的美国节点（优先住宅/独享静态 IP）"))
    elif proxy is False:
        checks.append(Check("PASS", "IP 标记 proxy", "未被标记为 proxy"))
    else:
        checks.append(Check("INFO", "IP 标记 proxy", unknown_msg))

    hosting = geo.get("hosting")
    guess = bool(geo.get("hosting_guess"))
    guess_note = "（推测：按 ASN/组织名关键字，主源 ip-api.com 不可达）" if guess else ""
    if hosting is True:
        checks.append(Check("WARN", "IP 类型（机房/住宅）", "hosting=true：数据中心/机房 IP（非住宅）" + guess_note,
                            "机房 IP 不一定封号，但更易被限流/降智/风控。长期用建议换美国住宅 IP 或干净独享静态 IP，并固定不变"))
    elif hosting is False:
        checks.append(Check("PASS", "IP 类型（机房/住宅）", "hosting=false（非机房段）" + guess_note))
    else:
        checks.append(Check("INFO", "IP 类型（机房/住宅）", unknown_msg))

    tz = geo.get("timezone")
    if not tz:
        checks.append(Check("INFO", "系统时区与节点一致", "查询源未返回节点时区，未做校验",
                            "手动核对系统时区与节点所在城市一致"))
    else:
        if not sys_tz:
            checks.append(Check("INFO", "系统时区与节点一致", f"无法获取系统时区（命令失败），节点时区 {tz}",
                                f"手动核对系统时区与节点一致（{TZ_HINT.get(tz, tz)}）"))
        elif is_windows:
            expect = WINDOWS_TZ.get(tz)
            if expect is None:
                checks.append(Check("INFO", "系统时区与节点一致",
                                    f"节点时区 {tz}，系统时区 {sys_tz}（未收录映射，请人工核对）",
                                    "系统时区应与节点所在城市一致"))
            elif sys_tz == expect:
                checks.append(Check("PASS", "系统时区与节点一致", f"{sys_tz}（{tz}）"))
            else:
                checks.append(Check("WARN", "系统时区与节点一致", f"系统时区 {sys_tz}，节点时区 {tz}",
                                    f"设置 → 时间和语言 → 日期和时间 → 时区改为「{TZ_HINT.get(tz, expect)}」"))
        else:
            if sys_tz == tz:
                checks.append(Check("PASS", "系统时区与节点一致", tz))
            else:
                if is_linux:
                    hint = f"执行 timedatectl set-timezone {tz}"
                else:
                    hint = f"系统设置 → 通用 → 日期与时间 → 时区改为 {tz}"
                checks.append(Check("WARN", "系统时区与节点一致", f"系统时区 {sys_tz}，节点时区 {tz}", hint))
    return checks


def build_dns_checks(resolved_ip, tun_dns):
    if not resolved_ip:
        return [Check("FAIL", "DNS 泄漏（fake-ip 生效）", "无法解析 chatgpt.com",
                      "检查 TUN 与 Clash DNS；确认没有把网卡 DNS 手动改回国内 DNS")]
    tun_dns_show = ",".join(tun_dns) if tun_dns else "未识别"
    if FAKE_IP_RE.match(resolved_ip):
        return [Check("PASS", "DNS 泄漏（fake-ip 生效）", f"chatgpt.com → {resolved_ip}（fake-ip），TUN 网卡 DNS={tun_dns_show}")]
    return [Check("WARN", "DNS 泄漏（fake-ip 生效）", f"chatgpt.com 解析为真实 IP {resolved_ip}",
                  "DNS 可能没走 Clash：确认 TUN 的 dns-hijack any:53 与 fake-ip，且网卡 DNS 指向 TUN 网卡；开 TUN+严格路由后系统 DNS 才稳定走 Clash")]


def build_clock_check(delta):
    if delta is None:
        return [Check("INFO", "系统时钟", "无法获取网络时间", "保持「自动设置时间」开启即可")]
    if abs(delta) <= 60:
        return [Check("PASS", "系统时钟", f"与网络时间相差 {abs(delta):.1f} 秒")]
    return [Check("WARN", "系统时钟", f"与网络时间相差 {abs(delta):.0f} 秒",
                  "设置 → 时间和语言 → 日期和时间 → 立即同步；时区改对后重新同步")]


def build_chrome_checks(data_exists, app_locale, profiles, webrtc_policy=None):
    if not data_exists:
        return [Check("WARN", "Chrome 用户数据", "未找到 Chrome 数据目录", "确认 Chrome 已安装并至少启动过一次")]
    if not profiles:
        return [Check("WARN", "Chrome 配置文件", "Chrome 数据目录存在，但未读取到任何配置文件（Default / Profile *）的 Preferences",
                      "启动一次 Chrome 确认配置文件可读后重跑；若 Preferences 损坏请新建 Chrome 配置文件")]
    checks = []
    en_profiles, lang_list, doh_secure, wr_ok = [], [], [], []
    for name in sorted(profiles):
        prefs = profiles[name] if isinstance(profiles[name], dict) else {}
        intl = prefs.get("intl")
        intl = intl if isinstance(intl, dict) else {}
        lang = intl.get("accept_languages") or intl.get("selected_languages") or "默认"
        lang_list.append(f"{name}={lang}")
        if str(lang).lower().startswith("en-us"):
            en_profiles.append(name)
        doh = prefs.get("dns_over_https")
        if isinstance(doh, dict) and doh.get("mode") == "secure":
            doh_secure.append(name)
        webrtc = prefs.get("webrtc")
        if isinstance(webrtc, dict) and webrtc.get("ip_handling_policy") == "disable_non_proxied_udp":
            wr_ok.append(name)
    if en_profiles:
        checks.append(Check("PASS", "Chrome 语言（英文优先）",
                            "英文优先的配置文件：" + ", ".join(en_profiles) + "；全部配置：" + "; ".join(lang_list)))
    else:
        checks.append(Check("WARN", "Chrome 语言（英文优先）", f"app_locale={app_locale}；" + "; ".join(lang_list),
                            "Chrome → 设置 → 语言 → 添加 English (United States) 并移到最上面，重启 Chrome；建议建一个专用配置文件只登 ChatGPT/Apple"))

    if doh_secure:
        checks.append(Check("WARN", "Chrome 安全 DNS（DoH）", "开启 secure 模式的配置文件：" + ", ".join(doh_secure),
                            "Chrome → 设置 → 隐私和安全 → 安全 → 关闭「使用安全 DNS」，避免绕过 Clash DNS"))
    else:
        checks.append(Check("PASS", "Chrome 安全 DNS（DoH）", "所有配置文件均未强制 DoH，走系统/TUN DNS"))

    policy_ok = [src for src, val in (webrtc_policy or {}).items()
                 if str(val).strip().lower() == "disable_non_proxied_udp"]
    if wr_ok or policy_ok:
        parts = []
        if wr_ok:
            parts.append("已设 disable_non_proxied_udp：" + ", ".join(wr_ok))
        if policy_ok:
            parts.append("策略生效：" + ", ".join(policy_ok) + " WebRtcIPHandling=disable_non_proxied_udp")
        checks.append(Check("PASS", "Chrome WebRTC 策略", "；".join(parts)))
    else:
        checks.append(Check("WARN", "Chrome WebRTC 策略", "配置文件未设 WebRTC 策略，且未检测到 WebRtcIPHandling 策略",
                            "新版 Chrome 已移除「更多内容设置 → WebRTC」入口：管理员 PowerShell 执行 "
                            "New-ItemProperty -Path 'HKLM:\\SOFTWARE\\Policies\\Google\\Chrome' -Name WebRtcIPHandling "
                            "-Value disable_non_proxied_udp -PropertyType String -Force；然后 chrome://policy 重新加载策略并重启 Chrome，"
                            "再到 browserleaks.com/webrtc 确认只显示节点 IP"))
    return checks


def build_app_checks(packages, running, is_linux):
    if is_linux:
        return [Check("INFO", "ChatGPT 桌面应用", "Linux 无官方 ChatGPT 桌面端，跳过该检查", "Linux 上直接使用网页版 chatgpt.com")]
    run_txt = f"ChatGPT 进程数={running}" if running is not None else "ChatGPT 进程数=未知（进程枚举失败）"
    if packages:
        detail = "; ".join(f"{n} {v}".strip() for n, v in packages) + "；" + run_txt
        return [Check("PASS", "ChatGPT 桌面应用", detail)]
    if running is None:
        return [Check("WARN", "ChatGPT 桌面应用", "未检测到应用包，且进程枚举失败，无法确认是否安装",
                      "确认 tasklist / ps 命令可用后重跑，或手动确认已安装 ChatGPT 桌面应用")]
    if running > 0:
        return [Check("PASS", "ChatGPT 桌面应用", f"检测到 ChatGPT 进程（{running} 个），未匹配到应用包名")]
    return [Check("FAIL", "ChatGPT 桌面应用", "未检测到 ChatGPT 桌面应用",
                  "从 chatgpt.com/download 或 Microsoft Store（发布者 OpenAI）安装")]


def build_auth_check(exists, mtime, text):
    if not exists:
        return [Check("FAIL", "Codex 认证（.codex/auth.json）", "未找到 ~/.codex/auth.json",
                      "打开 ChatGPT 桌面应用并用你的 ChatGPT 账号登录；若弹出手机号验证，必须用 OpenAI 支持地区的真实手机号完成（+86/港澳号、VoIP、Google Voice、接码平台都不行）。登录成功后再跑本脚本确认；若应用内显示已登录但始终无此文件，以应用内状态为准")]
    when = mtime.strftime("%Y-%m-%d %H:%M") if isinstance(mtime, datetime) else "未知时间"
    if text is None:
        return [Check("WARN", "Codex 认证（.codex/auth.json）", f"已找到（修改时间 {when}），但读取失败（文件被占用或权限不足）",
                      "关闭占用 auth.json 的进程后重跑；仍失败请检查文件权限或重新登录桌面端")]
    shape, refresh, ok = "未知结构", "", True
    try:
        data = json.loads(text or "")
        if isinstance(data, dict):
            if data.get("tokens"):
                shape = "OAuth tokens（含刷新令牌）"
            elif data.get("OPENAI_API_KEY"):
                shape = "OPENAI_API_KEY"
            else:
                ok = False  # 合法 JSON 但没有认证字段，不能当作已认证
            if data.get("last_refresh"):
                refresh = "；last_refresh=" + str(data.get("last_refresh"))
        else:
            ok = False
    except (ValueError, TypeError):
        shape, ok = "JSON 解析失败", False
    if not ok:
        return [Check("WARN", "Codex 认证（.codex/auth.json）", f"已找到（修改时间 {when}），但结构：{shape}",
                      "文件可能损坏或未完成登录：彻底退出桌面端后重新登录生成 auth.json，再重跑本脚本")]
    return [Check("PASS", "Codex 认证（.codex/auth.json）", f"已找到，修改时间 {when}，结构：{shape}{refresh}")]


def build_optional_proxy_check(has_env_proxy, ws_off):
    return [Check("INFO", "桌面端代理兜底配置（可选）",
                  f"~/.codex/.env 含代理={has_env_proxy}；config.toml 设 supports_websockets=false={ws_off}",
                  "仅当桌面端出现 Reconnecting 1/5 / 等待网络 时才需要：在 ~/.codex/.env 写 HTTP_PROXY/HTTPS_PROXY/ALL_PROXY=http://127.0.0.1:<mixed-port>（端口以 Clash Verge 设置里的混合端口为准，默认 7897），或在 config.toml 设 supports_websockets = false，然后彻底退出托盘重启")]


def build_warmup_check(sources, signup_date, today):
    checks = []
    start, note = None, ""
    signup_date = (signup_date or "").strip()
    if signup_date:
        try:
            start = datetime.strptime(signup_date, "%Y-%m-%d").date()
            note = "来自参数 --signup-date"
        except ValueError:
            checks.append(Check("WARN", "注册日期参数", f"--signup-date '{signup_date}' 无法解析",
                                "改用 yyyy-MM-dd 格式，例如 --signup-date 2026-12-10"))
    if start is None and sources:
        first = min(sources, key=lambda s: s[1])
        t = first[1]
        start = t.date() if isinstance(t, datetime) else t
        note = "自动推测自 " + first[0]
    if start is None:
        checks.append(Check("INFO", "养号时长", "本机没有可推测的痕迹，且未传 --signup-date",
                            "用注册当天日期重跑：--signup-date yyyy-MM-dd（例如 --signup-date 2026-12-10）"))
        return checks
    days = (today - start).days
    if days < 0:
        checks.append(Check("WARN", "养号时长", f"起始日 {start:%Y-%m-%d} 晚于今天 {today:%Y-%m-%d}（{note}）",
                            "检查 --signup-date 是否填错，或系统日期是否正确"))
    elif days < 7:
        checks.append(Check("WARN", "养号时长", f"已过 {days} 天（起始日 {start:%Y-%m-%d}，{note}）",
                            f"还差 {7 - days} 天满 7 天：先每天正常对话几次，满 7–14 天再订阅；期间别换节点、别上脚本"))
    elif days < 14:
        checks.append(Check("PASS", "养号时长", f"已过 {days} 天（起始日 {start:%Y-%m-%d}，{note}）；已满 7 天下限，养到 14 天更稳"))
    else:
        checks.append(Check("PASS", "养号时长", f"已过 {days} 天（起始日 {start:%Y-%m-%d}，{note}）；已过 14 天建议期"))
    return checks


def _clean_text(s):
    """过滤 C0/C1 控制字符（含 ESC），防止远程响应/参数回显注入终端"""
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "", str(s))


def format_check(chk, use_color=False):
    tag = STATUS_LABEL.get(chk.status, chk.status)
    line = f"[{tag}] {_clean_text(chk.name)}"
    if chk.detail:
        line += " — " + _clean_text(chk.detail)
    lines = [line]
    if chk.fix:
        prefix = "        · " if chk.status == "INFO" else "        → 操作："
        lines.append(prefix + _clean_text(chk.fix))
    if use_color and chk.status in STATUS_COLOR:
        lines[0] = STATUS_COLOR[chk.status] + lines[0] + RESET
        if len(lines) > 1:
            lines[1] = ("\033[90m" if chk.status == "INFO" else "\033[33m") + lines[1] + RESET
    return lines


def summarize(checks):
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for c in checks:
        if c.status in counts:
            counts[c.status] += 1
    return counts


# ======================= 系统信息采集（只读） =======================

def _preferred_output_encoding():
    """Windows 子进程输出固定按 OEM 码页解码（不受 PYTHONUTF8 影响）；其他平台用 locale"""
    if os.name == "nt":
        try:
            import ctypes
            return "cp%d" % ctypes.windll.kernel32.GetOEMCP()
        except Exception:
            return "mbcs"
    return locale.getpreferredencoding(False) or "utf-8"


def run_cmd(args, timeout=10):
    """执行只读系统命令，返回 (ok, 文本)；命令不存在/超时/非零退出返回 (False, "")"""
    try:
        p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout)
    except Exception:
        return False, ""
    enc = _preferred_output_encoding()
    try:
        text = p.stdout.decode(enc)
    except Exception:
        text = p.stdout.decode("utf-8", "replace")
    return (p.returncode == 0), text


def parse_tasklist_names(text):
    names = []
    for row in csv.reader(text.splitlines()):
        if row and row[0].strip():
            names.append(row[0].strip())
    return names


def parse_ps_processes(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


def collect_processes():
    """返回 (ok, 进程名列表)；ok=False 表示命令不可用/超时"""
    if platform.system() == "Windows":
        ok, out = run_cmd(["tasklist", "/FO", "CSV", "/NH"])
        return ok, parse_tasklist_names(out) if ok else []
    ok, out = run_cmd(["ps", "-axo", "comm="])
    return ok, parse_ps_processes(out) if ok else []


def _add_ipv4(cur, val):
    m = re.search(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", val)
    if m and m.group(1) not in cur["ipv4"]:
        cur["ipv4"].append(m.group(1))


def _add_ipv6(cur, val):
    v = val.split("%")[0].split("(")[0].strip()
    if (":" in v and re.match(r"^[0-9a-fA-F:]+$", v)
            and not v.lower().startswith("fe80") and v != "::1" and v not in cur["ipv6"]):
        cur["ipv6"].append(v)


def _add_dns(cur, val):
    for ip in re.findall(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", val):
        if ip not in cur["dns"]:
            cur["dns"].append(ip)
    v = val.split("%")[0].split("(")[0].strip()
    if ":" in v and re.match(r"^[0-9a-fA-F:]+$", v) and v not in cur["dns"]:
        cur["dns"].append(v)


def parse_adapters_win(text):
    adapters, cur, last_label = [], None, None
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        # 适配器标题行：顶格且以 ":" 结尾（如 "以太网适配器 WLAN:" / "Unknown adapter Meta:"）
        if not line[0].isspace() and line.endswith(":"):
            title = line[:-1].strip()
            name = re.split(r"(?:适配器|adapter)", title, flags=re.I)[-1].strip() or title
            cur = {"name": name, "desc": title, "up": True, "ipv4": [], "ipv6": [], "dns": []}
            last_label = None
            adapters.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^(.*?)\s+:\s*(.*)$", line.strip())
        if not m:
            # 续行（多条 DNS / IPv6 地址）沿用上一标签
            if last_label:
                val = line.strip()
                if re.search(r"DNS", last_label, re.I):
                    _add_dns(cur, val)
                elif re.search(r"IPv4", last_label, re.I):
                    _add_ipv4(cur, val)
                elif re.search(r"IPv6", last_label, re.I):
                    _add_ipv6(cur, val)
            continue
        label, val = m.group(1), m.group(2).strip()
        last_label = label
        if re.search(r"媒体状态|Media State", label, re.I):
            if "断开" in val or "disconnected" in val.lower():
                cur["up"] = False
        elif re.search(r"描述|Description", label, re.I):
            if val:
                cur["desc"] = val
        elif re.search(r"IPv4", label, re.I):
            _add_ipv4(cur, val)
        elif re.search(r"IPv6", label, re.I):
            _add_ipv6(cur, val)
        elif re.search(r"DNS", label, re.I):
            _add_dns(cur, val)
    return adapters


def parse_adapters_macos(ifconfig_text, dns_text):
    adapters, cur = [], None
    for raw in (ifconfig_text or "").splitlines():
        if raw and not raw[0].isspace() and ":" in raw:
            name = raw.split(":", 1)[0].strip()
            # macOS 的 utun 接口没有 status: 行，只能靠 flags 中的 UP 判断是否启用
            fm = re.search(r"<([^>]*)>", raw)
            up = bool(fm and "UP" in fm.group(1).split(","))
            cur = {"name": name, "desc": name, "up": up, "ipv4": [], "ipv6": [], "dns": []}
            adapters.append(cur)
            continue
        if cur is None:
            continue
        s = raw.strip()
        if s.startswith("inet "):
            m = re.search(r"inet (\d+\.\d+\.\d+\.\d+)", s)
            if m:
                cur["ipv4"].append(m.group(1))
        elif s.startswith("inet6 "):
            m = re.search(r"inet6 ([0-9a-fA-F:]+)", s)
            if m and not m.group(1).lower().startswith("fe80") and m.group(1) != "::1":
                cur["ipv6"].append(m.group(1))
        elif s.startswith("status:"):
            cur["up"] = "active" in s
    dns_all = re.findall(r"nameserver\[\d+\]\s*:\s*(\S+)", dns_text or "")
    for a in adapters:
        if a["name"].startswith("utun"):
            a["dns"] = list(dns_all)
    return adapters


def parse_adapters_linux(addr_text, link_text, resolv_text):
    by_name, order = {}, []

    def ensure(name):
        if name not in by_name:
            by_name[name] = {"name": name, "desc": name, "up": False, "ipv4": [], "ipv6": [], "dns": []}
            order.append(name)
        return by_name[name]

    for line in (link_text or "").splitlines():
        m = re.match(r"^\d+:\s+([^:@\s]+)(?:@\S+)?:\s+<([^>]*)>", line)
        if m:
            ensure(m.group(1))["up"] = "UP" in m.group(2).split(",")
    for line in (addr_text or "").splitlines():
        m = re.match(r"^\d+:\s+([^:@\s]+)(?:@\S+)?\s+(.*)$", line)
        if not m:
            continue
        a, rest = ensure(m.group(1)), m.group(2)
        for ip in re.findall(r"inet (\d+\.\d+\.\d+\.\d+)/\d+", rest):
            if ip not in a["ipv4"]:
                a["ipv4"].append(ip)
        for ip in re.findall(r"inet6 ([0-9a-fA-F:]+)/\d+", rest):
            if not ip.lower().startswith("fe80") and ip != "::1" and ip not in a["ipv6"]:
                a["ipv6"].append(ip)
    dns = re.findall(r"(?m)^nameserver\s+(\S+)", resolv_text or "")
    for n in order:
        if by_name[n]["name"].lower().startswith(("meta", "tun", "utun", "mihomo")):
            by_name[n]["dns"] = list(dns)
    return [by_name[n] for n in order]


def collect_adapters():
    """返回 (ok, 网卡列表)；ok=False 表示采集命令失败，调用方不得据此下结论"""
    system = platform.system()
    if system == "Windows":
        ok, out = run_cmd(["ipconfig", "/all"])
        return (ok, parse_adapters_win(out) if ok else [])
    if system == "Darwin":
        ok1, ifc = run_cmd(["ifconfig"])
        ok2, dns = run_cmd(["scutil", "--dns"])
        if not ok1:
            return False, []
        return True, parse_adapters_macos(ifc, dns if ok2 else "")
    ok_a, addr = run_cmd(["ip", "-o", "addr", "show"])
    ok_l, link = run_cmd(["ip", "-o", "link", "show"])
    resolv_text = ""
    try:
        rp = Path("/etc/resolv.conf")
        if rp.is_file():
            resolv_text = rp.read_text(errors="ignore")
    except OSError:
        pass
    if not ok_a or not ok_l:
        return False, []
    return True, parse_adapters_linux(addr, link, resolv_text)


def read_clash_files():
    """读取 verge.yaml 与应用运行配置（Windows/macOS 同一目录，Linux 拆在 config/data 两处）"""
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("APPDATA")
        dirs = [Path(base) / CLASH_DIR_NAME] if base else []
    elif system == "Darwin":
        dirs = [Path.home() / "Library" / "Application Support" / CLASH_DIR_NAME]
    else:
        cfg = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
        data = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
        dirs = [cfg / CLASH_DIR_NAME, data / CLASH_DIR_NAME]
    verge_text = rt_text = None
    for d in dirs:
        try:
            v = d / "verge.yaml"
            if verge_text is None and v.is_file():
                verge_text = v.read_text(encoding="utf-8", errors="replace")
            for fn in ("clash-verge.yaml", "config.yaml"):
                f = d / fn
                if rt_text is None and f.is_file():
                    rt_text = f.read_text(encoding="utf-8", errors="replace")
                    break
        except Exception:
            continue
    return verge_text, rt_text


def http_get_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "codex-doctor/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def get_exit_geo():
    """出口 IP 查询：ip-api 主接口（带 hosting/proxy/timezone），失败依次降级"""
    try:
        r = http_get_json("http://ip-api.com/json/?fields=status,country,countryCode,regionName,city,isp,org,as,mobile,proxy,hosting,timezone,query")
        if r.get("status") == "success":
            return {"query": r.get("query"), "country": r.get("country"), "countryCode": r.get("countryCode"),
                    "regionName": r.get("regionName"), "city": r.get("city"), "isp": r.get("isp"), "asn": r.get("as"),
                    "proxy": r.get("proxy"), "hosting": r.get("hosting"), "hosting_guess": False,
                    "timezone": r.get("timezone"), "source": "ip-api.com"}
    except Exception:
        pass
    try:
        w = http_get_json("https://ipwho.is/")
        if w.get("success"):
            conn, sec, tz = w.get("connection") or {}, w.get("security") or {}, w.get("timezone") or {}
            hg = classify_hosting(f'{conn.get("isp", "")} {conn.get("org", "")} {conn.get("domain", "")}')
            hosting, guess = sec.get("hosting"), False
            if hosting is None and hg is not None:
                hosting, guess = hg, True  # 降级源没有 hosting 字段时按 ASN 组织名推测
            return {"query": w.get("ip"), "country": w.get("country"), "countryCode": w.get("country_code"),
                    "regionName": w.get("region"), "city": w.get("city"), "isp": conn.get("isp"),
                    "asn": f'AS{conn.get("asn")} {conn.get("org")}', "proxy": sec.get("proxy"),
                    "hosting": hosting, "hosting_guess": guess, "timezone": tz.get("id"), "source": "ipwho.is"}
    except Exception:
        pass
    try:
        i = http_get_json("https://ipinfo.io/json")
        if i.get("ip"):
            hg = classify_hosting(i.get("org"))
            return {"query": i.get("ip"), "country": i.get("country"), "countryCode": i.get("country"),
                    "regionName": i.get("region"), "city": i.get("city"), "isp": i.get("org"), "asn": i.get("org"),
                    "proxy": None, "hosting": hg, "hosting_guess": hg is not None,
                    "timezone": i.get("timezone"), "source": "ipinfo.io"}
    except Exception:
        pass
    return None


def clock_delta_from_header(date_hdr, now=None):
    if not date_hdr:
        return None
    try:
        remote = email.utils.parsedate_to_datetime(date_hdr)
    except Exception:
        return None
    if remote.tzinfo is None:
        remote = remote.replace(tzinfo=timezone.utc)
    if now is None:
        now = datetime.now(timezone.utc)
    return (now - remote).total_seconds()


def pick_clock_delta(deltas):
    """多源偏差取中位数：缓存响应只把偏差往正方向拉，中位数可过滤单个脏源"""
    if not deltas:
        return None
    return statistics.median(deltas)


def _fetch_deltas(targets):
    deltas = []
    for url, method in targets:
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "codex-doctor/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                d = clock_delta_from_header(resp.headers.get("Date"))
            if d is not None:
                deltas.append(d)
        except Exception:
            continue
    return deltas


def get_clock_delta():
    """优先 3 个动态 API 取中位数（过滤单个缓存脏源），都失败再查静态站"""
    primary = [
        ("http://ip-api.com/json/?fields=status", "GET"),
        ("https://ipinfo.io/json", "GET"),
        ("https://api.github.com/zen", "GET"),
    ]
    fallback = [("https://www.apple.com", "HEAD"), ("https://www.microsoft.com", "HEAD")]
    deltas = _fetch_deltas(primary)
    if len(deltas) < 2:
        deltas += _fetch_deltas(fallback)
    return pick_clock_delta(deltas)


def resolve_ipv4(host, timeout=5):
    """带超时的 DNS 解析（getaddrinfo 原生无超时，放独立线程规避卡死）"""
    result = {}

    def worker():
        try:
            infos = socket.getaddrinfo(host, 443, socket.AF_INET)
            result["ip"] = infos[0][4][0] if infos else None
        except Exception:
            result["ip"] = None

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    t.join(timeout)
    return result.get("ip")


def get_system_timezone():
    """返回系统时区 ID（Windows 为 Windows 时区名，其余为 IANA）；采集失败返回空串"""
    system = platform.system()
    if system == "Windows":
        ok, out = run_cmd(["tzutil", "/g"])
        return out.strip() if ok else ""
    if system == "Darwin":
        try:
            target = os.path.realpath("/etc/localtime")
            if "zoneinfo/" in target:
                return target.split("zoneinfo/", 1)[1]
        except Exception:
            pass
        ok, out = run_cmd(["readlink", "/etc/localtime"])
        return out.split("zoneinfo/")[-1].strip() if ok and "zoneinfo/" in out else ""
    ok, out = run_cmd(["timedatectl", "show", "-p", "Timezone", "--value"])
    if ok and out.strip():
        return out.strip()
    try:
        p = Path("/etc/timezone")
        if p.is_file():
            return p.read_text(errors="ignore").strip()
    except OSError:
        pass
    return ""


def chrome_data_dir():
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA")
        return Path(base) / "Google" / "Chrome" / "User Data" if base else None
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    return Path.home() / ".config" / "google-chrome"


def collect_chrome():
    d = chrome_data_dir()
    if d is None or not d.is_dir():
        return False, None, {}
    app_locale = None
    ls = d / "Local State"
    if ls.is_file():
        try:
            app_locale = (json.loads(ls.read_text(encoding="utf-8", errors="replace")).get("intl") or {}).get("app_locale")
        except Exception:
            pass
    profiles = {}
    try:
        entries = sorted(d.iterdir())
    except Exception:
        entries = []
    for p in entries:
        if p.is_dir() and (p.name == "Default" or p.name.startswith("Profile ")):
            pref = p / "Preferences"
            if pref.is_file():
                try:
                    data = json.loads(pref.read_text(encoding="utf-8", errors="replace"))
                    if isinstance(data, dict):
                        profiles[p.name] = data
                except Exception:
                    continue
    return True, app_locale, profiles


def parse_reg_query_value(text, value_name):
    """从 reg query 输出取指定值（如 '    WebRtcIPHandling    REG_SZ    disable_non_proxied_udp'）"""
    m = re.search(r"(?m)^\s*" + re.escape(value_name) + r"\s+REG_\w+\s+(.*?)\s*$", text or "")
    return m.group(1).strip() if m else None


def collect_chrome_webrtc_policy():
    """读取 Chrome 策略 WebRtcIPHandling（新版 Chrome 已移除设置界面里的 WebRTC 项）；返回 {来源: 值}"""
    out = {}
    system = platform.system()
    if system == "Windows":
        for label, root in (("策略 HKLM", r"HKLM\SOFTWARE\Policies\Google\Chrome"),
                            ("策略 HKCU", r"HKCU\SOFTWARE\Policies\Google\Chrome")):
            ok, text = run_cmd(["reg", "query", root, "/v", "WebRtcIPHandling"])
            val = parse_reg_query_value(text, "WebRtcIPHandling") if ok else None
            if val:
                out[label] = val
    elif system == "Darwin":
        ok, text = run_cmd(["defaults", "read", "com.google.Chrome", "WebRtcIPHandling"])
        val = text.strip().strip('"') if ok else ""
        if val:
            out["策略 com.google.Chrome"] = val
    else:
        for d in ("/etc/opt/chrome/policies/managed", "/etc/opt/chrome/policies/recommended"):
            try:
                for p in sorted(Path(d).glob("*.json")):
                    try:
                        data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                    except ValueError:
                        continue
                    if isinstance(data, dict) and data.get("WebRtcIPHandling"):
                        out["策略 " + str(p)] = str(data.get("WebRtcIPHandling"))
            except OSError:
                continue
    return out


def _split_package_name(folder_name):
    """MSIX 包目录名拆成 (名称, 版本)；目录名可能只有 FamilyName（如 OpenAI.Codex_2p2nqsd0c76g0，无版本）"""
    parts = folder_name.split("_")
    ver = parts[1] if len(parts) > 1 and re.match(r"^\d+(\.\d+)+", parts[1]) else ""
    return parts[0], ver


def collect_apps(proc_result=None):
    """返回 (应用包列表[(名称, 版本)], ChatGPT 进程数或 None)；proc_result 为 collect_processes() 的 (ok, names)"""
    system = platform.system()
    if system == "Linux":
        return [], None
    if proc_result is None:
        proc_result = collect_processes()
    procs_ok, proc_names = proc_result
    running = sum(1 for n in proc_names if "chatgpt" in n.lower()) if procs_ok else None
    packages = []
    if system == "Windows":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) / "Packages" if local else None
        if base is not None and base.is_dir():
            for p in sorted(base.glob("OpenAI*")):
                packages.append(_split_package_name(p.name))
    else:
        for app in (Path("/Applications/ChatGPT.app"), Path.home() / "Applications" / "ChatGPT.app"):
            if app.exists():
                packages.append(("ChatGPT.app", str(app)))
    return packages, running


def collect_auth():
    auth = Path.home() / ".codex" / "auth.json"
    if not auth.is_file():
        return False, None, None
    try:
        mtime = datetime.fromtimestamp(auth.stat().st_mtime)
        text = auth.read_text(encoding="utf-8", errors="replace")
        return True, mtime, text
    except Exception:
        return True, None, None


def _non_comment(text):
    """去掉整行 # 注释，避免把注释掉的配置当成生效"""
    return "\n".join(ln for ln in (text or "").splitlines() if not ln.lstrip().startswith("#"))


def collect_codex_proxy():
    env_file = Path.home() / ".codex" / ".env"
    cfg_file = Path.home() / ".codex" / "config.toml"
    has_env = ws_off = False
    try:
        if env_file.is_file():
            has_env = re.search(r"(?i)(?:http|https|all)_proxy",
                                _non_comment(env_file.read_text(encoding="utf-8", errors="replace"))) is not None
    except Exception:
        pass
    try:
        if cfg_file.is_file():
            ws_off = re.search(r"supports_websockets\s*=\s*false",
                               _non_comment(cfg_file.read_text(encoding="utf-8", errors="replace"))) is not None
    except Exception:
        pass
    return has_env, ws_off


def _created_ts(path):
    """近似"开始使用"时间戳：macOS 用 birthtime，Windows 用 ctime(创建时间)，Linux 无创建时间退回 mtime"""
    st = path.stat()
    birth = getattr(st, "st_birthtime", None)
    if birth:
        return float(birth)
    if os.name == "nt":
        return float(st.st_ctime)
    return float(st.st_mtime)


def collect_warmup_sources():
    """收集本机可推测"开始使用"的痕迹（最早优先）；真实注册日请用 --signup-date"""
    home = Path.home()
    cands = [
        (".codex/auth.json", home / ".codex" / "auth.json"),
        (".codex 目录", home / ".codex"),
        (".codex/sessions", home / ".codex" / "sessions"),
    ]
    system = platform.system()
    if system == "Windows":
        appdata = os.environ.get("APPDATA")
        local = os.environ.get("LOCALAPPDATA")
        if appdata:
            cands.append(("APPDATA\\Codex", Path(appdata) / "Codex"))
            cands.append(("APPDATA\\OpenAI", Path(appdata) / "OpenAI"))
        if local:
            cands.append(("LOCALAPPDATA\\OpenAI", Path(local) / "OpenAI"))
            cands.append(("LOCALAPPDATA\\Codex", Path(local) / "Codex"))
            pk = Path(local) / "Packages"
            if pk.is_dir():
                for p in sorted(pk.glob("OpenAI*")):
                    cands.append(("Store 包 " + p.name, p))
    elif system == "Darwin":
        sup = home / "Library" / "Application Support"
        cands.append(("Application Support/Codex", sup / "Codex"))
        cands.append(("Application Support/OpenAI", sup / "OpenAI"))
    else:
        cfg = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
        data = Path(os.environ.get("XDG_DATA_HOME", str(home / ".local" / "share")))
        cands.append(("~/.config/Codex", cfg / "Codex"))
        cands.append(("~/.config/OpenAI", cfg / "OpenAI"))
        cands.append(("~/.local/share/OpenAI", data / "OpenAI"))
    sources = []
    for label, p in cands:
        try:
            if p.exists():
                sources.append((label, datetime.fromtimestamp(_created_ts(p))))
        except Exception:
            continue
    sources.sort(key=lambda s: s[1])
    return sources


# ======================= 主流程 =======================

def enable_ansi_windows():
    """Windows 控制台临时开启 ANSI 转义（Win32 API，不经过 shell）；返回原 mode 供结束时恢复"""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            if k.SetConsoleMode(h, mode.value | 0x0004):  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
                return mode.value
    except Exception:
        pass
    return None


def restore_console_mode(orig_mode):
    if orig_mode is None:
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetConsoleMode(k.GetStdHandle(-11), orig_mode)
    except Exception:
        pass


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # 重定向到文件/--help 时也输出 UTF-8
    except Exception:
        pass
    parser = argparse.ArgumentParser(
        description="ChatGPT / Codex 环境自检（只读脚本：不写文件、不改配置，仅读取配置并发起只读查询）")
    parser.add_argument("--signup-date", default="", help="ChatGPT 账号注册日期 yyyy-MM-dd；不填则按本机最早痕迹推测")
    parser.add_argument("--no-color", action="store_true", help="关闭彩色输出")
    args = parser.parse_args(argv)

    use_color = (not args.no_color) and sys.stdout.isatty()
    ansi_mode = None
    if use_color and os.name == "nt":
        ansi_mode = enable_ansi_windows()

    system = platform.system()
    is_windows = system == "Windows"
    is_linux = system == "Linux"

    print("ChatGPT / Codex 环境自检（只读脚本：不写文件、不改配置，仅读取配置并发起只读查询）")
    print(f"运行时间：{datetime.now():%Y-%m-%d %H:%M:%S}")

    proc_result = collect_processes()
    procs_ok, procs = proc_result
    procs_arg = procs if procs_ok else None
    verge_text, rt_text = read_clash_files()
    adapters_ok, adapters = collect_adapters()
    adapters_arg = adapters if adapters_ok else None
    sys_tz = get_system_timezone()
    geo = get_exit_geo()
    resolved_ip = resolve_ipv4("chatgpt.com")
    tun_dns = get_tun_dns(adapters) if adapters_ok else []
    clock_delta = get_clock_delta()
    chrome_exists, app_locale, profiles = collect_chrome()
    webrtc_policy = collect_chrome_webrtc_policy()
    packages, running = collect_apps(proc_result)
    auth_exists, auth_mtime, auth_text = collect_auth()
    has_env_proxy, ws_off = collect_codex_proxy()
    sources = collect_warmup_sources()

    exit_ip = geo.get("query") if geo and geo.get("query") else "上面的出口 IP"
    warm_extras = []
    if sources and not args.signup_date.strip():
        src_line = "        · 本机痕迹（最早优先）：" + "；".join(f"{label}={t:%Y-%m-%d}" for label, t in sources)
        if is_linux:
            src_line += "（Linux 无创建时间，按修改时间近似，建议改用 --signup-date）"
        warm_extras.append(src_line)

    sections = [
        ("第 1 步 · 网络出口（Clash Verge / TUN / 出口 IP / DNS / 时区）",
         build_clash_checks(procs_arg, verge_text, rt_text, adapters_arg)
         + build_geo_checks(geo, sys_tz, is_windows, is_linux)
         + build_dns_checks(resolved_ip, tun_dns)
         + [Check("INFO", "DNS / WebRTC 浏览器端复核", "脚本只能做本地近似判断",
                  f"Chrome 打开 https://browserleaks.com/dns 应不出现国内运营商 DNS；打开 https://browserleaks.com/webrtc 公网 IP 应等于 {exit_ip}")]
         + build_clock_check(clock_delta), []),
        ("第 1~3 步 · Chrome 浏览器环境", build_chrome_checks(chrome_exists, app_locale, profiles, webrtc_policy), []),
        ("第 3 步补充 · ChatGPT 桌面应用 / Codex 认证（手机号验证）",
         build_app_checks(packages, running, is_linux) + build_auth_check(auth_exists, auth_mtime, auth_text)
         + build_optional_proxy_check(has_env_proxy, ws_off), []),
        ("养号时长", build_warmup_check(sources, args.signup_date, date.today()), warm_extras),
    ]

    all_checks = []
    for title, checks, extras in sections:
        print("")
        print(f"=== {title} ===")
        for chk in checks:
            for line in format_check(chk, use_color):
                print(line)
            all_checks.append(chk)
        for line in extras:
            print(line)

    print("")
    print("=== 人工确认项（脚本无法自动校验）===")
    for item in MANUAL_ITEMS:
        print("  · " + item)

    counts = summarize(all_checks)
    print("")
    print(f'自检完成：通过 {counts["PASS"]} 项 / 警告 {counts["WARN"]} 项 / 不通过 {counts["FAIL"]} 项')
    if counts["FAIL"] > 0:
        print("存在不通过项：请按上方「→ 操作」处理后重跑本脚本。")
    elif counts["WARN"] > 0:
        print("无硬性不通过项；建议逐条处理警告项。")
    else:
        print("本机可自动校验的项目全部通过。")
    restore_console_mode(ansi_mode)
    return 0


if __name__ == "__main__":
    sys.exit(main())
