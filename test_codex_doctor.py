# -*- coding: utf-8 -*-
"""codex_doctor 单元测试（全部离线：不访问网络、不读写系统配置）"""
import re
import platform
import subprocess
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import codex_doctor as cd

SCRIPT = str(Path(__file__).resolve().parent / "codex_doctor.py")


def status_of(checks, name):
    return check_of(checks, name).status


def check_of(checks, name):
    for c in checks:
        if c.name == name:
            return c
    raise AssertionError("未找到检查项: " + name)


GOOD_VERGE = "enable_tun_mode: true\n"
GOOD_RT = """mixed-port: 7897
ipv6: false
tun:
  mtu: 1500
  enable: true
  stack: mixed
  auto-route: true
  strict-route: true
  dns-hijack:
  - any:53
dns:
  enable: true
  ipv6: false
  enhanced-mode: fake-ip
  fake-ip-range: 198.18.0.1/16
"""
GOOD_ADAPTERS = [
    {"name": "Meta", "desc": "Meta Tunnel", "up": True, "ipv4": ["198.18.0.1"], "ipv6": [], "dns": ["198.18.0.2"]},
    {"name": "WLAN", "desc": "Intel(R) Wi-Fi 6E AX211 160MHz", "up": True,
     "ipv4": ["192.168.1.47"], "ipv6": [], "dns": ["192.168.1.1"]},
]


def make_geo(**kw):
    geo = {
        "query": "23.227.187.85", "country": "United States", "countryCode": "US",
        "regionName": "New York", "city": "New York", "isp": "HIVELOCITY", "asn": "AS29802 HIVELOCITY, Inc.",
        "proxy": False, "hosting": False, "timezone": "America/New_York", "source": "ip-api.com",
    }
    geo.update(kw)
    return geo


class TestYamlHelpers(unittest.TestCase):
    def test_sections_and_values(self):
        lines = GOOD_RT.splitlines()
        tun = cd.parse_yaml_section(lines, "tun")
        dns = cd.parse_yaml_section(lines, "dns")
        self.assertEqual(cd.section_value(tun, "enable"), "true")
        self.assertEqual(cd.section_value(tun, "strict-route"), "true")
        self.assertEqual(cd.section_value(dns, "enhanced-mode"), "fake-ip")
        self.assertEqual(cd.section_value(dns, "fake-ip-range"), "198.18.0.1/16")
        self.assertIn("any:53", "\n".join(tun))
        self.assertEqual(cd.top_level_value(lines, "ipv6"), "false")

    def test_quotes_and_missing(self):
        self.assertEqual(cd.section_value(["  secret: 'abc'"], "secret"), "abc")
        self.assertIsNone(cd.section_value(["  enable: true"], "missing"))
        self.assertIsNone(cd.top_level_value(["tun:"], "ipv6"))

    def test_comments_are_ignored(self):
        rt = """tun:
  enable: true # 开启
  strict-route: true
  dns-hijack:
  # - any:53
  - 127.0.0.1:53
dns:
  enable: true
  enhanced-mode: fake-ip
  ipv6: false # 关闭
ipv6: false # 顶层
"""
        lines = rt.splitlines()
        tun = cd.parse_yaml_section(lines, "tun")
        dns = cd.parse_yaml_section(lines, "dns")
        self.assertEqual(cd.section_value(tun, "enable"), "true")
        self.assertEqual(cd.section_value(dns, "ipv6"), "false")
        self.assertEqual(cd.top_level_value(lines, "ipv6"), "false")
        checks = cd.build_clash_checks(["clash-verge.exe"], "enable_tun_mode: true # c\n", rt, GOOD_ADAPTERS)
        self.assertEqual(status_of(checks, "TUN 开关"), "PASS")
        self.assertEqual(status_of(checks, "Clash DNS（fake-ip + 劫持 53 端口）"), "FAIL")  # 注释里的 any:53 不算


