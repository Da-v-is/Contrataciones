"""Pipeline de minería de datos para SEACE (adjudicaciones públicas).

Objetivo:
- Cargar automáticamente los ZIP mensuales.
- Construir un DataFrame maestro de adjudicaciones (df_adjudicaciones).
- Preparar un DataFrame para modelado (df_modelado).
- Generar análisis exploratorio, calidad de datos y visualizaciones.

Estructura real detectada en los ZIP:
- records.csv: metadatos de procesos/tender.
- com_awards.csv: adjudicaciones (monto, moneda, fecha).
- com_awa_suppliers.csv: proveedores por adjudicación.
- com_awa_items.csv: items por adjudicación.
- com_contracts.csv: contratos asociados.
- com_parties.csv: entidades/proveedores/parties.
"""

from __future__ import annotations

import glob
import os
import re
import tempfile
import warnings
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple

import chardet
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

warnings.filterwarnings("ignore", category=FutureWarning)


# ------------------------------------------------------------
# Configuración base
# ------------------------------------------------------------
DATA_DIR = Path("data")
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)


# ------------------------------------------------------------
# Utilidades de lectura
# ------------------------------------------------------------

def detect_encoding(file_bytes: bytes) -> str:
    """Detecta codificación usando chardet con fallback seguro."""
    guess = chardet.detect(file_bytes)
    return guess.get("encoding") or "utf-8-sig"



def read_csv_safely(file_path: str, expected_columns: List[str] | None = None) -> pd.DataFrame:
    """Lee CSV con detección automática de codificación y manejo de errores."""
    try:
        raw = open(file_path, "rb").read()
        enc = detect_encoding(raw)
        df = pd.read_csv(
            file_path,
            encoding=enc,
            sep=",",
            engine="c",
            dtype=str,
            keep_default_na=True,
            low_memory=False,
        )
        if expected_columns:
            missing = [c for c in expected_columns if c not in df.columns]
            if missing:
                raise ValueError(f"Columnas faltantes: {missing}")
        return df
    except Exception as exc:
        # Fallback robusto
        try:
            df = pd.read_csv(
                file_path,
                encoding="latin-1",
                sep=",",
                engine="c",
                dtype=str,
                keep_default_na=True,
                low_memory=False,
            )
            if expected_columns:
                missing = [c for c in expected_columns if c not in df.columns]
                if missing:
                    raise ValueError(f"Fallback falló: {missing}")
            return df
        except Exception as exc2:
            print(f"Error leyendo {file_path}: {exc2}")
            return pd.DataFrame()



