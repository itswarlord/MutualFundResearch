"""
test_pipeline_and_ratings.py - Comprehensive Unit & Integration Test Suite for:
1. Value Research PDF Scoreboard Parser & Extractor
2. Scheme Matching & AMC canonical resolution
3. Multi-Agency Composite Scoring & Volatility Rankings
4. SQLite Database integrity & schema columns
5. Multi-sheet Excel and CSV export integrity
6. Web dataset (funds.json) & HTTP Server endpoints
"""

import unittest
import os
import sys
import json
import sqlite3
import zipfile
import urllib.request
import urllib.error

# Add src/ and web/ to sys.path
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, "src")
WEB_DIR = os.path.join(REPO_ROOT, "web")
DATA_DIR = os.path.join(REPO_ROOT, "data")
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)
if WEB_DIR not in sys.path:
    sys.path.insert(0, WEB_DIR)

from ratings import (
    AMC_PATTERNS,
    CRISIL_CAT_ALIASES,
    extract_amc,
    clean_fund_tokens,
    get_or_load_vr_pdf_ratings,
    match_scheme_to_vr_pdf,
    compute_composite_rating,
    compute_advisorkhoj_category_volatility_rankings,
    get_or_load_crisil_rankings,
    match_scheme_to_crisil,
    fetch_crisil_rankings,
    _parse_mc_star_rating,
    _parse_mc_aum,
    fetch_morningstar_overview_via_mc,
    fetch_morningstar_rating_via_mc,
    get_or_load_morningstar_ratings,
)
from storage import (
    get_connection,
    init_db,
    save_fund_ratings,
    DB_PATH,
    MASTER_EXCEL_PATH,
    generate_fund_summary_lines,
    generate_fund_summary_text,
)


class TestValueResearchPdfParser(unittest.TestCase):
    """Tests for Value Research PDF Scoreboard parser and matching logic."""

    @classmethod
    def setUpClass(cls):
        cls.pdf_funds = get_or_load_vr_pdf_ratings()

    def test_pdf_extraction_count(self):
        """Verifies that the parser extracted all funds from Scoreboard pages (71-95 in Jan 2027 PDF)."""
        self.assertGreaterEqual(len(self.pdf_funds), 900, "Should extract at least 900 funds from Scoreboard")
        self.assertIn("name", self.pdf_funds[0])
        self.assertIn("category", self.pdf_funds[0])
        self.assertIn("rating", self.pdf_funds[0])

    def test_star_ratings_and_risk_grades(self):
        """Verifies valid distribution of stars and risk grades extracted from PDF."""
        ratings = [f.get("rating") for f in self.pdf_funds if f.get("rating") is not None]
        valid_ratings = set(ratings)
        # Ratings must be 0 (NR) or between 1 and 5
        self.assertTrue(valid_ratings.issubset({0, 1, 2, 3, 4, 5}))
        self.assertTrue(any(r == 5 for r in ratings), "Should contain 5-star funds")
        self.assertTrue(any(r == 1 for r in ratings), "Should contain 1-star funds")

        risk_grades = {f.get("risk_grade") for f in self.pdf_funds if f.get("risk_grade")}
        expected_grades = {"Low", "Below Average", "Average", "Above Average", "High"}
        self.assertTrue(risk_grades.issubset(expected_grades), f"Unexpected risk grades: {risk_grades}")

    def test_amc_extraction(self):
        """Verifies AMC canonical resolution across different naming conventions."""
        cases = [
            ("Aditya Birla Sun Life Large Cap Fund - Direct Plan", "absl"),
            ("ABSL Frontline Equity Fund", "absl"),
            ("ICICI Prudential Bluechip Fund", "icici pru"),
            ("ICICI Pru Midcap Fund", "icici pru"),
            ("HDFC Top 100 Fund", "hdfc"),
            ("Parag Parikh Flexi Cap Fund", "parag parikh"),
            ("Bandhan Large & Mid Cap Fund", "bandhan"),
            ("Nippon India Small Cap Fund", "nippon"),
            ("Canara Robeco Emerging Equities", "canara robeco"),
            ("Franklin India Flexi Cap Fund", "franklin"),
            ("Quant Multi Cap Fund", "quant"),
            ("Quantum Value Fund", "quantum"),
            ("WhiteOak Capital Mid Cap Fund", "whiteoak"),
        ]
        for name, expected in cases:
            self.assertEqual(extract_amc(name), expected, f"Failed for {name}")

    def test_clean_fund_tokens(self):
        """Verifies normalization handles suffixes, parentheses, and terms."""
        cleaned = clean_fund_tokens("HDFC Top 100 Fund - Direct Plan - Growth Option")
        self.assertNotIn("direct", cleaned)
        self.assertNotIn("growth", cleaned)
        self.assertNotIn("plan", cleaned)
        self.assertNotIn("fund", cleaned)
        self.assertIn("hdfc", cleaned)
        self.assertIn("top", cleaned)

    def test_scheme_matching_accuracy(self):
        """Verifies that schemes match their exact Value Research counterpart and avoid cross-AMC mismatch."""
        match1 = match_scheme_to_vr_pdf("Parag Parikh Flexi Cap Fund", "Flexi Cap", self.pdf_funds)
        self.assertIsNotNone(match1)
        self.assertEqual(match1.get("rating"), 4)
        self.assertEqual(match1.get("risk_grade"), "Low")

        match2 = match_scheme_to_vr_pdf("HDFC Mid Cap Fund", "Mid Cap", self.pdf_funds)
        self.assertIsNotNone(match2)
        self.assertEqual(match2.get("rating"), 4)

        match3 = match_scheme_to_vr_pdf("HDFC Flexi Cap Fund", "Flexi Cap", self.pdf_funds)
        self.assertIsNotNone(match3)
        self.assertEqual(match3.get("rating"), 5)

        match_hybrid = match_scheme_to_vr_pdf("ICICI Prudential Balanced Advantage Fund", "Dynamic Asset Allocation", self.pdf_funds)
        self.assertIsNotNone(match_hybrid)
        self.assertEqual(match_hybrid.get("rating"), 5)

        # Ensure no cross-class match (e.g. Arbitrage/Flexi Cap must not match Liquid/Debt)
        no_liquid = match_scheme_to_vr_pdf("The Wealth Company Flexi Cap Fund", "Flexi Cap", self.pdf_funds)
        if no_liquid:
            self.assertNotIn(no_liquid.get("category"), {"Liquid", "Overnight"})

        # Ensure no cross-AMC match: unknown AMC should not match ABSL or HDFC
        unknown_match = match_scheme_to_vr_pdf("NonExistent AMC Super Fund", "Large Cap", self.pdf_funds)
        self.assertIsNone(unknown_match)


