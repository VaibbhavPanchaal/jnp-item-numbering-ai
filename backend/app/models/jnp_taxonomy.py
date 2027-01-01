"""Official JNP Megastructures Master Item Classification & Part Numbering System v1.0.

CRITICAL SOP RULE (§4 & §18):
Group codes are NEVER independent. Every validation MUST check the composite key
`(master_code, group_code)` against `OFFICIAL_SUB_CATEGORIES`.
"""
from __future__ import annotations

# 14 Official Master Categories (Manual v1.0 + Live General Directory)
# FU is canonical for FUEL (matches live items FULF/FUGS); FC kept as Manual v1.0 alias.
# (code, name, color_hex, has_subcategories)
OFFICIAL_MASTERS: list[tuple[str, str, str, int]] = [
    ("AS", "ASSET", "#0071E3", 1),
    ("CH", "CHEMICAL", "#AF52DE", 0),  # Not defined in current JNP master data -> Escalate
    ("EL", "ELECTRICAL", "#FF9F0A", 1),
    ("EQ", "EQUIPMENT", "#FF453A", 1),
    ("FC", "FUEL (LEGACY ALIAS)", "#FF6B2C", 1),
    ("FU", "FUEL", "#FF6B2C", 1),
    ("LB", "LAB", "#30D158", 1),
    ("MN", "MAINTENANCE", "#64D2FF", 1),
    ("MT", "MATERIAL", "#0A84FF", 1),
    ("ME", "MECHANICAL", "#5E5CE6", 1),
    ("SF", "SAFETY", "#FFD60A", 1),
    ("SP", "SPARE", "#BF5AF2", 1),
    ("TL", "TOOL", "#32ADE6", 1),
    ("VH", "VEHICLE", "#248A3D", 1),
]

# 65 Official Dependent Sub-Categories (Manual v1.0 + Live General Directory)
# Note: EQ-HY (HYVA) and MT-BT (BITUMEN) are canonical for new items; EQ-HV and MT-BM accepted as aliases.
# Bad Excel template row EQUIPMENT/EQUIPMENT is intentionally excluded.
# (master_code, group_code, name)
OFFICIAL_SUB_CATEGORIES: list[tuple[str, str, str]] = [
    # AS — ASSET (4)
    ("AS", "AP", "APPLIANCE"),
    ("AS", "FN", "FURNITURE"),
    ("AS", "IT", "IT EQUIPMENT"),
    ("AS", "OF", "OFFICE & CONTAINER"),
    # CH — CHEMICAL (0 defined — escalate per Rule 15)
    # EL — ELECTRICAL (4)
    ("EL", "CB", "CABLE"),
    ("EL", "EA", "ELECTRICAL ACCESSORIES"),
    ("EL", "EC", "ELECTRONICS"),
    ("EL", "EE", "ELECTRICAL EQUIPMENT"),
    # EQ — EQUIPMENT (16: HY canonical, HV alias; VE & WB added from live directory)
    ("EQ", "AR", "AGRO"),
    ("EQ", "BL", "BACK LOADER"),
    ("EQ", "CE", "CONSTRUCTION EQ"),
    ("EQ", "EX", "EXCAVATOR"),
    ("EQ", "GN", "GENERATOR"),
    ("EQ", "HD", "HYDRA"),
    ("EQ", "HV", "HYVA (ALIAS)"),
    ("EQ", "HY", "HYVA"),
    ("EQ", "PL", "PLANT EQ"),
    ("EQ", "PU", "PUMP"),
    ("EQ", "RR", "ROAD ROLLER"),
    ("EQ", "TN", "TANKER"),
    ("EQ", "TM", "TRANSIT MIXER"),
    ("EQ", "VE", "VEHICLE"),
    ("EQ", "WB", "WEIGHBRIDGE"),
    ("EQ", "WT", "WATER TANKER"),
    # FU — FUEL canonical (2) + FC legacy Manual v1.0 alias (2)
    ("FU", "GS", "GAS"),
    ("FU", "LF", "LIQUID FUEL"),
    ("FC", "GS", "GAS"),
    ("FC", "LF", "LIQUID FUEL"),
    # LB — LAB (2)
    ("LB", "TM", "TESTING MACHINE"),
    ("LB", "MS", "MEASURING & SAMPLING"),
    # MN — MAINTENANCE (3)
    ("MN", "LU", "LUBRICANT"),
    ("MN", "LB", "LABOUR & CHARGES"),
    ("MN", "SV", "SERVICE & AMC"),
    # MT — MATERIAL (16: BT canonical, BM alias; AM, CO, LB, OS, PC added from live directory)
    ("MT", "AD", "ADHESIVE & SEALANT"),
    ("MT", "AG", "AGGREGATE"),
    ("MT", "AM", "ADMIXTURE"),
    ("MT", "BK", "BRICKS & BLOCKS"),
    ("MT", "BM", "BITUMEN (ALIAS)"),
    ("MT", "BT", "BITUMEN"),
    ("MT", "CM", "CEMENT"),
    ("MT", "CO", "CONSUMABLES"),
    ("MT", "LB", "LUBRICANT"),
    ("MT", "OS", "OFFICE SUPPLIES"),
    ("MT", "PC", "PAINT & COATING"),
    ("MT", "PI", "PIPE"),
    ("MT", "PR", "PRECAST"),
    ("MT", "RM", "READY MIX & CONCRETE"),
    ("MT", "SA", "SAND"),
    ("MT", "ST", "STEEL"),
    # ME — MECHANICAL (3: MI added from live directory)
    ("ME", "FS", "FASTENER"),
    ("ME", "HW", "HARDWARE"),
    ("ME", "MI", "MACHINERY ITEM"),
    # SF — SAFETY (4)
    ("SF", "BC", "BARRICADING"),
    ("SF", "PE", "PPE"),
    ("SF", "FF", "FIRE FIGHTING"),
    ("SF", "SG", "SIGNAGE"),
    # SP — SPARE (1)
    ("SP", "HY", "HYDRAULIC"),
    # TL — TOOL (3)
    ("TL", "HT", "HAND TOOL"),
    ("TL", "PT", "POWER TOOL"),
    ("TL", "WT", "WELDING TOOL"),
    # VH — VEHICLE (5)
    ("VH", "LM", "LIGHT MOTOR VEHICLE"),
    ("VH", "PK", "PICKUP TRUCK"),
    ("VH", "ST", "SMALL TRUCK"),
    ("VH", "TC", "TRACTOR"),
    ("VH", "TL", "TRAILER"),
]