class TestClashChecks(unittest.TestCase):
    def test_good_snapshot_all_pass(self):
        checks = cd.build_clash_checks(["clash-verge.exe", "verge-mihomo.exe"], GOOD_VERGE, GOOD_RT, GOOD_ADAPTERS)
        for name in ("Clash Verge 进程", "TUN 开关", "TUN 虚拟网卡", "严格路由 strict-route",
                     "Clash DNS（fake-ip + 劫持 53 端口）", "IPv6 关闭/无全局 IPv6"):
            self.assertEqual(status_of(checks, name), "PASS", name)
        self.assertEqual(len(checks), 6)

    def test_bad_snapshot_flags(self):
        bad_rt = """ipv6: true
tun:
  enable: true
  strict-route: false
  dns-hijack:
  - any:53
dns:
  enable: true
  ipv6: true
  enhanced-mode: redir-host
"""
        adapters = [{"name": "WLAN", "desc": "Intel(R) Wi-Fi 6E AX211 160MHz", "up": True,
                     "ipv4": ["192.168.1.47"], "ipv6": ["2408:8207::1"], "dns": ["192.168.1.1"]}]
        checks = cd.build_clash_checks([], "enable_tun_mode: false\n", bad_rt, adapters)
        self.assertEqual(status_of(checks, "Clash Verge 进程"), "FAIL")
        self.assertEqual(status_of(checks, "TUN 开关"), "FAIL")
        self.assertEqual(status_of(checks, "TUN 虚拟网卡"), "FAIL")
        self.assertEqual(status_of(checks, "严格路由 strict-route"), "WARN")
        self.assertEqual(status_of(checks, "Clash DNS（fake-ip + 劫持 53 端口）"), "FAIL")
        ipv6 = check_of(checks, "IPv6 关闭/无全局 IPv6")
        self.assertEqual(ipv6.status, "WARN")
        self.assertIn("物理网卡全局 IPv6 数=1", ipv6.detail)
        for c in checks:
            if c.status in ("WARN", "FAIL"):
                self.assertTrue(c.fix, c.name)
        self.assertIn("虚拟网卡模式设置", check_of(checks, "严格路由 strict-route").fix)

    def test_tun_adapter_out_of_fake_ip_range_warns(self):
        adapters = [{"name": "tun0", "desc": "tun0", "up": True, "ipv4": ["10.8.0.1"], "ipv6": [], "dns": []}]
        checks = cd.build_clash_checks(["clash-verge.exe"], GOOD_VERGE, GOOD_RT, adapters)
        self.assertEqual(status_of(checks, "TUN 虚拟网卡"), "WARN")

    def test_missing_config_is_reported(self):
        checks = cd.build_clash_checks(["verge-mihomo"], None, None, [])
        self.assertEqual(status_of(checks, "TUN 开关"), "FAIL")
        self.assertEqual(status_of(checks, "Clash DNS（fake-ip + 劫持 53 端口）"), "FAIL")
        self.assertEqual(status_of(checks, "IPv6 关闭/无全局 IPv6"), "WARN")

    def test_dns_hijack_formats(self):
        def tun_sec(text):
            return cd.parse_yaml_section(text.splitlines(), "tun")
        self.assertTrue(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack:\n  - any:53\n")))
        self.assertTrue(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack:\n  - 'any:53'\n")))
        self.assertTrue(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack:\n  - tcp://any:53\n")))
        self.assertTrue(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack:\n  - udp://any:53\n")))
        self.assertTrue(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack: [any:53]\n")))
        self.assertTrue(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack: [tcp://any:53, udp://any:53]\n")))
        self.assertFalse(cd.has_dns_hijack(tun_sec("tun:\n  # dns-hijack:\n  # - any:53\n")))
        self.assertFalse(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack:\n  - 1.1.1.1:53\n")))
        self.assertFalse(cd.has_dns_hijack(tun_sec("tun:\n  dns-hijack: []\n")))

    def test_collection_failures_do_not_claim_conclusion(self):
        checks = cd.build_clash_checks(None, GOOD_VERGE, GOOD_RT, None)
        self.assertEqual(status_of(checks, "Clash Verge 进程"), "WARN")
        self.assertEqual(status_of(checks, "TUN 虚拟网卡"), "WARN")
        self.assertEqual(status_of(checks, "IPv6 关闭/无全局 IPv6"), "WARN")
        for name in ("Clash Verge 进程", "TUN 虚拟网卡", "IPv6 关闭/无全局 IPv6"):
            self.assertTrue(check_of(checks, name).fix, name)


class TestPlatformParsers(unittest.TestCase):
    CN_IPCONFIG = """Windows IP 配置

   主机名  . . . . . . . . . . . . . : DESKTOP
   主 DNS 后缀 . . . . . . . . . . . :

以太网适配器 以太网:

   媒体状态  . . . . . . . . . . . . : 媒体已断开连接
   描述. . . . . . . . . . . . . . . : Realtek PCIe GbE Family Controller

无线局域网适配器 WLAN:

   描述. . . . . . . . . . . . . . . : Intel(R) Wi-Fi 6E AX211 160MHz
   本地链接 IPv6 地址. . . . . . . . : fe80::69cd:f737:aada:7333%5(首选)
   IPv4 地址 . . . . . . . . . . . . : 192.168.1.47(首选)
   默认网关. . . . . . . . . . . . . : 192.168.1.1
   DNS 服务器  . . . . . . . . . . . : fe80::1%5
                                       192.168.1.1

未知适配器 Meta:

   描述. . . . . . . . . . . . . . . : Meta Tunnel
   IPv4 地址 . . . . . . . . . . . . : 198.18.0.1(首选)
   子网掩码  . . . . . . . . . . . . : 255.255.0.0
   DNS 服务器  . . . . . . . . . . . : 198.18.0.2
"""

    PHANTOM_IPCONFIG = """Windows IP 配置

隧道适配器 Teredo Tunneling Pseudo-Interface:

   描述. . . . . . . . . . . . . . . : Teredo Tunneling Pseudo-Interface
   IPv6 地址 . . . . . . . . . . . . : 2001:0:2851:b9f1:2c9b:3b25:9d7f:4d1a(首选)

隧道适配器 isatap.{ABC}:

   描述. . . . . . . . . . . . . . . : Microsoft ISATAP Adapter
   IPv6 地址 . . . . . . . . . . . . : 2001:db8::1(首选)
"""

    EN_IPCONFIG = """Windows IP Configuration

Unknown adapter Meta:

   Description. . . . . . . . . . . : Meta Tunnel
   IPv4 Address. . . . . . . . . . . : 198.18.0.1(Preferred)
   DNS Servers . . . . . . . . . . . : 198.18.0.2
"""

    def test_tasklist_csv(self):
        text = '"chrome.exe","100","Console","1","10 K"\n"ChatGPT.exe","200","Console","1","20 K"\n'
        self.assertEqual(cd.parse_tasklist_names(text), ["chrome.exe", "ChatGPT.exe"])

    def test_ps_processes(self):
        self.assertEqual(cd.parse_ps_processes(" /usr/bin/clash-verge \n\n/usr/bin/verge-mihomo\n"),
                         ["/usr/bin/clash-verge", "/usr/bin/verge-mihomo"])

    def test_ipconfig_cn(self):
        adapters = cd.parse_adapters_win(self.CN_IPCONFIG)
        names = [a["name"] for a in adapters]
        self.assertEqual(names, ["以太网", "WLAN", "Meta"])
        self.assertFalse(adapters[0]["up"])  # 媒体已断开连接
        wlan = adapters[1]
        self.assertTrue(wlan["up"])
        self.assertEqual(wlan["ipv4"], ["192.168.1.47"])
        self.assertEqual(wlan["ipv6"], [])  # fe80 链接本地地址被过滤
        self.assertEqual(wlan["dns"], ["fe80::1", "192.168.1.1"])  # IPv6 DNS + 续行里的 IPv4 DNS 都保留
        self.assertIn("AX211", wlan["desc"])
        meta = adapters[2]
        self.assertEqual(meta["desc"], "Meta Tunnel")
        self.assertEqual(meta["ipv4"], ["198.18.0.1"])
        self.assertEqual(meta["dns"], ["198.18.0.2"])
        self.assertEqual([a["name"] for a in cd.find_tun_adapters(adapters)], ["Meta"])
        self.assertEqual(cd.get_tun_dns(adapters), ["198.18.0.2"])

    def test_pseudo_tunnel_adapters_ignored(self):
        adapters = cd.parse_adapters_win(self.PHANTOM_IPCONFIG)
        self.assertEqual([a["name"] for a in adapters], ["Teredo Tunneling Pseudo-Interface", "isatap.{ABC}"])
        self.assertEqual(cd.find_tun_adapters(adapters), [])
        checks = cd.build_clash_checks(["clash-verge.exe"], GOOD_VERGE, GOOD_RT, adapters)
        self.assertEqual(status_of(checks, "TUN 虚拟网卡"), "FAIL")
        # 伪接口的 IPv6 不计入物理网卡：配置项都关时不应被伪接口误报
        self.assertEqual(status_of(checks, "IPv6 关闭/无全局 IPv6"), "PASS")

    def test_other_vpn_adapters_ignored(self):
        adapters = [
            {"name": "wg0", "desc": "WireGuard Tunnel", "up": True, "ipv4": ["10.0.0.2"],
             "ipv6": ["2001:db8::9"], "dns": []},
            {"name": "OpenVPN TAP-Windows", "desc": "TAP-Windows Adapter V9", "up": True,
             "ipv4": ["10.8.0.6"], "ipv6": [], "dns": []},
        ]
        self.assertEqual(cd.find_tun_adapters(adapters), [])
        # 其他 VPN 网卡的全局 IPv6 也不计入物理网卡
        checks = cd.build_clash_checks(["clash-verge.exe"], GOOD_VERGE, GOOD_RT, adapters)
        self.assertEqual(status_of(checks, "IPv6 关闭/无全局 IPv6"), "PASS")

    def test_clash_service_process_not_counted(self):
        checks = cd.build_clash_checks(["clash-verge-service.exe", "verge-mihomo.exe"],
                                       GOOD_VERGE, GOOD_RT, GOOD_ADAPTERS)
        c = check_of(checks, "Clash Verge 进程")
        self.assertEqual(c.status, "PASS")
        self.assertIn("verge-mihomo.exe", c.detail)
        self.assertNotIn("clash-verge-service", c.detail)
        checks = cd.build_clash_checks(["clash-verge-service.exe"], GOOD_VERGE, GOOD_RT, GOOD_ADAPTERS)
        self.assertEqual(status_of(checks, "Clash Verge 进程"), "FAIL")

    def test_ipconfig_en(self):
        adapters = cd.parse_adapters_win(self.EN_IPCONFIG)
        self.assertEqual(adapters[0]["name"], "Meta")
        self.assertEqual(adapters[0]["desc"], "Meta Tunnel")
        self.assertEqual(cd.get_tun_dns(adapters), ["198.18.0.2"])

    def test_ipconfig_without_tun(self):
        adapters = cd.parse_adapters_win(self.CN_IPCONFIG.split("未知适配器 Meta:")[0])
        self.assertEqual(cd.find_tun_adapters(adapters), [])
        self.assertEqual(cd.get_tun_dns(adapters), [])

    def test_macos_ifconfig(self):
        # 真实 macOS 的 utun 点对点接口没有 status: 行，只有 flags；UP 只能从 flags 判断；
        # 系统自带 utun0/utun1 是 UP 但没有 IP，不能算 Clash TUN
        ifconfig_text = (
            "lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384\n"
            "\tinet 127.0.0.1 netmask 0xff000000\n"
            "utun0: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1380\n"
            "utun1: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 2000\n"
            "utun4: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1500\n"
            "\tinet 198.18.0.1 --> 198.18.0.1 netmask 0xffff0000\n"
            "\tinet6 fe80::1%utun4 prefixlen 64 scopeid 0x10\n"
            "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
            "\tinet 192.168.1.5 netmask 0xffffff00 broadcast 192.168.1.255\n"
            "\tstatus: active\n"
            "utun9: flags=8050<POINTOPOINT,RUNNING,MULTICAST> mtu 1500\n"
            "\tinet 10.9.0.1 --> 10.9.0.1 netmask 0xffff0000\n"
        )
        dns_text = "resolver #1\n  nameserver[0] : 198.18.0.2\n  nameserver[1] : 8.8.8.8\n"
        adapters = cd.parse_adapters_macos(ifconfig_text, dns_text)
        by = {a["name"]: a for a in adapters}
        utun = by["utun4"]
        self.assertTrue(utun["up"])
        self.assertEqual(utun["ipv4"], ["198.18.0.1"])
        self.assertEqual(utun["ipv6"], [])
        self.assertEqual(utun["dns"], ["198.18.0.2", "8.8.8.8"])
        self.assertFalse(by["utun9"]["up"])  # flags 无 UP
        self.assertEqual(by["en0"]["ipv4"], ["192.168.1.5"])
        self.assertEqual(by["en0"]["dns"], [])
        self.assertEqual([a["name"] for a in cd.find_tun_adapters(adapters)], ["utun4"])
        self.assertEqual(cd.get_tun_dns(adapters), ["198.18.0.2", "8.8.8.8"])

    def test_macos_system_utun_without_ip_is_not_clash_tun(self):
        ifconfig_text = (
            "utun0: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1380\n"
            "utun1: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 2000\n"
            "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
            "\tinet 192.168.1.5 netmask 0xffffff00 broadcast 192.168.1.255\n"
        )
        adapters = cd.parse_adapters_macos(ifconfig_text, "")
        self.assertEqual(cd.find_tun_adapters(adapters), [])
        checks = cd.build_clash_checks(["clash-verge.exe"], GOOD_VERGE, GOOD_RT, adapters)
        self.assertEqual(status_of(checks, "TUN 虚拟网卡"), "FAIL")
        self.assertEqual(status_of(checks, "IPv6 关闭/无全局 IPv6"), "PASS")

    def test_linux_ip(self):
        link_text = (
            "1: lo: <LOOPBACK,UP,LOWER_UP> mtu 65536 qdisc noqueue state UNKNOWN mode DEFAULT group default qlen 1000\n"
            "2: Meta: <POINTOPOINT,MULTICAST,NOARP,UP,LOWER_UP> mtu 1500 qdisc fq_codel state UNKNOWN mode DEFAULT qlen 500\n"
            "5: wlan0: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc noqueue state UP mode DORMANT qlen 1000\n"
            "6: down0: <BROADCAST,MULTICAST> mtu 1500 qdisc noop state DOWN mode DEFAULT qlen 1000\n"
        )
        addr_text = (
            "1: lo    inet 127.0.0.1/8 scope host lo\n"
            "2: Meta    inet 198.18.0.1/30 scope global Meta\n"
            "5: wlan0    inet 192.168.1.9/24 scope global wlan0\n"
            "5: wlan0    inet6 2408:8207::1/64 scope global\n"
            "5: wlan0    inet6 fe80::1/64 scope link\n"
        )
        resolv_text = "nameserver 198.18.0.2\nnameserver 8.8.8.8\n"
        adapters = cd.parse_adapters_linux(addr_text, link_text, resolv_text)
        by = {a["name"]: a for a in adapters}
        self.assertTrue(by["Meta"]["up"])
        self.assertEqual(by["Meta"]["ipv4"], ["198.18.0.1"])
        self.assertEqual(by["Meta"]["dns"], ["198.18.0.2", "8.8.8.8"])
        self.assertTrue(by["wlan0"]["up"])
        self.assertEqual(by["wlan0"]["ipv6"], ["2408:8207::1"])
        self.assertFalse(by["down0"]["up"])
        self.assertEqual(cd.get_tun_dns(adapters), ["198.18.0.2", "8.8.8.8"])


class TestGeoChecks(unittest.TestCase):
    def test_us_clean_windows_tz_match(self):
        checks = cd.build_geo_checks(make_geo(), "Eastern Standard Time", True)
        self.assertEqual(status_of(checks, "出口 IP 国家"), "PASS")
        self.assertEqual(status_of(checks, "IP 标记 proxy"), "PASS")
        self.assertEqual(status_of(checks, "IP 类型（机房/住宅）"), "PASS")
        self.assertEqual(status_of(checks, "系统时区与节点一致"), "PASS")
        self.assertEqual(status_of(checks, "出口 IP 信息"), "INFO")

    def test_hosting_and_proxy_warn(self):
        checks = cd.build_geo_checks(make_geo(hosting=True, proxy=True), "Eastern Standard Time", True)
        self.assertEqual(status_of(checks, "IP 类型（机房/住宅）"), "WARN")
        self.assertEqual(status_of(checks, "IP 标记 proxy"), "WARN")
        self.assertTrue(check_of(checks, "IP 类型（机房/住宅）").fix)

    def test_unknown_fields_are_info(self):
        checks = cd.build_geo_checks(make_geo(hosting=None, proxy=None), "Eastern Standard Time", True)
        self.assertEqual(status_of(checks, "IP 标记 proxy"), "INFO")
        self.assertEqual(status_of(checks, "IP 类型（机房/住宅）"), "INFO")

    def test_degraded_source_notes_fallback(self):
        checks = cd.build_geo_checks(make_geo(source="ipwho.is", hosting=None, proxy=None),
                                     "Eastern Standard Time", True)
        c = check_of(checks, "IP 类型（机房/住宅）")
        self.assertEqual(c.status, "INFO")
        self.assertIn("主源 ip-api.com 不可达", c.detail)
        self.assertIn("ipwho.is", c.detail)

    def test_non_windows_tz_hint_linux(self):
        checks = cd.build_geo_checks(make_geo(), "Asia/Shanghai", False, True)
        c = check_of(checks, "系统时区与节点一致")
        self.assertEqual(c.status, "WARN")
        self.assertIn("timedatectl", c.fix)
        checks = cd.build_geo_checks(make_geo(), "Asia/Shanghai", False)
        self.assertIn("系统设置", check_of(checks, "系统时区与节点一致").fix)

    def test_non_us_fails(self):
        checks = cd.build_geo_checks(make_geo(country="Japan", countryCode="JP", regionName="Tokyo", city="Tokyo"),
                                     "Tokyo Standard Time", True)
        self.assertEqual(status_of(checks, "出口 IP 国家"), "FAIL")
        self.assertTrue(check_of(checks, "出口 IP 国家").fix)

    def test_geo_none(self):
        checks = cd.build_geo_checks(None, "UTC", True)
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].status, "FAIL")

    def test_windows_tz_mismatch_and_unknown_iana(self):
        checks = cd.build_geo_checks(make_geo(), "China Standard Time", True)
        tz = check_of(checks, "系统时区与节点一致")
        self.assertEqual(tz.status, "WARN")
        self.assertIn("东部时间", tz.fix)
        checks = cd.build_geo_checks(make_geo(timezone="Asia/Tokyo"), "Tokyo Standard Time", True)
        self.assertEqual(status_of(checks, "系统时区与节点一致"), "INFO")

    def test_non_windows_tz_direct_compare(self):
        checks = cd.build_geo_checks(make_geo(), "America/New_York", False)
        self.assertEqual(status_of(checks, "系统时区与节点一致"), "PASS")
        checks = cd.build_geo_checks(make_geo(), "Asia/Shanghai", False)
        self.assertEqual(status_of(checks, "系统时区与节点一致"), "WARN")

    def test_windows_tz_map_entries(self):
        self.assertEqual(cd.WINDOWS_TZ["America/Los_Angeles"], "Pacific Standard Time")
        self.assertEqual(cd.WINDOWS_TZ["America/New_York"], "Eastern Standard Time")
        self.assertEqual(set(cd.WINDOWS_TZ), set(cd.TZ_HINT))  # 两张表必须同步

    def test_missing_timezone_is_info(self):
        checks = cd.build_geo_checks(make_geo(timezone=None), "Eastern Standard Time", True)
        c = check_of(checks, "系统时区与节点一致")
        self.assertEqual(c.status, "INFO")
        self.assertIn("未做校验", c.detail)

    def test_classify_hosting(self):
        self.assertTrue(cd.classify_hosting("HIVELOCITY, Inc. hivelocity.net"))
        self.assertTrue(cd.classify_hosting("Amazon Data Services"))
        self.assertFalse(cd.classify_hosting("Comcast Cable Communications, LLC"))
        self.assertFalse(cd.classify_hosting("T-Mobile USA"))
        self.assertIsNone(cd.classify_hosting("Some Random Corp"))
        self.assertIsNone(cd.classify_hosting(""))
        self.assertIsNone(cd.classify_hosting(None))

    def test_hosting_guess_is_labeled(self):
        checks = cd.build_geo_checks(make_geo(source="ipwho.is", hosting=True, hosting_guess=True, proxy=None),
                                     "Eastern Standard Time", True)
        c = check_of(checks, "IP 类型（机房/住宅）")
        self.assertEqual(c.status, "WARN")
        self.assertIn("推测", c.detail)
        checks = cd.build_geo_checks(make_geo(source="ipwho.is", hosting=False, hosting_guess=True, proxy=None),
                                     "Eastern Standard Time", True)
        c = check_of(checks, "IP 类型（机房/住宅）")
        self.assertEqual(c.status, "PASS")
        self.assertIn("推测", c.detail)


class TestDnsAndClockChecks(unittest.TestCase):
    def test_dns_fake_ip(self):
        checks = cd.build_dns_checks("198.18.0.56", ["198.18.0.2"])
        self.assertEqual(checks[0].status, "PASS")
        self.assertIn("198.18.0.2", checks[0].detail)

    def test_dns_real_ip_warns(self):
        checks = cd.build_dns_checks("199.16.158.9", [])
        self.assertEqual(checks[0].status, "WARN")
        self.assertTrue(checks[0].fix)

    def test_dns_resolve_failed(self):
        checks = cd.build_dns_checks(None, [])
        self.assertEqual(checks[0].status, "FAIL")

    def test_clock(self):
        self.assertEqual(cd.build_clock_check(5.2)[0].status, "PASS")
        self.assertEqual(cd.build_clock_check(-59.9)[0].status, "PASS")
        self.assertEqual(cd.build_clock_check(120.4)[0].status, "WARN")
        self.assertEqual(cd.build_clock_check(-61)[0].status, "WARN")
        self.assertEqual(cd.build_clock_check(None)[0].status, "INFO")


class TestChromeChecks(unittest.TestCase):
    def test_missing_data_dir(self):
        checks = cd.build_chrome_checks(False, None, {})
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].status, "WARN")

    def test_empty_profiles_warns(self):
        checks = cd.build_chrome_checks(True, "zh-CN", {})
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].name, "Chrome 配置文件")
        self.assertEqual(checks[0].status, "WARN")
        self.assertTrue(checks[0].fix)

    def test_malformed_profile_values_do_not_crash(self):
        profiles = {"Default": {"intl": "zh-CN", "dns_over_https": [], "webrtc": 5}}
        checks = cd.build_chrome_checks(True, "zh-CN", profiles)
        self.assertEqual(status_of(checks, "Chrome 语言（英文优先）"), "WARN")
        self.assertEqual(status_of(checks, "Chrome 安全 DNS（DoH）"), "PASS")
        self.assertEqual(status_of(checks, "Chrome WebRTC 策略"), "WARN")

    def test_webrtc_policy_pass(self):
        checks = cd.build_chrome_checks(True, "zh-CN", {"Default": {}},
                                        {"策略 HKLM": "disable_non_proxied_udp"})
        c = check_of(checks, "Chrome WebRTC 策略")
        self.assertEqual(c.status, "PASS")
        self.assertIn("策略 HKLM", c.detail)
        # 其他策略值不算通过
        checks = cd.build_chrome_checks(True, "zh-CN", {"Default": {}}, {"策略 HKLM": "default"})
        self.assertEqual(status_of(checks, "Chrome WebRTC 策略"), "WARN")
        self.assertIn("WebRtcIPHandling", check_of(checks, "Chrome WebRTC 策略").fix)

    def test_parse_reg_query_value(self):
        text = "\r\nHKEY_LOCAL_MACHINE\\SOFTWARE\\Policies\\Google\\Chrome\r\n    WebRtcIPHandling    REG_SZ    disable_non_proxied_udp\r\n\r\n"
        self.assertEqual(cd.parse_reg_query_value(text, "WebRtcIPHandling"), "disable_non_proxied_udp")
        self.assertIsNone(cd.parse_reg_query_value("错误: 系统找不到指定的注册表项或值。", "WebRtcIPHandling"))
        self.assertIsNone(cd.parse_reg_query_value(None, "WebRtcIPHandling"))

    def test_chinese_default_profile_warns(self):
        profiles = {"Default": {"intl": {"selected_languages": "zh-CN,zh"}}}
        checks = cd.build_chrome_checks(True, "zh-CN", profiles)
        self.assertEqual(status_of(checks, "Chrome 语言（英文优先）"), "WARN")
        self.assertEqual(status_of(checks, "Chrome 安全 DNS（DoH）"), "PASS")
        self.assertEqual(status_of(checks, "Chrome WebRTC 策略"), "WARN")
        self.assertTrue(check_of(checks, "Chrome WebRTC 策略").fix)

    def test_english_profile_and_hardened_settings(self):
        profiles = {
            "Default": {"intl": {"selected_languages": "zh-CN,zh"}},
            "Profile 1": {"intl": {"accept_languages": "en-US,en",
                                   "selected_languages": "en-US,en"},
                          "dns_over_https": {"mode": "secure"},
                          "webrtc": {"ip_handling_policy": "disable_non_proxied_udp"}},
        }
        checks = cd.build_chrome_checks(True, "en-US", profiles)
        self.assertEqual(status_of(checks, "Chrome 语言（英文优先）"), "PASS")
        self.assertIn("Profile 1", check_of(checks, "Chrome 语言（英文优先）").detail)
        self.assertEqual(status_of(checks, "Chrome 安全 DNS（DoH）"), "WARN")
        self.assertEqual(status_of(checks, "Chrome WebRTC 策略"), "PASS")


class TestAppAuthOptionalChecks(unittest.TestCase):
    def test_desktop_app(self):
        checks = cd.build_app_checks([("OpenAI.Codex", "26.1212.5555.0")], 3, False)
        self.assertEqual(checks[0].status, "PASS")
        self.assertIn("OpenAI.Codex", checks[0].detail)
        self.assertEqual(cd.build_app_checks([], 0, False)[0].status, "FAIL")
        self.assertEqual(cd.build_app_checks([], 2, False)[0].status, "PASS")
        self.assertEqual(cd.build_app_checks([], 0, True)[0].status, "INFO")

    def test_desktop_app_without_version(self):
        checks = cd.build_app_checks([("OpenAI.Codex", "")], 0, False)
        self.assertEqual(checks[0].detail, "OpenAI.Codex；ChatGPT 进程数=0")

    def test_split_package_name(self):
        self.assertEqual(cd._split_package_name("OpenAI.Codex_2p2nqsd0c76g0"), ("OpenAI.Codex", ""))
        self.assertEqual(cd._split_package_name("OpenAI.Codex_26.1212.5555.0_x64__2p2nqsd0c76g0"),
                         ("OpenAI.Codex", "26.1212.5555.0"))

    def test_clock_delta_from_header(self):
        now = datetime(2026, 12, 17, 7, 24, 10, tzinfo=timezone.utc)
        self.assertAlmostEqual(cd.clock_delta_from_header("Thu, 17 Dec 2026 07:24:02 GMT", now), 8.0, places=3)
        self.assertIsNone(cd.clock_delta_from_header(None, now))
        self.assertIsNone(cd.clock_delta_from_header("not a date", now))

    def test_pick_clock_delta_median(self):
        # 中位数（真实路径为 3 个动态 API）：单个缓存源把偏差往正方向拉时被过滤；慢钟时缓存脏值不能掩盖
        self.assertAlmostEqual(cd.pick_clock_delta([594.0, 3.1, 2.8]), 3.1)
        self.assertEqual(cd.pick_clock_delta([-600.0, -600.0, -20.0]), -600.0)
        self.assertIsNone(cd.pick_clock_delta([]))

    def test_auth_missing(self):
        checks = cd.build_auth_check(False, None, None)
        self.assertEqual(checks[0].status, "FAIL")
        self.assertIn("手机号验证", checks[0].fix)

    def test_auth_read_failed(self):
        c = cd.build_auth_check(True, None, None)[0]
        self.assertEqual(c.status, "WARN")
        self.assertIn("读取失败", c.detail)
        self.assertTrue(c.fix)

    def test_non_comment_helper(self):
        text = "# HTTP_PROXY=http://x\nHTTPS_PROXY=http://y\n  # all_proxy=z\n"
        stripped = cd._non_comment(text)
        self.assertNotIn("HTTP_PROXY", stripped)
        self.assertIn("HTTPS_PROXY", stripped)
        self.assertNotIn("all_proxy", stripped)

    def test_auth_exists_oauth_no_secret_leak(self):
        t = datetime(2026, 12, 17, 14, 30)
        text = '{"tokens": {"access_token": "SECRET-TOKEN"}, "last_refresh": "2026-12-17T06:00:00Z"}'
        checks = cd.build_auth_check(True, t, text)
        c = checks[0]
        self.assertEqual(c.status, "PASS")
        self.assertIn("OAuth tokens", c.detail)
        self.assertIn("2026-12-17 14:30", c.detail)
        self.assertIn("last_refresh=2026-12-17T06:00:00Z", c.detail)
        self.assertNotIn("SECRET-TOKEN", c.detail)

    def test_auth_exists_api_key_and_bad_json(self):
        c = cd.build_auth_check(True, None, '{"OPENAI_API_KEY": "sk-test"}')[0]
        self.assertEqual(c.status, "PASS")
        self.assertIn("OPENAI_API_KEY", c.detail)
        self.assertNotIn("sk-test", c.detail)
        c = cd.build_auth_check(True, None, "not-json")[0]
        self.assertEqual(c.status, "WARN")  # 坏文件不能报"已认证"
        self.assertIn("解析失败", c.detail)
        self.assertIn("未知时间", c.detail)
        self.assertTrue(c.fix)
        # 合法 JSON 但没有认证字段，不能当作已认证
        c = cd.build_auth_check(True, None, "{}")[0]
        self.assertEqual(c.status, "WARN")
        self.assertIn("未知结构", c.detail)

    def test_app_with_unknown_process_count(self):
        c = cd.build_app_checks([("OpenAI.Codex", "")], None, False)[0]
        self.assertEqual(c.status, "PASS")
        self.assertIn("进程数=未知", c.detail)
        c = cd.build_app_checks([], None, False)[0]
        self.assertEqual(c.status, "WARN")
        self.assertTrue(c.fix)

    def test_optional_proxy_is_info(self):
        checks = cd.build_optional_proxy_check(False, False)
        self.assertEqual(checks[0].status, "INFO")
        self.assertIn("HTTP_PROXY", checks[0].fix)


class TestWarmup(unittest.TestCase):
    TODAY = date(2026, 12, 17)

    def warm(self, sources=None, signup_date=None):
        return cd.build_warmup_check(sources or [], signup_date, self.TODAY)

    def test_day_boundaries(self):
        self.assertEqual(self.warm(signup_date="2026-12-17")[0].status, "WARN")  # 0 天
        c = self.warm(signup_date="2026-12-11")[0]  # 6 天
        self.assertEqual(c.status, "WARN")
        self.assertIn("还差 1 天", c.fix)
        self.assertEqual(self.warm(signup_date="2026-12-10")[0].status, "PASS")  # 7 天
        self.assertEqual(self.warm(signup_date="2026-12-04")[0].status, "PASS")  # 13 天
        self.assertEqual(self.warm(signup_date="2026-12-03")[0].status, "PASS")  # 14 天

    def test_future_date_warns_without_negative(self):
        checks = self.warm(signup_date="2026-12-25")
        self.assertEqual(checks[0].status, "WARN")
        self.assertIn("晚于今天", checks[0].detail)
        self.assertNotIn("还差", checks[0].fix)

    def test_invalid_signup_date(self):
        checks = self.warm(signup_date="2026/12/10")
        self.assertEqual(status_of(checks, "注册日期参数"), "WARN")
        self.assertEqual(status_of(checks, "养号时长"), "INFO")

    def test_auto_infer_uses_earliest_source(self):
        sources = [("较新痕迹", datetime(2026, 12, 1)), ("最早痕迹", datetime(2026, 11, 20))]
        checks = self.warm(sources=sources)
        c = checks[0]
        self.assertEqual(c.status, "PASS")
        self.assertIn("自动推测自 最早痕迹", c.detail)
        self.assertIn("2026-11-20", c.detail)

    def test_signup_date_overrides_sources(self):
        sources = [("最早痕迹", datetime(2026, 11, 20))]
        c = self.warm(sources=sources, signup_date="2026-12-16")[0]
        self.assertEqual(c.status, "WARN")
        self.assertIn("来自参数 --signup-date", c.detail)

    def test_no_sources_no_param(self):
        checks = self.warm()
        self.assertEqual(len(checks), 1)
        self.assertEqual(checks[0].status, "INFO")
        self.assertIn("--signup-date", checks[0].fix)


class TestRenderAndSource(unittest.TestCase):
    def test_format_check(self):
        self.assertEqual(cd.format_check(cd.Check("PASS", "n", "d")), ["[通过] n — d"])
        warn = cd.format_check(cd.Check("WARN", "n", "d", "去修"))
        self.assertEqual(warn[0], "[警告] n — d")
        self.assertEqual(warn[1], "        → 操作：去修")
        info = cd.format_check(cd.Check("INFO", "n", "", "提示语"))
        self.assertEqual(info[1], "        · 提示语")
        colored = cd.format_check(cd.Check("PASS", "n"), use_color=True)[0]
        self.assertTrue(colored.startswith("\033[32m"))
        self.assertTrue(colored.endswith("\033[0m"))

    def test_summarize(self):
        checks = [cd.Check("PASS", "a"), cd.Check("PASS", "b"), cd.Check("WARN", "c"),
                  cd.Check("FAIL", "d"), cd.Check("INFO", "e"), cd.Check("INFO", "f")]
        self.assertEqual(cd.summarize(checks), {"PASS": 2, "WARN": 1, "FAIL": 1})

    def test_manual_items(self):
        self.assertEqual(len(cd.MANUAL_ITEMS), 6)

    def test_format_strips_control_chars(self):
        checks = cd.format_check(cd.Check("PASS", "n", "a\x1b[31mb\x07\x9bc"))
        self.assertEqual(checks, ["[通过] n — a[31mbc"])

    def test_output_strings_are_gbk_encodable(self):
        # 输出文案需能被 GBK 编码（Windows cp936 控制台不乱码）
        samples = list(cd.MANUAL_ITEMS) + [cd.STATUS_LABEL[k] for k in cd.STATUS_LABEL]
        for c in (cd.build_clash_checks([], None, None, []) + cd.build_geo_checks(None, "", True)
                  + cd.build_warmup_check([], "2026-12-16", date(2026, 12, 17))):
            samples += cd.format_check(c)
        for s in samples:
            s.encode("gbk")

    @unittest.skipUnless(sys.platform == "win32", "仅 Windows")
    def test_windows_output_encoding_is_oem_codepage(self):
        self.assertTrue(cd._preferred_output_encoding().startswith("cp"))

    def test_every_warn_fail_has_fix(self):
        today = date(2026, 12, 17)
        all_checks = []
        all_checks += cd.build_clash_checks([], None, None, [])
        all_checks += cd.build_geo_checks(make_geo(country="Japan", countryCode="JP", hosting=True, proxy=True),
                                          "Asia/Shanghai", True)
        all_checks += cd.build_dns_checks("1.2.3.4", [])
        all_checks += cd.build_clock_check(120)
        all_checks += cd.build_chrome_checks(False, None, {})
        all_checks += cd.build_chrome_checks(True, "zh-CN", {"Default": {}})
        all_checks += cd.build_chrome_checks(True, "zh-CN", {})
        all_checks += cd.build_app_checks([], 0, False)
        all_checks += cd.build_auth_check(False, None, None)
        all_checks += cd.build_auth_check(True, None, "bad")
        all_checks += cd.build_warmup_check([], "2026-12-17", today)
        all_checks += cd.build_warmup_check([], "bad", today)
        all_checks += cd.build_warmup_check([], "2026-12-25", today)
        bad = [c for c in all_checks if c.status in ("WARN", "FAIL")]
        self.assertGreater(len(bad), 10)
        for c in bad:
            self.assertTrue(c.fix, c.name)

    def test_source_is_read_only(self):
        """A3 负向：源码不得含写文件/写注册表调用，网络请求仅 GET/HEAD"""
        src = Path(SCRIPT).read_text(encoding="utf-8")
        for token in ("write_text", "write_bytes", "mkdir(", "makedirs(", "os.remove(", "os.unlink(",
                      "os.rename(", "os.replace(", "os.chmod(", ".touch(", "shutil", "winreg", "tempfile",
                      "subprocess.Popen", "os.system",
                      "method=\"POST\"", "method='POST'", "method=\"PUT\"", "method='PUT'",
                      "method=\"DELETE\"", "method='DELETE'", ".write("):
            self.assertNotIn(token, src, token)
        # urlopen() 合法，直接 open() 不允许
        self.assertIsNone(re.search(r"(?<![A-Za-z_.])open\s*\(", src), "检测到直接调用 open()")


class TestCli(unittest.TestCase):
    def test_help(self):
        p = subprocess.run([sys.executable, SCRIPT, "--help"], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("--signup-date", p.stdout)
        self.assertIn("--no-color", p.stdout)

    def test_main_end_to_end_all_pass(self):
        import contextlib
        import io
        from unittest import mock
        good_profiles = {"Default": {"intl": {"accept_languages": "en-US,en"},
                                     "webrtc": {"ip_handling_policy": "disable_non_proxied_udp"}}}
        tz = "Eastern Standard Time" if platform.system() == "Windows" else "America/New_York"
        signup = (date.today() - timedelta(days=20)).isoformat()
        with mock.patch.object(cd, "collect_processes", return_value=(True, ["clash-verge.exe", "verge-mihomo.exe"])), \
             mock.patch.object(cd, "read_clash_files", return_value=(GOOD_VERGE, GOOD_RT)), \
             mock.patch.object(cd, "collect_adapters", return_value=(True, GOOD_ADAPTERS)), \
             mock.patch.object(cd, "get_system_timezone", return_value=tz), \
             mock.patch.object(cd, "get_exit_geo", return_value=make_geo()), \
             mock.patch.object(cd, "resolve_ipv4", return_value="198.18.0.56"), \
             mock.patch.object(cd, "get_clock_delta", return_value=1.5), \
             mock.patch.object(cd, "collect_chrome", return_value=(True, "en-US", good_profiles)), \
             mock.patch.object(cd, "collect_chrome_webrtc_policy", return_value={}), \
             mock.patch.object(cd, "collect_apps", return_value=([("OpenAI.Codex", "")], 2)), \
             mock.patch.object(cd, "collect_auth",
                               return_value=(True, datetime(2026, 12, 17, 14, 0), '{"tokens": {"access_token": "SECRET"}}')), \
             mock.patch.object(cd, "collect_codex_proxy", return_value=(False, False)), \
             mock.patch.object(cd, "collect_warmup_sources", return_value=[]):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cd.main(["--signup-date", signup, "--no-color"])
        out = buf.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn("警告 0 项 / 不通过 0 项", out)
        self.assertIn("=== 人工确认项（脚本无法自动校验）===", out)
        self.assertIn("本机可自动校验的项目全部通过。", out)
        self.assertNotIn("SECRET", out)
        self.assertNotIn("→ 操作", out)


if __name__ == "__main__":
    unittest.main()
