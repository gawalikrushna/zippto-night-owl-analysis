"""Streamlit entry point for the Zippto Night Owl project."""

import streamlit as st


def main() -> None:
    """Display the project introduction without presenting fabricated results."""
    st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙")
    st.title("Zippto Night Owl: Are Late-Night Orders Making or Losing Money?")
    st.write(
        "This project will investigate the profitability of late-night orders "
        "using the competition dataset and documented business definitions."
    )
    st.info(
        "No dataset or verified analysis results are available yet. "
        "Charts and business metrics will be added after the data is reviewed."
    )


if __name__ == "__main__":
    main()
