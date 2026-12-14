---
name: sirivision-config
description: Configure Sirivision (希力威视 / Shenzhen Sirivision) managed switches via CLI — login, management IP, default gateway, static routes, VLANs, trunking, hybrid/QinQ ports, LAG, protected ports, mirroring, storm control, port security, and config backup. This firmware family looks Cisco-like but diverges in ways that silently fail, so use this skill whenever the user mentions a Sirivision switch, an SR- model number (SR-S25G*, SR-SG*, SR-ST*, SR-SHG*, SR-8808MN), a switch prompt showing HisgmiiEthernet or si1/te1 interface names, or firmware v3.5.x on an unbranded "Managed Switch" — even if they only ask a narrow question like "how do I set the IP", "how do I trunk a port", or "why can't my switch reach the internet."
---

# Sirivision switch configuration

Sirivision is a Shenzhen OEM (深圳希力通讯技术有限公司, brand 希力威视, also sold as Cirinet). Their managed switches run a CLI that resembles Cisco IOS closely enough to mislead. Several IOS commands are accepted at the prompt, produce no error, and do nothing.

Vendor documentation is effectively nonexistent — the official sites (`www.sirivision.com`, `cloud.sirivision.com`) publish no CLI reference, and the underlying firmware stack is unattributed. **`?` at every level is the primary source of truth.**

## Provenance

Everything below was captured from a live unit unless marked otherwise:

- **Model** SR-S25G3420F
- **Firmware** v3.5.0.10 (Apr 23 2025), **loader** 3.6.11.55242
- 16× 2.5G RJ45 (`si1`–`si16`) + 4× 10G SFP+ (`te1`–`te4`), 8 LAG groups
- Login banner reads **"Welcome to Layer 2 Managed Switch"** even though the box does IPv4 routing and has `interface Loopback`. Don't take the banner as a feature list.

**Identify your unit with `show info`** — its `Model`, `Firmware Version` and `Loader Version` lines are what to compare against the list above. `show version` prints firmware and loader but no model; `show system` is `Unknown command`. Ignore the `IP Address` / `Subnet Mask` fields there — they read `0.0.0.0` even with a working static SVI; use `show ip interface`. `show info` also prints the switch MAC, so strip it before sharing the output.

| Marker | Meaning |
|---|---|
| *(unmarked)* | Verified on the above hardware |
| ⚠️ | Not verified — probe with `?` before using |

## Notation

| Placeholder | Meaning |
|---|---|
| `<mgmt-ip>` / `<mask>` | Management address and dotted-decimal mask |
| `<gateway>` | Upstream router on the management subnet |
| `<external-host>` | Any reliably pingable host beyond the local subnet |
| `<vlan-id>` | VLAN number |
| `<first>-<last>` | Port range |

## Connecting — there are two logins

This is the first thing that trips people up and it is not documented anywhere.

**SSH authenticates without prompting for a password, then the CLI asks again.** The transport-layer login succeeds silently; the real credential check happens in-band:

```
Welcome to Layer 2 Managed Switch

  Press <Enter> to continue...
Username: admin
Password: *****
Switch#
```

You must press Enter at the banner before the `Username:` prompt appears. Scripted sessions that assume a prompt is waiting will type commands into `Username:` and get `% Authentication Failed` on every line, indefinitely — the switch never disconnects. Always confirm you have a `Switch#` prompt before sending anything.

The SSH server offers only legacy algorithms, so a modern client needs:

```
ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no \
    -o HostKeyAlgorithms=+ssh-rsa admin@<mgmt-ip>
```

If the handshake still fails, add `-o KexAlgorithms=+diffie-hellman-group14-sha1` and `-o Ciphers=+aes128-cbc`. **Note for automation:** paramiko 4.x removed these legacy algorithms, so Python SSH libraries fail where the OpenSSH binary succeeds. Drive `ssh` through a pty instead — `scripts/probe.py` does exactly this.

Console is 115200 8-N-1 (some units 9600 — try that if output is garbled).

`show line` reports the login policy. Defaults: **Password Retry 3, Silent Time 0** (no lockout after failures), session timeout 10 min, Telnet server disabled, SSH enabled.

**Do IP and VLAN work from console.** Both change the path you're managing through. Over Telnet/SSH the session dies mid-command and `restore-defaults` becomes the only way back.

## Dialect essentials

