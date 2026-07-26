"""Admin panel statik dosyalarının (index.html/app.js/styles.css) sunumu
için regresyon testleri.

Amaç: `app.js`/`styles.css` içeriği her değiştiğinde tarayıcının/CDN'in
eski (stale) bir kopyayı önbellekten göstermeye devam etmesini önlemek —
bu tür bir önbellek sorunu, kullanıcı arayüzde çalışan bir özelliğin
"çalışmıyor" gibi görünmesine yol açabilir çünkü tarayıcı hâlâ o özelliğin
eklenmesinden ÖNCEKİ `app.js` dosyasını çalıştırıyor olabilir.
"""


def test_dashboard_index_has_cache_busted_asset_urls(client):
    response = client.get("/dashboard/")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"
    body = response.text
    assert "/dashboard/app.js?v=" in body
    assert "/dashboard/styles.css?v=" in body


def test_dashboard_index_html_route_matches_root_index(client):
    response = client.get("/dashboard/index.html")

    assert response.status_code == 200
    assert "/dashboard/app.js?v=" in response.text


def test_dashboard_assets_are_served_regardless_of_version_query(client):
    response = client.get("/dashboard/app.js?v=anything-does-not-matter")

    assert response.status_code == 200
    # Paletleme modülündeki temel fonksiyonlardan biri gerçekten dosyada olmalı.
    assert "addPalletAllocationRow" in response.text
