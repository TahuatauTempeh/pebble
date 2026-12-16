# general-purpose analyzer for selecting cases belonging to the top-K most frequent variants

import pandas as pd

from core.analyzers.base_analyzer import BaseCaseAnalyzer


class TopVariantsAnalyzer(BaseCaseAnalyzer):
    """selects all full cases belonging to the top-K most frequent process variants."""

    # constructor
    def __init__(self, top_k=5, custom_title=None):
        super().__init__(custom_title=custom_title)
        try:
            parsed_k = int(top_k)
        except (ValueError, TypeError) as error:
            raise ValueError(f"Top-K variants must be an integer >= 1: {top_k}") from error

        if parsed_k < 1:
            raise ValueError("Top-K variants must be at least 1.")

        # attributes
        self._top_k = parsed_k

    # getters
    def get_top_k(self):
        return self._top_k

    def get_default_title(self):
        return f"Top-{self._top_k} Most Frequent Variants"

    def get_rule_description(self):
        return (
            f"Retains all full cases whose activity sequence belongs to the "
            f"{self._top_k} most frequent trace variant(s) in the event log."
        )

    def get_parameters(self):
        return {
            "top_k": self._top_k,
        }

    # methods
    def _find_matches(self, event_log):
        variants_df = event_log.get_variants_summary_df()
        case_durations_df = event_log.get_case_durations_ref()

        if variants_df.empty or case_durations_df.empty:
            return [], pd.DataFrame(), pd.DataFrame(), ["Event log has no variants."]

        top_variants = variants_df.head(self._top_k).copy()
        selected_traces = top_variants["variant_trace"].tolist()
        rank_lookup = {
            trace: rank_idx + 1
            for rank_idx, trace in enumerate(selected_traces)
        }

        matched_cases = case_durations_df[
            case_durations_df["variant_trace"].isin(rank_lookup)
        ]
        matched_case_ids = matched_cases["case_id"].astype(str).tolist()
        extra_case_df = pd.DataFrame({
            "case_id": matched_cases["case_id"].astype(str),
            "variant_rank": matched_cases["variant_trace"].map(rank_lookup).astype(int),
        }).reset_index(drop=True)

        evidence_df = pd.DataFrame({
            "variant_rank": range(1, len(top_variants) + 1),
            "variant_name": top_variants["variant_name"].astype(str).tolist(),
            "case_count": top_variants["case_count"].astype(int).tolist(),
            "case_share_pct": top_variants["case_share_pct"].round(2).tolist(),
            "mean_duration_days": top_variants["mean_duration_days"].round(4).tolist(),
            "variant_trace": top_variants["variant_trace"].astype(str).tolist(),
        })

        total_variants = event_log.get_unique_variant_count()
        total_cases = event_log.get_total_cases()
        coverage_pct = (len(matched_case_ids) / total_cases * 100.0) if total_cases > 0 else 0.0
        notes = [
            f"Selected top {len(top_variants)} of {total_variants:,} total variant(s), "
            f"covering {len(matched_case_ids):,} of {total_cases:,} cases ({coverage_pct:.2f}%)."
        ]
        return matched_case_ids, extra_case_df, evidence_df, notes
