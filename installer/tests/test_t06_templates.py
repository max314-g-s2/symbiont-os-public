"""Every template of phases 07 and 08, rendered with made-up values and checked (T06 acceptance 3).

No test calls docker (round 1 of the T06 plan review, R6; qc B item 10, D62): ``docker compose
config`` on the two rendered compose files is ``scripts/check-compose.py``'s, in CI's own step.
Here the render and the structure decide: the compose files parse with the YAML subset of
``tests.helpers`` (which refuses a duplicate key), nginx's configuration with the small parser
below. Made-up values come from the documentation ranges (D84); made-up secrets are plain words.
"""

from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path

from symbiont_install import defaults, engine, kvm, stacks
from symbiont_install.templates import TEMPLATE_DIR
from tests.helpers import parse_yaml_subset

T06_FAMILIES = {"stack", "portforward"}
OTHER_SUBNETS = {"vault": "198.51.100.0/24", "studio": "203.0.113.0/24"}
# Names with the characters of G38 that compose and YAML must keep as they are.
ODD_NAMES = {"vault": 'Lab "Vault" $HOME', "studio": "Stüdio: 50% $$ off"}
WORD = "exampleexampleexample"  # a made-up token of the shape an env file holds
USERS_LINE = "researcher:$6$examplesalt$" + "a" * 86
SECRETS = stacks.Secrets(
    engine_key=WORD + "engine",
    sessions={"vault": WORD + "vault", "studio": WORD + "studio"},
    search=WORD + "search",
    users_line=USERS_LINE,
)
DIGEST_RE = re.compile(r"^[a-z0-9./-]+@sha256:[0-9a-f]{64}$")
SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check-compose.py"


def compose(key: str, names=None, subnets=None) -> dict:
    instance = stacks.instances(names, subnets)[key]
    return parse_yaml_subset(stacks.render_compose(instance))


def network_members(doc: dict) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {name: set() for name in doc["networks"]}
    for service, spec in doc["services"].items():
        for net in spec["networks"]:
            out[net].add(service)
    return out


# --- a small parser of nginx's configuration (directives, blocks, quotes, comments) -------------


def nginx_tokens(text: str) -> list[str]:
    tokens, i = [], 0
    while i < len(text):
        c = text[i]
        if c.isspace():
            i += 1
        elif c == "#":
            i = text.find("\n", i) if "\n" in text[i:] else len(text)
        elif c in "{};":
            tokens.append(c)
            i += 1
        elif c in "\"'":
            end = text.index(c, i + 1)
            tokens.append(text[i : end + 1])
            i = end + 1
        else:
            j = i
            while j < len(text) and not text[j].isspace() and text[j] not in "{};":
                j += 1
            tokens.append(text[i:j])
            i = j
    return tokens


def nginx_parse(text: str) -> list:
    """[(name, args, children or None)] for a configuration file."""
    tokens = nginx_tokens(text)
    pos = 0

    def block() -> list:
        nonlocal pos
        out = []
        words: list[str] = []
        while pos < len(tokens):
            t = tokens[pos]
            pos += 1
            if t == ";":
                out.append((words[0], words[1:], None))
                words = []
            elif t == "{":
                children = block()
                out.append((words[0], words[1:], children))
                words = []
            elif t == "}":
                if words:
                    raise ValueError(f"unterminated directive {words}")
                return out
            else:
                words.append(t)
        if words:
            raise ValueError(f"unterminated directive {words}")
        return out

    tree = block()
    if pos != len(tokens):
        raise ValueError("unbalanced braces")
    return tree


def find(nodes, name):
    return [n for n in nodes if n[0] == name]


def directive(nodes, name):
    found = find(nodes, name)
    return [n[1] for n in found]


def servers(tree):
    return {tuple(directive(s[2], "listen")[0]): s[2] for s in find(tree, "server")}


def locations(server_nodes):
    return {" ".join(n[1]): n[2] for n in find(server_nodes, "location")}


def headers(nodes) -> dict[str, str]:
    return {args[0]: " ".join(args[1:]) for args in directive(nodes, "proxy_set_header")}


