import json
import random
from datetime import datetime, timedelta, timezone
from .db import _db_lock, get_conn, init_schema, now_iso


def _ts_ago(minutes: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).replace(microsecond=0).isoformat()


VLANS = [
    (10, "MGMT", "10.10.10.0/24", "10.10.10.1", "10.10.10.100 - 10.10.10.150", "10.10.20.10", "Infrastructure management (switches, hypervisor IPMI, AP controller)", "Admin only -> All VLANs", "#38bdf8"),
    (20, "SERVERS", "10.10.20.0/24", "10.10.20.1", "10.10.20.150 - 10.10.20.220", "10.10.20.10", "Core lab servers (Proxmox, TrueNAS, Pi-hole, Docker, Monitoring)", "LAN -> Allowed ports; IoT blocked", "#818cf8"),
    (30, "LAN", "10.10.30.0/24", "10.10.30.1", "10.10.30.100 - 10.10.30.240", "10.10.20.10", "Trusted workstations, dev laptops, and lab printer", "Full Internet + Servers + MGMT", "#34d399"),
    (40, "IOT", "10.10.40.0/24", "10.10.40.1", "10.10.40.50 - 10.10.40.200", "10.10.20.10", "Smart home sensors, cameras, plugs, Home Assistant bridge", "Isolated (DNS/NTP + Internet only)", "#f59e0b"),
    (50, "GUEST", "10.10.50.0/24", "10.10.50.1", "10.10.50.50 - 10.10.50.240", "1.1.1.1", "Visitor Wi-Fi devices with client isolation enabled", "Internet only (RFC1918 blocked)", "#ec4899"),
    (99, "DMZ", "10.10.99.0/24", "10.10.99.1", "Static only", "1.1.1.1", "Public-facing reverse proxy and isolated lab test services", "Strictly firewalled from LAN/MGMT", "#f43f5e"),
]


