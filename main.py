from olist_analyzer import OlistAnalyzer, DataLoadError

DATA_FOLDER = "Brazilian E-Commerce Public Dataset by Olist"


def main():
    try:
        analyzer = OlistAnalyzer(DATA_FOLDER).run()
    except DataLoadError as e:
        print(f"\nPipeline stopped:\n{e}")
        return

    print("\nLate vs on-time impact:")
    print(analyzer.late_delivery_impact())

    print("\nTop 5 states by late rate:")
    print(analyzer.state_report().head())


if __name__ == "__main__":
    main()