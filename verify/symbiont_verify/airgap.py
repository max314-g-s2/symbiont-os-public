"""Air-gap tests 1 to 12 (placeholder, implemented in S8).

The numbering is a terminology lock (Plan Appendix C): it is kept exactly as in the reference
build's ``llm-toggle`` v5.5, with the engine replacing Ollama in test 8. Each test returns
pass or fail with a timestamp; ``symbiont-airgap offline`` runs all twelve after cutting the
internet, ``verify`` re-runs them without changing state, and every transition is logged to the
HMAC audit chain.

 1. External IP ping is blocked.
 2. External DNS resolution is blocked. Query past any local cache, or a cached answer can
    make the result wrong.
 3. HTTP connections to external hosts are blocked.
 4. HTTPS connections to external hosts are blocked.
 5. No established outbound connections exist (IPv4 and IPv6; local, VM-bridge and container
    subnets excluded).
 6. All WAN interfaces are down.
 7. The LAN interface is operational with its configured address.
 8. The engine (``symbiont-llm``) answers on the bridge addresses with the API key.
 9. The nftables DROP rules for the Studio bridge are active.
10. The Studio libvirt network has no ``<forward>`` element.
11. No MASQUERADE rule remains for the Studio subnet.
12. Only the expected ports are listening (a warning, not a failure, in the reference build).

Running the tests while online reports failures for the tests that only hold offline
(gotcha 27); the report states the mode it was run in.
"""
