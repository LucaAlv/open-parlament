"""Fakt der Woche: the rule as pure functions, the six metrics, the engine
that writes the three tables, the replay and the SVG card.

One test per rule and per edge in the plan's "Failure modes" table
(~/.gstack/projects/LucaAlv-poliwatch/fakt-der-woche-plan.md, D1-D28).
"""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
import unittest.mock
import xml.etree.ElementTree as ET
from datetime import timedelta
from pathlib import Path

import _support  # noqa: F401
import _facts_fixture
import derive
import facts
import persist_store as pulse_store
import speech_kinds
import validate_dip_protocol


REAL_STORE = _support.ROOT / ".context" / "site" / "data" / "open-parlament.sqlite"

def quiet() -> io.StringIO:
    """The engine's progress lines go to stderr in a build; tests keep them."""
    return io.StringIO()


KNAPPSTE = "knappste-abstimmung"
ABWEICHLER = "meiste-abweichler"
DEBATTE = "laengste-debatte"
LAENGSTE = "laengste-rede"
SITZUNG = "laengste-sitzung"
ERSTE = "erste-reden"
AKTIVSTE = "aktivste-abgeordnete"
VORGANG = "meistdiskutierter-vorgang"


def week_specs(count: int, *, start_number: int = 1, wp: int = 21, year: int = 2025, **extra):
    """count consecutive ISO weeks in ``wp``; the longest speech grows with the
    week (1000, 1100, ...) so every week beats all prior ones by default. Only
    the three metrics that need no extra seeding observe on these specs."""
    specs = []
    for index in range(count):
        # Wednesdays from the 3rd ISO week of ``year`` (all on distinct weeks).
        day = facts.date.fromisocalendar(year, 3 + index, 3)
        spec = {
            "document_number": f"{wp}/{start_number + index}",
            "date": day.isoformat(),
            "longest": 1000 + 100 * index,
            "closest": (300 + index, 200),
            # A named topic, the way a real agenda item has one: without it
            # laengste-debatte withholds its card (requires_topic).
            "items": [{"heading": "TOP 1", "proceeding_title": "Haushaltsbegleitgesetz 2027"}],
        }
        spec.update(extra)
        specs.append(spec)
    return specs


def month_specs(count: int, *, start_number: int = 1, wp: int = 21, year: int = 2025, month: int = 1, **extra):
    """count consecutive calendar months in ``wp``, one protocol each (the
    15th, off any month-boundary edge). Each month has a distinguished
    "Fleissig<n>" speaker with 3+n speeches (one more than the month before,
    so every month beats every prior one) on its own Vorgang "Vorgang <n>",
    plus a one-speech "Sockel" row so aktivste-abgeordnete's winner is a
    choice, not the only candidate. meistdiskutierter-vorgang's value (every
    speech on the month's one agenda item, 4+n) grows the same way."""
    specs = []
    for index in range(count):
        leader = f"Fleissig{index}"
        speeches = [(100, leader, f"L{index}-{n}") for n in range(3 + index)]
        speeches.append((100, "Sockel", f"S{index}"))
        spec = {
            "document_number": f"{wp}/{start_number + index}",
            "date": facts.date(year, month, 15).isoformat(),
            "speeches": speeches,
            "items": [{"heading": "TOP 1", "proceeding_title": f"Vorgang {index}"}],
        }
        spec.update(extra)
        specs.append(spec)
        month += 1
        if month > 12:
            month = 1
            year += 1
    return specs



#: A report read under the current cut rule, whole (docs/plans/cut-protocols.md).
WHOLE = {"protocol_cut": None, "cut_rule_version": facts.protocol_cut.CUT_RULE_VERSION}
#: Both sitting times in the XML head, what basis "times" asks for.
TIMES = {"sitzung_start": "09:00", "sitzung_end": "14:08"}


class StoreCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "store.sqlite"

    def seed(self, weeks, **kwargs):
        self.seeded = _facts_fixture.seed_weeks(self.path, weeks, **kwargs)
        self.conn = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        return self.seeded

    def writable(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        self.addCleanup(conn.close)
        return conn

    def compute(self, built=("votes",), registry=facts.REGISTRY, **kwargs):
        kwargs.setdefault("catalog", self.seeded["catalog"])
        return facts.compute(
            self.conn, registry, self.seeded["completeness"], built=set(built), **kwargs
        )

    @staticmethod
    def rows_for(rows, metric_id):
        return [row for row in rows if row["metric_id"] == metric_id]

    def one(self, metric_id, index=0, **kwargs):
        return self.rows_for(self.compute(**kwargs), metric_id)[index]


class RegistryTests(unittest.TestCase):
    def test_the_six_metrics_are_registered_in_tie_rank_order(self) -> None:
        self.assertEqual(
            [metric["id"] for metric in facts.REGISTRY],
            [KNAPPSTE, ABWEICHLER, DEBATTE, LAENGSTE, SITZUNG, ERSTE],
        )
        self.assertEqual([metric["tie_rank"] for metric in facts.REGISTRY], [1, 2, 3, 4, 5, 6])
        facts.validate_registry()

    def test_required_caveats_are_registry_data(self) -> None:
        # D27: these two metrics are misread without their caveat.
        for metric_id in facts.REQUIRED_CAVEATS:
            with self.subTest(metric=metric_id):
                caveat = facts.REGISTRY_BY_ID[metric_id]["caveat"]
                self.assertTrue(caveat and caveat.strip())
        self.assertIn("Gewissensfragen", facts.REGISTRY_BY_ID[ABWEICHLER]["caveat"])
        self.assertIn(facts.COVERAGE_SLOT, facts.REGISTRY_BY_ID[ERSTE]["caveat"])

    def test_a_metric_without_its_required_caveat_is_rejected(self) -> None:
        stripped = tuple(
            {**metric, "caveat": None} if metric["id"] == ABWEICHLER else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.validate_registry(stripped)
        self.assertIn(ABWEICHLER, str(ctx.exception))

    def test_sql_sha256_tracks_the_statement(self) -> None:
        metric = facts.REGISTRY_BY_ID[LAENGSTE]
        changed = {**metric, "sql": metric["sql"] + "\nORDER BY s.id"}
        self.assertNotEqual(facts.sql_sha256(metric), facts.sql_sha256(changed))

    def test_the_two_monthly_metrics_are_registered_after_the_six_weekly_ones(self) -> None:
        self.assertEqual([metric["id"] for metric in facts.MONTHLY_REGISTRY], [AKTIVSTE, VORGANG])
        self.assertEqual([metric["tie_rank"] for metric in facts.MONTHLY_REGISTRY], [7, 8])
        for metric in facts.MONTHLY_REGISTRY:
            self.assertEqual(metric["period_kind"], "month")
            self.assertEqual(metric["aggregation"], "grouped_extreme")
            self.assertEqual(metric["min_history_weeks"], facts.MIN_HISTORY_MONTHS)
        self.assertEqual(facts.ALL_REGISTRY, facts.REGISTRY + facts.MONTHLY_REGISTRY)
        # REGISTRY_BY_ID resolves any row back to its metric - card rendering
        # and the page's citation resolvers need a monthly row's metric too.
        self.assertEqual(set(facts.REGISTRY_BY_ID), {m["id"] for m in facts.ALL_REGISTRY})
        facts.validate_registry(facts.ALL_REGISTRY)

    def test_tie_rank_and_id_uniqueness_spans_both_registries(self) -> None:
        # D24A: validate_registry's uniqueness check spans every metric, not
        # just the weekly six, once the two registries are combined the way
        # compute_and_store's production call site does.
        with self.assertRaises(facts.FactsError):
            facts.validate_registry(facts.REGISTRY + facts.MONTHLY_REGISTRY + ({**facts.MONTHLY_REGISTRY[0]},))

    def test_a_metric_with_no_direction_is_rejected(self) -> None:
        broken = tuple(
            {**metric, "direction": "sideways"} if metric["id"] == LAENGSTE else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.validate_registry(broken)
        self.assertIn(LAENGSTE, str(ctx.exception))

    def test_a_metric_with_no_aggregation_is_rejected(self) -> None:
        broken = tuple(
            {**metric, "aggregation": "median"} if metric["id"] == LAENGSTE else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.validate_registry(broken)
        self.assertIn(LAENGSTE, str(ctx.exception))

    def test_a_metric_with_no_coverage_domain_is_rejected(self) -> None:
        broken = tuple(
            {**metric, "coverage": "debates"} if metric["id"] == LAENGSTE else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.validate_registry(broken)
        self.assertIn(LAENGSTE, str(ctx.exception))

    def test_a_topic_requiring_metric_whose_receipt_names_no_agenda_item_is_rejected(self) -> None:
        broken = tuple(
            {**metric, "requires_topic": True, "receipt": "vote"} if metric["id"] == LAENGSTE else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.validate_registry(broken)
        self.assertIn(LAENGSTE, str(ctx.exception))


class ReceiptsTests(unittest.TestCase):
    def test_an_unknown_receipt_kind_is_rejected(self) -> None:
        metric = {**facts.REGISTRY_BY_ID[LAENGSTE], "receipt": "bogus"}
        observation = facts.Observation(value=1.0, denominator=None, row={"id": "1"}, week_n=1)
        with self.assertRaises(facts.FactsError) as ctx:
            facts.receipts(metric, observation)
        self.assertIn(LAENGSTE, str(ctx.exception))
        self.assertIn("bogus", str(ctx.exception))


class SittingWeekTests(StoreCase):
    def test_wahlperiode_from_document_number(self) -> None:
        self.assertEqual(facts.wahlperiode("21/94"), 21)
        self.assertEqual(facts.wahlperiode("20/14"), 20)

    def test_two_protocols_in_one_iso_week_form_one_week(self) -> None:
        self.seed(
            [
                {"document_number": "21/91", "date": "2026-09-08", "longest": 500},
                {"document_number": "21/92", "date": "2026-09-09", "longest": 900},
            ]
        )
        weeks = facts.sitting_weeks(facts.load_protocols(self.conn))
        self.assertEqual(len(weeks), 1)
        self.assertEqual(weeks[0].key, (2026, 37))  # pregate-literal: EXPORT_FORMAT=37 an ISO week number, not the constant
        self.assertEqual(weeks[0].wahlperiode, 21)
        self.assertEqual(weeks[0].period_kind, "week")
        self.assertEqual(weeks[0].period_key, "2026-W37")
        self.assertEqual([p["document_number"] for p in weeks[0].protocols], ["21/91", "21/92"])

    def test_malformed_document_number_names_the_protocol(self) -> None:
        with self.assertRaises(facts.FactsError) as ctx:
            facts.sitting_weeks([{"id": "p1", "document_number": "Plenarprotokoll 21", "date": "2026-09-08"}])
        self.assertIn("Plenarprotokoll 21", str(ctx.exception))

    def test_every_row_carries_its_period(self) -> None:
        self.seed(week_specs(2))
        for row in self.compute():
            self.assertEqual(row["period_kind"], "week")
            self.assertEqual(row["period_key"], f"{row['iso_year']}-W{row['iso_week']:02d}")


class SittingMonthTests(StoreCase):
    def test_two_protocols_in_one_month_form_one_month(self) -> None:
        self.seed(
            [
                {"document_number": "21/91", "date": "2026-06-08", "longest": 500},
                {"document_number": "21/92", "date": "2026-06-22", "longest": 900},
            ]
        )
        months = facts.sitting_months(facts.load_protocols(self.conn))
        self.assertEqual(len(months), 1)
        self.assertEqual(months[0].key, (2026, 6))
        self.assertEqual(months[0].wahlperiode, 21)
        self.assertEqual(months[0].period_kind, "month")
        self.assertEqual(months[0].period_key, "2026-06")
        self.assertEqual([p["document_number"] for p in months[0].protocols], ["21/91", "21/92"])

    def test_a_sitting_week_spanning_two_months_lands_each_protocol_in_its_own(self) -> None:
        # 2022-W22 on the real store spans 2022-05/2022-06 (2022-05-30 Monday
        # to 2022-06-05 Sunday): a month is built from each protocol's own
        # date, never from sitting_weeks(), so the split never merges or
        # drops a protocol.
        self.seed(
            [
                {"document_number": "21/1", "date": "2022-05-30", "longest": 500},
                {"document_number": "21/2", "date": "2022-06-01", "longest": 500},
            ]
        )
        weeks = facts.sitting_weeks(facts.load_protocols(self.conn))
        self.assertEqual(len(weeks), 1)
        months = facts.sitting_months(facts.load_protocols(self.conn))
        self.assertEqual({m.key for m in months}, {(2022, 5), (2022, 6)})

    def test_a_month_spanning_two_wahlperioden_takes_the_majority(self) -> None:
        # The real store's own case: WP20's last two sittings and WP21's
        # constituting sitting all fall in March 2025.
        self.seed(
            [
                {"document_number": "20/213", "date": "2025-03-13", "longest": 500},
                {"document_number": "20/214", "date": "2025-03-18", "longest": 500},
                {"document_number": "21/1", "date": "2025-03-25", "longest": 500},
            ]
        )
        months = facts.sitting_months(facts.load_protocols(self.conn))
        self.assertEqual(len(months), 1)
        self.assertEqual(months[0].wahlperiode, 20)

    def test_a_tied_month_takes_the_latest_protocols_wahlperiode(self) -> None:
        self.seed(
            [
                {"document_number": "20/213", "date": "2025-03-13", "longest": 500},
                {"document_number": "21/1", "date": "2025-03-25", "longest": 500},
            ]
        )
        months = facts.sitting_months(facts.load_protocols(self.conn))
        self.assertEqual(months[0].wahlperiode, 21)

    def test_malformed_date_names_the_protocol(self) -> None:
        with self.assertRaises(facts.FactsError) as ctx:
            facts.sitting_months([{"id": "p1", "document_number": "21/1", "date": None}])
        self.assertIn("21/1", str(ctx.exception))

    def test_every_monthly_row_carries_its_period_with_no_iso_week(self) -> None:
        self.seed(month_specs(7))
        for row in self.compute(registry=facts.MONTHLY_REGISTRY):
            self.assertEqual(row["period_kind"], "month")
            self.assertIsNone(row["iso_year"])
            self.assertIsNone(row["iso_week"])
            self.assertRegex(row["period_key"], r"^\d{4}-\d{2}$")


# ---------------------------------------------------------------------------
# T10: one test per metric, pinning its observation and its receipt.
# ---------------------------------------------------------------------------


class KnappsteAbstimmungTests(StoreCase):
    def test_observation_and_receipt(self) -> None:
        seeded = self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "votes": [(300, 200, "weit"), (251, 249, "knapp")],
                }
            ]
        )
        row = self.one(KNAPPSTE)
        self.assertAlmostEqual(row["value"], 2 / 500)
        self.assertEqual(row["denominator"], 500)
        self.assertEqual(row["week_n"], 2)
        self.assertEqual(row["citation"]["title"], "knapp")
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["official_url"], r["position"]) for r in row["receipts"]],
            [("vote", "21/1", f"https://example.test/abstimmung/{seeded['vote_ids']['21/1'][1]}", 0)],
        )

    def test_week_without_a_vote_yields_no_observation(self) -> None:
        self.seed(
            [{"document_number": "21/1", "date": "2025-03-25", "unlinked_votes": [(300, 299, "lose")]}]
        )
        row = self.one(KNAPPSTE)
        self.assertIsNone(row["value"])
        self.assertEqual(row["week_n"], 0)
        self.assertEqual(row["eligible"], 0)

    def test_vote_with_zero_denominator_is_excluded(self) -> None:
        self.seed(
            [{"document_number": "21/1", "date": "2025-03-25", "votes": [(0, 0, "leer"), (300, 200, "voll")]}]
        )
        row = self.one(KNAPPSTE)
        self.assertEqual(row["week_n"], 1)
        self.assertAlmostEqual(row["value"], 100 / 500)

    def test_receipts_cite_the_votes_documents_after_the_vote_itself_in_number_order(self) -> None:
        # receipts() (kind "vote") appends every vote_documents row after the
        # vote at position 0, ordered by number as Wahlperiode/number (21/999
        # before 21/1000, against both text and id order) -- never seeded by
        # week_specs/_facts_fixture, so this is the only test that exercises
        # facts.vote_documents() and the "document" branch of receipts() at all.
        seeded = self.seed(
            [{"document_number": "21/1", "date": "2025-03-25", "votes": [(251, 249, "knapp")]}]
        )
        vote_id = seeded["vote_ids"]["21/1"][0]
        conn = self.writable()
        conn.execute(
            "INSERT INTO documents(id, herausgeber, document_number, url, created_at, updated_at) "
            "VALUES (2, 'BT', '21/999', 'https://www.bundestag.de/drucksache/999', 't', 't')"
        )
        conn.execute(
            "INSERT INTO documents(id, herausgeber, document_number, url, created_at, updated_at) "
            "VALUES (1, 'BT', '21/1000', 'https://www.bundestag.de/drucksache/1000', 't', 't')"
        )
        conn.execute("INSERT INTO vote_documents(vote_id, document_id, rank) VALUES (?, 2, 2)", (vote_id,))
        conn.execute("INSERT INTO vote_documents(vote_id, document_id, rank) VALUES (?, 1, 1)", (vote_id,))
        conn.commit()
        row = self.one(KNAPPSTE)
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["official_url"], r["position"]) for r in row["receipts"]],
            [
                ("vote", "21/1", f"https://example.test/abstimmung/{vote_id}", 0),
                ("document", "21/999", "https://www.bundestag.de/drucksache/999", 1),
                ("document", "21/1000", "https://www.bundestag.de/drucksache/1000", 2),
            ],
        )


