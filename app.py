import os
import re
import io
import subprocess
import tempfile
import ezdxf
import pandas as pd
import streamlit as st
from scipy.spatial import KDTree
from vrv_rules import (
    normalize_pipe,
    get_idu_pipe_size,
    get_branch_pipe_size,
    get_refnet_model,
    get_first_refnet_model,
    get_main_pipe_size,
)

st.set_page_config(page_title="Daikin VRV Piping Auditor", layout="wide")
st.title("Daikin VRV Alpha / VRV S — CAD Piping & Refnet Auditor")

st.sidebar.header("1. System Parameters")
system_type = st.sidebar.selectbox("Daikin Series", ["VRV ALPHA", "VRV S"])
odu_hp = st.sidebar.number_input("Total System ODU Capacity (HP)", min_value=4, max_value=78, value=52, step=2)
total_eq_len = st.sidebar.number_input("ODU to Farthest IDU Eq. Length (Rmt)", min_value=5.0, max_value=250.0, value=65.0)
branch_gt_40m = st.sidebar.checkbox("1st Refnet to Farthest IDU > 40 Rmt?", value=False)
oda_path = st.sidebar.text_input(
    "ODA File Converter Path (for .dwg upload)",
    value=r"C:\Program Files\ODA\ODAFileConverter\ODAFileConverter.exe"
)

def convert_dwg_to_dxf(dwg_bytes: bytes, filename: str, converter_exe: str) -> str:
    temp_dir = tempfile.mkdtemp()
    in_dir = os.path.join(temp_dir, "in")
    out_dir = os.path.join(temp_dir, "out")
    os.makedirs(in_dir)
    os.makedirs(out_dir)

    dwg_file = os.path.join(in_dir, filename)
    with open(dwg_file, "wb") as f:
        f.write(dwg_bytes)

    if not os.path.exists(converter_exe):
        raise FileNotFoundError(
            "ODA File Converter not found. Install free ODA File Converter or upload a .dxf file directly."
        )

    subprocess.run([converter_exe, in_dir, out_dir, "ACAD2018", "DXF", "0", "1"], check=True)
    dxf_name = os.path.splitext(filename)[0] + ".dxf"
    return os.path.join(out_dir, dxf_name)

def extract_text_entities(msp):
    items = []
    for e in msp.query("TEXT MTEXT"):
        raw = e.dxf.text if e.dxftype() == "TEXT" else e.text
        clean = re.sub(r"\{\\[^;]+;|[{}]", "", raw).replace("\\P", " ").strip()
        pt = (e.dxf.insert.x, e.dxf.insert.y)
        items.append({"text": clean, "x": pt[0], "y": pt[1], "layer": e.dxf.layer})
    return items

def mark_error_in_cad(msp, x: float, y: float, label: str):
    msp.add_circle((x, y), radius=350, dxfattribs={"layer": "VRV_ERRORS", "color": 1})
    msp.add_text(
        label,
        dxfattribs={"layer": "VRV_ERRORS", "color": 1, "height": 150, "insert": (x + 380, y)}
    )