class TestCrisilIntelligenceRatings(unittest.TestCase):
    """Tests for CRISIL Mutual Fund Rankings (CMFR) ingestion, live fetching, and matching."""

    @classmethod
    def setUpClass(cls):
        cls.crisil_funds = get_or_load_crisil_rankings()

    def test_crisil_rankings_loaded(self):
        """Verifies that CRISIL rankings dataset contains valid scheme entries."""
        self.assertGreaterEqual(len(self.crisil_funds), 250, "Should load at least 250 CRISIL ranked funds")
        first = self.crisil_funds[0]
        self.assertIn("crisilCprRanking", first)
        self.assertIn("categoryName", first)
        self.assertIn("displayName", first)

    def test_crisil_rank_values(self):
        """Verifies that rank values are between 1 and 5."""
        ranks = {f.get("crisilCprRanking") for f in self.crisil_funds if f.get("crisilCprRanking")}
        self.assertTrue(ranks.issubset({"1", "2", "3", "4", "5"}), f"Invalid CRISIL ranks: {ranks}")

    def test_crisil_scheme_matching(self):
        """Verifies matching accuracy for prominent equity funds with CRISIL rankings."""
        match_ppfc = match_scheme_to_crisil("Parag Parikh Flexi Cap Fund", "Flexi Cap", self.crisil_funds)
        self.assertIsNotNone(match_ppfc)
        self.assertIn("Rank", match_ppfc.get("crisil_rank", ""))

        match_sbi = match_scheme_to_crisil("SBI Focused Fund", "Focused Fund", self.crisil_funds)
        self.assertIsNotNone(match_sbi)
        self.assertEqual(match_sbi.get("crisil_rank"), "Rank 1")

        # Unknown AMC should not match
        no_match = match_scheme_to_crisil("NonExistent AMC Super Fund", "Large Cap", self.crisil_funds)
        self.assertIsNone(no_match)

    def test_crisil_no_cross_category_or_strategy_mismatches(self):
        """Verifies CRISIL matcher strictly blocks cross-category and Value-vs-Contra false positives."""
        cross_cat_cases = [
            ("ICICI Prudential Balanced Advantage Fund", "Dynamic Asset Allocation"),
            ("Parag Parikh Dynamic Asset Allocation Fund", "Dynamic Asset Allocation"),
            ("Groww Arbitrage Fund", "Arbitrage"),
            ("360 ONE Balanced Hybrid Fund", "Balanced Hybrid"),
            ("360 ONE Multi Asset Allocation Fund", "Multi Asset Allocation"),
            ("ICICI Prudential Balanced Hybrid Fund", "Balanced Hybrid"),
            ("SBI Balanced Hybrid Fund", "Balanced Hybrid"),
            ("ICICI Prudential Dividend Yield Fund", "Dividend Yield"),
            ("PGIM India Equity Savings Fund", "Equity Savings"),
            ("ICICI Prudential Contra Fund", "Value & Contra"),
            ("Bandhan Contra Fund", "Value & Contra"),
        ]
        for scheme_name, cat in cross_cat_cases:
            res = match_scheme_to_crisil(scheme_name, cat, self.crisil_funds)
            if res is not None:
                self.assertIn(
                    res.get("crisil_category"),
                    CRISIL_CAT_ALIASES.get(cat, [cat]),
                    f"Cross-category CRISIL match for '{scheme_name}' ({cat}) -> {res}",
                )
                if "contra" in scheme_name.lower():
                    self.assertIn(
                        "contra",
                        (res.get("display_name") or "").lower(),
                        f"Contra fund falsely matched non-Contra CRISIL fund: {res}",
                    )

        # Verify zero cross-category matches across every scheme in web/data/funds.json
        with open(os.path.join(WEB_DIR, "data", "funds.json"), "r", encoding="utf-8") as f:
            funds = json.load(f)["funds"]
        for fund in funds:
            res = match_scheme_to_crisil(fund["scheme_name"], fund["category"], self.crisil_funds)
            if res is not None:
                self.assertIn(
                    res["crisil_category"],
                    CRISIL_CAT_ALIASES.get(fund["category"], [fund["category"]]),
                    f"Cross-category match for {fund['scheme_name']} ({fund['category']}): {res}",
                )

        # Categories not ranked by CRISIL must not have stale CRISIL ranks in funds.json
        unranked_crisil_cats = {"Dividend Yield", "Dynamic Asset Allocation", "Multi Asset Allocation", "Equity Savings", "Balanced Hybrid"}
        stale = [
            (f["category"], f["scheme_name"], f["crisil_rank"])
            for f in funds
            if f["category"] in unranked_crisil_cats and f.get("crisil_rank")
        ]
        self.assertEqual(stale, [], f"Stale CRISIL ranks leaked into unranked categories: {stale[:5]}")

    def test_crisil_coverage_in_summary_data(self):
        """Verifies that the majority of active equity schemes in summary datasets have CRISIL ranks populated."""
        import csv
        csv_path = os.path.join(DATA_DIR, "all_equity_summary.csv")
        self.assertTrue(os.path.exists(csv_path), "all_equity_summary.csv must exist")
        with open(csv_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        equity_cats = {
            "Large Cap", "Mid Cap", "Small Cap", "Flexi Cap", "Multi Cap",
            "Large & Mid Cap", "ELSS", "Focused Fund", "Value & Contra", "Dividend Yield",
        }
        eq_rows = [r for r in rows if r.get("category") in equity_cats]
        total = len(eq_rows)
        with_crisil = sum(1 for r in eq_rows if r.get("crisil_rank") and r.get("crisil_rank").strip())
        coverage_pct = (with_crisil / total) * 100
        self.assertGreaterEqual(coverage_pct, 75.0, f"CRISIL equity coverage too low: {coverage_pct:.1f}%")

        # Verify Hybrid CRISIL-covered categories (Aggressive Hybrid, Arbitrage, Conservative Hybrid) also have ranks
        hyb_crisil_cats = {"Aggressive Hybrid", "Arbitrage", "Conservative Hybrid"}
        hyb_rows = [r for r in rows if r.get("category") in hyb_crisil_cats]
        hyb_with_crisil = sum(1 for r in hyb_rows if r.get("crisil_rank") and r.get("crisil_rank").strip())
        self.assertGreater(hyb_with_crisil, 20, "Should populate CRISIL ranks for Hybrid categories")


class TestCompositeScoring(unittest.TestCase):
    """Tests for multi-agency composite scoring and tier calculations."""

    def test_composite_score_calculation(self):
        """Verifies 5-agency weighted composite score formula (25/25/20/15/15, no Medalist weight)."""
        # Fund with 5-star MS (25%), 5-star VR (25%), Rank 1 CRISIL (20%), 80 1F (15%), Q1 Volatility (15%)
        # Expected: 25 + 25 + 20 + 12 + 15 = 97.0
        payload = {
            "morningstar_rating": 5,
            "valueresearch_rating": 5,
            "crisil_rank": "Rank 1",
            "one_finance_score": 80,
            "advisorkhoj_quartile": "Q1 (Lowest Volatility)",
        }
        score, tier = compute_composite_rating(payload)
        self.assertAlmostEqual(score, 97.0, places=1)
        self.assertEqual(tier, "BEST (Tier 1 - Elite)")

    def test_morningstar_medalist_has_zero_weight(self):
        """Verifies morningstar_medalist is excluded from composite scoring and UI methodology weights."""
        base = {
            "morningstar_rating": 4,
            "valueresearch_rating": 4,
            "crisil_rank": "Rank 2",
            "one_finance_score": 70,
            "advisorkhoj_quartile": "Q2 (Moderate-Low)",
        }
        score_none, tier_none = compute_composite_rating(base)
        score_gold, tier_gold = compute_composite_rating({**base, "morningstar_medalist": "Gold"})
        score_neg, tier_neg = compute_composite_rating({**base, "morningstar_medalist": "Negative"})
        self.assertEqual(score_none, score_gold)
        self.assertEqual(score_none, score_neg)
        self.assertEqual(tier_none, tier_gold)
        self.assertEqual(tier_none, tier_neg)

        # Medalist alone should produce 0.0 score
        self.assertEqual(compute_composite_rating({"morningstar_medalist": "Gold"})[0], 0.0)

        # Methodology modal reflects 25/25/20/15/15 without Medalist weight
        with open(os.path.join(WEB_DIR, "index.html"), "r", encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("Morningstar Medalist:", html)
        self.assertIn("<strong>Morningstar Stars:</strong> 25%", html)
        self.assertIn("<strong>Value Research Stars:</strong> 25%", html)

    def test_composite_score_tier_thresholds(self):
        """Verifies correct tier classification."""
        self.assertEqual(compute_composite_rating({"valueresearch_rating": 5, "morningstar_rating": 5})[1], "BEST (Tier 1 - Elite)")
        self.assertEqual(compute_composite_rating({"valueresearch_rating": 1, "morningstar_rating": 1})[1], "WORST (Tier 5 - Lagging/Unproven)")

    def test_advisorkhoj_volatility_rankings(self):
        """Verifies quartile assignment based on volatility ranking."""
        sample_tuples = {
            "Flexi Cap": [(101, 10.0), (102, 12.0), (103, 14.0), (104, 18.0)]
        }
        ranks = compute_advisorkhoj_category_volatility_rankings(sample_tuples)
        self.assertEqual(ranks[101][0], 1)
        self.assertIn("Q1", ranks[101][1])
        self.assertEqual(ranks[104][0], 4)
        self.assertIn("Q4", ranks[104][1])


class TestDatabaseIntegrity(unittest.TestCase):
    """Tests SQLite database structure, schema migration, and ratings records."""

    @classmethod
    def setUpClass(cls):
        init_db(DB_PATH)

    def test_tables_and_columns_exist(self):
        """Verifies that all required tables and new VR columns exist in SQLite."""
        conn = get_connection(DB_PATH)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {r[0] for r in cursor.fetchall()}
            self.assertTrue({"schemes", "nav_history", "fund_metrics", "fund_ratings"}.issubset(tables))

            # Check fund_ratings columns
            cursor.execute("PRAGMA table_info(fund_ratings);")
            cols = {c[1] for c in cursor.fetchall()}
            self.assertIn("valueresearch_rating", cols)
            self.assertIn("valueresearch_risk_grade", cols)
            self.assertIn("valueresearch_avg_rating", cols)
        finally:
            conn.close()

    def test_ratings_populated_in_db(self):
        """Verifies that ratings are properly populated across the schemes."""
        conn = get_connection(DB_PATH)
        try:
            cursor = conn.cursor()
            total = cursor.execute("SELECT count(*) FROM fund_ratings").fetchone()[0]
            if total > 0:
                self.assertGreaterEqual(total, 300, "Should have over 300 ratings rows in DB")
                vr_rated = cursor.execute("SELECT count(*) FROM fund_ratings WHERE valueresearch_rating IS NOT NULL").fetchone()[0]
                self.assertGreaterEqual(vr_rated, 240, "Should have at least 240 schemes with VR ratings")
                rg_rated = cursor.execute("SELECT count(*) FROM fund_ratings WHERE valueresearch_risk_grade IS NOT NULL").fetchone()[0]
                self.assertGreaterEqual(rg_rated, 240, "Should have at least 240 schemes with VR risk grades")
            else:
                # In a fresh CI checkout where DB was newly initialized, verify ratings saving & column reads
                cursor.execute("INSERT OR IGNORE INTO schemes (scheme_code, scheme_name, amc, category) VALUES (999999, 'Test Flexi Cap Fund', 'Test AMC', 'Flexi Cap')")
                conn.commit()

                test_ratings = {
                    "composite_score": 85.5,
                    "composite_rank": 1,
                    "rating_tier": "Tier 1: Top 10% (Elite)",
                    "morningstar_rating": 4,
                    "morningstar_medalist": "Gold",
                    "valueresearch_rating": 4,
                    "valueresearch_risk_grade": "Below Average",
                    "valueresearch_avg_rating": 4.2,
                    "crisil_rank": 5,
                    "one_finance_score": 8.5,
                    "one_finance_rank": 2,
                    "advisorkhoj_volatility_rank": 5,
                    "advisorkhoj_quartile": "Q1 (Lowest Volatility)",
                    "aum_cr": 12500.0,
                }
                save_fund_ratings(999999, "Flexi Cap", test_ratings, DB_PATH)
                row = cursor.execute("SELECT valueresearch_rating, valueresearch_risk_grade, valueresearch_avg_rating, composite_score FROM fund_ratings WHERE scheme_code = 999999").fetchone()
                self.assertIsNotNone(row)
                self.assertEqual(row[0], 4)
                self.assertEqual(row[1], "Below Average")
                self.assertAlmostEqual(row[2], 4.2)
                self.assertAlmostEqual(row[3], 85.5)
        finally:
            conn.close()


class TestExportsAndDatasets(unittest.TestCase):
    """Tests integrity of generated CSVs, Excel workbook, and JSON web dataset."""

    def test_master_csv_exists_and_has_vr_columns(self):
        """Verifies data/all_equity_summary.csv contains required Value Research columns."""
        csv_path = os.path.join(DATA_DIR, "all_equity_summary.csv")
        self.assertTrue(os.path.exists(csv_path), "all_equity_summary.csv must exist")

        with open(csv_path, "r", encoding="utf-8") as f:
            header = f.readline().strip().split(",")
            self.assertIn("valueresearch_rating", header)
            self.assertIn("valueresearch_risk_grade", header)
            self.assertIn("valueresearch_avg_rating", header)

    def test_category_csv_files(self):
        """Verifies each equity and hybrid category has an individual summary CSV."""
        expected_categories = [
            "large_cap", "mid_cap", "small_cap", "flexi_cap", "multi_cap",
            "large_mid_cap", "elss", "focused_fund", "value_contra", "dividend_yield",
            "aggressive_hybrid", "dynamic_asset_allocation", "multi_asset_allocation",
            "equity_savings", "arbitrage", "conservative_hybrid", "balanced_hybrid",
        ]
        for cat in expected_categories:
            p = os.path.join(DATA_DIR, f"{cat}_summary.csv")
            self.assertTrue(os.path.exists(p), f"Missing category CSV: {p}")
            self.assertGreater(os.path.getsize(p), 500, f"Category CSV {p} is suspiciously small")

    def test_excel_workbook_validity(self):
        """Verifies that the multi-sheet Excel workbook is valid and contains all 18 tabs."""
        self.assertTrue(os.path.exists(MASTER_EXCEL_PATH), "Master Excel workbook must exist")
        self.assertTrue(zipfile.is_zipfile(MASTER_EXCEL_PATH), "Excel file must be a valid OpenXML zip archive")

        with zipfile.ZipFile(MASTER_EXCEL_PATH, "r") as zf:
            workbook_xml = zf.read("xl/workbook.xml").decode("utf-8")
            expected_sheets = [
                "All Equity Funds", "Large Cap", "Mid Cap", "Small Cap",
                "Flexi Cap", "Multi Cap", "Large & Mid Cap", "ELSS",
                "Focused Fund", "Value & Contra", "Dividend Yield",
                "Aggressive Hybrid", "Dynamic Asset Allocation", "Multi Asset Allocation",
                "Equity Savings", "Arbitrage", "Conservative Hybrid", "Balanced Hybrid",
            ]
            import xml.sax.saxutils
            for s in expected_sheets:
                esc_s = xml.sax.saxutils.escape(s)
                self.assertIn(esc_s, workbook_xml, f"Sheet '{s}' missing from Excel workbook")

    def test_web_dataset_json(self):
        """Verifies web/data/funds.json has valid structure, category metadata, and funds."""
        json_path = os.path.join(WEB_DIR, "data", "funds.json")
        self.assertTrue(os.path.exists(json_path), "web/data/funds.json must exist")

        with open(json_path, "r", encoding="utf-8") as f:
            payload = json.load(f)

        self.assertIn("updated_at", payload)
        self.assertIn("categories", payload)
        self.assertIn("funds", payload)
        self.assertEqual(len(payload["categories"]), 17)
        self.assertGreaterEqual(len(payload["funds"]), 400)

        # Check VR fields in funds array
        funds_with_vr = [f for f in payload["funds"] if f.get("valueresearch_rating")]
        self.assertGreaterEqual(len(funds_with_vr), 300)


class TestWebServerEndpoints(unittest.TestCase):
    """Tests that web/server.py correctly serves assets and handles download endpoints."""

    @classmethod
    def setUpClass(cls):
        import socketserver
        import threading
        from server import MutualFundAppHandler

        # Bind to port 0 for an ephemeral available port
        cls.httpd = socketserver.TCPServer(("127.0.0.1", 0), MutualFundAppHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever)
        cls.thread.daemon = True
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_index_page_served(self):
        """Verifies root URL returns index.html with 200 OK."""
        url = f"http://127.0.0.1:{self.port}/"
        with urllib.request.urlopen(url, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("Indian Equity Mutual Funds Intelligence", html)

    def test_funds_json_served(self):
        """Verifies /data/funds.json is accessible and valid."""
        url = f"http://127.0.0.1:{self.port}/data/funds.json"
        with urllib.request.urlopen(url, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("funds", data)
            self.assertGreaterEqual(len(data["funds"]), 300)

    def test_excel_download_endpoint(self):
        """Verifies /download/excel returns Master XLSX with proper content type."""
        url = f"http://127.0.0.1:{self.port}/download/excel"
        with urllib.request.urlopen(url, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            content_type = resp.headers.get("Content-Type", "")
            self.assertIn("openxmlformats", content_type)
            content = resp.read()
            self.assertGreater(len(content), 10000)

    def test_csv_download_endpoints(self):
        """Verifies /download/csv/master and category endpoints."""
        url_master = f"http://127.0.0.1:{self.port}/download/csv/master"
        with urllib.request.urlopen(url_master, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/csv", resp.headers.get("Content-Type", ""))

        url_flexi = f"http://127.0.0.1:{self.port}/download/csv/flexi_cap"
        with urllib.request.urlopen(url_flexi, timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/csv", resp.headers.get("Content-Type", ""))

    def test_server_blocks_path_traversal_and_binds_loopback(self):
        """Verifies /download/csv/ rejects path traversal attempts and server defaults to 127.0.0.1."""
        import server
        self.assertEqual(server.HOST, "127.0.0.1")

        with self.assertRaises(ValueError):
            server.resolve_safe_data_file("../README.md")
        with self.assertRaises(ValueError):
            server.resolve_safe_data_file("sub/file.csv")

        for bad_path in [
            "/download/csv/..%2f..%2fetc%2fpasswd",
            "/download/csv/../../README",
            "/download/csv/flexi-cap;rm",
            "/download/csv/sub/flexi_cap",
        ]:
            url = f"http://127.0.0.1:{self.port}{bad_path}"
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(url, timeout=5)
            try:
                self.assertEqual(ctx.exception.code, 400, f"Expected 400 for {bad_path}, got {ctx.exception.code}")
            finally:
                ctx.exception.close()


class TestWebAppUIChanges(unittest.TestCase):
    """Tests the UI changes requested: theme toggle, category dropdown, sticky header, removed items."""

    def setUp(self):
        with open(os.path.join(WEB_DIR, "index.html"), "r", encoding="utf-8") as f:
            self.html = f.read()
        with open(os.path.join(WEB_DIR, "style.css"), "r", encoding="utf-8") as f:
            self.css = f.read()
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            self.js = f.read()

    def test_online_hosting_guide_removed(self):
        """Verifies that online hosting guide modal and button have been removed."""
        self.assertNotIn("btn-hosting-eval", self.html, "Online hosting button should be removed")
        self.assertNotIn("modal-hosting", self.html, "Online hosting modal should be removed")
        self.assertNotIn("modal-hosting-ack", self.js, "Modal hosting JS listener should be removed")

    def test_download_master_excel_button_removed(self):
        """Verifies that download master excel button is removed from navbar and footer."""
        self.assertNotIn("btn-download-master-excel", self.html, "Master excel navbar button should be removed")
        self.assertNotIn('download="Indian_Equity_Mutual_Funds_Master.xlsx"', self.html, "Master excel links should be removed from UI")

    def test_day_night_mode_switch_present(self):
        """Verifies day/night switch button and logic exist."""
        self.assertIn("theme-toggle-btn", self.html, "Theme toggle button must be present in HTML")
        self.assertIn("initTheme", self.js, "Theme initialization function must be present in JS")
        self.assertIn('[data-theme="light"]', self.css, "Light mode CSS rules must be present in style.css")

    def test_alternate_category_selection_dropdown(self):
        """Verifies alternate category dropdown selector exists and is wired in JS."""
        self.assertIn("category-dropdown-select", self.html, "Alternate category dropdown must exist in HTML")
        self.assertIn("category-dropdown-select", self.js, "Category dropdown must be wired in app.js")

    def test_sticky_table_header_css(self):
        """Verifies table header is sticky while scrolling down in table-responsive container."""
        self.assertIn(".table-responsive", self.css)
        self.assertIn("max-height:", self.css)
        self.assertIn(".data-table thead", self.css)
        self.assertIn("position: sticky", self.css)

    def test_all_equity_funds_option_removed(self):
        """Verifies 'All Equity Funds' option is removed both from dropdown and category selector tabs."""
        self.assertNotIn('<option value="All Equity Funds">', self.html, "'All Equity Funds' option must be removed from dropdown HTML")
        self.assertNotIn('allOpt.value = "All Equity Funds"', self.js, "'All Equity Funds' must not be added to dropdown in app.js")
        self.assertNotIn('selectCategory("All Equity Funds")', self.js, "'All Equity Funds' must not be added as a category tab in app.js")


class TestFundExecutiveSummaries(unittest.TestCase):
    """Verifies that 5-6 line quantitative executive summaries are correctly generated
    and populated for all funds across all 10 equity categories."""

    def setUp(self):
        self.funds_json_path = os.path.join(WEB_DIR, "data", "funds.json")
        with open(self.funds_json_path, "r", encoding="utf-8") as f:
            self.funds_data = json.load(f)

    def test_summary_generation_function_complete_profile(self):
        """Verifies 5-6 line summary generation with complete metrics."""
        fund = {
            "scheme_name": "Parag Parikh Flexi Cap Fund",
            "amc": "PPFAS Mutual Fund",
            "category": "Flexi Cap",
            "benchmark_name": "NIFTY 500 TRI",
            "composite_rank": 1,
            "composite_score": 92.4,
            "rating_tier": "BEST (Tier 1 - Elite)",
            "return_1y": 28.5,
            "return_3y_cagr": 21.4,
            "return_5y_cagr": 23.1,
            "return_inception_cagr": 19.8,
            "standard_deviation": 11.2,
            "beta": 0.74,
            "sharpe_ratio": 1.25,
            "sortino_ratio": 1.88,
            "alpha": 6.85,
            "upside_capture": 94.2,
            "downside_capture": 68.5,
            "capture_ratio": 1.38,
            "morningstar_rating": 5,
            "morningstar_medalist": "Gold",
            "valueresearch_rating": 5,
            "valueresearch_risk_grade": "Low",
            "crisil_rank": "Rank 1",
            "one_finance_score": 88,
            "direct_ter": 0.62,
            "regular_ter": 1.45,
            "aum_cr": 72450.0,
        }
        lines = generate_fund_summary_lines(fund)
        self.assertEqual(len(lines), 6, "Must generate exactly 6 summary lines")

        # Line 1: Mandate & Investment Strategy
        self.assertIn("Parag Parikh Flexi Cap Fund", lines[0])
        self.assertIn("PPFAS Mutual Fund", lines[0])
        self.assertIn("NIFTY 500 TRI", lines[0])

        # Line 2: Composite Ranking & Quality Tier
        self.assertIn("#1", lines[1])
        self.assertIn("92.4/100", lines[1])
        self.assertIn("BEST (Tier 1 - Elite)", lines[1])

        # Line 3: Compounding Track Record & Returns
        self.assertIn("21.40% CAGR", lines[2])
        self.assertIn("28.50%", lines[2])

        # Line 4: Risk, Volatility & Risk-Adjusted Returns
        self.assertIn("11.20%", lines[3])
        self.assertIn("0.74", lines[3])
        self.assertIn("1.25", lines[3])

        # Line 5: Alpha Generation & Market Capture Ratios
        self.assertIn("+6.85%", lines[4])
        self.assertIn("1.38", lines[4])

        # Line 6: Agency Accolades & Direct TER
        self.assertIn("Direct TER of 0.62%", lines[5])
        self.assertIn("72,450 Cr", lines[5])

        # User requirement check: No regular TER or savings in summary
        summary_text = "\n".join(lines)
        self.assertNotIn("regular_ter", summary_text.lower())
        self.assertNotIn("regular ter", summary_text.lower())
        self.assertNotIn("annual savings", summary_text.lower())
        self.assertNotIn("savings about expenses", summary_text.lower())

    def test_summary_text_generator(self):
        """Verifies generate_fund_summary_text returns newline-joined 6 lines."""
        fund = {
            "scheme_name": "Test Bluechip Fund",
            "amc": "Test AMC",
            "category": "Large Cap",
            "benchmark_name": "NIFTY 100 TRI",
            "composite_rank": 5,
            "composite_score": 75.0,
            "rating_tier": "Tier 2 - Superior",
            "direct_ter": 0.85,
            "aum_cr": 15000.0,
        }
        text = generate_fund_summary_text(fund)
        lines = text.split("\n")
        self.assertEqual(len(lines), 6)
        self.assertTrue(all(len(l.strip()) > 10 for l in lines))

    def test_all_funds_in_funds_json_have_valid_summaries(self):
        """Verifies every fund in web/data/funds.json has 5-6 lines of valid summary."""
        funds = self.funds_data["funds"]
        self.assertGreaterEqual(len(funds), 300)

        for fund in funds:
            name = fund.get("scheme_name", "Unknown")
            summary_lines = fund.get("summary_lines")
            self.assertIsNotNone(summary_lines, f"Missing summary_lines for {name}")
            self.assertIsInstance(summary_lines, list, f"summary_lines should be a list for {name}")
            self.assertIn(len(summary_lines), [5, 6], f"Summary lines should be 5-6 for {name}")

            # Each line must be substantial
            for idx, line in enumerate(summary_lines):
                self.assertGreater(len(line.strip()), 20, f"Line {idx+1} too short for {name}")

            # Combined summary
            summary = fund.get("summary")
            self.assertIsNotNone(summary, f"Missing summary for {name}")
            self.assertEqual(summary, "\n".join(summary_lines))

            # Must NOT contain regular expenses or expense savings
            self.assertNotIn("regular ter", summary.lower())
            self.assertNotIn("annual savings", summary.lower())
            self.assertNotIn("fee savings", summary.lower())

    def test_all_17_categories_have_complete_summaries(self):
        """Verifies all 17 SEBI categories (10 Equity + 7 Hybrid) are represented and 100% summarized."""
        funds = self.funds_data["funds"]
        categories = set(f["category"] for f in funds)
        expected_categories = {
            "Large Cap",
            "Mid Cap",
            "Small Cap",
            "Flexi Cap",
            "Multi Cap",
            "Large & Mid Cap",
            "ELSS",
            "Focused Fund",
            "Value & Contra",
            "Dividend Yield",
            "Aggressive Hybrid",
            "Dynamic Asset Allocation",
            "Multi Asset Allocation",
            "Equity Savings",
            "Arbitrage",
            "Conservative Hybrid",
            "Balanced Hybrid",
        }
        self.assertEqual(categories, expected_categories)

        for cat in expected_categories:
            cat_funds = [f for f in funds if f["category"] == cat]
            min_count = 3 if cat == "Balanced Hybrid" else 10
            self.assertGreaterEqual(len(cat_funds), min_count, f"Category {cat} should have at least {min_count} funds")
            for f in cat_funds:
                self.assertEqual(len(f.get("summary_lines", [])), 6)


class TestWebUICleanupAndTER(unittest.TestCase):
    """Verifies that all CSV links and regular expenses/savings are removed from the website,
    and only Direct TER is displayed along with the fund executive summary."""

    def setUp(self):
        with open(os.path.join(WEB_DIR, "index.html"), "r", encoding="utf-8") as f:
            self.html = f.read()
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            self.js = f.read()
        with open(os.path.join(WEB_DIR, "style.css"), "r", encoding="utf-8") as f:
            self.css = f.read()

    def test_no_csv_links_in_index_html(self):
        """Verifies no CSV download buttons or links remain in index.html."""
        self.assertNotIn("btn-download-cat-csv", self.html)
        self.assertNotIn(".csv", self.html)
        self.assertNotIn("download=", self.html)
        self.assertNotIn("download master csv", self.html.lower())

    def test_no_csv_download_in_app_js(self):
        """Verifies app.js does not reference CSV download buttons or CSV files."""
        self.assertNotIn("btn-download-cat-csv", self.js)
        self.assertNotIn("_summary.csv", self.js)

    def test_table_header_shows_direct_ter(self):
        """Verifies table header shows 'Direct TER' and sort option references Direct TER."""
        self.assertIn('<th class="col-ter">Direct TER</th>', self.html)
        self.assertIn("Direct TER (Lowest first)", self.html)

    def test_table_row_renders_only_direct_ter(self):
        """Verifies table rows in app.js do not render regular TER."""
        self.assertNotIn('<div class="ter-regular">', self.js)
        self.assertIn('<div class="ter-direct">${dirTer}</div>', self.js)

    def test_fund_drawer_shows_summary_and_direct_ter_only(self):
        """Verifies fund drawer displays the 5-6 line summary and only Direct TER (no savings)."""
        # Summary Card in drawer
        self.assertIn("getFundSummaryLines", self.js)
        self.assertIn("fund-summary-card", self.js)
        self.assertIn("Fund Executive Summary", self.js)
        self.assertIn("summary-line-item", self.js)
        self.assertIn("summary-line-num", self.js)
        self.assertIn("summary-line-text", self.js)

        # No regular TER or savings in drawer
        self.assertNotIn("Expense Ratio Savings", self.js)
        self.assertNotIn("Regular TER", self.js)
        self.assertNotIn("Annual Savings", self.js)
        self.assertIn("Direct Plan Expense Ratio (TER)", self.js)

    def test_fund_summary_styles_in_css(self):
        """Verifies CSS contains styling for the executive summary card and items."""
        self.assertIn(".fund-summary-card", self.css)
        self.assertIn(".summary-badge", self.css)
        self.assertIn(".fund-summary-body", self.css)
        self.assertIn(".summary-line-item", self.css)
        self.assertIn(".summary-line-num", self.css)
        self.assertIn(".summary-line-text", self.css)
        self.assertIn('[data-theme="light"] .fund-summary-card', self.css)
        self.assertIn('[data-theme="light"] .summary-line-item', self.css)


class TestCategoryBenchmarkAlignment(unittest.TestCase):
    """Verifies that all 10 equity categories have designated SEBI Tier 1 benchmarks
    consistently across backend and frontend configurations."""

    def setUp(self):
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            self.js = f.read()

    def test_benchmark_details_cover_all_categories(self):
        """Verifies BENCHMARK_DETAILS dictionary in app.js maps all 17 Equity & Hybrid categories."""
        categories = [
            "Large Cap",
            "Mid Cap",
            "Small Cap",
            "Flexi Cap",
            "Multi Cap",
            "Large & Mid Cap",
            "ELSS",
            "Focused Fund",
            "Value & Contra",
            "Dividend Yield",
            "Aggressive Hybrid",
            "Dynamic Asset Allocation",
            "Multi Asset Allocation",
            "Equity Savings",
            "Arbitrage",
            "Conservative Hybrid",
            "Balanced Hybrid",
        ]
        for cat in categories:
            self.assertIn(f'"{cat}":', self.js)


class TestGeminiAISummarizer(unittest.TestCase):
    """Tests the automated AI summarizer integrating Google Gemini 2.0 Flash."""

    def setUp(self):
        self.sample_fund = {
            "scheme_code": 147666,
            "scheme_name": "Axis Bluechip Fund",
            "amc": "Axis Mutual Fund",
            "category": "Large Cap",
            "benchmark_name": "NIFTY 100 TRI",
            "composite_rank": 3,
            "composite_score": 84.5,
            "rating_tier": "BEST (Tier 1 - Elite)",
            "return_1y": 24.2,
            "return_3y_cagr": 16.8,
            "standard_deviation": 12.1,
            "beta": 0.88,
            "alpha": 3.4,
            "sharpe_ratio": 0.95,
            "sortino_ratio": 1.35,
            "upside_capture": 96.0,
            "downside_capture": 82.0,
            "capture_ratio": 1.17,
            "direct_ter": 0.72,
            "aum_cr": 32000.0,
            "as_of_date": "2026-10-23",
            "latest_nav": 58.4,
        }

    def test_build_prompt_payload(self):
        """Verifies structured prompt payload creation for Gemini API."""
        from ai_summarizer import build_prompt_payload, DEFAULT_MODEL
        payload = build_prompt_payload(self.sample_fund)
        self.assertIn("contents", payload)
        self.assertIn("generationConfig", payload)
        self.assertEqual(payload["generationConfig"]["responseMimeType"], "application/json")
        self.assertEqual(DEFAULT_MODEL, "gemini-3.1-pro")

        # Check prompt text contains fund details
        prompt_text = payload["contents"][0]["parts"][0]["text"]
        self.assertIn("Axis Bluechip Fund", prompt_text)
        self.assertIn("NIFTY 100 TRI", prompt_text)
        self.assertIn("EXACTLY 5 or 6", prompt_text)

    def test_cache_key_generation(self):
        """Verifies deterministic cache key generation."""
        from ai_summarizer import get_fund_cache_key
        key = get_fund_cache_key(self.sample_fund)
        self.assertIn("147666", key)
        self.assertIn("2026-10-23", key)

    def test_fallback_when_no_api_key(self):
        """Verifies graceful fallback to deterministic quantitative lines when no API key is provided."""
        from ai_summarizer import get_fund_summary
        res = get_fund_summary(self.sample_fund, api_key=None, use_cache=False)
        self.assertEqual(res["source"], "quantitative-fallback")
        lines = res["summary_lines"]
        self.assertEqual(len(lines), 6)
        self.assertIn("Axis Bluechip Fund", lines[0])

    def test_cached_summary_retrieval(self):
        """Verifies cached entries are retrieved without calling API."""
        from ai_summarizer import get_fund_summary, get_fund_cache_key
        mock_cache = {
            get_fund_cache_key(self.sample_fund): {
                "summary_lines": [
                    "AI line 1: Mandate analysis.",
                    "AI line 2: Rank #3 evaluation.",
                    "AI line 3: Historical returns.",
                    "AI line 4: Volatility and beta metrics.",
                    "AI line 5: Benchmark alpha participation.",
                    "AI line 6: Ratings matrix and direct cost."
                ],
                "source": "gemini-2.0-flash"
            }
        }
        res = get_fund_summary(self.sample_fund, api_key="fake-key", cache=mock_cache, use_cache=True)
        self.assertEqual(res["source"], "gemini-2.0-flash")
        self.assertEqual(len(res["summary_lines"]), 6)
        self.assertIn("AI line 1", res["summary_lines"][0])

    def test_batch_generate_ai_summaries(self):
        """Verifies batch generation handles lists of funds with caching."""
        from ai_summarizer import batch_generate_ai_summaries
        funds = [dict(self.sample_fund)]
        res = batch_generate_ai_summaries(funds, api_key=None)
        self.assertEqual(len(res), 1)
        self.assertIn("summary_lines", res[0])
        self.assertEqual(len(res[0]["summary_lines"]), 6)
        self.assertIn("summary_source", res[0])

    def test_frontend_live_ai_button_and_handler(self):
        """Verifies web/app.js contains live Gemini generation logic."""
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        self.assertIn("generateLiveGeminiSummary", js)
        self.assertIn("gemini-3.1-pro", js)
        self.assertIn("gemini-2.0-flash", js)
        self.assertIn("btn-generate-ai", js)
        self.assertIn("ai-badge", js)

    def test_candidate_fallback_models_order(self):
        """Verifies valid text-generation fallback models exist in order and non-text TTS/image models are excluded."""
        from ai_summarizer import CANDIDATE_MODELS
        expected_text_models = [
            "gemini-3.1-pro",
            "gemini-3.1-flash-lite",
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash",
            "gemini-3.6-flash",
            "gemini-3.7-flash",
            "gemini-3.8-flash",
            "gemini-2.5-flash",
            "gemini-2.0-flash",
        ]
        excluded_non_text = [
            "gemini-3.8-flash-lite-tts",
            "nano-banana-2-lite",
            "gemini-3.1-flash-lite-image",
        ]
        for m in expected_text_models:
            self.assertIn(m, CANDIDATE_MODELS)
        for bad in excluded_non_text:
            self.assertNotIn(bad, CANDIDATE_MODELS)

        # Verify ordering is preserved
        indices = [CANDIDATE_MODELS.index(m) for m in expected_text_models]
        self.assertEqual(indices, sorted(indices))

        # Verify web/app.js contains FALLBACK_CANDIDATE_MODELS in the same order and excludes non-text models
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        self.assertIn("FALLBACK_CANDIDATE_MODELS", js)
        for m in expected_text_models:
            self.assertIn(f'"{m}"', js)
        for bad in excluded_non_text:
            self.assertNotIn(f'"{bad}"', js)

    def test_gemini_404_fallback_iterative_no_recursion(self):
        """Verifies HTTP 404 iterates through each candidate at most once without recursion, and records winning model."""
        from unittest.mock import patch, MagicMock
        from ai_summarizer import CANDIDATE_MODELS, call_gemini_api, get_fund_summary, build_prompt_payload

        payload = build_prompt_payload(self.sample_fund)

        # 1. All models return 404 -> must call urlopen exactly once per unique candidate, no RecursionError
        def all_404(req, timeout=30):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

        with patch("urllib.request.urlopen", side_effect=all_404) as mock_open:
            res = call_gemini_api(payload, "fake-key", model=CANDIDATE_MODELS[0], max_retries=2)
            self.assertIsNone(res)
            self.assertEqual(mock_open.call_count, len(CANDIDATE_MODELS))

        # 2. First two return 404, third succeeds -> returns lines and records winning model as source
        seen_urls = []
        valid_body = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "summary_lines": [
                                "Line 1 mandate summary text.",
                                "Line 2 composite rank summary.",
                                "Line 3 historical CAGR summary.",
                                "Line 4 volatility and Sharpe summary.",
                                "Line 5 Jensen alpha and capture summary.",
                            ]
                        })
                    }]
                }
            }]
        }

        def third_succeeds(req, timeout=30):
            seen_urls.append(req.full_url)
            if len(seen_urls) < 3:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
            mock_resp = MagicMock()
            mock_resp.status = 200
            mock_resp.read.return_value = json.dumps(valid_body).encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_resp.__exit__.return_value = False
            return mock_resp

        with patch("urllib.request.urlopen", side_effect=third_succeeds):
            summary = get_fund_summary(self.sample_fund, api_key="fake-key", use_cache=False, model=CANDIDATE_MODELS[0])
            self.assertEqual(summary["source"], CANDIDATE_MODELS[2])
            self.assertEqual(len(summary["summary_lines"]), 5)

        # 3. Auth error (HTTP 403) must fail fast on the first attempt without trying fallbacks
        def auth_403(req, timeout=30):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

        with patch("urllib.request.urlopen", side_effect=auth_403) as mock_open:
            res = call_gemini_api(payload, "bad-key", model=CANDIDATE_MODELS[0], max_retries=3)
            self.assertIsNone(res)
            self.assertEqual(mock_open.call_count, 1)