DEVICES = [
    {
        "id": "isp-modem",
        "hostname": "isp-gw.wan.lab",
        "display_name": "ISP Fiber ONT / Modem",
        "device_type": "modem",
        "role": "WAN Edge / Fiber Bridge",
        "vendor_model": "Nokia XS-010X-Q (Bridge Mode)",
        "os_firmware": "ONT-FW v4.8.2",
        "ip_address": "192.168.100.1",
        "subnet_mask": "255.255.255.0",
        "gateway": "203.0.113.1",
        "dns_servers": "1.1.1.1, 9.9.9.9",
        "vlan_id": 10,
        "mac_address": "A0:B1:C2:01:00:01",
        "uplink_device_id": None,
        "uplink_port": "SC/APC Fiber GPON",
        "location": "Wall Patch Panel",
        "status": "online",
        "cpu_pct": 8.0, "ram_pct": 19.0, "disk_pct": 12.0, "temp_c": 36.0,
        "latency_ms": 6.4, "packet_loss": 0.0, "rx_mbps": 184.2, "tx_mbps": 42.6,
        "uptime_pct": 99.99, "uptime_seconds": 3892400,
        "specs": {"Plan": "1 Gbps Symmetrical Fiber", "WAN IP": "203.0.113.42 (CGNAT Bypass)", "Link": "10GBASE-T Copper to pfSense", "MTU": "1492 (PPPoE Passthrough)"},
        "services": [{"name": "Bridge Passthrough", "port": "L2", "proto": "Ethernet", "state": "active"}, {"name": "Mgmt Web UI", "port": "80", "proto": "HTTP", "state": "restricted"}],
        "interfaces": [
            {"name": "pon0", "ip": "203.0.113.42/24", "vlan": "WAN", "speed": "10G Fiber", "status": "up"},
            {"name": "eth0", "ip": "Bridge -> fw-core igc0", "vlan": "WAN", "speed": "2.5G Full", "status": "up"},
        ],
        "config_text": """! Nokia XS-010X-Q ONT Configuration Summary
mode                 : BRIDGE_PASSTHROUGH
vlan-tagging         : enabled (ISP VLAN 35)
mtu                  : 1492
mgmt-ip              : 192.168.100.1/24 (VLAN-untagged mgmt access)
optical-rx-power     : -16.8 dBm (Optimal: -8 to -25 dBm)
optical-tx-power     : +2.4 dBm
downstream-handoff   : eth0 -> fw-core.lab (igc0 / 2.5GbE)
nat                  : DISABLED (handled by pfSense)
wifi-radio           : DISABLED
""",
        "notes": "ISP modem strictly in bridge mode. Double-NAT avoided; pfSense terminates PPPoE / DHCP WAN.",
        "x_pos": 480, "y_pos": 60,
    },
    {
        "id": "fw-core",
        "hostname": "fw-core.lab",
        "display_name": "pfSense Firewall / Router",
        "device_type": "firewall",
        "role": "Core Router, Firewall & WireGuard VPN",
        "vendor_model": "Protectli Vault VP4650 (6x 2.5GbE)",
        "os_firmware": "pfSense CE 2.7.2-RELEASE",
        "ip_address": "10.10.10.1",
        "subnet_mask": "255.255.255.0",
        "gateway": "203.0.113.1",
        "dns_servers": "10.10.20.10, 1.1.1.1",
        "vlan_id": 10,
        "mac_address": "00:E0:67:10:00:01",
        "uplink_device_id": "isp-modem",
        "uplink_port": "igc0 (WAN)",
        "location": "Main Rack 1U",
        "status": "online",
        "cpu_pct": 14.2, "ram_pct": 28.5, "disk_pct": 21.0, "temp_c": 41.0,
        "latency_ms": 0.4, "packet_loss": 0.0, "rx_mbps": 182.8, "tx_mbps": 44.1,
        "uptime_pct": 99.98, "uptime_seconds": 2937600,
        "specs": {"CPU": "Intel Core i5-10210U (4C/8T)", "RAM": "16 GB DDR4", "Storage": "256 GB NVMe (ZFS mirror)", "NICs": "6x Intel I225-V 2.5GbE"},
        "services": [
            {"name": "pf Packet Filter", "port": "ALL", "proto": "TCP/UDP", "state": "active"},
            {"name": "WireGuard VPN", "port": "51820", "proto": "UDP", "state": "active"},
            {"name": "ISC DHCP Server", "port": "67/68", "proto": "UDP", "state": "active"},
            {"name": "Unbound Resolver", "port": "53", "proto": "UDP/TCP", "state": "active"},
            {"name": "WebGUI (HTTPS)", "port": "8443", "proto": "TCP", "state": "active"},
            {"name": "SSH Daemon", "port": "2222", "proto": "TCP", "state": "active"},
            {"name": "SNMP Exporter", "port": "161", "proto": "UDP", "state": "active"},
        ],
        "interfaces": [
            {"name": "igc0 (WAN)", "ip": "203.0.113.42/24", "vlan": "WAN", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1 (TRUNK)", "ip": "802.1Q Parent", "vlan": "10,20,30,40,50,99", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1.10 (MGMT)", "ip": "10.10.10.1/24", "vlan": "10", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1.20 (SERVERS)", "ip": "10.10.20.1/24", "vlan": "20", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1.30 (LAN)", "ip": "10.10.30.1/24", "vlan": "30", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1.40 (IOT)", "ip": "10.10.40.1/24", "vlan": "40", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1.50 (GUEST)", "ip": "10.10.50.1/24", "vlan": "50", "speed": "2.5G Full", "status": "up"},
            {"name": "igc1.99 (DMZ)", "ip": "10.10.99.1/24", "vlan": "99", "speed": "2.5G Full", "status": "up"},
            {"name": "tun_wg0 (VPN)", "ip": "10.10.200.1/24", "vlan": "VPN", "speed": "Virtual", "status": "up"},
        ],
        "config_text": """# pfSense CE 2.7.2 - fw-core.lab (Summary Running Config)
hostname fw-core.lab
domain lab
timezone Asia/Kolkata
webgui port 8443 https (MGMT VLAN 10 only)
ssh port 2222 key-auth-only

# Interfaces / 802.1Q VLAN Trunk on igc1
interface igc0  role=WAN  type=pppoe  mtu=1492  ip=203.0.113.42
interface igc1  role=TRUNK -> sw-core.lab Gi1/0/1
  vlan 10  name=MGMT     ip=10.10.10.1/24   dhcp=10.10.10.100-150
  vlan 20  name=SERVERS  ip=10.10.20.1/24   dhcp=10.10.20.150-220
  vlan 30  name=LAN      ip=10.10.30.1/24   dhcp=10.10.30.100-240
  vlan 40  name=IOT      ip=10.10.40.1/24   dhcp=10.10.40.50-200
  vlan 50  name=GUEST    ip=10.10.50.1/24   dhcp=10.10.50.50-240
  vlan 99  name=DMZ      ip=10.10.99.1/24   dhcp=disabled

# WireGuard Remote Access Tunnel
[Interface]
Address = 10.10.200.1/24
ListenPort = 51820
# Peer: admin-laptop   AllowedIPs = 10.10.200.2/32
# Peer: admin-phone    AllowedIPs = 10.10.200.3/32

# NAT & DNS Redirection
nat out on igc0 from 10.10.0.0/16 to any -> (igc0)
rdr pass on {igc1.30, igc1.40} proto {tcp,udp} to !10.10.20.10 port 53 -> 10.10.20.10 port 53
rdr pass on igc0 proto tcp to (igc0) port 443 -> 10.10.99.10 port 443 # Reverse Proxy DMZ

# Logging & Backups
syslog remote 10.10.20.30:514
autobackup daily 03:00 -> truenas.lab:/mnt/tank/backups/pfsense
""",
        "notes": "All inter-VLAN routing and NAT handled here. DNS queries from LAN/IoT are force-redirected to Pi-hole (10.10.20.10).",
        "x_pos": 480, "y_pos": 165,
    },
    {
        "id": "sw-core",
        "hostname": "sw-core.lab",
        "display_name": "Core 24-Port L3 Switch",
        "device_type": "switch",
        "role": "Core VLAN Trunking & PoE+ Distribution",
        "vendor_model": "UniFi Switch Pro 24 PoE (USW-Pro-24-PoE)",
        "os_firmware": "Firmware v7.0.50",
        "ip_address": "10.10.10.2",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.10.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 10,
        "mac_address": "74:AC:B9:20:00:02",
        "uplink_device_id": "fw-core",
        "uplink_port": "Gi1/0/1 (Trunk)",
        "location": "Main Rack 2U",
        "status": "online",
        "cpu_pct": 11.4, "ram_pct": 34.0, "disk_pct": 18.0, "temp_c": 44.0,
        "latency_ms": 0.6, "packet_loss": 0.0, "rx_mbps": 412.5, "tx_mbps": 398.1,
        "uptime_pct": 99.99, "uptime_seconds": 4147200,
        "specs": {"Ports": "24x GbE (16 PoE+, 8 PoE++) + 2x 10G SFP+", "Switching": "88 Gbps", "PoE Budget": "400W (68W used)", "STP": "RSTP Priority 4096"},
        "services": [
            {"name": "SNMP v3", "port": "161", "proto": "UDP", "state": "active"},
            {"name": "SSH Management", "port": "22", "proto": "TCP", "state": "active"},
            {"name": "LLDP Neighbor Disc.", "port": "L2", "proto": "Ethernet", "state": "active"},
            {"name": "Syslog Forwarder", "port": "514", "proto": "UDP", "state": "active"},
        ],
        "interfaces": [
            {"name": "Gi1/0/1", "ip": "Trunk -> fw-core igc1", "vlan": "10,20,30,40,50,99", "speed": "1G Full", "status": "up"},
            {"name": "SFP+1", "ip": "Trunk -> pve-01 ens1f0", "vlan": "10,20,99", "speed": "10G Full", "status": "up"},
            {"name": "SFP+2", "ip": "Trunk -> truenas-01 ix0", "vlan": "20", "speed": "10G Full", "status": "up"},
            {"name": "Gi1/0/2", "ip": "Access -> pihole-01", "vlan": "20", "speed": "1G Full", "status": "up"},
            {"name": "Gi1/0/3", "ip": "Access -> mon-01", "vlan": "20", "speed": "1G Full", "status": "up"},
            {"name": "Gi1/0/4", "ip": "Access -> docker-01", "vlan": "20", "speed": "1G Full", "status": "up"},
            {"name": "Gi1/0/8", "ip": "PoE+ Trunk -> ap-office", "vlan": "10,30,40,50", "speed": "1G Full", "status": "up"},
            {"name": "Gi1/0/12", "ip": "Access -> pc-main", "vlan": "30", "speed": "1G Full", "status": "up"},
            {"name": "Gi1/0/15", "ip": "Access -> printer-01", "vlan": "30", "speed": "100M Full", "status": "up"},
            {"name": "Gi1/0/18", "ip": "Access -> ha-iot-hub", "vlan": "40", "speed": "1G Full", "status": "up"},
        ],
        "config_text": """! sw-core.lab Running Configuration (802.1Q Trunking)
hostname sw-core.lab
spanning-tree mode rapid-pvst
spanning-tree vlan 10,20,30,40,50,99 priority 4096
ip default-gateway 10.10.10.1
snmp-server host 10.10.20.30 version 3 priv mon-snmp
logging host 10.10.20.30
!
vlan 10
 name MGMT
vlan 20
 name SERVERS
vlan 30
 name LAN
vlan 40
 name IOT
vlan 50
 name GUEST
vlan 99
 name DMZ
!
interface GigabitEthernet1/0/1
 description UPLINK_TO_PFSENSE_IGC1
 switchport mode trunk
 switchport trunk allowed vlan 10,20,30,40,50,99
!
interface TenGigabitEthernet1/1
 description UPLINK_PROXMOX_PVE01
 switchport mode trunk
 switchport trunk allowed vlan 10,20,99
!
interface TenGigabitEthernet1/2
 description UPLINK_TRUENAS_10G
 switchport mode access
 switchport access vlan 20
!
interface GigabitEthernet1/0/8
 description AP_OFFICE_WIFI6_POE
 power inline auto
 switchport mode trunk
 switchport trunk native vlan 10
 switchport trunk allowed vlan 10,30,40,50
!
interface GigabitEthernet1/0/12
 description MAIN_WORKSTATION_WIN11
 switchport mode access
 switchport access vlan 30
 spanning-tree portfast
!
interface GigabitEthernet1/0/18
 description HOME_ASSISTANT_IOT_HUB
 switchport mode access
 switchport access vlan 40
 storm-control broadcast level 10.00
!
end
""",
        "notes": "Management IP on VLAN 10. PortFast enabled on access ports; storm-control enabled on IoT ports.",
        "x_pos": 480, "y_pos": 285,
    },
    {
        "id": "ap-office",
        "hostname": "ap-office.lab",
        "display_name": "Wi-Fi 6 Access Point",
        "device_type": "ap",
        "role": "Multi-SSID Wireless Controller AP",
        "vendor_model": "Ubiquiti UniFi U6 Pro",
        "os_firmware": "UniFi AP v6.6.73",
        "ip_address": "10.10.10.10",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.10.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 10,
        "mac_address": "74:AC:B9:30:00:10",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/8 (PoE+)",
        "location": "Office Ceiling",
        "status": "online",
        "cpu_pct": 19.0, "ram_pct": 42.0, "disk_pct": 16.0, "temp_c": 46.0,
        "latency_ms": 1.1, "packet_loss": 0.0, "rx_mbps": 76.4, "tx_mbps": 28.9,
        "uptime_pct": 99.92, "uptime_seconds": 1728000,
        "specs": {"Radios": "2.4 GHz (HE40) + 5 GHz (HE80)", "Max PHY": "5.3 Gbps AX5300", "PoE Draw": "13.5W", "Clients": "14 connected"},
        "services": [
            {"name": "SSID: HomeLab-Main", "port": "VLAN 30", "proto": "WPA3", "state": "active"},
            {"name": "SSID: HomeLab-IoT", "port": "VLAN 40", "proto": "WPA2-PSK", "state": "active"},
            {"name": "SSID: HomeLab-Guest", "port": "VLAN 50", "proto": "WPA2/L2-Iso", "state": "active"},
        ],
        "interfaces": [
            {"name": "eth0", "ip": "10.10.10.10/24", "vlan": "10 (native)", "speed": "1G PoE+", "status": "up"},
            {"name": "ra0 (2.4GHz)", "ip": "Ch 6 / 20MHz / 14dBm", "vlan": "40", "speed": "573 Mbps", "status": "up"},
            {"name": "rai0 (5GHz)", "ip": "Ch 36 / 80MHz / 20dBm", "vlan": "30,50", "speed": "4.8 Gbps", "status": "up"},
        ],
        "config_text": """# ap-office.lab Wireless & VLAN Mapping
mgmt_vlan            = 10
mgmt_ip              = 10.10.10.10/24
band_steering        = prefer-5g
min_rssi_5g          = -75 dBm

[ssid "HomeLab-Main"]
vlan                 = 30 (LAN)
security             = WPA3-SAE (PMF Required)
band                 = 5GHz + 2.4GHz
fast_roaming_80211r  = enabled

[ssid "HomeLab-IoT"]
vlan                 = 40 (IOT)
security             = WPA2-PSK (AES-CCMP)
band                 = 2.4GHz only
client_isolation     = disabled (mDNS via Avahi)

[ssid "HomeLab-Guest"]
vlan                 = 50 (GUEST)
security             = WPA2-Personal
client_isolation     = ENABLED (L2 drop peer-to-peer)
rate_limit           = 50 Mbps down / 20 Mbps up
""",
        "notes": "Mounted centrally in office ceiling. 802.11r fast roaming active on Main SSID.",
        "x_pos": 780, "y_pos": 285,
    },
    {
        "id": "pve-01",
        "hostname": "pve-01.lab",
        "display_name": "Proxmox VE Hypervisor",
        "device_type": "server",
        "role": "Primary Virtualization Cluster Node",
        "vendor_model": "Minisforum MS-01 (i9-13900H)",
        "os_firmware": "Proxmox VE 8.2.4 (Kernel 6.8)",
        "ip_address": "10.10.20.5",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.20.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 20,
        "mac_address": "6C:1F:F7:20:00:05",
        "uplink_device_id": "sw-core",
        "uplink_port": "SFP+1 (10GbE)",
        "location": "Main Rack 3U",
        "status": "online",
        "cpu_pct": 42.6, "ram_pct": 68.4, "disk_pct": 54.0, "temp_c": 57.0,
        "latency_ms": 0.5, "packet_loss": 0.0, "rx_mbps": 148.0, "tx_mbps": 112.4,
        "uptime_pct": 99.95, "uptime_seconds": 2592000,
        "specs": {"CPU": "Intel i9-13900H (14C/20T)", "RAM": "64 GB DDR5", "Storage": "2x 2TB NVMe (ZFS Mirror)", "VMs/LXCs": "8 running / 1 stopped"},
        "services": [
            {"name": "Proxmox Web UI", "port": "8006", "proto": "HTTPS", "state": "active"},
            {"name": "VM 100 - docker-01", "port": "VLAN 20", "proto": "KVM", "state": "running"},
            {"name": "VM 101 - ha-iot-hub", "port": "VLAN 40", "proto": "KVM", "state": "running"},
            {"name": "LXC 201 - pihole-01", "port": "VLAN 20", "proto": "LXC", "state": "running"},
            {"name": "LXC 202 - mon-01", "port": "VLAN 20", "proto": "LXC", "state": "running"},
            {"name": "LXC 203 - nginx-dmz", "port": "VLAN 99", "proto": "LXC", "state": "running"},
        ],
        "interfaces": [
            {"name": "ens1f0", "ip": "10G Trunk", "vlan": "10,20,99", "speed": "10G SFP+", "status": "up"},
            {"name": "vmbr0.20", "ip": "10.10.20.5/24", "vlan": "20", "speed": "10G Virtual", "status": "up"},
            {"name": "vmbr0.10", "ip": "10.10.10.5/24", "vlan": "10 (Corosync)", "speed": "10G Virtual", "status": "up"},
        ],
        "config_text": """# /etc/network/interfaces - pve-01.lab
auto lo
iface lo inet loopback

auto ens1f0
iface ens1f0 inet manual

auto vmbr0
iface vmbr0 inet manual
    bridge-ports ens1f0
    bridge-stp off
    bridge-fd 0
    bridge-vlan-aware yes
    bridge-vids 10 20 40 99

auto vmbr0.20
iface vmbr0.20 inet static
    address 10.10.20.5/24
    gateway 10.10.20.1
    dns-nameservers 10.10.20.10

# Backup Schedule: Daily 02:30 -> TrueNAS NFS (/mnt/pve/nas-backup)
# Snapshots retained: keep-daily=7, keep-weekly=4
# ZFS pool rpool: ONLINE (scrub healthy, 0 errors)
""",
        "notes": "Hosts core VMs and LXCs. Weekly ZFS scrub scheduled Sunday 01:00.",
        "x_pos": 170, "y_pos": 415,
    },
    {
        "id": "truenas-01",
        "hostname": "truenas-01.lab",
        "display_name": "TrueNAS Storage Server",
        "device_type": "nas",
        "role": "ZFS RAIDZ2 NAS, Backups & NFS Datastore",
        "vendor_model": "Custom Fractal Node 804 (4x 8TB Exos)",
        "os_firmware": "TrueNAS SCALE 24.04.2",
        "ip_address": "10.10.20.20",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.20.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 20,
        "mac_address": "D0:50:99:20:00:20",
        "uplink_device_id": "sw-core",
        "uplink_port": "SFP+2 (10GbE)",
        "location": "Main Rack 4U",
        "status": "warning",
        "fault_mode": "none",
        "cpu_pct": 24.5, "ram_pct": 81.2, "disk_pct": 79.4, "temp_c": 47.0,
        "latency_ms": 1.3, "packet_loss": 0.0, "rx_mbps": 92.5, "tx_mbps": 144.8,
        "uptime_pct": 99.84, "uptime_seconds": 1987200,
        "specs": {"Pool": "tank (4x 8TB RAIDZ1 - 24TB usable)", "ECC RAM": "32 GB DDR4 ECC", "Cache": "512 GB NVMe L2ARC", "Used": "19.0 TB / 24.0 TB (79%)"},
        "services": [
            {"name": "SMB Shares (LAN)", "port": "445", "proto": "TCP", "state": "active"},
            {"name": "NFSv4 (Proxmox)", "port": "2049", "proto": "TCP", "state": "active"},
            {"name": "TrueNAS Web UI", "port": "443", "proto": "HTTPS", "state": "active"},
            {"name": "SMARTd Health", "port": "local", "proto": "daemon", "state": "warning"},
            {"name": "iSCSI Target", "port": "3260", "proto": "TCP", "state": "active"},
        ],
        "interfaces": [
            {"name": "ix0", "ip": "10.10.20.20/24", "vlan": "20", "speed": "10G SFP+", "status": "up"},
        ],
        "config_text": """# TrueNAS SCALE 24.04.2 - truenas-01.lab
hostname             = truenas-01.lab
pool                 = tank (RAIDZ1: sda, sdb, sdc, sdd)
tank_capacity        = 79.4% USED (Threshold alert at 78%)
smart_status         = sdc reports 4 reallocated sectors (Monitor!)

[shares]
NFS  /mnt/tank/proxmox-backups   10.10.20.5/32 (rw,no_root_squash)
SMB  \\\\truenas-01.lab\\Media    10.10.30.0/24 (ro guest off)
SMB  \\\\truenas-01.lab\\HomeLab  10.10.30.0/24 (rw group:lab-admins)

[snapshots]
periodic_task        = /mnt/tank/HomeLab hourly (keep 24h)
cloud_sync           = Backblaze B2 encrypted nightly 04:00
""",
        "notes": "Pool approaching 80% warning threshold and disk /dev/sdc logged 4 reallocated sectors. Ticket TKT-102 open.",
        "x_pos": 330, "y_pos": 430,
    },
    {
        "id": "pihole-01",
        "hostname": "pihole-01.lab",
        "display_name": "Pi-hole DNS & Ad-Blocker",
        "device_type": "dns",
        "role": "Primary Internal DNS & Sinkhole",
        "vendor_model": "Proxmox LXC 201 (2 vCPU / 2GB)",
        "os_firmware": "Debian 12 + Pi-hole v5.18",
        "ip_address": "10.10.20.10",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.20.1",
        "dns_servers": "127.0.0.1#5335 (Unbound)",
        "vlan_id": 20,
        "mac_address": "BC:24:11:20:00:10",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/2",
        "location": "pve-01 (LXC 201)",
        "status": "online",
        "cpu_pct": 6.8, "ram_pct": 21.4, "disk_pct": 14.0, "temp_c": 34.0,
        "latency_ms": 0.4, "packet_loss": 0.0, "rx_mbps": 1.8, "tx_mbps": 1.7,
        "uptime_pct": 99.99, "uptime_seconds": 3024000,
        "specs": {"Domains Blocked": "348,210", "Queries/24h": "48,920", "Block Rate": "23.4%", "Upstream": "Local Unbound Recursive"},
        "services": [
            {"name": "FTLDNS", "port": "53", "proto": "UDP/TCP", "state": "active"},
            {"name": "Unbound Recursive", "port": "5335", "proto": "UDP/TCP", "state": "active"},
            {"name": "Pi-hole Admin Web", "port": "80", "proto": "HTTP", "state": "active"},
        ],
        "interfaces": [
            {"name": "eth0", "ip": "10.10.20.10/24", "vlan": "20", "speed": "10G Virtual", "status": "up"},
        ],
        "config_text": """# /etc/pihole/setupVars.conf - pihole-01.lab
IPV4_ADDRESS=10.10.20.10/24
PIHOLE_DNS_1=127.0.0.1#5335
QUERY_LOGGING=true
PRIVACYLEVEL=0
BLOCKING_ENABLED=true
REV_SERVER=true
REV_SERVER_CIDR=10.10.0.0/16
REV_SERVER_TARGET=10.10.10.1
REV_SERVER_DOMAIN=lab

# Local DNS Records: /etc/pihole/custom.list
10.10.10.1   fw-core.lab
10.10.10.2   sw-core.lab
10.10.20.5   pve-01.lab
10.10.20.10  pihole-01.lab
10.10.20.20  truenas-01.lab
10.10.20.30  mon-01.lab
10.10.20.40  docker-01.lab
""",
        "notes": "Recursive DNS via Unbound eliminates third-party DNS logging.",
        "x_pos": 480, "y_pos": 430,
    },
    {
        "id": "mon-01",
        "hostname": "mon-01.lab",
        "display_name": "Monitoring & Syslog Server",
        "device_type": "monitor",
        "role": "Prometheus, Grafana, Loki & SNMP Collector",
        "vendor_model": "Proxmox LXC 202 (4 vCPU / 8GB)",
        "os_firmware": "Ubuntu 24.04 LTS",
        "ip_address": "10.10.20.30",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.20.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 20,
        "mac_address": "BC:24:11:20:00:30",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/3",
        "location": "pve-01 (LXC 202)",
        "status": "online",
        "cpu_pct": 22.1, "ram_pct": 48.0, "disk_pct": 43.0, "temp_c": 39.0,
        "latency_ms": 0.5, "packet_loss": 0.0, "rx_mbps": 14.2, "tx_mbps": 3.4,
        "uptime_pct": 99.97, "uptime_seconds": 2160000,
        "specs": {"Retention": "90 days TSDB", "Targets": "14 devices / 48 probes", "Alerting": "Alertmanager + Webhook", "Syslog": "UDP/TCP 514 -> Loki"},
        "services": [
            {"name": "Grafana", "port": "3000", "proto": "HTTP", "state": "active"},
            {"name": "Prometheus", "port": "9090", "proto": "HTTP", "state": "active"},
            {"name": "Uptime Kuma", "port": "3001", "proto": "HTTP", "state": "active"},
            {"name": "Loki / Syslog", "port": "514 / 3100", "proto": "UDP/TCP", "state": "active"},
        ],
        "interfaces": [
            {"name": "eth0", "ip": "10.10.20.30/24", "vlan": "20", "speed": "10G Virtual", "status": "up"},
        ],
        "config_text": """# /etc/prometheus/prometheus.yml - mon-01.lab
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: 'homelab_nodes'
    static_configs:
      - targets: ['10.10.20.5:9100', '10.10.20.20:9100', '10.10.20.40:9100']
  - job_name: 'snmp_network'
    static_configs:
      - targets: ['10.10.10.1', '10.10.10.2', '10.10.10.10']
    metrics_path: /snmp
  - job_name: 'blackbox_icmp'
    static_configs:
      - targets: ['10.10.10.1', '1.1.1.1', '10.10.20.10']
""",
        "notes": "Central telemetry collector for SNMP, Node Exporter, and centralized firewall syslog.",
        "x_pos": 630, "y_pos": 430,
    },
    {
        "id": "docker-01",
        "hostname": "docker-01.lab",
        "display_name": "Docker App Host",
        "device_type": "server",
        "role": "Container Services (Git, Media, Vaultwarden)",
        "vendor_model": "Proxmox VM 100 (8 vCPU / 16GB)",
        "os_firmware": "Ubuntu Server 24.04 + Docker 27.1",
        "ip_address": "10.10.20.40",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.20.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 20,
        "mac_address": "BC:24:11:20:00:40",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/4",
        "location": "pve-01 (VM 100)",
        "status": "online",
        "cpu_pct": 31.4, "ram_pct": 56.2, "disk_pct": 47.0, "temp_c": 42.0,
        "latency_ms": 0.6, "packet_loss": 0.0, "rx_mbps": 28.4, "tx_mbps": 52.1,
        "uptime_pct": 99.91, "uptime_seconds": 1641600,
        "specs": {"Containers": "16 running", "Docker Subnet": "172.20.0.0/16", "Reverse Proxy": "Traefik v3", "GPU": "Intel QuickSync Passthrough"},
        "services": [
            {"name": "Traefik Dashboard", "port": "8081", "proto": "HTTP", "state": "active"},
            {"name": "Gitea Git Server", "port": "3000", "proto": "HTTP/SSH", "state": "active"},
            {"name": "Vaultwarden", "port": "8222", "proto": "HTTPS", "state": "active"},
            {"name": "Jellyfin Media", "port": "8096", "proto": "HTTP", "state": "active"},
        ],
        "interfaces": [
            {"name": "ens18", "ip": "10.10.20.40/24", "vlan": "20", "speed": "10G VirtIO", "status": "up"},
            {"name": "docker0", "ip": "172.17.0.1/16", "vlan": "Bridge", "speed": "Virtual", "status": "up"},
        ],
        "config_text": """# /opt/stacks/core/docker-compose.yml - docker-01.lab
services:
  traefik:
    image: traefik:v3.1
    restart: unless-stopped
    ports: ["80:80", "443:443"]
  gitea:
    image: gitea/gitea:1.22
    volumes: ["/srv/gitea:/data"]
  vaultwarden:
    image: vaultwarden/server:latest
    environment:
      DOMAIN: "https://vault.lab"
      SIGNUPS_ALLOWED: "false"
  jellyfin:
    image: jellyfin/jellyfin:latest
    devices: ["/dev/dri:/dev/dri"]
""",
        "notes": "Runs daily Watchtower update checks (notify-only, manual upgrade window).",
        "x_pos": 170, "y_pos": 285,
    },
    {
        "id": "nginx-dmz",
        "hostname": "proxy-dmz.lab",
        "display_name": "DMZ Reverse Proxy",
        "device_type": "dmz",
        "role": "Isolated Ingress / TLS Termination",
        "vendor_model": "Proxmox LXC 203 (2 vCPU / 2GB)",
        "os_firmware": "Alpine Linux 3.20 + Nginx/CrowdSec",
        "ip_address": "10.10.99.10",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.99.1",
        "dns_servers": "1.1.1.1",
        "vlan_id": 99,
        "mac_address": "BC:24:11:99:00:10",
        "uplink_device_id": "fw-core",
        "uplink_port": "igc1.99 (DMZ)",
        "location": "pve-01 (LXC 203)",
        "status": "online",
        "cpu_pct": 9.2, "ram_pct": 18.0, "disk_pct": 11.0, "temp_c": 35.0,
        "latency_ms": 0.7, "packet_loss": 0.0, "rx_mbps": 12.1, "tx_mbps": 11.8,
        "uptime_pct": 99.96, "uptime_seconds": 2116800,
        "specs": {"TLS": "Let's Encrypt Wildcard (ACME DNS-01)", "WAF": "CrowdSec + Fail2ban", "Isolation": "No route to LAN/MGMT"},
        "services": [
            {"name": "HTTPS Ingress", "port": "443", "proto": "TCP", "state": "active"},
            {"name": "CrowdSec Agent", "port": "8080", "proto": "TCP", "state": "active"},
        ],
        "interfaces": [
            {"name": "eth0", "ip": "10.10.99.10/24", "vlan": "99", "speed": "10G Virtual", "status": "up"},
        ],
        "config_text": """# /etc/nginx/conf.d/dmz-proxy.conf
server {
    listen 443 ssl http2;
    server_name status.example.lab;
    ssl_protocols TLSv1.3 TLSv1.2;
    add_header Strict-Transport-Security "max-age=31536000" always;
    location / {
        proxy_pass http://10.10.20.30:3001; # Explicitly whitelisted on fw-core
    }
}
""",
        "notes": "DMZ host can ONLY reach specific whitelisted backend ports via pfSense rules.",
        "x_pos": 170, "y_pos": 165,
    },
    {
        "id": "pc-main",
        "hostname": "ws-admin-win11.lab",
        "display_name": "Main Admin Workstation (PC)",
        "device_type": "workstation",
        "role": "Primary Desktop / IT Admin Console",
        "vendor_model": "Custom Ryzen 9 7900X / 64GB / RTX 4070",
        "os_firmware": "Windows 11 Pro 24H2 (Build 26100)",
        "ip_address": "10.10.30.101",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.30.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 30,
        "mac_address": "D8:BB:C1:30:01:01",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/12",
        "location": "Office Desk",
        "status": "online",
        "cpu_pct": 18.5, "ram_pct": 44.2, "disk_pct": 52.0, "temp_c": 51.0,
        "latency_ms": 0.5, "packet_loss": 0.0, "rx_mbps": 24.6, "tx_mbps": 8.4,
        "uptime_pct": 99.62, "uptime_seconds": 432000,
        "specs": {"CPU": "AMD Ryzen 9 7900X", "RAM": "64 GB DDR5-6000", "GPU": "RTX 4070 12GB", "Storage": "2TB Samsung 990 Pro NVMe"},
        "services": [
            {"name": "RDP (Admin)", "port": "3389", "proto": "TCP", "state": "active"},
            {"name": "OpenSSH Client", "port": "client", "proto": "TCP", "state": "active"},
            {"name": "Windows Defender", "port": "local", "proto": "AV", "state": "active"},
        ],
        "interfaces": [
            {"name": "Ethernet (I225-V)", "ip": "10.10.30.101/24", "vlan": "30", "speed": "1G Full", "status": "up"},
        ],
        "config_text": """# Windows 11 Network Configuration - ws-admin-win11.lab
netsh interface ipv4 set address name="Ethernet" static 10.10.30.101 255.255.255.0 10.10.30.1
netsh interface ipv4 set dns name="Ethernet" static 10.10.20.10 primary
Set-ItemProperty -Path 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' -name "fDenyTSConnections" -value 0
# BitLocker: Enabled (OS Drive C:)
# Windows Firewall: Domain/Private enabled; RDP restricted to 10.10.30.0/24 & 10.10.200.0/24
""",
        "notes": "Static DHCP reservation mapped to MAC. Last BIOS update applied successfully.",
        "x_pos": 780, "y_pos": 150,
    },
    {
        "id": "laptop-dev",
        "hostname": "dev-laptop-01.lab",
        "display_name": "Linux Dev Laptop",
        "device_type": "laptop",
        "role": "Portable Dev & WireGuard Admin Node",
        "vendor_model": "ThinkPad X1 Carbon Gen 11",
        "os_firmware": "Fedora 41 Workstation (Kernel 6.11)",
        "ip_address": "10.10.30.105",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.30.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 30,
        "mac_address": "4C:1D:96:30:01:05",
        "uplink_device_id": "ap-office",
        "uplink_port": "Wi-Fi 6 (5GHz Ch36)",
        "location": "Mobile / Office",
        "status": "online",
        "cpu_pct": 12.8, "ram_pct": 38.0, "disk_pct": 39.0, "temp_c": 45.0,
        "latency_ms": 2.4, "packet_loss": 0.0, "rx_mbps": 16.2, "tx_mbps": 6.1,
        "uptime_pct": 98.40, "uptime_seconds": 172800,
        "specs": {"CPU": "Intel i7-1365U", "RAM": "32 GB LPDDR5", "Wi-Fi": "Intel AX211 Wi-Fi 6E", "VPN": "WireGuard 10.10.200.2"},
        "services": [
            {"name": "UFW / Firewalld", "port": "local", "proto": "netfilter", "state": "active"},
            {"name": "WireGuard Profile", "port": "51820", "proto": "UDP", "state": "standby"},
        ],
        "interfaces": [
            {"name": "wlp0s20f3", "ip": "10.10.30.105/24", "vlan": "30", "speed": "1.2G Wi-Fi 6", "status": "up"},
        ],
        "config_text": """# NetworkManager Profile - dev-laptop-01.lab
[connection]
id=HomeLab-Main
type=wifi
[ipv4]
method=auto # DHCP reservation 10.10.30.105
dns=10.10.20.10;
[wireguard]
peer=fw-core.lab:51820
address=10.10.200.2/32
allowed-ips=10.10.0.0/16
""",
        "notes": "Connects via Wi-Fi 6 at home and WireGuard VPN when traveling.",
        "x_pos": 900, "y_pos": 250,
    },
    {
        "id": "printer-01",
        "hostname": "printer-01.lab",
        "display_name": "Lab Laser Printer",
        "device_type": "printer",
        "role": "Shared Network Printer (IPP/AirPrint)",
        "vendor_model": "Brother HL-L2395DW",
        "os_firmware": "Firmware v1.42",
        "ip_address": "10.10.30.120",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.30.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 30,
        "mac_address": "3C:2A:F4:30:01:20",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/15",
        "location": "Office Shelf",
        "status": "online",
        "cpu_pct": 2.0, "ram_pct": 14.0, "disk_pct": 8.0, "temp_c": 31.0,
        "latency_ms": 1.8, "packet_loss": 0.0, "rx_mbps": 0.1, "tx_mbps": 0.1,
        "uptime_pct": 99.70, "uptime_seconds": 950400,
        "specs": {"Toner Level": "68%", "Page Count": "2,418", "Internet Access": "Blocked on fw-core", "Protocols": "IPP / RAW 9100"},
        "services": [
            {"name": "IPP Printing", "port": "631", "proto": "TCP", "state": "active"},
            {"name": "JetDirect RAW", "port": "9100", "proto": "TCP", "state": "active"},
        ],
        "interfaces": [
            {"name": "eth0", "ip": "10.10.30.120/24", "vlan": "30", "speed": "100M Full", "status": "up"},
        ],
        "config_text": """# printer-01.lab Configuration
IP Address      : 10.10.30.120 (Static Lease)
WAN Egress      : BLOCKED (Local LAN only)
Protocols       : IPP (631), AirPrint mDNS
Admin Password  : Rotated & stored in Vaultwarden
""",
        "notes": "Outbound internet blocked by pfSense firewall rule to stop unsolicited telemetry.",
        "x_pos": 780, "y_pos": 430,
    },
    {
        "id": "ha-iot-hub",
        "hostname": "ha-iot.lab",
        "display_name": "Home Assistant IoT Hub",
        "device_type": "iot",
        "role": "Isolated Smart Home Controller",
        "vendor_model": "Proxmox VM 101 + Zigbee USB Coordinator",
        "os_firmware": "Home Assistant OS 13.1",
        "ip_address": "10.10.40.10",
        "subnet_mask": "255.255.255.0",
        "gateway": "10.10.40.1",
        "dns_servers": "10.10.20.10",
        "vlan_id": 40,
        "mac_address": "BC:24:11:40:00:10",
        "uplink_device_id": "sw-core",
        "uplink_port": "Gi1/0/18 (VLAN 40)",
        "location": "pve-01 (VM 101)",
        "status": "online",
        "cpu_pct": 15.6, "ram_pct": 36.5, "disk_pct": 32.0, "temp_c": 37.0,
        "latency_ms": 0.9, "packet_loss": 0.0, "rx_mbps": 4.2, "tx_mbps": 2.9,
        "uptime_pct": 99.89, "uptime_seconds": 1296000,
        "specs": {"Zigbee Devices": "24 paired", "Wi-Fi IoT": "9 devices on VLAN 40", "MQTT Broker": "Mosquitto 1883"},
        "services": [
            {"name": "HA Web UI", "port": "8123", "proto": "HTTP", "state": "active"},
            {"name": "Mosquitto MQTT", "port": "1883", "proto": "TCP", "state": "active"},
        ],
        "interfaces": [
            {"name": "enp6s18", "ip": "10.10.40.10/24", "vlan": "40", "speed": "1G Virtual", "status": "up"},
        ],
        "config_text": """# Home Assistant VLAN 40 Config Summary
vlan: 40 (IOT - Isolated from LAN/SERVERS/MGMT)
trusted_ingress: 10.10.30.0/24 -> 10.10.40.10:8123 (Web UI)
mqtt_broker: 10.10.40.10:1883 (auth required)
usb_passthrough: Silicon Labs Zigbee 3.0 Dongle
""",
        "notes": "IoT devices cannot initiate connections to LAN or SERVERS VLAN.",
        "x_pos": 900, "y_pos": 365,
    },
]