| Expected (IOS) | Actual |
|---|---|
| `enable` | Not a command — you land in `Switch#` directly |
| `configure terminal` | `configure` |
| `write memory` / `copy running-config startup-config` | `save` |
| `reload` | `reboot` |
| `interface si1` | `interface HisgmiiEthernet 1` |
| `show mac-address-table` | `show mac address-table` (space) |
| `terminal length 0` | works — but `terminal width` and `terminal datadump` are `Unknown command`. `length` is the only `terminal` option |

`do` works in config mode, so `do show running-config` saves round trips.

Two distinct rejection messages, and the difference matters when probing:

- `Unknown command` — the keyword does not exist here.
- `Incomplete command` — the keyword exists but needs more arguments. **This is a positive result.** `show mac`, `show aaa`, `show dhcp`, `show lacp`, `show rmon`, `show ip source`, `show management` all return this; they are real, just not leaf commands.

### Interface naming

`show running-config` prints **abbreviations the CLI will not accept as input**:

| Shown in config | Type to the CLI |
|---|---|
| `si1`–`si16` | `HisgmiiEthernet 1`–`16` (2.5G copper) |
| `te1`–`te4` | `TenGigabitEthernet 1`–`4` (10G SFP+) |
| `lag1`–`lag8` | `LAG 1`–`8` |
| `vlan1` | `vlan 1` |

`HisgmiiEthernet` is HSGMII — the 2.5 Gbps variant of SGMII — so the name tracks the SerDes mode, not the port number.

`interface ?` accepts: `HisgmiiEthernet`, `LAG`, `Loopback`, `TenGigabitEthernet`, `vlan`, `range`.

Ranges need the full keyword and land in a distinct prompt:

```
Switch(config)# interface range HisgmiiEthernet 1-2
Switch(config-if-range)#
```

If `interface range si1-4` returns `Unknown command`, this is why — not a missing range feature.

### Config file omits defaults

Factory-default values are not serialized. A fresh switch shows no `interface vlan1` stanza even though it answers on its default address. Absence in `show running-config` does not mean unset — but it *does* mean a value you just entered didn't take, which is the diagnostic used below.

Addresses are normalized to CIDR on write: `ip address <mgmt-ip> <mask>` comes back as `ip address <mgmt-ip>/<prefix>`.

## Setting the management IP

```
configure
interface vlan 1
 ip address <mgmt-ip> <mask>
 exit
end
save
```

Inside `interface vlan 1` the only `ip` options are `address` and `dhcp`. Both dotted mask and `/prefix` are accepted. The SVI context also offers `name`, `dhcpd`, `ipv6`, and `shutdown`.

`no ip address` first is only needed if an address is already bound. If DHCP client is active, `no ip address dhcp`.

Verify with `show ip interface`:

```
IP Address         I/F        I/F Status Type    Status
                              admin/oper
------------------ ---------- ---------- ------- ------
<mgmt-ip>/24       VLAN 1     UP/UP      Static  Valid
```

`UP/DOWN` is normal when no member port has link. Note `show ip interface brief` is `Unknown command` — the bare form is the only one.

## Default gateway — the main trap

**`ip default-gateway <gateway>` exists in `ip ?` and is accepted silently, but does nothing.** It never appears in `show running-config`, never appears in `show ip route`, and off-subnet traffic fails. Its presence in the help output is exactly what makes it dangerous.

The diagnostic signature is specific:

```
Switch# ping <external-host>
ping: sendto: Network is unreachable
```

`sendto:` with "Network is unreachable" means the local IP stack refused to emit the packet — it never left the box. That is categorically different from a timeout (packet sent, no reply). A timeout points upstream; this points at a missing route.

**What actually works** — both commands, in this order:

```
configure
ip unicast-routing
ip route 0.0.0.0 0.0.0.0 <gateway>
end
save
```

The static route table isn't consulted until `ip unicast-routing` is enabled, which is why the route alone is insufficient. `ip route ?` accepts `A.B.C.D` or `A.B.C.D/M`. Serializes as `ip route 0.0.0.0/0 <gateway>` and appears as `S>`:

```
Codes: > - best, C - connected, S - static

S>  0.0.0.0/0 [1/1] via <gateway>, VLAN 1
C>  <subnet>/24 is directly connected, VLAN 1
```

Confirm with a ping to something off-subnet.

## Do not disable unicast-routing

`no ip unicast-routing` looks like the way to prevent inter-VLAN routing. It is not — it disables the switch's **entire IPv4 data path**. After running it, even pings to the directly-connected subnet fail:

```
Switch# ping <gateway>
4 packets transmitted, 0 packets received, 100% packet loss
```

The trap within the trap: `show ip route` still displays both the `C>` and `S>` entries while nothing forwards. Those entries are control-plane state that the disabled data path never consults. **The route table is not proof of reachability on this box** — always confirm with ping.