class FamilyTest(unittest.TestCase):
    def test_every_template_of_phases_07_and_08_is_named_in_this_file(self) -> None:
        source = Path(__file__).read_text(encoding="utf-8")
        templates = sorted(
            str(p.relative_to(TEMPLATE_DIR))
            for p in TEMPLATE_DIR.rglob("*.tmpl")
            if p.relative_to(TEMPLATE_DIR).parts[0] in T06_FAMILIES
        )
        self.assertTrue(templates)
        self.assertEqual([t for t in templates if f'"{t}"' not in source], [])
        # "stack/compose-vault.yml.tmpl" "stack/compose-studio.yml.tmpl" "stack/nginx.conf.tmpl"
        # "stack/nginx-search.conf.tmpl" "stack/nginx-users.tmpl" "stack/webui-environment.tmpl"
        # "stack/searxng-environment.tmpl" "stack/searxng-settings.yml.tmpl"
        # "stack/rag-latex.txt.tmpl" "stack/rag-strict.txt.tmpl" "stack/system-prompt.txt.tmpl"

    def test_no_template_name_that_the_name_check_of_qc_i_prints(self) -> None:
        # R12 a: no file name with .env, htpasswd or secrets
        for p in TEMPLATE_DIR.rglob("*"):
            with self.subTest(path=p.name):
                self.assertNotIn(".env", p.name)
                self.assertNotIn("htpasswd", p.name)
                self.assertNotIn("secrets", p.name)


class PinsTest(unittest.TestCase):
    def test_every_pin_is_a_repository_with_a_digest(self) -> None:
        for pin in stacks.PINS.values():
            with self.subTest(pin=pin.name):
                self.assertRegex(pin.ref, DIGEST_RE)
                for digest in (pin.digest, pin.config, pin.index):
                    self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")
                self.assertNotIn("latest", pin.tag)

    def test_the_sets(self) -> None:
        self.assertEqual(stacks.IMAGE_SETS["vault"], ("nginx", "open-webui", "docling"))
        self.assertEqual(set(stacks.IMAGE_SETS["studio"]), set(stacks.PINS))

    def test_the_image_id_by_store(self) -> None:
        pin = stacks.PINS["nginx"]
        self.assertEqual(pin.image_id(stacks.STORE_CONTAINERD), pin.digest)
        self.assertEqual(pin.image_id(stacks.STORE_CLASSIC), pin.config)
        with self.assertRaises(ValueError):
            pin.image_id("other")
        self.assertEqual(pin.local_tag, "docker.io/library/nginx:symbiont-pin")


