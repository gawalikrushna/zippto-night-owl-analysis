"""Starter functions for loading, inspecting, and cleaning project data."""

from pathlib import Path

import numpy as np
import pandas as pd


def load_dataset(file_path: Path) -> pd.DataFrame:
    """Load a CSV dataset without making assumptions about its columns."""
    return pd.read_csv(file_path)


def inspect_dataset(dataset: pd.DataFrame) -> None:
    """Print basic information to help understand a dataset's structure."""
    print("Dataset shape:", dataset.shape)
    print("\nColumn information:")
    dataset.info()
    print("\nPreview:")
    print(dataset.head())
    numeric_columns = dataset.select_dtypes(include=[np.number])
    if not numeric_columns.empty:
        print("\nNumeric summary:")
        print(numeric_columns.describe())


def clean_dataset(dataset: pd.DataFrame) -> pd.DataFrame:
    """Return a copy ready for project-specific cleaning rules."""
    cleaned_dataset = dataset.copy()

    # TODO: Define missing-value, duplicate, and type-conversion rules after
    # reviewing the real dataset.

    return cleaned_dataset


def main() -> None:
    """Describe the next step until a dataset and cleaning rules are supplied."""
    print(
        "No dataset has been configured. Add the competition data to data/ "
        "after reviewing its sharing rules, then define cleaning rules."
    )


if __name__ == "__main__":
    main()