FIREWALL_RULES = [
    (10, "MGMT", "ALLOW", "ANY", "10.10.10.0/24", "ANY", "ANY", "Allow full admin access from MGMT VLAN", 1, 14820),
    (20, "LAN", "ALLOW", "TCP/UDP", "10.10.30.0/24", "10.10.20.10", "53", "Allow LAN DNS queries to Pi-hole", 1, 894120),
    (30, "LAN", "ALLOW", "TCP", "10.10.30.0/24", "10.10.20.0/24", "80,443,445,3000,8006,8096", "Allow LAN to core lab services & NAS SMB", 1, 214560),
    (40, "LAN", "ALLOW", "TCP", "10.10.30.0/24", "10.10.40.10", "8123", "Allow LAN access to Home Assistant UI", 1, 19340),
    (50, "LAN", "BLOCK", "ANY", "10.10.30.120", "WAN", "ANY", "Block printer-01 unsolicited internet egress", 1, 3421),
    (60, "LAN", "ALLOW", "ANY", "10.10.30.0/24", "WAN", "ANY", "Allow trusted LAN internet access", 1, 1842100),
    (70, "IOT", "ALLOW", "TCP/UDP", "10.10.40.0/24", "10.10.20.10", "53", "Allow IoT DNS to Pi-hole only", 1, 142890),
    (80, "IOT", "BLOCK", "ANY", "10.10.40.0/24", "RFC1918", "ANY", "Isolate IoT VLAN from all private subnets", 1, 8942),
    (90, "IOT", "ALLOW", "ANY", "10.10.40.0/24", "WAN", "ANY", "Allow IoT cloud updates & NTP", 1, 412050),
    (100, "GUEST", "BLOCK", "ANY", "10.10.50.0/24", "RFC1918", "ANY", "Strict Guest isolation from homelab subnets", 1, 2114),
    (110, "GUEST", "ALLOW", "ANY", "10.10.50.0/24", "WAN", "ANY", "Allow Guest internet access only", 1, 195320),
    (120, "DMZ", "ALLOW", "TCP", "10.10.99.10", "10.10.20.30", "3001", "Allow DMZ proxy to Uptime Kuma status page", 1, 41890),
    (130, "DMZ", "BLOCK", "ANY", "10.10.99.0/24", "RFC1918", "ANY", "Block all other DMZ -> internal access", 1, 1650),
    (140, "WAN", "ALLOW", "UDP", "ANY", "WAN_ADDR", "51820", "Allow incoming WireGuard VPN tunnel", 1, 7820),
    (150, "WAN", "ALLOW", "TCP", "ANY", "10.10.99.10", "443", "NAT forward HTTPS to DMZ reverse proxy", 1, 52430),
    (160, "WAN", "BLOCK", "ANY", "ANY", "ANY", "ANY", "Default deny inbound WAN (log drops)", 1, 129480),
]