def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza nombres de columnas a minúsculas y sin caracteres especiales."""
    df = df.copy()

    def clean_name(col: str) -> str:
        s = str(col).strip()
        s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", s)
        s = re.sub(r"[^0-9A-Za-z]+", "_", s)
        s = s.lower().strip("_")
        return s

    df.columns = [clean_name(c) for c in df.columns]
    return df



def extract_zip_to_temp(zip_path: Path) -> Dict[str, pd.DataFrame]:
    """Extrae temporalmente un ZIP y carga sus CSV en memoria."""
    dfs = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmpdir)
        for file in Path(tmpdir).rglob("*.csv"):
            try:
                df = read_csv_safely(str(file))
                if not df.empty:
                    dfs[file.name] = normalize_columns(df)
            except Exception as exc:
                print(f"No se pudo leer {file.name}: {exc}")
    return dfs


# ------------------------------------------------------------
# Carga automática de todos los ZIP
# ------------------------------------------------------------

def load_all_zips(data_dir: Path) -> Tuple[pd.DataFrame, Dict[str, List[pd.DataFrame]], Dict[str, str]]:
    """Carga todos los CSV de los ZIP mensuales y devuelve datos consolidados."""
    zip_files = sorted(data_dir.glob("*.zip"))
    print(f"Se encontraron {len(zip_files)} ZIP.")

    frames_by_table: Dict[str, List[pd.DataFrame]] = {}
    metadata: Dict[str, str] = {}

    for zip_file in zip_files:
        periodo = re.search(r"(\d{4}-\d{2})", zip_file.name)
        periodo = periodo.group(1) if periodo else "DESCONOCIDO"
        metadata[zip_file.name] = periodo

        with tempfile.TemporaryDirectory() as tmpdir:
            with zipfile.ZipFile(zip_file, "r") as zf:
                zf.extractall(tmpdir)

            for csv_path in sorted(Path(tmpdir).rglob("*.csv")):
                try:
                    df = read_csv_safely(str(csv_path))
                    if df.empty:
                        continue
                    df = normalize_columns(df)
                    df["periodo"] = periodo
                    df["zip_origen"] = zip_file.name
                    frames_by_table.setdefault(csv_path.name, []).append(df)
                except Exception as exc:
                    print(f"Error en {zip_file.name} / {csv_path.name}: {exc}")

    # Consolidación por tabla
    consolidated = {}
    for table_name, list_dfs in frames_by_table.items():
        if list_dfs:
            consolidated[table_name] = pd.concat(list_dfs, ignore_index=True, sort=False)

    consolidated = {name: pd.concat(frames, ignore_index=True, sort=False) for name, frames in frames_by_table.items()}
    return consolidated, frames_by_table, metadata


# ------------------------------------------------------------
# Preparación de tablas clave
# ------------------------------------------------------------

def build_records(df_records: pd.DataFrame) -> pd.DataFrame:
    """Prepara records.csv como tabla base de procesos."""
    out = df_records.copy()
    out = out.rename(columns={
        "ocid": "ocid",
        "compiled_release_id": "release_id",
        "compiled_release_ocid": "release_ocid",
        "compiled_release_buyer_id": "buyer_id",
        "compiled_release_buyer_name": "buyer_name",
        "compiled_release_tender_id": "tender_id",
        "compiled_release_tender_title": "tender_title",
        "compiled_release_tender_description": "tender_description",
        "compiled_release_tender_procuring_entity_id": "procuring_entity_id",
        "compiled_release_tender_procuring_entity_name": "procuring_entity_name",
        "compiled_release_tender_value_amount": "tender_value_amount",
        "compiled_release_tender_value_currency": "tender_value_currency",
        "compiled_release_tender_value_currency_name": "tender_value_currency_name",
        "compiled_release_tender_date_published": "tender_date_published",
        "compiled_release_tender_tender_period_start_date": "tender_start_date",
        "compiled_release_tender_tender_period_end_date": "tender_end_date",
        "compiled_release_planning_budget_amount_amount": "budget_amount",
        "compiled_release_planning_budget_amount_currency": "budget_currency",
        "compiled_release_planning_budget_amount_currency_name": "budget_currency_name",
    })
    out["tender_value_amount"] = pd.to_numeric(out.get("tender_value_amount", pd.Series([np.nan] * len(out))), errors="coerce")
    out["budget_amount"] = pd.to_numeric(out.get("budget_amount", pd.Series([np.nan] * len(out))), errors="coerce")
    out["tender_date_published"] = pd.to_datetime(out.get("tender_date_published", pd.Series([pd.NaT] * len(out))), errors="coerce")
    out["tender_start_date"] = pd.to_datetime(out.get("tender_start_date", pd.Series([pd.NaT] * len(out))), errors="coerce")
    out["tender_end_date"] = pd.to_datetime(out.get("tender_end_date", pd.Series([pd.NaT] * len(out))), errors="coerce")
    return out



def build_awards(df_awards: pd.DataFrame) -> pd.DataFrame:
    """Prepara com_awards.csv como tabla de adjudicaciones."""
    out = df_awards.copy()
    out = out.rename(columns={
        "ocid": "ocid",
        "compiled_release_id": "release_id",
        "compiled_release_awards_0_id": "award_id",
        "compiled_release_awards_0_value_amount": "award_amount",
        "compiled_release_awards_0_value_currency": "award_currency",
        "compiled_release_awards_0_value_currency_name": "award_currency_name",
        "compiled_release_awards_0_date": "award_date",
    })
    out["award_amount"] = pd.to_numeric(out.get("award_amount", pd.Series([np.nan] * len(out))), errors="coerce")
    out["award_date"] = pd.to_datetime(out.get("award_date", pd.Series([pd.NaT] * len(out))), errors="coerce")
    return out



def build_suppliers(df_suppliers: pd.DataFrame) -> pd.DataFrame:
    """Prepara com_awa_suppliers.csv y agrega proveedor principal por adjudicación."""
    out = df_suppliers.copy()
    out = out.rename(columns={
        "ocid": "ocid",
        "compiled_release_id": "release_id",
        "compiled_release_awards_0_id": "award_id",
        "compiled_release_awards_0_suppliers_0_id": "supplier_id",
        "compiled_release_awards_0_suppliers_0_name": "supplier_name",
    })
    # Agregación por award: proveedores únicos y primer proveedor como principal
    agg = (out.groupby(["ocid", "release_id", "award_id"], dropna=False, sort=False)
           .agg(
               supplier_names=("supplier_name", lambda s: "; ".join(sorted(set(s.dropna().astype(str))))),
               supplier_count=("supplier_name", lambda s: s.notna().sum()),
               supplier_id_primary=("supplier_id", lambda s: s.dropna().astype(str).iloc[0] if s.notna().any() else np.nan),
               supplier_name_primary=("supplier_name", lambda s: s.dropna().astype(str).iloc[0] if s.notna().any() else np.nan),
           )
           .reset_index())
    return agg



def build_items(df_items: pd.DataFrame) -> pd.DataFrame:
    """Prepara com_awa_items.csv y agrega métricas por adjudicación."""
    out = df_items.copy()
    out = out.rename(columns={
        "ocid": "ocid",
        "compiled_release_id": "release_id",
        "compiled_release_awards_0_id": "award_id",
        "compiled_release_awards_0_items_0_id": "item_id",
        "compiled_release_awards_0_items_0_description": "item_description",
        "compiled_release_awards_0_items_0_quantity": "item_quantity",
        "compiled_release_awards_0_items_0_total_value_amount": "item_amount",
        "compiled_release_awards_0_items_0_total_value_currency": "item_currency",
        "compiled_release_awards_0_items_0_total_value_currency_name": "item_currency_name",
    })
    out["item_amount"] = pd.to_numeric(out.get("item_amount", pd.Series([np.nan] * len(out))), errors="coerce")
    out["item_quantity"] = pd.to_numeric(out.get("item_quantity", pd.Series([np.nan] * len(out))), errors="coerce")
    agg = (out.groupby(["ocid", "release_id", "award_id"], dropna=False, sort=False)
           .agg(
               item_count=("item_id", "count"),
               item_total_amount=("item_amount", "sum"),
               item_descriptions=("item_description", lambda s: "; ".join(sorted(set(s.dropna().astype(str))))),
           )
           .reset_index())
    return agg


# ------------------------------------------------------------
# Consolidación principal
# ------------------------------------------------------------

def build_df_adjudicaciones(consolidated: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Construye el DataFrame maestro de adjudicaciones."""
    records = consolidated.get("records.csv", pd.DataFrame())
    awards = consolidated.get("com_awards.csv", pd.DataFrame())
    suppliers = consolidated.get("com_awa_suppliers.csv", pd.DataFrame())
    items = consolidated.get("com_awa_items.csv", pd.DataFrame())

    if records.empty or awards.empty:
        raise ValueError("No se encontraron records.csv o com_awards.csv para construir df_adjudicaciones.")

    records_df = build_records(records)
    awards_df = build_awards(awards)
    suppliers_df = build_suppliers(suppliers)
    items_df = build_items(items)

    # Unir base de procesos con adjudicaciones
    records_base = records_df[["ocid", "release_id", "buyer_id", "buyer_name", "tender_id", "tender_title",
                               "tender_description", "procuring_entity_id", "procuring_entity_name",
                               "tender_value_amount", "tender_value_currency", "tender_value_currency_name",
                               "periodo", "zip_origen"]].rename(columns={"periodo": "periodo_record", "zip_origen": "zip_origen_record"})

    df = awards_df.merge(records_base, on=["ocid", "release_id"], how="left", suffixes=("_award", "_record"))

    # Unir proveedores y items
    df = df.merge(suppliers_df, on=["ocid", "release_id", "award_id"], how="left")
    df = df.merge(items_df, on=["ocid", "release_id", "award_id"], how="left")

    # Limpieza de tipos, fechas y montos
    df["award_amount"] = pd.to_numeric(df.get("award_amount", pd.Series([np.nan] * len(df))), errors="coerce")
    df["tender_value_amount"] = pd.to_numeric(df.get("tender_value_amount", pd.Series([np.nan] * len(df))), errors="coerce")
    df["item_total_amount"] = pd.to_numeric(df.get("item_total_amount", pd.Series([np.nan] * len(df))), errors="coerce")
    df["award_date"] = pd.to_datetime(df.get("award_date", pd.Series([pd.NaT] * len(df))), errors="coerce")
    df["periodo"] = pd.to_datetime(df.get("periodo_record", df.get("periodo_award", pd.Series([pd.NaT] * len(df)))), format="%Y-%m", errors="coerce")
    df["zip_origen"] = df.get("zip_origen_record", df.get("zip_origen_award", ""))

    # Variables derivadas
    df["award_month"] = df["award_date"].dt.to_period("M").astype(str)
    df["award_year"] = df["award_date"].dt.year
    df["award_month_num"] = df["award_date"].dt.month
    df["has_supplier"] = df["supplier_name_primary"].notna()
    df["award_amount_log"] = np.log1p(df["award_amount"].replace(0, np.nan))

    # Duplicados y consistencia
    df = df.drop_duplicates(subset=["ocid", "release_id", "award_id", "supplier_id_primary"], keep="first")
    return df.reset_index(drop=True)