class TestJan2027PDFAndHybridExtraction(unittest.TestCase):
    """Tests Value Research Jan 2027 PDF extraction, watermark bypass, and Hybrid categories."""

    @classmethod
    def setUpClass(cls):
        cls.cache_path = os.path.join(DATA_DIR, "valueresearch_pdf_ratings.json")
        with open(cls.cache_path, "r", encoding="utf-8") as f:
            cls.payload = json.load(f)
        cls.funds = cls.payload.get("funds", [])

    def test_jan_2027_pdf_source_and_count(self):
        """Verifies ratings cache comes from mutual-fund-insight - Jan 2027.pdf with ~999 funds."""
        self.assertEqual(self.payload.get("source_pdf"), "mutual-fund-insight - Jan 2027.pdf")
        self.assertGreaterEqual(len(self.funds), 990)

    def test_watermarked_lines_uncorrupted(self):
        """Verifies schemes affected by diagonal watermark in layout mode are cleanly extracted."""
        names = {f["name"]: f for f in self.funds}
        for target in [
            "Parag Parikh Flexi Cap",
            "Motilal Oswal Large Cap",
            "Edelweiss Mid Cap",
            "Invesco India Aggressive Hybrid",
            "ICICI Pru Equity Savings",
        ]:
            self.assertIn(target, names, f"Missing watermarked scheme: {target}")
            self.assertIsNotNone(names[target].get("assets_cr"), f"Missing AUM for {target}")
            self.assertIsNotNone(names[target].get("rating"), f"Missing rating for {target}")

    def test_hybrid_categories_in_pdf(self):
        """Verifies all 7 Hybrid categories are extracted from pages 85-89 of Jan 2027 PDF."""
        pdf_cats = {f.get("category") for f in self.funds}
        for cat in [
            "Aggressive Hybrid",
            "Balanced Hybrid",
            "Conservative Hybrid",
            "Equity Savings",
            "Arbitrage",
            "Dynamic Asset Allocation",
            "Multi Asset Allocation",
        ]:
            self.assertIn(cat, pdf_cats, f"Hybrid category '{cat}' missing from PDF extraction")

    def test_new_amcs_extracted(self):
        """Verifies newly added AMCs resolve accurately via extract_amc."""
        self.assertEqual(extract_amc("Axis Aggressive Hybrid Fund"), "axis")
        self.assertEqual(extract_amc("JioBlackRock Flexi Cap Fund"), "jioblackrock")
        self.assertEqual(extract_amc("Capitalmind Flexi Cap Fund"), "capitalmind")
        self.assertEqual(extract_amc("Templeton India Value Fund"), "franklin")
        self.assertEqual(extract_amc("ASK Liquid Fund"), "ask")