class MeisteAbweichlerTests(StoreCase):
    # The member lists stand for whole groups and the totals are their sums
    # (the fixture derives each group's counts from them), so
    # derive.vote_abweichler_count has a number: SPD 2 no, 1 yes; CDU/CSU 2 yes,
    # 1 no; a Mehrheitsvotum in both, one counter-vote each.
    VOTE = {
        "yes": 4,
        "no": 3,
        "abstain": 1,
        "absent": 1,
        "title": "Gewissensfrage",
        "leading": {"SPD": "no", "CDU/CSU": "yes", "fraktionslos": "no"},
        "members": [
            ("Treue Sozialdemokratin", "SPD", "no"),
            ("Zweite Treue Sozialdemokratin", "SPD", "no"),
            ("Abweichender Sozialdemokrat", "SPD", "yes"),
            ("Enthaltende Sozialdemokratin", "SPD", "abstain"),
            ("Fehlender Sozialdemokrat", "SPD", "absent"),
            ("Christdemokratin", "CDU/CSU", "yes"),
            ("Zweiter Christdemokrat", "CDU/CSU", "yes"),
            ("Abweichende Christdemokratin", "CDU/CSU", "no"),
            ("Fraktionslose Abgeordnete", "fraktionslos", "yes"),
        ],
    }

    def test_observation_counts_only_counter_votes_inside_a_fraktion(self) -> None:
        seeded = self.seed(
            [{"document_number": "21/1", "date": "2025-03-25", "votes": [self.VOTE]}]
        )
        row = self.one(ABWEICHLER)
        # Two counter-votes. The Enthaltung and the Abwesenheit are not a
        # counter-vote, and "fraktionslos" has no Fraktionslinie to break.
        self.assertEqual(row["value"], 2)
        # Denominator: the members who cast a yes or a no.
        self.assertEqual(row["denominator"], 7)
        self.assertEqual(row["citation"]["title"], "Gewissensfrage")
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["position"]) for r in row["receipts"]],
            [("vote", "21/1", 0)],
        )
        self.assertEqual(seeded["vote_ids"]["21/1"], [row["citation"]["id"]])

    def test_the_fixture_count_is_derives_count_over_the_stored_rows(self) -> None:
        # A member of a group without a fraction row (CDU/CSU here) leaves the
        # vote with no countable Abweichler: derive gives NULL, where summing
        # the members' flags gave the SPD's one.
        vote = {
            "yes": 1, "no": 2, "title": "Teilweise",
            "leading": {"SPD": "no"},
            "members": [
                ("Treue Sozialdemokratin", "SPD", "no"),
                ("Zweite Treue", "SPD", "no"),
                ("Abweichender Sozialdemokrat", "SPD", "yes"),
                ("Christdemokrat", "CDU/CSU", "yes"),
            ],
        }
        self.seed([{"document_number": "21/1", "date": "2025-03-25", "votes": [vote]}])
        stored = pulse_store.stored_vote_groups(self.conn, self.seeded["vote_ids"]["21/1"][0])
        self.assertIsNone(derive.vote_abweichler_count(stored))
        self.assertIsNone(self.one(ABWEICHLER)["value"])

    def test_vote_without_member_rows_yields_no_observation(self) -> None:
        self.seed([{"document_number": "21/1", "date": "2025-03-25", "closest": (300, 200)}])
        row = self.one(ABWEICHLER)
        self.assertIsNone(row["value"])
        self.assertEqual(row["week_n"], 0)


class LaengsteDebatteTests(StoreCase):
    def test_observation_sums_one_agenda_item_and_cites_the_proceeding_title(self) -> None:
        seeded = self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "items": [
                        {"heading": "TOP 1", "proceeding_title": "Haushaltsbegleitgesetz 2027"},
                        {"heading": "TOP 2"},
                    ],
                    "speeches": [
                        {"char_count": 300, "speaker": "Ada Lovelace", "rede_id": "IDA", "item": 0},
                        {"char_count": 600, "speaker": "Karl Marx", "rede_id": "IDB", "item": 0},
                        {"char_count": 500, "speaker": "Ada Lovelace", "rede_id": "IDC", "item": 1},
                    ],
                }
            ]
        )
        row = self.one(DEBATTE)
        self.assertEqual(row["value"], 900)
        self.assertEqual(row["denominator"], 2)
        self.assertEqual(row["week_n"], 2)
        self.assertEqual(row["citation"]["id"], seeded["agenda_item_ids"]["21/1"][0])
        self.assertEqual(row["citation"]["topic"], "Haushaltsbegleitgesetz 2027")
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["page"], r["page_quadrant"]) for r in row["receipts"]],
            [("agenda_item", "21/1", 2001, "A")],
        )

    def test_topic_falls_back_to_the_stripped_heading(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "items": [{"heading": "Beratung des Antrags der Fraktion der SPD Bezahlbares Wohnen"}],
                    "speeches": [{"char_count": 400, "speaker": "Ada Lovelace", "rede_id": "IDA"}],
                }
            ]
        )
        citation = self.one(DEBATTE)["citation"]
        self.assertTrue(citation["topic"])
        self.assertNotIn("Beratung des Antrags", citation["topic"])

    def test_an_item_without_a_topic_says_so(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "items": [{"heading": None}],
                    "speeches": [{"char_count": 400, "speaker": "Ada Lovelace", "rede_id": "IDA"}],
                }
            ]
        )
        self.assertIsNone(self.one(DEBATTE)["citation"]["topic"])


class LaengsteRedeTests(StoreCase):
    def test_observation_receipt_and_topic(self) -> None:
        seeded = self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "items": [{"heading": "TOP 1", "proceeding_title": "Gesetz über die Feststellung"}],
                    "speeches": [(900, "Ada Lovelace", "ID2100100"), (100, "Karl Marx", "ID2100200")],
                }
            ]
        )
        row = self.one(LAENGSTE)
        self.assertEqual(row["value"], 900)
        self.assertEqual(row["citation"]["display_name"], "Ada Lovelace")
        self.assertEqual(row["citation"]["fraktion"], "SPD")
        self.assertEqual(row["citation"]["topic"], "Gesetz über die Feststellung")
        self.assertEqual(row["citation"]["id"], seeded["speech_ids"]["21/1"][0])
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["rede_id"], r["page"], r["page_quadrant"]) for r in row["receipts"]],
            [("speech", "21/1", "ID2100100", None, None)],
        )

    def test_synthetic_rede_id_falls_back_to_the_page_anchor(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/2",
                    "date": "2025-04-02",
                    "speeches": [(950, "Ada Lovelace", None), (100, "Karl Marx", "ID2200200")],
                }
            ]
        )
        self.assertEqual(
            [(r["rede_id"], r["page"], r["page_quadrant"]) for r in self.one(LAENGSTE)["receipts"]],
            [(None, 1001, "B")],
        )

    def test_null_mp_id_speech_is_excluded(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "speeches": [(9000, None, "IDNULL"), (400, "Ada Lovelace", "IDADA")],
                }
            ]
        )
        row = self.one(LAENGSTE)
        self.assertEqual(row["value"], 400)
        self.assertEqual(row["week_n"], 1)

    def test_row_level_tie_cites_the_lowest_id(self) -> None:
        seeded = self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "speeches": [(700, "Ada Lovelace", "IDA"), (700, "Karl Marx", "IDB")],
                    "votes": [(300, 200, "erste"), (300, 200, "zweite")],
                }
            ]
        )
        rows = self.compute()
        self.assertEqual(self.rows_for(rows, LAENGSTE)[0]["citation"]["id"], min(seeded["speech_ids"]["21/1"]))
        self.assertEqual(self.rows_for(rows, KNAPPSTE)[0]["citation"]["id"], seeded["vote_ids"]["21/1"][0])


class LaengsteSitzungTests(StoreCase):
    def test_observation_wraps_past_midnight_and_cites_the_protocol(self) -> None:
        self.seed(
            [
                # 9:00 to 01:30 the next morning, single-digit hour as the store
                # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
                # spells it for 2022's protocols: 16 h 30 min.  # pregate-literal: EXPORT_FORMAT=16 a duration in the comment (16 h 30 min), not the export format
                {"document_number": "21/1", "date": "2025-03-25", "sitzung": ("9:00", "01:30")},
                {"document_number": "21/2", "date": "2025-03-26", "sitzung": ("09:00", "14:08")},  # pregate-literal: EXPORT_FORMAT=26 a sitting date (2025-03-26), not the export format
            ]
        )
        row = self.one(SITZUNG)
        self.assertEqual(row["value"], 990)
        self.assertEqual(row["week_n"], 2)
        self.assertEqual(row["citation"]["document_number"], "21/1")
        self.assertEqual(row["citation"]["sitzung_end"], "01:30")  # pregate-literal: EXPORT_FORMAT=30 a time of day (01:30), not the export format
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["official_url"], r["position"]) for r in row["receipts"]],
            [("protocol", "21/1", "https://example.test/p1.pdf", 0)],
        )

    def test_protocol_without_times_yields_no_observation(self) -> None:
        self.seed([{"document_number": "21/1", "date": "2025-03-25"}])
        row = self.one(SITZUNG)
        self.assertIsNone(row["value"])
        self.assertEqual(row["week_n"], 0)


class CoverageCaveatTests(StoreCase):
    # Value (plan 2.8): protects=the erste-reden caveat names the store's real coverage start
    # instead of a fixed "seit Januar 2022"; fails_when=the date stays hard-coded or a WP that
    # starts at protocol 1 is named by month; seam=facts.coverage_label + card_caveat.
    def test_the_erste_reden_caveat_names_the_coverage_start(self) -> None:
        self.seed(week_specs(2, wp=20, start_number=14, year=2022))
        self.assertEqual(facts.coverage_label(self.conn), "seit Januar 2022")
        row = {"metric_id": ERSTE, "coverage_label": "seit Beginn der 18. Wahlperiode"}
        self.assertEqual(
            facts.card_caveat(row),
            "Erste Rede in unserer Abdeckung seit Beginn der 18. Wahlperiode, nicht zwingend die erste Rede im Bundestag.",
        )
        self.assertEqual(
            facts.card_caveat({"metric_id": ERSTE}),
            "Erste Rede in unserer Abdeckung, nicht zwingend die erste Rede im Bundestag.",
        )

    def test_a_store_from_protocol_one_is_covered_from_the_start_of_its_wahlperiode(self) -> None:
        self.seed(week_specs(2, wp=21, start_number=1, year=2025))
        self.assertEqual(facts.coverage_label(self.conn), "seit Beginn der 21. Wahlperiode")

    # Value (review 2026-11-01): protects=the stored and exported fact_metrics.caveat (Daten
    # download fact_metrics-local.csv.gz) carries the filled caveat the cards show; fails_when=the
    # raw "{abdeckung}" template is written to the store; seam=facts.compute_and_store.
    def test_the_stored_caveat_has_its_coverage_slot_filled(self) -> None:
        self.seed(week_specs(2, wp=20, start_number=14, year=2022))
        conn = self.writable()
        facts.compute_and_store(conn, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet())
        caveats = dict(conn.execute("SELECT id, caveat FROM fact_metrics"))
        self.assertFalse([metric for metric, caveat in caveats.items() if facts.COVERAGE_SLOT in str(caveat or "")])
        self.assertEqual(
            caveats[ERSTE],
            "Erste Rede in unserer Abdeckung seit Januar 2022, nicht zwingend die erste Rede im Bundestag.",
        )


