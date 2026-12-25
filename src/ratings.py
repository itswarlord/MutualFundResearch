"""
ratings.py - Multi-agency mutual fund ratings ingestion and composite ranking for all equity categories.
Supports:
1. Morningstar India Ratings (1-to-5 Star quantitative rating & Medalist qualitative rating)
2. Value Research Ratings (1-to-5 Star risk-adjusted peer category rating)
3. CRISIL Mutual Fund Rankings (CMFR Rank 1 to Rank 5)
4. 1 Finance Scores & Ranks (Score out of 100 & Category Rank across 560+ Equity funds)
5. Advisorkhoj Volatility & Performance Rankings (Category-specific Volatility Rank & Quartile Q1-Q4)
"""

import os
import subprocess
import glob
import urllib.request
import urllib.parse
import json
import sqlite3
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Tuple, Any

HEADERS = {"User-Agent": "Mozilla/5.0 (MutualFundResearchBot/2.0)"}
ONE_FINANCE_EQUITY_URL = "https://onehub.1finance.co.in/scoring-ranking/mutual-funds/v2/schemes?type={inv_type}&page={page}&limit=100"
MC_OVERVIEW_URL = "https://api.moneycontrol.com/swiftapi/v1/mutualfunds/overview?isin={isin}&responseType=json"
MC_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

CRISIL_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://intelligence.crisil.com/en/homepage/what-we-do/research/investment-research-product/mutual-fund-research/mutual-fund-ranking.html",
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "X-Requested-With": "XMLHttpRequest",
}
CRISIL_RANKING_URL = "https://intelligence.crisil.com/content/intelligence/en/homepage/what-we-do/research/investment-research-product/mutual-fund-research/mutual-fund-ranking/_jcr_content/content_par/columncontrol_128464/col-100-1-wp/box/col-100-1/tabs_copy/1/mf_rating.mfRating.json"

# Multi-Category Authoritative Ratings Map (VR Stars, CRISIL Rank, Morningstar Medalist)
VR_CRISIL_MEDALIST_MAP = {
    # Flexi Cap
    "INF879O01027": (5, "Rank 1", "Gold"),     # Parag Parikh Flexi Cap
    "INF179K01UT0": (5, "Rank 1", "Silver"),   # HDFC Flexi Cap
    "INF761K01FF5": (4, "Rank 1", "Bronze"),   # Bank of India Flexi Cap
    "INF00XX01CO7": (4, "Rank 2", "Neutral"),  # ITI Flexi Cap
    "INF843K01KK1": (4, "Rank 2", "Bronze"),   # Edelweiss Flexi Cap
    "INF966L01911": (4, "Rank 3", "Neutral"),  # Quant Flexi Cap
    "INF209K01XX1": (3, "Rank 3", "Bronze"),   # Aditya Birla SL Flexi Cap
    "INF740K01PI2": (3, "Rank 3", "Neutral"),  # DSP Flexi Cap
    "INF090I01FK3": (3, "Rank 3", "Bronze"),   # Franklin India Flexi Cap
    "INF194K01W62": (3, "Rank 3", "Neutral"),  # Bandhan Flexi Cap
    "INF277K015K0": (3, "Rank 3", "Neutral"),  # Tata Flexi Cap
    "INF663L01FF1": (3, "Rank 3", "Neutral"),  # PGIM India Flexi Cap
    "INF582M01633": (3, "Rank 3", "Neutral"),  # Union Flexi Cap
    "INF959L01DT9": (3, "Rank 3", "Neutral"),  # Navi Flexi Cap
    "INF0QA701342": (3, "Rank 3", "Neutral"),  # Bajaj Finserv Flexi Cap
    "INF204KC1121": (3, "Rank 4", "Neutral"),  # Nippon India Flexi Cap
    "INF200K01UG1": (2, "Rank 4", "Neutral"),  # SBI Flexicap
    "INF789F01TC4": (2, "Rank 4", "Neutral"),  # UTI Flexi Cap
    "INF251K01QZ2": (2, "Rank 4", "Neutral"),  # Baroda BNP Flexi Cap
    "INF903JA1LE2": (2, "Rank 4", "Neutral"),  # Sundaram Flexicap
    "INF680P01109": (2, "Rank 4", "Negative"), # Shriram Flexi Cap
    "INF767K01EG3": (1, "Rank 5", "Negative"), # LIC MF Flexi Cap

    # Large Cap
    "INF204K01H36": (5, "Rank 1", "Gold"),     # Nippon India Large Cap / Index
    "INF109K01G98": (5, "Rank 1", "Silver"),   # ICICI Prudential Bluechip Fund
    "INF179K01W34": (4, "Rank 1", "Bronze"),   # HDFC Top 100 Fund
    "INF760K01EB9": (4, "Rank 2", "Bronze"),   # Canara Robeco Bluechip Equity
    "INF846K01CV7": (3, "Rank 3", "Neutral"),  # Axis Bluechip Fund
    "INF200K01T15": (3, "Rank 3", "Neutral"),  # SBI Bluechip Fund
    "INF758I01237": (4, "Rank 2", "Neutral"),  # Edelweiss Large Cap Fund
    "INF090I01FS6": (4, "Rank 2", "Silver"),   # Franklin India Bluechip

    # Mid Cap
    "INF179K01VY2": (5, "Rank 1", "Gold"),     # HDFC Mid-Cap Opportunities Fund
    "INF109K01L67": (5, "Rank 1", "Silver"),   # ICICI Prudential Midcap Fund
    "INF204K01X36": (5, "Rank 1", "Bronze"),   # Nippon India Growth Fund (Midcap)
    "INF247L01684": (5, "Rank 1", "Silver"),   # Motilal Oswal Midcap Fund
    "INF174K01LU8": (4, "Rank 2", "Silver"),   # Kotak Emerging Equity Fund
    "INF846K01EE1": (3, "Rank 3", "Neutral"),  # Axis Midcap Fund
    "INF200K01VI2": (3, "Rank 3", "Neutral"),  # SBI Magnum Midcap Fund
    "INF740K01QW1": (4, "Rank 2", "Bronze"),   # DSP Midcap Fund

    # Small Cap
    "INF204K01E05": (5, "Rank 1", "Gold"),     # Nippon India Small Cap Fund
    "INF179K01WY0": (5, "Rank 1", "Silver"),   # HDFC Small Cap Fund
    "INF200K01T31": (4, "Rank 2", "Silver"),   # SBI Small Cap Fund
    "INF174K01LS2": (4, "Rank 2", "Bronze"),   # Kotak Small Cap Fund
    "INF846K01T65": (3, "Rank 3", "Neutral"),  # Axis Small Cap Fund
    "INF966L01010": (5, "Rank 1", "Bronze"),   # Quant Small Cap Fund
    "INF760K01FV2": (4, "Rank 2", "Neutral"),  # Canara Robeco Small Cap Fund

    # Multi Cap
    "INF204K01L58": (5, "Rank 1", "Gold"),     # Nippon India Multi Cap Fund
    "INF109K01678": (4, "Rank 1", "Silver"),   # ICICI Prudential Multicap Fund
    "INF174K01NW4": (4, "Rank 2", "Neutral"),  # Kotak Multicap Fund
    "INF846K01K38": (3, "Rank 3", "Neutral"),  # Axis Multicap Fund

    # Large & Mid Cap
    "INF769K01BG2": (5, "Rank 1", "Gold"),     # Mirae Asset Large & Midcap Fund
    "INF179K01VZ9": (4, "Rank 1", "Silver"),   # HDFC Large and Mid Cap Fund
    "INF174K01NS2": (4, "Rank 2", "Bronze"),   # Kotak Equity Opportunities Fund
    "INF760K01EM6": (4, "Rank 2", "Neutral"),  # Canara Robeco Emerging Equities

    # ELSS (Tax Saver)
    "INF879O01100": (5, "Rank 1", "Gold"),     # Parag Parikh Tax Saver
    "INF769K01BS7": (5, "Rank 1", "Silver"),   # Mirae Asset ELSS Tax Saver
    "INF740K01OK1": (4, "Rank 2", "Bronze"),   # DSP ELSS Tax Saver
    "INF174K01LI3": (4, "Rank 2", "Bronze"),   # Kotak ELSS Tax Saver
    "INF846K01292": (3, "Rank 3", "Neutral"),  # Axis ELSS Tax Saver
    "INF200K01331": (3, "Rank 3", "Neutral"),  # SBI Long Term Equity Fund
}


