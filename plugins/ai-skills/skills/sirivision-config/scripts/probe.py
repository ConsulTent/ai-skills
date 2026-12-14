#!/usr/bin/env python3
"""
Sirivision switch CLI prober - READ ONLY.

Drives the SYSTEM ssh client through a stdlib pty. No paramiko, no pip,
no third-party imports at all - so PEP-668 / externally-managed-environment
is irrelevant, and the legacy ssh-rsa host key works because OpenSSH is
doing the negotiation, not a Python library.

Captures:
  * `show ...` output (read-only)
  * context-sensitive help (`?`) at every CLI level

SAFETY
------
Never sends a configuration command. Never sends `save`.
Help probes are written as "<partial text>?" WITHOUT a newline, so the
partial command is never submitted; the redisplayed line buffer is then
erased with backspaces. It enters `configure` / `interface` contexts
(which change nothing by themselves) purely so `?` can be asked there,
then leaves with `end`.

Usage:
    python3 probe.py <host> [user] [password]

<host> is required. user/password default to admin/admin.
"""

import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import fcntl
import time

if len(sys.argv) < 2:
    sys.exit("usage: python3 probe.py <host> [user] [password]")
HOST = sys.argv[1]
USER = sys.argv[2] if len(sys.argv) > 2 else "admin"
PASS = sys.argv[3] if len(sys.argv) > 3 else "admin"

# Home, not the script dir: the dump holds the password hash, LLDP neighbour
# names and your SSH source IP, and the script dir may be inside a git repo.
OUT = os.path.expanduser("~/sirivision_probe_output.txt")

SSH_CMD = [
    "ssh",
    "-o", "PreferredAuthentications=password",
    "-o", "PubkeyAuthentication=no",
    "-o", "HostKeyAlgorithms=+ssh-rsa",
    "-o", "StrictHostKeyChecking=no",
    "-o", "UserKnownHostsFile=/dev/null",
    "-o", "GlobalKnownHostsFile=/dev/null",
    "-o", "LogLevel=ERROR",
    "-o", "ConnectTimeout=15",
    "-o", "NumberOfPasswordPrompts=1",
    "%s@%s" % (USER, HOST),
]

# Fallbacks appended one at a time if the handshake still fails.
FALLBACKS = [
    ["-o", "KexAlgorithms=+diffie-hellman-group14-sha1"],
    ["-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
     "-o", "Ciphers=+aes128-cbc"],
    ["-o", "KexAlgorithms=+diffie-hellman-group1-sha1",
     "-o", "Ciphers=+aes128-cbc,3des-cbc",
     "-o", "MACs=+hmac-sha1",
     "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
     "-o", "HostkeyAlgorithms=+ssh-rsa"],
]

PW_RE = re.compile(r"(assword:|assword for|'s password:)")
# In-band CLI login, which this firmware presents AFTER ssh auth succeeds.
ENTER_RE = re.compile(r"[Pp]ress\s*<?\s*Enter\s*>?", re.I)
USER_RE = re.compile(r"(?:^|\n)\s*[Uu]ser\s?[Nn]ame\s*:\s*$")
CLIPW_RE = re.compile(r"(?:^|\n)\s*[Pp]assword\s*:\s*$")
AUTHFAIL_RE = re.compile(r"Authentication Failed|Login incorrect|Access denied",
                         re.I)
PRIV_RE = re.compile(r"(?:^|\n)\s*[\w.\-]+\s*#\s*$")
USEREXEC_RE = re.compile(r"(?:^|\n)\s*[\w.\-]+\s*>\s*$")
MORE_RE = re.compile(r"(--\s?more\s?--|<space>|Press any key|\bMore:)", re.I)
FAIL_RE = re.compile(
    r"(no matching|Unable to negotiate|Connection refused|"
    r"Connection timed out|No route to host|Permission denied|"
    r"Host key verification failed|no acceptable)", re.I)


