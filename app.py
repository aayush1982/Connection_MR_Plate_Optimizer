import streamlit as st
import pandas as pd
import math

DENSITY = 7850  # kg/m³

def standard_plate_options_for_thickness(t):
    if t <= 45:
        widths  = [1500, 2000, 2200, 2500]
        lengths = [10000, 10500, 11000, 11500, 12000]
    else:
        widths  = list(range(1000, 2500, 50))
        lengths = list(range(5000, 12000, 50))
    return widths, lengths

def plate_weight_kg(thk_mm, w_mm, l_mm):
    area_m2 = (w_mm * l_mm) / 1_000_000  # mm² → m²
    thk_m   = thk_mm / 1000              # mm → m
    volume  = area_m2 * thk_m            # m³
    return volume * DENSITY              # kg

def pick_best_option(req_wt, thk_mm, catalog_df):
    # catalog_df columns: ['Thickness(mm)', 'Width(mm)', 'Length(mm)']
    # Filter for this thickness if custom catalog given, else use default.
    options = []

    if catalog_df is not None:
        sub = catalog_df[catalog_df['Thickness(mm)'] == thk_mm]
        if len(sub) > 0:
            for _,r in sub.iterrows():
                w = int(r['Width(mm)'])
                L = int(r['Length(mm)'])
                options.append((w,L))
    if not options:
        # Fall back to default sizes
        widths, lengths = standard_plate_options_for_thickness(thk_mm)
        for w in widths:
            for L in lengths:
                options.append((w,L))

    best = None
    for (w,L) in options:
        pw = plate_weight_kg(thk_mm, w, L)
        plates_needed = math.ceil(req_wt / pw)
        total_wt = plates_needed * pw
        extra = total_wt - req_wt
        pct_extra = extra / req_wt if req_wt > 0 else 0

        cand = {
            "Thickness(mm)": thk_mm,
            "Req_Wt(kg)": req_wt,
            "Width(mm)": w,
            "Length(mm)": L,
            "Plate_Wt(kg_per_plate)": pw,
            "Plates_To_Order": plates_needed,
            "Ordered_Wt(kg)": total_wt,
            "Extra_Wt(kg)": extra,
            "Pct_Extra": pct_extra,
        }

        if best is None:
            best = cand
        else:
            # compare by %extra, then by plates_needed, then by width desc
            if (
                cand["Pct_Extra"] < best["Pct_Extra"] or
                (
                    abs(cand["Pct_Extra"] - best["Pct_Extra"]) < 1e-9
                    and cand["Plates_To_Order"] < best["Plates_To_Order"]
                ) or
                (
                    abs(cand["Pct_Extra"] - best["Pct_Extra"]) < 1e-9
                    and cand["Plates_To_Order"] == best["Plates_To_Order"]
                    and cand["Width(mm)"] > best["Width(mm)"]
                )
            ):
                best = cand

    return best

def main():
    st.set_page_config(page_title="Connection MR Plate Ordering", layout="wide")

    st.title("Connection MR → Plate Ordering Optimizer")

    st.sidebar.header("Upload Inputs")
    conn_file = st.sidebar.file_uploader("Upload Connection MR Excel", type=["xlsx"])
    mill_file = st.sidebar.file_uploader("Optional: Upload Mill Standard Plate Sizes Excel", type=["xlsx"])

    if conn_file is None:
        st.info("Upload the engineering MR (sheet 'Connection').")
        return

    # Read MR
    df_conn = pd.read_excel(conn_file, sheet_name="Connection")

    # clean thickness: PL10 → 10
    df_conn["Thickness_mm"] = (
        df_conn["Thickness"]
        .astype(str)
        .str.upper()
        .str.replace("PL","", regex=False)
        .astype(float)
        .astype(int)
    )

    # group by thickness (in case repeated rows for same PL10 etc.)
    grouped = (
        df_conn
        .groupby("Thickness_mm", as_index=False)
        .agg({"Weight (kg)": "sum"})
        .rename(columns={"Weight (kg)": "Req_Wt(kg)"})
    )

    # Read custom mill catalog if given
    catalog_df = None
    if mill_file is not None:
        catalog_df = pd.read_excel(mill_file, sheet_name=0)
        # We expect columns: Thickness(mm), Width(mm), Length(mm)
        # We'll coerce:
        catalog_df["Thickness(mm)"] = catalog_df["Thickness(mm)"].astype(int)
        catalog_df["Width(mm)"] = catalog_df["Width(mm)"].astype(int)
        catalog_df["Length(mm)"] = catalog_df["Length(mm)"].astype(int)

    results = []
    for _, row in grouped.iterrows():
        thk = int(row["Thickness_mm"])
        req = float(row["Req_Wt(kg)"])
        best = pick_best_option(req, thk, catalog_df)
        results.append(best)

    result_df = pd.DataFrame(results)

    # summary
    total_mr = grouped["Req_Wt(kg)"].sum()
    total_order = result_df["Ordered_Wt(kg)"].sum()
    extra_total = total_order - total_mr
    pct_extra_total = (extra_total / total_mr * 100) if total_mr > 0 else 0

    # KPI cards
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total MR Weight (kg)", f"{total_mr:,.1f}")
    col2.metric("Total Ordered Plate Weight (kg)", f"{total_order:,.1f}")
    col3.metric("Extra Weight (kg)", f"{extra_total:,.1f}")
    col4.metric("% Extra", f"{pct_extra_total:,.2f}%")

    # Main table
    st.subheader("Suggested Ordering Plan")
    # nicer display
    display_df = result_df.copy()
    display_df["Chosen Plate (mm)"] = (
        display_df["Width(mm)"].astype(str)
        + " x " +
        display_df["Length(mm)"].astype(str)
    )
    display_df = display_df[[
        "Thickness(mm)",
        "Req_Wt(kg)",
        "Chosen Plate (mm)",
        "Plate_Wt(kg_per_plate)",
        "Plates_To_Order",
        "Ordered_Wt(kg)",
        "Extra_Wt(kg)",
        "Pct_Extra",
    ]]
    display_df["Pct_Extra"] = display_df["Pct_Extra"] * 100

    st.dataframe(display_df.style.format({
        "Req_Wt(kg)": "{:,.1f}",
        "Plate_Wt(kg_per_plate)": "{:,.1f}",
        "Ordered_Wt(kg)": "{:,.1f}",
        "Extra_Wt(kg)": "{:,.1f}",
        "Pct_Extra": "{:,.2f}",
    }), use_container_width=True)

    # Download button
    out_xlsx = pd.ExcelWriter("connection_order_plan.xlsx", engine="xlsxwriter")
    display_df.to_excel(out_xlsx, sheet_name="OrderPlan", index=False)
    summary_df = pd.DataFrame({
        "Metric": ["Total MR Weight (kg)", "Total Ordered Plate Weight (kg)", "Extra Weight (kg)", "% Extra"],
        "Value": [total_mr, total_order, extra_total, pct_extra_total],
    })
    summary_df.to_excel(out_xlsx, sheet_name="Summary", index=False)
    out_xlsx.close()

    with open("connection_order_plan.xlsx", "rb") as f:
        st.download_button(
            label="Download Order Plan Excel",
            data=f,
            file_name="connection_order_plan.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    # Expanders for traceability
    with st.expander("Input Preview — Connection MR"):
        st.dataframe(df_conn, use_container_width=True)

    with st.expander("Grouped Requirement by Thickness"):
        st.dataframe(grouped, use_container_width=True)

    if catalog_df is not None:
        with st.expander("Mill Catalog Used"):
            st.dataframe(catalog_df, use_container_width=True)

if __name__ == "__main__":
    main()
