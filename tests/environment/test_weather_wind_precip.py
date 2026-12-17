"""Wind and chance-of-rain fields on the outdoor weather snapshot.

Synthetic NOAA responses only; nothing contacts the network.
"""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from server_core.io import flush_json_writes

from subsystems.environment import environment_routes as er


class FakeResponse(io.BytesIO):
    def __init__(self, url, payload):
        super().__init__(json.dumps(payload).encode())
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def routes(responses):
    def opener(req, timeout=8):
        url = req.full_url
        if url not in responses:
            raise OSError("unexpected url " + url)
        value = responses[url]
        if isinstance(value, Exception):
            raise value
        return FakeResponse(url, value)

    return opener


STATION = "https://api.weather.gov/stations/KTST"
HOURLY = "https://api.weather.gov/gridpoints/TST/1,1/forecast/hourly"


def base_responses(wind, hourly):
    return {
        "https://api.zippopotam.us/us/12345": {"places": [{"latitude": "40.0", "longitude": "-75.0", "place name": "T", "state abbreviation": "PA"}]},
        "https://api.weather.gov/points/40.0000,-75.0000": {"properties": {
            "observationStations": "https://api.weather.gov/points/stations", "forecastHourly": HOURLY}},
        "https://api.weather.gov/points/stations": {"features": [{
            "id": STATION, "properties": {"stationIdentifier": "KTST", "name": "Test"},
            "geometry": {"coordinates": [-75.0, 40.0]}}]},
        STATION + "/observations/latest": {"properties": {
            "temperature": {"value": 10}, "relativeHumidity": {"value": 63.4},
            "textDescription": "Light Rain", "timestamp": "t", "icon": "",
            **wind}},
        HOURLY: hourly,
    }


