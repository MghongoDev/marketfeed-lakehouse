"""Generate the project architecture diagram with the Python Diagrams library."""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.generic.blank import Blank


OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "img" / "architecture.svg"


def node(label: str, color: str) -> Blank:
    return Blank(
        label,
        shape="box",
        style="rounded,filled",
        fillcolor=color,
        color=color,
        fontcolor="#17212b",
        fontsize="12",
        margin="0.22,0.14",
        # Blank carries a 256 px placeholder image and icon-sized defaults,
        # which make a tall box with the label at the bottom. Drop the image
        # and size the box to its text.
        image="",
        width="1.6",
        height="0.6",
        fixedsize="false",
        labelloc="c",
    )


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with Diagram(
        "MarketFeed Lakehouse",
        filename=str(OUTPUT.with_suffix("")),
        outformat="svg",
        show=False,
        direction="LR",
        graph_attr={
            "bgcolor": "transparent",
            "pad": "0.25",
            "nodesep": "0.55",
            "ranksep": "0.75",
            "splines": "spline",
            "fontname": "Arial",
            "fontsize": "20",
            "fontcolor": "#17212b",
        },
        node_attr={"fontname": "Arial"},
        edge_attr={
            "fontname": "Arial",
            "fontsize": "10",
            "color": "#64748b",
            "fontcolor": "#475569",
            "penwidth": "1.6",
        },
    ):
        with Cluster(
            "External Sources",
            graph_attr={"bgcolor": "#f8fafc", "color": "#cbd5e1", "style": "rounded", "fontsize": "18"},
        ):
            alpha_vantage = node("Alpha Vantage\nEquity prices", "#dbeafe")
            fred = node("FRED\nMacro indicators", "#dbeafe")
            equibles = node("Equibles\nInsider trades,\nprices, splits", "#dbeafe")

        with Cluster(
            "Ingestion DAGs",
            graph_attr={"bgcolor": "#fff7ed", "color": "#fdba74", "style": "rounded", "fontsize": "18"},
        ):
            ingestion = node("Python ingestion\nrequests + pandas", "#ffedd5")
            client = node("Equibles client\nRequest budget,\npaging, run log", "#ffedd5")
            bronze = node(
                "Bronze object store\nWrite-once Parquet\nlocal | RustFS | R2",
                "#fed7aa",
            )
            quality = node("Freshness gate\nper table", "#fef3c7")
            ingestion >> Edge(label="put_if_absent") >> bronze
            client >> Edge(label="put_if_absent") >> bronze
            bronze >> Edge(label="validate freshness") >> quality

        with Cluster(
            "Transformation",
            graph_attr={"bgcolor": "#f0fdf4", "color": "#86efac", "style": "rounded", "fontsize": "18"},
        ):
            dbt = node("dbt Core\nSnapshots + models\nSilver → Gold", "#dcfce7")
            warehouse = node("DuckDB\nSilver + Gold tables", "#bbf7d0")
            dbt >> warehouse

        with Cluster(
            "Serving",
            graph_attr={"bgcolor": "#faf5ff", "color": "#c4b5fd", "style": "rounded", "fontsize": "18"},
        ):
            export = node("Parquet export\nGold marts", "#ede9fe")
            dashboard = node("Streamlit dashboard\ndbt exposure", "#ede9fe")
            export >> dashboard

        alpha_vantage >> ingestion
        fred >> ingestion
        equibles >> client
        bronze >> Edge(label="read_parquet via BRONZE_ROOT") >> dbt
        warehouse >> export

        airflow = node("Apache Airflow\nBronze, Equibles\nand dbt DAGs", "#e0e7ff")
        for target, label in ((ingestion, "schedules"), (client, ""), (quality, ""), (dbt, "")):
            airflow >> Edge(
                label=label,
                style="dashed",
                color="#6366f1",
                fontcolor="#4f46e5",
                constraint="false",
            ) >> target

if __name__ == "__main__":
    main()