DNS_RECORDS = [
    ("A", "fw-core.lab", "10.10.10.1", 300, "pfSense Core Router"),
    ("A", "sw-core.lab", "10.10.10.2", 300, "Core 24-Port L3 Switch"),
    ("A", "ap-office.lab", "10.10.10.10", 300, "Wi-Fi 6 AP"),
    ("A", "pve-01.lab", "10.10.20.5", 300, "Proxmox VE Host"),
    ("A", "pihole-01.lab", "10.10.20.10", 300, "Primary DNS Sinkhole"),
    ("A", "truenas-01.lab", "10.10.20.20", 300, "TrueNAS ZFS Storage"),
    ("A", "mon-01.lab", "10.10.20.30", 300, "Grafana / Prometheus"),
    ("A", "docker-01.lab", "10.10.20.40", 300, "Docker App Host"),
    ("A", "proxy-dmz.lab", "10.10.99.10", 300, "Nginx DMZ Proxy"),
    ("A", "ha-iot.lab", "10.10.40.10", 300, "Home Assistant Hub"),
    ("CNAME", "git.lab", "docker-01.lab", 300, "Gitea Service"),
    ("CNAME", "vault.lab", "docker-01.lab", 300, "Vaultwarden"),
    ("CNAME", "media.lab", "docker-01.lab", 300, "Jellyfin"),
    ("CNAME", "grafana.lab", "mon-01.lab", 300, "Monitoring Dashboards"),
]


