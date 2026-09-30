from __future__ import annotations

import re

from dataclasses import dataclass


@dataclass(frozen=True)
class RegulatoryScope:
    key: str
    label: str
    allowed_code_prefixes: list[str]
    allowed_hierarchy_terms: list[str]
    excluded_hierarchy_terms: list[str]


def detect_regulatory_scope(question: str) -> RegulatoryScope | None:
    q = question.lower()

    # --- Part-IS Information Security ---
    if re.search(r"\bpart[-\s]?is[-.\s]?d[-.\s]?or\b|\bis\.d\.or\b", q):
        return RegulatoryScope(
            key="part_is_d_or",
            label="Part-IS.D.OR",
            allowed_code_prefixes=["IS.D.OR."],
            allowed_hierarchy_terms=["Part-IS.D.OR", "IS.D.OR"],
            excluded_hierarchy_terms=["Part-IS.I.OR", "IS.I.OR"],
        )

    if re.search(r"\bpart[-\s]?is[-.\s]?i[-.\s]?or\b|\bis\.i\.or\b", q):
        return RegulatoryScope(
            key="part_is_i_or",
            label="Part-IS.I.OR",
            allowed_code_prefixes=["IS.I.OR."],
            allowed_hierarchy_terms=["Part-IS.I.OR", "IS.I.OR"],
            excluded_hierarchy_terms=["Part-IS.D.OR", "IS.D.OR"],
        )

    if re.search(r"\bpart-?adr[-.]?or\b|\badr[-.]?or\b", q):
        return RegulatoryScope(
            key="part_adr_or",
            label="Part-ADR.OR",
            allowed_code_prefixes=[
                "ADR.OR.",
            ],
            allowed_hierarchy_terms=[
                "Part-ADR.OR",
                "Annex III (Part-ADR.OR)",
                "ADR.OR",
            ],
            excluded_hierarchy_terms=[
                "Part-ADR.OPS",
                "Part-ADR.AR",
            ],
        )

    if re.search(r"\bpart-?adr[-.]?ops\b|\badr[-.]?ops\b", q):
        return RegulatoryScope(
            key="part_adr_ops",
            label="Part-ADR.OPS",
            allowed_code_prefixes=[
                "ADR.OPS.",
            ],
            allowed_hierarchy_terms=[
                "Part-ADR.OPS",
                "Annex IV (Part-ADR.OPS)",
                "ADR.OPS",
            ],
            excluded_hierarchy_terms=[
                "Part-ADR.OR",
                "Part-ADR.AR",
            ],
        )

    if re.search(r"\bpart-?ml\b|\bpartml\b|\bannex\s+vb\b|\banexo\s+vb\b", q):
        return RegulatoryScope(
            key="part_ml",
            label="Part-ML",
            allowed_code_prefixes=[
                "ML.A.",
                "ML.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex Vb (Part-ML)",
                "Part-ML",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-145",
                "Part-147",
                "Annex I (Part-M)",
            ],
        )

    if re.search(r"\bpart-?m\b|\bpartm\b", q) or (
        re.search(r"\bannex\s+i\b|\banexo\s+i\b", q)
        and not re.search(r"\bpart-?(is|med|cat|oro|spa|ncc|nco|spo|fcl|cc|ora|dto|adr|aro|145|147|66|camo|cao|t)\b", q)
    ):
        return RegulatoryScope(
            key="part_m",
            label="Part-M",
            allowed_code_prefixes=[
                "M.A.",
                "M.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex I (Part-M)",
                "Part-M",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-145",
                "Part-147",
                "Part-ML",
            ],
        )

    if re.search(r"\bpart-?camo\b|\bpartcamo\b|\bcamo\b|\bannex\s+vc\b|\banexo\s+vc\b", q):
        return RegulatoryScope(
            key="part_camo",
            label="Part-CAMO",
            allowed_code_prefixes=[
                "CAMO.A.",
                "CAMO.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex Vc (Part-CAMO)",
                "Part-CAMO",
            ],
            excluded_hierarchy_terms=[
                "Part-145",
                "Part-147",
                "Part-ML",
                "Annex I (Part-M)",
            ],
        )

    if re.search(r"\bpart-?145\b|\b145\b", q) or (
        re.search(r"\bannex\s+ii\b|\banexo\s+ii\b", q)
        and not re.search(r"\bpart-?(is|med|cat|oro|spa|ncc|nco|spo|fcl|cc|ora|dto|adr|aro|m|ml|147|66|camo|cao|t)\b", q)
    ):
        return RegulatoryScope(
            key="part_145",
            label="Part-145",
            allowed_code_prefixes=[
                "145.A.",
                "145.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex II (Part-145)",
                "Part-145",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-147",
                "Part-ML",
                "Annex I (Part-M)",
            ],
        )

    if re.search(r"\bpart-?147\b|\b147\b", q) or (
        re.search(r"\bannex\s+iv\b|\banexo\s+iv\b", q)
        and not re.search(r"\bpart-?(is|med|cat|oro|spa|ncc|nco|spo|fcl|cc|ora|dto|adr|aro|m|ml|145|66|camo|cao|t)\b", q)
    ):
        return RegulatoryScope(
            key="part_147",
            label="Part-147",
            allowed_code_prefixes=[
                "147.A.",
                "147.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex IV (Part-147)",
                "Part-147",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-145",
                "Part-ML",
                "Annex I (Part-M)",
            ],
        )

    if re.search(r"\bpart-?66\b|\b66\.a\b|\b66\.b\b", q) or (
        re.search(r"\bannex\s+iii\b|\banexo\s+iii\b", q)
        and not re.search(r"\bpart-?(is|med|cat|oro|spa|ncc|nco|spo|fcl|cc|ora|dto|adr|aro|m|ml|145|147|camo|cao|t)\b", q)
    ):
        return RegulatoryScope(
            key="part_66",
            label="Part-66",
            allowed_code_prefixes=[
                "66.A.",
                "66.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex III (Part-66)",
                "Part-66",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-145",
                "Part-147",
                "Part-ML",
                "Annex I (Part-M)",
            ],
        )

    if re.search(r"\bpart-?cao\b|\bpartcao\b|\bcao\.a\b|\bcao\.b\b|\bannex\s+vd\b|\banexo\s+vd\b", q):
        return RegulatoryScope(
            key="part_cao",
            label="Part-CAO",
            allowed_code_prefixes=[
                "CAO.A.",
                "CAO.B.",
            ],
            allowed_hierarchy_terms=[
                "Annex Vd (Part-CAO)",
                "Part-CAO",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-145",
                "Part-147",
                "Part-ML",
                "Annex I (Part-M)",
            ],
        )

    if re.search(r"\bpart-?t\b|\bt\.a\b|\bt\.b\b|\bannex\s+va\b|\banexo\s+va\b", q):
        return RegulatoryScope(
            key="part_t",
            label="Part-T",
            allowed_code_prefixes=[
                "T.A.",
                "T.B.",
                "T.1",
                "T.2",
            ],
            allowed_hierarchy_terms=[
                "Annex Va (Part-T)",
                "Part-T",
            ],
            excluded_hierarchy_terms=[
                "Part-CAMO",
                "Part-145",
                "Part-147",
                "Part-ML",
                "Annex I (Part-M)",
            ],
        )

    # --- Aircrew (Regulation 1178/2011) Scopes ---
    if re.search(r"\bpart-?fcl\b|\bfcl\b", q):
        return RegulatoryScope(
            key="part_fcl",
            label="Part-FCL",
            allowed_code_prefixes=[
                "FCL.",
            ],
            allowed_hierarchy_terms=[
                "Part-FCL",
                "Annex I (Part-FCL)",
            ],
            excluded_hierarchy_terms=[
                "Part-MED",
                "Part-CC",
                "Part-ORA",
                "Part-DTO",
            ],
        )

    if re.search(r"\bpart-?med\b|\bmed\b", q):
        return RegulatoryScope(
            key="part_med",
            label="Part-MED",
            allowed_code_prefixes=[
                "MED.",
            ],
            allowed_hierarchy_terms=[
                "Part-MED",
                "Annex IV (Part-MED)",
            ],
            excluded_hierarchy_terms=[
                "Part-FCL",
                "Part-CC",
                "Part-ORA",
                "Part-DTO",
            ],
        )

    if re.search(r"\bpart-?cc\b", q):
        return RegulatoryScope(
            key="part_cc",
            label="Part-CC",
            allowed_code_prefixes=[
                "CC.",
            ],
            allowed_hierarchy_terms=[
                "Part-CC",
                "Annex V (Part-CC)",
            ],
            excluded_hierarchy_terms=[
                "Part-FCL",
                "Part-MED",
                "Part-ORA",
                "Part-DTO",
            ],
        )

    if re.search(r"\bpart-?ora\b|\bora\b", q):
        return RegulatoryScope(
            key="part_ora",
            label="Part-ORA",
            allowed_code_prefixes=[
                "ORA.",
            ],
            allowed_hierarchy_terms=[
                "Part-ORA",
                "Annex VII (Part-ORA)",
            ],
            excluded_hierarchy_terms=[
                "Part-FCL",
                "Part-MED",
                "Part-CC",
                "Part-DTO",
            ],
        )

    if re.search(r"\bpart-?dto\b|\bdto\b", q):
        return RegulatoryScope(
            key="part_dto",
            label="Part-DTO",
            allowed_code_prefixes=[
                "DTO.",
            ],
            allowed_hierarchy_terms=[
                "Part-DTO",
                "Annex VIII (Part-DTO)",
            ],
            excluded_hierarchy_terms=[
                "Part-FCL",
                "Part-MED",
                "Part-CC",
                "Part-ORA",
            ],
        )

    # --- Air Operations (Regulation 965/2012) Scopes ---
    if re.search(r"\bpart-?aro\b|\baro\b", q):
        return RegulatoryScope(
            key="part_aro",
            label="Part-ARO",
            allowed_code_prefixes=[
                "ARO.",
            ],
            allowed_hierarchy_terms=[
                "Part-ARO",
                "Annex II (Part-ARO)",
            ],
            excluded_hierarchy_terms=[
                "Part-ORO",
                "Part-CAT",
                "Part-SPA",
                "Part-NCC",
                "Part-NCO",
                "Part-SPO",
            ],
        )

    if re.search(r"\bpart-?oro\b|\boro\b", q):
        return RegulatoryScope(
            key="part_oro",
            label="Part-ORO",
            allowed_code_prefixes=[
                "ORO.",
            ],
            allowed_hierarchy_terms=[
                "Part-ORO",
                "Annex III (Part-ORO)",
            ],
            excluded_hierarchy_terms=[
                "Part-ARO",
                "Part-CAT",
                "Part-SPA",
                "Part-NCC",
                "Part-NCO",
                "Part-SPO",
            ],
        )

    if re.search(r"\bpart-?cat\b|\bcat\b", q):
        return RegulatoryScope(
            key="part_cat",
            label="Part-CAT",
            allowed_code_prefixes=[
                "CAT.",
            ],
            allowed_hierarchy_terms=[
                "Part-CAT",
                "Annex IV (Part-CAT)",
            ],
            excluded_hierarchy_terms=[
                "Part-ARO",
                "Part-ORO",
                "Part-SPA",
                "Part-NCC",
                "Part-NCO",
                "Part-SPO",
            ],
        )

    if re.search(r"\bpart-?spa\b|\bspa\b", q):
        return RegulatoryScope(
            key="part_spa",
            label="Part-SPA",
            allowed_code_prefixes=[
                "SPA.",
            ],
            allowed_hierarchy_terms=[
                "Part-SPA",
                "Annex V (Part-SPA)",
            ],
            excluded_hierarchy_terms=[
                "Part-ARO",
                "Part-ORO",
                "Part-CAT",
                "Part-NCC",
                "Part-NCO",
                "Part-SPO",
            ],
        )

    if re.search(r"\bpart-?ncc\b|\bncc\b", q):
        return RegulatoryScope(
            key="part_ncc",
            label="Part-NCC",
            allowed_code_prefixes=[
                "NCC.",
            ],
            allowed_hierarchy_terms=[
                "Part-NCC",
                "Annex VI (Part-NCC)",
            ],
            excluded_hierarchy_terms=[
                "Part-ARO",
                "Part-ORO",
                "Part-CAT",
                "Part-SPA",
                "Part-NCO",
                "Part-SPO",
            ],
        )

    if re.search(r"\bpart-?nco\b|\bnco\b", q):
        return RegulatoryScope(
            key="part_nco",
            label="Part-NCO",
            allowed_code_prefixes=[
                "NCO.",
            ],
            allowed_hierarchy_terms=[
                "Part-NCO",
                "Annex VII (Part-NCO)",
            ],
            excluded_hierarchy_terms=[
                "Part-ARO",
                "Part-ORO",
                "Part-CAT",
                "Part-SPA",
                "Part-NCC",
                "Part-SPO",
            ],
        )

    if re.search(r"\bpart-?spo\b|\bspo\b", q):
        return RegulatoryScope(
            key="part_spo",
            label="Part-SPO",
            allowed_code_prefixes=[
                "SPO.",
            ],
            allowed_hierarchy_terms=[
                "Part-SPO",
                "Annex VIII (Part-SPO)",
            ],
            excluded_hierarchy_terms=[
                "Part-ARO",
                "Part-ORO",
                "Part-CAT",
                "Part-SPA",
                "Part-NCC",
                "Part-NCO",
            ],
        )

    return None