class ErsteRedenTests(StoreCase):
    # The live store splits one person across an "aw:" and an "xml:" mps row
    # that share their xml_redner_id (D25's assumption re-checked on the
    # 2026-09-19 store: 314 display names are split). Grouping by mps.id would
    # make the second row look like a debutant.
    PEOPLE = {
        "wiese-aw": {
            "display_name": "Dirk Wiese",
            "party": "SPD",
            "identity_key": "aw:78913",
            "xml_redner_id": "11004444",
        },
        "wiese-xml": {
            "display_name": "Dirk Wiese",
            "party": "SPD",
            "identity_key": "xml:11004444",
            "xml_redner_id": "11004444",
        },
    }

    def seed_two_weeks(self):
        return self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "speeches": [(500, "wiese-aw", "IDW1"), (100, "Karl Marx", "IDK1")],
                },
                {
                    "document_number": "21/2",
                    "date": "2025-04-02",
                    "speeches": [(400, "wiese-xml", "IDW2")],
                },
            ],
            people=self.PEOPLE,
        )

    def test_counts_debutants_and_cites_every_first_speech(self) -> None:
        seeded = self.seed_two_weeks()
        first, second = self.rows_for(self.compute(), ERSTE)
        self.assertEqual(first["value"], 2)
        self.assertEqual(first["week_n"], 2)
        self.assertEqual(first["citation"]["speakers"], ["Karl Marx", "Dirk Wiese"])
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["rede_id"], r["position"]) for r in first["receipts"]],
            [("speech", "21/1", "IDK1", 0), ("speech", "21/1", "IDW1", 1)],
        )
        self.assertEqual(min(seeded["speech_ids"]["21/1"]), first["citation"]["id"])
        # Week 2 has no debutant: the second mps row is the same person. A
        # fully-measured zero is a real observation (0 Erste Reden), not
        # "unmeasured" - it must count toward the metric's history/baseline
        # like any other week, or every later week's percentile is computed
        # against a population missing its quiet weeks.
        self.assertEqual(second["value"], 0.0)
        self.assertEqual(second["week_n"], 0)
        # Not "no observation" (WITHHELD_NO_OBSERVATION) - it was measured,
        # there just isn't 8 weeks of history yet to compare it against.
        self.assertEqual(second["withheld"], facts.WITHHELD_NOT_COMPARABLE)
        self.assertEqual(second["citation"]["speakers"], [])

    # Value: protects=the debut Rede of a day with two sittings is the one in the earlier sitting by number; fails_when=the tie-break sorts protocol numbers as text, so "21/10" beats "21/9"; why_new=every other debut case has one sitting per day; seam=none
    def test_two_sittings_on_one_day_debut_in_the_earlier_one_by_number(self) -> None:
        self.seed(
            [
                {"document_number": "21/10", "date": "2025-04-02", "speeches": [(100, "Ada Lovelace", "ID10")]},
                {"document_number": "21/9", "date": "2025-04-02", "speeches": [(100, "Ada Lovelace", "ID9")]},
            ]
        )
        (row,) = self.rows_for(self.compute(), ERSTE)
        self.assertEqual(row["value"], 1)
        self.assertEqual([(r["document_number"], r["rede_id"]) for r in row["receipts"]], [("21/9", "ID9")])

    def test_a_zero_debut_week_still_counts_toward_a_later_weeks_baseline(self) -> None:
        # The adversarial-review repro: eight complete weeks with debutants,
        # then a genuinely quiet week, then a ninth debut week. The quiet
        # week must be present in history so baseline_count reaches 9 (not
        # 8), and the ninth week's percentile is computed against a
        # population that includes the zero.
        weeks = [
            {
                "document_number": f"21/{i + 1}",
                "date": facts.date.fromisocalendar(2025, 3 + i, 3).isoformat(),
                "speeches": [(500, f"Debut{i}", f"ID{i}")],
            }
            for i in range(8)
        ]
        weeks.append(
            {
                "document_number": "21/9",
                "date": facts.date.fromisocalendar(2025, 11, 3).isoformat(),
                "speeches": [(500, "Debut0", "IDrepeat")],  # same speaker as week 0: no debut
            }
        )
        weeks.append(
            {
                "document_number": "21/10",
                "date": facts.date.fromisocalendar(2025, 12, 3).isoformat(),
                "speeches": [(500, "DebutLast", "IDlast")],
            }
        )
        self.seed(weeks)
        rows = self.rows_for(self.compute(), ERSTE)
        quiet, last = rows[8], rows[9]
        self.assertEqual(quiet["value"], 0.0)
        self.assertEqual(last["baseline_count"], 9)
        self.assertEqual(last["value"], 1.0)
        # 1 debut beats exactly 1 of the 9 priors (the quiet week's 0; the
        # other eight are also 1, so not "beaten" on a strict >) -> 1/9. If
        # the quiet week had been dropped from history instead (the bug),
        # baseline_count would be 8 and percentile 0/8 = 0.0: a different,
        # wrong number, not just a missing one.
        self.assertEqual(last["percentile"], 1 / 9)

    def test_grouping_by_mps_id_would_double_count_the_split_person(self) -> None:
        self.seed_two_weeks()
        split = self.conn.execute(
            "SELECT COUNT(*) FROM mps WHERE xml_redner_id = '11004444'"
        ).fetchone()[0]
        self.assertEqual(split, 2)

    # --- ADR 0005 "Facts": a withheld Rede counts as a person's Rede for the debut ---

    def withheld_people(self):
        return [
            {"document_number": "21/1", "date": "2025-03-25", "speeches": [(100, "Karl Marx", "IDK1")]},
            {"document_number": "21/2", "date": "2025-04-08",
             "speeches": [(100, "Ada Lovelace", "IDA2"), (100, "Grace Hopper", "IDG2")]},
        ]

    def debut_rows(self):
        """The metric's rows with every sitting judged complete: these tests
        are about who debuts, not about the gap a withheld Rede opens."""
        complete = {n: {"votes": True, "speeches": True} for n in self.seeded["completeness"]}
        return self.rows_for(facts.compute(self.conn, facts.REGISTRY, complete, catalog=self.seeded["catalog"]), ERSTE)

    def debut_values(self):
        return [row["value"] for row in self.debut_rows()]

    # Value: protects=a person whose first Rede in our coverage is withheld posts no debut later (ADR 0005, owner decision 2); fails_when=erste-reden ranks only stored speeches, so Ada's first stored Rede in week 2 reads as her debut; why_new=no erste-reden test seeds withheld_units; seam=the metric SQL
    def test_a_withheld_first_rede_removes_the_person_from_every_debut_count(self) -> None:
        weeks = self.withheld_people()
        self.seed(weeks)
        self.assertEqual(self.debut_values(), [1, 2])
        self.fresh_store()
        weeks[0]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDA1", "sequence": 5}]
        self.seed(weeks)
        first, second = self.debut_rows()
        self.assertEqual((first["value"], second["value"]), (1, 1))
        self.assertEqual(second["citation"]["speakers"], ["Grace Hopper"])

    # Value: protects=v5: a withheld unit known not to be a Rede (a Beitrag, a Rede zu Protokoll, a procedural unit, the
    #   rest of another Rede) leaves its speaker's debut, while an undecided one (unreviewed) still drops it as a withheld
    #   Rede does (ADR 0005: drop a debut rather than post a false one); fails_when=the withheld branch counts every
    #   withheld unit (Straetmanns 19/12, Münz 19/14 lose their debut to a withheld Beitrag) or drops the unreviewed
    #   ones, or a value of validate_dip_protocol.WOULD_BE_VALUES is placed on neither side (a new Rede-like status
    #   joins the list unseen and posts a debut the unit precedes); why_new=erste-reden's withheld filter is an allow-list
    #   (TODOS.md, 2026-12-07); seam=the metric SQL
    def test_a_withheld_unit_counts_as_a_first_rede_only_as_a_rede_or_undecided(self) -> None:
        cases = (("beitrag", [1, 2]), ("zu_protokoll", [1, 2]), ("procedural", [1, 2]),
                 ("own_words", [1, 2]), ("unreviewed", [1, 1]), ("speech", [1, 1]))
        values = [would_be for would_be, _expected in cases]
        self.assertEqual(len(values), len(set(values)))
        self.assertEqual(set(values), set(validate_dip_protocol.WOULD_BE_VALUES))
        self.assertEqual({would_be for would_be, expected in cases if expected == [1, 1]},
                         set(facts.ERSTE_REDEN_WITHHELD))
        for would_be, expected in cases:
            with self.subTest(would_be):
                self.fresh_store()
                weeks = self.withheld_people()
                weeks[0]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDA1", "sequence": 5,
                                         "would_be": would_be}]
                self.seed(weeks)
                self.assertEqual(self.debut_values(), expected)

    # Value: protects=v6: a whole Rede of another speaker nested in a withheld unit, which the unit's entry reads as one
    #   (withheld_turns.would_be speech), counts as an earlier Rede of that speaker, so it drops a later false debut
    #   (Korte, 18/2 ID1800202300 marker 3, 2013-W51); a turn read otherwise or not read leaves it (owner decision
    #   2026-12-14); fails_when=erste-reden reads withheld_units alone; why_new=TODOS.md "A withheld unit's nested Reden
    #   and Beiträge count nowhere"; seam=the metric SQL
    def test_a_nested_rede_in_a_withheld_unit_counts_as_a_first_rede_of_its_speaker(self) -> None:
        for would_be, expected in (("speech", [1, 1]), ("beitrag", [1, 2]), ("own_words", [1, 2]), (None, [1, 2])):
            with self.subTest(would_be):
                self.fresh_store()
                weeks = self.withheld_people()
                weeks[0]["withheld"] = [{"redner_id": "x-Karl Marx", "rede_id": "IDK0", "sequence": 5,
                                         "turns": [{"redner_id": "x-Ada Lovelace", "marker": 2, "would_be": would_be}]}]
                self.seed(weeks)
                self.assertEqual(self.debut_values(), expected)

    # Value: protects=the values erste-reden counts as an earlier Rede name live would_be values, and a would-be Rede is
    #   one of them; fails_when=a Rede status is renamed in speech_kinds.REDE_STATUS while the tuple keeps the old string,
    #   so the filter matches nothing and a withheld Rede's speaker posts a false debut; why_new=erste-reden's withheld
    #   filter is an allow-list (TODOS.md, 2026-12-07); seam=none
    def test_every_value_counted_as_an_earlier_rede_is_a_would_be_value(self) -> None:
        self.assertLessEqual(set(facts.ERSTE_REDEN_WITHHELD), set(validate_dip_protocol.WOULD_BE_VALUES))
        self.assertIn(speech_kinds.REDE_STATUS[None], facts.ERSTE_REDEN_WITHHELD)

    # Value: protects="on or before" is the metric's own order, so a withheld Rede later the same day leaves the debut; fails_when=the withheld union ranks by day only or puts withheld rows first; why_new=the edge the plan names; seam=the metric SQL
    def test_a_withheld_rede_after_the_stored_first_one_leaves_the_debut(self) -> None:
        for label, withheld, expected in (
            ("later in the same item", {"sequence": 5, "item": 0}, [1]),
            ("in an earlier item of the same sitting", {"sequence": 1, "item": 0}, [0]),
        ):
            with self.subTest(label):
                self.fresh_store()
                speech_item = 0 if label.startswith("later") else 1
                self.seed([{
                    "document_number": "21/1", "date": "2025-03-25",
                    "items": [{}, {}],
                    "speeches": [{"char_count": 100, "speaker": "Ada Lovelace", "rede_id": "IDA1", "item": speech_item}],
                    "withheld": [{"redner_id": "x-Ada Lovelace", "rede_id": "IDA0", **withheld}],
                }])
                self.assertEqual(self.debut_values(), expected)

    # --- docs/plans/cut-protocols.md step 4: a Rede DIP lists after a cut file's last <rede> ---

    def unprinted(self, number, speaker, page=999, kind="rede"):
        conn = self.writable()
        protocol_id = self.seeded["protocol_ids"][number]
        mp_id = self.seeded["mp_ids"].get(speaker)
        conn.execute(
            "INSERT INTO unprinted_contributions(id, protocol_id, dip_activity_id, kind, mp_id, dip_person_id, speaker,"
            " page, page_quadrant, created_at, updated_at) VALUES (?, ?, ?, ?, ?, NULL, ?, ?, 'A', 'now', 'now')",
            (f"u-{number}-{speaker}-{kind}", protocol_id, f"a-{speaker}-{kind}", kind, mp_id, speaker, page))
        conn.commit()

    # Value: protects=a person whose first Rede lies in the part a cut file does not print posts no debut later (the
    #   seven of 21/14, 21/31 and 21/47); fails_when=erste-reden reads printed Reden only and 2025-W28 stays too high;
    #   why_new=step 4; seam=the metric SQL
    def test_an_unprinted_first_rede_removes_the_person_from_every_debut_count(self) -> None:
        self.seed(self.withheld_people())
        self.unprinted("21/1", "Ada Lovelace")
        first, second = self.debut_rows()
        self.assertEqual((first["value"], second["value"]), (1, 1))
        self.assertEqual(second["citation"]["speakers"], ["Grace Hopper"])

    def test_an_unprinted_rede_ranks_after_every_printed_rede_of_its_sitting(self) -> None:
        self.seed(self.withheld_people())
        self.unprinted("21/2", "Ada Lovelace", page=1)
        self.assertEqual(self.debut_values(), [1, 2])

    def test_an_unprinted_zu_protokoll_or_unbound_entry_binds_no_one(self) -> None:
        self.seed(self.withheld_people())
        self.unprinted("21/1", "Ada Lovelace", kind="zu_protokoll")
        self.unprinted("21/1", "Nobody Known")
        self.assertEqual(self.debut_values(), [1, 2])

    def test_erste_reden_is_at_version_6(self) -> None:
        self.assertEqual(facts.REGISTRY_BY_ID[ERSTE]["version"], 6)

    # Value: protects=a withheld Rede binds only the person with its Redner-ID; fails_when=the union joins withheld rows to the wrong person or to none; why_new=cross-binding guard; seam=the metric SQL
    def test_another_persons_withheld_rede_leaves_a_debut_standing(self) -> None:
        weeks = self.withheld_people()
        weeks[0]["withheld"] = [{"redner_id": "x-Grace Hopper", "rede_id": "IDG1", "sequence": 5}]
        self.seed(weeks)
        first, second = self.debut_rows()
        self.assertEqual((first["value"], second["value"]), (1, 1))
        self.assertEqual(second["citation"]["speakers"], ["Ada Lovelace"])

    # Value: protects=a withheld Rede with a Redner-ID shared by two people binds both (owner decision 3); fails_when=the binding picks one sharer or none; why_new=person_corrections.json partitions 7 shared ids; seam=the metric SQL
    def test_a_withheld_rede_with_a_shared_redner_id_binds_every_sharer(self) -> None:
        weeks = self.withheld_people()
        weeks[0]["withheld"] = [{"redner_id": "999990108", "rede_id": "IDX1", "sequence": 5}]
        self.seed(weeks)
        conn = self.writable()
        conn.execute("UPDATE mps SET xml_redner_id = '999990108' WHERE display_name IN ('Ada Lovelace', 'Grace Hopper')")
        conn.commit()
        self.assertEqual(self.debut_values(), [1, 0])

    # Value: protects=a withheld Rede with no Redner-ID binds nobody, though some mps rows also have an empty id; fails_when=the union drops its `xml_redner_id <> ''` guard and the Rede binds every person without an id; why_new=the other withheld tests all carry a real id; seam=none; no_claim=does not say which Reden carry no id in real data
    def test_a_withheld_rede_without_a_redner_id_binds_no_one(self) -> None:
        weeks = self.withheld_people()
        weeks[0]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDN1", "sequence": 5}]
        self.seed(weeks)
        conn = self.writable()
        conn.execute("UPDATE withheld_units SET xml_redner_id = ''")
        conn.execute("UPDATE mps SET xml_redner_id = '' WHERE display_name IN ('Ada Lovelace', 'Grace Hopper')")
        conn.commit()
        self.assertEqual(self.debut_values(), [1, 2])

    # Value: protects=D8 (ADR 0007): an erased first Rede of a speaker the Bundestag gave no Redner-ID binds that
    #   person through the DIP identity, so their later stored Rede posts no false debut; fails_when=the union binds
    #   by Redner-ID alone and Ada's week-2 Rede reads as a debut; why_new=withheld_units.dip_person_id; seam=the metric SQL
    def test_a_withheld_rede_binds_a_speaker_by_dip_identity(self) -> None:
        weeks = self.withheld_people()
        weeks[0]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDA1", "sequence": 5}]
        self.seed(weeks)
        conn = self.writable()
        conn.execute("UPDATE withheld_units SET xml_redner_id = NULL, dip_person_id = '4242', reason = 'erased'")
        conn.execute("UPDATE mps SET dip_person_id = '4242' WHERE display_name = 'Ada Lovelace'")
        conn.commit()
        first, second = self.debut_rows()
        self.assertEqual((first["value"], second["value"]), (1, 1))
        self.assertEqual(second["citation"]["speakers"], ["Grace Hopper"])

    # Value: protects=D8 (ADR 0007) as the gate reads it: only an erased Rede binds by DIP identity; a refused one of
    #   a speaker with no Redner-ID binds no one (withheld_without_redner_id flags it for the owner); fails_when=the
    #   DIP arm binds every withheld reason and suppresses Ada's week-2 debut; why_new=the test above covers erased
    #   only; seam=the metric SQL; no_claim=figures on the real store (0 such rows there)
    def test_only_an_erased_rede_binds_by_dip_identity(self) -> None:
        weeks = self.withheld_people()
        weeks[0]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDA1", "sequence": 5}]
        self.seed(weeks)
        conn = self.writable()
        conn.execute("UPDATE withheld_units SET xml_redner_id = NULL, dip_person_id = '4242', "
                     "reason = 'refused_nested_contribution'")
        conn.execute("UPDATE mps SET dip_person_id = '4242' WHERE display_name = 'Ada Lovelace'")
        conn.commit()
        _first, second = self.debut_rows()
        self.assertIn("Ada Lovelace", second["citation"]["speakers"])

    # Value: protects=v5 on the DIP arm of the binding: an erased unit bound by DIP person counts as an earlier Rede only
    #   as a Rede; one ruled procedural (the one non-counted would_be an erased unit can carry) leaves the debut;
    #   fails_when=the would_be filter guards the Redner-ID arm of the join's OR only; why_new=withheld_units.would_be
    #   (schema 19); seam=the metric SQL
    def test_an_erased_unit_bound_by_dip_identity_counts_only_as_a_rede(self) -> None:
        for would_be, expected in (("procedural", [1, 2]), ("speech", [1, 1])):
            with self.subTest(would_be):
                self.fresh_store()
                weeks = self.withheld_people()
                weeks[0]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDA1", "sequence": 5,
                                         "would_be": would_be}]
                self.seed(weeks)
                conn = self.writable()
                conn.execute("UPDATE withheld_units SET xml_redner_id = NULL, dip_person_id = '4242', reason = 'erased'")
                conn.execute("UPDATE mps SET dip_person_id = '4242' WHERE display_name = 'Ada Lovelace'")
                conn.commit()
                self.assertEqual(self.debut_values(), expected)

    def fresh_store(self) -> None:
        """A new store file, so one test can seed a variant of its weeks."""
        self.path = self.path.with_name(f"store-{len(list(self.path.parent.iterdir()))}.sqlite")


# ---------------------------------------------------------------------------
# T11: the two monthly metrics ("grouped_extreme": sum a candidate row's
# value by an identity across every protocol in the month, then take the
# max/min group).
# ---------------------------------------------------------------------------


class AktivsteAbgeordneteTests(StoreCase):
    PEOPLE = {
        "wiese-aw": {
            "display_name": "Dirk Wiese", "party": "SPD",
            "identity_key": "aw:78913", "xml_redner_id": "11004444",
        },
        "wiese-xml": {
            "display_name": "Dirk Wiese", "party": "SPD",
            "identity_key": "xml:11004444", "xml_redner_id": "11004444",
        },
    }

    def test_observation_sums_speeches_across_the_months_protocols_and_cites_every_one(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "speeches": [(200, "Ada Lovelace", "IDA1"), (100, "Karl Marx", "IDK1")],
                },
                {
                    "document_number": "21/2",
                    "date": "2025-06-17",
                    "speeches": [(150, "Ada Lovelace", "IDA2")],
                },
            ]
        )
        row = self.one(AKTIVSTE, registry=facts.MONTHLY_REGISTRY)
        # Ada Lovelace: 2 speeches summed across both protocols; Karl Marx 1.
        self.assertEqual(row["value"], 2)
        self.assertEqual(row["citation"]["display_name"], "Ada Lovelace")
        self.assertEqual(row["citation"]["speakers"], ["Ada Lovelace", "Ada Lovelace"])
        # Every counted speech is cited, in ascending speech-id order (the
        # winning group's rows all count 1, so none leads on value).
        speeches = {rede_id: (number, speech_id) for speech_id, rede_id, number in self.conn.execute(
            "SELECT s.id, s.rede_id, p.document_number FROM speeches s JOIN protocols p ON p.id = s.protocol_id")}
        cited = sorted(("IDA1", "IDA2"), key=lambda rede_id: facts._id_sort_key(speeches[rede_id][1]))
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["rede_id"], r["position"]) for r in row["receipts"]],
            [("speech", speeches[rede_id][0], rede_id, position) for position, rede_id in enumerate(cited)],
        )

    def test_grouping_by_xml_redner_id_sums_the_split_persons_speeches(self) -> None:
        # T10's erste-reden fix reused: the live store splits one person
        # across an "aw:" and an "xml:" mps row sharing xml_redner_id, and
        # grouping by mps.id would undercount them as two people. Also
        # exercises the tie-break: both speakers reach 2 speeches, but
        # Wiese's total characters (350) beat Marx's (200).
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "speeches": [(200, "wiese-aw", "IDW1"), (100, "Karl Marx", "IDK1")],
                },
                {
                    "document_number": "21/2",
                    "date": "2025-06-17",
                    "speeches": [(150, "wiese-xml", "IDW2"), (100, "Karl Marx", "IDK2")],
                },
            ],
            people=self.PEOPLE,
        )
        row = self.one(AKTIVSTE, registry=facts.MONTHLY_REGISTRY)
        self.assertEqual(row["value"], 2)
        self.assertEqual(row["citation"]["display_name"], "Dirk Wiese")

    def test_a_full_tie_falls_to_the_lowest_mps_id(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "speeches": [(100, "Ada Lovelace", "IDA1"), (100, "Karl Marx", "IDK1")],
                }
            ]
        )
        row = self.one(AKTIVSTE, registry=facts.MONTHLY_REGISTRY)
        # One speech each, 100 characters each: the tie falls to whichever
        # has the lower mps.id (D25A), a content hash, so it is read from the store.
        names = dict(self.conn.execute("SELECT id, display_name FROM mps WHERE display_name IN ('Ada Lovelace', 'Karl Marx')"))
        self.assertEqual(len(names), 2)
        self.assertEqual(row["citation"]["display_name"], names[min(names, key=facts._id_sort_key)])

    def test_null_mp_id_speech_is_excluded(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "speeches": [(9000, None, "IDNULL"), (100, "Ada Lovelace", "IDA")],
                }
            ]
        )
        row = self.one(AKTIVSTE, registry=facts.MONTHLY_REGISTRY)
        self.assertEqual(row["value"], 1)
        self.assertEqual(row["citation"]["display_name"], "Ada Lovelace")


