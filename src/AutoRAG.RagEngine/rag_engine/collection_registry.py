from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CollectionConfig:
    key: str
    name: str
    label: str
    domain: str
    description: str
    priority_terms: list[str]


COLLECTION_1321 = "easa_1321_continuing_airworthiness"
COLLECTION_376 = "easa_376_2014_occurrence_reporting"
COLLECTION_1178 = "easa_1178_aircrew"
COLLECTION_965 = "easa_965_air_operations"
COLLECTION_1139 = "easa_1139_basic_regulation"
COLLECTION_139 = "easa_139_aerodromes"
COLLECTION_PART_IS = "easa_part_is_information_security"


COLLECTION_REGISTRY: dict[str, CollectionConfig] = {
    "1139": CollectionConfig(
        key="1139",
        name=COLLECTION_1139,
        label="EASA 1139 Basic Regulation",
        domain="basic_regulation",
        description="EASA Basic Regulation (Regulation (EU) 2018/1139) establishing the core principles, safety objectives, and rules for civil aviation and EASA.",
        priority_terms=[
            "Article 1",
            "Article 2",
            "Article 3",
            "scope",
            "safety objectives",
            "principles",
            "essential requirements",
        ],
    ),
    "1321": CollectionConfig(
        key="1321",
        name=COLLECTION_1321,
        label="EASA 1321 Continuing Airworthiness",
        domain="continuing_airworthiness",
        description="Continuing Airworthiness requirements, including Part-M, Part-ML, Part-CAMO and Part-145.",
        priority_terms=[
            "145.A.60",
            "CAMO.A.160",
            "M.A.202",
            "ML.A.202",
            "Occurrence reporting",
        ],
    ),
    "376": CollectionConfig(
        key="376",
        name=COLLECTION_376,
        label="Regulation (EU) No 376/2014 Occurrence Reporting",
        domain="occurrence_reporting",
        description="Occurrence reporting framework, including mandatory reporting, voluntary reporting, data quality, analysis and just culture.",
        priority_terms=[
            "Article 4",
            "Article 4 - (376/2014)",
            "Mandatory reporting",
            "Article 5",
            "Voluntary reporting",
            "Article 6",
            "Collection and storage of information",
            "Article 7",
            "Quality and content of occurrence reports",
            "Article 13",
            "Occurrence analysis and follow-up at national level",
            "ANNEX I",
            "COMMON MANDATORY DATA FIELDS",
            "Article 15",
            "Article 16",
            "just culture",
        ],
    ),
    "1178": CollectionConfig(
        key="1178",
        name=COLLECTION_1178,
        label="EASA 1178 Aircrew",
        domain="aircrew",
        description="Flight crew licensing (Part-FCL), medical certificates (Part-MED), cabin crew (Part-CC), and training organisations (Part-ORA/Part-DTO).",
        priority_terms=[
            "Part-FCL",
            "FCL",
            "flight crew licensing",
            "Part-MED",
            "MED",
            "medical certificate",
            "Class 1 medical",
            "Class 2 medical",
            "Part-CC",
            "cabin crew",
            "Part-ORA",
            "ORA",
            "Part-DTO",
            "DTO"
        ],

    ),
      "965": CollectionConfig(
        key="965",
        name=COLLECTION_965,
        label="EASA 965 Air Operations",
        domain="air_operations",
        description="Air Operations requirements, including commercial air transport (Part-CAT), organisation requirements (Part-ORO), specific approvals (Part-SPA), and non-commercial operations (Part-NCC/Part-NCO).",
        priority_terms=[
            "Part-CAT",
            "CAT",
            "commercial air transport",
            "Part-ORO",
            "ORO",
            "flight duty period",
            "FDP",
            "fuel planning",
            "Part-SPA",
            "SPA",
            "specific approvals",
            "Part-NCC",
            "NCC",
            "Part-NCO",
            "NCO",
            "Part-ARO",
            "ARO"
        ],
    ),
    "139": CollectionConfig(
        key="139",
        name=COLLECTION_139,
        label="EASA 139 Aerodromes",
        domain="aerodromes",
        description="Aerodromes requirements, including organisation requirements (Part-ADR.OR) and operations requirements (Part-ADR.OPS).",
        priority_terms=[
            "Part-ADR.OR",
            "ADR.OR",
            "Part-ADR.OPS",
            "ADR.OPS",
            "aerodrome operator",
            "aerodrome manual",
            "runway",
            "taxiway",
            "apron",
            "physical characteristics",
            "visual aids"
        ],
    ),
    "part_is": CollectionConfig(
        key="part_is",
        name=COLLECTION_PART_IS,
        label="EASA Part-IS Information Security",
        domain="information_security",
        description="Part-IS information security requirements from Regulations (EU) 2022/1645 and 2023/203, including IS.D.OR and IS.I.OR organisation requirements.",
        priority_terms=[
            "Part-IS",
            "IS.D.OR",
            "IS.I.OR",
            "information security management system",
            "ISMS",
            "information security risk assessment",
            "information security incident",
            "ISMM",
        ],
    ),
}