class TestHybridPipelineIntegration(unittest.TestCase):
    """Tests Hybrid funds presence in SQLite DB, JSON web dataset, and summary narratives."""

    def test_hybrid_categories_in_db(self):
        """Verifies all 7 Hybrid categories exist in SQLite schemes, metrics, and ratings."""
        hybrid_cats = [
            "Aggressive Hybrid",
            "Dynamic Asset Allocation",
            "Multi Asset Allocation",
            "Equity Savings",
            "Arbitrage",
            "Conservative Hybrid",
            "Balanced Hybrid",
        ]
        conn = get_connection(DB_PATH)
        try:
            real_total = conn.execute("SELECT count(*) FROM schemes WHERE scheme_code != 999999").fetchone()[0]
            if real_total > 0:
                for cat in hybrid_cats:
                    cnt = conn.execute("SELECT count(*) FROM schemes WHERE category = ?", (cat,)).fetchone()[0]
                    self.assertGreater(cnt, 0, f"No schemes found in DB for {cat}")
                    rat_cnt = conn.execute("SELECT count(*) FROM fund_ratings WHERE category = ?", (cat,)).fetchone()[0]
                    self.assertGreater(rat_cnt, 0, f"No ratings found in DB for {cat}")
            else:
                # Fresh CI checkout without pre-synced DB (e.g. deploy.yml): verify Hybrid insert/read roundtrip
                init_db(DB_PATH)
                conn.execute(
                    "INSERT OR IGNORE INTO schemes (scheme_code, scheme_name, amc, category) VALUES (999998, 'Test Aggressive Hybrid Fund', 'Test AMC', 'Aggressive Hybrid')"
                )
                conn.commit()
                cnt = conn.execute("SELECT count(*) FROM schemes WHERE category = 'Aggressive Hybrid'").fetchone()[0]
                self.assertGreater(cnt, 0)
        finally:
            conn.close()

    def test_hybrid_category_metadata_groups_in_funds_json(self):
        """Verifies web/data/funds.json includes 10 Equity and 7 Hybrid grouped categories."""
        with open(os.path.join(WEB_DIR, "data", "funds.json"), "r", encoding="utf-8") as f:
            payload = json.load(f)
        cats = payload.get("categories", [])
        eq = [c for c in cats if c.get("group") == "Equity"]
        hyb = [c for c in cats if c.get("group") == "Hybrid"]
        self.assertEqual(len(eq), 10)
        self.assertEqual(len(hyb), 7)

    def test_hybrid_summary_narratives(self):
        """Verifies generate_fund_summary_lines generates tailored Hybrid category narratives."""
        for cat, keyword in [
            ("Aggressive Hybrid", "65%-80%"),
            ("Dynamic Asset Allocation", "dynamically shifting"),
            ("Multi Asset Allocation", "three distinct asset classes"),
            ("Equity Savings", "hedged equity arbitrage"),
            ("Arbitrage", "cash equities and derivatives"),
            ("Conservative Hybrid", "75%-90%"),
            ("Balanced Hybrid", "40%-60%"),
        ]:
            lines = generate_fund_summary_lines({
                "scheme_name": f"Test {cat} Fund",
                "amc": "Test AMC",
                "category": cat,
                "benchmark_name": "Test Index",
                "composite_rank": 1,
                "composite_score": 80.0,
                "rating_tier": "BEST (Tier 1 - Elite)",
            })
            self.assertEqual(len(lines), 6)
            self.assertIn(keyword, lines[0])