class MeistdiskutierterVorgangTests(StoreCase):
    def test_observation_sums_distinct_speeches_on_one_proceeding_across_protocols(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "items": [{
                        "heading": "TOP 1", "proceeding_title": "Haushaltsgesetz",
                        "proceeding_id": "V1", "proceeding_type": "Gesetzgebung",
                    }],
                    "speeches": [(200, "Ada Lovelace", "IDA1"), (100, "Karl Marx", "IDK1")],
                },
                {
                    "document_number": "21/2",
                    "date": "2025-06-17",
                    "items": [{
                        "heading": "TOP 1", "proceeding_title": "Haushaltsgesetz",
                        "proceeding_id": "V1", "proceeding_type": "Gesetzgebung",
                    }],
                    "speeches": [(150, "Ada Lovelace", "IDA2")],
                },
            ]
        )
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        # 2 distinct speeches on the Vorgang in 21/1, 1 in 21/2: 3 total.
        self.assertEqual(row["value"], 3)
        self.assertEqual(row["citation"]["title"], "Haushaltsgesetz")
        self.assertEqual(row["citation"]["proceeding_type"], "Gesetzgebung")
        self.assertEqual(row["citation"]["occurrences"], 2)
        # Position 0 is the occurrence with the most speeches on the Vorgang
        # (21/1), position 1 its other occurrence that month - a vote's
        # Drucksachen pattern.
        self.assertEqual(
            [(r["entity_kind"], r["document_number"], r["position"]) for r in row["receipts"]],
            [("agenda_item", "21/1", 0), ("agenda_item", "21/2", 1)],
        )

    # Value: protects=every (Vorgang, protocol) row cites the Vorgang's first agenda item (id and page), whatever the content hashes of the agenda items are; fails_when=the representative item goes back to MIN(ai.id), a content hash, so the cited page depends on the protocol's hash; why_new=every Vorgang test puts one agenda item of a Vorgang in a protocol; seam=none
    def test_two_items_of_one_proceeding_cite_the_first_item(self) -> None:
        speeches = [
            {"char_count": 100, "speaker": "Ada Lovelace", "rede_id": "IDA1", "item": 0},
            {"char_count": 100, "speaker": "Karl Marx", "rede_id": "IDK1", "item": 1},
            {"char_count": 100, "speaker": "Ada Lovelace", "rede_id": "IDA2", "item": 1},
        ]
        self.seed(  # each protocol hashes its agenda items differently, so a hash-ordered pick differs between them
            [
                {
                    "document_number": f"21/{number}",
                    "date": f"2025-06-{number:02d}",
                    "items": [
                        {"heading": "TOP 1", "proceeding_title": f"Gesetz {number}", "proceeding_id": f"V{number}"},
                        {"heading": "TOP 2", "proceeding_title": f"Gesetz {number}", "proceeding_id": f"V{number}"},
                    ],
                    "speeches": speeches,
                }
                for number in range(1, 9)
            ]
        )
        sql = next(metric for metric in facts.MONTHLY_REGISTRY if metric["id"] == VORGANG)["sql"]
        rows = self.conn.execute(sql).fetchall()
        self.assertEqual(len(rows), 8)
        first_item_page = 2001  # _facts_fixture: page_start = 2000 + item_index
        self.assertEqual({row["page"] for row in rows}, {first_item_page})

    def test_a_different_proceeding_each_protocol_is_not_merged(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "items": [{"heading": "TOP 1", "proceeding_title": "Gesetz A"}],
                    "speeches": [(200, "Ada Lovelace", "IDA1"), (100, "Karl Marx", "IDK1")],
                },
                {
                    "document_number": "21/2",
                    "date": "2025-06-17",
                    "items": [{"heading": "TOP 1", "proceeding_title": "Gesetz B"}],
                    "speeches": [(150, "Ada Lovelace", "IDA2")],
                },
            ]
        )
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        # Two distinct, unshared proceedings (default proceeding_id is
        # per-item): the winner is whichever has more speeches on its own.
        self.assertEqual(row["value"], 2)
        self.assertEqual(row["citation"]["title"], "Gesetz A")

    def test_an_agenda_item_without_a_proceeding_yields_no_candidate(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "items": [{"heading": "Nur eine Überschrift, kein Vorgang"}],
                    "speeches": [(100, "Ada Lovelace", "IDA1")],
                }
            ]
        )
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        self.assertIsNone(row["value"])
        self.assertEqual(row["week_n"], 0)


    # Value: protects=a Rede under a verbundene Beratung is credited to no Vorgang (CONTEXT.md, Vorgang); fails_when=the metric goes back to crediting a bundled item's Reden to its lead Vorgang; why_new=v2 let the Antrag DIP gave the lower position id win on Reden it merely shared (TODOS 2026-09-25); seam=none
    def test_a_bundled_agenda_item_counts_for_no_vorgang(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "items": [
                        {"heading": "TOP 1", "proceeding_title": "Antrag A", "proceeding_id": "VA",
                         "more_proceedings": [("VB", "Antrag B")]},
                        {"heading": "TOP 2", "proceeding_title": "Gesetz C", "proceeding_id": "VC"},
                    ],
                    "speeches": [
                        {"char_count": 100, "speaker": "Ada Lovelace", "rede_id": "IDA1", "item": 0},
                        {"char_count": 100, "speaker": "Karl Marx", "rede_id": "IDK1", "item": 0},
                        {"char_count": 100, "speaker": "Ada Lovelace", "rede_id": "IDA2", "item": 0},
                        {"char_count": 100, "speaker": "Karl Marx", "rede_id": "IDK2", "item": 1},
                    ],
                }
            ]
        )
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        self.assertEqual(row["value"], 1)
        self.assertEqual(row["citation"]["title"], "Gesetz C")

    #: One interrupted and resumed Tagesordnungspunkt around a longer single one.
    RESUMED = {
        "document_number": "21/1",
        "date": "2025-06-03",
        "items": [
            {"top_id": "TOP 7", "heading": "Rente"},
            {"top_id": "TOP 8", "heading": "Wald", "proceeding_title": "Waldgesetz", "proceeding_id": "VW"},
            {"top_id": "TOP 7", "heading": None, "proceeding_title": "Rentengesetz", "proceeding_id": "VR"},
            {"top_id": "TOP 7", "heading": "Rente (Fortsetzung der Aussprache)"},
        ],
        "speeches": [
            {"char_count": 500, "speaker": "Ada Lovelace", "rede_id": "IDA1", "item": 1},
            {"char_count": 100, "speaker": "Karl Marx", "rede_id": "IDK1", "item": 1},
            {"char_count": 300, "speaker": "Ada Lovelace", "rede_id": "IDA2", "item": 2},
            {"char_count": 200, "speaker": "Karl Marx", "rede_id": "IDK2", "item": 2},
            {"char_count": 400, "speaker": "Ada Lovelace", "rede_id": "IDA3", "item": 3},
        ],
    }

    # Value: protects=the longest debate is that of a whole Tagesordnungspunkt, with the topic DIP gives any of its parts and the page where its
    #   first Rede is; fails_when=2022-W2 says 89,693 characters for a debate of 556,722 or names the runner-up; seam=laengste-debatte
    def test_the_longest_debate_adds_the_parts_of_a_resumed_item(self) -> None:
        self.seed([self.RESUMED])
        row = self.one(DEBATTE)
        self.assertEqual((row["value"], row["denominator"]), (900, 3))
        self.assertEqual((row["citation"]["topic"], row["citation"]["heading"]), ("Rentengesetz", "Rente"))
        self.assertEqual([receipt["page"] for receipt in row["receipts"]], [2003])

    # Value: protects=a Vorgang is credited with the Reden of every part of its item, and an item whose parts name two Vorgänge stays bundled;
    #   fails_when=May 2024 misses 13 of 18 Reden on the Europarat; seam=meistdiskutierter-vorgang
    def test_a_vorgang_gets_the_reden_of_every_part_of_its_item(self) -> None:
        self.seed([self.RESUMED])
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        self.assertEqual((row["value"], row["citation"]["title"]), (3, "Rentengesetz"))
        self.assertEqual([receipt["page"] for receipt in row["receipts"]], [2003])

    def test_a_resumed_item_with_two_vorgaenge_is_bundled(self) -> None:
        first, *rest = self.RESUMED["items"]
        self.seed([{**self.RESUMED, "items": [{**first, "proceeding_title": "Rentenantrag", "proceeding_id": "VA"}, *rest]}])
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        self.assertEqual((row["value"], row["citation"]["title"]), (2, "Waldgesetz"))

    # Value: protects=the parts rule of the published SQL is derive.resumed_parts, block by block; fails_when=one of the two changes alone;
    #   why_new=a fact's SQL must run on its own, so the rule is written twice; seam=facts.ITEM_PARTS_CTE
    def test_item_parts_in_sql_match_derive(self) -> None:
        end = "(Fortsetzung der Aussprache)"
        blocks = [("TOP 1", "A"), ("TOP 1", ""), ("TOP 1", "B"), ("TOP 1", None), ("TOP 1", "A"), ("TOP 1", f"B {end}"), ("TOP 1", "C"),
                  ("TOP 2", None), ("TOP 2", None), ("TOP 3", f"X {end}"), ("TOP 3", f"X {end}"), ("TOP 4", "A"),
                  (None, None), (None, "A"), (None, "A"), ("", ""), ("top 1", "")]
        ids = self.seed([{"document_number": number, "date": day, "items": [{"top_id": top, "heading": heading} for top, heading in rows],
                          "speeches": []} for number, day, rows in (("21/1", "2025-06-03", blocks), ("21/2", "2025-06-04", blocks[1:5]))])
        want = {part_id: item_ids[parts[0]] for number, rows in (("21/1", blocks), ("21/2", blocks[1:5]))
                for item_ids in (ids["agenda_item_ids"][number],) for parts in derive.resumed_parts(rows) for part_id in (item_ids[p] for p in parts)}
        got = dict(self.conn.execute("WITH RECURSIVE " + facts.ITEM_PARTS_CTE + " SELECT part_id, item_id FROM item_parts").fetchall())
        self.assertEqual(got, want)

    # Value: protects=a mitberaten twin makes an item bundled, as derive.agenda_procedures counts it; fails_when=the Vorgang set is read from proceeding_positions alone; why_new=40 archive TOPs carry their only Gesetzgebung as a twin; seam=none
    def test_a_mitberaten_twin_makes_the_item_bundled(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "items": [{"heading": "TOP 1", "proceeding_title": "Antrag A", "proceeding_id": "VA",
                               "mitberaten": [{"id": 4711, "titel": "Gesetz T", "vorgangstyp": "Gesetzgebung"}]}],
                    "speeches": [(100, "Ada Lovelace", "IDA1")],
                }
            ]
        )
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        self.assertIsNone(row["value"])

    # Value: protects=an item whose one debated Vorgang is a mitberaten twin counts for it, named by the twin's own title; fails_when=the metric joins proceedings again, where persist stores no twin; why_new=review 2026-10-30: an Entschließungsantrag position with a Gesetz twin dropped out of the metric; seam=none
    def test_a_twin_as_the_debated_vorgang_counts_with_its_title(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-06-03",
                    "items": [{"heading": "TOP 1", "proceeding_title": "Entschließungsantrag zu T", "proceeding_id": "E1",
                               "proceeding_type": "Entschließungsantrag BT",
                               "mitberaten": [{"id": 4711, "titel": "Gesetz T", "vorgangstyp": "Gesetzgebung"}]}],
                    "speeches": [(100, "Ada Lovelace", "IDA1"), (100, "Karl Marx", "IDK1")],
                }
            ]
        )
        row = self.one(VORGANG, registry=facts.MONTHLY_REGISTRY)
        self.assertEqual(row["value"], 2)
        self.assertEqual(row["citation"]["title"], "Gesetz T")
        self.assertEqual(row["citation"]["proceeding_type"], "Gesetzgebung")

    # Value: protects=the SQL single-Vorgang rule equals derive.debated_vorgang (agenda_procedures' set, Entschließungsanträge only when alone), item by item and Vorgang by Vorgang; fails_when=either side changes what counts as an item's Vorgang (twins, a repeated Vorgang, an int twin id, an Entschließungsantrag) without the other; why_new=the facts SQL and topic_identity disagreed on the lead rule (TODOS 2026-10-03); seam=persist_report to SQL
    def test_single_vorgang_items_match_derive_debated_vorgang(self) -> None:
        import derive
        import persist_store as pulse_store
        from _support import FIXTURES

        ea = "Entschließungsantrag BT"

        def position(pid, vorgang, twins=(), typ="Antrag"):
            return {"id": pid, "vorgang_id": vorgang, "vorgangsposition": "Beratung", "vorgangstyp": typ,
                    "titel": f"Vorgang {vorgang}", "source": {}, "mitberaten": list(twins)}

        twin = {"id": 4711, "titel": "Gesetz T", "vorgangstyp": "Gesetzgebung", "vorgangsposition": "Beratung"}
        variants = {
            "one position": ("v1", [position("p1", "v1")]),
            "one position and a twin": (None, [position("p1", "v1", [twin])]),
            "a twin of its own Vorgang": ("4711", [position("p1", "4711", [twin])]),
            "two Vorgänge": (None, [position("p1", "v1"), position("p2", "v2")]),
            "one Vorgang twice": ("v1", [position("p1", "v1"), position("p2", "v1")]),
            "no position": (None, []),
            "a Gesetz and its Entschließungsantrag": ("v1", [position("p1", "v1", typ="Gesetzgebung"), position("p2", "e1", typ=ea)]),
            "an Entschließungsantrag twin": ("v1", [position("p1", "v1", [{**twin, "id": 815, "vorgangstyp": ea}])]),
            "only an Entschließungsantrag": ("e1", [position("p1", "e1", typ=ea)]),
            "two Entschließungsanträge": (None, [position("p1", "e1", typ=ea), position("p2", "e2", typ=ea)]),
            "two Vorgänge and an Entschließungsantrag": (None, [position("p1", "v1"), position("p2", "v2"), position("p3", "e1", typ=ea)]),
        }
        for label, (debated, positions) in variants.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                report = json.loads((FIXTURES / "report.json").read_text())
                item = report["agenda_items"][0]
                item.setdefault("api", {})["positions"] = positions
                conn = pulse_store.connect(Path(tmp) / "store.sqlite")
                try:
                    pulse_store.persist_report(conn, report, {"version": 1, "vorgaenge": {}, "dokumentnummern": {}})
                    single = {
                        row[0]: row[1] for row in conn.execute(
                            facts.SINGLE_VORGANG_CTE
                            + "SELECT ai.item_index, sv.proceeding_id FROM single_vorgang sv "
                            "JOIN agenda_items ai ON ai.id = sv.item_id"
                        )
                    }
                finally:
                    conn.close()
                expected = {
                    entry["index"]: derive.debated_vorgang(entry)
                    for entry in report["agenda_items"] if derive.debated_vorgang(entry)
                }
                self.assertEqual(single, expected)
                self.assertEqual(derive.debated_vorgang(item), debated)


