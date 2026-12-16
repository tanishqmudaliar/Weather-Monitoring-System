import unittest
from unittest.mock import Mock, patch

import app


def reply(data, status=200):
    return Mock(status_code=status, ok=status == 200, json=lambda: data)


class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.client = app.app.test_client()
        key = patch.object(app, "API_KEY", "test-only")
        key.start()
        self.addCleanup(key.stop)
        network = patch.object(app.requests, "get")
        self.get = network.start()
        self.addCleanup(network.stop)

    def test_home_and_favicon(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        for name in ("styles.css", "app.js"):
            self.assertIn(f'/static/{name}?v={app.app.config["ASSET_VERSION"]}', home.text)
        with self.client.get("/favicon.ico") as response:
            self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/health").headers["Cache-Control"], "no-store")
        for path in ("/deployment-log", "/runtime-log"):
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_weather_and_uv(self):
        self.get.side_effect = [
            reply(dict(coord=dict(lat=19, lon=72), name="Mumbai", dt=1,
                       sys=dict(country="IN", sunrise=1, sunset=2), wind=dict(speed=2),
                       main=dict(temp=27, feels_like=28, temp_min=25, temp_max=29,
                                 humidity=80, pressure=1010),
                       weather=[dict(description="clear sky", icon="01d", id=800, main="Clear")])),
            reply({"current": {"uv_index": 3.27}}),
        ]
        result = self.client.get("/api/current-weather?location=Mumbai").json
        self.assertEqual(result["location"], "Mumbai, IN")
        self.assertEqual(result["temperature"], 27)
        self.assertEqual(result["uv_index"], 3.3)

    def test_geo_forecast_and_air(self):
        geo = reply([dict(lat=19, lon=72, name="Mumbai")])
        item = dict(dt=1700000000, wind=dict(speed=2), clouds=dict(all=5), pop=0.4,
                    weather=[dict(description="clouds", icon="03d")],
                    main=dict(temp=25, feels_like=24, temp_min=22, temp_max=27,
                              humidity=60, pressure=1012))
        self.get.side_effect = [geo, geo, reply({"list": [item]}), geo,
                                reply({"list": [{"components": {"pm2_5": 12}}]})]
        self.assertEqual(self.client.get("/api/reverse-geocode?lat=19&lon=72").json["city"], "Mumbai")
        self.assertEqual(self.client.get("/api/forecast?location=Mumbai").json[0]["pop"], 40)
        self.assertEqual(self.client.get("/api/air-quality?location=Mumbai").json["aqi"], 50)
        self.assertEqual(app.calculate_us_aqi_from_pm25(35.4), 100)

    def test_bad_inputs_and_network_failures(self):
        self.get.side_effect = app.requests.Timeout()
        for name in ("current-weather", "forecast", "air-quality", "reverse-geocode"):
            path = "/api/" + name
            self.assertEqual(self.client.get(path).status_code, 400)
            response = self.client.get(path + "?location=X&lat=1&lon=2")
            self.assertEqual(response.status_code, 502)
            self.assertNotIn("test-only", response.text)