OFFICIAL_MASTER_MAP: dict[str, tuple[str, str, int]] = {
    code: (name, color, has_sub) for code, name, color, has_sub in OFFICIAL_MASTERS
}
OFFICIAL_PAIR_MAP: dict[tuple[str, str], str] = {
    (mt, gr): name for mt, gr, name in OFFICIAL_SUB_CATEGORIES
}

# Remaining genuinely legacy / typo 4-char prefixes not in the approved directory.
# (EL-EA/EE/EC, EQ-VE/WB, FU-GS/LF, MT-AM/CO/LB/OS/PC, ME-MI are now official!)
NONMANUAL_GROUP_SUGGESTIONS: list[tuple[str, str, str, str]] = [
    ("MTHW", "ME", "HW", "Legacy typo MTHW -> official Mechanical Hardware (ME-HW)"),
    ("EQBP", "EQ", "PU", "Boring/Water Pump -> official Equipment Pump (EQ-PU)"),
    ("EQFL", "SP", "HY", "Non-hyphenated EQFL -> use EQ-12 format EQFL-YYYYY##"),
    ("EQTY", "EQ", "CE", "Non-hyphenated EQTY -> use EQ-12 format EQTY-YYYYY##"),
    ("EQRA", "SP", "HY", "Non-hyphenated EQRA -> use EQ-12 format EQRA-YYYYY##"),
]

NONMANUAL_SUGGESTION_MAP: dict[str, tuple[str, str, str]] = {
    pfx: (mt, gr, reason) for pfx, mt, gr, reason in NONMANUAL_GROUP_SUGGESTIONS
}