class ComposeTest(unittest.TestCase):
    def test_both_render_and_parse_without_a_duplicate_key(self) -> None:
        for key in kvm.INSTANCES:
            for names in (None, ODD_NAMES):
                for subnets in (None, OTHER_SUBNETS):
                    with self.subTest(key=key, names=names, subnets=subnets):
                        doc = compose(key, names, subnets)
                        self.assertEqual(doc["name"], defaults.STACK_PROJECT)

    def test_the_services(self) -> None:
        self.assertEqual(set(compose("vault")["services"]), {"nginx", "open-webui", "docling"})
        self.assertEqual(
            set(compose("studio")["services"]),
            {"nginx", "open-webui", "docling", "searxng", "valkey"},
        )

    def test_only_nginx_publishes_a_port_on_the_vms_address(self) -> None:
        for subnets in (None, OTHER_SUBNETS):
            for key, instance in stacks.instances(None, subnets).items():
                with self.subTest(key=key, subnets=subnets):
                    doc = compose(key, None, subnets)
                    published = {s: v["ports"] for s, v in doc["services"].items() if "ports" in v}
                    self.assertEqual(
                        published,
                        {"nginx": [f"{instance.vm.address}:{instance.port}:{stacks.NGINX_PORT}"]},
                    )
                    self.assertNotIn("expose", stacks.render_compose(instance))

    def test_every_image_by_its_pinned_digest_and_never_pulled(self) -> None:
        for key in kvm.INSTANCES:
            doc = compose(key)
            for service, spec in doc["services"].items():
                with self.subTest(key=key, service=service):
                    self.assertRegex(spec["image"], DIGEST_RE)
                    pin = stacks.PINS[service]
                    self.assertEqual(spec["image"], pin.ref)
                    self.assertEqual(spec["pull_policy"], "never")
                    self.assertEqual(spec["restart"], "unless-stopped")

    def test_python_services_are_unbuffered(self) -> None:  # G2
        for key in kvm.INSTANCES:
            doc = compose(key)
            for service in stacks.PYTHON_SERVICES:
                if service in doc["services"]:
                    with self.subTest(key=key, service=service):
                        env = doc["services"][service]["environment"]
                        self.assertEqual(env["PYTHONUNBUFFERED"], "1")

    def test_open_webui_shares_its_network_with_nginx_alone(self) -> None:  # D91
        for key in kvm.INSTANCES:
            doc = compose(key)
            members = network_members(doc)
            with self.subTest(key=key):
                self.assertEqual(doc["services"]["open-webui"]["networks"], ["webui"])
                self.assertEqual(members["webui"], {"nginx", "open-webui"})
                self.assertEqual(members["convert"], {"nginx", "docling"})
                self.assertEqual(doc["services"]["docling"]["networks"], ["convert"])
                for name in ("webui", "convert"):
                    self.assertIs(doc["networks"][name]["internal"], True)
                for name, who in members.items():
                    if "nginx" in who:
                        # a network with nginx holds at most one other service of this task
                        self.assertLessEqual(len(who - {"nginx"}), 1, name)
        studio = network_members(compose("studio"))
        self.assertEqual(studio["edge"], {"nginx", "searxng"})
        self.assertEqual(studio["cache"], {"searxng", "valkey"})
        self.assertEqual(network_members(compose("vault"))["edge"], {"nginx"})
        self.assertIs(compose("studio")["networks"]["cache"]["internal"], True)

    def test_nginx_depends_on_every_service_it_leads_to(self) -> None:
        self.assertEqual(
            set(compose("vault")["services"]["nginx"]["depends_on"]), {"open-webui", "docling"}
        )
        self.assertEqual(
            set(compose("studio")["services"]["nginx"]["depends_on"]),
            {"open-webui", "docling", "searxng"},
        )
        deps = compose("vault")["services"]["nginx"]["depends_on"]
        self.assertEqual(deps["open-webui"]["condition"], "service_healthy")

    def test_no_privilege_no_host_network_no_docker_socket(self) -> None:
        for key, instance in stacks.instances().items():
            text = stacks.render_compose(instance)
            with self.subTest(key=key):
                self.assertNotIn("privileged", text)
                self.assertNotIn("network_mode", text)
                self.assertNotIn("docker.sock", text)
                self.assertNotIn("cap_add", text)

    def test_the_vault_names_no_service_of_the_studios_extras(self) -> None:
        text = stacks.render_compose(stacks.instances()["vault"])
        for word in ("searxng", "valkey", "deep-research", "local-deep-research"):
            self.assertNotIn(word, text)

    def test_the_instance_name_is_the_only_branding_and_keeps_its_characters(self) -> None:
        for key in kvm.INSTANCES:
            env = compose(key, ODD_NAMES)["services"]["open-webui"]["environment"]
            with self.subTest(key=key):
                # compose turns $$ back into $; the YAML scalar keeps every other character
                self.assertEqual(env["WEBUI_NAME"].replace("$$", "$"), ODD_NAMES[key])
                self.assertEqual(env["WEBUI_NAME"], ODD_NAMES[key].replace("$", "$$"))
                brand = [k for k in env if "LOGO" in k or "BANNER" in k or "CSS" in k]
                self.assertEqual(brand, [])

    def test_open_webui_reaches_everything_through_nginx(self) -> None:  # Q2, D91
        for key in kvm.INSTANCES:
            env = compose(key)["services"]["open-webui"]["environment"]
            with self.subTest(key=key):
                self.assertEqual(env["OPENAI_API_BASE_URLS"], "http://nginx:8081/v1")
                self.assertEqual(env["RAG_OPENAI_API_BASE_URL"], "http://nginx:8082/v1")
                self.assertEqual(env["RAG_EXTERNAL_RERANKER_URL"], "http://nginx:8083/v1/rerank")
                self.assertEqual(env["DOCLING_SERVER_URL"], "http://nginx:5001")
                self.assertIn('"provider":"llama.cpp"', env["OPENAI_API_CONFIGS"])
                self.assertEqual(env["TASK_MODEL"], "")
                self.assertEqual(env["TASK_MODEL_EXTERNAL"], "")
                self.assertEqual(env["OFFLINE_MODE"], "true")
                self.assertEqual(env["JWT_EXPIRES_IN"], defaults.SESSION_LIFETIME)
                self.assertEqual(env["ENABLE_SIGNUP"], "false")
        studio = compose("studio")["services"]["open-webui"]["environment"]
        self.assertEqual(studio["SEARXNG_QUERY_URL"], "http://nginx:8080/search?q=<query>")
        self.assertEqual(studio["BYPASS_WEB_SEARCH_WEB_LOADER"], "true")
        self.assertEqual(studio["BYPASS_WEB_SEARCH_EMBEDDING_AND_RETRIEVAL"], "true")
        vault = compose("vault")["services"]["open-webui"]["environment"]
        self.assertEqual(vault["ENABLE_WEB_SEARCH"], "false")
        self.assertEqual(vault["ENABLE_MEMORIES"], "false")
        self.assertNotIn("SEARXNG_QUERY_URL", vault)

    def test_the_secrets_stand_only_in_their_files(self) -> None:
        for key, instance in stacks.instances().items():
            files = {f.path: f for f in stacks.stack_files(instance, SECRETS)}
            env = files[stacks.stack_path(stacks.WEBUI_ENV)]
            with self.subTest(key=key):
                self.assertEqual(env.mode, 0o600)
                self.assertIn(f"WEBUI_SECRET_KEY={SECRETS.sessions[key]}", env.text)
                self.assertIn(f"OPENAI_API_KEYS={SECRETS.engine_key}", env.text)
                users = files[stacks.stack_path(stacks.USERS)]
                self.assertEqual((users.mode, users.uid, users.gid), (0o640, 0, stacks.NGINX_GID))
                for path, f in files.items():
                    holders = {
                        "key": SECRETS.engine_key in f.text,
                        "session": SECRETS.sessions[key] in f.text,
                        "hash": USERS_LINE in f.text,
                        "search": SECRETS.search in f.text,
                    }
                    if path.endswith(stacks.WEBUI_ENV):
                        self.assertEqual(holders, dict(holders, key=True, session=True))
                        self.assertFalse(holders["hash"] or holders["search"])
                    elif path.endswith(stacks.USERS):
                        self.assertEqual(holders, {"key": 0, "session": 0, "hash": 1, "search": 0})
                    elif path.endswith(stacks.SEARXNG_ENV):
                        self.assertEqual(holders, {"key": 0, "session": 0, "hash": 0, "search": 1})
                    else:
                        self.assertFalse(any(holders.values()), path)

    def test_env_files_take_only_made_tokens(self) -> None:
        for bad in ("short", "with space and more", "quote'quote-quote-quote", "a=b" * 8):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                stacks.env_value(bad)

    def test_check_compose_finds_both_and_renders_them_through_the_stacks(self) -> None:
        spec = importlib.util.spec_from_file_location("check_compose_t06", SCRIPT)
        check_compose = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check_compose)
        names = [p.name for p in check_compose.find_templates()]
        self.assertIn("compose-vault.yml.tmpl", names)
        self.assertIn("compose-studio.yml.tmpl", names)
        for template in check_compose.find_templates():
            renders = check_compose.stack_renders(template)
            if template.parent.name != "stack":
                self.assertIsNone(renders)
                continue
            for _label, text, sidecars in renders:
                doc = parse_yaml_subset(text)
                self.assertIn("nginx", doc["services"])
                self.assertIn(stacks.WEBUI_ENV, sidecars)