class ObserveTests(StoreCase):
    def test_depends_on_skips_an_unbuilt_metric(self) -> None:
        self.seed(week_specs(2))
        rows = self.compute(built=())
        self.assertEqual(self.rows_for(rows, KNAPPSTE), [])
        self.assertEqual(self.rows_for(rows, ABWEICHLER), [])
        self.assertEqual(len(self.rows_for(rows, LAENGSTE)), 2)

    def test_a_metric_whose_sql_raises_names_the_metric(self) -> None:
        self.seed(week_specs(2))
        broken = tuple(
            {**metric, "sql": "SELECT * FROM speeches_does_not_exist"} if metric["id"] == DEBATTE else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            self.compute(registry=broken)
        self.assertIn(DEBATTE, str(ctx.exception))


class PercentileTests(unittest.TestCase):
    def test_percentile_counts_strictly_beaten_in_the_metric_direction(self) -> None:
        self.assertEqual(facts.percentile(5, [1, 2, 3, 4], "max"), 1.0)
        self.assertEqual(facts.percentile(3, [1, 2, 3, 4], "max"), 0.5)
        self.assertEqual(facts.percentile(0.01, [0.02, 0.03, 0.005, 0.04], "min"), 0.75)

    def test_empty_prior_is_not_comparable(self) -> None:
        self.assertIsNone(facts.percentile(5, [], "max"))

    def test_tie_with_the_record_never_reads_100_percent(self) -> None:
        self.assertEqual(facts.percentile(4, [1, 2, 3, 4], "max"), 0.75)
        self.assertEqual(facts.percentile(0.02, [0.02, 0.05], "min"), 0.5)
        self.assertEqual(facts.format_percentile(0.996), "99")

    def test_all_equal_prior_reads_zero(self) -> None:
        self.assertEqual(facts.percentile(3, [3, 3, 3], "max"), 0.0)


class BaselineTests(StoreCase):
    def test_wp_baseline_when_enough_prior_weeks_else_all_coverage(self) -> None:
        specs = week_specs(9, wp=20, start_number=14, year=2022) + week_specs(
            5, wp=21, start_number=1, year=2025
        )
        self.seed(specs)
        rows = self.rows_for(self.compute(), LAENGSTE)
        wp20_last = rows[8]
        self.assertEqual(wp20_last["baseline_kind"], "wp")
        self.assertEqual(wp20_last["baseline_count"], 8)
        self.assertEqual(wp20_last["eligible"], 1)
        wp21_fifth = rows[13]
        self.assertEqual(wp21_fifth["baseline_kind"], "all")
        self.assertEqual(wp21_fifth["baseline_count"], 13)
        self.assertEqual(wp21_fifth["eligible"], 1)

    def test_baseline_phrase_names_wp_start_only_from_protocol_one(self) -> None:
        specs = week_specs(9, wp=20, start_number=14, year=2022) + week_specs(
            9, wp=21, start_number=1, year=2025
        )
        self.seed(specs)
        rows = self.rows_for(self.compute(), LAENGSTE)
        self.assertEqual(rows[8]["baseline_kind"], "wp")
        self.assertEqual(rows[8]["baseline_label"], "seit Januar 2022")
        self.assertEqual(rows[17]["baseline_kind"], "wp")
        self.assertEqual(rows[17]["baseline_label"], "seit Beginn der 21. Wahlperiode")

    def test_ineligible_below_eight_prior_weeks(self) -> None:
        self.seed(week_specs(9))
        rows = self.rows_for(self.compute(), LAENGSTE)
        self.assertEqual([row["eligible"] for row in rows], [0] * 8 + [1])
        # The percentile over a too-small population is kept for the replay
        # table; the row is ineligible and its clause says so.
        self.assertEqual(rows[7]["baseline_count"], 7)
        self.assertEqual(facts.comparison_clause(rows[7]), "noch nicht vergleichbar")
        self.assertEqual(rows[8]["percentile"], 1.0)

    def test_history_is_strictly_before_the_week(self) -> None:
        specs = week_specs(10)
        specs[9]["longest"] = 99_999
        self.seed(specs)
        rows = self.rows_for(self.compute(), LAENGSTE)
        self.assertEqual(rows[8]["percentile"], 1.0)
        self.assertEqual(rows[8]["baseline_count"], 8)
        self.assertEqual(rows[8]["baseline_to"], "2025-W10")


class PublishableTests(StoreCase):
    def test_the_floor_keeps_an_unusual_fact_and_drops_an_ordinary_one(self) -> None:
        # Nine growing weeks, then a week whose longest speech is the shortest
        # of them all: eligible, percentile 0, below the floor.
        specs = week_specs(10)
        specs[9]["longest"] = 1
        self.seed(specs)
        rows = self.rows_for(self.compute(), LAENGSTE)
        self.assertEqual(rows[8]["percentile"], 1.0)
        self.assertEqual(rows[8]["publishable"], 1)
        self.assertEqual(rows[9]["eligible"], 1)
        self.assertEqual(rows[9]["percentile"], 0.0)
        self.assertEqual(rows[9]["publishable"], 0)
        self.assertIsNone(rows[9]["rank"])
        self.assertEqual(facts.comparison_clause(rows[9]), "nicht ungewöhnlich genug")

    def test_a_month_below_min_history_periods_is_not_comparable(self) -> None:
        # D24A: min_history_periods 6 for the two monthly metrics -- the 6th
        # month (index 5) has only 5 prior months, "noch nicht vergleichbar";
        # the 7th (index 6) has 6 and is eligible and, growing every month,
        # unusual enough to post.
        self.seed(month_specs(7, year=2020))
        rows = self.rows_for(self.compute(registry=facts.MONTHLY_REGISTRY), AKTIVSTE)
        self.assertEqual(rows[5]["eligible"], 0)
        self.assertEqual(rows[5]["withheld"], facts.WITHHELD_NOT_COMPARABLE)
        self.assertEqual(facts.comparison_clause(rows[5]), "noch nicht vergleichbar")
        self.assertEqual(rows[6]["eligible"], 1)
        self.assertEqual(rows[6]["publishable"], 1)

    def test_the_floor_is_inclusive_at_fifty_percent(self) -> None:
        def row(**kwargs):
            return {"metric_id": LAENGSTE, "value": 100, "eligible": 1, **kwargs}

        self.assertTrue(facts.is_publishable(row(percentile=0.5)))
        self.assertFalse(facts.is_publishable(row(percentile=0.499)))
        self.assertFalse(facts.is_publishable(row(eligible=0, percentile=1.0)))
        self.assertFalse(facts.is_publishable(row(percentile=None)))
        self.assertFalse(facts.is_publishable(row(value=None, percentile=1.0)))

    def test_the_withheld_reason_names_the_gate_that_applied(self) -> None:
        def row(**kwargs):
            return {"metric_id": LAENGSTE, "value": 100, "eligible": 1, "percentile": 1.0, **kwargs}

        self.assertIsNone(facts.withheld_reason(row()))
        self.assertEqual(facts.withheld_reason(row(value=None)), facts.WITHHELD_NO_OBSERVATION)
        self.assertEqual(facts.withheld_reason(row(eligible=0)), facts.WITHHELD_NOT_COMPARABLE)
        self.assertEqual(facts.withheld_reason(row(percentile=0.1)), facts.WITHHELD_BELOW_FLOOR)
        # Every reason has a clause the archive can print.
        self.assertEqual(set(facts.WITHHELD_CLAUSES), {
            facts.WITHHELD_NO_OBSERVATION, facts.WITHHELD_NOT_COMPARABLE,
            facts.WITHHELD_BELOW_MIN_VALUE, facts.WITHHELD_NO_TOPIC,
            facts.WITHHELD_BELOW_FLOOR,
        })

    def test_a_thin_count_is_withheld_by_min_value(self) -> None:
        # meiste-abweichler is zero-inflated, so one Abweichlerin beats two
        # thirds of the weeks. A floor of three keeps that off a card.
        loyal = [("Treue Sozialdemokratin", "SPD", "no"), ("Zweite Treue", "SPD", "no")]
        specs = []
        for index in range(10):
            day = facts.date.fromisocalendar(2025, 3 + index, 3)
            members = list(loyal)
            # The last week has one deviation, the earlier ones none.
            if index == 9:
                members.append(("Abweichender Sozialdemokrat", "SPD", "yes"))
            specs.append(
                {
                    "document_number": f"21/{index + 1}",
                    "date": day.isoformat(),
                    "votes": [
                        {
                            # The totals are the members' Stimmen, as
                            # derive.vote_abweichler_count requires.
                            "yes": 1 if index == 9 else 0,
                            "no": 2,
                            "title": f"Abstimmung {index}",
                            "leading": {"SPD": "no"},
                            "members": members,
                        }
                    ],
                }
            )
        self.seed(specs)
        last = self.rows_for(self.compute(), ABWEICHLER)[9]
        self.assertEqual(last["value"], 1)
        self.assertEqual(last["eligible"], 1)
        self.assertEqual(last["percentile"], 1.0)
        self.assertEqual(last["withheld"], facts.WITHHELD_BELOW_MIN_VALUE)
        self.assertEqual(last["publishable"], 0)
        self.assertEqual(
            facts.comparison_clause(last), "zu wenige, um daraus einen Fakt zu machen"
        )

    def test_a_debate_without_a_topic_is_withheld(self) -> None:
        # The topic is this card's subject; 6 of the 48 cards the metric would
        # post over the real store's coverage have none.
        specs = week_specs(9)
        specs[8]["items"] = [{"heading": None}]
        self.seed(specs)
        rows = self.rows_for(self.compute(), DEBATTE)
        self.assertEqual(rows[8]["percentile"], 1.0)
        self.assertEqual(rows[8]["withheld"], facts.WITHHELD_NO_TOPIC)
        self.assertEqual(rows[8]["publishable"], 0)
        self.assertEqual(facts.comparison_clause(rows[8]), "Thema der Debatte nicht bestimmbar")
        # The longest *speech* of the same week still posts: its subject is the
        # speaker, not the topic.
        self.assertEqual(self.rows_for(self.compute(), LAENGSTE)[8]["publishable"], 1)

    def test_an_absolute_gate_is_registry_data_not_a_rule_change(self) -> None:
        relaxed = tuple(
            {**metric, "min_value": None} if metric["id"] == ABWEICHLER else metric
            for metric in facts.REGISTRY
        )
        row = {"metric_id": ABWEICHLER, "value": 1, "eligible": 1, "percentile": 1.0}
        self.assertEqual(facts.withheld_reason(row), facts.WITHHELD_BELOW_MIN_VALUE)
        self.assertIsNone(facts.withheld_reason(row, facts.REGISTRY_BY_ID[LAENGSTE]))
        facts.validate_registry(relaxed)

    def test_min_value_on_a_min_direction_metric_is_rejected(self) -> None:
        wrong = tuple(
            {**metric, "min_value": 3} if metric["id"] == KNAPPSTE else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.validate_registry(wrong)
        self.assertIn(KNAPPSTE, str(ctx.exception))

    def test_an_ineligible_row_is_never_publishable(self) -> None:
        self.seed(week_specs(9))
        for row in self.compute():
            if not row["eligible"]:
                self.assertEqual(row["publishable"], 0)


class RankTests(StoreCase):
    def test_every_publishable_fact_is_posted_in_percentile_then_tie_rank_order(self) -> None:
        # Week 9 is the closest vote and the longest speech and the longest
        # debate so far: three cards, not one, and knappste-abstimmung leads
        # the tie on tie_rank 1.
        specs = week_specs(9)
        specs[8]["closest"] = (250, 249)
        self.seed(specs)
        rows = self.compute()
        posted = sorted(
            (row for row in rows if row["publishable"] and row["iso_week"] == 11),
            key=lambda row: row["rank"],
        )
        self.assertEqual([row["metric_id"] for row in posted], [KNAPPSTE, DEBATTE, LAENGSTE])
        self.assertEqual([row["rank"] for row in posted], [1, 2, 3])
        self.assertEqual({row["percentile"] for row in posted}, {1.0})

    def test_a_higher_percentile_outranks_a_lower_tie_rank(self) -> None:
        rows = [
            {"metric_id": LAENGSTE, "value": 9, "eligible": 1, "percentile": 0.95, "tie_rank": 4},
            {"metric_id": KNAPPSTE, "value": 0.1, "eligible": 1, "percentile": 0.9, "tie_rank": 1},
        ]
        self.assertEqual([row["metric_id"] for row in facts.rank_period(rows)], [LAENGSTE, KNAPPSTE])
        self.assertEqual([row["rank"] for row in rows], [1, 2])

    def test_a_week_below_the_floor_posts_nothing(self) -> None:
        self.seed(week_specs(3))
        rows = self.compute()
        self.assertFalse(any(row["publishable"] for row in rows))
        with tempfile.TemporaryDirectory() as cards:
            self.assertEqual(facts.write_cards(rows, Path(cards)), [])

    def test_ranks_are_contiguous_per_period(self) -> None:
        self.seed(week_specs(12))
        rows = self.compute()
        per_period: dict[tuple[str, str], list[int]] = {}
        for row in rows:
            if row["publishable"]:
                per_period.setdefault((row["period_kind"], row["period_key"]), []).append(row["rank"])
        self.assertTrue(per_period)
        for ranks in per_period.values():
            self.assertEqual(sorted(ranks), list(range(1, len(ranks) + 1)))


class CompletenessTests(StoreCase):
    def test_incomplete_week_is_excluded_from_facts_and_history(self) -> None:
        specs = week_specs(10)
        specs[4]["longest"] = 99_999
        specs[4]["complete"] = {"speeches": False}
        self.seed(specs)
        rows = self.rows_for(self.compute(), LAENGSTE)
        self.assertEqual(rows[4]["complete"], 0)
        self.assertIsNone(rows[4]["value"])
        self.assertEqual(rows[4]["eligible"], 0)
        # Week 6 (index 5) sees 4 prior complete weeks, not 5, and the 99 999
        # from the incomplete week never enters anyone's baseline.
        self.assertEqual(rows[5]["baseline_count"], 4)
        self.assertEqual(rows[9]["percentile"], 1.0)
        self.assertEqual(rows[9]["baseline_count"], 8)
        # Votes are untouched by a speech-side gap.
        self.assertEqual(self.rows_for(self.compute(), KNAPPSTE)[4]["complete"], 1)

    def test_completeness_map_from_cached_reports(self) -> None:
        reports = [
            {
                "protocol": {"dokumentnummer": "21/91"},
                "validation_summary": {"xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, "roll_call_vote_candidate_count": 0, **WHOLE},
                "acquisition": {"votes": {"acquisition_state": "not_requested"}},
            },
            {
                "protocol": {"dokumentnummer": "21/90"},
                "validation_summary": {"xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, "roll_call_scan_end": "date_passed", **WHOLE},
                "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": "2026-09-28T10:00:00Z"}},
            },
            {
                # Stamped complete by a build that did not yet record how the
                # scan ended: it was also given to scans that ran out of pages.
                "protocol": {"dokumentnummer": "20/97"},
                "validation_summary": {"xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, **WHOLE},
                "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": "2026-09-28T10:00:00Z"}},
            },
            {
                # Legacy report without an acquisition block (285 of 285 cached
                # reports on 2026-09-28): nothing says the roll-call list was
                # ever read for this sitting, so its votes are unknown, and
                # unknown is incomplete.
                "protocol": {"dokumentnummer": "20/100"},
                "validation_summary": {"xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, "roll_call_vote_candidate_count": 3, **WHOLE},
            },
            {
                "protocol": {"dokumentnummer": "20/99"},
                "validation_summary": {},
                "acquisition": {"votes": {"acquisition_state": "failed", "failure_reasons": ["scan_budget_exhausted"]}},
            },
            {
                # Votes reused from a cache that never stamped them: complete
                # on paper, unknown in fact.
                "protocol": {"dokumentnummer": "20/98"},
                "validation_summary": {"xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, **WHOLE},
                "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": None}},
            },
        ]
        completeness = facts.completeness_from_reports(reports)
        self.assertEqual(
            {number: (state["votes"], state["speeches"]) for number, state in completeness.items()},
            {
                "21/91": (False, True),
                "21/90": (True, True),
                "20/100": (False, True),
                "20/99": (False, False),
                "20/98": (False, True),
                "20/97": (False, True),
            },
        )
        self.assertEqual(completeness["20/97"]["reasons"]["votes"], "no scan-end evidence (report predates it)")
        self.assertEqual(completeness["21/91"]["reasons"]["votes"], "votes not_requested")
        self.assertIn("no vote acquisition metadata", completeness["20/100"]["reasons"]["votes"])
        self.assertEqual(completeness["20/99"]["reasons"]["votes"], "votes failed (scan_budget_exhausted)")
        self.assertEqual(completeness["20/98"]["reasons"]["votes"], "cached votes without acquired_at")
        self.assertIsNone(completeness["21/90"]["reasons"]["votes"])
        self.assertEqual(completeness["20/99"]["reasons"]["speeches"], "XML speeches not parsed")

    @staticmethod
    def parsed_report(number: str, **summary) -> dict:
        return {
            "protocol": {"dokumentnummer": number, "xml_header": TIMES},
            "validation_summary": {"xml_speech_count": 10, "roll_call_scan_end": "date_passed", **WHOLE, **summary},
            "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": "2026-09-28T10:00:00Z"}},
        }

    # Value: protects=a sitting that withheld a unit is not complete for speeches (ADR 0005 "Facts", P1), whatever the
    #   unit would be, and the shown count is its withheld Reden alone (owner decision 2026-12-14); fails_when=speeches
    #   read xml_speech_count alone, or completeness reads the Rede count, so a sitting whose withheld units are all
    #   Beiträge reads complete; why_new=TODOS "Which withheld units count as withheld Reden outside erste-reden";
    #   seam=completeness_from_reports
    def test_a_sitting_that_withheld_a_unit_is_incomplete_for_speeches(self) -> None:
        completeness = facts.completeness_from_reports([
            self.parsed_report("18/3", withheld_unit_count=3, withheld_rede_count=2),
            self.parsed_report("18/4", withheld_unit_count=0, withheld_rede_count=0),
            self.parsed_report("18/5"),
            *(self.parsed_report(f"18/{6 + n}", withheld_unit_count=bad, withheld_rede_count=0)
              for n, bad in enumerate((-1, "2", None, True, 1.5))),
            self.parsed_report("18/11", withheld_unit_count=2, withheld_rede_count=0),
        ])
        self.assertEqual(
            completeness["18/3"],
            {"votes": True, "speeches": False, "times": True, "withheld_units": 3, "withheld_reden": 2,
             "reasons": {"votes": None, "speeches": "withheld_reden", "times": None}},
        )
        self.assertEqual(
            (completeness["18/11"]["speeches"], completeness["18/11"]["reasons"]["speeches"],
             completeness["18/11"]["withheld_units"], completeness["18/11"]["withheld_reden"]),
            (False, "withheld_reden", 2, 0))
        self.assertEqual((completeness["18/4"]["speeches"], completeness["18/4"]["reasons"]["speeches"]), (True, None))
        # Absent is unknown, and unknown is incomplete (class 5); a malformed
        # count is the same unknown, never a crash.
        for number in ("18/5", "18/6", "18/7", "18/8", "18/9", "18/10"):
            with self.subTest(number):
                self.assertFalse(completeness[number]["speeches"])
                self.assertEqual(completeness[number]["reasons"]["speeches"], "no withheld count (report predates it)")
                self.assertNotIn("withheld_reden", completeness[number])
                self.assertNotIn("withheld_units", completeness[number])
        # A unit count with no valid Rede count still makes the sitting incomplete; the
        # shown count is then unknown, never a guess.
        for bad in (-1, "2", None, True):
            with self.subTest(rede_count=bad):
                state = facts.completeness_from_reports([self.parsed_report("18/3", withheld_unit_count=2,
                                                                            withheld_rede_count=bad)])["18/3"]
                self.assertEqual((state["speeches"], state["withheld_units"]), (False, 2))
                self.assertNotIn("withheld_reden", state)
        # Nested Reden count on top of their unit (owner decision 2026-12-14): 18/2
        # withholds one unit that holds two more Reden, so 3 Reden in 1 unit.
        state = facts.completeness_from_reports([self.parsed_report("18/2", withheld_unit_count=1,
                                                                    withheld_rede_count=3)])["18/2"]
        self.assertEqual((state["withheld_units"], state["withheld_reden"]), (1, 3))
        # Votes are judged as before.
        self.assertTrue(completeness["18/5"]["votes"])

    # Value: protects=the build and the replay agree on a sitting with withheld Reden; fails_when=one path reads the count and the other does not; why_new=A6.6; seam=completeness_from_entries
    def test_the_build_and_the_replay_agree_on_withheld_reden(self) -> None:
        reports = [self.parsed_report("18/3", withheld_rede_count=2)]
        self.assertEqual(
            facts.completeness_from_entries([{"report": reports[0]}]), facts.completeness_from_reports(reports)
        )
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "plenarprotokoll-18-3.json").write_text(json.dumps(reports[0]), encoding="utf-8")
            self.assertEqual(facts.load_completeness(Path(tmp)), facts.completeness_from_reports(reports))

    # Value: protects=the facts CLI refuses a stray copy of a sitting's report, and two sittings' reports under one DIP protocol id, naming both files, instead of counting the copy or a corrupt report; fails_when=load_completeness reads every plenarprotokoll-*.json unguarded when the facts CLI runs on its own; why_new=TODOS "Cut rule 4 and gate check 8" item 9; seam=load_completeness
    def test_load_completeness_refuses_a_second_report_of_a_sitting_or_an_id(self) -> None:
        def report(number: str, protocol_id: str) -> dict:
            parsed = self.parsed_report(number)
            parsed["protocol"]["id"] = protocol_id
            return parsed

        cases = {
            "copy": ({"plenarprotokoll-18-3.json": report("18/3", "4000"),
                      "plenarprotokoll-18-3 copy.json": report("18/3", "4000")},
                     "both hold the report of 18/3", "keep the one report of that sitting"),
            "one id": ({"plenarprotokoll-18-3.json": report("18/3", "4000"),
                        "plenarprotokoll-18-4.json": report("18/4", "4000")},
                       "both carry DIP protocol id 4000 (as 18/4 and 18/3)",
                       "--document-number 18/3 --document-number 18/4"),
        }
        for case, (files, problem, fix) in cases.items():
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                for name, payload in files.items():
                    (Path(tmp) / name).write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaises(facts.FactsError) as caught:
                    facts.load_completeness(Path(tmp))
                message = str(caught.exception)
                for name in files:
                    self.assertIn(str(Path(tmp) / name), message)
                self.assertIn(problem, message)
                self.assertIn(fix, message)
                self.assertTrue(message.startswith("facts: ") and message.endswith("; then re-run."), message)

    # Value: protects=the facts CLI names a report it cannot read, a report whose protocol is no object and a report with no Dokumentnummer by file as one FactsError (never a traceback or a message with an empty number), and skips the cached catalog by name as the build does; fails_when=load_completeness lets a JSONDecodeError, UnicodeDecodeError or AttributeError out, prints "as  and 18/3", or reads plenarprotokoll-catalog.json as a report; why_new=TODOS "Cut rule 4 and gate check 8" item 20; seam=load_completeness
    def test_load_completeness_names_an_unreadable_or_numberless_report(self) -> None:
        numbered = self.parsed_report("18/3")
        numbered["protocol"]["id"] = "4000"
        numberless = {"protocol": {"id": "4000"}, "agenda_items": []}
        cases = {
            "not JSON": ({"plenarprotokoll-18-4.json": "{"}, "cannot be read"),
            "not UTF-8": ({"plenarprotokoll-18-4.json": b"\xff\xfe{"}, "cannot be read"),
            "protocol is a list": ({"plenarprotokoll-18-4.json": '{"protocol": ["18/4"]}'}, "protocol is not a JSON object"),
            "no Dokumentnummer": ({"plenarprotokoll-18-4.json": json.dumps(numberless)}, "no Dokumentnummer"),
            "no Dokumentnummer beside a numbered one": (
                {"plenarprotokoll-18-3.json": json.dumps(numbered), "plenarprotokoll-18-4.json": json.dumps(numberless)},
                "no Dokumentnummer"),
            "two with none": ({"plenarprotokoll-18-4.json": json.dumps(numberless),
                               "plenarprotokoll-18-5.json": json.dumps(numberless)}, "no Dokumentnummer"),
        }
        for case, (files, said) in cases.items():
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                for name, content in files.items():
                    path = Path(tmp) / name
                    path.write_bytes(content) if isinstance(content, bytes) else path.write_text(content, encoding="utf-8")
                with self.assertRaises(facts.FactsError) as caught:
                    facts.load_completeness(Path(tmp))
                message = str(caught.exception)
                self.assertIn(str(Path(tmp) / "plenarprotokoll-18-4.json"), message)
                self.assertIn(said, message)
                self.assertNotIn("as  and", message)
                self.assertNotIn("report of .", message)
                self.assertNotIn("--document-number  ", message)
                self.assertTrue(message.startswith("facts: ") and message.endswith("; then re-run."), message)
        # The cached catalog shares the glob and is no report; a payload with no protocol at all is skipped too.
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "plenarprotokoll-18-3.json").write_text(json.dumps(numbered), encoding="utf-8")
            (Path(tmp) / "plenarprotokoll-catalog.json").write_text("{", encoding="utf-8")
            (Path(tmp) / "plenarprotokoll-18-9.json").write_text('{"agenda_items": []}', encoding="utf-8")
            self.assertEqual(facts.load_completeness(Path(tmp)), facts.completeness_from_reports([numbered]))

    # Value: protects=the gap note names withheld Reden instead of "Reden nicht erfasst"; fails_when=every speeches reason falls through to the not-parsed text; why_new=the text would be false for a sitting whose other Reden are stored; seam=gap_note
    def test_the_gap_note_names_the_withheld_reden(self) -> None:
        self.assertEqual(
            facts.gap_note([{"document_number": "18/3", "date": "2014-01-01", "reason": "withheld_reden",
                             "withheld_reden": "2"}], "speeches"),
            "Sitzung 18/3: 2 Reden zurückgehalten",
        )
        self.assertEqual(
            facts.gap_note([{"document_number": "18/26", "date": "2014-01-01", "reason": "withheld_reden",  # pregate-literal: EXPORT_FORMAT=26 Drucksache-style sitting number 18/26, not the export format
                             "withheld_reden": "1"}], "speeches"),
            "Sitzung 18/26: 1 Rede zurückgehalten",  # pregate-literal: EXPORT_FORMAT=26 sitting 18/26, not the export format
        )
        self.assertEqual(
            facts.gap_note([{"document_number": "18/3", "date": "2014-01-01", "reason": "XML speeches not parsed"}], "speeches"),
            "Sitzung 18/3: Reden nicht erfasst",
        )

    # Value: protects=a sitting whose withheld units hold no Rede says so instead of "0 Reden zurückgehalten", and a
    #   period gap carries both counts to the note (owner decision 2026-12-14); fails_when=the note prints the unit count
    #   as Reden, or "0 Reden"; why_new=TODOS "Which withheld units count as withheld Reden outside erste-reden";
    #   seam=gap_note, period_gaps
    def test_the_gap_note_names_withheld_units_that_are_no_rede(self) -> None:
        gap = {"document_number": "18/3", "date": "2014-01-01", "reason": "withheld_reden"}
        for units, reden, note in (("2", "0", "2 Einheiten zurückgehalten, keine Rede"),
                                   ("1", "0", "1 Einheit zurückgehalten, keine Rede"),
                                   ("3", "1", "1 Rede zurückgehalten"),
                                   ("3", None, "3 Einheiten zurückgehalten"),
                                   ("1", None, "1 Einheit zurückgehalten")):
            with self.subTest(units=units, reden=reden):
                shown = {**gap, "withheld_units": units, **({"withheld_reden": reden} if reden is not None else {})}
                self.assertEqual(facts.gap_note([shown], "speeches"), f"Sitzung 18/3: {note}")
        week = facts.Week((2014, 1), 18, ({"document_number": "18/3", "date": "2014-01-01"},))
        completeness = facts.completeness_from_reports([self.parsed_report("18/3", withheld_unit_count=2,
                                                                           withheld_rede_count=0)])
        [period_gap] = facts.period_gaps(week, completeness, "speeches")
        self.assertEqual((period_gap["withheld_units"], period_gap["withheld_reden"]), ("2", "0"))
        self.assertEqual(facts.gap_note([period_gap], "speeches"), "Sitzung 18/3: 2 Einheiten zurückgehalten, keine Rede")

    # Value: protects=a withheld_reden gap with no count never prints the word None; fails_when=the note interpolates a missing count; why_new=gap.get returned None and the note read "None Reden zurückgehalten"; seam=gap_note
    def test_the_gap_note_without_a_withheld_count_prints_no_number(self) -> None:
        for gap in (
            {"document_number": "18/3", "date": "2014-01-01", "reason": "withheld_reden"},
            {"document_number": "18/3", "date": "2014-01-01", "reason": "withheld_reden", "withheld_reden": None},
        ):
            self.assertEqual(facts.gap_note([gap], "speeches"), "Sitzung 18/3: Einheiten zurückgehalten")

    # Value: protects=every speeches Fakt of the week and month that holds the sitting is incomplete, votes untouched; fails_when=withheld Reden reach a published Fakt; why_new=end to end through compute; seam=compute
    def test_a_withheld_rede_keeps_its_week_and_month_incomplete_for_speeches_only(self) -> None:
        specs = week_specs(10)
        specs[4]["withheld"] = [{"redner_id": "x-Ada Lovelace", "rede_id": "IDW", "sequence": 9}]
        seeded = self.seed(specs)
        completeness = facts.completeness_from_reports([
            self.parsed_report(spec["document_number"], withheld_unit_count=1 if spec.get("withheld") else 0, withheld_rede_count=1 if spec.get("withheld") else 0)
            for spec in specs
        ])
        rows = facts.compute(self.conn, facts.ALL_REGISTRY, completeness, catalog=seeded["catalog"], built={"votes"})
        year, iso_week, _ = facts.date.fromisoformat(specs[4]["date"]).isocalendar()
        week = f"{year}-W{iso_week:02d}"
        month = specs[4]["date"][:7]
        by = {(row["metric_id"], row["period_key"]): row for row in rows}
        for metric in facts.ALL_REGISTRY:
            cell = (metric["id"], month if metric.get("period_kind") == "month" else week)
            if cell not in by:
                continue
            with self.subTest(metric["id"]):
                expected = 0 if metric["coverage"] == "speeches" else 1
                self.assertEqual(by[cell]["complete"], expected)
                if not expected:
                    self.assertEqual(by[cell]["publishable"], 0)
        self.assertEqual(by[(LAENGSTE, week)]["complete"], 0)
        self.assertEqual(by[(KNAPPSTE, week)]["complete"], 1)
        notes = facts.gap_notes(facts.load_protocols(self.conn), completeness, seeded["catalog"])
        sitting = specs[4]["document_number"]
        self.assertEqual(notes[("week", week, "speeches")], f"Sitzung {sitting}: 1 Rede zurückgehalten")
        self.assertEqual(notes[("month", month, "speeches")], f"Sitzung {sitting}: 1 Rede zurückgehalten")
        self.assertNotIn(("week", week, "votes"), notes)

    def test_the_build_and_the_replay_derive_the_same_map(self) -> None:
        # D10: one function, fed the build's in-memory entries or the same
        # reports read back from data/plenarprotokoll-*.json.
        reports = [
            {
                "protocol": {"dokumentnummer": "21/90"},
                "validation_summary": {"xml_speech_count": 10, "withheld_unit_count": 0, "withheld_rede_count": 0, **WHOLE},
                "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": "2026-09-28T10:00:00Z"}},
            }
        ]
        entries = [{"report": reports[0], "report_path": "ignored"}]
        self.assertEqual(
            facts.completeness_from_entries(entries),
            facts.completeness_from_reports(reports),
        )

    def test_an_entry_without_a_report_is_skipped(self) -> None:
        self.assertEqual(facts.completeness_from_entries([{"report": None}, {}]), {})

    def test_the_ongoing_month_is_never_complete_however_complete_its_sittings_are(self) -> None:
        # Every sitting recorded so far in 2020-07 has a complete report, but
        # "today" falls inside that same calendar month: a later sitting
        # could still occur and change its winner, so it must not publish yet.
        self.seed(month_specs(7, year=2020))
        rows = self.rows_for(
            self.compute(registry=facts.MONTHLY_REGISTRY, today=facts.date(2020, 7, 20)),
            AKTIVSTE,
        )
        self.assertEqual(rows[-1]["period_key"], "2020-07")
        self.assertEqual(rows[-1]["complete"], 0)
        self.assertIsNone(rows[-1]["value"])
        # A month that has actually closed by "today" is unaffected.
        self.assertEqual(rows[-2]["period_key"], "2020-06")
        self.assertEqual(rows[-2]["complete"], 1)


