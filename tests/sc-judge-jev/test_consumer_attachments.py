"""Consumer attachment contracts (ADR-JEV-0012, REQ-JEV-0224); no model calls."""

import json
from unittest import mock

import jev_support  # noqa: F401
import jev_judge as jj
from result import Ok

from test_definitions import ADR, OTHER, DefinitionCase, definition, iri, ref, ttl
from test_doctor import DoctorCase
from test_jev_judge import write
from test_quality import never_called, requirement, tree_answers


ATTACHMENT = "urn:judge-jev:attachment:hexide-bd/bead"
HXB = "urn:raptor:repo:hexide-bd#REQ-HXB-0001"


def attachment(target="bead", *, node=ATTACHMENT, record=ADR, location=None):
    subject = node if node.startswith("_:") else f"<{node}>"
    text = f"{subject} a jj:Attachment ; jj:record <{record}> ; jj:definition <{iri(target)}>"
    if location is not None:
        text += f" ; jj:location {json.dumps(location)}"
    return text + " .\n"


class ConsumerAttachments(DefinitionCase):
    def test_hexide_bds_own_index_carries_a_provider_definition_in_each_dry_run_request(
        self,
    ):
        # The consumer's own import index can coexist with the provider's records
        # in a Raptor DB; attachment matching must use this index's repository.
        index = {
            "metadata": {"repository": "urn:raptor:repo:hexide-bd"},
            "requirements": [
                requirement("REQ-HXB-0001", "A bead MUST name its owner.")
            ],
            "decisions": [],
            "diagnostics": {"issues": [], "summary": {"records": 1}},
        }
        self.index = write(self.d, "hexide-bd-index.json", index)
        provider = self.definitions(
            definition("bead", "bead", "One tracked unit of work."),
            name="provider.definitions.ttl",
        )
        consumer = self.definitions(
            attachment(record=HXB), name="hexide-bd.definitions.ttl"
        )
        for files in ((provider, consumer), (consumer, provider)):
            with (
                self.subTest(files=files),
                mock.patch.object(jj.decidr_client, "call_result", never_called),
            ):
                code, out = self.quality(
                    "--req",
                    "REQ-HXB-0001",
                    "--definitions",
                    files[0],
                    "--definitions",
                    files[1],
                    "--dry-run",
                )
                self.assertEqual(code, 0, out)
                result = out["data"]["results"][0]
                self.assertEqual(
                    result["definitions"],
                    [ref("bead", "bead", "One tracked unit of work.")],
                )
                requests = result["wave"]["requests"]
                self.assertEqual(len(requests), 1)
                self.assertEqual(
                    requests[0]["request"]["state"]["definitions"],
                    [{"term": "bead", "text": "One tracked unit of work."}],
                )
        self.assertFalse((self.d / "sc-agent").exists())

    def test_a_forward_only_attachment_in_the_same_file_is_valid(self):
        path = self.definitions(definition("bead", "bead"), attachment())
        request, _ = self.adr_state("--definitions", path)
        self.assertEqual(
            request["state"]["definitions"],
            [{"term": "bead", "text": "Means something."}],
        )

    def test_consumer_and_provider_are_discovered_together(self):
        folder = self.d / "repo/.sc/judge-jev"
        write(folder, "provider.definitions.ttl", ttl(definition("bead", "bead")))
        write(folder, "consumer.definitions.ttl", ttl(attachment()))
        request, _ = self.adr_state("--repository-root", str(self.d / "repo"))
        self.assertEqual(
            request["state"]["definitions"],
            [{"term": "bead", "text": "Means something."}],
        )

    def test_missing_and_non_exact_targets_are_typed_errors_before_any_model_call(self):
        provider = self.definitions(
            definition("bead", "bead"), name="provider.definitions.ttl"
        )
        for target, load_provider in (("bead", False), ("BEAD", True)):
            consumer = self.definitions(
                attachment(target), name="consumer.definitions.ttl"
            )
            for dry in (True, False):
                with self.subTest(target=target, load_provider=load_provider, dry=dry):
                    flags = ["--definitions", provider] if load_provider else []
                    flags += ["--dry-run"] if dry else []
                    with mock.patch.object(
                        jj.decidr_client, "call_result", never_called
                    ):
                        code, out = self.quality(
                            "--adr",
                            "ADR-T-0001",
                            "--definitions",
                            consumer,
                            *flags,
                            answers=None
                            if dry
                            else {"*": tree_answers("quality-adr.json")},
                        )
                    self.assertEqual(
                        (code, out["error"]["code"]), (2, "DEFINITIONS.NOT_FOUND"), out
                    )
                    for text in (consumer, ATTACHMENT, iri(target)):
                        self.assertIn(text, out["error"]["message"])
                    self.assertIn("--definitions", out["error"]["suggested_action"])
        self.assertFalse((self.d / "sc-agent").exists())

    def test_both_link_directions_form_a_union_and_duplicate_bindings_count_once(self):
        # Preserve legacy multiple incoming links, then add a forward link naming
        # either the same definition or another definition.
        for target in ("a", "b", "c"):
            with self.subTest(target=target):
                path = self.definitions(
                    definition("a", "alpha"),
                    definition("b", "beta"),
                    definition("c", "gamma"),
                    attachment(target),
                    f"d:a jj:attachedTo <{ATTACHMENT}> .\n",
                    f"d:b jj:attachedTo <{ATTACHMENT}> .\n",
                )
                got = jj.load_definition_set([path])
                self.assertIsInstance(got, Ok, got)
                selected = got.value.for_request(ADR)
                self.assertEqual(
                    [d.iri for d in selected],
                    [iri("a"), iri("b")] + ([iri("c")] if target == "c" else []),
                )
                self.assertTrue(all(d.attachments == ((ADR, None),) for d in selected))
                request, _ = self.adr_state("--definitions", path)
                self.assertEqual(len(request["state"]["definitions"]), len(selected))

    def test_duplicate_attachment_iris_in_two_files_refuse_identical_and_different_properties(
        self,
    ):
        provider = self.definitions(
            definition("bead", "bead"), name="provider.definitions.ttl"
        )
        first = self.definitions(attachment(), name="a.definitions.ttl")
        for record in (ADR, OTHER):
            second = self.definitions(
                attachment(record=record), name="b.definitions.ttl"
            )
            for files in ((first, second), (second, first)):
                for dry in (True, False):
                    with self.subTest(record=record, files=files, dry=dry):
                        flags = ["--dry-run"] if dry else []
                        with mock.patch.object(
                            jj.decidr_client, "call_result", never_called
                        ):
                            code, out = self.quality(
                                "--adr",
                                "ADR-T-0001",
                                "--definitions",
                                provider,
                                "--definitions",
                                files[0],
                                "--definitions",
                                files[1],
                                *flags,
                                answers=None
                                if dry
                                else {"*": tree_answers("quality-adr.json")},
                            )
                        self.assertEqual(
                            (code, out["error"]["code"]),
                            (2, "DEFINITIONS.INVALID"),
                            out,
                        )
                        for text in (ATTACHMENT, first, second):
                            self.assertIn(text, out["error"]["message"])
        self.assertFalse((self.d / "sc-agent").exists())

    def test_legacy_attachment_iri_collisions_are_also_refused(self):
        first = self.definitions(
            definition("a", "alpha", "A.", "docs/r.md", (ADR, None)),
            name="a.definitions.ttl",
        )
        # Different definitions, same attachment IRI: this is not the preexisting
        # duplicate-definition failure.
        second = self.definitions(
            definition("b", "beta", "B.", "docs/r.md", (ADR, None)).replace(
                "a:b0", "a:a0"
            ),
            name="b.definitions.ttl",
        )
        code, out = self.quality(
            "--adr",
            "ADR-T-0001",
            "--definitions",
            first,
            "--definitions",
            second,
            "--dry-run",
        )
        self.assertEqual((code, out["error"]["code"]), (2, "DEFINITIONS.INVALID"), out)
        self.assertIn("attachment urn:judge-jev:attachment:a0", out["error"]["message"])

    def test_blank_node_attachment_labels_remain_local_to_each_file(self):
        provider = self.definitions(
            definition("a", "alpha"),
            definition("b", "beta"),
            name="provider.definitions.ttl",
        )
        first = self.definitions(
            attachment("a", node="_:same"), name="a.definitions.ttl"
        )
        second = self.definitions(
            attachment("b", node="_:same", record=OTHER), name="b.definitions.ttl"
        )
        got = jj.load_definition_set([first, second, provider])
        self.assertIsInstance(got, Ok, got)
        self.assertEqual([d.iri for d in got.value.for_request(ADR)], [iri("a")])
        self.assertEqual([d.iri for d in got.value.for_request(OTHER)], [iri("b")])

    def test_forward_attachment_location_is_exact_and_digest_is_unchanged(self):
        provider = self.definitions(
            definition("bead", "bead"), name="provider.definitions.ttl"
        )
        consumer = self.definitions(
            attachment(location="docs/r.md#Heading"), name="consumer.definitions.ttl"
        )
        got = jj.load_definition_set([consumer, provider])
        self.assertIsInstance(got, Ok, got)
        self.assertEqual(got.value.for_request(ADR), [])
        self.assertEqual(got.value.for_request(ADR, "docs/r.md#Other"), [])
        selected = got.value.for_request(ADR, "docs/r.md#Heading")
        self.assertEqual([d.reference() for d in selected], [ref("bead", "bead")])

    def test_forward_attachments_keep_per_file_shapes_and_body_validation(self):
        provider = self.definitions(
            definition("bead", "bead"), name="provider.definitions.ttl"
        )
        base = attachment()
        cases = {
            "literal target": base.replace(f"<{iri('bead')}>", '"bead"'),
            "blank target": base.replace(f"<{iri('bead')}>", "_:bead"),
            "multiple targets": base
            + f"<{ATTACHMENT}> jj:definition <{iri('other')}> .\n",
            "no definition link": base.replace(f" ; jj:definition <{iri('bead')}>", ""),
            "untyped provider subject": base
            + f"<{iri('bead')}> jj:attachedTo <{ATTACHMENT}> .\n",
            "unknown property": base + f'<{ATTACHMENT}> jj:extra "x" .\n',
            "invalid record body": base.replace(f"<{ADR}>", "<urn:other>"),
            "invalid location body": attachment(location="../outside.md"),
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                consumer = self.definitions(text, name="consumer.definitions.ttl")
                code, out = self.quality(
                    "--adr",
                    "ADR-T-0001",
                    "--definitions",
                    provider,
                    "--definitions",
                    consumer,
                    "--dry-run",
                )
                self.assertEqual(
                    (code, out["error"]["code"]), (2, "DEFINITIONS.INVALID"), out
                )
                if name == "untyped provider subject":
                    self.assertIn("AllSubjectsShaped", out["error"]["message"])


class ConsumerDoctor(DoctorCase):
    def test_doctor_resolves_before_warning_about_an_unused_provider(self):
        provider = self.defs(
            definition("bead", "bead"), name="provider.definitions.ttl"
        )
        consumer = self.defs(
            attachment(location="docs/r.md#Heading"), name="consumer.definitions.ttl"
        )
        for files in ((provider, consumer), (consumer, provider)):
            with self.subTest(files=files):
                code, out = self.doctor(*files, "--index", self.index)
                self.assertEqual(
                    (code, out["data"]["errors"], out["data"]["warnings"]),
                    (0, [], []),
                    out,
                )

    def test_doctor_reports_a_dangling_reference_as_a_typed_error(self):
        consumer = self.defs(attachment(), name="consumer.definitions.ttl")
        code, out = self.doctor(consumer, "--index", self.index)
        self.assertEqual(code, 2, out)
        (error,) = out["data"]["errors"]
        self.assertEqual(
            (error["code"], error["file"]), ("DEFINITIONS.NOT_FOUND", consumer)
        )
        for text in (ATTACHMENT, iri("bead")):
            self.assertIn(text, error["message"])

    def test_doctor_refuses_duplicate_attachment_iris(self):
        provider = self.defs(
            definition("bead", "bead"), name="provider.definitions.ttl"
        )
        first = self.defs(attachment(), name="a.definitions.ttl")
        second = self.defs(attachment(), name="b.definitions.ttl")
        code, out = self.doctor(provider, first, second, "--index", self.index)
        self.assertEqual(code, 2, out)
        (error,) = out["data"]["errors"]
        self.assertEqual(error["code"], "DEFINITIONS.INVALID")
        for text in (ATTACHMENT, first, second):
            self.assertIn(text, error["message"])

    def test_resolved_consumer_links_retain_record_location_and_source_warnings(self):
        provider = self.defs(
            definition("bead", "bead", "A.", "docs/missing.md"),
            name="provider.definitions.ttl",
        )
        consumer = self.defs(
            attachment(record=OTHER, location="docs/absent.md"),
            name="consumer.definitions.ttl",
        )
        code, out = self.doctor(provider, consumer, "--index", self.index)
        self.assertEqual(code, 0, out)
        self.assertEqual(
            set(self.codes(out, "warnings")),
            {
                "DEFINITION.RECORD_UNKNOWN",
                "DEFINITION.LOCATION_MISSING",
                "DEFINITION.SOURCE_MISSING",
            },
        )