DHCP_LEASES = [
    (10, "sw-core.lab", "10.10.10.2", "74:AC:B9:20:00:02", "static", "Static Reservation"),
    (10, "ap-office.lab", "10.10.10.10", "74:AC:B9:30:00:10", "static", "Static Reservation"),
    (20, "pve-01.lab", "10.10.20.5", "6C:1F:F7:20:00:05", "static", "Static Reservation"),
    (20, "pihole-01.lab", "10.10.20.10", "BC:24:11:20:00:10", "static", "Static Reservation"),
    (20, "truenas-01.lab", "10.10.20.20", "D0:50:99:20:00:20", "static", "Static Reservation"),
    (20, "mon-01.lab", "10.10.20.30", "BC:24:11:20:00:30", "static", "Static Reservation"),
    (20, "docker-01.lab", "10.10.20.40", "BC:24:11:20:00:40", "static", "Static Reservation"),
    (30, "ws-admin-win11.lab", "10.10.30.101", "D8:BB:C1:30:01:01", "static", "Static Reservation"),
    (30, "dev-laptop-01.lab", "10.10.30.105", "4C:1D:96:30:01:05", "static", "Static Reservation"),
    (30, "printer-01.lab", "10.10.30.120", "3C:2A:F4:30:01:20", "static", "Static Reservation"),
    (40, "ha-iot.lab", "10.10.40.10", "BC:24:11:40:00:10", "static", "Static Reservation"),
    (40, "smart-plug-desk", "10.10.40.61", "E8:DB:84:40:00:61", "dynamic", "23h 14m"),
    (40, "cam-front-door", "10.10.40.64", "2C:AA:8E:40:00:64", "dynamic", "18h 42m"),
    (50, "guest-phone-01", "10.10.50.88", "92:4B:1C:50:00:88", "dynamic", "1h 12m"),
]