# ---------------------------------------------------------------------------
# T5: the engine in the build.
# ---------------------------------------------------------------------------


class CatalogCompletenessTests(StoreCase):
    """C1/E1/E11: a period is judged against the sittings DIP lists, not the
    sittings the store happens to hold."""

    @staticmethod
    def extra_sittings(index: int, numbers: tuple[str, ...], *, year: int = 2025) -> list[dict[str, str]]:
        """Catalog sittings on other days of the ISO week `week_specs` puts sitting `index` in."""
        return [
            {"document_number": number, "date": facts.date.fromisocalendar(year, 3 + index, 2 + offset).isoformat()}
            for offset, number in enumerate(numbers)
        ]

    def periods(self, rows, metric_id=LAENGSTE):
        return {row["period_key"]: row for row in self.rows_for(rows, metric_id)}

    def test_catalog_three_store_one_is_incomplete_and_unpublishable(self) -> None:
        seeded = self.seed(week_specs(10))
        listed = seeded["catalog_sittings"] + self.extra_sittings(4, ("21/50", "21/51"))
        rows = self.compute(catalog=_facts_fixture.catalog_for(listed))
        for metric_id in (LAENGSTE, KNAPPSTE):
            row = self.rows_for(rows, metric_id)[4]
            self.assertEqual((row["complete"], row["publishable"]), (0, 0), metric_id)
            self.assertIsNone(row["value"])
        # The other weeks are untouched, and the gap never enters a baseline.
        self.assertEqual(self.rows_for(rows, LAENGSTE)[3]["complete"], 1)
        self.assertEqual(self.rows_for(rows, LAENGSTE)[5]["baseline_count"], 4)

    def test_catalog_three_store_three_is_complete(self) -> None:
        specs = week_specs(10)
        day = facts.date.fromisocalendar(2025, 7, 2)
        specs += [
            {**week_specs(1)[0], "document_number": number, "date": (day + timedelta(days=offset * 2)).isoformat()}
            for offset, number in enumerate(("21/50", "21/51"))
        ]
        seeded = self.seed(specs)
        self.assertEqual(len(seeded["catalog_sittings"]), 12)
        row = self.rows_for(self.compute(), LAENGSTE)[4]
        self.assertEqual(row["complete"], 1)
        self.assertIsNotNone(row["value"])

    def test_a_week_with_zero_persisted_sittings_is_still_judged(self) -> None:
        specs = week_specs(10)
        missing = specs.pop(4)
        seeded = self.seed(specs)
        listed = seeded["catalog_sittings"] + [
            {"document_number": missing["document_number"], "date": missing["date"]}
        ]
        rows = self.compute(catalog=_facts_fixture.catalog_for(listed))
        weekly = self.rows_for(rows, LAENGSTE)
        self.assertEqual(len(weekly), 10)
        empty = self.periods(rows)["2025-W07"]
        self.assertEqual((empty["complete"], empty["publishable"], empty["wahlperiode"]), (0, 0, 21))
        self.assertIsNone(empty["value"])
        # It never enters a baseline either.
        self.assertEqual(weekly[5]["baseline_count"], 4)

    def test_a_month_with_zero_persisted_sittings_is_still_judged(self) -> None:
        specs = month_specs(8)
        missing = specs.pop(3)
        seeded = self.seed(specs)
        listed = seeded["catalog_sittings"] + [
            {"document_number": missing["document_number"], "date": missing["date"]}
        ]
        rows = self.compute(registry=facts.MONTHLY_REGISTRY, catalog=_facts_fixture.catalog_for(listed))
        monthly = self.rows_for(rows, AKTIVSTE)
        self.assertEqual(len(monthly), 8)
        empty = self.periods(rows, AKTIVSTE)["2025-04"]
        self.assertEqual((empty["complete"], empty["publishable"], empty["period_kind"]), (0, 0, "month"))
        self.assertIsNone(empty["value"])

    def test_no_catalog_means_no_period_is_complete(self) -> None:
        self.seed(week_specs(10))
        for catalog in (None, _facts_fixture.catalog_for([], authoritative=False)):
            with self.subTest(catalog=catalog):
                rows = self.compute(catalog=catalog)
                self.assertTrue(rows)
                self.assertEqual({row["complete"] for row in rows}, {0})
                self.assertEqual({row["publishable"] for row in rows}, {0})

    def test_a_narrowed_catalog_is_not_authoritative(self) -> None:
        # A catalog cut by --limit or --document-number lists fewer sittings
        # than exist; it cannot vouch for a week even when it lists the ones
        # the store holds.
        seeded = self.seed(week_specs(10))
        narrowed = _facts_fixture.catalog_for(seeded["catalog_sittings"][:3], authoritative=False)
        rows = self.compute(catalog=narrowed)
        self.assertEqual({row["complete"] for row in rows}, {0})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / facts.CATALOG_FILENAME
            for label, payload in (
                ("older list-shaped file", "[]"),
                ("not authoritative", '{"authoritative": false, "protocols": []}'),
                ("no protocols", '{"authoritative": true}'),
                ("unreadable", "{"),
                ("not UTF-8", b"\xff\xfe{"),
            ):
                with self.subTest(label):
                    path.write_bytes(payload) if isinstance(payload, bytes) else path.write_text(payload, encoding="utf-8")
                    self.assertIsNone(facts.load_sitting_catalog(path))
            self.assertIsNone(facts.load_sitting_catalog(Path(tmp) / "missing.json"))
            path.write_text(
                json.dumps({"authoritative": True, "fetched_at": "2026-09-28T10:00:00Z", "protocols": [
                    {"dokumentnummer": "21/2", "datum": "2025-01-02"},
                    {"dokumentnummer": "21/1", "datum": "2025-01-01"},
                    {"dokumentnummer": "kaputt", "datum": "2025-01-03"},
                    {"dokumentnummer": "21/3"},
                ]}),
                encoding="utf-8",
            )
            loaded = facts.load_sitting_catalog(path)
        self.assertTrue(loaded.authoritative)
        self.assertEqual([s["document_number"] for s in loaded.sittings], ["21/1", "21/2"])
        self.assertEqual((loaded.unusable, loaded.fetched_at), (2, "2026-09-28T10:00:00Z"))

    def test_the_judged_range_starts_at_the_earliest_persisted_sitting(self) -> None:
        # The catalog reaches back to 1949: judging all of it would add
        # thousands of empty periods. Before the first dossier nothing is
        # judged; after the last one, everything DIP lists is.
        seeded = self.seed(week_specs(10))
        before = [{"document_number": "19/1", "date": "2019-01-16"}, {"document_number": "20/9", "date": "2024-11-20"}]  # pregate-literal: EXPORT_FORMAT=16 an unrelated number (date, count or id), not the constant
        after = [{"document_number": "21/99", "date": "2025-06-11"}]
        rows = self.compute(catalog=_facts_fixture.catalog_for(seeded["catalog_sittings"] + before + after))
        weekly = self.rows_for(rows, LAENGSTE)
        keys = [row["period_key"] for row in weekly]
        self.assertEqual(len(weekly), 11)
        self.assertNotIn("2019-W03", keys)
        self.assertNotIn("2024-W47", keys)
        self.assertEqual(keys[-1], "2025-W24")
        self.assertEqual((weekly[-1]["complete"], weekly[-1]["publishable"]), (0, 0))

    def test_a_sitting_the_catalog_omits_is_judged_by_its_own_state(self) -> None:
        specs = week_specs(10)
        specs[4]["complete"] = {"speeches": False}
        seeded = self.seed(specs)
        listed = [s for s in seeded["catalog_sittings"] if s["document_number"] != "21/1"]
        rows = self.compute(catalog=_facts_fixture.catalog_for(listed))
        weekly = self.rows_for(rows, LAENGSTE)
        self.assertEqual(weekly[0]["complete"], 1)
        self.assertEqual(weekly[4]["complete"], 0)

    def test_legacy_reports_make_votes_facts_incomplete_and_leave_speech_facts_alone(self) -> None:
        specs = week_specs(10)
        seeded = self.seed(specs)
        reports = [
            {"protocol": {"dokumentnummer": spec["document_number"]}, "validation_summary": {"xml_speech_count": 5, "withheld_unit_count": 0, "withheld_rede_count": 0, **WHOLE}}
            for spec in specs
        ]
        completeness = facts.completeness_from_reports(reports)
        rows = facts.compute(self.conn, facts.REGISTRY, completeness, catalog=seeded["catalog"], built={"votes"})
        self.assertEqual({row["complete"] for row in self.rows_for(rows, KNAPPSTE)}, {0})
        self.assertEqual({row["complete"] for row in self.rows_for(rows, LAENGSTE)}, {1})

    def test_cached_votes_without_acquired_at_make_votes_facts_incomplete(self) -> None:
        specs = week_specs(10)
        seeded = self.seed(specs)
        reports = [
            {
                "protocol": {"dokumentnummer": spec["document_number"]},
                "validation_summary": {"xml_speech_count": 5, "withheld_unit_count": 0, "withheld_rede_count": 0, "roll_call_scan_end": "date_passed", **WHOLE},
                "acquisition": {"votes": {"acquisition_state": "complete", "acquired_at": None if index == 4 else "2026-09-28T10:00:00Z"}},
            }
            for index, spec in enumerate(specs)
        ]
        rows = facts.compute(
            self.conn, facts.REGISTRY, facts.completeness_from_reports(reports), catalog=seeded["catalog"], built={"votes"}
        )
        flags = [row["complete"] for row in self.rows_for(rows, KNAPPSTE)]
        self.assertEqual(flags, [1, 1, 1, 1, 0, 1, 1, 1, 1, 1])

    def test_period_gaps_name_the_sitting_and_the_reason(self) -> None:
        seeded = self.seed(week_specs(10))
        listed = seeded["catalog_sittings"] + self.extra_sittings(4, ("21/50",))
        completeness = dict(seeded["completeness"])
        completeness["21/5"] = {"votes": False, "speeches": True, "reasons": {"votes": "votes partial (scan_budget_exhausted)"}}
        del completeness["21/3"]
        weeks, _months = facts.build_periods(facts.load_protocols(self.conn), _facts_fixture.catalog_for(listed))
        by_key = {week.period_key: week for week in weeks}
        gaps = facts.period_gaps(by_key["2025-W07"], completeness, "votes")
        self.assertEqual(
            [(g["document_number"], g["reason"]) for g in gaps],
            [("21/50", "not_persisted"), ("21/5", "votes partial (scan_budget_exhausted)")],
        )
        self.assertEqual(
            [(g["document_number"], g["reason"]) for g in facts.period_gaps(by_key["2025-W05"], completeness, "votes")],
            [("21/3", "no_report")],
        )
        # The same week is complete for the domain nothing is wrong with.
        self.assertEqual(facts.period_gaps(by_key["2025-W07"], completeness, "speeches")[0]["reason"], "not_persisted")

    def test_a_catalog_entry_in_the_judged_range_that_cannot_be_placed_is_reported(self) -> None:
        seeded = self.seed(week_specs(10))
        entries = seeded["catalog_sittings"] + [
            {"dokumentnummer": "SDr 1989/06", "datum": "1989-06-17"},  # old Sonderdruck: expected, silent
            {"dokumentnummer": "Sonder 5", "datum": "2025-02-01"},  # inside the judged range
        ]
        catalog = facts.sitting_catalog(entries, authoritative=True)
        self.assertEqual(catalog.unusable, 2)
        conn = self.writable()
        out = io.StringIO()
        facts.compute_and_store(
            conn, facts.REGISTRY, seeded["completeness"], catalog=catalog, built={"votes"}, out=out
        )
        text = out.getvalue()
        self.assertIn("1 catalog entries inside the judged range have no usable document number", text)
        self.assertIn("Sonder 5 (2025-02-01)", text)
        self.assertNotIn("SDr 1989/06", text)

    def test_a_store_whose_protocols_have_no_dates_does_not_crash_the_engine(self) -> None:
        seeded = self.seed(week_specs(3))
        conn = self.writable()
        conn.execute("UPDATE protocols SET date = NULL")
        conn.commit()
        catalog = facts.sitting_catalog([{"dokumentnummer": "Sonder 5", "datum": "2025-02-01"}], authoritative=True)
        with self.assertRaises(facts.FactsError):  # sitting_weeks refuses undated protocols, as before
            facts.compute_and_store(conn, facts.REGISTRY, seeded["completeness"], catalog=catalog, built={"votes"}, out=io.StringIO())

    def test_compute_and_store_says_once_when_there_is_no_catalog(self) -> None:
        self.seed(week_specs(10))
        conn = self.writable()
        out = io.StringIO()
        report = facts.compute_and_store(
            conn, facts.REGISTRY, self.seeded["completeness"], catalog=None, built={"votes"}, out=out
        )
        self.assertEqual(out.getvalue().count("no authoritative sitting catalog"), 1)
        self.assertEqual(report["posted"], 0)