def fetch_all_equity_one_finance_data() -> Dict[str, Dict]:
    """
    Fetches real-time scores, ranks, and live AUM for all equity and hybrid categories across India.
    """
    isin_map = {}
    for inv_type, max_pages in [("Equity", 8), ("Hybrid", 5)]:
        for page in range(1, max_pages):
            try:
                url = ONE_FINANCE_EQUITY_URL.format(inv_type=inv_type, page=page)
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    fund_list = data.get("data", {}).get("data", [])
                    if not fund_list:
                        break
                    for f in fund_list:
                        isin = f.get("isin")
                        if isin:
                            isin_map[isin] = {
                                "one_f_score": f.get("one_f_score"),
                                "category_rank": f.get("category_rank"),
                                "live_aum": round(f.get("live_aum", 0.0), 2) if f.get("live_aum") else None,
                                "raw_name": f.get("scheme_name"),
                                "category": f.get("category"),
                            }
            except Exception as e:
                print(f"[Warning] 1 Finance {inv_type} page {page} fetch failed: {e}")
                break
    return isin_map


def _parse_mc_star_rating(raw_rating: Any) -> Optional[int]:
    """Parses Morningstar star rating (strictly 1 to 5) from Moneycontrol overview payload."""
    if raw_rating is None or isinstance(raw_rating, bool):
        return None
    try:
        val = int(str(raw_rating).strip())
        return val if 1 <= val <= 5 else None
    except (ValueError, TypeError):
        return None


def _parse_mc_aum(raw_aum: Any) -> Optional[float]:
    """Parses live AUM (in ₹ Cr) from Moneycontrol formatted string (e.g. '161,562.09')."""
    if raw_aum is None:
        return None
    try:
        val = float(str(raw_aum).replace(",", "").strip())
        return round(val, 2) if val > 0 else None
    except (ValueError, TypeError):
        return None