class WindPrecipTests(unittest.TestCase):
    def snapshot(self, responses):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Runs before the directory is removed: no queued write may outlive it.
        self.addCleanup(flush_json_writes)
        root = Path(tmp.name)
        handlers = er.register_environment_routes(Flask(__name__), {
            "state_file": root / "env.json", "matter_state_file": root / "matter.json",
            "now_epoch": lambda: 1})
        with patch.object(er.REMOTE_OPENER, "open", routes(responses)):
            er.write_json_atomic(root / "env.json", {"settings": {
                "zip_code": "12345", "weather_source": "noaa",
                "air_quality_source": "none", "refresh_seconds": 900}, "weather_cache": {}})
            handlers["refresh_weather"]()
        return handlers["snapshot"]()["outdoor"]

    def test_wind_kmh_is_converted_to_mph_with_compass_point(self):
        out = self.snapshot(base_responses(
            {"windSpeed": {"unitCode": "wmoUnit:km_h-1", "value": 32.2},
             "windDirection": {"value": 315}},
            {"properties": {"periods": [{"probabilityOfPrecipitation": {"value": 80}}]}}))
        self.assertEqual(out["wind_mph"], 20)
        self.assertEqual(out["wind_direction"], "NW")
        self.assertEqual(out["precip_chance_percent"], 80)

    def test_wind_in_metres_per_second_is_converted(self):
        out = self.snapshot(base_responses(
            {"windSpeed": {"unitCode": "wmoUnit:m_s-1", "value": 5}, "windDirection": {"value": 0}},
            {"properties": {"periods": [{"probabilityOfPrecipitation": {"value": 0}}]}}))
        self.assertEqual(out["wind_mph"], 11)
        self.assertEqual(out["wind_direction"], "N")
        self.assertEqual(out["precip_chance_percent"], 0)

    def test_missing_wind_and_failed_forecast_leave_none_not_error(self):
        out = self.snapshot(base_responses({}, OSError("down")))
        self.assertIsNone(out["wind_mph"])
        self.assertEqual(out["wind_direction"], "")
        self.assertIsNone(out["precip_chance_percent"])
        self.assertEqual(out["temperature_f"], 50.0)
        self.assertEqual(out["error"], "")

    def test_null_precip_value_is_none(self):
        out = self.snapshot(base_responses({}, {"properties": {"periods": [{"probabilityOfPrecipitation": {"value": None}}]}}))
        self.assertIsNone(out["precip_chance_percent"])


    def test_sunrise_and_sunset_come_from_the_points_response_and_survive_a_failed_refresh(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(flush_json_writes)
        root = Path(tmp.name)
        handlers = er.register_environment_routes(Flask(__name__), {
            "state_file": root / "env.json", "matter_state_file": root / "matter.json",
            "now_epoch": lambda: 1})
        er.write_json_atomic(root / "env.json", {"settings": {"zip_code": "12345"}})
        responses = base_responses({}, {"properties": {"periods": []}})
        points = "https://api.weather.gov/points/40.0000,-75.0000"
        responses[points]["properties"]["astronomicalData"] = {
            "sunrise": "2026-12-10T07:08:12", "sunset": "2026-12-10T16:28:40"}
        self.assertEqual(handlers["sun_times"](), {})
        with patch.object(er.REMOTE_OPENER, "open", routes(responses)):
            handlers["refresh_weather"]()
        with patch.object(er.REMOTE_OPENER, "open", routes({})), self.assertLogs(level="ERROR"):
            handlers["refresh_weather"]()
        self.assertEqual(handlers["sun_times"](), {"sunrise": "07:08", "sunset": "16:28"})

    def test_dew_cloud_rain_forecast_and_sun_reach_the_snapshot(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(flush_json_writes)
        root = Path(tmp.name)
        now = 1797267600  # 2026-12-14T17:00:00Z
        handlers = er.register_environment_routes(Flask(__name__), {
            "state_file": root / "env.json", "matter_state_file": root / "matter.json",
            "now_epoch": lambda: now})
        er.write_json_atomic(root / "env.json", {"settings": {"zip_code": "12345"}})
        grid = "https://api.weather.gov/gridpoints/TST/1,1"
        daily = grid + "/forecast"
        responses = base_responses({"dewpoint": {"value": 0}}, {"properties": {"periods": []}})
        properties = responses["https://api.weather.gov/points/40.0000,-75.0000"]["properties"]
        properties.update(forecastGridData=grid, forecast=daily, astronomicalData={
            "sunrise": "2026-12-14T07:15:00-05:00", "sunset": "2026-12-14T16:40:00-05:00"})
        responses[grid] = {"properties": {
            "skyCover": {"values": [
                {"validTime": "2026-12-14T15:00:00+00:00/PT1H", "value": 90},
                {"validTime": "2026-12-14T16:00:00+00:00/PT3H", "value": 41}]},
            # Half of the first block is already past; the last is half outside the window.
            "probabilityOfPrecipitation": {"values": [
                {"validTime": "2026-12-14T16:00:00+00:00/PT2H", "value": 20},
                {"validTime": "2026-12-14T20:00:00+00:00/PT6H", "value": 60},
                {"validTime": "2026-12-15T04:00:00+00:00/PT6H", "value": 90}]},
            "quantitativePrecipitation": {"values": [
                {"validTime": "2026-12-14T16:00:00+00:00/PT2H", "value": 2.54},
                {"validTime": "2026-12-14T20:00:00+00:00/PT6H", "value": 5.08}]}}}
        responses[daily] = {"properties": {"periods": [
            {"name": "This Afternoon", "detailedForecast": "Mostly sunny, with a high near 46."}]}}
        with patch.object(er.REMOTE_OPENER, "open", routes(responses)):
            handlers["refresh_weather"]()
        snapshot = handlers["snapshot"]()
        out = snapshot["outdoor"]
        self.assertEqual(out["precip_chance_6h_percent"], 60)
        self.assertEqual(out["cloud_cover_percent"], 41)
        self.assertEqual(out["rain_next_6h_in"], 0.15)
        self.assertEqual(out["forecast_name"], "This Afternoon")
        self.assertEqual(out["forecast_text"], "Mostly sunny, with a high near 46.")
        self.assertEqual(snapshot["sun"], {"sunrise": 1797250500, "sunset": 1797284400})

        # A later refresh whose grid call fails keeps the last cloud and rain readings.
        del responses[grid]
        with patch.object(er.REMOTE_OPENER, "open", routes(responses)):
            handlers["refresh_weather"]()
        out = handlers["snapshot"]()["outdoor"]
        self.assertEqual((out["cloud_cover_percent"], out["precip_chance_6h_percent"], out["rain_next_6h_in"]), (41, 60, 0.15))

    def test_an_active_flood_alert_sets_the_flood_flag(self):
        alerts = "https://api.weather.gov/alerts/active?point=40.0000,-75.0000"

        def flagged(features):
            responses = base_responses({}, {"properties": {"periods": []}})
            responses[alerts] = {"features": features}
            return self.snapshot(responses)["flood_alert"]

        self.assertTrue(flagged([{"properties": {"event": "Flash Flood Warning"}}]))
        self.assertTrue(flagged([{"properties": {"event": "Flood Watch"}}]))
        self.assertFalse(flagged([{"properties": {"event": "Wind Advisory"}}]))
        self.assertFalse(flagged([]))
        # An alerts service that does not answer leaves the flag off and keeps the rest.
        out = self.snapshot(base_responses({}, {"properties": {"periods": []}}))
        self.assertFalse(out["flood_alert"])
        self.assertEqual(out["temperature_f"], 50.0)

    def test_missing_forecast_extras_leave_blanks(self):
        out = self.snapshot(base_responses({}, {"properties": {"periods": []}}))
        self.assertIsNone(out["precip_chance_6h_percent"])
        self.assertIsNone(out["cloud_cover_percent"])
        self.assertIsNone(out["rain_next_6h_in"])
        self.assertEqual(out["forecast_text"], "")
        self.assertEqual(out["error"], "")

    def test_weather_cache_is_kept_in_memory_and_never_written(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(flush_json_writes)
        root = Path(tmp.name)
        handlers = er.register_environment_routes(Flask(__name__), {
            "state_file": root / "env.json", "matter_state_file": root / "matter.json",
            "now_epoch": lambda: 1})
        er.write_json_atomic(root / "env.json", {"settings": {
            "zip_code": "12345", "weather_source": "noaa",
            "air_quality_source": "none", "refresh_seconds": 900}})
        responses = base_responses({}, {"properties": {"periods": [{"probabilityOfPrecipitation": {"value": 5}}]}})
        with patch.object(er.REMOTE_OPENER, "open", routes(responses)), \
                patch.object(er, "write_json_atomic") as writer:
            handlers["refresh_weather"]()
        self.assertEqual(handlers["snapshot"]()["outdoor"]["precip_chance_percent"], 5)
        saved = [call.args[1] for call in writer.call_args_list]
        self.assertTrue(saved)
        for document in saved:
            self.assertNotIn("weather_cache", document)
            self.assertEqual(document["settings"]["zip_code"], "12345")


if __name__ == "__main__":
    unittest.main()