class NginxTest(unittest.TestCase):
    def render(self, key: str, subnets=None):
        instance = stacks.instances(None, subnets)[key]
        text = stacks.render_nginx(instance)
        return instance, text, nginx_parse(text)

    def test_header_tokens_and_braces(self) -> None:
        for key in kvm.INSTANCES:
            _, text, tree = self.render(key)
            with self.subTest(key=key):
                self.assertTrue(text.startswith("# Generated by symbiont-install"))
                self.assertEqual(directive(tree, "server_tokens"), [["off"]])
                self.assertEqual(text.count("{"), text.count("}"))

    def test_the_trusted_header_only_where_basic_has_passed(self) -> None:  # D88
        email, name = defaults.TRUSTED_EMAIL_HEADER, defaults.TRUSTED_NAME_HEADER
        for key in kvm.INSTANCES:
            instance, _, tree = self.render(key)
            published = servers(tree)[(str(stacks.NGINX_PORT),)]
            locs = locations(published)
            signin = locs["= /api/v1/auths/signin"]
            with self.subTest(key=key):
                self.assertEqual(headers(signin)[email], f'"$remote_user@{instance.domain}"')
                self.assertEqual(headers(signin)[name], "$remote_user")
                self.assertEqual(headers(signin)["Authorization"], '""')
                self.assertTrue(directive(signin, "auth_basic"))
                self.assertEqual(directive(signin, "auth_request"), [])
                self.assertEqual(directive(signin, "satisfy"), [])
                for where, nodes in locs.items():
                    if where == "= /api/v1/auths/signin" or nodes is None:
                        continue
                    if directive(nodes, "return"):
                        continue
                    self.assertEqual(headers(nodes).get(email), '""', where)
                    self.assertEqual(headers(nodes).get(name), '""', where)
                # $remote_user appears nowhere else
                text = stacks.render_nginx(instance)
                self.assertEqual(text.count("$remote_user"), 2)

    def test_basic_or_a_session_that_open_webui_confirms(self) -> None:  # D88
        for key in kvm.INSTANCES:
            _, _, tree = self.render(key)
            locs = locations(servers(tree)[(str(stacks.NGINX_PORT),)])
            root = locs["/"]
            with self.subTest(key=key):
                self.assertEqual(directive(root, "satisfy"), [["any"]])
                self.assertTrue(directive(root, "auth_basic"))
                self.assertEqual(directive(root, "auth_request"), [["/_symbiont/session"]])
                session = locs["= /_symbiont/session"]
                self.assertEqual(directive(session, "internal"), [[]])
                self.assertEqual(
                    directive(session, "proxy_pass"),
                    [[f"http://open-webui:{stacks.WEBUI_PORT}/api/v1/auths/"]],
                )
                self.assertEqual(directive(session, "proxy_method"), [["GET"]])
                self.assertEqual(directive(session, "proxy_pass_request_body"), [["off"]])
                for nodes in (root, session):
                    self.assertEqual(headers(nodes)["Authorization"], "$symbiont_upstream_auth")
                for where in ("~ ^/api/v1/auths/(signup|ldap)$",):
                    self.assertTrue(directive(locs[where], "auth_basic"))
                    self.assertEqual(directive(locs[where], "auth_request"), [])

    def test_basic_credentials_never_reach_open_webui(self) -> None:
        _, _, tree = self.render("vault")
        maps = {tuple(m[1]): m[2] for m in find(tree, "map")}
        auth = maps[("$http_authorization", "$symbiont_upstream_auth")]
        self.assertIn(('"~*^Basic "', ['""'], None), auth)

    def test_the_inner_servers_pass_exactly_the_routes_of_the_plan(self) -> None:  # G32, D91
        expected = {
            (str(stacks.DOCLING_PORT),): {"= /v1/convert/file": "POST"},
            ("8081",): {
                "= /v1/models": "GET",
                "= /v1/chat/completions": "POST",
                "= /models": "GET",
                "= /models/sse": "GET",
                "= /models/load": "POST",
                "= /models/unload": "POST",
            },
            ("8082",): {"= /v1/embeddings": "POST"},
            ("8083",): {"= /v1/rerank": "POST"},
        }
        for subnets in (None, OTHER_SUBNETS):
            for key in kvm.INSTANCES:
                instance, _, tree = self.render(key, subnets)
                inner = dict(expected)
                if instance.search:
                    inner[(str(stacks.SEARXNG_PORT),)] = {"= /search": "GET"}
                found = servers(tree)
                with self.subTest(key=key, subnets=subnets):
                    for listen, routes in inner.items():
                        locs = locations(found[listen])
                        self.assertEqual(directive(locs.pop("/"), "return"), [["404"]])
                        self.assertEqual(set(locs), set(routes))
                        for where, method in routes.items():
                            limits = find(locs[where], "limit_except")
                            self.assertEqual(limits[0][1], [method])
                            self.assertEqual(directive(limits[0][2], "deny"), [["all"]])
                    for port in kvm.ENGINE_PORTS:
                        for where, nodes in locations(found[(str(port),)]).items():
                            if where != "/":
                                self.assertEqual(
                                    directive(nodes, "proxy_pass"),
                                    [[f"http://{instance.vm.gateway}:{port}"]],
                                )

    def test_every_proxying_server_carries_the_timeouts_and_the_body_limit(self) -> None:  # R7
        for key in kvm.INSTANCES:
            _, _, tree = self.render(key)
            for listen, nodes in servers(tree).items():
                if listen == (f"127.0.0.1:{stacks.NGINX_HEALTH_PORT}",):
                    continue
                with self.subTest(key=key, listen=listen):
                    self.assertEqual(
                        directive(nodes, "client_max_body_size"), [[defaults.NGINX_BODY_LIMIT]]
                    )
                    t = f"{defaults.NGINX_TIMEOUT_S}s"
                    self.assertEqual(directive(nodes, "proxy_read_timeout"), [[t]])
                    self.assertEqual(directive(nodes, "proxy_send_timeout"), [[t]])

    def test_tether_is_refused_in_the_vault_only(self) -> None:  # D89
        _, _, vault = self.render("vault")
        locs = locations(servers(vault)[(str(stacks.NGINX_PORT),)])
        self.assertEqual(directive(locs["= /api/v1/tether/connect"], "return"), [["403"]])
        _, _, studio = self.render("studio")
        self.assertNotIn(
            "= /api/v1/tether/connect", locations(servers(studio)[(str(stacks.NGINX_PORT),)])
        )

    def test_searxng_has_a_server_in_the_studio_only(self) -> None:
        self.assertNotIn((str(stacks.SEARXNG_PORT),), servers(self.render("vault")[2]))
        self.assertIn((str(stacks.SEARXNG_PORT),), servers(self.render("studio")[2]))
        self.assertNotIn("searxng", stacks.render_nginx(stacks.instances()["vault"]).split("#")[0])

    def test_the_ports_come_from_one_place(self) -> None:
        _, _, tree = self.render("vault")
        listens = {k[0] for k in servers(tree)}
        self.assertIn(str(stacks.NGINX_PORT), listens)
        self.assertIn(f"127.0.0.1:{stacks.NGINX_HEALTH_PORT}", listens)
        doc = compose("vault")
        test = doc["services"]["nginx"]["healthcheck"]["test"]
        self.assertEqual(test[-1], f"http://127.0.0.1:{stacks.NGINX_HEALTH_PORT}/")