class TestWeb3DRemovalAndHybridUI(unittest.TestCase):
    """Verifies 3D view is completely removed and Hybrid categories are wired in frontend."""

    def setUp(self):
        with open(os.path.join(WEB_DIR, "index.html"), "r", encoding="utf-8") as f:
            self.html = f.read()
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            self.js = f.read()
        with open(os.path.join(WEB_DIR, "style.css"), "r", encoding="utf-8") as f:
            self.css = f.read()

    def test_3d_view_completely_removed(self):
        """Verifies all 3D controls, state, and canvas renderer are absent."""
        for token in ["btn-view-3d", "btn-view-2d", "select-third-dim", "btn-reset-camera", "3D Orbit"]:
            self.assertNotIn(token, self.html, f"3D HTML token '{token}' still present")
        for token in ["draw3DChart", "camera3D", "THIRD_DIM_CONFIG", "chartViewMode", "chartThirdDim"]:
            self.assertNotIn(token, self.js, f"3D JS token '{token}' still present")
        for token in [".view-mode-group", ".third-dim-group", ".reset-cam-btn"]:
            self.assertNotIn(token, self.css, f"3D CSS token '{token}' still present")

        # Ensure 2D chart and AUM legend remain active
        self.assertIn("draw2DChart", self.js)
        self.assertIn('id="chart-aum-scale-legend" style="display: flex;"', self.html)

    def test_hybrid_ui_elements_present(self):
        """Verifies Hybrid categories and optgroup rendering are present in app.js."""
        for cat in [
            "Aggressive Hybrid",
            "Dynamic Asset Allocation",
            "Multi Asset Allocation",
            "Equity Savings",
            "Arbitrage",
            "Conservative Hybrid",
            "Balanced Hybrid",
        ]:
            self.assertIn(f'"{cat}":', self.js)
        self.assertIn("Hybrid Categories", self.js)
        self.assertIn("cat-group-divider", self.js)

    def test_2d_zoom_and_pan_controls_present(self):
        """Verifies 2D zoom/pan UI controls, wheel zoom, and state exist."""
        for token in ["btn-zoom-in", "btn-zoom-out", "btn-zoom-reset", "zoom-level-display"]:
            self.assertIn(token, self.html, f"Missing 2D zoom HTML control '{token}'")
        for token in ["view2D", "apply2DZoomFactor", "reset2DView", "clamp2DPan", 'addEventListener("wheel"']:
            self.assertIn(token, self.js, f"Missing 2D zoom JS logic '{token}'")
        self.assertIn(".zoom-controls-group", self.css)


