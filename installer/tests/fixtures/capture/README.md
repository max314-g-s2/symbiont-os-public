# Synthetic inputs for the capture script's tests

Inputs for `installer/tests/test_capture_reference_build.py`, which tests
`scripts/capture_reference_build.py` (T01). Every file here was written by hand from knowledge of
the tool's output format; none was captured from a machine.

- Credential-shaped values are the placeholder `example-not-a-secret` or another low-entropy
  string. PEM blocks, JWTs and `sk-` keys are assembled at run time in the test, so no key-shaped
  literal is committed.
- MAC addresses use the RFC 7042 documentation range (`00:00:5e:00:53:xx`), IPv4 addresses
  192.0.2.0/24 (RFC 5737); names are generic (`vm-a`, `vm-b`, `isolated`, `natnet`).

| File | Stands for |
|------|------------|
| `virsh_list_names.txt` | `virsh list --all --name` |
| `virsh_net_list_names.txt` | `virsh net-list --all --name` |
| `virsh_net_isolated.xml`, `virsh_net_natnet.xml` | `virsh net-dumpxml` of a network without and with a forward element |
| `virsh_domiflist_vm_a.txt`, `virsh_domiflist_vm_b.txt` | `virsh domiflist` of two domains |
| `virsh_leases_isolated.txt`, `virsh_leases_natnet.txt` | `virsh net-dhcp-leases` |
| `docker_ps.jsonl` | `docker ps --format '{{json .}}'` |
| `docker_inspect_host.json`, `docker_inspect_vm.json` | `docker inspect` of an engine container and of an Open WebUI stack |
| `compose.env`, `compose.yml`, `searxng_settings.yml`, `htpasswd.txt` | configuration with credential-shaped fields |
| `ssh_verbose_stderr.txt` | the stderr of `ssh -v` through a jump host |