# Seeded Type Codes (Manual §9 official examples + high-frequency verified ERP items)
# (master_code, group_code, type_code, type_name, synonyms_list)
SEED_TYPE_CODES: list[tuple[str, str, str, str, list[str]]] = [
    ("MT", "CM", "OP", "OPC", ["ORDINARY PORTLAND CEMENT", "OPC CEMENT"]),
    ("MT", "CM", "PP", "PPC", ["POZZOLANA PORTLAND CEMENT", "PPC CEMENT"]),
    ("MT", "CM", "WC", "WHITE CEMENT", ["BIRLA WHITE"]),
    ("MT", "ST", "TM", "TMT", ["TMT BAR", "REBAR", "SARIYA"]),
    ("MT", "ST", "PL", "PLATE", ["MS PLATE", "STEEL PLATE", "PATRA"]),
    ("MT", "ST", "AN", "ANGLE", ["MS ANGLE", "L ANGLE"]),
    ("MT", "ST", "CH", "CHANNEL", ["MS CHANNEL", "ISMC"]),
    ("MT", "ST", "SP", "SCAFFOLDING PLATE", ["SHUTERING PLATE", "SHUTTERING PLATE"]),
    ("MT", "ST", "BR", "BINDING WIRE", ["MS WIRE"]),
    ("MT", "PI", "GI", "GI PIPE", ["GALVANIZED IRON PIPE"]),
    ("MT", "PI", "DI", "DI PIPE", ["DUCTILE IRON PIPE"]),
    ("MT", "PI", "UP", "UPVC PIPE", ["UPVC"]),
    ("MT", "PI", "CP", "CPVC PIPE", ["CPVC"]),
    ("MT", "PI", "HD", "HDPE PIPE", ["HDPE"]),
    ("MT", "PI", "PV", "PVC PIPE", ["PVC"]),
    ("MT", "PI", "EL", "ELBOW", ["BEND"]),
    ("MT", "PI", "TE", "TEE", ["PIPE TEE"]),
    ("MT", "PI", "BV", "BALL VALVE", ["VALVE"]),
    ("MT", "PI", "RR", "RUBBER RING", ["RING", "GASKET"]),
    ("MT", "PI", "NP", "NIPPLE", ["PIPE NIPPLE"]),
    ("MT", "PI", "CO", "COLLAR", ["COUPLER", "COLER", "COLLER"]),
    ("MT", "PI", "SP", "SWR PIPE", ["SWR"]),
    ("MT", "PI", "MA", "MALE THREADED ADAPTER", ["MTA"]),
    ("MT", "PI", "FA", "FEMALE THREADED ADAPTER", ["FTA"]),
    ("MT", "AG", "AG", "AGGREGATE", ["KAPCHI", "GRIT", "METAL"]),
    ("MT", "AG", "GS", "GSB", ["GRANULAR SUB BASE"]),
    ("MT", "SA", "SA", "SAND", ["RETI", "RIVER SAND", "M SAND"]),
    ("MT", "BK", "BR", "BRICK", ["RED BRICK", "FLY ASH BRICK"]),
    ("MT", "BK", "BL", "BLOCK", ["AAC BLOCK", "CONCRETE BLOCK"]),
    ("MT", "BK", "KS", "KERB STONE", ["KERB"]),
    ("MT", "BT", "BC", "BITUMINOUS CONCRETE", ["BITUMEN"]),
    ("MT", "RM", "RM", "READY MIX CONCRETE", ["RMC"]),
    ("MT", "PR", "PR", "PRECAST RING", ["MANHOLE RING", "RCC RING"]),
    ("MT", "PR", "UD", "U DRAIN", ["PRECAST DRAIN"]),
    ("MT", "PR", "SG", "SLUICE GATE", ["GATE"]),
    ("MT", "AD", "AD", "ADHESIVE", ["FEVIKWIK", "EPOXY", "SEALANT"]),
    ("MT", "AD", "PT", "PAINT", ["PRIMER", "ENAMEL", "COATING", "THINNER"]),
    ("EQ", "EX", "KO", "KOMATSU", ["PC210", "PC200", "EXCAVATOR"]),
    ("EQ", "EX", "TH", "TATA HITACHI", ["EX210", "HITACHI", "ZAXIS"]),
    ("EQ", "BL", "JC", "JCB", ["3DX", "4DX", "BACKHOE LOADER"]),
    ("EQ", "GN", "GN", "GENERATOR", ["DG SET", "GENSET"]),
    ("EQ", "PU", "SP", "SUBMERSIBLE PUMP", ["WATER PUMP", "DEWATERING"]),
    ("EQ", "HD", "CR", "CRANE HYDRA", ["HYDRA", "FRANNA"]),
    ("EQ", "HY", "AL", "ASHOK LEYLAND", ["TIPPER", "HYVA"]),
    ("FC", "LF", "DI", "DIESEL", ["HSD"]),
    ("FC", "LF", "PE", "PETROL", ["MS FUEL"]),
    ("FC", "GS", "LP", "LPG GAS", ["GAS CYLINDER"]),
    ("MN", "LU", "EO", "ENGINE OIL", ["LUBE OIL", "15W40"]),
    ("MN", "LU", "HO", "HYDRAULIC OIL", ["HYD OIL"]),
    ("MN", "LU", "GR", "GREASE", ["LITHIUM GREASE"]),
    ("MN", "LU", "CO", "COOLANT", ["COOLENT", "COMPRESSOR OIL"]),
    ("ME", "HW", "LW", "LIFTING WIRE ROPE SLING", ["SLING", "SILING", "SILLING"]),
    ("ME", "HW", "LB", "LIFTING BELT", ["WEBBING SLING"]),
    ("ME", "HW", "TR", "TIE ROD", ["SHUTTERING ROD"]),
    ("ME", "HW", "TW", "TROLLEY WHEEL", ["TROLLY WHEEL"]),
    ("ME", "FS", "NB", "NUT AND BOLT", ["HEX BOLT", "NUT BOLT"]),
    ("ME", "FS", "WS", "WASHER", ["WASER", "WAISER"]),
    ("EL", "CB", "CW", "CABLE WIRE", ["CAT 6", "COPPER WIRE", "ARMOURED CABLE"]),
    ("SF", "PE", "HL", "HELMET", ["SAFETY HELMET"]),
    ("SF", "PE", "SH", "SHOES", ["SAFETY SHOES"]),
    ("SF", "PE", "GL", "GLOVES", ["HAND GLOVES"]),
    ("SF", "PE", "JK", "JACKET", ["REFLECTIVE JACKET", "VEST"]),
    ("SF", "BC", "RB", "RAZOR BARBED WIRE", ["BARRICADE", "CAUTION TAPE"]),
    ("SF", "FF", "EX", "FIRE EXTINGUISHER", ["EXTINGUISER", "ABC"]),
    ("SF", "SG", "SB", "SIGN BOARD", ["CAUTION BOARD", "SIGNAGE"]),
    ("TL", "HT", "SP", "SPANNER", ["PANNA", "WRENCH"]),
    ("TL", "HT", "GM", "GHAMELA", ["TAGARA", "MORTAR PAN"]),
    ("TL", "HT", "HM", "HAMMER", ["SLEDGE HAMMER"]),
    ("TL", "PT", "MC", "CUTTING WHEEL", ["BLADE", "GRINDER"]),
    ("TL", "WT", "EL", "WELDING ELECTRODE", ["WELDING ROD"]),
    ("AS", "IT", "MO", "MOUSE", ["OPTICAL MOUSE"]),
    ("AS", "IT", "LP", "LAPTOP", ["NOTEBOOK"]),
    ("AS", "IT", "PR", "PRINTER", ["LASER PRINTER"]),
    ("AS", "AP", "AC", "AIR CONDITIONER", ["AC"]),
    ("AS", "FN", "CH", "CHAIR", ["OFFICE CHAIR"]),
    ("AS", "OF", "PC", "PORTABLE CONTAINER", ["SITE OFFICE"]),
    ("LB", "MS", "SC", "SLUMP CONE", ["CUBE MOULD"]),
]