# ------------------------------------------------------------
# Calidad de datos y métricas
# ------------------------------------------------------------

def data_quality_report(df: pd.DataFrame) -> pd.DataFrame:
    """Genera un reporte de calidad de datos."""
    report = []
    for col in df.columns:
        s = df[col]
        report.append({
            "columna": col,
            "nulos": int(s.isna().sum()),
            "pct_nulos": round(float(s.isna().mean() * 100), 2),
            "duplicados": int(s.duplicated().sum()),
            "cardinalidad": int(s.nunique(dropna=True)),
            "constante": bool(s.nunique(dropna=True) <= 1),
            "tipo": str(s.dtype),
        })
    return pd.DataFrame(report).sort_values(["pct_nulos", "cardinalidad"], ascending=[False, True])



def detect_outliers(df: pd.DataFrame, col: str) -> pd.Series:
    """Detecta outliers por regla IQR."""
    s = pd.to_numeric(df[col], errors="coerce")
    q1 = s.quantile(0.25)
    q3 = s.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return ((s < lower) | (s > upper)).fillna(False)


# ------------------------------------------------------------
# EDA y visualizaciones
# ------------------------------------------------------------

def plot_eda(df: pd.DataFrame) -> None:
    """Genera visualizaciones básicas para análisis exploratorio."""
    sns.set_theme(style="whitegrid")

    # Top 20 proveedores por monto
    top_prov = (df.groupby("supplier_name_primary", dropna=False)["award_amount"]
               .sum().sort_values(ascending=False).head(20))
    plt.figure(figsize=(10, 5))
    top_prov.plot(kind="bar", color="steelblue")
    plt.title("Top 20 proveedores por monto adjudicado")
    plt.ylabel("Monto")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "top_proveedores_monto.png", dpi=150)
    plt.close()

    # Adjudicaciones por mes
    monthly = df.groupby("award_month", dropna=False)["award_id"].count().sort_index()
    plt.figure(figsize=(10, 4))
    monthly.plot(kind="line", marker="o")
    plt.title("Adjudicaciones por mes")
    plt.ylabel("Cantidad")
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "adjudicaciones_por_mes.png", dpi=150)
    plt.close()

    # Histograma de montos
    plt.figure(figsize=(8, 5))
    sns.histplot(df["award_amount"].dropna(), bins=40, kde=True)
    plt.title("Distribución de montos adjudicados")
    plt.xlabel("Monto")
    plt.ylabel("Frecuencia")
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "histograma_montos.png", dpi=150)
    plt.close()

    # Boxplot por moneda
    if "award_currency" in df.columns:
        plt.figure(figsize=(8, 5))
        sns.boxplot(data=df, x="award_currency", y="award_amount")
        plt.title("Boxplot de montos por moneda")
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(OUTPUT_DIR / "boxplot_montos_moneda.png", dpi=150)
        plt.close()

    # Heatmap de correlación numérica
    num_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    if len(num_cols) >= 2:
        corr = df[num_cols].corr(numeric_only=True)
        plt.figure(figsize=(8, 6))
        sns.heatmap(corr, annot=False, cmap="coolwarm")
        plt.title("Heatmap de correlación")
        plt.tight_layout()
        plt.savefig(OUTPUT_DIR / "heatmap_correlacion.png", dpi=150)
        plt.close()