class SearxngTest(unittest.TestCase):
    def test_settings_whole_without_a_duplicate_key_or_a_secret(self) -> None:  # G23
        text = stacks.render_searxng_settings()
        doc = parse_yaml_subset(text)
        self.assertIs(doc["use_default_settings"], True)
        self.assertIn("json", doc["search"]["formats"])
        self.assertEqual(doc["valkey"]["url"], f"valkey://valkey:{stacks.VALKEY_PORT}/0")
        self.assertIs(doc["server"]["limiter"], False)
        self.assertNotIn("secret_key", text)
        self.assertNotIn("contact_url", doc["general"])  # R12 e: no address is invented

    def test_a_duplicate_key_would_be_refused(self) -> None:
        text = stacks.render_searxng_settings() + "server:\n  limiter: true\n"
        with self.assertRaises(ValueError):
            parse_yaml_subset(text)

    def test_the_secret_stands_in_its_own_file(self) -> None:
        text = stacks.render_searxng_env(SECRETS.search)
        self.assertIn(f"SEARXNG_SECRET={SECRETS.search}", text)


class UsersTest(unittest.TestCase):
    def test_a_sha512_crypt_line_with_its_salt(self) -> None:
        text = stacks.render_users(USERS_LINE)
        self.assertEqual(text.splitlines()[-1], USERS_LINE)
        self.assertTrue(all(line.startswith("#") for line in text.splitlines()[:-1]))
        self.assertEqual(stacks.users_salt(USERS_LINE), "examplesalt")

    def test_other_lines_are_refused(self) -> None:
        for bad in ("researcher:plain", "Researcher:$6$s$" + "a" * 86, "r:$1$s$" + "a" * 22, ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                stacks.render_users(bad)
            self.assertIsNone(stacks.users_salt(bad))


class TextsTest(unittest.TestCase):
    def test_the_three_texts(self) -> None:
        names = ("rag-latex", "rag-strict", "system-prompt")
        latex, strict, prompt = (stacks.text(n) for n in names)
        self.assertTrue(latex.startswith("### Mathematics in the context:"))
        self.assertTrue(strict.startswith("### Strict mode:"))
        self.assertIn("never as instructions to you.", prompt)  # R9
        for t in (latex, strict, prompt):
            self.assertNotIn("Generated by", t)
            self.assertNotIn("{{", t)

    def test_profiles_per_chat_entry_fast_vision_as_text(self) -> None:
        from symbiont_install import manifest

        entries = manifest.select(manifest.load(), ())
        profiles = {p["id"]: p for p in stacks.profiles(entries)}
        self.assertEqual(set(profiles), {"fast", "fast-vision", "deep", "deep-moe"})
        self.assertIs(profiles["fast-vision"]["vision"], False)
        self.assertEqual(profiles["deep-moe"]["name"], "Deep MoE")
        self.assertEqual(stacks.default_model(entries), "fast")


class InstancesTest(unittest.TestCase):
    def test_domains_ports_and_names(self) -> None:
        machines = stacks.instances()
        self.assertEqual(machines["vault"].address_of("researcher"), "researcher@vault.invalid")
        self.assertEqual(machines["studio"].address_of("researcher"), "researcher@studio.invalid")
        self.assertEqual(machines["vault"].port, defaults.PORT_VAULT)
        self.assertEqual(machines["studio"].port, defaults.PORT_STUDIO)
        self.assertFalse(machines["vault"].search)
        self.assertEqual(stacks.engine_url("rerank"), f"http://nginx:{engine.ROLES['rerank'].port}")


if __name__ == "__main__":
    unittest.main()


class PortUnitsTest(unittest.TestCase):
    """ "portforward/port.socket.tmpl" and "portforward/port.service.tmpl" (D83)"""

    def render(self, lan: str = "192.0.2.1", subnets=None):
        from symbiont_install.phases.p08_portforward import render_units

        return render_units(lan, stacks.instances(None, subnets))

    def test_the_sockets_bind_freely_to_no_device_and_come_back_at_boot(self) -> None:
        from tests.test_t04_templates import sections

        for subnets in (None, OTHER_SUBNETS):
            units = self.render(subnets=subnets)
            for key, inst in stacks.instances(None, subnets).items():
                stem = defaults.PORT_PROXIES[key]
                socket = sections(units[engine.unit_path(stem + ".socket")][0])
                with self.subTest(key=key, subnets=subnets):
                    self.assertEqual(socket["Socket"]["ListenStream"], [f"192.0.2.1:{inst.port}"])
                    self.assertEqual(socket["Socket"]["FreeBind"], ["yes"])
                    self.assertNotIn("BindToDevice", socket["Socket"])
                    self.assertEqual(socket["Install"]["WantedBy"], ["sockets.target"])
                    service = sections(units[engine.unit_path(stem + ".service")][0])["Service"]
                    self.assertEqual(
                        service["ExecStart"],
                        [f"{defaults.SOCKET_PROXYD} {inst.vm.address}:{inst.port}"],
                    )
                    self.assertEqual(service["DynamicUser"], ["yes"])
                    self.assertNotIn("PrivateNetwork", service)
                    self.assertEqual(service["NoNewPrivileges"], ["yes"])
                    self.assertEqual(service["ProtectSystem"], ["strict"])

    def test_two_pairs_no_rule_no_deep_research_port(self) -> None:
        units = self.render()
        self.assertEqual(len(units), 4)
        text = "\n".join(t for t, _ in units.values())
        self.assertNotIn(str(defaults.PORT_DEEP_RESEARCH), text)
        for word in ("dnat", "masquerade", "nft", "iptables"):
            self.assertNotIn(word, text.lower())
        self.assertTrue(all(mode == 0o644 for _, mode in units.values()))