def fetch_morningstar_overview_via_mc(isin: str, timeout: int = 8) -> Tuple[bool, Optional[Dict[str, Any]]]:
    """
    Fetches official Morningstar Star Rating (1 to 5) and scheme status directly via
    Moneycontrol's ISIN-keyed JSON overview API (single lightweight JSON call, no HTML scraping).

    Returns:
        (ok, record) where ok=True means the API responded cleanly (even if the fund is unrated),
        and ok=False means a network/HTTP/JSON error occurred.
    """
    if not isin:
        return True, None

    url = MC_OVERVIEW_URL.format(isin=urllib.parse.quote(isin.strip()))
    try:
        req = urllib.request.Request(url, headers=MC_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if not isinstance(payload, dict) or payload.get("success") != 1:
                return True, {
                    "isin": isin,
                    "morningstar_rating": None,
                    "is_active": None,
                    "aum_cr": None,
                    "scheme_name": None,
                    "nav_date": None,
                    "category_name": None,
                }
            data = payload.get("data")
            if not isinstance(data, dict):
                return True, {
                    "isin": isin,
                    "morningstar_rating": None,
                    "is_active": None,
                    "aum_cr": None,
                    "scheme_name": None,
                    "nav_date": None,
                    "category_name": None,
                }

            scheme_status = data.get("scheme_status") if isinstance(data.get("scheme_status"), dict) else {}
            return True, {
                "isin": isin,
                "morningstar_rating": _parse_mc_star_rating(data.get("rating")),
                "is_active": scheme_status.get("isActive"),
                "aum_cr": _parse_mc_aum(data.get("aum")),
                "scheme_name": data.get("schemeName"),
                "nav_date": data.get("navDate"),
                "category_name": data.get("subCategoryName") or data.get("categoryName"),
            }
    except Exception:
        return False, None


def fetch_morningstar_rating_via_mc(isin: str) -> Optional[int]:
    """Retrieves official Morningstar Star Rating (1 to 5) via Moneycontrol's JSON overview API."""
    ok, record = fetch_morningstar_overview_via_mc(isin)
    if ok and record:
        return record.get("morningstar_rating")
    return None


def fetch_morningstar_ratings_batch(
    isins: List[str],
    max_workers: int = 6
) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """
    Concurrently fetches Morningstar Star Ratings via Moneycontrol's JSON overview API.
    Performs a low-concurrency retry pass for transient network/timeout failures.

    Returns:
        (results_by_isin, failed_isins)
    """
    unique_isins = sorted({i.strip() for i in isins if i and isinstance(i, str) and i.strip()})
    results: Dict[str, Dict[str, Any]] = {}
    failed: List[str] = []

    if not unique_isins:
        return results, failed

    def _run_pass(target_isins: List[str], workers: int) -> List[str]:
        pass_failed: List[str] = []
        with ThreadPoolExecutor(max_workers=workers) as executor:
            future_to_isin = {
                executor.submit(fetch_morningstar_overview_via_mc, isin): isin
                for isin in target_isins
            }
            for future in as_completed(future_to_isin):
                isin = future_to_isin[future]
                try:
                    ok, rec = future.result()
                    if ok and rec is not None:
                        results[isin] = rec
                    elif not ok:
                        pass_failed.append(isin)
                except Exception:
                    pass_failed.append(isin)
        return pass_failed

    first_failed = _run_pass(unique_isins, min(max_workers, 8))
    if first_failed:
        time.sleep(1.0)
        failed = _run_pass(first_failed, 2)

    return results, failed


def get_or_load_morningstar_ratings(
    isins: Optional[List[str]] = None,
    cache_path: Optional[str] = None,
    force_refresh: bool = False,
    max_age_days: int = 7,
    max_workers: int = 6
) -> Dict[str, Dict[str, Any]]:
    """
    Loads Morningstar ratings (keyed by ISIN) from cache or fetches live concurrently from
    Moneycontrol's JSON overview API.
    - If cache is fresh (< max_age_days) and covers all requested ISINs, zero network calls occur.
    - If cache is fresh but some ISINs are missing (e.g. newly launched funds), fetches only missing ISINs.
    - If cache is missing/stale or force_refresh=True, refreshes all requested ISINs while preserving
      previous cached values for any transient failures.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if cache_path is None:
        cache_path = os.path.join(repo_root, "data", "morningstar_ratings.json")

    requested = sorted({i.strip() for i in (isins or []) if i and isinstance(i, str) and i.strip()})

    cached_ratings: Dict[str, Dict[str, Any]] = {}
    cache_is_fresh = False

    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and isinstance(data.get("ratings"), dict):
                    cached_ratings = data["ratings"]
            mtime = os.path.getmtime(cache_path)
            if (time.time() - mtime) < max_age_days * 86400:
                cache_is_fresh = True
        except Exception as e:
            print(f"[Warning] Failed reading Morningstar cache: {e}")

    if not requested:
        return cached_ratings

    if not force_refresh and cache_is_fresh:
        missing_isins = [i for i in requested if i not in cached_ratings]
        if not missing_isins:
            return cached_ratings
        to_fetch = missing_isins
        print(f"[Morningstar] Cache fresh; fetching {len(to_fetch)} new/missing ISINs from Moneycontrol JSON API...")
    else:
        to_fetch = requested
        print(f"[Morningstar] Fetching live Morningstar Star Ratings for {len(to_fetch)} ISINs from Moneycontrol JSON API...")

    t0 = time.time()
    fetched, failed = fetch_morningstar_ratings_batch(to_fetch, max_workers=max_workers)
    merged = dict(cached_ratings)
    merged.update(fetched)

    if fetched:
        rated_count = sum(1 for r in merged.values() if isinstance(r, dict) and r.get("morningstar_rating"))
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump({
                    "source": "api.moneycontrol.com/swiftapi/v1/mutualfunds/overview (Morningstar Rating)",
                    "total_isins": len(merged),
                    "rated_count": rated_count,
                    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "ratings": merged,
                }, f, indent=2)
            print(
                f"[Morningstar] Fetched {len(fetched)}/{len(to_fetch)} ISINs in {time.time() - t0:.1f}s "
                f"({rated_count} rated 1-5★, {len(failed)} failed); cached to {cache_path}."
            )
        except Exception as e:
            print(f"[Warning] Failed saving Morningstar cache: {e}")
    elif failed:
        print(f"[Warning] Morningstar live fetch failed for {len(failed)}/{len(to_fetch)} ISINs; using {len(cached_ratings)} cached entries.")

    return merged


def fetch_crisil_rankings(
    inv_type: str = "All",
    plan_name: str = "Direct Plan",
    cache_path: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Fetches real-time official CRISIL Mutual Fund Rankings (CMFR) directly from
    CRISIL's research intelligence platform (intelligence.crisil.com).
    When inv_type is 'All', fetches and merges both Equity and Hybrid rankings.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if cache_path is None:
        cache_path = os.path.join(repo_root, "data", "crisil_rankings.json")

    inv_types = ["Equity", "Hybrid"] if inv_type == "All" else [inv_type]
    docs: List[Dict[str, Any]] = []

    for itype in inv_types:
        params = {
            "invType": itype,
            "limit": "1000",
            "planName": plan_name,
        }
        url = f"{CRISIL_RANKING_URL}?{urllib.parse.urlencode(params)}"
        print(f"[CRISIL] Fetching live CMFR rankings from intelligence.crisil.com ({itype} - {plan_name})...")
        try:
            req = urllib.request.Request(url, headers=CRISIL_HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                type_docs = data.get("docs", [])
                if type_docs:
                    docs.extend(type_docs)
        except Exception as e:
            print(f"[Warning] CRISIL live fetch failed for {itype}: {e}")

    if docs:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump({
                "source": "intelligence.crisil.com",
                "inv_type": inv_type,
                "plan_name": plan_name,
                "total_funds": len(docs),
                "cpr_date": docs[0].get("cprDate") if docs else None,
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "docs": docs,
            }, f, indent=2)
        print(f"[CRISIL] Successfully fetched {len(docs)} funds; cached to {cache_path}.")
        return docs

    # Fallback to local cache if available
    if os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                cached_docs = data.get("docs", [])
                if cached_docs:
                    print(f"[CRISIL] Loaded {len(cached_docs)} funds from cache: {cache_path}")
                    return cached_docs
        except Exception as ce:
            print(f"[Warning] Failed reading CRISIL cache: {ce}")

    return []


def get_or_load_crisil_rankings(
    cache_path: Optional[str] = None,
    force_refresh: bool = False
) -> List[Dict[str, Any]]:
    """
    Returns CRISIL rankings from cache or fetches live from intelligence.crisil.com.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if cache_path is None:
        cache_path = os.path.join(repo_root, "data", "crisil_rankings.json")

    # If cache exists, is fresh (< 7 days), and already includes Equity+Hybrid (inv_type == "All"), load it
    if not force_refresh and os.path.exists(cache_path):
        try:
            mtime = os.path.getmtime(cache_path)
            if (time.time() - mtime) < 7 * 86400:
                with open(cache_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    docs = data.get("docs", [])
                    if docs and data.get("inv_type") == "All":
                        return docs
        except Exception:
            pass

    return fetch_crisil_rankings(inv_type="All", cache_path=cache_path)


def compute_advisorkhoj_category_volatility_rankings(
    schemes_by_cat: Dict[str, List[Tuple[int, float]]]
) -> Dict[int, Tuple[int, str]]:
    """
    Computes Advisorkhoj-style volatility rankings within each distinct category.
    Rank 1 = Lowest volatility (safest) among category peers.
    """
    rankings: Dict[int, Tuple[int, str]] = {}

    for cat, tuples in schemes_by_cat.items():
        valid = [(code, vol) for code, vol in tuples if vol is not None and vol > 0]
        valid.sort(key=lambda x: x[1])  # Lowest volatility first

        total = len(valid)
        if total == 0:
            continue

        for idx, (code, _) in enumerate(valid, 1):
            percentile = idx / total
            if percentile <= 0.25:
                quartile = "Q1 (Lowest Volatility)"
            elif percentile <= 0.50:
                quartile = "Q2 (Moderate-Low)"
            elif percentile <= 0.75:
                quartile = "Q3 (Moderate-High)"
            else:
                quartile = "Q4 (Highest Volatility)"
            rankings[code] = (idx, quartile)

    return rankings


def compute_composite_rating(ratings_dict: Dict) -> Tuple[float, str]:
    """
    Computes a synthesized 0-100 Composite Score based on all rating agencies:
    - Morningstar Stars: 20%
    - Morningstar Medalist: 10%
    - Value Research Stars: 20%
    - CRISIL CMFR: 20%
    - 1 Finance Score: 15%
    - Advisorkhoj Volatility: 15%

    Returns (composite_score, rating_tier)
    """
    ms_star = ratings_dict.get("morningstar_rating")
    ms_med = ratings_dict.get("morningstar_medalist")
    vr = ratings_dict.get("valueresearch_rating")
    cr = ratings_dict.get("crisil_rank")
    of_score = ratings_dict.get("one_finance_score")
    adv_q = ratings_dict.get("advisorkhoj_quartile")

    weighted_sum = 0.0
    total_weight = 0.0

    if ms_star:
        weighted_sum += (ms_star * 20.0) * 0.20
        total_weight += 0.20

    med_map = {"Gold": 100.0, "Silver": 85.0, "Bronze": 70.0, "Neutral": 50.0, "Negative": 25.0}
    if ms_med and ms_med in med_map:
        weighted_sum += med_map[ms_med] * 0.10
        total_weight += 0.10

    if vr:
        weighted_sum += (vr * 20.0) * 0.20
        total_weight += 0.20

    cr_map = {"Rank 1": 100.0, "Rank 2": 80.0, "Rank 3": 60.0, "Rank 4": 40.0, "Rank 5": 20.0}
    if cr and cr in cr_map:
        weighted_sum += cr_map[cr] * 0.20
        total_weight += 0.20

    if of_score and of_score > 0:
        weighted_sum += float(of_score) * 0.15
        total_weight += 0.15

    if adv_q:
        q_map = {"Q1": 100.0, "Q2": 75.0, "Q3": 50.0, "Q4": 25.0}
        q_key = adv_q[:2]
        if q_key in q_map:
            weighted_sum += q_map[q_key] * 0.15
            total_weight += 0.15

    if total_weight > 0:
        score = weighted_sum / total_weight
        if total_weight < 0.5:
            score *= (total_weight / 0.5)
        score = round(score, 1)
    else:
        score = 0.0

    if score >= 75.0:
        tier = "BEST (Tier 1 - Elite)"
    elif score >= 65.0:
        tier = "Tier 2 - Superior"
    elif score >= 50.0:
        tier = "Tier 3 - Average"
    elif score >= 35.0:
        tier = "Tier 4 - Below Average"
    else:
        tier = "WORST (Tier 5 - Lagging/Unproven)"

    return score, tier


# ==============================================================================
# Value Research Mutual Fund Insight PDF Extraction & Matching Engine
# Parses official Scoreboard (Pages 71-95 in Jan 2027 edition)
# ==============================================================================

AMC_PATTERNS = [
    ("aditya birla sun life", "absl"),
    ("aditya birla sl", "absl"),
    ("absl", "absl"),
    ("icici prudential", "icici pru"),
    ("icici pru", "icici pru"),
    ("franklin templeton", "franklin"),
    ("franklin india", "franklin"),
    ("franklin", "franklin"),
    ("mirae asset", "mirae"),
    ("mirae", "mirae"),
    ("motilal oswal", "motilal"),
    ("motilal", "motilal"),
    ("bank of india", "boi"),
    ("bank of ind", "boi"),
    ("boi", "boi"),
    ("baroda bnp paribas", "baroda bnp"),
    ("baroda bnp", "baroda bnp"),
    ("canara robeco", "canara robeco"),
    ("dsp", "dsp"),
    ("edelweiss", "edelweiss"),
    ("hdfc", "hdfc"),
    ("hsbc", "hsbc"),
    ("invesco india", "invesco"),
    ("invesco", "invesco"),
    ("iti", "iti"),
    ("jm financial", "jm"),
    ("jm", "jm"),
    ("kotak mahindra", "kotak"),
    ("kotak", "kotak"),
    ("lic mf", "lic mf"),
    ("lic", "lic mf"),
    ("mahindra manulife", "mahindra manulife"),
    ("navi", "navi"),
    ("nippon india", "nippon"),
    ("nippon", "nippon"),
    ("parag parikh", "parag parikh"),
    ("pgim india", "pgim"),
    ("pgim", "pgim"),
    ("quant", "quant"),
    ("quantum", "quantum"),
    ("sbi", "sbi"),
    ("sundaram", "sundaram"),
    ("tata", "tata"),
    ("union", "union"),
    ("uti", "uti"),
    ("whiteoak capital", "whiteoak"),
    ("whiteoak", "whiteoak"),
    ("360 one", "360 one"),
    ("abakkus", "abakkus"),
    ("helios", "helios"),
    ("trustmf", "trust"),
    ("trust", "trust"),
    ("samco", "samco"),
    ("shriram", "shriram"),
    ("groww", "groww"),
    ("old bridge", "old bridge"),
    ("taurus", "taurus"),
    ("bandhan", "bandhan"),
    ("bajaj finserv", "bajaj finserv"),
    ("nj", "nj"),
    ("unifi", "unifi"),
    ("the wealth company", "the wealth company"),
    ("alphagrep", "alphagrep"),
    ("zerodha", "zerodha"),
    ("axis", "axis"),
    ("jioblackrock", "jioblackrock"),
    ("jio blackrock", "jioblackrock"),
    ("capitalmind", "capitalmind"),
    ("templeton india", "franklin"),
    ("templeton", "franklin"),
    ("mahindramanulife", "mahindra manulife"),
    ("carnelian", "carnelian"),
    ("choice", "choice"),
    ("angel one", "angel one"),
    ("ask", "ask"),
]


def extract_amc(name: str) -> str:
    """Extracts canonical AMC identifier from fund name."""
    low = name.lower()
    for pat, canonical in AMC_PATTERNS:
        if re.search(r"\b" + re.escape(pat) + r"\b", low):
            return canonical
    return "unknown"


def clean_fund_tokens(name: str) -> str:
    """Normalizes fund name for tokenized similarity matching."""
    s = name.lower().rstrip("#").strip()
    s = re.sub(r"\(.*?\)", "", s)
    s = re.sub(r" - direct.*| direct.*| growth.*", "", s)
    s = s.replace("midcap", "mid cap").replace("flexicap", "flexi cap")
    s = s.replace("largecap", "large cap").replace("multicap", "multi cap")
    s = s.replace("smallcap", "small cap")
    s = s.replace("multi-asset", "multi asset")
    s = re.sub(r"\badvtg\b", "advantage", s)
    s = re.sub(r"\bagrssv\b", "aggressive", s)
    s = re.sub(r"\bdyn\b", "dynamic", s)
    s = re.sub(r"\beqt\b", "equity", s)
    s = re.sub(r"\bincm\b", "income", s)
    s = re.sub(r"\barbtg\b", "arbitrage", s)
    s = re.sub(r"\bretrmnt\b", "retirement", s)
    s = s.replace("balanced advantage", "dynamic asset allocation")
    for pat, canonical in AMC_PATTERNS:
        s = re.sub(r"\b" + re.escape(pat) + r"\b", canonical, s)
    s = s.replace("&", "and")
    s = s.replace("-", " ")
    s = re.sub(r"\bfund\b|\bscheme\b|\bplan\b", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _resolve_default_vr_pdf_path(repo_root: str) -> Optional[str]:
    """Resolves the most recent Value Research Mutual Fund Insight PDF in reference/."""
    preferred = [
        os.path.join(repo_root, "reference", "mutual-fund-insight - Jan 2027.pdf"),
        os.path.join(repo_root, "reference", "Mutual Fund Insight Nov 2026.pdf"),
        os.path.join(repo_root, "reference", "mutual-fund-insight - May 2026.pdf"),
    ]
    for path in preferred:
        if os.path.exists(path):
            return path

    mfi_candidates = sorted(
        [
            p for p in glob.glob(os.path.join(repo_root, "reference", "*.pdf"))
            if "insight" in os.path.basename(p).lower()
        ],
        key=os.path.getmtime,
        reverse=True,
    )
    if mfi_candidates:
        return mfi_candidates[0]

    candidates = sorted(
        glob.glob(os.path.join(repo_root, "reference", "*.pdf")),
        key=os.path.getmtime,
        reverse=True,
    )
    return candidates[0] if candidates else None


def _resolve_vr_scoreboard_range(pdf_path: str) -> Tuple[int, int, str]:
    """Determines (start_page, end_page, pdftotext_mode) for a Value Research MFI PDF."""
    base = os.path.basename(pdf_path).lower()
    if "may 2026" in base:
        return (87, 111, "-layout")
    if "nov 2026" in base:
        return (104, 128, "-raw")
    if "jan 2027" in base:
        return (71, 95, "-raw")

    # Auto-detect scoreboard table pages for future issues
    try:
        info = subprocess.check_output(["pdfinfo", pdf_path]).decode("utf-8", errors="replace")
        m_pages = re.search(r"Pages:\s+(\d+)", info)
        total_pages = int(m_pages.group(1)) if m_pages else 140
        cat_pages = []
        for p in range(50, total_pages + 1):
            out = subprocess.check_output(["pdftotext", "-raw", "-f", str(p), "-l", str(p), pdf_path, "-"]).decode("utf-8", errors="replace")
            if "SCOREBOARD Index" in out:
                break
            if re.search(r"(?:Equity|Debt|Hybrid|Commodities):\s*[A-Za-z]", out):
                cat_pages.append(p)
        if cat_pages:
            return (cat_pages[0], cat_pages[-1], "-raw")
    except Exception:
        pass

    return (71, 95, "-raw")


def parse_value_research_pdf_scoreboard(
    pdf_path: Optional[str] = None,
    cache_path: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Parses official Value Research Fund Ratings & Metrics from the reference PDF.
    Uses mutual-fund-insight - Jan 2027.pdf (pages 71-95) with pdftotext -raw
    so diagonal watermarks never split fund rows. Falls back to Nov/May 2026 PDFs if absent.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if pdf_path is None:
        pdf_path = _resolve_default_vr_pdf_path(repo_root)

    if not pdf_path or not os.path.exists(pdf_path):
        print(f"[Warning] Value Research reference PDF not found at {pdf_path}")
        return []

    if cache_path is None:
        cache_path = os.path.join(repo_root, "data", "valueresearch_pdf_ratings.json")

    start_page, end_page, pdftotext_mode = _resolve_vr_scoreboard_range(pdf_path)

    print(f"[Value Research PDF] Extracting Scoreboard ratings from: {os.path.basename(pdf_path)} (Pages {start_page}-{end_page})...")
    parsed_funds: List[Dict[str, Any]] = []
    current_category = None

    for page in range(start_page, end_page + 1):
        try:
            cmd = ["pdftotext", pdftotext_mode, "-f", str(page), "-l", str(page), pdf_path, "-"]
            out = subprocess.check_output(cmd).decode("utf-8", errors="replace")
        except Exception as e:
            print(f"[Warning] Failed to parse page {page} with pdftotext: {e}")
            continue

        for raw_line in out.splitlines():
            line = raw_line.strip()
            if not line or "https://telegram.me" in line or "Subscription copy" in line or "Mutual Fund Insight" in line:
                continue

            # Detect category header e.g. 'Equity: Large Cap', 'Hybrid: Aggressive Hybrid', etc.
            m_cat = re.search(r"(?:Equity|Debt|Hybrid|Commodities):\s*([A-Za-z0-9 &\'\.-]+?)(?:\s+[-0-9]|$)", line)
            if m_cat:
                c_name = m_cat.group(1).strip()
                if len(c_name) > 2 and not c_name.startswith("Funds"):
                    current_category = c_name
                if pdftotext_mode == "-raw":
                    continue

            # Detect fund line starting with serial number
            if pdftotext_mode == "-raw":
                m_fund = re.match(r"^(\d+)\s+([A-Za-z0-9 &\'\.\(\)\+#-]+?)\s+(-?\d+\.\d+|-)\s+", line)
            else:
                m_fund = re.match(r"^\s*(\d+)\s+([A-Za-z0-9 &\'\.-]+?)\s{2,}", raw_line)

            if not m_fund:
                continue

            s_no = int(m_fund.group(1))
            raw_name = m_fund.group(2).strip().rstrip("#").strip()

            # Skip header repeats or page footers
            if "Mutual Fund Insight" in raw_name or raw_name in ["Fund Name", "Equity", "Debt", "Hybrid", "Commodities"]:
                continue

            # In Value Research PDFs, star symbols are rendered as byte \x90 (char 144)
            stars = line.count("\x90")
            is_nr = bool(re.search(r"\bNR\b", line))
            # Rating: 1 to 5 stars, or 0 for NR (Not Rated / insufficient history)
            rating = stars if stars > 0 else (0 if is_nr else None)

            # Risk Grade: Low, -Avg (Below Avg), Avg, +Avg (Above Avg), High
            rg_m = re.search(r"\s(Low|-Avg|Avg|\+Avg|High)\s", line)
            risk_grade = rg_m.group(1) if rg_m else None
            # Standardize label
            risk_grade_label = {
                "Low": "Low",
                "-Avg": "Below Average",
                "Avg": "Average",
                "+Avg": "Above Average",
                "High": "High"
            }.get(risk_grade, risk_grade)

            # 3-Year Average Monthly Rating at the end of the line (e.g. 4.4, 5.0)
            avg_m = re.search(r"([0-9]+\.[0-9]+)\s*$", line)
            avg_rating = float(avg_m.group(1)) if avg_m else None

            # Expense ratio and AUM right before rating/NR
            exp_aum_m = re.search(r"\s([0-9]+\.[0-9]{2}|-)\s+([0-9,]+)\s+(?:[\x90]+|NR)", line)
            if not exp_aum_m:
                exp_aum_m = re.search(r"\s([0-9]+\.[0-9]{2})\s+([0-9,]+)\s+", line)
            expense_ratio = float(exp_aum_m.group(1)) if (exp_aum_m and exp_aum_m.group(1) != "-") else None
            assets_cr = float(exp_aum_m.group(2).replace(",", "")) if exp_aum_m else None

            fund_entry = {
                "s_no": s_no,
                "name": raw_name,
                "clean_name": clean_fund_tokens(raw_name),
                "amc": extract_amc(raw_name),
                "category": current_category,
                "rating": rating,
                "stars": stars,
                "is_nr": is_nr,
                "risk_grade": risk_grade_label,
                "risk_grade_code": risk_grade,
                "avg_rating": avg_rating,
                "expense_ratio": expense_ratio,
                "assets_cr": assets_cr,
                "page": page,
            }
            parsed_funds.append(fund_entry)

    # Save to JSON cache for rapid loading
    try:
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump({
                "source_pdf": os.path.basename(pdf_path),
                "total_funds": len(parsed_funds),
                "funds": parsed_funds
            }, f, indent=2)
        print(f"[Value Research PDF] Successfully parsed {len(parsed_funds)} funds; cached to {cache_path}.")
    except Exception as e:
        print(f"[Warning] Failed to save JSON cache: {e}")

    return parsed_funds


def get_or_load_vr_pdf_ratings(
    pdf_path: Optional[str] = None,
    cache_path: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Loads Value Research Scoreboard ratings from cache or extracts them from reference PDF.
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if cache_path is None:
        cache_path = os.path.join(repo_root, "data", "valueresearch_pdf_ratings.json")

    if pdf_path is None:
        pdf_path = _resolve_default_vr_pdf_path(repo_root)

    # If cache exists, is newer than PDF, and matches the target PDF filename, load from cache
    if pdf_path and os.path.exists(cache_path) and os.path.exists(pdf_path):
        if os.path.getmtime(cache_path) >= os.path.getmtime(pdf_path):
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    funds = data.get("funds", [])
                    if funds and data.get("source_pdf") == os.path.basename(pdf_path):
                        return funds
            except Exception:
                pass

    return parse_value_research_pdf_scoreboard(pdf_path=pdf_path, cache_path=cache_path)


def match_scheme_to_vr_pdf(
    scheme_name: str,
    category: str,
    pdf_funds: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """
    Matches an AMFI/database mutual fund scheme to its official Value Research Scoreboard record.
    Uses AMC strict verification and category token scoring.
    """
    if not pdf_funds:
        return None

    db_amc = extract_amc(scheme_name)
    candidates = [p for p in pdf_funds if p.get("amc") == db_amc]
    if not candidates:
        return None

    db_clean = clean_fund_tokens(scheme_name)
    db_words = set(db_clean.split())

    best_match = None
    best_score = 0.0

    # Category alignment preferences (VR terminology vs AMFI category)
    cat_aliases = {
        "Large Cap": ["Large Cap"],
        "Mid Cap": ["Mid Cap"],
        "Small Cap": ["Small Cap"],
        "Flexi Cap": ["Flexi Cap"],
        "Multi Cap": ["Multi Cap"],
        "Large & Mid Cap": ["Large & MidCap", "Large & Mid Cap"],
        "ELSS": ["ELSS"],
        "Focused Fund": ["Focused", "Flexi Cap"],
        "Value & Contra": ["Value Oriented"],
        "Dividend Yield": ["Thematic-Dividend Yield", "Thematic"],
        "Aggressive Hybrid": ["Aggressive Hybrid"],
        "Balanced Hybrid": ["Balanced Hybrid", "Aggressive Hybrid"],
        "Conservative Hybrid": ["Conservative Hybrid", "Income plus Arbitrage"],
        "Dynamic Asset Allocation": ["Dynamic Asset Allocation"],
        "Multi Asset Allocation": ["Multi Asset Allocation"],
        "Equity Savings": ["Equity Savings"],
        "Arbitrage": ["Arbitrage", "Income plus Arbitrage"],
    }
    preferred_vr_cats = cat_aliases.get(category, [category])
    candidates = [c for c in candidates if c.get("category") in preferred_vr_cats]
    if not candidates:
        return None

    for cand in candidates:
        cand_clean = cand.get("clean_name", "")
        cand_words = set(cand_clean.split())
        inter = db_words.intersection(cand_words)
        if not inter:
            continue

        score = len(inter) / max(len(db_words), len(cand_words))
        score += 0.25  # Category matched preferred_vr_cats

        if score > best_score:
            best_score = score
            best_match = cand

    if best_match and best_score >= 0.40:
        return best_match

    return None


CRISIL_CAT_ALIASES = {
    "Large Cap": ["Large Cap Fund"],
    "Mid Cap": ["Mid Cap Fund"],
    "Small Cap": ["Small Cap Fund"],
    "Flexi Cap": ["Flexi Cap Fund"],
    "Multi Cap": ["Multi Cap Fund"],
    "Large & Mid Cap": ["Large and Mid Cap Fund", "Large & Mid Cap Fund"],
    "ELSS": ["ELSS"],
    "Focused Fund": ["Focused Fund"],
    "Value & Contra": ["Value/Contra Fund", "Value Fund", "Contra Fund"],
    "Dividend Yield": ["Dividend Yield Fund", "Thematic-Dividend Yield"],
    "Aggressive Hybrid": ["Aggressive Hybrid Fund"],
    "Balanced Hybrid": ["Balanced Hybrid Fund"],
    "Conservative Hybrid": ["Conservative Hybrid Fund"],
    "Dynamic Asset Allocation": ["Dynamic Asset Allocation Fund", "Balanced Advantage Fund"],
    "Multi Asset Allocation": ["Multi Asset Allocation Fund"],
    "Equity Savings": ["Equity Savings Fund"],
    "Arbitrage": ["Arbitrage Fund"],
}


def match_scheme_to_crisil(
    scheme_name: str,
    category: str,
    crisil_funds: List[Dict[str, Any]]
) -> Optional[Dict[str, Any]]:
    """
    Matches an AMFI/database mutual fund scheme to its official CRISIL Mutual Fund Ranking record.
    Uses strict SEBI category alignment, AMC verification, and distinguishing non-AMC token overlap.
    """
    if not crisil_funds:
        return None

    db_amc = extract_amc(scheme_name)
    if db_amc == "unknown":
        return None

    preferred_cats = CRISIL_CAT_ALIASES.get(category, [category])
    candidates = []
    for f in crisil_funds:
        if f.get("categoryName") not in preferred_cats:
            continue
        c_amc = extract_amc((f.get("fundName") or "") + " " + (f.get("displayName") or ""))
        if db_amc == c_amc:
            candidates.append(f)

    if not candidates:
        return None

    amc_words = set(db_amc.split())
    db_clean = clean_fund_tokens(scheme_name)
    db_words = set(db_clean.split())
    db_non_amc = db_words - amc_words

    best_match = None
    best_score = 0.0

    for cand in candidates:
        c_name = cand.get("displayName") or cand.get("schemeName") or ""
        cand_clean = clean_fund_tokens(c_name)
        cand_words = set(cand_clean.split())
        cand_non_amc = cand_words - amc_words

        # Require overlap on non-AMC distinguishing tokens (prevents e.g. 'ICICI Pru Contra' -> 'ICICI Pru Value')
        if db_non_amc and cand_non_amc:
            if not db_non_amc.intersection(cand_non_amc):
                continue
        elif db_non_amc != cand_non_amc:
            continue

        inter = db_words.intersection(cand_words)
        if not inter:
            continue

        score = len(inter) / max(len(db_words), len(cand_words))
        score += 0.25  # Category matched preferred_cats

        if score > best_score:
            best_score = score
            best_match = cand

    if best_match and best_score >= 0.40:
        raw_rank = best_match.get("crisilCprRanking")
        formatted_rank = f"Rank {raw_rank}" if raw_rank else None
        return {
            "crisil_rank": formatted_rank,
            "raw_rank": raw_rank,
            "cpr_date": best_match.get("cprDate"),
            "display_name": best_match.get("displayName"),
            "fund_name": best_match.get("fundName"),
            "crisil_category": best_match.get("categoryName"),
            "index_name": best_match.get("indexName"),
        }

    return None