def normalise_scope_code(code: str) -> str:
    """
    Converts supporting material codes such as:
    - AMC M.A.712(b)
    - AMC1 ML.A.302(c)(9)
    - GM 145.A.30(e)

    into their underlying regulatory code:
    - M.A.712(b)
    - ML.A.302(c)(9)
    - 145.A.30(e)

    This allows scope matching to treat AMC/GM under M.A. as Part-M,
    AMC/GM under 145.A. as Part-145, etc.
    """

    cleaned = code.strip()

    cleaned = re.sub(
        r"^(AMC|GM)\d*\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    return cleaned


def record_matches_scope(record: dict, scope: RegulatoryScope) -> bool:
    metadata = record.get("metadata") or {}

    code = (
        record.get("code")
        or metadata.get("code")
        or ""
    )

    title = (
        record.get("title")
        or metadata.get("title")
        or ""
    )

    hierarchy = (
        record.get("hierarchy")
        or metadata.get("hierarchy")
        or ""
    )

    normalised_code = normalise_scope_code(code)

    text = f"{code} {normalised_code} {title} {hierarchy}".lower()

    has_allowed_code = any(
        code.startswith(prefix) or normalised_code.startswith(prefix)
        for prefix in scope.allowed_code_prefixes
    )

    has_allowed_hierarchy = any(
        term.lower() in text
        for term in scope.allowed_hierarchy_terms
    )

    has_excluded_hierarchy = any(
        term.lower() in text
        for term in scope.excluded_hierarchy_terms
    )

    if has_excluded_hierarchy:
        return False

    return has_allowed_code or has_allowed_hierarchy

def apply_scope_filter(
    records: list[dict],
    scope: RegulatoryScope | None,
    min_records: int = 1,
) -> list[dict]:
    """
    Filter records to the regulatory scope explicitly requested by the user.

    If no scope is detected, records are returned unchanged.

    If a scope is detected but filtering would remove all results, the original
    records are returned. This prevents total retrieval failure, but the caller
    should expose scope metadata so the answer can state limitations.
    """

    if scope is None:
        return records

    scoped_records = [
        record
        for record in records
        if record_matches_scope(record, scope)
    ]

    if len(scoped_records) >= min_records:
        return scoped_records

    return records


def annotate_scope_metadata(
    result: dict,
    scope: RegulatoryScope | None,
    original_count: int,
    filtered_count: int,
) -> dict:
    if scope is None:
        return result

    retrieval_info = result.get("retrieval_info") or {}

    retrieval_info["scope_detected"] = scope.key
    retrieval_info["scope_label"] = scope.label
    retrieval_info["scope_original_source_count"] = original_count
    retrieval_info["scope_filtered_source_count"] = filtered_count
    retrieval_info["scope_filter_applied"] = filtered_count < original_count

    result["retrieval_info"] = retrieval_info
    result["scope"] = {
        "key": scope.key,
        "label": scope.label,
    }

    return result


def detect_target_collections(question: str) -> list[str]:
    """
    Detects which regulation collection(s) a question is targeting.

    Returns a sorted list of collection registry keys
    (e.g. ["1321"], ["376"], ["1178", "965"]).

    Returns an empty list if no specific regulation is detected.
    """
    q = question.lower()
    targets: set[str] = set()

    # --- 1321: Continuing Airworthiness ---
    part_keywords_1321 = r"\bpart-?(m|ml|camo|145|147|66|cao|t)\b|\bpart(camo|cao)\b"
    code_prefixes_1321 = r"\b(m|ml|camo|145|147|66|cao|t)\.(a|b)\b"
    general_keywords_1321 = [
        "1321", "easa 1321",
        "continuing airworthiness",
        "camo",
        "airworthiness management organisation", "airworthiness management organization",
        "aircraft owner", "owner of the aircraft", "lessee", "leasing contract",
        "pre-flight", "preflight",
        "accountable manager",
        "certifying staff", "maintenance personnel",
        "maintenance organisation", "maintenance organization", "exposition",
        "airworthiness review", "form 15",
        "pilot-owner",
        "maintenance programme", "minimum inspection programme",
        "maintenance release", "release to service",
        "training organisation", "training organization",
        "licence categories", "license categories",
        "de-icing", "deicing", "anti-icing",
    ]
    
    if (re.search(part_keywords_1321, q) or 
        re.search(code_prefixes_1321, q) or 
        any(term in q for term in general_keywords_1321) or 
        re.search(r"\b(arc|amp|mip|crs)\b", q)):
        targets.add("1321")

    # --- 376: Occurrence Reporting ---
    if any(term in q for term in [
        "376", "376/2014", "regulation 376",
        "mandatory reporting", "voluntary reporting",
        "just culture",
    ]):
        targets.add("376")

    # --- 1178: Aircrew ---
    part_keywords_1178 = r"\bpart-?(fcl|med|cc|ora|dto)\b"
    general_keywords_1178 = [
        "1178", "easa 1178",
        "flight crew licens",
        "medical certificate", "class 1 medical", "class 2 medical",
        "cabin crew",
    ]
    if (re.search(part_keywords_1178, q) or 
        any(term in q for term in general_keywords_1178) or 
        re.search(r"\b(atpl|cpl|ppl|lapl|fcl|med|ora|dto)\b", q)):
        targets.add("1178")

    # --- 965: Air Operations ---
    part_keywords_965 = r"\bpart-?(cat|oro|spa|ncc|nco|aro)\b"
    general_keywords_965 = [
        "965", "easa 965",
        "commercial air transport",
        "flight duty",
        "fuel planning",
        "de-icing", "deicing", "anti-icing", "hold-over time", "holdover time", "holdover", "clean aircraft",
    ]
    if (re.search(part_keywords_965, q) or 
        any(term in q for term in general_keywords_965) or 
        re.search(r"\b(fdp|cat|oro|spa|ncc|nco|aro)\b", q)):
        targets.add("965")

    # --- 139: Aerodromes ---
    part_keywords_139 = r"\bpart-?adr\b|\bpart-?adr-?(or|ops)\b"
    general_keywords_139 = [
        "139", "easa 139", "aerodrome", "aeródrom",
        "runway", "pista", "taxiway", "apron", "airport",
        "de-icing", "deicing", "anti-icing", "snow clearance", "winter operations",
    ]
    if (re.search(part_keywords_139, q) or 
        any(term in q for term in general_keywords_139) or 
        re.search(r"\b(adr|adr\.or|adr\.ops)\b", q)):
        targets.add("139")

    # --- Part-IS: Information Security ---
    part_keywords_part_is = r"\bpart[-\s]?is(?:[-.\s]?(?:d|i)[-.\s]?or)?\b|\bis\.(?:d|i)\.or\b"
    general_keywords_part_is = [
        "1645", "2022/1645", "easa 1645",
        "203", "2023/203", "easa 203",
        "information security", "information security management system",
        "information security risk assessment", "information security incident",
        "isms", "ismm", "cyber security", "cybersecurity",
    ]
    if re.search(part_keywords_part_is, q) or any(term in q for term in general_keywords_part_is):
        targets.add("part_is")

    # "mandatory reporting" also belongs to Regulation 376 routing. When the
    # question explicitly targets Part-IS, keep 376 only if it is independently
    # referenced; Part-IS has its own internal and external reporting schemes.
    explicit_376_terms = ["376", "regulation 376", "just culture", "occurrence reporting"]
    if "part_is" in targets and not any(term in q for term in explicit_376_terms):
        targets.discard("376")

    # --- 1139: Basic Regulation ---
    if any(term in q for term in [
        "1139", "easa 1139", "basic regulation",
        "essential requirements", "safety objectives",
    ]):
        targets.add("1139")

    return sorted(targets)


def normalize_regulatory_code(code: str) -> str:
    code = code.strip()
    code = re.sub(r"\s+", " ", code)

    if code.lower().startswith("article"):
        parts = code.split()
        if len(parts) >= 2:
            return f"Article {parts[1]}"

    if code.lower().startswith("appendix"):
        parts = code.split()
        if len(parts) >= 2:
            return f"Appendix {parts[1].upper()}"

    # Handle AMC / GM normalization
    # Match something like "AMC 1 to CAMO.A.160", "AMC1 CAMO.A.160", "AMC CAMO.A.160"
    amc_gm_match = re.match(
        r"^(amc|gm)\s*(\d*)(?:\s+(?:to|ao|do|da|de|for))?\s+(.*)$",
        code,
        flags=re.IGNORECASE,
    )
    if amc_gm_match:
        type_prefix = amc_gm_match.group(1).upper()
        num = amc_gm_match.group(2)
        core = amc_gm_match.group(3).strip()
        
        normalized_core = normalize_regulatory_code(core)
        
        if num:
            return f"{type_prefix}{num} {normalized_core}"
        else:
            return f"{type_prefix} {normalized_core}"

    base = re.sub(r"(\([a-zA-Z0-9]+\))*$", "", code)
    suffix = code[len(base):]

    return base.upper() + suffix.lower()


SCOPE_QUERY_TERMS = [
    "scope",
    "applicability",
    "application",
    "applies to",
    "applicable to",
    "ámbito",
    "ambito",
    "aplicabilidade",
    "aplica-se",
]

PART_SCOPE_CODE_MAP = {
    # EASA 1321 / Continuing Airworthiness
    "part-m": "M.A.101",
    "part m": "M.A.101",
    "partm": "M.A.101",
    "m.a.": "M.A.101",
    "m.b.": "M.A.101",

    "part-ml": "ML.A.101",
    "part ml": "ML.A.101",
    "partml": "ML.A.101",
    "ml.a.": "ML.A.101",

    "part-145": "145.A.10",
    "part 145": "145.A.10",
    "145.a.": "145.A.10",
    "145.b.": "145.A.10",

    "part-camo": "CAMO.A.005",
    "part camo": "CAMO.A.005",
    "camo.a.": "CAMO.A.005",
    "camo.b.": "CAMO.A.005",

    "part-cao": "CAO.A.005",
    "part cao": "CAO.A.005",
    "cao.a.": "CAO.A.005",
    "cao.b.": "CAO.A.005",

    "part-147": "147.A.05",
    "part 147": "147.A.05",
    "147.a.": "147.A.05",
    "147.b.": "147.A.05",

    "part-66": "66.A.1",
    "part 66": "66.A.1",
    "66.a.": "66.A.1",
    "66.b.": "66.A.1",

    # EASA 1178 / Aircrew
    "part-fcl": "FCL.005",
    "part fcl": "FCL.005",
    "fcl.": "FCL.005",

    "part-med": "MED.A.001",
    "part med": "MED.A.001",
    "med.": "MED.A.001",

    "part-ora": "ORA.GEN.105",
    "part ora": "ORA.GEN.105",
    "ora.": "ORA.GEN.105",

    "part-dto": "DTO.GEN.110",
    "part dto": "DTO.GEN.110",
    "dto.": "DTO.GEN.110",

    "part-cc": "CC.GEN.005",
    "part cc": "CC.GEN.005",
    "cc.": "CC.GEN.005",

    "part-ara": "ARA.GEN.105",
    "part ara": "ARA.GEN.105",
    "ara.": "ARA.GEN.105",

    # EASA 965 / Air Operations
    "part-aro": "ARO.GEN.005",
    "part aro": "ARO.GEN.005",
    "aro.": "ARO.GEN.005",

    "part-oro": "ORO.GEN.005",
    "part oro": "ORO.GEN.005",
    "oro.": "ORO.GEN.005",

    "part-cat": "CAT.GEN.MPA.100",
    "part cat": "CAT.GEN.MPA.100",
    "cat.": "CAT.GEN.MPA.100",

    "part-spa": "SPA.GEN.005",
    "part spa": "SPA.GEN.005",
    "spa.": "SPA.GEN.005",

    "part-ncc": "NCC.GEN.100",
    "part ncc": "NCC.GEN.100",
    "ncc.": "NCC.GEN.100",

    "part-nco": "NCO.GEN.100",
    "part nco": "NCO.GEN.100",
    "nco.": "NCO.GEN.100",

    "part-spo": "SPO.GEN.005",
    "part spo": "SPO.GEN.005",
    "spo.": "SPO.GEN.005",
    # EASA 139 / Aerodromes
    "part-adr.or": "ADR.OR.A.005",
    "part adr or": "ADR.OR.A.005",
    "adr.or.": "ADR.OR.A.005",
    "part-adr.ops": "ADR.OPS.A.005",
    "part adr ops": "ADR.OPS.A.005",
    "adr.ops.": "ADR.OPS.A.005",

    # EASA Part-IS / Information Security
    "part-is.d.or": "IS.D.OR.100",
    "part is d or": "IS.D.OR.100",
    "is.d.or.": "IS.D.OR.100",
}


def is_scope_or_applicability_question(question: str) -> bool:
    q = question.lower()
    return any(term in q for term in SCOPE_QUERY_TERMS)


def extract_scope_codes_from_question(question: str) -> list[str]:
    """Resolves generic Part scope/applicability questions to known scope codes."""
    if not is_scope_or_applicability_question(question):
        return []

    q = question.lower()
    resolved_codes = []

    for part_alias, scope_code in PART_SCOPE_CODE_MAP.items():
        if part_alias in q:
            resolved_codes.append(scope_code)

    return list(dict.fromkeys(resolved_codes))


def extract_regulatory_codes(question: str) -> list[str]:
    paragraph = r"(?:\([a-zA-Z0-9]+\))*"
    
    # Sub-expression helpers (no capture groups so re.findall returns whole match)
    _pfx_1321 = (
        r"ML\.[AB]\.|M\.[AB]\.|M\.B\."
        r"|145\.[AB]\.|145\.B\."
        r"|66\.[AB]\.|66\.B\."
        r"|147\.[AB]\.|147\.B\."
        r"|CAMO\.[AB]\.|CAMO\.B\."
        r"|CAO\.[AB]\.|CAO\.B\."
        r"|T\.[AB]\.|T\."
    )
    _pfx_965 = r"(?:ARO|ORO|CAT|SPA|NCC|NCO|SPO)(?:\.[A-Z]+)+"
    _pfx_1178_fcl = r"FCL"
    _pfx_1178_med = r"MED\.[AB]"
    _pfx_1178_sub = r"(?:ORA|ARA|DTO|CC)(?:\.[A-Z]+)+"
    _pfx_139 = r"(?:ADR\.(?:OR|OPS|AR))(?:\.[A-Z]+)+"
    _pfx_part_is = r"IS\.(?:D|I)\.OR"

    linker = r"(?:to|ao|do|da|de|for)"
    amc_gm_prefix = rf"(?:AMC|GM)\s*\d*(?:\s+{linker})?\s+"

    patterns = [
        # ── EASA 1321 ──
        rf"{amc_gm_prefix}(?:{_pfx_1321})\d+[a-zA-Z]?{paragraph}",
        rf"(?:{_pfx_1321})\d+[a-zA-Z]?{paragraph}",

        # ── EASA 965 ──
        rf"{amc_gm_prefix}{_pfx_965}\.\d+[a-zA-Z]?{paragraph}",
        rf"{_pfx_965}\.\d+[a-zA-Z]?{paragraph}",

        # ── EASA 1178 ──
        rf"{amc_gm_prefix}{_pfx_1178_fcl}\.\d+[a-zA-Z]?{paragraph}",
        rf"{_pfx_1178_fcl}\.\d+[a-zA-Z]?{paragraph}",
        rf"{amc_gm_prefix}{_pfx_1178_med}\.\d+[a-zA-Z]?{paragraph}",
        rf"{_pfx_1178_med}\.\d+[a-zA-Z]?{paragraph}",
        rf"{amc_gm_prefix}{_pfx_1178_sub}\.\d+[a-zA-Z]?{paragraph}",
        rf"{_pfx_1178_sub}\.\d+[a-zA-Z]?{paragraph}",

        # ── EASA 139 ──
        rf"{amc_gm_prefix}{_pfx_139}\.\d+[a-zA-Z]?{paragraph}",
        rf"{_pfx_139}\.\d+[a-zA-Z]?{paragraph}",

        # Part-IS / Information Security
        rf"{amc_gm_prefix}{_pfx_part_is}\.\d+[a-zA-Z]?{paragraph}",
        rf"{_pfx_part_is}\.\d+[a-zA-Z]?{paragraph}",

        # ── Cross-regulation ──
        r"Article\s+\d+[a-zA-Z]?",
        r"Appendix\s+[IVXLC]+",
    ]

    codes = []

    for pattern in patterns:
        matches = re.findall(pattern, question, flags=re.IGNORECASE)
        codes.extend(matches)

    normalized = [normalize_regulatory_code(code) for code in codes]
    
    scope_codes = extract_scope_codes_from_question(question)
    normalized.extend(scope_codes)

    return list(dict.fromkeys(normalized))


def get_code_variations(code: str) -> list[str]:
    """
    Generates variations for a normalized regulatory code.
    E.g. for "M.A.201(ea)", it generates M.A.201(ea), AMC1 M.A.201(ea), AMC M.A.201(ea), GM1 M.A.201(ea)...
    And recursively strips parentheses suffixes to cover fallback lookups.
    """
    variations = [code]
    
    # 1. Strip paragraph suffixes iteratively
    # e.g., "M.A.201(e)(2)" -> ["M.A.201(e)", "M.A.201"]
    current = code
    while True:
        stripped = re.sub(r"\([a-zA-Z0-9]+\)$", "", current).strip()
        if stripped and stripped != current:
            variations.append(stripped)
            current = stripped
        else:
            break
            
    # 2. For each variation, generate AMC/GM forms
    extended_variations = list(variations)
    for v in variations:
        if not re.match(r"^(amc|gm)", v, flags=re.IGNORECASE):
            extended_variations.append(f"AMC {v}")
            extended_variations.append(f"GM {v}")
            for i in range(1, 4):
                extended_variations.append(f"AMC{i} {v}")
                extended_variations.append(f"GM{i} {v}")
        else:
            # Alternate AMC/GM prefix numbering variations
            match = re.match(r"^(amc|gm)\d*\s+(.*)$", v, flags=re.IGNORECASE)
            if match:
                prefix_type = match.group(1).upper()
                core_part = match.group(2).strip()
                extended_variations.append(f"{prefix_type} {core_part}")
                for i in range(1, 4):
                    extended_variations.append(f"{prefix_type}{i} {core_part}")
                    
    # Clean, normalize and deduplicate
    final_variations = []
    for v in extended_variations:
        norm = normalize_regulatory_code(v)
        if norm not in final_variations:
            final_variations.append(norm)
            
    return final_variations


def normalise_scope_code(code: str) -> str:
    """
    Converts supporting material codes such as:
    - AMC M.A.712(b)
    - AMC1 ML.A.302(c)(9)
    - GM 145.A.30(e)

    into their underlying regulatory code:
    - M.A.712(b)
    - ML.A.302(c)(9)
    - 145.A.30(e)

    This allows scope matching to treat AMC/GM under M.A. as Part-M,
    AMC/GM under 145.A. as Part-145, etc.
    """

    cleaned = code.strip()

    cleaned = re.sub(
        r"^(AMC|GM)\d*\s+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    return cleaned
