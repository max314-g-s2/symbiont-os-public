"""stacks.py for T06a: the whole-text number of D101, its derivation, its seed and its route
(the plan's 4.8). The windows and the pairs are made up; the build takes the windows from the
model files' headers on the box and the pairs from stage 1's counts (the revision).
"""

from __future__ import annotations

import unittest

from symbiont_install import defaults, kvm, manifest, stacks
from tests.helpers import parse_yaml_subset

WINDOWS = {"fast": 262144, "fast-vision": 262144, "deep": 262144, "deep-moe": 131072}
PAIRS = {
    "fast": (122307, 44508),
    "fast-vision": (122307, 46600),
    "deep": (122307, 44508),
    "deep-moe": (82370, 33469),
}


def lineup(names=()):
    return manifest.select(manifest.load(), list(names))


class WholeTextNumberTest(unittest.TestCase):
    def test_the_smallest_over_the_selected_chat_entries(self) -> None:
        number = stacks.whole_text_number(lineup(), WINDOWS, PAIRS)
        self.assertEqual(number, 131072 * 82370 // 33469)  # deep-moe's
        self.assertEqual(
            stacks.whole_text_number(lineup(["fast", "deep"]), WINDOWS, PAIRS),
            262144 * 122307 // 44508,
        )

    def test_a_larger_window_with_fewer_characters_per_token_can_give_the_minimum(self) -> None:
        pairs = dict(PAIRS, fast=(10, 9))  # made up: about one character per token
        self.assertEqual(stacks.whole_text_number(lineup(), WINDOWS, pairs), 262144 * 10 // 9)

    def test_an_entry_without_its_pair_or_its_window_stops(self) -> None:
        pairs = {k: v for k, v in PAIRS.items() if k != "deep"}
        with self.assertRaisesRegex(stacks.StackError, "deep: no characters per token"):
            stacks.whole_text_number(lineup(), WINDOWS, pairs)
        windows = {k: v for k, v in WINDOWS.items() if k != "fast-vision"}
        with self.assertRaisesRegex(stacks.StackError, "fast-vision: no window"):
            stacks.whole_text_number(lineup(), windows, PAIRS)
        with self.assertRaisesRegex(stacks.StackError, "no chat entry"):
            stacks.whole_text_number(lineup(["embed", "rerank"]), WINDOWS, PAIRS)

    def test_the_small_servers_take_no_part(self) -> None:
        self.assertEqual(
            stacks.whole_text_number(lineup(["deep-moe", "embed"]), WINDOWS, PAIRS),
            131072 * 82370 // 33469,
        )


class WholeTextSeedAndRouteTest(unittest.TestCase):
    def test_none_leaves_t06s_files(self) -> None:
        for key, instance in stacks.instances().items():
            with self.subTest(key=key):
                self.assertEqual(
                    stacks.render_compose(instance, "fast", None), stacks.render_compose(instance)
                )

    def test_the_seed_in_the_environment(self) -> None:
        for key, instance in stacks.instances().items():
            with self.subTest(key=key):
                doc = parse_yaml_subset(stacks.render_compose(instance, "fast", 322579))
                env = doc["services"]["open-webui"]["environment"]
                self.assertEqual(env[stacks.WHOLE_TEXT_SETTING], "322579")
                plain = parse_yaml_subset(stacks.render_compose(instance))
                self.assertNotIn(
                    stacks.WHOLE_TEXT_SETTING, plain["services"]["open-webui"]["environment"]
                )

    def test_the_route_in_the_retrieval_group(self) -> None:
        instance = stacks.instances()["vault"]
        kwargs = {
            "username": "researcher",
            "engine_key": "example-not-a-secret-key-0000000000000000000",
        }
        with_number = stacks.settings_payload(
            instance, entries=lineup(), whole_text=322579, **kwargs
        )
        self.assertEqual(with_number["retrieval"][stacks.WHOLE_TEXT_SETTING], 322579)
        without = stacks.settings_payload(instance, entries=lineup(), **kwargs)
        self.assertNotIn(stacks.WHOLE_TEXT_SETTING, without["retrieval"])


class BuildValuesTest(unittest.TestCase):
    """The values of the T06a plan's 4.8 and section 10 as the build sets them (commit 6)."""

    def test_every_chat_entry_of_the_manifest_has_a_pair(self) -> None:
        # R11: qwen3-32b included, by the thread's count, so that a selection with it does not
        # stop phase 07
        chat = [e.name for e in manifest.load() if e.role == "chat"]
        self.assertEqual(sorted(defaults.WHOLE_TEXT_CHARS_PER_TOKEN), sorted(chat))
        for name, (characters, tokens) in defaults.WHOLE_TEXT_CHARS_PER_TOKEN.items():
            with self.subTest(name=name):
                self.assertGreater(characters, 0)
                self.assertGreater(tokens, 0)

    def test_the_default_lineup_gives_322579(self) -> None:
        # the windows by the thread's readings of the files' headers (row model_own_context)
        number = stacks.whole_text_number(lineup(), WINDOWS, defaults.WHOLE_TEXT_CHARS_PER_TOKEN)
        self.assertEqual(number, 322579)

    def test_no_size_check_and_the_timeouts_on_every_server(self) -> None:
        from tests.test_t06_templates import directive, nginx_parse, servers

        for key in kvm.INSTANCES:
            tree = nginx_parse(stacks.render_nginx(stacks.instances()[key]))
            for listen, nodes in servers(tree).items():
                if listen == (f"127.0.0.1:{stacks.NGINX_HEALTH_PORT}",):
                    continue
                with self.subTest(key=key, listen=listen):
                    self.assertEqual(directive(nodes, "client_max_body_size"), [["0"]])
                    for name in ("proxy_read_timeout", "proxy_send_timeout"):
                        self.assertEqual(directive(nodes, name), [["4611686018427387s"]])

    def test_doclings_wait_and_the_sessions_lifetime(self) -> None:
        for key, instance in stacks.instances().items():
            with self.subTest(key=key):
                doc = parse_yaml_subset(stacks.render_compose(instance, "fast", 322579))
                docling = doc["services"]["docling"]["environment"]
                self.assertEqual(docling["DOCLING_SERVE_MAX_SYNC_WAIT"], "604800")
                env = doc["services"]["open-webui"]["environment"]
                self.assertEqual(env["JWT_EXPIRES_IN"], "24h")
                self.assertEqual(env["SESSION_EXPIRES_IN"], "24h")
                payload = stacks.settings_payload(
                    instance,
                    username="researcher",
                    engine_key="example-not-a-secret-key-0000000000000000000",
                    entries=lineup(),
                )
                self.assertEqual(payload["admin"]["JWT_EXPIRES_IN"], "24h")


if __name__ == "__main__":
    unittest.main()