class Pty:
    """A child process attached to a pseudo-terminal."""

    def __init__(self, argv, rows=1000, cols=200):
        self.master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ,
                    struct.pack("HHHH", rows, cols, 0, 0))
        self.proc = subprocess.Popen(
            argv, stdin=slave, stdout=slave, stderr=slave,
            preexec_fn=os.setsid, close_fds=True,
            env=dict(os.environ, TERM="vt100"),
        )
        os.close(slave)

    def write(self, data):
        os.write(self.master, data.encode("utf-8", "replace"))

    def read(self, idle=0.45, hard_timeout=30.0, answer_pager=True):
        buf = ""
        last = time.time()
        start = time.time()
        while True:
            r, _, _ = select.select([self.master], [], [], 0.05)
            if r:
                try:
                    chunk = os.read(self.master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk.decode("utf-8", "replace")
                last = time.time()
                if answer_pager and MORE_RE.search(buf[-200:]):
                    self.write(" ")
            else:
                if time.time() - last > idle:
                    break
                if time.time() - start > hard_timeout:
                    buf += "\n[[probe: hard timeout]]\n"
                    break
        return buf

    def alive(self):
        return self.proc.poll() is None

    def close(self):
        try:
            self.write("\nend\nexit\n")
            time.sleep(0.6)
        except Exception:
            pass
        try:
            os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
        except Exception:
            pass
        try:
            os.close(self.master)
        except Exception:
            pass


def clean(s):
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", s)
    s = re.sub(r"\x1b\][^\x07]*\x07", "", s)
    s = re.sub(r"\x1b[=>]", "", s)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def connect():
    """Try the base ssh flags, then progressively older algorithm sets."""
    from shutil import which
    if which("ssh") is None:
        print("No 'ssh' binary found. Install it:  sudo apt install -y "
              "openssh-client")
        return None, None

    attempts = [SSH_CMD] + [SSH_CMD[:-1] + extra + [SSH_CMD[-1]]
                            for extra in FALLBACKS]
    for i, argv in enumerate(attempts):
        label = "base" if i == 0 else "fallback %d" % i
        print("  ssh attempt (%s)..." % label)
        t = Pty(argv)
        out = t.read(idle=1.2, hard_timeout=25.0, answer_pager=False)

        if PW_RE.search(out):
            t.write(PASS + "\n")
            out += t.read(idle=1.5, hard_timeout=25.0, answer_pager=False)

        if FAIL_RE.search(out) or not t.alive():
            print("    failed: %s" % clean(out).replace("\n", " | ")[:220])
            t.close()
            continue

        print("    connected.")
        return t, out

    return None, None


def login(t):
    """
    Drive the in-band CLI login that this firmware presents after ssh auth:
        Welcome banner -> "Press <Enter> to continue..." -> Username: -> Password:
    Returns (ok, prompt, transcript).
    """
    transcript = ""
    user_prompts = 0
    pw_prompts = 0
    idle_rounds = 0
    deadline = time.time() + 75

    while time.time() < deadline:
        out = t.read(idle=0.8, hard_timeout=12.0, answer_pager=False)
        transcript += out
        tail = clean(out)
        if not tail:
            idle_rounds += 1
            if idle_rounds > 6:
                break
            t.write("\n")
            continue
        idle_rounds = 0

        if AUTHFAIL_RE.search(tail):
            print("    in-band login rejected")
            if user_prompts >= 3:
                return False, None, transcript

        if PRIV_RE.search(tail):
            prompt = tail.split("\n")[-1].strip()
            print("    logged in, privileged prompt: %s" % prompt)
            return True, prompt, transcript

        if USEREXEC_RE.search(tail):
            prompt = tail.split("\n")[-1].strip()
            print("    user-EXEC prompt (%s), trying 'enable'..." % prompt)
            t.write("enable\n")
            nxt = t.read(idle=0.8, hard_timeout=12.0, answer_pager=False)
            transcript += nxt
            if CLIPW_RE.search(clean(nxt)):
                t.write(PASS + "\n")
                nxt2 = t.read(idle=0.8, hard_timeout=12.0, answer_pager=False)
                transcript += nxt2
                nxt = nxt2
            tail2 = clean(nxt)
            if PRIV_RE.search(tail2):
                prompt = tail2.split("\n")[-1].strip()
                print("    privileged prompt: %s" % prompt)
                return True, prompt, transcript
            # stay in user EXEC; still worth probing
            print("    'enable' did not elevate - continuing in user EXEC")
            return True, prompt, transcript

        if USER_RE.search(tail):
            user_prompts += 1
            if user_prompts > 3:
                return False, None, transcript
            t.write(USER + "\n")
            continue

        if CLIPW_RE.search(tail):
            pw_prompts += 1
            if pw_prompts > 3:
                return False, None, transcript
            t.write(PASS + "\n")
            continue

        if ENTER_RE.search(tail):
            t.write("\n")
            continue

        # Unrecognised - nudge with a newline and look again.
        t.write("\n")

    return False, None, transcript


TOP_SHOW = [
    "show info", "show version", "show system", "show clock", "show running-config",
    "show vlan", "show vlan status", "show ip interface",
    "show ip interface brief", "show ip route", "show ip arp", "show arp",
    "show mac address-table", "show interface", "show interface status",
    "show interface counters", "show lldp neighbor", "show lldp neighbors",
    "show spanning-tree", "show spanning-tree active", "show lacp",
    "show lag", "show port-security", "show snmp", "show qos",
    "show storm-control", "show mirror", "show dhcp", "show dhcpd",
    "show logging", "show users", "show username", "show line", "show aaa",
    "show dot1x", "show erps", "show gvrp", "show ip igmp snooping",
    "show mvr", "show sntp", "show udld", "show voice-vlan",
    "show surveillance-vlan", "show management", "show management-vlan",
    "show jumbo-frame", "show dos", "show rmon", "show radius",
    "show tacacs", "show ip ssh", "show ip telnet", "show ip http",
    "show ip https", "show ip name-server", "show ip domain",
    "show ip source", "show ip acl", "show ipv6", "show mac",
    "show access-list", "show port-isolation", "show switchport protected",
]

TOP_HELP = [
    "", "show ", "show ip ", "show interface ", "show mac ", "show vlan ",
    "show spanning-tree ", "show lldp ", "show qos ", "show snmp ",
    "show port-security ", "show storm-control ", "show system ", "show lag ",
    "show lacp ", "show erps ", "show mvr ", "show dot1x ", "show aaa ",
    "show logging ", "show management ", "show dhcp ", "show ip igmp ",
    "show ip dhcp ", "clear ", "copy ", "debug ", "delete ", "no ", "ping ",
    "renew ", "terminal ", "traceroute ", "ssl ", "udld ", "disable ",
]

CONFIG_HELP = [
    "", "interface ", "interface range ", "vlan ", "ip ", "ip route ",
    "ip igmp ", "ip dhcp ", "ip acl ", "ip http ", "ip https ", "ip ssh ",
    "ip telnet ", "ip name-server ", "ip source ", "ip arp ", "ipv6 ",
    "lldp ", "spanning-tree ", "lag ", "lacp ", "port-security ", "qos ",
    "snmp ", "storm-control ", "mirror ", "line ", "logging ", "username ",
    "management ", "management-vlan ", "system ", "mac ", "arp ", "dhcp ",
    "dhcpd ", "dos ", "dot1x ", "erps ", "gvrp ", "jumbo-frame ", "mvr ",
    "sntp ", "clock ", "voice-vlan ", "surveillance-vlan ", "aaa ",
    "authentication ", "radius ", "tacacs ", "rmon ", "hostname ",
    "errdisable ", "udld ", "enable ", "no ", "do ",
]

IFACE_HELP = [
    "", "switchport ", "switchport mode ", "switchport access ",
    "switchport access vlan ", "switchport trunk ",
    "switchport trunk allowed ", "switchport trunk allowed vlan ",
    "switchport trunk native ", "switchport hybrid ", "switchport general ",
    "switchport forbidden ", "switchport protected ", "switchport isolate ",
    "switchport port-security ", "speed ", "duplex ", "flowcontrol ", "mtu ",
    "description ", "lldp ", "spanning-tree ", "qos ", "storm-control ",
    "port-security ", "lacp ", "lag ", "mirror ", "dot1x ", "mac ", "ip ",
    "no ", "no switchport ",
]

VLANIF_HELP = ["", "ip ", "ip address ", "ipv6 ", "no "]
VLAN_HELP = ["", "name ", "no "]


class Probe:
    def __init__(self, t, fh):
        self.t = t
        self.fh = fh

    def log(self, header, body):
        self.fh.write("\n" + "=" * 72 + "\n" + header + "\n" + "-" * 72 + "\n")
        self.fh.write(clean(body) + "\n")
        self.fh.flush()
        print("  " + header)

    def cmd(self, text, idle=0.6, hard=45.0):
        self.t.write(text + "\n")
        out = self.t.read(idle=idle, hard_timeout=hard)
        self.log("CMD: " + text, out)
        return out

    def nav(self, text, idle=0.5):
        self.t.write(text + "\n")
        out = self.t.read(idle=idle, hard_timeout=20.0)
        self.log("NAV: " + text, out)
        return out

    def help(self, text, idle=0.6):
        """Send '<text>?' with NO newline, then erase the line buffer."""
        self.t.write(text + "?")
        out = self.t.read(idle=idle, hard_timeout=25.0)
        self.t.write("\b" * (len(text) + 12))
        time.sleep(0.12)
        self.t.write("\x15")          # ctrl-U kill-line, ignored if unsupported
        time.sleep(0.12)
        self.t.write("\n")
        self.t.read(idle=0.3, hard_timeout=10.0)
        self.log("HELP: " + text + "?", out)
        return out


def main():
    print("Connecting to %s as %s ..." % (HOST, USER))
    t, banner = connect()
    if t is None:
        print("\nAll ssh attempts failed. Verify from this same shell:")
        print("  ssh -o PreferredAuthentications=password "
              "-o PubkeyAuthentication=no -oHostKeyAlgorithms=+ssh-rsa "
              "%s@%s" % (USER, HOST))
        sys.exit(1)

    print("Handling in-band CLI login...")
    ok, prompt, transcript = login(t)

    fh = open(OUT, "w", encoding="utf-8")
    fh.write("Sirivision switch probe - READ ONLY\n")
    fh.write("generated: %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    fh.write("=" * 72 + "\nLOGIN BANNER + IN-BAND LOGIN TRANSCRIPT\n"
             + "-" * 72 + "\n")
    fh.write(clean(banner + transcript) + "\n")
    fh.write("\nresolved prompt: %s\n" % (prompt or "(none)"))

    if not ok:
        fh.write("\n*** LOGIN FAILED - aborting before probing. ***\n")
        fh.close()
        t.close()
        print("\nIn-band CLI login failed. Nothing was probed.")
        print("Transcript written to: %s" % OUT)
        print("Check the username/password you passed on the command line.")
        sys.exit(1)

    p = Probe(t, fh)

    print("\n== pager off (session-local) ==")
    for c in ("terminal length 0", "terminal width 0", "terminal datadump"):
        p.cmd(c, idle=0.4, hard=10.0)

    print("\n== top-level help ==")
    for c in TOP_HELP:
        p.help(c)

    print("\n== top-level show ==")
    for c in TOP_SHOW:
        p.cmd(c)

    print("\n== config-level help ==")
    p.nav("configure")
    for c in CONFIG_HELP:
        p.help(c)

    print("\n== 2.5G interface help ==")
    p.nav("interface HisgmiiEthernet 1")
    for c in IFACE_HELP:
        p.help(c)
    p.nav("exit")

    print("\n== 10G interface help ==")
    p.nav("interface TenGigabitEthernet 1")
    for c in IFACE_HELP:
        p.help(c)
    p.nav("exit")

    print("\n== interface range ==")
    p.help("interface range ")
    p.nav("interface range HisgmiiEthernet 1-2")
    p.help("")
    p.nav("exit")

    print("\n== LAG ==")
    p.nav("interface LAG 1")
    p.help("")
    p.help("switchport ")
    p.nav("exit")

    print("\n== SVI ==")
    p.nav("interface vlan 1")
    for c in VLANIF_HELP:
        p.help(c)
    p.nav("exit")

    print("\n== vlan context ==")
    p.nav("vlan 1")
    for c in VLAN_HELP:
        p.help(c)
    p.nav("exit")

    print("\n== line context ==")
    p.help("line ")
    p.nav("end")

    print("\n== final state (nothing changed, nothing saved) ==")
    p.cmd("show running-config")

    fh.write("\n" + "=" * 72 + "\nEND OF PROBE - no configuration was "
             "changed, no 'save' was issued.\n")
    fh.close()
    t.close()
    print("\nDone. Output written to:\n  %s" % OUT)


if __name__ == "__main__":
    main()