class TestMorningstarRatings(unittest.TestCase):
    """Tests for Morningstar Star Rating fetching via Moneycontrol ISIN JSON API and 7-day caching."""

    def test_parse_mc_star_rating(self):
        """Verifies strict 1-to-5 star parsing and rejection of invalid/zero/boolean values."""
        for valid, expected in [(1, 1), (5, 5), ("3", 3), (" 4 ", 4)]:
            self.assertEqual(_parse_mc_star_rating(valid), expected)
        for invalid in [None, 0, "0", 6, -1, "", "NR", True, False, "abc"]:
            self.assertIsNone(_parse_mc_star_rating(invalid))

    def test_parse_mc_aum(self):
        """Verifies Moneycontrol comma-formatted AUM parsing."""
        self.assertAlmostEqual(_parse_mc_aum("161,562.09"), 161562.09)
        self.assertAlmostEqual(_parse_mc_aum(4250.5), 4250.5)
        for empty in [None, "", "0", "0.00", "N/A", "-5"]:
            self.assertIsNone(_parse_mc_aum(empty))

    def test_fetch_morningstar_overview_mocked(self):
        """Verifies single-call JSON overview parsing for rated, unrated, and error responses."""
        from unittest.mock import patch, MagicMock

        def _make_resp(payload_dict):
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps(payload_dict).encode("utf-8")
            mock_resp.__enter__.return_value = mock_resp
            mock_resp.__exit__.return_value = False
            return mock_resp

        rated_payload = {
            "success": 1,
            "data": {
                "rating": 5,
                "aum": "161,562.09",
                "schemeName": "Parag Parikh Flexi Cap Direct Growth",
                "navDate": "24 Dec, 2026",
                "subCategoryName": "Flexi Cap",
                "scheme_status": {"isActive": "Y"},
            },
        }
        with patch("urllib.request.urlopen", return_value=_make_resp(rated_payload)):
            ok, rec = fetch_morningstar_overview_via_mc("INF879O01027")
            self.assertTrue(ok)
            self.assertEqual(rec["morningstar_rating"], 5)
            self.assertAlmostEqual(rec["aum_cr"], 161562.09)
            self.assertEqual(rec["is_active"], "Y")
            self.assertEqual(fetch_morningstar_rating_via_mc("INF879O01027"), 5)

        unrated_payload = {
            "success": 1,
            "data": {"rating": None, "aum": "71.72", "scheme_status": {"isActive": "Y"}},
        }
        with patch("urllib.request.urlopen", return_value=_make_resp(unrated_payload)):
            ok, rec = fetch_morningstar_overview_via_mc("INF0TEST0001")
            self.assertTrue(ok)
            self.assertIsNone(rec["morningstar_rating"])

        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("timeout")):
            ok, rec = fetch_morningstar_overview_via_mc("INF0TEST0002")
            self.assertFalse(ok)
            self.assertIsNone(rec)

    def test_morningstar_cache_fresh_partial_and_refresh(self):
        """Verifies cache reuse, incremental fetch for new ISINs, and force_refresh fallback."""
        import tempfile
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = os.path.join(tmpdir, "morningstar_ratings.json")

            def fake_batch(isins, max_workers=6):
                out = {
                    i: {"isin": i, "morningstar_rating": 5 if i.endswith("1") else 3, "is_active": "Y", "aum_cr": 1000.0}
                    for i in isins
                }
                return out, []

            with patch("ratings.fetch_morningstar_ratings_batch", side_effect=fake_batch) as mock_batch:
                # 1. Cold cache: fetches both ISINs
                res1 = get_or_load_morningstar_ratings(["ISIN001", "ISIN002"], cache_path=cache_file)
                self.assertEqual(mock_batch.call_count, 1)
                self.assertEqual(res1["ISIN001"]["morningstar_rating"], 5)
                self.assertEqual(res1["ISIN002"]["morningstar_rating"], 3)
                self.assertTrue(os.path.exists(cache_file))

                # 2. Warm cache with same ISINs: zero network calls
                res2 = get_or_load_morningstar_ratings(["ISIN001", "ISIN002"], cache_path=cache_file)
                self.assertEqual(mock_batch.call_count, 1)
                self.assertEqual(res2["ISIN001"]["morningstar_rating"], 5)

                # 3. Incremental fetch when a new ISIN appears: fetches only ISIN003
                res3 = get_or_load_morningstar_ratings(["ISIN001", "ISIN002", "ISIN003"], cache_path=cache_file)
                self.assertEqual(mock_batch.call_count, 2)
                self.assertEqual(mock_batch.call_args_list[1][0][0], ["ISIN003"])
                self.assertIn("ISIN003", res3)

            # 4. Force refresh preserves cached entry if an ISIN transiently fails
            def partial_fail_batch(isins, max_workers=6):
                return (
                    {"ISIN001": {"isin": "ISIN001", "morningstar_rating": 4, "is_active": "Y", "aum_cr": 1100.0}},
                    ["ISIN002"],
                )

            with patch("ratings.fetch_morningstar_ratings_batch", side_effect=partial_fail_batch):
                res4 = get_or_load_morningstar_ratings(["ISIN001", "ISIN002"], cache_path=cache_file, force_refresh=True)
                self.assertEqual(res4["ISIN001"]["morningstar_rating"], 4)
                self.assertEqual(res4["ISIN002"]["morningstar_rating"], 3)

    def test_morningstar_ratings_populated_and_independent(self):
        """Verifies real Morningstar ratings are cached and genuinely independent from Value Research."""
        cache_path = os.path.join(DATA_DIR, "morningstar_ratings.json")
        self.assertTrue(os.path.exists(cache_path), "data/morningstar_ratings.json must exist")
        with open(cache_path, "r", encoding="utf-8") as f:
            cache_payload = json.load(f)
        self.assertGreaterEqual(cache_payload.get("total_isins", 0), 400)
        self.assertGreaterEqual(cache_payload.get("rated_count", 0), 250)

        with open(os.path.join(WEB_DIR, "data", "funds.json"), "r", encoding="utf-8") as f:
            funds = json.load(f)["funds"]

        ms_vals = [x.get("morningstar_rating") for x in funds if x.get("morningstar_rating") is not None]
        self.assertGreaterEqual(len(ms_vals), 250, "Should have at least 250 Morningstar-rated schemes")
        self.assertTrue(set(ms_vals).issubset({1, 2, 3, 4, 5}), f"Invalid Morningstar stars: {set(ms_vals)}")

        # Ensure Morningstar ratings are not a verbatim clone of Value Research ratings
        divergent = [
            x for x in funds
            if x.get("morningstar_rating") != x.get("valueresearch_rating")
            and (x.get("morningstar_rating") is not None or x.get("valueresearch_rating") is not None)
        ]
        self.assertGreaterEqual(
            len(divergent),
            50,
            f"Morningstar ratings appear duplicated from Value Research (only {len(divergent)} divergences)",
        )

        # Verify no VR -> MS backfill remains in src/main.py
        with open(os.path.join(SRC_DIR, "main.py"), "r", encoding="utf-8") as f:
            main_src = f.read()
        self.assertNotIn("ms_star = vr_rating", main_src)


