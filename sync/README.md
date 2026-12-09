# خادم بيانات البُراق الآلي

يعمل كل ليلة على GitHub Actions (`.github/workflows/data-sync.yml`) بلا حاسبة:

- **المصادر:** OpenStreetMap (Geofabrik) + Overture Maps + Foursquare OS Places.
- **ما يُبنى:** شبكة الطرق (`routing/`) + قاعدة أماكن بلا تكرار (`sync/sync.py`).
- **أين يُنشر:**
  - `https://engiq-buraq-data.pages.dev/` (Cloudflare Pages)، ومنه يقرأ التطبيق.
  - قاعدة `buraq-places` (Cloudflare D1)، بتحديث Upsert تدريجي، والأماكن اليدوية (`src='manual'`) لا تُلمس.
- **الحالة:** `https://engiq-buraq-data.pages.dev/sync/status.json`، والسجل في `sync/log.txt`.
- **تعديلات المدير الدائمة:** `sync/overrides.json`، عدّله من GitHub مباشرة.

المصادر وتراخيصها: OSM (ODbL) · Overture (CDLA-Permissive-2.0) · Foursquare OS Places (Apache-2.0) · GeoNames (CC BY 4.0).