# ------------------------------------------------------------
# DataFrame para modelado
# ------------------------------------------------------------

def build_df_modelado(df: pd.DataFrame) -> pd.DataFrame:
    """Crea un DataFrame listo para modelado con variables derivadas relevantes."""
    out = df.copy()

    # Variables categóricas y derivadas útiles
    out["buyer_name"] = out["buyer_name"].fillna("SIN_DATO")
    out["procuring_entity_name"] = out["procuring_entity_name"].fillna("SIN_DATO")
    out["supplier_name_primary"] = out["supplier_name_primary"].fillna("SIN_PROVEEDOR")
    out["award_month_label"] = out["award_month"].fillna("SIN_FECHA")

    # Variables numéricas base
    out["award_amount_pen"] = out["award_amount"].where(out["award_currency"] == "PEN", np.nan)
    out["award_amount_usd"] = out["award_amount"].where(out["award_currency"] == "USD", np.nan)

    # Variables derivadas de tamaño
    out["award_amount_bin"] = pd.cut(out["award_amount"], bins=[0, 10000, 50000, 100000, 500000, 1e6, np.inf],
                                     labels=["0-10k", "10k-50k", "50k-100k", "100k-500k", "500k-1M", "1M+"])

    # Variables de tendencia temporal
    out["award_year"] = out["award_year"].fillna(-1).astype(int)
    out["award_month_num"] = out["award_month_num"].fillna(0).astype(int)

    return out