# Rule-based ERP Item Group -> Official Manual v1.0 (master, group, needs_review_note)
ERP_GROUP_TO_OFFICIAL: dict[str, tuple[str, str, str]] = {
    "CEMENT": ("MT", "CM", ""),
    "STEEL": ("MT", "ST", ""),
    "MS ANGLE": ("MT", "ST", ""),
    "STEEL SHEETS": ("MT", "ST", ""),
    "STEEL PIPE": ("MT", "PI", ""),
    "PIPE": ("MT", "PI", ""),
    "PVC ITEM": ("MT", "PI", ""),
    "RCC PIPE": ("MT", "PR", ""),
    "RCC PRECAST": ("MT", "PR", ""),
    "AGGREGATE": ("MT", "AG", ""),
    "SAND": ("MT", "SA", ""),
    "BRICKS & BLOCKS": ("MT", "BK", ""),
    "BITUMEN": ("MT", "BT", ""),
    "RMC ITEM": ("MT", "RM", ""),
    "READY MIX AND CONCRETE": ("MT", "RM", ""),
    "ADHESIVE & SEALANT": ("MT", "AD", ""),
    "ADMIXTURE": ("MT", "AM", ""),
    "PAINT & COATING": ("MT", "PC", ""),
    "SHUTTERING MATERIALS": ("MT", "ST", "Verify MT-ST vs ME-HW"),
    "HARDWARE": ("ME", "HW", ""),
    "FASTENER": ("ME", "FS", ""),
    "MECHANICAL": ("ME", "HW", ""),
    "MACHINERY ITEM": ("ME", "MI", ""),
    "SPARE & PARTS": ("SP", "HY", "Verify SP-HY vs EQ-12"),
    "FILTER": ("SP", "HY", "Consider EQ-12 scheme (EQFL-YYYYY##) for equipment filters"),
    "RADIATOR": ("SP", "HY", "Consider EQ-12 scheme (EQRA-YYYYY##) for equipment radiators"),
    "HYDRAULIC": ("SP", "HY", ""),
    "CABLE": ("EL", "CB", ""),
    "ELECTRICAL ACCESSORIES": ("EL", "EA", ""),
    "ELECTRONICS": ("EL", "EC", ""),
    "ELECTRICAL EQUIPMENT": ("EL", "EE", ""),
    "TOOL": ("TL", "HT", "Verify HT vs PT vs WT"),
    "HAND TOOL": ("TL", "HT", ""),
    "POWER TOOL": ("TL", "PT", ""),
    "WELDING TOOL": ("TL", "WT", ""),
    "SAFETY": ("SF", "PE", "Verify PE vs BC vs FF vs SG"),
    "BARRICADING": ("SF", "BC", ""),
    "FIRE FIGHTING": ("SF", "FF", ""),
    "IT EQUIPMENT": ("AS", "IT", ""),
    "APPLIANCES": ("AS", "AP", ""),
    "FURNITURE": ("AS", "FN", ""),
    "CONTAINER": ("AS", "OF", ""),
    "OFFICE SUPPLIES": ("MT", "OS", ""),
    "OIL & LUBRICANTS": ("MT", "LB", ""),
    "LUBRICANT": ("MT", "LB", ""),
    "LIQUID FUEL": ("FU", "LF", ""),
    "FUEL": ("FU", "LF", ""),
    "GAS": ("FU", "GS", ""),
    "LABORATORY ITEMS": ("LB", "MS", "Verify LB-MS vs LB-TM"),
    "WATER PUMP": ("EQ", "PU", ""),
    "PUMP": ("EQ", "PU", ""),
    "GENERATOR": ("EQ", "GN", ""),
    "HYDRA": ("EQ", "HD", ""),
    "HYVA": ("EQ", "HY", ""),
    "WEIGHBRIDGE": ("EQ", "WB", ""),
    "CONSTRUCTION EQUIPMENT": ("EQ", "CE", ""),
    "EQUIPMENT": ("EQ", "CE", "Verify specific EQ sub-group"),
    "EXCAVATOR": ("EQ", "EX", ""),
    "BACK LOADER": ("EQ", "BL", ""),
    "ROAD ROLLER": ("EQ", "RR", ""),
    "TRANSIT MIXER": ("EQ", "TM", ""),
    "TANKER": ("EQ", "TN", ""),
    "WATER TANKER": ("EQ", "WT", ""),
    "VEHICLE & MACHINARY": ("EQ", "VE", "Verify EQ-VE vs VH"),
    "GENERAL ITEMS": ("ME", "HW", "Generic ERP group — verify exact sub-group"),
    "CONSUMABLES": ("MT", "CO", ""),
    "OTHER": ("ME", "HW", "Unclassified ERP group — review before commit"),
}

# Seeded JNP domain typos + Hindi/Gujarati site terms (bidirectional expansion)
SYNONYM_GROUPS: list[tuple[str, list[str]]] = [
    ("SLING", ["SILING", "SILLING", "WIRE ROPE SLING"]),
    ("TAGARA", ["GHAMELA", "MORTAR PAN"]),
    ("SPANNER", ["PANNA", "WRENCH"]),
    ("TOOTH", ["DATTA", "BUCKET TOOTH"]),
    ("SHEET", ["PATRA"]),
    ("BORING", ["BOARING"]),
    ("BRAKE", ["BREAK"]),
    ("CONTACTOR", ["CONTECTOR"]),
    ("SOCKET", ["SHOCKET"]),
    ("SHUTTERING", ["SHUTERING"]),
    ("TROLLEY", ["TROLLY"]),
    ("RISER", ["RAISER", "RIZER"]),
    ("MEASUREMENT", ["MESSURMENT"]),
    ("EXTINGUISHER", ["EXTINGUISER"]),
    ("COOLANT", ["COOLENT"]),
    ("THINNER", ["THINER"]),
    ("TYRE", ["TYER", "TIRE"]),
    ("FABRICS", ["FEBRICS"]),
    ("CHANNEL", ["CHENNEL", "CHANEL"]),
    ("COLLAR", ["COLER", "COLLER", "COLLOR"]),
    ("WASHER", ["WAISER", "WASER"]),
    ("SAFETY", ["SAFTY"]),
    ("VIBRATOR", ["VIBRATORE"]),
    ("DOCKET", ["DOKET"]),
    ("REBAR", ["TMT", "SARIYA"]),
    ("AGGREGATE", ["KAPCHI", "GRIT"]),
    ("SAND", ["RETI"]),
    ("ADAPTER", ["ADAPTOR"]),
    ("VALVE", ["VOLVE"]),
    ("ALUMINIUM", ["ALUMINUM"]),
    ("BITUMEN", ["BITUMIN"]),
]

