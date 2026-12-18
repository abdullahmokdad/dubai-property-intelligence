# Verified checks

- Integration: 10/10 tests passed against the actual DLD data (FastAPI TestClient). Reconciliation, filters, date validation, injection-resistance, community map, pagination, export, model, forecast, analyst and HTML checked.
- Headless Chromium browser (1440×950): all nine navigation pages rendered, map metric/rotation/zoom/pitch and click selection worked (Wadi Al Safa 3), estimator submitted successfully, analyst returned requested data, Business Bay filter updated KPIs.
- 390px mobile viewport and light mode rendered and screenshot inspected; desktop overview and map screenshots inspected.
- No JavaScript page errors were observed in final browser run.
- The Windows launcher is supplied but Windows itself was not available in this test environment. Dependency setup on a different installed Python version may need Python 3.12.
- The initial headless install failed; alternate Chromium binary was used for successful browser checks. During testing, invalid HTML step constraint on model area input was fixed and the browser smoke test rerun.

## 3D city atlas update (2026-12-17)
- Updated API integration suite: 12/12 passed, including actual vector tiles and building transaction linkage.
- Chromium software WebGL: offline map loaded; Marina and Downtown views rendered; exact building search selected Burj Khalifa (828 m in mapped parts), displayed recent transactions; coloring metric and 2D toggle worked; no JS exceptions.
- Rebuilding the location keys from both original CSVs reproduced the 5,123 keys and 1,318,613 named transactions.
- Windows-specific updater is inspected but not directly executed in this Linux environment. It checks project and payload, preserves protected data, backs up changed files and verifies copied SHA-256 hashes.

## Storytelling dashboard update (2026-12-17)
- Integration: expanded suite of 14 tests. New tests reconcile full category totals, all price bins, annual/monthly/registration counts, date-window lengths and same-calendar-cutoff comparisons against the DLD warehouse, and verify filtered totals.
- Desktop Chromium: all ten pages loaded; opening the app defaults to Project home. Community drill-down and clear, chart toggle, analyst ranking chart, offline 3D map, responsive mobile and light theme were exercised. No JavaScript exceptions or failed HTTP responses in the completed run. Filtered Villa total checked against SQL.
- Windows updater inspected but not executed on Windows. The existing portable runtime, source data, warehouse and trained model are preserved.

## Live city imagery update

- 16 API unit/integration tests passed against the actual warehouse, including OSM model tile integrity, original BI, and token endpoint access boundaries.
- Chrome/Chromium with software WebGL: live Cesium ion and Google tile requests returned HTTP 200; Dubai Marina and Downtown rendered genuine imagery and separate OSM extrusions. Burj Khalifa search revealed its linked DLD record history. OSM toggling, data overlay toggling, property filter changes, and manual offline switch passed, no page-level JS exceptions. Filtering preserved one root tile session in the live run.
- A separate browser test mocked an access denial and verified automatic offline fallback and the existing building-transaction linkage; no live requests were required for that test.
- Linux test environment, not Windows. The cumulative updater is verified by archive integrity and file checks; the Windows-specific installer was not executed on Windows. The existing Windows portable runtime is preserved.

## Procedural facade update

- Re-ran 16 API tests against the existing warehouse; all passed.
- Local Chromium software-WebGL integration test rendered 950 nearby real OSM model parts and confirmed Styled -> Simple -> Styled with no scene render error. The test harness blocks external requests and does not use a token.
- Live Chromium test streamed genuine Google imagery for Dubai Marina and Downtown, rendered the simulated facade layer (708 and 950 parts respectively), selected Burj Khalifa and received its transaction table. The facade style switch preserved the single imagery root session; changing the property filter likewise preserved the session. Model visibility, data overlay and offline mode all passed. No page exceptions; two remote tile requests failed/cancelled during normal streamed navigation, with imagery still rendered.
- Verified archive contents, CRC, file hashes and exclusion of credentials/data/runtime. The Windows PowerShell updater was adapted and inspected but not executed on Windows. The previous live map update is required.