# ------------------------------------------------------------
# Punto de entrada principal
# ------------------------------------------------------------

def main() -> None:
    print("Iniciando carga automática de ZIP mensuales...")
    consolidated, _, _ = load_all_zips(DATA_DIR)

    print("Construyendo DataFrame maestro...")
    df_adjudicaciones = build_df_adjudicaciones(consolidated)

    # Limpieza final
    df_adjudicaciones = df_adjudicaciones.dropna(subset=["award_id"]).copy()
    df_adjudicaciones = df_adjudicaciones.drop_duplicates().reset_index(drop=True)

    # Guardado de outputs
    df_adjudicaciones.to_parquet(OUTPUT_DIR / "df_adjudicaciones.parquet", index=False)
    df_adjudicaciones.to_csv(OUTPUT_DIR / "df_adjudicaciones.csv", index=False)

    # Reporte de calidad y outliers
    quality = data_quality_report(df_adjudicaciones)
    quality.to_csv(OUTPUT_DIR / "reporte_calidad.csv", index=False)

    outliers = detect_outliers(df_adjudicaciones, "award_amount")
    pd.Series(outliers, name="outlier_award_amount").to_csv(OUTPUT_DIR / "outliers_award_amount.csv", index=False)

    # EDA
    plot_eda(df_adjudicaciones)

    # DataFrame para modelado
    df_modelado = build_df_modelado(df_adjudicaciones)
    df_modelado.to_parquet(OUTPUT_DIR / "df_modelado.parquet", index=False)
    df_modelado.to_csv(OUTPUT_DIR / "df_modelado.csv", index=False)

    print("\nResumen ejecutivo:")
    print("- df_adjudicaciones guardado en", OUTPUT_DIR / "df_adjudicaciones.csv")
    print("- df_modelado guardado en", OUTPUT_DIR / "df_modelado.csv")
    print("- reporte_calidad guardado en", OUTPUT_DIR / "reporte_calidad.csv")
    print("- visualizaciones en", OUTPUT_DIR)
    print("\nTotal de registros en df_adjudicaciones:", len(df_adjudicaciones))
    print("Total de adjudicaciones únicas:", df_adjudicaciones["award_id"].nunique(dropna=True))
    print("Total de proveedores únicos:", df_adjudicaciones["supplier_name_primary"].nunique(dropna=True))
    print("Monto total adjudicado:", df_adjudicaciones["award_amount"].sum())


if __name__ == "__main__":
    main()