# Brand/supplier tokens deprioritized during Rule 06 anti-duplicate check
BRAND_NOISE_TOKENS: frozenset[str] = frozenset({
    "ASTRAL", "SUPREME", "FINOLEX", "PRINCE", "ASHIRVAD", "ASIAN", "PAINTS",
    "BERGER", "NEROLAC", "ULTRATECH", "AMBUJA", "ACC", "JK", "BIRLA", "SHREE",
    "DALMIA", "TATA", "JINDAL", "SAIL", "JSW", "APL", "APOLLO", "BOSCH", "HILTI",
    "MAKITA", "DEWALT", "HAVELLS", "ANCHOR", "LEGRAND", "SCHNEIDER", "SIEMENS",
    "L&T", "LT", "CROMPTON", "KIRLOSKAR", "CASTROL", "VALVOLINE", "SERVOTECH",
    "SHELL", "MOBIL", "HPCL", "BPCL", "IOCL", "PIDILITE", "FEVICOL", "SIKA",
    "FOSROC", "DR", "FIXIT", "CHRYSO", "KARAM", "3M", "HONEYWELL", "GENUINE",
})

# Layer 1 Functional Similarity Concept Groups (smart split with safety/spec caution notes).
# Catches same-working-purpose items even when names/brands differ completely
# (e.g., "DUCT TAPE" <-> "PLASTIC TAPE", "TELTONIKA DEVICE" <-> "GPS DEVICE").
# Tuple: (concept_code, label, terms_list, category_hint, caution_note)
FUNCTIONAL_CONCEPTS: list[tuple[str, str, list[str], str, str]] = [
    (
        "GPS_TRACKER",
        "Vehicle GPS / Telematics Tracking Device",
        [
            "TELTONIKA", "FMB920", "FMC920", "FMB120", "FMB130", "FMB140",
            "GPS DEVICE", "GPS TRACKER", "GPS TRACKING", "VEHICLE TRACKER",
            "VEHICLE TRACKING", "TELEMATICS", "VLT", "VLTD", "AIS 140",
            "AIS140", "CONCOX", "GT06", "TRACKER DEVICE",
        ],
        "AS-IT / EL-CB",
        "Verify wired vs battery model, 2G/4G band, and AIS-140 compliance before merging.",
    ),
    (
        "ADHESIVE_WRAPPING_TAPE",
        "Adhesive / Wrapping / Sealing Tape",
        [
            "DUCT TAPE", "PLASTIC TAPE", "PVC TAPE", "MASKING TAPE",
            "CELLO TAPE", "BOPP TAPE", "PACKING TAPE", "ADHESIVE TAPE",
            "SCOTCH TAPE", "BROWN TAPE", "TRANSPARENT TAPE", "DOUBLE SIDE TAPE",
            "DOUBLE SIDED TAPE", "CLOTH TAPE", "FOIL TAPE",
        ],
        "ME-HW / MT-AD",
        "Smart-split: electrical insulation tape and PTFE Teflon tape are kept separate for safety; verify width/adhesive type.",
    ),
    (
        "ELECTRICAL_INSULATION_TAPE",
        "Electrical Insulation Tape",
        [
            "ELECTRICAL TAPE", "INSULATION TAPE", "PVC INSULATION TAPE",
            "ELECTRIC TAPE", "WIRE TAPE", "HT TAPE",
        ],
        "EL-CB",
        "Keep separate from general packing/duct tape — verify voltage rating and flame resistance.",
    ),
    (
        "PTFE_TEFLON_TAPE",
        "Thread-Seal / PTFE Teflon Tape",
        [
            "TEFLON TAPE", "PTFE TAPE", "THREAD SEAL TAPE", "PLUMBER TAPE",
            "PIPE SEAL TAPE",
        ],
        "MT-PI / MT-AD",
        "Keep separate from duct/electrical tape — used specifically for threaded pipe joints.",
    ),
    (
        "PIPE_ELBOW_BEND",
        "Pipe Elbow / Bend Fitting",
        ["ELBOW", "PIPE BEND", "BEND 90", "BEND 45", "90 DEG BEND", "45 DEG BEND", "ELBOW 45", "ELBOW 90", "ELEBOW"],
        "MT-PI",
        "Verify pipe material (UPVC/CPVC/GI/DI/HDPE), diameter, and angle (45 vs 90 deg).",
    ),
    (
        "PIPE_COUPLER_COLLAR",
        "Pipe Coupler / Collar / Socket",
        ["PIPE COUPLER", "COUPLER", "COLLAR", "COLER", "COLLER", "PIPE SOCKET", "REDUCER SOCKET", "UNION SOCKET"],
        "MT-PI",
        "Verify pipe material, diameter, and pressure rating (SDR/PN).",
    ),
    (
        "DEWATERING_WATER_PUMP",
        "Water / Dewatering / Submersible Pump",
        ["SUBMERSIBLE PUMP", "DEWATERING PUMP", "WATER PUMP", "SLURRY PUMP", "MONOBLOCK PUMP", "BOREWELL PUMP", "BOARING PUMP", "MOTOR PUMP"],
        "EQ-PU",
        "Verify HP/kW rating, head, discharge size, and single/three phase.",
    ),
    (
        "LIFTING_SLING_BELT",
        "Lifting Sling / Wire Rope / Webbing Belt",
        ["LIFTING BELT", "WEBBING SLING", "WIRE ROPE SLING", "LIFTING SLING", "SILING", "SILLING", "SLING BELT", "POLYESTER SLING"],
        "ME-HW",
        "Verify SWL tonnage capacity and length (safety-critical lifting gear).",
    ),
    (
        "SAFETY_HEAD_PROTECTION",
        "Safety Helmet / Hard Hat",
        ["SAFETY HELMET", "HARD HAT", "HEAD PROTECTION", "HELMET", "INDUSTRIAL HELMET"],
        "SF-PE",
        "Verify ISI/EN grade and color role coding (white/yellow/blue).",
    ),
    (
        "SAFETY_FOOT_PROTECTION",
        "Safety Shoes / Gumboots",
        ["SAFETY SHOES", "SAFETY BOOT", "STEEL TOE SHOE", "GUMBOOT", "GUM BOOT", "WORK BOOT"],
        "SF-PE",
        "Verify shoe size and steel-toe / electrical hazard rating.",
    ),
    (
        "SAFETY_HAND_PROTECTION",
        "Safety / Hand Gloves",
        ["HAND GLOVES", "SAFETY GLOVES", "LEATHER GLOVES", "RUBBER GLOVES", "COTTON GLOVES", "NITRILE GLOVES", "WELDING GLOVES"],
        "SF-PE",
        "Keep electrical shock-proof gloves distinct from cotton/leather handling gloves.",
    ),
    (
        "SAFETY_HI_VIS_VEST",
        "Reflective Safety Jacket / Vest",
        ["SAFETY JACKET", "REFLECTIVE JACKET", "REFLECTIVE VEST", "HI VIS VEST", "HIGH VISIBILITY JACKET", "SAFETY VEST"],
        "SF-PE",
        "Check reflective strip class and fabric weight.",
    ),
    (
        "HAND_SPANNER_WRENCH",
        "Spanner / Wrench Hand Tool",
        ["SPANNER", "WRENCH", "PANNA", "RING SPANNER", "COMBINATION SPANNER", "OPEN END SPANNER", "ADJUSTABLE WRENCH", "PIPE WRENCH"],
        "TL-HT",
        "Verify jaw size (mm/inch) and fixed vs adjustable type.",
    ),
    (
        "CUTTING_GRINDING_DISC",
        "Cutting Wheel / Grinding Disc",
        ["CUTTING WHEEL", "CUTTING DISC", "GRINDING WHEEL", "GRINDING DISC", "CUT OFF WHEEL", "ABRASIVE DISC", "DIAMOND BLADE"],
        "TL-PT",
        "Verify diameter (4/5/7/14 inch) and target material (metal vs stone/concrete).",
    ),
    (
        "WELDING_ELECTRODE_ROD",
        "Welding Electrode / Rod",
        ["WELDING ELECTRODE", "WELDING ROD", "ARC ROD", "E6013", "E7018", "ELECTRODE"],
        "TL-WT",
        "Verify AWS grade (6013/7018/SS) and diameter (2.5/3.15/4 mm).",
    ),
    (
        "ENGINE_LUBE_OIL",
        "Engine / Hydraulic / Lubricating Oil",
        ["ENGINE OIL", "LUBE OIL", "LUBRICATING OIL", "15W40", "20W40", "HYDRAULIC OIL", "HYD OIL", "GEAR OIL", "COMPRESSOR OIL"],
        "MN-LU",
        "Verify viscosity grade (15W40 vs AW68 vs 85W140) and pack size.",
    ),
    (
        "ENGINE_COOLANT",
        "Radiator Coolant / Antifreeze",
        ["COOLANT", "COOLENT", "RADIATOR COOLANT", "ANTIFREEZE", "ENGINE COOLANT"],
        "MN-LU",
        "Verify premixed vs concentrate and OEM color spec.",
    ),
    (
        "VEHICLE_FILTER_ELEMENT",
        "Equipment / Vehicle Filter Element",
        ["OIL FILTER", "AIR FILTER", "FUEL FILTER", "DIESEL FILTER", "HYDRAULIC FILTER", "WATER SEPARATOR", "FILTER ELEMENT", "RETURN FILTER"],
        "SP-HY",
        "Always cross-check exact OEM part number and machine model.",
    ),
    (
        "STORAGE_BATTERY",
        "Automotive / Inverter Storage Battery",
        ["BATTERY", "LEAD ACID BATTERY", "SMF BATTERY", "AUTOMOTIVE BATTERY", "INVERTER BATTERY", "EXIDE", "AMARON", "AMCO", "TATA GREEN", "POWERZONE"],
        "EL-CB / EQ-CE",
        "Verify voltage (12V/24V), Ah capacity, and terminal orientation.",
    ),
    (
        "NETWORK_ROUTER_MODEM",
        "Network Router / Wi-Fi / Modem",
        ["ROUTER", "WIFI ROUTER", "WI-FI ROUTER", "MODEM", "4G ROUTER", "ACCESS POINT", "DONGLE", "NETWORK SWITCH"],
        "AS-IT",
        "Verify LAN ports, dual-band Wi-Fi, or SIM/4G capability.",
    ),
    (
        "CCTV_CAMERA_UNIT",
        "CCTV / Security Surveillance Camera",
        ["CCTV CAMERA", "IP CAMERA", "DOME CAMERA", "BULLET CAMERA", "SECURITY CAMERA", "NVR", "DVR", "SURVEILLANCE CAMERA"],
        "AS-IT",
        "Verify resolution (MP), IP vs analog, and indoor/outdoor rating.",
    ),
    (
        "SEALANT_ADHESIVE",
        "Sealant / Silicone / Epoxy Adhesive",
        ["SEALANT", "SILICON SEALANT", "SILICONE", "EPOXY ADHESIVE", "CONSTRUCTION ADHESIVE", "FEVIKWIK", "FEVICOL", "CRACK SEAL", "GROUT"],
        "MT-AD",
        "Verify base chemistry (silicone, PU, epoxy, cyanoacrylate) and cure type.",
    ),
    (
        "PORTABLE_GENSET",
        "Generator / DG Set",
        ["GENERATOR", "DG SET", "GENSET", "DIESEL GENERATOR", "SILENT GENERATOR", "PORTABLE GENERATOR"],
        "EQ-GN",
        "Verify kVA rating and single/three-phase output.",
    ),
    (
        "MORTAR_PAN_GHAMELA",
        "Mortar Pan / Ghamela / Tagara",
        ["GHAMELA", "TAGARA", "MORTAR PAN", "IRON PAN", "GI GHAMELA", "TASLA"],
        "TL-HT",
        "Verify material (GI/MS/plastic) and gauge/size.",
    ),
]