COLLECTION_MODES: dict[str, list[str]] = {
    "auto": [],
    # Single collections
    "1139_only": ["1139"],
    "1321_only": ["1321"],
    "376_only": ["376"],
    "1178_only": ["1178"],
    "965_only": ["965"],
    "139_only": ["139"],
    "part_is_only": ["part_is"],
    # Pairs with 1139
    "1139_1321": ["1139", "1321"],
    "1139_376": ["1139", "376"],
    "1139_1178": ["1139", "1178"],
    "1139_965": ["1139", "965"],
    "1139_139": ["1139", "139"],
    "1139_part_is": ["1139", "part_is"],
    # Other pairs
    "1321_376": ["1321", "376"],
    "1178_965": ["1178", "965"],
    "1321_1178": ["1321", "1178"],
    "1321_965": ["1321", "965"],
    "376_1178": ["376", "1178"],
    "376_965": ["376", "965"],
    # Triplets with 1139
    "1139_1321_376": ["1139", "1321", "376"],
    "1139_1321_1178": ["1139", "1321", "1178"],
    "1139_1321_965": ["1139", "1321", "965"],
    "1139_376_1178": ["1139", "376", "1178"],
    "1139_376_965": ["1139", "376", "965"],
    "1139_1178_965": ["1139", "1178", "965"],
    # Other triplets
    "1321_376_1178": ["1321", "376", "1178"],
    "1321_376_965": ["1321", "376", "965"],
    "1321_1178_965": ["1321", "1178", "965"],
    "376_1178_965": ["376", "1178", "965"],
    # Quadruplets with 1139
    "1139_1321_376_1178": ["1139", "1321", "376", "1178"],
    "1139_1321_376_965": ["1139", "1321", "376", "965"],
    "1139_1321_1178_965": ["1139", "1321", "1178", "965"],
    "1139_376_1178_965": ["1139", "376", "1178", "965"],
    # Other quadruplets
    "1321_376_1178_965": ["1321", "376", "1178", "965"],
    # Backward compatibility aliases
    "1178_1139": ["1139", "1178"],
    "1321_1178_965_376_1139": ["1139", "1321", "376", "1178", "965"],
    "1321_1178_965_376_1139_139": ["1139", "1321", "376", "1178", "965", "139"],
    "1321_1178_965_376_1139_139_part_is": ["1139", "1321", "376", "1178", "965", "139", "part_is"],
    # All
    "all": ["1139", "1321", "376", "1178", "965", "139", "part_is"],
}


def get_collection_config(key: str) -> CollectionConfig:
    try:
        return COLLECTION_REGISTRY[key]
    except KeyError as error:
        valid = ", ".join(COLLECTION_REGISTRY.keys())
        raise ValueError(f"Unknown collection key: {key}. Valid keys: {valid}") from error


def get_collection_name(key: str) -> str:
    return get_collection_config(key).name


def get_collection_label(key: str) -> str:
    return get_collection_config(key).label


def get_collection_names_for_mode(collection_mode: str) -> list[str]:
    if collection_mode not in COLLECTION_MODES:
        valid = ", ".join(COLLECTION_MODES.keys())
        raise ValueError(f"Unknown collection_mode: {collection_mode}. Valid modes: {valid}")

    keys = COLLECTION_MODES[collection_mode]

    return [
        get_collection_name(key)
        for key in keys
    ]


def get_collection_labels_for_mode(collection_mode: str) -> list[str]:
    if collection_mode not in COLLECTION_MODES:
        valid = ", ".join(COLLECTION_MODES.keys())
        raise ValueError(f"Unknown collection_mode: {collection_mode}. Valid modes: {valid}")

    keys = COLLECTION_MODES[collection_mode]

    return [
        get_collection_config(key).label
        for key in keys
    ]


def list_collection_modes() -> list[str]:
    return list(COLLECTION_MODES.keys())


def list_collection_configs() -> list[CollectionConfig]:
    return list(COLLECTION_REGISTRY.values())


def get_collection_config_by_name(name: str) -> CollectionConfig:
    for config in COLLECTION_REGISTRY.values():
        if config.name == name:
            return config
    raise ValueError(f"Unknown collection name: {name}")
