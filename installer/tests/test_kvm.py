"""kvm.py: the Vault's guard, the verdicts on libvirt's read-backs, the guard rule's reader."""

from __future__ import annotations

import unittest

from symbiont_install import kvm

DUMPED_VAULT = """<network>
  <name>symbiont-vault-net</name>
  <uuid>00000000-0000-0000-0000-000000000000</uuid>
  <bridge name='virbr1' stp='on' delay='0'/>
  <mac address='00:00:5e:00:53:00'/>
  <dns enable='no'/>
  <ip address='{gw}' netmask='255.255.255.0'>
    <dhcp>
      <host mac='52:54:00:00:01:01' name='vault' ip='{addr}'/>
    </dhcp>
  </ip>
</network>
"""


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.vault = kvm.vm("vault")
        self.text = DUMPED_VAULT.format(gw=self.vault.gateway, addr=self.vault.address)

    def test_a_dumped_vault_network_passes(self) -> None:
        kvm.refuse_forward(self.text)
        self.assertTrue(all(kvm.network_verdicts(self.text, self.vault).values()))

    def test_a_forward_element_anywhere_is_refused(self) -> None:
        for forward in (
            "<forward mode='nat'/>",
            "<forward mode='route'/>",
            "<forward/>",
            "<forward mode='nat'><nat><port start='1024' end='65535'/></nat></forward>",
        ):
            with self.subTest(forward=forward):
                text = self.text.replace("<dns", f"{forward}\n  <dns")
                with self.assertRaises(kvm.GuardError):
                    kvm.refuse_forward(text)
                self.assertFalse(kvm.network_verdicts(text, self.vault)["no_forward_element"])
        nested = self.text.replace("<host", "<forward/><host")
        with self.assertRaises(kvm.GuardError):
            kvm.refuse_forward(nested)

    def test_not_a_network_or_not_xml_is_refused(self) -> None:
        with self.assertRaises(kvm.GuardError):
            kvm.refuse_forward("<domain/>")
        with self.assertRaises(kvm.GuardError):
            kvm.refuse_forward("<network>")

    def test_each_verdict_fails_alone(self) -> None:
        changes = {
            "name": ("symbiont-vault-net", "other-net"),
            "bridge": ("virbr1", "virbr9"),
            "gateway": (f"address='{self.vault.gateway}'", "address='192.0.2.1'"),
            "reservation_matches": ("52:54:00:00:01:01", "00:00:5e:00:53:09"),
            "dns_off": ("<dns enable='no'/>", ""),
            "no_range": ("</dhcp>", "<range start='192.0.2.10' end='192.0.2.20'/></dhcp>"),
        }
        for verdict, (old, new) in changes.items():
            with self.subTest(verdict=verdict):
                verdicts = kvm.network_verdicts(self.text.replace(old, new), self.vault)
                self.assertEqual(sorted(k for k, ok in verdicts.items() if not ok), [verdict])
        two = self.text.replace("</dhcp>", "<host mac='00:00:5e:00:53:02' ip='x'/></dhcp>")
        self.assertFalse(kvm.network_verdicts(two, self.vault)["one_reservation"])

    def test_the_studio_wants_nat(self) -> None:
        studio = kvm.vm("studio")
        text = kvm.render_network(studio)
        self.assertTrue(kvm.network_verdicts(text, studio)["forward_nat"])
        routed = text.replace("mode='nat'", "mode='route'")
        self.assertFalse(kvm.network_verdicts(routed, studio)["forward_nat"])

    def test_net_info(self) -> None:
        info = kvm.parse_net_info(
            "Name:           x\nUUID:           0\nActive:         yes\n"
            "Persistent:     yes\nAutostart:      no\nBridge:         virbr1\n"
        )
        self.assertEqual(
            (info["active"], info["persistent"], info["autostart"], info["bridge"]),
            ("yes", "yes", "no", "virbr1"),
        )


class GuardRuleTest(unittest.TestCase):
    LISTING = (
        "table inet symbiont {\n\tchain input {\n"
        "\t\ttype filter hook input priority filter; policy drop;\n"
        '\t\t{guard}\n\t\tiifname "virbr1" jump from_vault\n\t}}\n}}\n'
    )

    def listing(self, guard: str) -> str:
        return self.LISTING.replace("{guard}", guard).replace("}}", "}")

    def test_counted_and_stateless_listings(self) -> None:
        m = kvm.vms()
        guard = 'iifname != { "lo", "virbr1", "virbr2" } tcp dport { 8081, 8082, 8083 } counter'
        self.assertEqual(kvm.guard_rule(self.listing(f"{guard} packets 7 bytes 420 drop"), m), 7)
        self.assertEqual(kvm.guard_rule(self.listing(f"{guard} drop"), m), 0)

    def test_a_guard_that_is_not_first_or_names_other_things_is_none(self) -> None:
        m = kvm.vms()
        good = 'iifname != { "lo", "virbr1", "virbr2" } tcp dport { 8081, 8082, 8083 } counter drop'
        self.assertIsNone(kvm.guard_rule(self.listing("ct state established,related accept"), m))
        self.assertIsNone(kvm.guard_rule(self.listing(good.replace(', "virbr2"', "")), m))
        self.assertIsNone(kvm.guard_rule(self.listing(good.replace(", 8083", "")), m))
        self.assertIsNone(kvm.guard_rule(self.listing(good.replace('"lo", ', '"lan0", "lo", ')), m))
        self.assertIsNone(kvm.guard_rule("", m))


if __name__ == "__main__":
    unittest.main()