class TestP0DataIntegrityAndUIBadges(unittest.TestCase):
    """Tests P0 fixes: segregated/stale/duplicate pruning and Tier 2/3 badge rendering."""

    def test_filter_and_deduplicate_amfi_schemes(self):
        """Verifies zero-NAV, stale, segregated, and duplicate IDCW AMFI rows are filtered out."""
        from fetcher import filter_and_deduplicate_amfi_schemes

        sample = [
            # Active parent fund (must keep)
            {"scheme_code": 118726, "scheme_name": "Nippon India Conservative Hybrid Fund (Existing number of Segregated Portfolios - 1)", "category": "Conservative Hybrid", "isin_div": None, "latest_nav": 70.53, "nav_date": "24-Dec-2026"},
            # Stale segregated portfolio 1 (must drop)
            {"scheme_code": 148143, "scheme_name": "Nippon India Conservative Hybrid Fund (Existing number of Segregated Portfolios - 1)", "category": "Conservative Hybrid", "isin_div": None, "latest_nav": 4.08, "nav_date": "10-Jul-2020"},
            # Zero-NAV segregated portfolio 2 (must drop)
            {"scheme_code": 148296, "scheme_name": "Nippon India Conservative Hybrid Fund (Existing number of Segregated Portfolios - 1)", "category": "Conservative Hybrid", "isin_div": None, "latest_nav": 0.0, "nav_date": "24-Dec-2026"},
            # Explicit segregated name (must drop)
            {"scheme_code": 199999, "scheme_name": "Test Fund Segregated Portfolio 1", "category": "Aggressive Hybrid", "isin_div": None, "latest_nav": 10.0, "nav_date": "24-Dec-2026"},
            # Duplicate Kotak Aggressive Hybrid: true Growth vs IDCW with isin_div (must keep 133035 only)
            {"scheme_code": 119767, "scheme_name": "Kotak Aggressive Hybrid Fund", "category": "Aggressive Hybrid", "isin_div": "INF174K01LM5", "latest_nav": 48.13, "nav_date": "24-Dec-2026"},
            {"scheme_code": 133035, "scheme_name": "Kotak Aggressive Hybrid Fund", "category": "Aggressive Hybrid", "isin_div": None, "latest_nav": 78.52, "nav_date": "24-Dec-2026"},
        ]
        cleaned = filter_and_deduplicate_amfi_schemes(sample, max_stale_days=30)
        kept_codes = [s["scheme_code"] for s in cleaned]
        self.assertEqual(kept_codes, [118726, 133035])

    def test_prune_inactive_and_duplicate_schemes_temp_db(self):
        """Verifies SQLite pruning removes stale/inactive/segregated/duplicate rows without touching live funds."""
        import tempfile
        from storage import prune_inactive_and_duplicate_schemes, save_scheme_meta, save_fund_metrics

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_db = os.path.join(tmpdir, "test_mf.db")
            init_db(tmp_db)
            rows = [
                ({"scheme_code": 1, "scheme_name": "Live Fund", "amc": "AMC", "category": "Large Cap", "isin_growth": "ISIN_LIVE", "isin_div": None}, {"as_of_date": "2026-12-21", "latest_nav": 100.0}),
                ({"scheme_code": 2, "scheme_name": "Stale Fund", "amc": "AMC", "category": "Large Cap", "isin_growth": "ISIN_STALE", "isin_div": None}, {"as_of_date": "2025-03-21", "latest_nav": 10.0}),
                ({"scheme_code": 3, "scheme_name": "Null Nav Segregated", "amc": "AMC", "category": "Large Cap", "isin_growth": "ISIN_SEG", "isin_div": None}, {"as_of_date": None, "latest_nav": None}),
                ({"scheme_code": 4, "scheme_name": "Closed In MC", "amc": "AMC", "category": "Large Cap", "isin_growth": "ISIN_CLOSED", "isin_div": None}, {"as_of_date": "2026-12-21", "latest_nav": 50.0}),
                ({"scheme_code": 5, "scheme_name": "Dup Fund", "amc": "AMC", "category": "Small Cap", "isin_growth": "ISIN_DUP_G", "isin_div": None}, {"as_of_date": "2026-12-21", "latest_nav": 300.0}),
                ({"scheme_code": 6, "scheme_name": "Dup Fund", "amc": "AMC", "category": "Small Cap", "isin_growth": "ISIN_DUP_D", "isin_div": "ISIN_DIV"}, {"as_of_date": "2026-12-21", "latest_nav": 40.0}),
            ]
            for meta, met in rows:
                save_scheme_meta(meta, db_path=tmp_db)
                save_fund_metrics(meta["scheme_code"], meta["category"], met, {}, db_path=tmp_db)

            ms_mock = {"ISIN_CLOSED": {"is_active": "N", "scheme_name": "Closed Fund"}}
            pruned = prune_inactive_and_duplicate_schemes(ms_ratings=ms_mock, db_path=tmp_db)
            self.assertEqual(set(pruned), {2, 3, 4, 6})

            conn = get_connection(tmp_db)
            try:
                remaining = {r[0] for r in conn.execute("SELECT scheme_code FROM schemes").fetchall()}
            finally:
                conn.close()
            self.assertEqual(remaining, {1, 5})

    def test_funds_json_has_no_segregated_stale_or_duplicate_schemes(self):
        """Verifies exported funds.json contains zero defunct segregated units or duplicate scheme names."""
        with open(os.path.join(WEB_DIR, "data", "funds.json"), "r", encoding="utf-8") as f:
            funds = json.load(f)["funds"]

        defunct_codes = {148143, 148296, 147689, 148265, 147697, 148274, 119960, 119767, 119588}
        present_defunct = [f["scheme_code"] for f in funds if f["scheme_code"] in defunct_codes]
        self.assertEqual(present_defunct, [], f"Defunct/duplicate schemes still in funds.json: {present_defunct}")

        seen = set()
        dups = []
        for f in funds:
            key = (f["category"], " ".join((f["scheme_name"] or "").lower().split()))
            if key in seen:
                dups.append(key)
            seen.add(key)
        self.assertEqual(dups, [], f"Duplicate (category, scheme_name) pairs found: {dups}")

        null_navs = [f["scheme_code"] for f in funds if not f.get("latest_nav") or f["latest_nav"] <= 0]
        self.assertEqual(null_navs, [], f"Schemes with NULL/zero NAV found: {null_navs}")

    def test_tier_2_and_3_badges_and_css_defined(self):
        """Verifies Tier 2/3/4/BEST/WORST badges are properly mapped in app.js and styled in style.css."""
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(WEB_DIR, "style.css"), "r", encoding="utf-8") as f:
            css = f.read()

        self.assertNotIn('.split(" ")[0].replace("(", "")', js)
        for token in ['tierText = "Tier 2"', 'tierText = "Tier 3"', 'tierClass = "tier-superior"', 'tierClass = "tier-average"']:
            self.assertIn(token, js)
        for sel in [
            ".score-tier-tag.tier-best",
            ".score-tier-tag.tier-superior",
            ".score-tier-tag.tier-average",
            ".score-tier-tag.tier-below",
            ".score-tier-tag.tier-worst",
        ]:
            self.assertIn(sel, css)

    def test_drawer_css_light_mode_canvas_font_and_tier_chart_filter(self):
        """Verifies all drawer/table CSS classes exist, Light Mode has no dark-only hex leaks, Canvas uses Work Sans, and chart respects Tier filter."""
        with open(os.path.join(WEB_DIR, "index.html"), "r", encoding="utf-8") as f:
            html = f.read()
        with open(os.path.join(WEB_DIR, "app.js"), "r", encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(WEB_DIR, "style.css"), "r", encoding="utf-8") as f:
            css = f.read()

        # 1. All previously missing drawer, progress-bar, AI button, and TER CSS classes are defined
        for sel in [
            ".drawer-card",
            ".drawer-card-title",
            ".d-stat-box",
            ".d-stat-label",
            ".d-stat-val",
            ".progress-list",
            ".progress-item",
            ".progress-period",
            ".progress-track",
            ".progress-bar-fill",
            ".progress-val",
            ".val-positive",
            ".val-negative",
            ".btn-generate-ai",
            ".btn-key-settings",
            ".ter-direct",
            ".inspector-rank-pill.superior",
            ".chart-tooltip-rank-badge.tier-sup",
        ]:
            self.assertIn(sel, css, f"Missing CSS class rule: {sel}")
        self.assertIn("grid-template-columns: repeat(3, 1fr);", css)

        # 2. Light Mode contrast: no dark-only #e2e8f0 or hardcoded dark inline hex colors in app.js / agency-chip
        self.assertNotIn("#e2e8f0", css)
        self.assertNotIn("#e2e8f0", js)
        self.assertIn("--accent-sky:", css)
        self.assertIn("--accent-violet:", css)
        self.assertIn("--accent-amber:", css)

        # 3. Canvas uses loaded 'Work Sans' font (never unloaded 'Plus Jakarta Sans') and respects state.selectedTier
        self.assertNotIn("Plus Jakarta Sans", js)
        self.assertIn("'Work Sans'", js)
        chart_fn_start = js.index("function drawRiskReturnChart()")
        chart_fn_end = js.index("function draw2DChart(")
        chart_fn = js[chart_fn_start:chart_fn_end]
        self.assertIn("state.selectedTier", chart_fn)

        # 4. Live updated_at date element exists in HTML and is wired in JS; stale '323' placeholder removed
        self.assertIn('id="folio-updated-date"', html)
        self.assertIn("folio-updated-date", js)
        self.assertNotIn('id="stat-funds-count">323<', html)


if __name__ == "__main__":
    unittest.main()

