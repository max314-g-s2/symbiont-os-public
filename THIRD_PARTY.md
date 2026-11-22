# Third-party components

SymbiontOS code is Apache-2.0 ([LICENSE](LICENSE)). SymbiontOS does not bundle or redistribute
the components below: the user installs Ubuntu Server from the official ISO, and the installer
fetches every other component from its upstream source (the Ubuntu archive, the upstream release
page, the upstream container registry or Hugging Face) onto the user's own box. Each container
image also carries the notices of its own base layers.

Versions are pinned in the installer (container images by digest, release binaries and models by
sha256) and listed in the install report. Entries marked *verify* are checked against the exact
pinned artifact before v0.1.0: in S2 for the engine and models, in S6 for the Library and VM
stacks.

## Open WebUI: license and branding

Open WebUI (<https://github.com/open-webui/open-webui>) is distributed under the **Open WebUI
License** since v0.6.6 (2025-04-19). Releases up to and including v0.6.5 are BSD-3-Clause, and code
from that period keeps those terms (upstream `LICENSE_HISTORY`). Upstream's own documentation
(<https://docs.openwebui.com/license>) states that the current license is not OSI-approved.

The license keeps the three BSD-3-Clause conditions (retain the notice in source, reproduce it with
binaries, no endorsement using the authors' names) and adds a branding clause. As a material
condition of the license, licensees may not alter, remove, obscure or replace any "Open WebUI"
branding in any deployment or distribution. Branding includes the name, the logo and any visual,
textual or symbolic identifiers of the software and its interfaces. The clause has exactly three
exceptions:

1. a deployment or distribution with no more than 50 end users (individual natural persons with
   direct access) in any rolling 30-day period;
2. specific prior written permission from the copyright holder (upstream's documentation says
   this is granted only to substantive contributors, case by case);
3. a duly executed enterprise license that expressly permits the modification.

Any other alteration of the branding is a material breach of the license.

How SymbiontOS complies (Plan decision D5):

- Vault and Studio run the upstream `ghcr.io/open-webui/open-webui` image unmodified, pinned by
  digest at or above 0.12.3. No Dockerfile patches the name, logo, favicons or any other
  identifier.
- `WEBUI_NAME` is the only branding setting used, set to the instance name. Upstream keeps its own
  name next to a custom name (the reference build showed "Name (Open WebUI)"; re-checked
  against the pinned version in S6).
- No co-branding is added to Open WebUI's interface. The SymbiontOS logo appears only in the
  Symbiont Console and the Symbiont Companion.
- SymbiontOS does not rely on the 50-user exception. That exception covers a single deployment;
  it does not permit distributing a setup that removes the branding.

## Host operating system and services (Ubuntu archive)

| Component | License | URL | Use |
|-----------|---------|-----|-----|
| Ubuntu Server 24.04.5 LTS | various (mostly GPL, LGPL, BSD, MIT) | <https://ubuntu.com/download/server> | host OS, installed by the user from the official ISO |
| Linux kernel (HWE) | GPL-2.0-only | <https://kernel.org> | host kernel, KVM |
| systemd (networkd, cryptenroll, sandboxing) | LGPL-2.1-or-later | <https://systemd.io> | services, network, optional TPM unlock |
| netplan | GPL-3.0 | <https://netplan.io> | network configuration |
| dnsmasq | GPL-2.0-only or GPL-3.0-only | <https://thekelleys.org.uk/dnsmasq/doc.html> | DHCP and DNS on the LAN |
| Unbound | BSD-3-Clause | <https://nlnetlabs.nl/projects/unbound/about/> | recursive resolver with query logging |
| nftables | GPL-2.0 | <https://netfilter.org/projects/nftables/> | firewall, NAT, engine uid rules |
| cryptsetup | GPL-2.0-or-later | <https://gitlab.com/cryptsetup/cryptsetup> | LUKS root encryption (chosen in the Ubuntu installer) |
| wpa_supplicant (`wpasupplicant`) | BSD-3-Clause | <https://w1.fi/wpa_supplicant/> | Wi-Fi as the only uplink (D40), driven by netplan |
| Dropbear SSH (`dropbear-initramfs`) | MIT-style (Dropbear license) | <https://matt.ucc.asn.au/dropbear/dropbear.html> | remote unlock at boot |
| OpenSSH | BSD-style | <https://www.openssh.com> | Companion access to the box |
| AppArmor | GPL-2.0 (libapparmor LGPL-2.1) | <https://apparmor.net> | confinement |
| tcpdump / libpcap | BSD-3-Clause | <https://www.tcpdump.org> | packet capture |
| USBGuard | GPL-2.0-or-later | <https://usbguard.github.io> | USB device policy |
| Linux audit userspace (auditd) | GPL-2.0-or-later (libraries LGPL-2.1-or-later) | <https://github.com/linux-audit/audit-userspace> | audit rules |
| smartmontools | GPL-2.0-or-later | <https://www.smartmontools.org> | NVMe tamper baseline |
| GnuPG | GPL-3.0-or-later | <https://gnupg.org> | log sealing (or age, BSD-3-Clause, decided in S10) |
| Python 3 | PSF-2.0 | <https://www.python.org> | installer, Console, verification |
| pciutils (`lspci`) | GPL-2.0-or-later | <https://mj.ucw.cz/sw/pciutils/> | hardware detection |
| util-linux (`lsblk`) | GPL-2.0-or-later (mixed) | <https://github.com/util-linux/util-linux> | hardware detection |
| procps-ng (`free`) | GPL-2.0-or-later | <https://gitlab.com/procps-ng/procps> | hardware detection |
| LVM2 (`vgs`) | GPL-2.0 / LGPL-2.1 | <https://sourceware.org/lvm2/> | disk space detection |
| ethtool | GPL-2.0 | <https://www.kernel.org/pub/software/network/ethtool/> | port LED identification in the wizard: not used in v0.1 (D55) |

## Engine and GPU stack

| Component | License | URL | Use |
|-----------|---------|-----|-----|
| llama.cpp (`llama-server`) | MIT | <https://github.com/ggml-org/llama.cpp> | `symbiont-llm` engine; official release binary per backend, checksum-verified |
| GNU OpenMP runtime (`libgomp1`) | GPL-3.0-or-later with the GCC Runtime Library Exception | <https://gcc.gnu.org/onlinedocs/libgomp/> | needed by both pinned llama.cpp archives (D52); installed by phase 04 from the Ubuntu archive |
| Mesa (`mesa-vulkan-drivers`) | MIT (some parts under other permissive licenses) | <https://mesa3d.org> | Vulkan driver (default backend, D3) |
| Vulkan loader | Apache-2.0 | <https://github.com/KhronosGroup/Vulkan-Loader> | Vulkan runtime |
| Vulkan-Tools (`vulkaninfo`) | Apache-2.0 | <https://github.com/KhronosGroup/Vulkan-Tools> | GPU detection |
| Intel compute runtime | MIT | <https://github.com/intel/compute-runtime> | SYCL backend only, which v0.1 does not offer (D50); Intel's oneAPI runtime libraries needed by a SYCL build are under Intel's own licenses (read in T02: `docs/benchmarks/2026-11-k9.md`, table "Downloads") |
| NVIDIA open GPU kernel modules | MIT / GPL-2.0 (dual) | <https://github.com/NVIDIA/open-gpu-kernel-modules> | NVIDIA hosts only, installed with `ubuntu-drivers` |
| NVIDIA user-space driver and CUDA runtime | NVIDIA proprietary licenses | <https://www.nvidia.com/drivers> | NVIDIA hosts only, installed from Ubuntu's or NVIDIA's packages; never redistributed by SymbiontOS |

## Virtualisation

| Component | License | URL | Use |
|-----------|---------|-----|-----|
| QEMU / KVM | GPL-2.0 | <https://www.qemu.org> | Vault and Studio VMs |
| libvirt | LGPL-2.1-or-later | <https://libvirt.org> | VM and network management |
| guestfs-tools (`virt-customize`, `virt-cat`) | GPL-2.0-or-later | <https://libguestfs.org> | VM base image preparation (phase 06) |
| libguestfs (`libguestfs0t64`) | LGPL-2.1-or-later | <https://libguestfs.org> | the appliance under `virt-customize` |
| supermin | GPL-2.0-or-later | <https://github.com/libguestfs/supermin> | builds the libguestfs appliance from the host's packages |
| ISC DHCP client (`isc-dhcp-client`) | MPL-2.0 | <https://www.isc.org/dhcp/> | the libguestfs appliance's address during the base image's passes (phase 06) |
| libxml2 (`xmllint`) | MIT | <https://gitlab.gnome.org/GNOME/libxml2> | the libvirt XML checked by `virt-xml-validate` on the box and in the tests |
| SeaBIOS | LGPL-3.0-only | <https://www.seabios.org> | the VMs' firmware (comes with `qemu-system-x86`) |
| iPXE ROMs (`ipxe-qemu`) | GPL-2.0-or-later | <https://ipxe.org> | the virtio NIC's option ROM (comes with `qemu-system-x86`) |
| iptables (nf_tables variant) | GPL-2.0-or-later | <https://netfilter.org/projects/iptables/> | libvirt's own firewall rules for its networks |
| cloud-init | Apache-2.0 or GPL-3.0 (dual) | <https://cloud-init.io> | VM first-boot configuration |
| Ubuntu 24.04 (Noble) cloud image | various (Ubuntu) | <https://cloud-images.ubuntu.com> | VM base image |
| Docker Engine (`docker.io`) | Apache-2.0 | <https://mobyproject.org> | container runtime inside the VMs |
| Docker Compose v2 (`docker-compose-v2`) | Apache-2.0 | <https://github.com/docker/compose> | VM stacks |
| containerd and runc | Apache-2.0 | <https://containerd.io>, <https://github.com/opencontainers/runc> | container runtime inside the VMs (come with `docker.io`) |
| Python 3 venv (`python3-venv`) | PSF-2.0 | <https://www.python.org> | inside the VMs (D77) |

## VM containers (upstream registries)

The Vault VM never reaches a registry; its images are carried from the Studio VM with `docker save`,
through the host and over the isolated bridge, and loaded there (phase 07, T06). Every image is
pinned by its linux/amd64 manifest digest (D80; the digests in `installer/symbiont_install/stacks.py`
and in `docs/reference.md`, rows `stack_pin_*`). Each licence below is the one of the project's own
licence file at the pinned release.

| Component | License | URL | Image and release | Instances |
|-----------|---------|-----|-------|-----------|
| Open WebUI | Open WebUI License (see above; `LICENSE` line 1, branding clause lines 20 to 34 at v0.13.4) | <https://github.com/open-webui/open-webui> | `ghcr.io/open-webui/open-webui`, v0.13.4 (2026-11-17) | Vault, Studio |
| nginx | BSD-2-Clause (`LICENSE` lines 1 to 8 at release-1.30.7) | <https://nginx.org> | `docker.io/library/nginx`, 1.30.7-alpine (2026-11-18) | Vault, Studio |
| docling-serve (CPU variant) | MIT (`LICENSE` line 1 at v1.38.2) | <https://github.com/docling-project/docling-serve> | `ghcr.io/docling-project/docling-serve-cpu`, v1.38.2 (2026-10-27), with Docling 2.142.1 | Vault, Studio |
| SearXNG | AGPL-3.0 (`LICENSE` lines 1 and 2 at `c6ee3e9`; the image's label says or-later) | <https://github.com/searxng/searxng> | `docker.io/searxng/searxng`, 2026.11.21-c6ee3e9fd | Studio |
| Valkey | BSD-3-Clause (`COPYING` line 1 at 9.2.0) | <https://valkey.io> | `docker.io/valkey/valkey`, 9.2.0-alpine (2026-11-19) | Studio |
| Local Deep Research | MIT | <https://github.com/LearningCircuit/local-deep-research> | not shipped by T06: at 2.0.2 it requires accounts of its own (the T06 thread's answer before the plan) | none |

SearXNG runs unmodified. If SymbiontOS ever ships a modified SearXNG, the AGPL-3.0 requires
offering the modified source to the users who interact with it over the network.

### Components the images bring by name

The models and files inside the pinned images, by the names of their cache directories as
`probe/model-dirs-studio` read them in the running containers (T06 run, 2026-11-22), each licence
from the model card's front matter at the revision the image's cache records. The Vault runs the
same images (the same digests). A row tagged [stub] is one whose licence this session did not read
at its source.

| Component | License | URL | Image, directory, revision | Instances |
|-----------|---------|-----|-------|-----------|
| docling-layout-heron (layout) | Apache-2.0 (model card line 2 at `8f39ad3`) | <https://huggingface.co/docling-project/docling-layout-heron> | docling-serve-cpu v1.38.2, `/opt/app-root/src/.cache/docling/models`, `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` | Vault, Studio |
| docling-layout-heron-onnx (layout) | Apache-2.0 (model card line 2 at `40bde04`) | <https://huggingface.co/docling-project/docling-layout-heron-onnx> | the same, `40bde044036bb181c130ddf6c51792187268748f` | Vault, Studio |
| docling-models (TableFormer) | CDLA-Permissive-2.0 (model card line 2 at `fc0f2d4`) | <https://huggingface.co/docling-project/docling-models> | the same, `fc0f2d45e2218ea24bce5045f58a389aed16dc23` | Vault, Studio |
| DocumentFigureClassifier-v2.5 (picture classifier) | MIT (model card line 2 at `f859dfb`) | <https://huggingface.co/docling-project/DocumentFigureClassifier-v2.5> | the same, `f859dfbff5c9916cd996942d4b0db7fa25808220` | Vault, Studio |
| RapidOCR models (`RapidOcr`) | [stub] (no revision recorded in the cache; not read at a source) | <https://github.com/RapidAI/RapidOCR> | docling-serve-cpu v1.38.2, the same directory | Vault, Studio |
| EasyOCR models (`EasyOcr`) | [stub] (no revision recorded in the cache; not read at a source) | <https://github.com/JaidedAI/EasyOCR> | docling-serve-cpu v1.38.2, the same directory | Vault, Studio |
| all-MiniLM-L6-v2 (sentence-transformers) | Apache-2.0 (model card line 5 at `1110a24`) | <https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2> | open-webui v0.13.4, `/app/backend/data/cache/embedding/models`, `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` | Vault, Studio |
| bge-micro-v2 (TaylorAI) | MIT (model card line 2604 at `3edf6d7`) | <https://huggingface.co/TaylorAI/bge-micro-v2> | the same, `3edf6d7de0faa426b09780416fe61009f26ae589` | Vault, Studio |
| faster-whisper-base (Systran) | MIT (model card line 105 at `ebe41f7`) | <https://huggingface.co/Systran/faster-whisper-base> | open-webui v0.13.4, `/app/backend/data/cache/whisper/models`, `ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66` | Vault, Studio |
| tiktoken `cl100k_base` encoding | [stub] (one file in the image's tiktoken cache; tiktoken itself is MIT; the encoding file's terms not read at a source) | <https://github.com/openai/tiktoken> | open-webui v0.13.4 | Vault, Studio |

The engine's retrieval uses none of the image's own embedding or reranking models: Open WebUI
embeds through the engine's `embed` server and reranks through its `rerank` server (the plan's
section 7).

## Library pipeline (inside each VM)

| Component | License | URL | Use |
|-----------|---------|-----|-----|
| PaddleOCR (`paddleocr[doc-parser]`) | Apache-2.0 | <https://github.com/PaddlePaddle/PaddleOCR> | PDF pipeline (D19) |
| PaddlePaddle | Apache-2.0 | <https://github.com/PaddlePaddle/Paddle> | CPU runtime of the layout model |
| PP-DocLayout layout model | Apache-2.0 (*verify* in S6) | <https://huggingface.co/PaddlePaddle> | layout and reading order |
| pandoc | GPL-2.0-or-later | <https://pandoc.org> | LaTeX and EPUB conversion |

## Models (Hugging Face, downloaded at install)

The model manifest (`installer/symbiont_install/models.json`) was frozen in T02 (D51). Only models
under Apache-2.0 or MIT are entries (Plan Section 10). Each entry's license is the one its
repository's card states, read by the T02 session when it downloaded the file
(`docs/benchmarks/2026-11-k9.md`, table "Downloads"); the manifest names repository, revision,
file and sha256 of each.

| Model (file format) | License | Role |
|---------------------|---------|------|
| Qwen3.6-35B-A3B (Q4_K_M) | Apache-2.0 (card, read in T02) | Fast tier |
| Gemma 4 26B A4B (Q4_0) | Apache-2.0 (card, read in T02) | Fast vision tier (the projector file is not yet in the manifest) |
| Qwen3.8-27B (Q4_K_M) | Apache-2.0 (card, read in T02) | Deep tier |
| gpt-oss-120b (MXFP4) | Apache-2.0 (card, read in T02) | Deep MoE tier |
| Qwen3-Embedding-0.6B (Q8_0) | Apache-2.0 (card, read in T02) | embeddings |
| Qwen3-Reranker-0.6B (Q8_0) | Apache-2.0 (card, read in T02) | reranking |
| Qwen3 32B (Q4_K_M) | Apache-2.0 (card, read in T02) | optional entry |
| PaddleOCR-VL-1.6 (GGUF, with projector) | Apache-2.0 (per plan, *verify* in S6) | Library recogniser |

## Symbiont Console and Symbiont Companion (planned)

These are added to this list with exact versions when the code lands (S8 to S11).

| Component | License | URL | Use |
|-----------|---------|-----|-----|
| FastAPI | MIT | <https://github.com/fastapi/fastapi> | Console API |
| Uvicorn | BSD-3-Clause | <https://github.com/encode/uvicorn> | Console server |
| argon2-cffi | MIT | <https://github.com/hynek/argon2-cffi> | Console password hashing |
| Tauri 2 | Apache-2.0 OR MIT | <https://github.com/tauri-apps/tauri> | Companion |
| russh | Apache-2.0 | <https://github.com/Eugeny/russh> | Companion SSH and SFTP |
| WebKitGTK | LGPL-2.1 / BSD-2-Clause | <https://webkitgtk.org> | Companion webview (from Fedora) |