def audit_dxf(dxf_path: str):
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()

    if "VRV_ERRORS" not in doc.layers:
        doc.layers.add("VRV_ERRORS", color=1)

    texts = extract_text_entities(msp)
    if not texts:
        return pd.DataFrame(), doc

    coords = [(t["x"], t["y"]) for t in texts]
    tree = KDTree(coords)

    ci_pattern = re.compile(r"\b(\d{2,4})\s*CI\b", re.IGNORECASE)
    pipe_pattern = re.compile(r"\b(\d{2}(?:\.\d)?\s*/\s*\d{1,2}(?:\.\d)?)\b")
    refnet_pattern = re.compile(r"\b(KHRP26A\d{2}T6?|22T6?|33T6?|72T6?|73T\s*\+\s*TP|72\s*TP)\b", re.IGNORECASE)
    hp_sum_pattern = re.compile(r"(\d+)\s*HP\s*\(\s*(\d+)\s*HP\s*\+\s*(\d+)\s*HP\s*\)", re.IGNORECASE)

    errors = []
    err_idx = 1

    for t in texts:
        m = hp_sum_pattern.search(t["text"])
        if m:
            declared, u1, u2 = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if declared != (u1 + u2):
                errors.append({
                    "Error ID": f"ERR-{err_idx:02d}",
                    "Category": "ODU Capacity Typo",
                    "X": round(t["x"], 1),
                    "Y": round(t["y"], 1),
                    "Detected Text": t["text"],
                    "Found Value": f"{declared} HP",
                    "Required Value": f"{u1 + u2} HP ({u1}+{u2})",
                    "Rule": "ODU combination sum mismatch"
                })
                mark_error_in_cad(msp, t["x"], t["y"], f"ERR-{err_idx:02d}: Should be {u1+u2} HP")
                err_idx += 1

    xs = [c[0] for c in coords]
    search_radius = max((max(xs) - min(xs)) * 0.025, 150.0)

    for idx, t in enumerate(texts):
        ci_match = ci_pattern.search(t["text"])
        if not ci_match:
            continue

        ci_val = int(ci_match.group(1))
        nearby_indices = tree.query_ball_point([t["x"], t["y"]], r=search_radius)

        found_pipe = None
        found_refnet = None
        for n_i in nearby_indices:
            ntext = texts[n_i]["text"]
            pm = pipe_pattern.search(ntext)
            if pm and not found_pipe:
                found_pipe = normalize_pipe(pm.group(1))
            rm = refnet_pattern.search(ntext)
            if rm and not found_refnet:
                found_refnet = rm.group(1).upper().replace(" ", "")

        if found_pipe:
            is_single_idu = ci_val in [20, 25, 32, 40, 50, 63, 71, 80, 90, 100, 125, 140, 170, 200, 250, 400, 500] and not found_refnet
            expected_pipe = (
                get_idu_pipe_size(ci_val, 45.0 if branch_gt_40m else 0.0)
                if is_single_idu
                else get_branch_pipe_size(ci_val, branch_gt_40m)
            )
            if found_pipe != expected_pipe:
                errors.append({
                    "Error ID": f"ERR-{err_idx:02d}",
                    "Category": "IDU Pipe Size" if is_single_idu else "Branch Pipe Size",
                    "X": round(t["x"], 1),
                    "Y": round(t["y"], 1),
                    "Detected Text": f"{ci_val} CI | Pipe {found_pipe}",
                    "Found Value": found_pipe,
                    "Required Value": expected_pipe,
                    "Rule": f"{system_type} CI={ci_val} (>40m={branch_gt_40m})"
                })
                mark_error_in_cad(msp, t["x"], t["y"], f"ERR-{err_idx:02d}: Use {expected_pipe}")
                err_idx += 1

        if found_refnet:
            expected_refnet = get_refnet_model(ci_val, system_type)
            short_expected = expected_refnet.replace("KHRP26A", "")
            if short_expected not in found_refnet and found_refnet not in expected_refnet:
                errors.append({
                    "Error ID": f"ERR-{err_idx:02d}",
                    "Category": "Refnet Selection",
                    "X": round(t["x"], 1),
                    "Y": round(t["y"], 1),
                    "Detected Text": f"{ci_val} CI | Refnet {found_refnet}",
                    "Found Value": found_refnet,
                    "Required Value": expected_refnet,
                    "Rule": f"{system_type} Refnet for CI={ci_val}"
                })
                mark_error_in_cad(msp, t["x"], t["y"], f"ERR-{err_idx:02d}: Use {expected_refnet}")
                err_idx += 1

    return pd.DataFrame(errors), doc

st.info(
    f"**Active Main Line Rule ({system_type} — {odu_hp} HP — {total_eq_len} Rmt):** "
    f"Required Main Pipe = **{get_main_pipe_size(odu_hp, total_eq_len, system_type)}** | "
    f"Required 1st Refnet = **{get_first_refnet_model(odu_hp, system_type)}**"
)

uploaded_file = st.file_uploader("Upload 2D HVAC Drawing (.dwg or .dxf)", type=["dwg", "dxf"])

if uploaded_file:
    with st.spinner("Analyzing VRV piping network..."):
        try:
            if uploaded_file.name.lower().endswith(".dwg"):
                dxf_path = convert_dwg_to_dxf(uploaded_file.read(), uploaded_file.name, oda_path)
            else:
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".dxf")
                tmp.write(uploaded_file.read())
                tmp.close()
                dxf_path = tmp.name

            df_errors, updated_doc = audit_dxf(dxf_path)

            if df_errors.empty:
                st.success("No pipe or Refnet sizing errors detected!")
            else:
                st.error(f"Found {len(df_errors)} potential sizing or labeling error(s):")
                st.dataframe(df_errors, use_container_width=True)

                col1, col2 = st.columns(2)
                with col1:
                    excel_buf = io.BytesIO()
                    df_errors.to_excel(excel_buf, index=False)
                    st.download_button(
                        "Download Error Report (.xlsx)",
                        data=excel_buf.getvalue(),
                        file_name="VRV_Audit_Report.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )

                with col2:
                    dxf_stream = io.StringIO()
                    updated_doc.write(dxf_stream)
                    st.download_button(
                        "Download Annotated CAD Drawing (.dxf)",
                        data=dxf_stream.getvalue().encode("utf-8"),
                        file_name=f"CHECKED_{os.path.splitext(uploaded_file.name)[0]}.dxf",
                        mime="application/dxf",
                    )
        except Exception as e:
            st.exception(e)
