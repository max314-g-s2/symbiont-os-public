# [The reference build] Everyday Use Procedures

> **Where this comes from.** The page of everyday-use procedures of the reference build, the hand-built system that
> SymbiontOS re-implements as an installer. The original is one page, without a title and without a date.
>
> **What this file is.** A publication-safe version of that page, made by redaction only. The reference build's
> earlier name is gone: in the name of one qube it reads `<name>`. The user name in one command reads `<user>`.
> The two em-dashes of the original are replaced by commas (docs/spec.md section 11). No statement was removed and
> no other word was changed. The title of this file is its own. The page's colours are not carried: the commands
> and addresses that it prints in green stand as code, the one line that it prints in red stands in bold, and the
> seven lines of its third section stand as a list.
>
> **What it is not.** The reference build is trusted and not tested. Every number and every claim below is the
> reference build's own statement. It says how the reference build was used day by day, by hand and over SSH; it
> does not say how SymbiontOS is used. What this repository has measured stands in docs/reference.md with its
> locator; what was captured from the reference build on 2026-11-18 stands in docs/reference-build.md.

## Starting the System

Press the power button on the mini PC (or it auto-powers-on if configured). Wait about 60–90 seconds for Ubuntu to boot, Docker containers to start, and KVM VMs to auto-start. Open your browser on the Qubes PC and navigate to the web UI (secure: `http://10.10.10.1:3000`, online: `http://10.10.10.1:3001`). Everything is already running.

## Regular Research Workflow

Open the red \<name\>-insecure qube from the Qubes menu. Navigate to the online web UI. Web search and deep research are available. Type # to reference your knowledge base.

## Confidential NDA Work Workflow

- SSH into the mini PC: `ssh <user>@10.10.10.1`
- Run `sudo llm-toggle offline` (cuts all internet, runs isolation verification)
- **Shut down qube and restart a fresh disposable VM.**
- Navigate to the secure web UI
- Work freely, the system is air-gapped with no cross-conversation data leakage
- When finished, run `sudo llm-toggle online` to restore internet
- Then, shut down the mini PC and close the disposable qube (wipes all data)

## Shutting Down

SSH into the mini PC and run `sudo shutdown now`. Ollama handles shutdown gracefully, model files are read-only blobs immune to corruption.

---

## What was redacted and reduced in this file

- the earlier name of the reference build, inside the name of a qube, as `<name>`: 1
- user names, as `<user>`: 1
- em-dashes replaced by a comma: 2
- credentials, mail addresses, host names of a machine, hardware addresses, WAN addresses, key fingerprints: none
- reductions (statements removed): none
