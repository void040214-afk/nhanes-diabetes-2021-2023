"""Write the formatted Excel review workbook that accompanies the CSV release.

Sheets: Summary, Data_Dictionary, Data_Quality, BRFSS_Crosswalk, Baseline_Results,
Sample_Rows. The CSVs remain the canonical artefacts; this is a reviewer-friendly view.
"""

from __future__ import annotations

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from nhanes_common import DATA, REPORTS, ROOT

WORKBOOK = ROOT / "NHANES_Diabetes_Dataset_Review.xlsx"
HEADER_FILL = PatternFill("solid", start_color="1F3864")
HEADER_FONT = Font(color="FFFFFF", bold=True)
TITLE_FONT = Font(size=14, bold=True, color="1F3864")
SAMPLE_ROWS = 200


def summary_sheet(model: pd.DataFrame, brfss: pd.DataFrame) -> pd.DataFrame:
    status = model["glycemic_status"].value_counts()
    rows = [
        ("Source", "NHANES August 2021 - August 2023 (cycle L), CDC/NCHS"),
        ("Population", "Adults aged 18+ with a valid HbA1c and a usable diabetes questionnaire response"),
        ("Participants", f"{len(model):,}"),
        ("Columns", f"{model.shape[1]}"),
        ("Predictors", "77"),
        ("Targets", "diabetes, diabetes_diagnosed, diabetes_undiagnosed, glycemic_status"),
        ("Survey design variables", "5 (MEC, interview and fasting weights, strata, PSU)"),
        ("", ""),
        ("Diabetes cases", f"{int(model['diabetes'].sum()):,}"),
        ("Diabetes prevalence (unweighted)", f"{model['diabetes'].mean():.1%}"),
        ("Diagnosed", f"{int(model['diabetes_diagnosed'].sum()):,}"),
        ("Undiagnosed (lab positive, never told)", f"{int(model['diabetes_undiagnosed'].sum()):,}"),
        ("Normal glycaemia", f"{int(status.get(0, 0)):,}"),
        ("Prediabetes", f"{int(status.get(1, 0)):,}"),
        ("", ""),
        ("Outcome definition", "HbA1c >= 6.5% OR fasting glucose >= 126 mg/dL OR reported physician diagnosis"),
        ("Leakage control", "HbA1c, glucose, insulin, HOMA-IR and DIQ codes are confined to the audit table"),
        ("BRFSS-harmonised view", f"{brfss.shape[0]:,} rows x {brfss.shape[1]} columns"),
        ("Median age (years)", f"{model['age_years'].median():.0f}"),
        ("Female share", f"{model['sex'].eq('female').mean():.1%}"),
        ("Median BMI (kg/m2)", f"{model['bmi_kg_m2'].median():.1f}"),
        ("Columns with no missing values", f"{int(model.notna().all().sum())}"),
        ("Largest missing block", "fasting subsample lipids, about 47%, by design"),
        ("", ""),
        ("Licence", "Data: U.S. public domain (CC0). Code: MIT."),
        ("Intended use", "Research and teaching. Not a diagnostic instrument."),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Value"])


def write_sheet(writer: pd.ExcelWriter, name: str, frame: pd.DataFrame, title: str) -> None:
    frame.to_excel(writer, sheet_name=name, index=False, startrow=2)
    sheet = writer.sheets[name]

    sheet["A1"] = title
    sheet["A1"].font = TITLE_FONT

    for index, column in enumerate(frame.columns, start=1):
        cell = sheet.cell(row=3, column=index)
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        widest = max([len(str(column))] + [len(str(v)) for v in frame[column].head(400)])
        sheet.column_dimensions[get_column_letter(index)].width = min(max(widest + 2, 12), 60)

    sheet.freeze_panes = "A4"
    sheet.auto_filter.ref = sheet.dimensions


def main() -> None:
    model = pd.read_csv(DATA / "nhanes_diabetes_2021_2023.csv")
    brfss = pd.read_csv(DATA / "nhanes_diabetes_brfss_harmonized.csv")

    sheets = {
        "Summary": (summary_sheet(model, brfss), "NHANES 2021-2023 Diabetes Classification Dataset"),
        "Data_Dictionary": (pd.read_csv(DATA / "data_dictionary.csv"), "Codebook, all 88 columns"),
        "Data_Quality": (pd.read_csv(DATA / "data_quality_report.csv"), "Missingness and cardinality"),
        "BRFSS_Crosswalk": (pd.read_csv(DATA / "brfss_nhanes_crosswalk.csv"),
                            "Mapping to CDC Diabetes Health Indicators (UCI id 891)"),
        "Sample_Rows": (model.head(SAMPLE_ROWS), f"First {SAMPLE_ROWS} rows of the main dataset"),
        "BRFSS_Sample_Rows": (brfss.head(SAMPLE_ROWS), f"First {SAMPLE_ROWS} rows of the harmonised view"),
    }

    metrics = REPORTS / "baseline_metrics.csv"
    if metrics.exists():
        sheets["Baseline_Results"] = (pd.read_csv(metrics), "Reference model scores, 5-fold cross-validation")

    with pd.ExcelWriter(WORKBOOK, engine="openpyxl") as writer:
        for name, (frame, title) in sheets.items():
            write_sheet(writer, name, frame, title)

    print(f"wrote {WORKBOOK} ({len(sheets)} sheets)")


if __name__ == "__main__":
    main()
