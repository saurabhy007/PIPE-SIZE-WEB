SIZE_NORMALIZE = {
    "12.7/6.4": "12/6", "12/6": "12/6",
    "15.9/9.5": "15/9", "15/9": "15/9",
    "19.1/9.5": "19/9", "19/9": "19/9",
    "19.1/12.7": "19/12", "19/12": "19/12",
    "22.2/9.5": "22/9", "22/9": "22/9",
    "22.2/12.7": "22/12", "22/12": "22/12",
    "25.4/12.7": "25/12", "25/12": "25/12",
    "28.6/12.7": "28/12", "28/12": "28/12",
    "28.6/15.9": "28/15", "28/15": "28/15",
    "31.8/15.9": "31/15", "31/15": "31/15",
    "31.8/19.1": "31/19", "31/19": "31/19",
    "34.9/15.9": "34/15", "34/15": "34/15",
    "34.9/19.1": "34/19", "34/19": "34/19",
    "38.1/22.2": "38/22", "38/22": "38/22",
    "41.3/19.1": "41/19", "41/19": "41/19",
    "41.3/22.2": "41/22", "41/22": "41/22",
    "44.5/22.2": "44.5/22", "44.5/22": "44.5/22",
}

UPSIZE_MAP = {
    "12/6": "15/9",
    "15/9": "19/9",
    "19/9": "22/9",
    "19/12": "22/12",
    "22/9": "25/12",
    "22/12": "28/12",
    "25/12": "28/15",
    "28/12": "31/15",
    "28/15": "31/19",
    "31/15": "34/15",
    "31/19": "34/19",
    "34/15": "38/22",
    "34/19": "38/22",
    "38/22": "41/22",
    "41/19": "41/22",
    "41/22": "44.5/22",
}

def normalize_pipe(raw_str: str) -> str:
    clean = raw_str.strip().replace(" ", "")
    return SIZE_NORMALIZE.get(clean, clean)

def get_idu_pipe_size(ci: float, dist_from_first_refnet: float = 0.0) -> str:
    if ci <= 50:
        base = "12/6"
    elif ci <= 140:
        base = "15/9"
    elif ci <= 200:
        base = "19/9"
    elif ci <= 250:
        base = "22/9"
    elif ci <= 400:
        base = "28/12"
    else:
        base = "28/15"

    if dist_from_first_refnet > 40 and ci in (125, 140, 170, 200):
        return UPSIZE_MAP.get(base, base)
    return base

def get_branch_pipe_size(ci: float, branch_gt_40m: bool = False) -> str:
    if ci <= 149:
        base = "15/9"
    elif ci <= 199:
        base = "19/9"
    elif ci <= 289:
        base = "22/9"
    elif ci <= 419:
        base = "28/12"
    elif ci <= 639:
        base = "28/15"
    elif ci <= 919:
        base = "34/19"
    else:
        base = "41/19"

    if branch_gt_40m:
        return UPSIZE_MAP.get(base, base)
    return base

def get_refnet_model(ci: float, system_type: str = "VRV ALPHA") -> str:
    suffix = "T6" if system_type == "VRV S" else "T"
    if ci <= 199:
        return f"KHRP26A22{suffix}"
    elif ci <= 289:
        return "KHRP26A33T"
    elif ci <= 639:
        return f"KHRP26A72{suffix}"
    else:
        return "KHRP26A73T+KHRP26MTP"

def get_first_refnet_model(odu_hp: int, system_type: str = "VRV ALPHA") -> str:
    if system_type == "VRV S":
        if odu_hp <= 6:
            return "KHRP26A22T6"
        elif odu_hp <= 10:
            return "KHRP26A33T6"
        else:
            return "KHRP26A72T6"
    else:
        if odu_hp <= 10:
            return "KHRP26A33T"
        elif odu_hp <= 22:
            return "KHRP26A72T"
        else:
            return "KHRP26A73T+KHRP26MTP"

def get_main_pipe_size(odu_hp: int, total_eq_len: float, system_type: str = "VRV ALPHA") -> str:
    above_90 = total_eq_len > 90
    if system_type == "VRV S":
        if odu_hp in (4, 5):
            return "NOT ALLOWED (>70m)" if total_eq_len > 70 else "15/9"
        elif odu_hp == 6:
            return "22/9" if above_90 else "19/9"
        elif odu_hp == 8:
            return "22/12" if above_90 else "19/9"
        elif odu_hp == 10:
            return "25/12" if above_90 else "22/9"
        elif odu_hp == 12:
            return "28/15" if above_90 else "25/12"
        return "UNKNOWN ODU HP"

    if odu_hp in (6, 8):
        return "22/12" if above_90 else "19/9"
    elif odu_hp == 10:
        return "25/12" if above_90 else "22/9"
    elif odu_hp in (12, 14):
        return "28/15" if above_90 else "28/12"
    elif odu_hp == 16:
        return "31/15" if above_90 else "28/12"
    elif odu_hp in (18, 20, 22):
        return "31/19" if above_90 else "28/15"
    elif odu_hp == 24:
        return "34/19" if above_90 else "34/15"
    elif 26 <= odu_hp <= 34:
        return "38/22" if above_90 else "34/19"
    elif 36 <= odu_hp <= 66:
        return "41/22" if above_90 else "41/19"
    elif 68 <= odu_hp <= 72:
        return "44.5/22" if above_90 else "41/19"
    elif 74 <= odu_hp <= 78:
        return "44.5/22" if above_90 else "41/22"
    return "UNKNOWN ODU HP"