Recovery is `ip unicast-routing` again. Don't `save` while in the broken state; a prior good `save` plus `reboot` is the fallback.

## VLANs

`vlan ?` at config level accepts a VLAN list (`3,6-8`, range 1–4094), plus `mac-vlan` and `protocol-vlan` for MAC- and protocol-based assignment. Creating a VLAN drops you into `Switch(config-vlan)#` where `name` is set.

### Access ports

```
configure
vlan <vlan-id>
 name <name>
 exit
interface range HisgmiiEthernet <first>-<last>
 switchport mode access
 switchport access vlan <vlan-id>
 end
save
```

Create the VLAN **before** assigning ports. `switchport access vlan ?` takes `<1-4094>`.

Verify with `show vlan`:

```
  VID  |     VLAN Name    |        Untagged Ports        |        Tagged Ports          |  Type
-------+------------------+------------------------------+------------------------------+---------
     1 |          default |          si5-16,te1-4,lag1-8 |                          --- | Default
   100 |            guest |                        si1-4 |                          --- | Static
```

`show vlan ?` also offers `<VLAN-LIST>`, `static`, `dynamic`, `mac-vlan`, `protocol-vlan`. There is no `show vlan status`.

### Trunk ports

`switchport mode ?` → **`access`, `hybrid`, `trunk`, `tunnel`**. There is no `general` mode (that's a Cisco SB idiom and returns `Unknown command`).

```
interface TenGigabitEthernet 1
 switchport mode trunk
 switchport trunk allowed vlan add <vlan-id>
 switchport trunk native vlan <vlan-id>
```

**`switchport trunk allowed vlan` only accepts `add` and `remove`** — there is no `all`, `none`, `except`, or bare VLAN list. Build membership incrementally.

### Hybrid and QinQ ports

`switchport hybrid ?` → `acceptable-frame-type`, `allowed`, `ingress-filtering`, `pvid`. Use hybrid when a port needs mixed tagged and untagged membership with an explicit PVID.

`switchport mode tunnel` is 802.1Q tunnelling (QinQ) — provider-side encapsulation, not a VPN.

`switchport ?` full list: `access`, `default-vlan`, `forbidden`, `hybrid`, `mode`, `trunk`, `tunnel`, `vlan`. `switchport forbidden vlan` explicitly bars a VLAN from a port, which survives GVRP.

## Isolating a group of ports (VLAN as a separate virtual switch)

The correct isolation mechanism is **omitting the SVI**, not touching global routing.

A VLAN with no `interface vlan<vlan-id>` gives the switch no L3 presence in that subnet. It cannot route into or out of the segment, cannot be managed from it, and doesn't know the subnet exists — regardless of whether `ip unicast-routing` is enabled. Isolation comes from not building the door, not from disabling the floor.

Use the access-port sequence above, then check `show running-config` contains a `switchport access vlan <vlan-id>` stanza per port and — critically — **no `interface vlan<vlan-id>` block**. That absence is the isolation.

### Addressing the isolated segment

Nothing to configure on the switch. The segment's subnet lives entirely on the attached devices. Set them statically; leave their gateway blank unless something on that segment routes. If `no dhcpd` is in the config there is no address server on the segment.

Warn the user that common consumer-device factory defaults may collide if two unconfigured devices land on the segment.

State the consequence explicitly: the switch is unreachable from those ports. No web UI, no SSH, no ping. Adding `interface vlan<vlan-id>` with an address would restore management access and simultaneously destroy the isolation.

### What breaks isolation later

- The isolated VLAN tagged onto a trunk or uplink (`te1`–`te4`) — the segment reaches whatever is on the far end.
- A LAG picking up the VLAN; `lag1-8` default to VLAN 1.
- Spanning tree: a single MST instance means the new VLAN shares VLAN 1's tree. Harmless for isolated endpoints, relevant if a switch or loop lands on those ports.
- `management-vlan vlan <id>` moving the management VLAN. Confirm with `show management-vlan`, which reports `Management VLAN-ID : default(1)` out of the box.

## Isolating ports from each other — it is `protected`, not `switchport protected`

The VLAN approach isolates a *group* from the rest of the switch; members still talk to each other at L2. For port-to-port isolation **within** a group, the command is a bare interface-level keyword:

```
interface range HisgmiiEthernet <first>-<last>
 protected
```

`switchport protected` returns `Unknown command` — the `protected` keyword sits directly under the interface, not under `switchport`. `switchport isolate` and `switchport port-security` are likewise `Unknown command`; those belong to other vendors' firmware. Confirm with `no ?` at interface level, which lists `protected`.

There is no `show port-isolation` or `show switchport protected` ⚠️ — read the state back from `show running-config`.

## Apparent isolation leaks are usually not the switch

If traffic crosses between an isolated VLAN and the management network after a verified-correct config, suspect the physical layer before the config:

1. **A dual-homed device.** Something plugged into the isolated ports that also has Wi-Fi or a second NIC will bridge the subnets if IP forwarding is on. Invisible from the switch config. This is the most common cause.
2. **The wrong device connected.** A host elsewhere holding a secondary address in the isolated subnet — reached by the normal path, VLAN never involved.

Diagnose with `show mac address-table` and find which port learned the MAC. If it's on a port outside the isolated range, the device isn't on the isolated segment at all. Cross-check with `arp -a` on the pinging host, and `show arp` / `show users` on the switch (`show users` reveals the source address of your own SSH session, which is handy for confirming which path you arrived by). Note `show ip arp` is `Incomplete` — use `show arp`.

## Link aggregation

Config level:

- `lag load-balance` — hashing policy. `show lag` reports the current one (`src-dst-mac` by default) and the 8 groups.
- `lacp system-priority`

Interface level:

- `lag <1-79>` — join a group. The help range is 1–79 even though only 8 groups exist; stay within 1–8.
- `lacp port-priority`, `lacp timeout`

`interface LAG 1` gives a config-if context. Notably it exposes **`duplex`**, which physical ports do not.

## Physical port settings

| Command | Notes |
|---|---|
| `speed 1000` / `speed 2500` | **Only these two.** No `auto`, no `10`/`100` on 2.5G ports |
| `duplex` | `Unknown command` on physical ports; present on `LAG` |
| `flowcontrol auto\|on\|off` | |
| `description WORD<1-32>` | |
| `shutdown` / `no shutdown` | |
| `mtu` | `Unknown command` — jumbo frames are **global**: `jumbo-frame 9216` |
| `back-pressure`, `eee`, `rate-limit` | half-duplex backpressure, energy-efficient Ethernet, ingress rate limiting |

## Other features — verified entry points

Each of these exists; the sub-syntax below came from `?` one level down.

| Feature | Config level | Interface level |
|---|---|---|
| Mirroring | `mirror session` (4 sessions; `show mirror`) | — |
| Storm control | `storm-control ifg\|unit` | `storm-control broadcast\|unknown-multicast\|unknown-unicast\|action` |
| Port security | `port-security rate-limit` (CPU protection) | `port-security address-limit\|mac-address\|violation` |
| QoS | `qos map\|queue\|trust` | `qos cos\|remark\|trust` |
| Spanning tree | `spanning-tree` | `spanning-tree bpdu-filter\|bpdu-guard\|cost\|edge\|link-type\|mcheck\|mst\|port-priority` |
| LLDP | `lldp` | `lldp med\|rx\|tx\|tlv-select` |
| 802.1X | `dot1x`, `aaa`, `radius`, `tacacs`, `authentication` | `dot1x guest-vlan\|max-req\|port-control\|reauth\|timeout` |
| SNMP | `snmp community\|engineid\|group\|host\|trap\|user\|view` | — |
| IGMP | `ip igmp profile\|snooping` | `ip igmp` |
| DHCP | `ip dhcp relay\|snooping`, `dhcpd` (server) | `ip dhcp` |
| ACLs (data) | `ip acl`, `mac acl` | `ip acl`, `mac acl` |
| ACLs (management) | `management access-class\|access-list` | — |
| Sessions | `line console\|ssh\|telnet` | — |
| System identity | `system contact\|location\|name`, `hostname` | — |
| Ring protection | `erps` | `erps` (set as ring port) |
| Auto-VLAN | `voice-vlan`, `surveillance-vlan` | same |

Top level also has `cable-diag`, `fiber-transceiver` (SFP DDM), `cpu`, `memory`, `flash`, `history`, `privilege`, `tech-support` under `show ?` ⚠️ — useful for diagnostics, untested here.

## Backup and restore — `copy` does more than firmware

The previous version of this skill claimed there was no config-export path. **That was wrong.** `copy ?` accepts:

```
backup-config   running-config   startup-config   tech-support
flash://        tftp://
```

So a TFTP config backup is a first-class operation ⚠️ (syntax confirmed present, transfer not exercised here):

```
copy running-config tftp://<server>/<file>
```

`show backup-config` and `show startup-config` also exist, so you can diff saved state against running state without leaving the box. Terminal capture remains the zero-infrastructure fallback:

```
ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no \
    -o HostKeyAlgorithms=+ssh-rsa admin@<mgmt-ip> > backup.txt
```

Record `show version` alongside it. `restore-defaults` is the factory reset.

**Treat any config dump as a plaintext credential.** The `username "admin" secret encrypted <blob>` field is not meaningfully encrypted: the blob is base64, and decoding it yields an **unsalted MD5 of the password**. Verified — the factory default decodes to `21232f297a57a5a743894a0e4a801fc3`, which is exactly `md5("admin")`. Any rainbow table reverses it instantly. So:

- Never paste a `show running-config` into a ticket, chat, or repo without stripping that line.
- Two switches with the same password produce the same blob, so the hash also leaks password reuse across a fleet.
- Backups sent over TFTP carry it in clear text over the wire.

## Firmware

Published per-model on the **Chinese** site at `www.sirivision.com/sr-<model>固件/`. The English site carries almost nothing, and neither publishes a CLI manual. Many models have no indexed firmware page; ask support@sirivision.com with the model and `show version` output.

- Filenames are date-stamped (`vmlinux-sirivision-ST3808F-250423CN`), not semantically versioned, so you cannot tell whether a file is newer than an installed v3.5.0.10.
- The `CN` suffix means Chinese-language builds.
- Sibling models have SPI-programmer recovery firmware circulating on enthusiast forums, which implies people have bricked these and recovered in hardware.

Given thin recovery options, don't recommend flashing without a specific bug or CVE motivating it.

## A second, unrelated Sirivision dialect ⚠️

Some Sirivision-branded units run a completely different stack. If the prompt shows `SWITCH(config-if)#`, ports are `GigabitEthernet0/1`, and `show mac-address-table` works hyphenated, **none of the above applies**. That family uses `configure terminal`, `write`, `reload`, `copy default-config startup-config`, `Port-Channel1`, `switchport isolate`, `mtu <64-10240>`, `ssh-server enable`, `upgrade tftp tftp://<server>/<file>`, and has a `SWITCH>` user-EXEC mode reached before `enable`.

This comes from a widely-mirrored Chinese OEM manual (V5.11.0) that surfaces in Sirivision searches; it **could not be confirmed as Sirivision's own publication**. Treat it as a lead for probing, never as authority. The save command alone tells you which family you're on.

## Probing safely

`?` is the whole methodology here. Interactively it is safe — help prints, the partial command stays in the line buffer, clear it with backspace or Ctrl-C.

**Scripted, `?` is not safe if you append a newline.** The `?` is consumed by the help system and *not* added to the buffer, so a script sending `shutdown ?\n` prints the help and then submits `shutdown`, taking the port down. Safe pattern:

1. Send `<partial text>?` with **no newline**.
2. Read the help output.
3. Erase the redisplayed buffer with backspaces (`\b` × len + margin), then Ctrl-U.
4. Send a bare newline to land on a clean prompt.

`scripts/probe.py` implements this. It drives the system `ssh` binary through a stdlib pty (no third-party imports, so PEP-668/pip restrictions don't apply and legacy `ssh-rsa` works), handles the two-stage login, **aborts if it doesn't reach a `Switch#` prompt**, then walks `?` at every level and runs read-only `show` commands into `~/sirivision_probe_output.txt` (home, never the skill folder — the dump carries the password hash, neighbour names and your source IP). It sends no configuration command and never sends `save`.

```
python3 scripts/probe.py <host> [user] [password]
```

## Working method

1. **Identify the unit and dialect** — `show info` for model and firmware (compare with Provenance); the save command (`save` vs `write`) tells you the dialect.
2. **Confirm you have a `Switch#` prompt** before sending anything. Two-stage login catches scripts and humans alike.
3. **Back up** `show running-config` before the first change.
4. `?` at each level before committing — especially `switchport ?`, `ip ?`, `interface ?`.
5. Treat `Incomplete command` as confirmation the keyword exists; only `Unknown command` means absent.
6. Prefer the form the box already uses. Read `show running-config` and match its idiom — but remember it prints `si1` and only accepts `HisgmiiEthernet 1`.
7. **Verify functionally, not from config or route tables.** Ping is the only proof. This box will show you correct-looking state for a data path that is dead.
8. `save` after each working change — several changes without saving means a power cycle undoes all of them.
9. Reboot-test before considering the job done.
10. When you learn something new from `?` on real hardware, record it here with the model and firmware it was verified on.