RUNBOOKS = [
    {
        "id": "rb-no-internet",
        "title": "No Internet / DNS Resolution Failure",
        "category": "Networking",
        "difficulty": "Beginner",
        "est_minutes": 10,
        "summary": "Systematic OSI Layer 1-7 workflow when a PC or VLAN shows 'No Internet' or fails to resolve hostnames.",
        "symptoms": ["Browser says DNS_PROBE_FINISHED_NXDOMAIN", "Yellow warning triangle / No Internet icon", "Can ping 1.1.1.1 but cannot open websites", "APIPA 169.254.x.x IP address assigned"],
        "steps": [
            {"title": "Check physical link / Wi-Fi association", "detail": "Verify Ethernet link LEDs are solid/blinking or Wi-Fi is connected to the correct SSID (HomeLab-Main, not Guest). Reseat patch cable if link speed drops to 10 Mbps or down."},
            {"title": "Inspect IP, Subnet & Default Gateway", "detail": "Run ipconfig /all (Windows) or ip a (Linux). If IP starts with 169.254.x.x, DHCP failed—check switch VLAN port assignment and pfSense DHCP service."},
            {"title": "Ping Default Gateway (Layer 3 local)", "detail": "Ping 10.10.30.1 (or your VLAN gateway). If unreachable, inspect VLAN tag on sw-core and firewall interface status."},
            {"title": "Ping External IP (bypass DNS)", "detail": "Ping 1.1.1.1. If replies succeed, routing/WAN works and the issue is strictly DNS (check Pi-hole 10.10.20.10)."},
            {"title": "Verify DNS Resolution & Flush Cache", "detail": "Run nslookup fw-core.lab 10.10.20.10 and nslookup cloudflare.com. Run ipconfig /flushdns to clear stale records."},
            {"title": "Check Pi-hole & pfSense WAN Status", "detail": "Confirm Pi-hole FTLDNS service is running and pfSense igc0 WAN gateway isn't reporting packet loss or ISP outage."},
        ],
        "commands": [
            {"os": "Windows", "label": "Inspect IP & DHCP lease", "cmd": "ipconfig /all", "cli_cmd": "ipconfig"},
            {"os": "Windows", "label": "Renew DHCP & Flush DNS", "cmd": "ipconfig /release && ipconfig /renew && ipconfig /flushdns", "cli_cmd": "nslookup pve-01.lab"},
            {"os": "Cross-Platform", "label": "Test external IP reachability", "cmd": "ping -n 4 1.1.1.1", "cli_cmd": "ping 1.1.1.1"},
            {"os": "Cross-Platform", "label": "Trace route to internet", "cmd": "tracert 1.1.1.1", "cli_cmd": "traceroute 1.1.1.1"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-bsod-boot",
        "title": "Windows PC BSOD / Boot Loop Recovery",
        "category": "OS / Boot",
        "difficulty": "Intermediate",
        "est_minutes": 25,
        "summary": "Diagnose Blue Screen of Death stop codes, boot loops, corrupt BCD, and faulty kernel drivers.",
        "symptoms": ["Blue screen crash during boot or load", "Automatic Repair loop on startup", "INACCESSIBLE_BOOT_DEVICE or CRITICAL_PROCESS_DIED", "Crash started right after driver/Windows update"],
        "steps": [
            {"title": "Capture Stop Code & Faulting Module", "detail": "Note the exact stop code (e.g., IRQL_NOT_LESS_OR_EQUAL) and any .sys driver filename. Check Event Viewer > System (Kernel-Power Event ID 41) or C:\\Windows\\Minidump\\."},
            {"title": "Boot into Safe Mode (WinRE)", "detail": "Interrupt boot 3 times or hold Shift + Restart -> Troubleshoot -> Advanced options -> Startup Settings -> F4 (Safe Mode)."},
            {"title": "Roll Back Recent Drivers or Windows Update", "detail": "Open Device Manager and roll back GPU/chipset/NIC drivers updated recently. In WinRE, run Uninstall latest quality update if crash followed Patch Tuesday."},
            {"title": "Repair System Files (SFC & DISM)", "detail": "Run DISM /Online /Cleanup-Image /RestoreHealth followed by sfc /scannow from an elevated Terminal."},
            {"title": "Check Disk & Boot Configuration (BCD)", "detail": "Run chkdsk C: /f /r if NTFS_FILE_SYSTEM appears. Check BIOS SATA/NVMe mode (AHCI vs RAID) didn't reset after CMOS loss."},
            {"title": "Stress-Test RAM", "detail": "If crashes have random stop codes (MEMORY_MANAGEMENT, PAGE_FAULT), run Windows Memory Diagnostic or MemTest86 overnight."},
        ],
        "commands": [
            {"os": "Windows", "label": "Repair OS image (DISM)", "cmd": "DISM /Online /Cleanup-Image /RestoreHealth", "cli_cmd": "help"},
            {"os": "Windows", "label": "Verify protected system files", "cmd": "sfc /scannow", "cli_cmd": "help"},
            {"os": "Windows", "label": "Check disk integrity", "cmd": "chkdsk C: /scan", "cli_cmd": "df -h"},
            {"os": "Windows", "label": "List recent critical events", "cmd": "wevtutil qe System /q:\"*[System[(Level=1 or Level=2)]]\" /c:10 /f:text", "cli_cmd": "systemctl status"},
        ],
        "stop_codes": [
            {"code": "0x000000EF", "name": "CRITICAL_PROCESS_DIED", "cause": "Core OS process terminated (corrupt system files, failing SSD, bad update)", "fix": "Safe Mode -> DISM/SFC -> check NVMe SMART health -> restore point"},
            {"code": "0x0000001A", "name": "MEMORY_MANAGEMENT", "cause": "RAM corruption, unstable XMP/EXPO overclock, faulty DIMM", "fix": "Disable XMP/EXPO -> run MemTest86 -> test one DIMM at a time"},
            {"code": "0x0000000A", "name": "IRQL_NOT_LESS_OR_EQUAL", "cause": "Buggy kernel driver (NIC, GPU, anti-cheat) accessing wrong memory", "fix": "Update/roll back driver noted in Minidump via BlueScreenView/WinDbg"},
            {"code": "0x0000007B", "name": "INACCESSIBLE_BOOT_DEVICE", "cause": "Storage controller mode mismatch (RAID/AHCI), corrupt BCD, dead drive", "fix": "Verify BIOS AHCI/NVMe settings -> rebuild BCD with bootrec /rebuildbcd"},
            {"code": "0x00000116", "name": "VIDEO_TDR_FAILURE", "cause": "GPU driver timeout, overheating, unstable PSU rail or GPU OC", "fix": "Clean reinstall GPU driver with DDU -> check GPU temps & power cables"},
            {"code": "0x00000024", "name": "NTFS_FILE_SYSTEM", "cause": "Corrupt NTFS metadata, sudden power loss, bad drive sectors", "fix": "Run chkdsk C: /f /r and inspect SMART reallocated sectors"},
            {"code": "0x00000124", "name": "WHEA_UNCORRECTABLE_ERROR", "cause": "Fatal hardware error (CPU voltage, unstable Curve Optimizer, PCIe fault)", "fix": "Reset BIOS to defaults -> check CPU temps -> update motherboard BIOS"},
        ],
    },
    {
        "id": "rb-slow-pc",
        "title": "High CPU / RAM / 100% Disk Usage & Sluggish PC",
        "category": "Performance",
        "difficulty": "Beginner",
        "est_minutes": 15,
        "summary": "Isolate runaway processes, thermal throttling, startup bloat, or failing storage causing system lag.",
        "symptoms": ["Task Manager shows 100% Disk or CPU", "Fans spinning loudly at idle", "Apps freezing / slow boot over 60 seconds", "Stuttering audio or mouse cursor"],
        "steps": [
            {"title": "Identify top resource consumers", "detail": "Open Task Manager (Ctrl+Shift+Esc) or Resource Monitor. Sort by CPU, Memory, and Disk Queue Length to pinpoint the offending process."},
            {"title": "Check CPU/GPU temperatures for throttling", "detail": "If CPU stays >90°C under light load or clock speed locks to 0.4–0.8 GHz, clean dust filters, inspect fan curves, and verify AIO pump/thermal paste."},
            {"title": "Trim unnecessary startup applications", "detail": "Disable heavy startup apps (updaters, launchers, chat apps) in Task Manager > Startup apps."},
            {"title": "Verify SSD free space & TRIM", "detail": "Keep NVMe/SSD drives under 80–85% full to prevent write-amplification slowdown. Confirm TRIM is enabled."},
            {"title": "Check Malware / Background Indexing", "detail": "Run a quick Windows Defender scan if an unknown executable pegs CPU, and inspect Search Indexing / Windows Update loops."},
        ],
        "commands": [
            {"os": "Windows", "label": "Check TRIM status", "cmd": "fsutil behavior query DisableDeleteNotify", "cli_cmd": "df -h"},
            {"os": "Windows", "label": "Top CPU processes (PowerShell)", "cmd": "Get-Process | Sort CPU -Desc | Select -First 10 Name,CPU,WorkingSet", "cli_cmd": "systemctl status"},
            {"os": "Linux", "label": "Live load & memory snapshot", "cmd": "free -h && uptime && df -h", "cli_cmd": "df -h"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-nas-smart",
        "title": "TrueNAS Pool Warning & SMART Disk Diagnostics",
        "category": "Storage",
        "difficulty": "Intermediate",
        "est_minutes": 20,
        "summary": "Handle ZFS pool capacity alerts (>80%), reallocated sectors, degraded RAIDZ vdevs, and safe drive replacement.",
        "symptoms": ["SMART alert: reallocated or pending sectors", "ZFS pool usage above 80% causing slow writes", "TrueNAS reports DEGRADED pool", "Backup job failing with I/O error"],
        "steps": [
            {"title": "Run zpool status & identify disk serial", "detail": "Check READ/WRITE/CKSUM counters and confirm exact serial number/bay of the flagged drive (e.g., /dev/sdc)."},
            {"title": "Inspect full SMART attributes", "detail": "Review ID 5 (Reallocated_Sector_Ct), ID 197 (Current_Pending_Sector), ID 198 (Offline_Uncorrectable), and temperature (<48°C ideal)."},
            {"title": "Verify off-site backup BEFORE resilver", "detail": "Confirm latest Backblaze/off-site snapshot succeeded. Never start a heavy RAIDZ resilver on aging drives without verified backups."},
            {"title": "Free space to keep pool below 80%", "detail": "Delete expired Proxmox snapshots or old ISO archives; ZFS copy-on-write degrades noticeably past 80-85% occupancy."},
            {"title": "Replace faulty drive & monitor resilver", "detail": "Offline failing disk in TrueNAS GUI, swap physical drive, initiate Replace, and watch zpool status until scrub/resilver completes with 0 errors."},
        ],
        "commands": [
            {"os": "Linux / TrueNAS", "label": "Check ZFS pool health", "cmd": "zpool status -v tank", "cli_cmd": "df -h"},
            {"os": "Linux / TrueNAS", "label": "Read SMART stats for /dev/sdc", "cmd": "smartctl -a /dev/sdc", "cli_cmd": "systemctl status"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-vlan-firewall",
        "title": "Inter-VLAN Routing & Firewall Drop Troubleshooting",
        "category": "Network Security",
        "difficulty": "Advanced",
        "est_minutes": 20,
        "summary": "Trace blocked traffic across pfSense VLANs, 802.1Q trunk mismatches, and asymmetric routing.",
        "symptoms": ["Device on VLAN 40 cannot reach local service", "Switch port shows wrong subnet IP", "Ping works one way or times out silently", "Firewall live log shows default deny"],
        "steps": [
            {"title": "Confirm VLAN tag on switch trunk & access port", "detail": "Verify sw-core interface matches the intended VLAN ID and trunk ports carry all required tags (10,20,30,40,50,99)."},
            {"title": "Inspect pfSense Firewall Live Logs", "detail": "Filter Status -> System Logs -> Firewall by source IP. Look for red X (block) entries matching rule order."},
            {"title": "Check rule ordering (top-down first match)", "detail": "Ensure specific ALLOW rules (e.g., DNS port 53 to Pi-hole) sit ABOVE generic RFC1918 BLOCK rules."},
            {"title": "Verify local host firewall (Windows/UFW)", "detail": "Even when pfSense allows traffic, Windows Defender Firewall blocks ICMP/RDP from different subnets unless Private/RemoteIP scope allows 10.10.0.0/16."},
            {"title": "Validate NAT & DNS redirection", "detail": "Confirm no accidental outbound NAT loop or stale ARP entry via arp -a."},
        ],
        "commands": [
            {"os": "Home Lab CLI", "label": "Inspect switch VLAN table", "cmd": "show vlan", "cli_cmd": "show vlan"},
            {"os": "Home Lab CLI", "label": "Inspect firewall rules", "cmd": "show firewall", "cli_cmd": "show firewall"},
            {"os": "Home Lab CLI", "label": "Check ARP neighbors", "cmd": "arp -a", "cli_cmd": "arp -a"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-wifi-drop",
        "title": "Wi-Fi Intermittent Drops & Slow Throughput",
        "category": "Networking",
        "difficulty": "Beginner",
        "est_minutes": 15,
        "summary": "Resolve wireless roaming flaps, 2.4/5 GHz congestion, DFS radar kicks, and weak RSSI.",
        "symptoms": ["Zoom/game lag spikes every few minutes", "Laptop drops to 2.4 GHz right next to AP", "Speed test <50 Mbps on Wi-Fi 6", "Frequent re-authentication logs"],
        "steps": [
            {"title": "Check RSSI signal strength & band", "detail": "Ideal 5 GHz RSSI is -40 to -67 dBm. Below -75 dBm causes aggressive rate drop and packet retries."},
            {"title": "Audit channel overlap & width", "detail": "Use non-overlapping 2.4 GHz channels (1, 6, 11 at 20 MHz) and avoid DFS channels on 5 GHz if clients drop intermittently."},
            {"title": "Disable Wi-Fi power saving on PC NIC", "detail": "On Windows Device Manager -> Wi-Fi Adapter -> Power Management, uncheck 'Allow the computer to turn off this device to save power'."},
            {"title": "Inspect AP PoE power & uplink negotiation", "detail": "Confirm ap-office eth0 negotiates 1000 Mbps Full Duplex (bad patch cable drops AP to 100 Mbps)."},
        ],
        "commands": [
            {"os": "Windows", "label": "Detailed Wi-Fi signal stats", "cmd": "netsh wlan show interfaces", "cli_cmd": "show interfaces"},
            {"os": "Cross-Platform", "label": "Ping AP for jitter/loss", "cmd": "ping -n 20 10.10.10.10", "cli_cmd": "ping 10.10.10.10"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-power-thermal",
        "title": "PC Won't Power On / Sudden Shutdowns / Thermal",
        "category": "Hardware",
        "difficulty": "Intermediate",
        "est_minutes": 20,
        "summary": "Diagnose dead motherboard/PSU, tripped protections, overheating shutdowns, and RAM POST failure.",
        "symptoms": ["Power button does nothing (no fans/LEDs)", "PC shuts off instantly under gaming/load", "Fans spin briefly then shut down (boot loop)", "Motherboard beep codes or red DRAM/CPU LED"],
        "steps": [
            {"title": "Check AC power, UPS & PSU switch", "detail": "Verify wall outlet / UPS battery isn't overloaded and PSU rear switch is set to I (ON). Test with a known-good IEC power cord."},
            {"title": "Perform residual power drain", "detail": "Unplug AC cable, hold chassis power button for 20 seconds, then reconnect and try booting."},
            {"title": "Read motherboard debug LEDs / POST codes", "detail": "CPU / DRAM / VGA / BOOT LEDs tell you exactly where POST stops. Reseat RAM sticks in slots A2/B2 and ensure GPU 12VHPWR/PCIe plugs are fully clicked."},
            {"title": "Check for thermal shutdown", "detail": "Instant shutoff after 5-30s of load often means CPU cooler pump failed or protective sticker left on cold plate."},
            {"title": "Isolate minimum boot config", "detail": "Remove extra USB devices, secondary drives, and test with 1 stick of RAM and onboard graphics if available."},
        ],
        "commands": [
            {"os": "Windows", "label": "Check unexpected shutdown logs", "cmd": "Get-WinEvent -FilterHashtable @{LogName='System';Id=41,6008} -MaxEvents 10", "cli_cmd": "systemctl status"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-linux-ssh",
        "title": "Linux / Proxmox SSH & Service Recovery",
        "category": "Servers",
        "difficulty": "Intermediate",
        "est_minutes": 15,
        "summary": "Recover unreachable SSH daemons, full root disks, failed systemd units, and expired TLS certs.",
        "symptoms": ["ssh: connect to host port 22: Connection refused", "Proxmox Web UI 8006 hangs or 502 error", "Docker container stuck in CrashLoop/Restarting", "No space left on device error"],
        "steps": [
            {"title": "Verify host reachability & open port", "detail": "Ping host IP and test TCP port 22 / 8006 via netcat or the Network Monitor Real Host Probe tool."},
            {"title": "Check disk space & inode exhaustion", "detail": "A 100% full / or /var/log breaks SSH logins, Docker, and databases. Run df -h and journalctl --vacuum-time=7d."},
            {"title": "Inspect failed systemd services", "detail": "Run systemctl --failed and journalctl -u <service> -n 50 to read exact startup exceptions."},
            {"title": "Check SSH config & Fail2ban/UFW lockouts", "detail": "Access Proxmox console directly to inspect /etc/ssh/sshd_config and verify your IP wasn't banned by Fail2ban."},
        ],
        "commands": [
            {"os": "Linux", "label": "Check disk & failed units", "cmd": "df -h && systemctl --failed", "cli_cmd": "df -h"},
            {"os": "Linux", "label": "Check open listening ports", "cmd": "ss -tulpn", "cli_cmd": "netstat"},
            {"os": "Linux", "label": "Check Docker container status", "cmd": "docker ps -a --format 'table {{.Names}}\\t{{.Status}}'", "cli_cmd": "systemctl status"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-win-update",
        "title": "Windows Update Stuck / Corrupt Store / Audio Loss",
        "category": "OS / Boot",
        "difficulty": "Beginner",
        "est_minutes": 15,
        "summary": "Reset Windows Update cache components, clear stuck downloads, and restore broken audio/USB endpoints.",
        "symptoms": ["Windows Update stuck at 0% or 99%", "Error 0x80070002 / 0x800f081f", "No sound output after update", "USB dock stops passing Ethernet/display"],
        "steps": [
            {"title": "Stop update services cleanly", "detail": "Stop wuauserv, cryptSvc, bits, and msiserver from elevated PowerShell."},
            {"title": "Rename SoftwareDistribution & catroot2", "detail": "Forces Windows to download fresh uncorrupted update manifests without deleting personal data."},
            {"title": "Restart services & rerun Update", "detail": "Start services again, check for pending reboot flag, and trigger Check for Updates."},
            {"title": "Restart Audio / USB hub controllers", "detail": "Restart Audiosrv service and re-select default playback device; power-cycle Thunderbolt/USB-C dock for 30s."},
        ],
        "commands": [
            {"os": "Windows", "label": "Restart Windows Audio service", "cmd": "Restart-Service Audiosrv -Force", "cli_cmd": "systemctl status"},
            {"os": "Windows", "label": "Check pending update services", "cmd": "Get-Service wuauserv,bits,cryptsvc", "cli_cmd": "systemctl status"},
        ],
        "stop_codes": [],
    },
    {
        "id": "rb-security-incident",
        "title": "Suspicious Traffic / Malware Containment Checklist",
        "category": "Network Security",
        "difficulty": "Advanced",
        "est_minutes": 30,
        "summary": "Immediate isolation, log preservation, and clean remediation steps for suspected compromised hosts.",
        "symptoms": ["Unexplained spikes in outbound WAN bandwidth", "Pi-hole logs thousands of C2/random DNS queries", "Unexpected new admin user or scheduled task", "Antivirus repeatedly quarantining executables"],
        "steps": [
            {"title": "Isolate the endpoint immediately", "detail": "Disable the switch port on sw-core or move device to isolated quarantine VLAN. DO NOT power off immediately if preserving forensic memory."},
            {"title": "Review Pi-hole DNS & pfSense states", "detail": "Export DNS query log for the device IP and capture active external connections from pfSense Diagnostics -> States."},
            {"title": "Check persistence mechanisms", "detail": "Inspect startup items, Scheduled Tasks, browser extensions, and unknown background services from Safe Mode."},
            {"title": "Rotate credentials from a CLEAN device", "detail": "Change Vaultwarden master password, SSH keys, and Wi-Fi PSKs if lateral movement or token theft is suspected."},
            {"title": "Wipe & rebuild if rootkit suspected", "detail": "For confirmed infostealers or ransomware, perform clean OS reinstall from verified USB media and restore verified TrueNAS snapshots."},
        ],
        "commands": [
            {"os": "Home Lab CLI", "label": "Inspect firewall rules & port scan", "cmd": "show firewall", "cli_cmd": "show firewall"},
            {"os": "Windows", "label": "Trigger full Defender scan", "cmd": "Start-MpScan -ScanType FullScan", "cli_cmd": "netstat"},
        ],
        "stop_codes": [],
    },
]


TICKETS = [
    {
        "id": "TKT-101",
        "title": "Pi-hole DNS query spike from VLAN 40 IoT smart camera",
        "description": "cam-front-door (10.10.40.64) generated 11,400 blocked telemetry DNS requests overnight to vendor cloud domains. Need to review firewall rule & throttle polling or move to local RTSP only.",
        "category": "DNS / DHCP",
        "priority": "medium",
        "status": "in_progress",
        "requester": "Monitoring Alert",
        "assignee": "Alex (NetAdmin)",
        "device_id": "pihole-01",
        "runbook_id": "rb-vlan-firewall",
        "tags": ["vlan40", "dns", "iot", "privacy"],
        "sla_hours": 24,
        "resolution_notes": "",
        "comments": [
            ("Monitoring Alert", "Triggered by Pi-hole client rate-limit notice (>1000 queries / 60s).", 1, 180),
            ("Alex (NetAdmin)", "Confirmed VLAN 40 isolation rule #80 is blocking RFC1918 reachability as expected. Investigating local-only RTSP firmware option.", 0, 110),
        ],
    },
    {
        "id": "TKT-102",
        "title": "TrueNAS disk /dev/sdc SMART warning & tank pool at 79.4%",
        "description": "SMARTd reported 4 reallocated sectors on /dev/sdc in RAIDZ1 pool 'tank'. Capacity also crossed 79%, nearing the 80% ZFS performance threshold. Order spare 8TB Exos and trim expired snapshots.",
        "category": "Storage",
        "priority": "critical",
        "status": "open",
        "requester": "TrueNAS SMARTd",
        "assignee": "Sam (SysAdmin)",
        "device_id": "truenas-01",
        "runbook_id": "rb-nas-smart",
        "tags": ["zfs", "smart", "raidz1", "capacity"],
        "sla_hours": 8,
        "resolution_notes": "",
        "comments": [
            ("TrueNAS SMARTd", "Device: /dev/sdc [SAT], 4 Currently unreadable/reallocated sectors detected.", 1, 95),
            ("Sam (SysAdmin)", "Verified Backblaze B2 nightly backup completed cleanly at 04:12 AM. Preparing snapshot cleanup plan.", 0, 40),
        ],
    },
    {
        "id": "TKT-103",
        "title": "Main Win11 workstation slow boot & sporadic VIDEO_TDR_FAILURE",
        "description": "User reports boot time increased to 75s after recent driver update and one BSOD (0x00000116 VIDEO_TDR_FAILURE) when waking from sleep.",
        "category": "OS / Boot",
        "priority": "high",
        "status": "open",
        "requester": "Jordan Lee",
        "assignee": "Alex (NetAdmin)",
        "device_id": "pc-main",
        "runbook_id": "rb-bsod-boot",
        "tags": ["bsod", "windows11", "gpu-driver"],
        "sla_hours": 12,
        "resolution_notes": "",
        "comments": [
            ("Jordan Lee", "Happened twice right after waking both 4K monitors. Event Viewer logged Display driver nvlddmkm stopped responding.", 0, 220),
        ],
    },
    {
        "id": "TKT-104",
        "title": "Add WireGuard VPN peer for new iPad Pro admin device",
        "description": "Need remote read/write access to Proxmox (8006), pfSense WebGUI (8443), and Grafana (3000) over WireGuard tunnel 10.10.200.4/32.",
        "category": "Network Security",
        "priority": "low",
        "status": "waiting",
        "requester": "Maya Patel",
        "assignee": "Sam (SysAdmin)",
        "device_id": "fw-core",
        "runbook_id": "rb-vlan-firewall",
        "tags": ["wireguard", "vpn", "access"],
        "sla_hours": 48,
        "resolution_notes": "",
        "comments": [
            ("Sam (SysAdmin)", "Waiting for Maya to share public key generated inside the WireGuard iPad app.", 0, 300),
        ],
    },
    {
        "id": "TKT-105",
        "title": "Linux Dev Laptop briefly drops Wi-Fi 6 on 5 GHz roaming",
        "description": "Occasional 2-second SSH freeze on dev-laptop-01 when moving between office desk and hallway.",
        "category": "Networking",
        "priority": "medium",
        "status": "in_progress",
        "requester": "Devon Brooks",
        "assignee": "Alex (NetAdmin)",
        "device_id": "ap-office",
        "runbook_id": "rb-wifi-drop",
        "tags": ["wifi6", "roaming", "802.11r"],
        "sla_hours": 24,
        "resolution_notes": "",
        "comments": [
            ("Alex (NetAdmin)", "Adjusted min RSSI threshold to -75 dBm on 5GHz radio; testing AX211 power-save off setting.", 0, 145),
        ],
    },
    {
        "id": "TKT-106",
        "title": "Verify DMZ reverse proxy TLS renewal & CrowdSec bouncer",
        "description": "Confirm Let's Encrypt wildcard cert auto-renewed for next 90 days and CrowdSec is syncing firewall drops properly.",
        "category": "Network Security",
        "priority": "low",
        "status": "resolved",
        "requester": "Scheduled Audit",
        "assignee": "Sam (SysAdmin)",
        "device_id": "nginx-dmz",
        "runbook_id": "rb-linux-ssh",
        "tags": ["tls", "dmz", "crowdsec"],
        "sla_hours": 72,
        "resolution_notes": "ACME DNS-01 timer ran cleanly; cert valid for 84 days. CrowdSec bouncer active and blocking scanner IPs.",
        "comments": [
            ("Sam (SysAdmin)", "Verified openssl s_client expiry and tested HTTP->HTTPS HSTS redirect.", 0, 420),
        ],
    },
    {
        "id": "TKT-107",
        "title": "Lab printer offline from guest VLAN (Expected behavior inquiry)",
        "description": "Visitor tried printing boarding pass from HomeLab-Guest Wi-Fi and could not discover printer-01.lab.",
        "category": "Networking",
        "priority": "low",
        "status": "closed",
        "requester": "Guest User",
        "assignee": "Jordan Lee",
        "device_id": "printer-01",
        "runbook_id": "rb-vlan-firewall",
        "tags": ["guest-wifi", "isolation", "printer"],
        "sla_hours": 48,
        "resolution_notes": "By design: Guest VLAN 50 has strict RFC1918 isolation. Printed PDF from Main LAN workstation instead.",
        "comments": [
            ("Jordan Lee", "Confirmed firewall rule #100 is working properly. Documented note for visitors.", 0, 520),
        ],
    },
    {
        "id": "TKT-108",
        "title": "Docker Jellyfin hardware transcoding stopped after kernel update",
        "description": "After Proxmox VM 100 reboot, Intel QuickSync /dev/dri/renderD128 permissions reset inside container.",
        "category": "Servers",
        "priority": "high",
        "status": "resolved",
        "requester": "Alex (NetAdmin)",
        "assignee": "Alex (NetAdmin)",
        "device_id": "docker-01",
        "runbook_id": "rb-linux-ssh",
        "tags": ["docker", "jellyfin", "quicksync"],
        "sla_hours": 24,
        "resolution_notes": "Added group_add: ['105'] (render group) to docker-compose.yml and recreated Jellyfin container. Transcoding verified.",
        "comments": [
            ("Alex (NetAdmin)", "Verified vainfo inside container shows H.264/HEVC encode profiles.", 0, 360),
        ],
    },
]


def seed_if_empty() -> None:
    init_schema()
    with _db_lock:
        conn = get_conn()
        try:
            count = conn.execute("SELECT COUNT(*) FROM vlans").fetchone()[0]
            if count > 0:
                return

            conn.executemany(
                """INSERT INTO vlans (id, name, subnet, gateway, dhcp_range, dns_server, purpose, isolation, color)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                VLANS,
            )

            ts_now = now_iso()
            for dev in DEVICES:
                conn.execute(
                    """INSERT INTO devices (
                        id, hostname, display_name, device_type, role, vendor_model, os_firmware,
                        ip_address, subnet_mask, gateway, dns_servers, vlan_id, mac_address,
                        uplink_device_id, uplink_port, location, status, fault_mode,
                        cpu_pct, ram_pct, disk_pct, temp_c, latency_ms, packet_loss,
                        rx_mbps, tx_mbps, uptime_pct, uptime_seconds,
                        specs_json, services_json, interfaces_json, config_text, notes,
                        x_pos, y_pos, last_seen, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        dev["id"], dev["hostname"], dev["display_name"], dev["device_type"],
                        dev["role"], dev["vendor_model"], dev["os_firmware"],
                        dev["ip_address"], dev["subnet_mask"], dev["gateway"], dev["dns_servers"],
                        dev["vlan_id"], dev["mac_address"], dev["uplink_device_id"], dev["uplink_port"],
                        dev["location"], dev["status"], dev.get("fault_mode", "none"),
                        dev["cpu_pct"], dev["ram_pct"], dev["disk_pct"], dev["temp_c"],
                        dev["latency_ms"], dev["packet_loss"], dev["rx_mbps"], dev["tx_mbps"],
                        dev["uptime_pct"], dev["uptime_seconds"],
                        json.dumps(dev["specs"]), json.dumps(dev["services"]), json.dumps(dev["interfaces"]),
                        dev["config_text"], dev["notes"],
                        dev["x_pos"], dev["y_pos"], ts_now, _ts_ago(14400),
                    ),
                )

            conn.executemany(
                """INSERT INTO firewall_rules
                   (rule_order, interface_name, action, protocol, source, destination, dest_port, description, enabled, hit_count)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                FIREWALL_RULES,
            )

            conn.executemany(
                """INSERT INTO dns_records (record_type, hostname, value, ttl, notes)
                   VALUES (?, ?, ?, ?, ?)""",
                DNS_RECORDS,
            )

            conn.executemany(
                """INSERT INTO dhcp_leases (vlan_id, hostname, ip_address, mac_address, lease_type, expires_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                DHCP_LEASES,
            )

            for rb in RUNBOOKS:
                conn.execute(
                    """INSERT INTO runbooks (
                        id, title, category, difficulty, est_minutes, summary,
                        symptoms_json, steps_json, commands_json, stop_codes_json, is_custom, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)""",
                    (
                        rb["id"], rb["title"], rb["category"], rb["difficulty"], rb["est_minutes"],
                        rb["summary"], json.dumps(rb["symptoms"]), json.dumps(rb["steps"]),
                        json.dumps(rb["commands"]), json.dumps(rb["stop_codes"]), ts_now,
                    ),
                )

            for t in TICKETS:
                created = _ts_ago(random.randint(180, 960))
                updated = _ts_ago(random.randint(15, 160))
                conn.execute(
                    """INSERT INTO tickets (
                        id, title, description, category, priority, status, requester, assignee,
                        device_id, runbook_id, tags_json, sla_hours, resolution_notes, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        t["id"], t["title"], t["description"], t["category"], t["priority"], t["status"],
                        t["requester"], t["assignee"], t["device_id"], t["runbook_id"],
                        json.dumps(t["tags"]), t["sla_hours"], t["resolution_notes"], created, updated,
                    ),
                )
                for author, body, is_internal, mins_ago in t["comments"]:
                    conn.execute(
                        """INSERT INTO ticket_comments (ticket_id, author, body, is_internal, created_at)
                           VALUES (?, ?, ?, ?, ?)""",
                        (t["id"], author, body, is_internal, _ts_ago(mins_ago)),
                    )

            # Seed initial active alerts
            conn.executemany(
                """INSERT INTO alerts (device_id, severity, title, message, metric, status, ticket_id, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    ("truenas-01", "warning", "ZFS Pool Near Capacity (79.4%)", "Pool 'tank' exceeded 78% warning threshold. Consider pruning old Proxmox snapshots.", "disk_pct=79.4%", "active", "TKT-102", _ts_ago(90), _ts_ago(90)),
                    ("truenas-01", "critical", "SMART Reallocated Sectors on /dev/sdc", "Drive /dev/sdc reported 4 reallocated sectors. Verify backups and prepare replacement.", "smart_realloc=4", "active", "TKT-102", _ts_ago(95), _ts_ago(95)),
                    ("pihole-01", "info", "High DNS Query Rate (VLAN 40)", "IoT client 10.10.40.64 exceeded 1,000 blocked queries/hour threshold.", "dns_qpm=190", "acknowledged", "TKT-101", _ts_ago(180), _ts_ago(100)),
                ],
            )

            # Seed real probe targets (safe localhost + common lab endpoints)
            conn.executemany(
                """INSERT INTO probe_targets (name, host, port, protocol, interval_sec, last_status, last_latency_ms, last_message, last_checked)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    ("Local NetPulse Portal", "127.0.0.1", 8080, "tcp", 30, "up", 0.4, "Self-check TCP port open", ts_now),
                    ("Local Loopback ICMP", "127.0.0.1", 0, "icmp", 30, "pending", None, "Click 'Run Probe' to execute live check", None),
                ],
            )

            # Seed 24 historical telemetry samples per device (last ~2 hours, 5 min steps)
            history_rows = []
            for dev in DEVICES:
                for i in range(24, 0, -1):
                    ts = _ts_ago(i * 5)
                    lat = max(0.2, round(dev["latency_ms"] + random.uniform(-0.3, 0.9), 2))
                    loss = 0.0 if dev.get("fault_mode", "none") == "none" else dev["packet_loss"]
                    rx = max(0.1, round(dev["rx_mbps"] * random.uniform(0.75, 1.25), 2))
                    tx = max(0.1, round(dev["tx_mbps"] * random.uniform(0.75, 1.25), 2))
                    cpu = max(1.0, min(99.0, round(dev["cpu_pct"] + random.uniform(-5, 6), 1)))
                    ram = max(5.0, min(98.0, round(dev["ram_pct"] + random.uniform(-2, 3), 1)))
                    history_rows.append((dev["id"], ts, lat, loss, rx, tx, cpu, ram, dev["status"]))
            conn.executemany(
                """INSERT INTO metrics_history (device_id, ts, latency_ms, packet_loss, rx_mbps, tx_mbps, cpu_pct, ram_pct, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                history_rows,
            )

            conn.commit()
        finally:
            conn.close()
