from olist_analyzer import OlistAnalyzer

analyzer = OlistAnalyzer("Brazilian E-Commerce Public Dataset by Olist")
# analyzer=OlistAnalyzer("test_data")
analyzer.load()
analyzer.clean()
analyzer.build_master()
analyzer.engineer_features()
print(analyzer.master.shape)
print(analyzer.master["is_late"].mean())