# =============================================================================
# SEPARATE SCHEME: JNP Machine & Equipment Part Numbering System (`EQXX-YYYYY##`)
# Format: [MASTER:2=EQ][SUB:2][-][PART_NAME_CODE:5][RUN:2] -> 12 chars total
# Regex:  ^EQ[A-Z]{2}-[A-Z0-9]{5}\d{2}$
# =============================================================================

# 16 Official EQ-12 Sub-Category Codes: (sub_code, excel_name, standard_name)
EQ_PART_SUB_CATEGORIES: list[tuple[str, str, str]] = [
    ("EN", "ENGINE", "ENGINE"),
    ("HY", "HYDRULIC", "HYDRAULIC"),
    ("TR", "TRANSMISSION", "TRANSMISSION"),
    ("AX", "AXLE", "AXLE"),
    ("GR", "GEAR", "GEAR"),
    ("BR", "BREAK", "BRAKE"),
    ("CL", "COOLANT", "COOLANT"),
    ("TY", "TYRE", "TYRE"),
    ("FL", "FILTER", "FILTER"),
    ("TH", "TOOTH", "TOOTH"),
    ("SC", "SIDE CUTTER", "SIDE CUTTER"),
    ("SK", "CUTTER KIT", "CUTTER KIT"),
    ("BT", "BATTERY", "BATTERY"),
    ("GS", "GREASE", "GREASE"),
    ("MN", "MAINTENANCE", "MAINTENANCE"),
    ("RA", "RADIATOR", "RADIATOR"),
]