class EngineTests(StoreCase):
    def store_all(self, specs=None, **kwargs):
        self.seed(specs or week_specs(12))
        conn = self.writable()
        report = facts.compute_and_store(
            conn, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet(), **kwargs
        )
        return conn, report

    def test_the_engine_writes_the_three_tables(self) -> None:
        conn, report = self.store_all()
        self.assertTrue(report["written"])
        metrics = facts.load_metrics(conn)
        self.assertEqual([m["id"] for m in metrics], [m["id"] for m in facts.REGISTRY])
        self.assertEqual(
            metrics[0]["sql_sha256"], facts.sql_sha256(facts.REGISTRY_BY_ID[metrics[0]["id"]])
        )
        stored = facts.load_facts(conn)
        self.assertEqual(len(stored), len(report["rows"]))
        posted = [row for row in stored if row["publishable"]]
        self.assertTrue(posted)
        self.assertEqual({row["period_kind"] for row in stored}, {"week"})
        for row in posted:
            self.assertGreaterEqual(row["rank"], 1)
            self.assertTrue(row["receipts"])

    def test_the_engine_writes_both_weekly_and_monthly_facts(self) -> None:
        # T11: compute_and_store's production call site (run_facts_engine)
        # passes facts.ALL_REGISTRY, not facts.REGISTRY -- both period kinds
        # must land in the same three tables from one call.
        specs = week_specs(12) + month_specs(7, start_number=101, year=2020)
        self.seed(specs)
        conn = self.writable()
        report = facts.compute_and_store(conn, facts.ALL_REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet())
        self.assertTrue(report["written"])
        metrics = facts.load_metrics(conn)
        self.assertEqual([m["id"] for m in metrics], [m["id"] for m in facts.ALL_REGISTRY])
        stored = facts.load_facts(conn)
        self.assertEqual({row["period_kind"] for row in stored}, {"week", "month"})
        monthly_posted = [row for row in stored if row["period_kind"] == "month" and row["publishable"]]
        self.assertTrue(monthly_posted)
        for row in monthly_posted:
            self.assertGreaterEqual(row["rank"], 1)
            self.assertTrue(row["receipts"])
        self.assertEqual(facts.read_snapshot(conn), facts.snapshot_from_rows(
            facts.ALL_REGISTRY, report["rows"], coverage=facts.coverage_label(conn)))

    def test_receipts_round_trip_with_their_fact(self) -> None:
        conn, _ = self.store_all()
        stored = {
            (row["period_key"], row["metric_id"]): row for row in facts.load_facts(conn)
        }
        computed = {
            (row["period_key"], row["metric_id"]): row for row in self.compute()
        }
        for key, row in computed.items():
            with self.subTest(fact=key):
                self.assertEqual(
                    [r["entity_kind"] for r in stored[key]["receipts"]],
                    [r["entity_kind"] for r in row["receipts"]],
                )
                self.assertEqual(
                    [r["rede_id"] for r in stored[key]["receipts"]],
                    [r["rede_id"] for r in row["receipts"]],
                )

    def test_a_second_run_on_an_unchanged_store_writes_nothing(self) -> None:
        conn, _ = self.store_all()
        conn.close()
        before = self.path.stat().st_mtime_ns
        again = sqlite3.connect(self.path)
        again.row_factory = sqlite3.Row
        try:
            report = facts.compute_and_store(
                again, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
            )
        finally:
            again.close()
        self.assertFalse(report["written"])
        self.assertEqual(self.path.stat().st_mtime_ns, before)

    def test_a_changed_value_rewrites_even_when_the_posted_facts_are_the_same(self) -> None:
        conn, _ = self.store_all()
        before = {
            (row["period_key"], row["metric_id"]): row["value"] for row in facts.load_facts(conn)
        }
        # Lengthen the runner-up speech of the last week: the same metric still
        # wins the same rank, but laengste-debatte's value moves.
        with conn:
            conn.execute(
                "UPDATE speeches SET char_count = char_count + 7 "
                "WHERE protocol_id = 'p12' AND rede_id = 'ID1200200'"
            )
        report = facts.compute_and_store(
            conn, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
        )
        self.assertTrue(report["written"])
        after = {
            (row["period_key"], row["metric_id"]): row["value"] for row in facts.load_facts(conn)
        }
        changed = {key for key in before if before[key] != after[key]}
        self.assertEqual(changed, {("2025-W14", DEBATTE)})
        # D11: the report names a week whose posted metric *or* value moved,
        # so a silent value correction still shows up in the build log.
        self.assertEqual(len(report["changed_winners"]), 1)
        self.assertIn("(3150)", report["changed_winners"][0])
        self.assertIn("(3157)", report["changed_winners"][0])

    def test_a_changed_posted_fact_is_reported(self) -> None:
        conn, _ = self.store_all()
        with conn:
            # A data correction that pushes the last week's longest speech
            # below every prior week: its card disappears.
            conn.execute("UPDATE speeches SET char_count = 1 WHERE protocol_id = 'p12'")
        report = facts.compute_and_store(
            conn, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
        )
        self.assertTrue(report["written"])
        self.assertEqual(len(report["changed_winners"]), 1)
        line = report["changed_winners"][0]
        self.assertTrue(line.startswith("2025-W14: "))
        self.assertIn(LAENGSTE, line)

    def test_a_reattributed_lead_receipt_is_reported_even_when_rank_and_value_hold(self) -> None:
        conn, _ = self.store_all()
        before = {
            (row["period_key"], row["metric_id"]): row["receipts"][0]["rede_id"]
            for row in facts.load_facts(conn)
            if row["publishable"]
        }
        # Swap the two speeches' lengths on the last week: the winning
        # char_count (2100) is unchanged, but a different rede_id now carries
        # it -- a correction that reattributes the fact without moving its
        # rank or value.
        with conn:
            conn.execute(
                "UPDATE speeches SET char_count = 1050 WHERE protocol_id = 'p12' AND rede_id = 'ID1200100'"
            )
            conn.execute(
                "UPDATE speeches SET char_count = 2100 WHERE protocol_id = 'p12' AND rede_id = 'ID1200200'"
            )
        report = facts.compute_and_store(
            conn, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
        )
        self.assertTrue(report["written"])
        after = {
            (row["period_key"], row["metric_id"]): row["receipts"][0]["rede_id"]
            for row in facts.load_facts(conn)
            if row["publishable"]
        }
        self.assertEqual(before[("2025-W14", LAENGSTE)], "ID1200100")
        self.assertEqual(after[("2025-W14", LAENGSTE)], "ID1200200")
        # The rank/value pair alone would look unchanged; only the receipt
        # identity moved, and that must still surface as a changed winner.
        self.assertEqual(len(report["changed_winners"]), 1)
        line = report["changed_winners"][0]
        self.assertTrue(line.startswith("2025-W14: "))
        self.assertIn(LAENGSTE, line)

    def test_a_crash_mid_write_leaves_the_previous_rows_intact(self) -> None:
        conn, _ = self.store_all()
        good = facts.read_snapshot(conn)
        broken = {key: list(values) for key, values in good.items()}
        # A duplicate (metric_id, period_kind, period_key) trips the UNIQUE
        # constraint after every earlier row has already been inserted.
        broken["facts"] = broken["facts"] + [broken["facts"][0]]
        with self.assertRaises(sqlite3.IntegrityError):
            facts.write_snapshot(conn, broken)
        self.assertEqual(facts.read_snapshot(conn), good)

    def test_reading_a_store_without_the_tables_yields_an_empty_archive(self) -> None:
        self.seed(week_specs(2))
        self.assertIsNone(facts.read_snapshot(self.conn))
        self.assertEqual(facts.load_facts(self.conn), [])
        self.assertEqual(facts.load_metrics(self.conn), [])

    def test_a_metric_whose_sql_raises_aborts_the_engine_naming_the_metric(self) -> None:
        self.seed(week_specs(2))
        conn = self.writable()
        broken = tuple(
            {**metric, "sql": "SELECT * FROM nope"} if metric["id"] == SITZUNG else metric
            for metric in facts.REGISTRY
        )
        with self.assertRaises(facts.FactsError) as ctx:
            facts.compute_and_store(
                conn, broken, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
            )
        self.assertIn(SITZUNG, str(ctx.exception))
        self.assertFalse(facts.tables_exist(conn))

    def test_a_changed_metric_sql_rewrites_the_three_tables(self) -> None:
        conn, _ = self.store_all()
        relabelled = tuple(
            {**metric, "title": "Die allerlängste Rede der Woche"} if metric["id"] == LAENGSTE else metric
            for metric in facts.REGISTRY
        )
        report = facts.compute_and_store(
            conn, relabelled, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
        )
        self.assertTrue(report["written"])
        stored = {metric["id"]: metric for metric in facts.load_metrics(conn)}
        self.assertEqual(stored[LAENGSTE]["title"], "Die allerlängste Rede der Woche")

    def test_a_store_written_by_an_older_schema_is_rebuilt_not_read(self) -> None:
        # The engine owns these tables and rewrites all three as one unit, so a
        # leftover table from an earlier registry revision is dropped rather
        # than migrated. Without this a build against such a store would fail
        # with "no such column".
        conn, _ = self.store_all()
        with conn:
            conn.execute("ALTER TABLE facts DROP COLUMN withheld")
        self.assertFalse(facts.tables_exist(conn))
        self.assertIsNone(facts.read_snapshot(conn))
        self.assertEqual(facts.load_facts(conn), [])
        report = facts.compute_and_store(
            conn, facts.REGISTRY, self.seeded["completeness"], catalog=self.seeded["catalog"], out=quiet()
        )
        self.assertTrue(report["written"])
        self.assertTrue(facts.tables_exist(conn))
        self.assertEqual(len(facts.load_facts(conn)), len(report["rows"]))

    def test_a_snapshot_round_trips_through_the_store(self) -> None:
        conn, _ = self.store_all()
        snapshot = facts.read_snapshot(conn)
        self.assertEqual(
            snapshot, facts.snapshot_from_rows(facts.REGISTRY, self.compute(), coverage=facts.coverage_label(self.conn))
        )


# ---------------------------------------------------------------------------
# Card copy and the SVG card.
# ---------------------------------------------------------------------------


class ChangedWinnerIdentityTests(unittest.TestCase):
    """E7: a vote has no rede_id or page, so only its official page tells two
    votes of one sitting apart."""

    @staticmethod
    def snapshot(url: str, value: float = 5.0):
        row = {
            "metric_id": facts.REGISTRY[0]["id"], "metric_version": 1, "period_kind": "week",
            "period_key": "2026-W10", "iso_year": 2026, "iso_week": 10, "wahlperiode": 21,
            "complete": 1, "week_n": 9, "value": value, "denominator": None, "baseline_kind": None,
            "baseline_count": None, "baseline_from": None, "baseline_to": None,
            "baseline_label": None, "percentile": 0.9, "eligible": 1, "withheld": None,
            "publishable": 1, "rank": 1,
            "receipts": [{
                "entity_kind": "vote", "document_number": "21/1", "rede_id": None, "page": None,
                "page_quadrant": None, "official_url": url, "position": 0,
            }],
        }
        return facts.snapshot_from_rows(facts.REGISTRY, [row])

    def test_an_equal_value_switch_between_two_votes_of_one_sitting_is_reported(self) -> None:
        was = self.snapshot("https://www.bundestag.de/abstimmung?id=1")
        now = self.snapshot("https://www.bundestag.de/abstimmung?id=2")
        lines = facts.changed_winners(was, now)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("2026-W10: "))
        # Both identities are printed so the log line can be checked by hand.
        self.assertIn("abstimmung?id=1", lines[0])
        self.assertIn("abstimmung?id=2", lines[0])
        self.assertIn("(5)", lines[0])

    def test_the_same_vote_is_not_reported(self) -> None:
        url = "https://www.bundestag.de/abstimmung?id=1"
        self.assertEqual(facts.changed_winners(self.snapshot(url), self.snapshot(url)), [])


class UnknownMetricRejectionTests(unittest.TestCase):
    """headline/card_title/card_lead each dispatch on metric_id with an
    explicit branch per registered metric; a metric the registry knows but
    none of the three has a branch for must fail loudly, not silently
    fall through to a wrong-shaped string (M3)."""

    def _row(self, **overrides):
        row = {"metric_id": "nova-metric", "value": 7, "citation": {}}
        row.update(overrides)
        return row

    def test_headline_rejects_an_unhandled_metric(self) -> None:
        with self.assertRaises(facts.FactsError) as ctx:
            facts.headline(self._row())
        self.assertIn("nova-metric", str(ctx.exception))

    def test_card_title_rejects_an_unhandled_metric(self) -> None:
        with self.assertRaises(facts.FactsError) as ctx:
            facts.card_title(self._row())
        self.assertIn("nova-metric", str(ctx.exception))

    def test_card_lead_rejects_a_registered_but_unhandled_metric(self) -> None:
        nova = {**facts.REGISTRY_BY_ID[LAENGSTE], "id": "nova-metric", "title": "Nova"}
        with unittest.mock.patch.dict(facts.REGISTRY_BY_ID, {"nova-metric": nova}):
            with self.assertRaises(facts.FactsError) as ctx:
                facts.card_lead(self._row())
        self.assertIn("nova-metric", str(ctx.exception))


