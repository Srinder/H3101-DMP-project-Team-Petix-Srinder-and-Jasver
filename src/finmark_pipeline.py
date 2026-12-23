from dataclasses import dataclass, field
import math
from pathlib import Path

import pandas as pd


@dataclass
class DatasetBundle:
    """Hold the three related FinMark tables and their processing audit log."""

    feedback: pd.DataFrame
    products: pd.DataFrame
    transactions: pd.DataFrame
    audit_log: list[str] = field(default_factory=list)


class FinMarkCleaner:
    """Clean FinMark tables without overwriting source values or hiding anomalies."""

    @staticmethod
    def _strip_strings(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        for column in out.select_dtypes(include=["object", "string"]).columns:
            out[column] = out[column].str.strip()
        return out

    @staticmethod
    def _require_columns(df: pd.DataFrame, columns: set[str], table: str) -> None:
        missing = columns.difference(df.columns)
        if missing:
            raise ValueError(f"{table} is missing required columns: {sorted(missing)}")

    def clean_products(self, df: pd.DataFrame, log: list[str]) -> pd.DataFrame:
        self._require_columns(df, {"Product_ID"}, "products")
        before = len(df)
        out = self._strip_strings(df)
        duplicate_rows = int(out.duplicated().sum())
        out = out.drop_duplicates()

        if out["Product_ID"].duplicated().any():
            raise ValueError("products contains conflicting rows for the same Product_ID")

        dropped_columns: list[str] = []
        for column in out.columns:
            if out[column].isna().all():
                out = out.drop(columns=column)
                dropped_columns.append(column)

        out = out.sort_values("Product_ID").reset_index(drop=True)
        log.append(
            f"products: removed {duplicate_rows} exact duplicate rows; "
            f"{before} -> {len(out)} rows; dropped all-null columns {dropped_columns}"
        )
        return out

    @staticmethod
    def _iqr_outlier_flags(df: pd.DataFrame) -> pd.Series:
        """Flag IQR outliers within transaction type; retain their original amounts."""
        flags = pd.Series(0, index=df.index, dtype="int64")
        for _, group in df.groupby("Transaction_Type", dropna=False):
            values = group["Transaction_Amount"].dropna()
            if len(values) < 4:
                continue
            q1, q3 = values.quantile([0.25, 0.75])
            spread = q3 - q1
            outlier_index = values.index[
                (values < q1 - 1.5 * spread) | (values > q3 + 1.5 * spread)
            ]
            flags.loc[outlier_index] = 1
        return flags

    def clean_transactions(self, df: pd.DataFrame, log: list[str]) -> pd.DataFrame:
        required = {
            "Transaction_ID",
            "Customer_ID",
            "Transaction_Date",
            "Transaction_Amount",
            "Transaction_Type",
        }
        self._require_columns(df, required, "transactions")
        before = len(df)
        out = self._strip_strings(df)
        out["Transaction_Date"] = pd.to_datetime(out["Transaction_Date"], errors="coerce")
        invalid_dates = int(out["Transaction_Date"].isna().sum())
        duplicate_rows = int(out.duplicated().sum())
        out = out.drop_duplicates().reset_index(drop=True)

        out["Transaction_Date_Invalid_Flag"] = out["Transaction_Date"].isna().astype("int64")
        out["Transaction_Amount_Missing_Flag"] = out["Transaction_Amount"].isna().astype("int64")
        out["Transaction_Amount_Outlier_Flag"] = self._iqr_outlier_flags(out)

        type_medians = out.groupby("Transaction_Type")["Transaction_Amount"].transform("median")
        global_median = out["Transaction_Amount"].median()
        out["Transaction_Amount_Clean"] = out["Transaction_Amount"].fillna(type_medians)
        if pd.notna(global_median):
            out["Transaction_Amount_Clean"] = out["Transaction_Amount_Clean"].fillna(global_median)
        out["Transaction_Amount_Log"] = out["Transaction_Amount_Clean"].map(
            lambda value: math.log1p(value) if pd.notna(value) and value > -1 else pd.NA
        )
        out["Transaction_Month"] = out["Transaction_Date"].dt.month.astype("Int64")
        out["Transaction_Weekday"] = out["Transaction_Date"].dt.day_name()

        log.append(
            f"transactions: removed {duplicate_rows} exact duplicate rows; {before} -> {len(out)} rows; "
            f"flagged {invalid_dates} invalid dates, {int(out['Transaction_Amount_Missing_Flag'].sum())} "
            f"missing amounts, and {int(out['Transaction_Amount_Outlier_Flag'].sum())} IQR outliers; "
            "imputed missing amounts with transaction-type median (global median fallback); "
            "outlier amounts were retained"
        )
        return out

    def clean_feedback(self, df: pd.DataFrame, log: list[str]) -> pd.DataFrame:
        required = {"Customer_ID", "Satisfaction_Score", "Likelihood_to_Recommend"}
        self._require_columns(df, required, "feedback")
        before = len(df)
        out = self._strip_strings(df)
        duplicate_rows = int(out.duplicated().sum())
        out = out.drop_duplicates().reset_index(drop=True)

        score = out["Satisfaction_Score"]
        valid_score = score.between(1, 10)
        out["Satisfaction_Score_Missing_Flag"] = score.isna().astype("int64")
        out["Satisfaction_Score_Invalid_Flag"] = (score.notna() & ~valid_score).astype("int64")
        recommendation = out["Likelihood_to_Recommend"]
        out["Likelihood_Missing_Flag"] = recommendation.isna().astype("int64")
        out["Likelihood_Out_Of_Range_Flag"] = (
            recommendation.notna() & ~recommendation.between(1, 10)
        ).astype("int64")

        valid_scores = score.where(valid_score)
        score_median = valid_scores.median()
        out["Satisfaction_Score_Clean"] = valid_scores.fillna(score_median)

        log.append(
            f"feedback: removed {duplicate_rows} exact duplicate rows; {before} -> {len(out)} rows; "
            f"flagged {int(out['Satisfaction_Score_Missing_Flag'].sum())} missing and "
            f"{int(out['Satisfaction_Score_Invalid_Flag'].sum())} out-of-range satisfaction scores; "
            f"imputed invalid/missing scores with valid-score median ({score_median}); "
            f"flagged {int(out['Likelihood_Missing_Flag'].sum())} missing and "
            f"{int(out['Likelihood_Out_Of_Range_Flag'].sum())} invalid recommendation scores"
        )
        return out


class FinMarkPipeline:
    """Load, clean, engineer, validate, and export FinMark analysis tables."""

    def __init__(
        self,
        base_dir: Path,
        cleaner: FinMarkCleaner | None = None,
        output_dir: Path | None = None,
    ) -> None:
        self.raw_dir = base_dir / "Data" / "Raw Data"
        self.clean_dir = output_dir or (base_dir / "Data" / "Clean")
        self.cleaner = cleaner or FinMarkCleaner()

    def load_raw(self) -> DatasetBundle:
        return DatasetBundle(
            feedback=pd.read_csv(self.raw_dir / "Customer_Feedback_Data.csv"),
            products=pd.read_csv(self.raw_dir / "Product_Offering_Data.csv"),
            transactions=pd.read_csv(self.raw_dir / "Transaction_Data.csv"),
        )

    def clean_all(self, bundle: DatasetBundle) -> DatasetBundle:
        log = list(bundle.audit_log)
        return DatasetBundle(
            feedback=self.cleaner.clean_feedback(bundle.feedback, log),
            products=self.cleaner.clean_products(bundle.products, log),
            transactions=self.cleaner.clean_transactions(bundle.transactions, log),
            audit_log=log,
        )

    def engineer_customer_features(self, bundle: DatasetBundle) -> pd.DataFrame:
        """Create one customer row while keeping the two survey measures distinct."""
        feedback_for_features = bundle.feedback[[
            "Customer_ID",
            "Satisfaction_Score",
            "Likelihood_to_Recommend",
        ]].copy()
        feedback_for_features["_Valid_Satisfaction"] = feedback_for_features[
            "Satisfaction_Score"
        ].where(feedback_for_features["Satisfaction_Score"].between(1, 10))
        feedback_for_features["_Valid_Recommendation"] = feedback_for_features[
            "Likelihood_to_Recommend"
        ].where(feedback_for_features["Likelihood_to_Recommend"].between(1, 10))

        feedback_features = feedback_for_features.groupby("Customer_ID", as_index=False).agg(
            Feedback_Record_Count=("Customer_ID", "size"),
            Satisfaction_Response_Count=("_Valid_Satisfaction", "count"),
            Satisfaction_Score_Median=("_Valid_Satisfaction", "median"),
            Satisfaction_Score_Std=("_Valid_Satisfaction", lambda values: values.std(ddof=0)),
            Satisfaction_Low_Score_Rate=(
                "_Valid_Satisfaction",
                lambda values: (
                    (values <= 5).sum() / values.notna().sum()
                    if values.notna().any()
                    else float("nan")
                ),
            ),
            Recommendation_Response_Count=("_Valid_Recommendation", "count"),
            Likelihood_to_Recommend_Median=("_Valid_Recommendation", "median"),
            Likelihood_to_Recommend_Std=(
                "_Valid_Recommendation",
                lambda values: values.std(ddof=0),
            ),
            Recommendation_Low_Score_Rate=(
                "_Valid_Recommendation",
                lambda values: (
                    (values <= 5).sum() / values.notna().sum()
                    if values.notna().any()
                    else float("nan")
                ),
            ),
        )
        transaction_features = bundle.transactions.groupby("Customer_ID", as_index=False).agg(
            Transaction_Count=("Transaction_ID", "size"),
            Total_Transaction_Amount_Clean=(
                "Transaction_Amount_Clean",
                lambda values: values.sum(min_count=1),
            ),
            Average_Transaction_Amount_Clean=("Transaction_Amount_Clean", "mean"),
            Maximum_Transaction_Amount_Clean=("Transaction_Amount_Clean", "max"),
            Transaction_Type_Count=("Transaction_Type", "nunique"),
            Imputed_Transaction_Amount_Count=("Transaction_Amount_Missing_Flag", "sum"),
            IQR_Transaction_Outlier_Count=("Transaction_Amount_Outlier_Flag", "sum"),
            First_Transaction_Date=("Transaction_Date", "min"),
            Last_Transaction_Date=("Transaction_Date", "max"),
        )

        features = feedback_features.merge(
            transaction_features,
            on="Customer_ID",
            how="outer",
            validate="one_to_one",
        )
        for column in (
            "Feedback_Record_Count",
            "Satisfaction_Response_Count",
            "Recommendation_Response_Count",
            "Transaction_Count",
            "Transaction_Type_Count",
            "Imputed_Transaction_Amount_Count",
            "IQR_Transaction_Outlier_Count",
        ):
            features[column] = features[column].fillna(0).astype("int64")
        features = features.sort_values("Customer_ID").reset_index(drop=True)
        bundle.audit_log.append(
            f"features: created {len(features)} customer-level rows; satisfaction and recommendation "
            "summarized independently from valid original responses using response count, median, "
            "population standard deviation, and proportion scoring 1-5; no rating averages or "
            "combined score; imputed satisfaction values excluded from customer rating summaries; "
            "feedback and transactions aggregated before joining; product catalog kept separate "
            "because activity tables have no Product_ID key"
        )
        return features

    def validate(self, bundle: DatasetBundle, customer_features: pd.DataFrame) -> list[str]:
        """Run release checks and fail loudly if key or row-level invariants are broken."""
        checks = {
            "clean feedback has no exact duplicate rows": not bundle.feedback.duplicated().any(),
            "clean products have unique Product_ID": bundle.products["Product_ID"].is_unique,
            "clean transactions have unique Transaction_ID": bundle.transactions[
                "Transaction_ID"
            ].is_unique,
            "customer features have unique Customer_ID": customer_features["Customer_ID"].is_unique,
            "customer feedback response counts reconcile": customer_features[
                "Feedback_Record_Count"
            ].sum()
            == len(bundle.feedback),
            "valid satisfaction response counts reconcile": customer_features[
                "Satisfaction_Response_Count"
            ].sum()
            == int(bundle.feedback["Satisfaction_Score"].between(1, 10).sum()),
            "recommendation response counts reconcile": customer_features[
                "Recommendation_Response_Count"
            ].sum()
            == int(bundle.feedback["Likelihood_to_Recommend"].between(1, 10).sum()),
            "satisfaction and recommendation use separate summaries": not {
                "Average_Satisfaction_Score",
                "Average_Likelihood_to_Recommend",
            }.intersection(customer_features.columns),
            "feedback medians are within their 1..10 scales": all(
                customer_features[column].dropna().between(1, 10).all()
                for column in (
                    "Satisfaction_Score_Median",
                    "Likelihood_to_Recommend_Median",
                )
            ),
            "feedback variability values are nonnegative": all(
                customer_features[column].dropna().ge(0).all()
                for column in (
                    "Satisfaction_Score_Std",
                    "Likelihood_to_Recommend_Std",
                )
            ),
            "low-score rates are between zero and one": all(
                customer_features[column].dropna().between(0, 1).all()
                for column in (
                    "Satisfaction_Low_Score_Rate",
                    "Recommendation_Low_Score_Rate",
                )
            ),
            "clean satisfaction scores are within 1..10 or missing": bundle.feedback[
                "Satisfaction_Score_Clean"
            ].dropna().between(1, 10).all(),
            "imputed transaction amounts are nonnegative or missing": bundle.transactions[
                "Transaction_Amount_Clean"
            ].dropna().ge(0).all(),
        }
        failures = [name for name, passed in checks.items() if not passed]
        bundle.audit_log.extend(
            f"validation: {'PASS' if passed else 'FAIL'} — {name}" for name, passed in checks.items()
        )
        if failures:
            raise ValueError("Data validation failed: " + "; ".join(failures))
        return [f"PASS — {name}" for name in checks]

    def save_clean(
        self,
        bundle: DatasetBundle,
        customer_features: pd.DataFrame | None = None,
        filenames: dict[str, str] | None = None,
    ) -> None:
        self.clean_dir.mkdir(parents=True, exist_ok=True)
        export_names = {
            "feedback": "Customer_Feedback_Data_clean.csv",
            "products": "Product_Offering_Data_clean.csv",
            "transactions": "Transaction_Data_clean.csv",
            "features": "Customer_Features_prepared.csv",
        }
        if filenames:
            unknown_names = filenames.keys() - export_names.keys()
            if unknown_names:
                raise ValueError(f"Unknown export dataset names: {sorted(unknown_names)}")
            export_names.update(filenames)

        bundle.feedback.to_csv(self.clean_dir / export_names["feedback"], index=False)
        bundle.products.to_csv(self.clean_dir / export_names["products"], index=False)
        bundle.transactions.to_csv(self.clean_dir / export_names["transactions"], index=False)
        if customer_features is not None:
            customer_features.to_csv(self.clean_dir / export_names["features"], index=False)
        (self.clean_dir / "cleaning_audit.txt").write_text(
            "\n".join(bundle.audit_log) + "\n", encoding="utf-8"
        )