EQ_PART_SUB_MAP: dict[str, str] = {sub: std for sub, _raw, std in EQ_PART_SUB_CATEGORIES}

EQ_PART_BRAND_PREFIXES: dict[str, str] = {
    "TH": "Tata Hitachi",
    "J": "JCB",
    "K": "Komatsu",
    "T": "Tata (non-Hitachi)",
}

# Complete 61-part reference catalog from JNP Equipment Part Numbering sheet
# Tuple: (part_no, part_name, sub_code, name_code, run_no, ref_status, sign_off, note)
EQ_PART_REFERENCE_CATALOG: list[tuple[str, str, str, str, str, str, str, str]] = [
    # EN — ENGINE (2)
    ("EQEN-OIL4001", "15W40 JCB ENGINE OIL #MAX", "EN", "OIL40", "01", "DONE", "", ""),
    ("EQEN-THHDO01", "TATA HITACHI PREMIUM HD OIL", "EN", "THHDO", "01", "DONE", "", "Short Name mismatch in sheet (TATA-HDOIL vs TH-THHDO01)"),
    # HY — HYDRAULIC (1)
    ("EQHY-OIL4601", "JCB ENKLO 46 OIL", "HY", "OIL46", "01", "DONE", "ABHISHEK 05/10/2026", "Source spelling: HYDRULIC"),
    # TR — TRANSMISSION (1)
    ("EQTR-OILTR01", "JCB TRANSMISSION OIL PLUS", "TR", "OILTR", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    # AX — AXLE (1)
    ("EQAX-OILAX01", "REAR AXLE OIL", "AX", "OILAX", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    # GR — GEAR (2)
    ("EQGR-GROIL01", "JCB GEAR OIL", "GR", "GROIL", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQGR-THGRO01", "TATA HITACHI GEAR OIL", "GR", "THGRO", "01", "PENDING", "", "Blank status in top log"),
    # BR — BRAKE (1)
    ("EQBR-BROIL01", "BRAKE OIL", "BR", "BROIL", "01", "DONE", "ABHISHEK 05/10/2026", "Source spelling: BREAK OIL"),
    # CL — COOLANT (2)
    ("EQCL-CLW4001", "JCB COOLANT WATER", "CL", "CLW40", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQCL-THCLW01", "TATA HITACHI COOLANT WATER", "CL", "THCLW", "01", "PENDING", "", "Blank status in top log"),
    # TY — TYRE (4)
    ("EQTY-N091601", "NEW TYRE 9.00-16", "TY", "N0916", "01", "DONE", "ABHISHEK 05/10/2026", "Source spelling: NEW TYER 9.00-16"),
    ("EQTY-N142501", "NEW TYRE 14.00-25", "TY", "N1425", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQTY-R091601", "REMOULD TYRE 9.00-16", "TY", "R0916", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQTY-R142501", "REMOULD TYRE 14.00-25", "TY", "R1425", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    # FL — FILTER (38)
    ("EQFL-JFK5001", "JCB FILTER KIT (500HR) Y-12/22", "FL", "JFK50", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQFL-JFK5002", "JCB FILTER KIT (500HR) Y-23/24", "FL", "JFK50", "02", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQFL-JFK1001", "JCB FILTER KIT (1000HR) Y-12/22", "FL", "JFK10", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQFL-JFK1002", "JCB FILTER KIT (1000HR) Y-23/24", "FL", "JFK10", "02", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQFL-KFK5001", "KOMATSU FILTER KIT (500HR)", "FL", "KFK50", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQFL-KFK1001", "KOMATSU FILTER KIT (1000HR)", "FL", "KFK10", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    ("EQFL-TFK2501", "TATA FILTER KIT (250HR)", "FL", "TFK25", "01", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-TFK5001", "TATA FILTER KIT (500HR)", "FL", "TFK50", "01", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-TFK1001", "TATA FILTER KIT (1000HR)", "FL", "TFK10", "01", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THK2501", "TATA HITACHI FILTER KIT (250HR)-01", "FL", "THK25", "01", "DONE", "ABHISHEK 21/10/2026", "Top log only in Excel"),
    ("EQFL-THK5001", "TATA HITACHI FILTER KIT (500HR)-01", "FL", "THK50", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THK1001", "TATA HITACHI FILTER KIT (1000HR)-01", "FL", "THK10", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THK1501", "TATA HITACHI FILTER KIT (1500HR)-01", "FL", "THK15", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THEOF01", "TATA HITACHI ENGINE OIL FILTER-01", "FL", "THEOF", "01", "DIFFERENT", "ABHISHEK 21/10/2026", "Flagged Different in sheet — verify physical/ERP spec"),
    ("EQFL-THFUE01", "TATA HITACHI FUEL FILTER-01", "FL", "THFUE", "01", "DIFFERENT", "ABHISHEK 21/10/2026", "Flagged Different in sheet — verify physical/ERP spec"),
    ("EQFL-THFWS01", "TATA HITACHI FUEL WATER SEPARATOR-01", "FL", "THFWS", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THFST01", "TATA HITACHI FUEL STRAINER-01", "FL", "THFST", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THAFI01", "TATA HITACHI AIR FILTER INNER-01", "FL", "THAFI", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THAFO01", "TATA HITACHI AIR FILTER OUTER-01", "FL", "THAFO", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THACF01", "TATA HITACHI AC FILTER-01", "FL", "THACF", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THHPF01", "TATA HITACHI HYD PILOT FILTER-01", "FL", "THHPF", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THHRF01", "TATA HITACHI HYD RETURN FILTER-01", "FL", "THHRF", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THHSF01", "TATA HITACHI HYD SUCTION FILTER-01", "FL", "THHSF", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THHBR01", "TATA HITACHI HYD BREATHER-01", "FL", "THHBR", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THK5002", "TATA HITACHI FILTER KIT (500HR)-02", "FL", "THK50", "02", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THK1002", "TATA HITACHI FILTER KIT (1000HR)-02", "FL", "THK10", "02", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THK1502", "TATA HITACHI FILTER KIT (1500HR)-02", "FL", "THK15", "02", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THEOF02", "TATA HITACHI ENGINE OIL FILTER-02", "FL", "THEOF", "02", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THFUE02", "TATA HITACHI FUEL FILTER-02", "FL", "THFUE", "02", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THFWS02", "TATA HITACHI FUEL WATER SEPARATOR-02", "FL", "THFWS", "02", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQFL-THFST02", "TATA HITACHI FUEL STRAINER-02", "FL", "THFST", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THAFI02", "TATA HITACHI AIR FILTER INNER-02", "FL", "THAFI", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THAFO02", "TATA HITACHI AIR FILTER OUTER-02", "FL", "THAFO", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THACF02", "TATA HITACHI AC FILTER-02", "FL", "THACF", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THHPF02", "TATA HITACHI HYD PILOT FILTER-02", "FL", "THHPF", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THHRF02", "TATA HITACHI HYD RETURN FILTER-02", "FL", "THHRF", "02", "GROUPED_ONLY", "", "Source typo: -N02"),
    ("EQFL-THHSF02", "TATA HITACHI HYD SUCTION FILTER-02", "FL", "THHSF", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    ("EQFL-THHBR02", "TATA HITACHI HYD BREATHER-02", "FL", "THHBR", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    # TH — TOOTH (1)
    ("EQTH-J00TH01", "JCB TOOTH", "TH", "J00TH", "01", "PENDING", "", "TH in pos 3-4 means TOOTH (not Tata Hitachi)"),
    # SC — SIDE CUTTER (1)
    ("EQSC-J00SC01", "JCB SIDE CUTTER", "SC", "J00SC", "01", "PENDING", "", "Blank status in top log"),
    # SK — CUTTER KIT (1)
    ("EQSK-J0SCK01", "JCB CUTTER KIT", "SK", "J0SCK", "01", "PENDING", "", "Blank status in top log"),
    # BT — BATTERY (1)
    ("EQBT-130AP01", "BATTERY 130AMP", "BT", "130AP", "01", "DONE", "ABHISHEK 05/10/2026", ""),
    # GS — GREASE (2)
    ("EQGS-THSBG01", "TATA HITACHI SWING BEARING GREASE-01", "GS", "THSBG", "01", "DONE", "ABHISHEK 21/10/2026", "Source spelling: BREARING"),
    ("EQGS-THSBG02", "TATA HITACHI SWING BEARING GREASE-02", "GS", "THSBG", "02", "GROUPED_ONLY", "", "Source spelling: BREARING; grouped block only"),
    # MN — MAINTENANCE (2)
    ("EQMN-THRAD01", "TATA HITACHI RADIWASH-01", "MN", "THRAD", "01", "DONE", "ABHISHEK 21/10/2026", ""),
    ("EQMN-THRAD02", "TATA HITACHI RADIWASH-02", "MN", "THRAD", "02", "GROUPED_ONLY", "", "Grouped block only in Excel"),
    # RA — RADIATOR (1)
    ("EQRA-THR2101", "TATA HITACHI 210 SUPER RADIATOR", "RA", "THR21", "01", "DONE", "ABHISHEK 26/12/2026", ""),
]