class CardTests(StoreCase):
    LONG_TITLE = (
        "Entschließungsantrag der Fraktionen SPD, CDU/CSU und BÜNDNIS 90/DIE GRÜNEN zu der "
        "Abgabe einer Regierungserklärung durch den Bundeskanzler zum Europäischen Rat"
    )

    def test_wrap_lines_caps_at_three_lines_with_a_word_boundary_ellipsis(self) -> None:
        words = [f"Wort{i}" for i in range(60)]
        lines = facts.wrap_lines(" ".join(words), width=30, max_lines=3)
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[-1].endswith("…"))
        kept = " ".join(lines)[:-1].split()
        self.assertEqual(kept, words[: len(kept)])
        self.assertTrue(all(len(line) <= 30 for line in lines))
        self.assertEqual(facts.wrap_lines("kurz", width=30, max_lines=3), ["kurz"])

    def test_card_wraps_the_longest_title_to_three_lines(self) -> None:
        self.assertGreaterEqual(len(self.LONG_TITLE), 140)
        specs = week_specs(9)
        specs[8]["votes"] = [(250, 249, self.LONG_TITLE)]
        self.seed(specs)
        winner = next(
            row for row in self.compute() if row["publishable"] and row["metric_id"] == KNAPPSTE
        )
        svg = facts.render_card(winner)
        root = ET.fromstring(svg)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        title = root.find(".//svg:text[@class='title']", ns)
        spans = [span.text for span in title.findall("svg:tspan", ns)]
        self.assertLessEqual(len(spans), 3)
        self.assertTrue(spans[-1].endswith("…"))
        headline = root.find(".//svg:text[@class='headline']", ns)
        self.assertEqual("".join(headline.itertext()).strip(), "250 : 249")
        self.assertIn('font-family="Helvetica Neue, Arial, sans-serif"', svg)
        self.assertNotIn("<filter", svg)
        self.assertNotIn("Gradient", svg)

    def test_the_longest_speech_card_names_its_topic(self) -> None:
        # A0 feedback (docs/designs/fakt-der-woche.md): without the topic
        # the card "feels a little random" - card_title() for laengste-rede
        # names only the speaker, so the SVG needs its own topic line
        # (the HTML page already gets it via card_lead()'s _topic_clause).
        self.seed(week_specs(9))
        winner = next(
            row for row in self.compute() if row["publishable"] and row["metric_id"] == LAENGSTE
        )
        self.assertEqual(winner["citation"]["topic"], "Haushaltsbegleitgesetz 2027")
        svg = facts.render_card(winner)
        root = ET.fromstring(svg)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        topic = root.find(".//svg:text[@class='topic']", ns)
        self.assertIsNotNone(topic)
        self.assertEqual("".join(topic.itertext()).strip(), "Thema: Haushaltsbegleitgesetz 2027")

    def test_a_card_for_a_metric_other_than_the_longest_speech_has_no_topic_line(self) -> None:
        # laengste-debatte's own title already IS the topic (card_title()
        # returns citation["topic"] directly) - it must not get a second,
        # redundant topic line the way laengste-rede does.
        self.seed(week_specs(9))
        winner = next(
            row for row in self.compute() if row["publishable"] and row["metric_id"] == DEBATTE
        )
        svg = facts.render_card(winner)
        root = ET.fromstring(svg)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        topic = root.find(".//svg:text[@class='topic']", ns)
        self.assertEqual(list(topic.findall("svg:tspan", ns)), [])

    def test_every_metric_renders_a_sentence_naming_its_population(self) -> None:
        specs = week_specs(9, speaker="Friedrich Merz", party="CDU/CSU")
        # Week 9's vote has to be the closest so far, or the min-direction
        # metric reads 0 % and its clause says so instead.
        specs[8]["closest"] = (250, 249)
        self.seed(specs)
        rows = self.compute()
        speech = self.rows_for(rows, LAENGSTE)[8]
        self.assertEqual(
            facts.card_sentence(speech),
            "Die längste Rede der Woche: 1.800 Zeichen von Friedrich Merz (CDU/CSU) "
            "zum Thema „Haushaltsbegleitgesetz 2027“, länger als 100 % der wöchentlichen "
            "Spitzenreden seit Beginn der 21. Wahlperiode.",
        )
        vote = self.rows_for(rows, KNAPPSTE)[8]
        self.assertTrue(
            facts.card_sentence(vote).startswith(
                "Die knappste Abstimmung der Woche: 250 zu 249 zu „Abstimmung 21/9“, knapper als "
            )
        )
        self.assertIn(
            "der wöchentlich knappsten Abstimmungen seit Beginn der 21. Wahlperiode.",
            facts.card_sentence(vote),
        )
        debate = self.rows_for(rows, DEBATTE)[8]
        self.assertIn("der wöchentlichen Spitzendebatten", facts.card_sentence(debate))
        # Every registered metric has its own population phrase.
        self.assertEqual(set(facts.POPULATION_PHRASES), set(facts.REGISTRY_BY_ID))

    def test_the_card_names_the_topic_of_the_speech(self) -> None:
        specs = week_specs(9)
        specs[8]["items"] = [{"heading": "TOP 1", "proceeding_title": "Bundeshaushalt 2027"}]
        self.seed(specs)
        speech = self.rows_for(self.compute(), LAENGSTE)[8]
        self.assertIn("zum Thema „Bundeshaushalt 2027“", facts.card_sentence(speech))

    def test_a_metric_caveat_renders_on_its_card(self) -> None:
        self.seed(
            [
                {
                    "document_number": "21/1",
                    "date": "2025-03-25",
                    "votes": [MeisteAbweichlerTests.VOTE],
                }
            ]
        )
        ns = {"svg": "http://www.w3.org/2000/svg"}
        for metric_id in (ABWEICHLER, KNAPPSTE):
            with self.subTest(metric=metric_id):
                row = self.one(metric_id)
                self.assertEqual(facts.card_caveat(row), facts.REGISTRY_BY_ID[metric_id]["caveat"])
                caveat = ET.fromstring(facts.render_card(row)).find(".//svg:text[@class='caveat']", ns)
                # The whole caveat, not the first two lines of it (D27).
                shown = " ".join(span.text for span in caveat.findall("svg:tspan", ns))
                self.assertEqual(" ".join(shown.split()), " ".join(facts.card_caveat(row).split()))
        self.assertIn("Gewissensfragen", facts.card_caveat(self.one(ABWEICHLER)))
        # laengste-rede states no caveat; the two vote metrics and erste-reden do.
        self.assertIsNone(facts.card_caveat({"metric_id": LAENGSTE}))
        self.assertEqual(
            {metric["id"] for metric in facts.REGISTRY if metric["caveat"]},
            set(facts.REQUIRED_CAVEATS),
        )

    def test_one_svg_per_posted_fact_byte_identical_on_rerun(self) -> None:
        self.seed(week_specs(12))
        rows = self.compute()
        with tempfile.TemporaryDirectory() as cards:
            first = facts.write_cards(rows, Path(cards))
            self.assertGreaterEqual(len(first), 1)
            bytes_first = {path.name: path.read_bytes() for path in first}
            second = facts.write_cards(rows, Path(cards))
            bytes_second = {path.name: path.read_bytes() for path in second}
        self.assertEqual(bytes_first, bytes_second)
        # D21: one card per posted fact, named <period_key>-<metric_id>.svg.
        self.assertEqual(
            sorted(bytes_first),
            sorted(
                f"2025-W{week:02d}-{metric}.svg"
                for week in range(11, 15)
                for metric in (DEBATTE, LAENGSTE)
            ),
        )

    def test_a_monthly_card_reads_fakt_des_monats_not_kw(self) -> None:
        self.seed(month_specs(7, year=2020))
        row = self.one(AKTIVSTE, registry=facts.MONTHLY_REGISTRY, index=-1)
        self.assertTrue(row["publishable"])
        svg = facts.render_card(row)
        self.assertIn("FAKT DES MONATS", svg)
        self.assertIn(facts.month_display(row["period_key"]), svg)
        self.assertNotIn("KW ", svg)
        root = ET.fromstring(svg)
        ns = {"svg": "http://www.w3.org/2000/svg"}
        footer = root.find(".//svg:text[@class='footer']", ns)
        self.assertIn("Monate", "".join(footer.itertext()))
        self.assertNotIn("Wochen", "".join(footer.itertext()))

    # Value: protects=the card footer, one unwrapped 26px SVG line, stays inside the card at the longest wording the baseline can produce; fails_when=the period noun or label format grows past the width the 24px caveat wraps at, scaled to 26px; why_new="Wochen mit Sitzung" replaced the shorter "Sitzungswochen"; seam=none; no_claim=real glyph metrics
    def test_the_longest_weekly_footer_fits_one_card_line(self) -> None:
        row = {"period_kind": "week", "baseline_count": 9999, "baseline_from": "2017-W43", "baseline_to": "2026-W53"}
        footer = facts.baseline_comparison_line(row)
        self.assertEqual(footer, "Vergleich: 9.999 Wochen mit Sitzung (2017-W43 bis 2026-W53)")
        # The caveat's line width in characters of its font size, scaled to the 26px footer.
        self.assertLessEqual(len(footer), facts.CARD_CAVEAT_WIDTH * facts.CARD_CAVEAT_SIZE // facts.CARD_FOOTER_SIZE)

    # Value: protects=render_card places the topic, comparison and caveat text at card_lower_layout's baselines, so the rendered four-line caveat ends at CARD_CAVEAT_LAST_Y and clears the comparison above it; fails_when=render_card goes back to fixed y values and the long caveat runs into the comparison; why_new=test_the_lower_blocks_never_overlap checks the layout function, not that the SVG uses it; seam=none; no_claim=real glyph metrics
    def test_the_rendered_card_places_its_caveat_below_the_comparison(self) -> None:
        self.seed([{"document_number": "21/1", "date": "2025-03-25", "votes": [MeisteAbweichlerTests.VOTE]}])
        ns = {"svg": "http://www.w3.org/2000/svg"}
        for metric_id in (ABWEICHLER, KNAPPSTE):
            with self.subTest(metric=metric_id):
                root = ET.fromstring(facts.render_card(self.one(metric_id)))
                block = {
                    name: root.find(f".//svg:text[@class='{name}']", ns) for name in ("comparison", "caveat")
                }
                spans = {name: len(node.findall("svg:tspan", ns)) for name, node in block.items()}
                self.assertGreater(spans["caveat"], 2)  # the card now shows more than the old two lines
                layout = facts.card_lower_layout(comparison_lines=spans["comparison"], caveat_lines=spans["caveat"])
                self.assertEqual(int(block["comparison"].get("y")), layout.comparison_y)
                self.assertEqual(int(block["caveat"].get("y")), layout.caveat_y)
                caveat_last = layout.caveat_y + (spans["caveat"] - 1) * facts.CARD_CAVEAT_LINE_HEIGHT
                self.assertEqual(caveat_last, facts.CARD_CAVEAT_LAST_Y)
                comparison_last = layout.comparison_y + (spans["comparison"] - 1) * facts.CARD_COMPARISON_LINE_HEIGHT
                self.assertGreaterEqual(layout.caveat_y - comparison_last, facts.CARD_COMPARISON_CAVEAT_GAP)

    # Value: protects=every metric's caveat fits the card whole, coverage slot filled with the longest phrase it can take; fails_when=a caveat grows past CARD_CAVEAT_LINES and wrap_lines cuts it mid-sentence on the card while page and Methodik show it whole; why_new=knappste-abstimmung (4 lines) and meiste-abweichler (5) were cut to 2 (measured 2026-10-30); seam=none; no_claim=real glyph metrics
    def test_every_caveat_fits_on_the_card(self) -> None:
        for metric in facts.REGISTRY + facts.MONTHLY_REGISTRY:
            with self.subTest(metric=metric["id"]):
                row = {"metric_id": metric["id"], "coverage_label": "seit Beginn der 18. Wahlperiode"}
                lines = facts.wrap_lines(facts.card_caveat(row) or "", width=facts.CARD_CAVEAT_WIDTH, max_lines=99)
                self.assertLessEqual(len(lines), facts.CARD_CAVEAT_LINES)

    # Value: protects=the topic line, the comparison block, the caveat and the footer never overlap, down to a topic and a three-line comparison over a four-line caveat, and all stay clear of a three-line title; fails_when=the caveat grows to four lines at a fixed position and runs into the comparison, or the comparison moves up onto a topic line that stays put; why_new=the four-line caveat (2026-10-30) collided with a three-line comparison in a rendered card; code review 2026-10-31 found the moved comparison could reach the fixed topic line; seam=none; no_claim=real glyph metrics
    def test_the_lower_blocks_never_overlap(self) -> None:
        title_bottom = facts.CARD_TITLE_Y + 2 * facts.CARD_TITLE_LINE_HEIGHT + 12  # descenders of a 46px third line
        for comparison in (1, 2, 3):
            for caveat in range(facts.CARD_CAVEAT_LINES + 1):
                with self.subTest(comparison=comparison, caveat=caveat):
                    layout = facts.card_lower_layout(comparison_lines=comparison, caveat_lines=caveat)
                    # Cap heights about 3/4 of the font size, descenders about 1/4.
                    topic_top = layout.topic_y - facts.CARD_TOPIC_SIZE * 3 // 4
                    self.assertGreater(topic_top, title_bottom)
                    comparison_top = layout.comparison_y - facts.CARD_COMPARISON_SIZE * 3 // 4
                    self.assertGreater(comparison_top, layout.topic_y + facts.CARD_TOPIC_SIZE // 4)
                    comparison_last = layout.comparison_y + (comparison - 1) * facts.CARD_COMPARISON_LINE_HEIGHT
                    if caveat:
                        caveat_last = layout.caveat_y + (caveat - 1) * facts.CARD_CAVEAT_LINE_HEIGHT
                        self.assertEqual(caveat_last, facts.CARD_CAVEAT_LAST_Y)
                        self.assertGreaterEqual(layout.caveat_y - comparison_last, facts.CARD_COMPARISON_CAVEAT_GAP)
                        self.assertLessEqual(caveat_last + facts.CARD_FOOTER_SIZE, facts.CARD_FOOTER_Y)
                    else:
                        self.assertEqual(layout, (facts.CARD_TOPIC_Y, facts.CARD_COMPARISON_Y, layout.caveat_y))
        # A topic over a three-line title clears it by about 3px only under the cap-height estimate
        # above; no card has had a topic and a caveat together, so render one before giving
        # laengste-rede (the only metric with a topic line) a caveat.
        self.assertIsNone(facts.REGISTRY_BY_ID[LAENGSTE].get("caveat"))


class ReplayTests(StoreCase):
    def test_replay_is_read_only_and_reports_the_gate_and_floor_numbers(self) -> None:
        self.seed(week_specs(12))
        self.conn.close()
        before = self.path.stat().st_mtime_ns
        with tempfile.TemporaryDirectory() as cards:
            report = facts.replay(
                self.path,
                weeks=5,
                cards_dir=Path(cards),
                completeness=self.seeded["completeness"],
                catalog=self.seeded["catalog"],
            )
            self.assertEqual(len(list(Path(cards).glob("*.svg"))), 8)
        self.assertEqual(self.path.stat().st_mtime_ns, before)
        self.assertEqual(len(report["weeks"]), 5)
        gate = report["gate"]
        self.assertEqual(gate["weeks_with_a_fact"], 4)
        self.assertEqual(gate["cards_total"], 8)
        self.assertEqual({entry["floor"] for entry in gate["floor_table"]}, {0.25, 0.50, 0.75})
        for entry in gate["floor_table"]:
            self.assertLessEqual(entry["weeks"], len(report["weeks"]))
        self.assertIn("max_cards_per_speaker", gate)
        self.assertIn("posted_per_metric", gate)
        self.assertIn("changed_wp_vs_all", gate)
        self.assertEqual(len(gate["recent_cards"]), 8)

    def test_replay_defaults_to_the_catalog_cached_next_to_the_store(self) -> None:
        seeded = self.seed(week_specs(10))
        self.conn.close()
        kwargs = dict(weeks=3, cards_dir=None, completeness=seeded["completeness"])
        without = facts.replay(self.path, **kwargs)
        self.assertEqual({row["complete"] for row in without["rows"]}, {0})
        (self.path.parent / facts.CATALOG_FILENAME).write_text(
            json.dumps({"authoritative": True, "protocols": [
                {"dokumentnummer": s["document_number"], "datum": s["date"]} for s in seeded["catalog_sittings"]
            ]}),
            encoding="utf-8",
        )
        cached = facts.replay(self.path, **kwargs)
        self.assertEqual({row["complete"] for row in cached["rows"]}, {1})

    def test_print_report_renders_every_metric_column(self) -> None:
        self.seed(week_specs(12))
        self.conn.close()
        report = facts.replay(
            self.path,
            weeks=3,
            cards_dir=None,
            completeness=self.seeded["completeness"],
            catalog=self.seeded["catalog"],
        )
        out = io.StringIO()
        facts.print_report(report, out=out)
        text = out.getvalue()
        for tag in facts._SHORT_METRIC.values():
            self.assertIn(f"{tag}_value", text)
        self.assertIn("floor 0.50", text)

    @unittest.skipUnless(REAL_STORE.exists(), "real store not present")
    def test_unreparsed_reference_store_refuses_facts(self) -> None:
        conn = facts.open_readonly(REAL_STORE)
        try:
            try:
                facts.require_current_speech_rules(conn)
            except RuntimeError:
                with self.assertRaisesRegex(facts.FactsError, "--offline --repersist"):
                    facts.compute(conn, facts.MONTHLY_REGISTRY, {}, catalog=None)
            else:
                self.skipTest("reference store already uses current rules; scratch replay covers arithmetic")
        finally:
            conn.close()

    def test_a_missing_store_exits_2_without_raising(self) -> None:
        missing = self.path.parent / "does-not-exist.sqlite"
        err = io.StringIO()
        with unittest.mock.patch("sys.stderr", err):
            code = facts.main(["--replay", "1", "--store", str(missing)])
        self.assertEqual(code, 2)
        self.assertIn("store not found", err.getvalue())

    def test_a_factserror_from_replay_exits_1_without_raising(self) -> None:
        self.seed(week_specs(1))
        self.conn.close()
        err = io.StringIO()
        with unittest.mock.patch("sys.stderr", err), unittest.mock.patch.object(
            facts, "replay", side_effect=facts.FactsError("facts: boom")
        ):
            code = facts.main(["--replay", "1", "--store", str(self.path)])
        self.assertEqual(code, 1)
        self.assertIn("boom", err.getvalue())

    # Value: protects=the facts CLI prints a second report under one protocol id as one stderr line and exits 1, no traceback; fails_when=load_completeness raises something main does not catch; why_new=TODOS "Cut rule 4 and gate check 8" item 9; seam=main
    def test_the_cli_names_two_reports_with_one_protocol_id_in_one_line(self) -> None:
        self.seed(week_specs(1))
        self.conn.close()
        with tempfile.TemporaryDirectory() as tmp:
            for number in ("18/3", "18/4"):
                payload = {"protocol": {"dokumentnummer": number, "id": "4000"}, "agenda_items": []}
                (Path(tmp) / f"plenarprotokoll-{number.replace('/', '-')}.json").write_text(json.dumps(payload), encoding="utf-8")
            err = io.StringIO()
            with unittest.mock.patch("sys.stderr", err):
                code = facts.main(["--replay", "1", "--store", str(self.path), "--data-dir", tmp])
        self.assertEqual(code, 1)
        self.assertEqual(len(err.getvalue().splitlines()), 1, err.getvalue())
        self.assertIn("both carry DIP protocol id 4000", err.getvalue())


if __name__ == "__main__":
    unittest.main()
